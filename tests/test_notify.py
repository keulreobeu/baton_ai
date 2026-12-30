"""NOTIFY-001: notifications for new inbox decisions. A fake sender; no notification is shown and no model is called."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import threading
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree

from baton import dashboard, inbox, notify, rd
from baton.contracts import HarnessError
from baton.managed_cli import main
from tests import test_provider_chain as chain_tests


def lines(xml): return [node.text for node in ElementTree.fromstring(xml).iter("text")]


class NotifyTests(chain_tests.ProviderChainTests):
    """Reuses the chain fixture only; its own tests are removed below."""
    def setUp(self):
        super().setUp()
        self.sent, self.error = [], None
        def send(xml):
            self.sent.append(xml)
            if self.error: raise self.error
        self.real_send = notify.send
        patcher = patch.object(notify, "send", send); patcher.start(); self.addCleanup(patcher.stop)

    def decision(self):
        """A Task that waits for approval."""
        self.plan(claude={"write": "tests/new.txt"})
        state, _, task = self.run_chain(self.body(("claude",)))
        self.assertEqual(state, "REVIEW_REQUIRED")
        return task

    def change(self, task, **columns):
        with self.store.tx() as c:
            for key, value in columns.items(): c.execute(f"UPDATE managed_tasks SET {key}=? WHERE id=?", (value, task))

    def cli(self, *arguments):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["--state-dir", str(self.store.directory), *arguments], workspace=self.root)
        return code, out.getvalue(), err.getvalue()

    def twice(self, watch): watch.check(); watch.check()

    def test_it_is_off_until_enabled_for_the_project(self):
        self.decision(); watch = notify.Watch(self.store)
        with patch.object(notify, "waiting") as waiting: self.twice(watch); watch.check(last=True)
        waiting.assert_not_called(); self.assertEqual(self.sent, [])
        self.assertEqual(json.loads(self.cli("notify")[1]), {"enabled": False})
        self.assertEqual(json.loads(self.cli("notify", "--enable")[1]), {"enabled": True})
        self.assertEqual(json.loads(self.cli("notify")[1]), {"enabled": True})
        self.twice(watch); self.assertEqual(len(self.sent), 1)
        self.assertEqual(json.loads(self.cli("notify", "--disable")[1]), {"enabled": False})
        self.decision(); self.twice(watch); self.assertEqual(len(self.sent), 1)

    def test_the_test_notification_reports_what_windows_said(self):
        code, out, _ = self.cli("notify", "--test")
        self.assertEqual((code, json.loads(out)["sent"], len(self.sent)), (0, True, 1)); self.assertIn("방해 금지", json.loads(out)["note"])
        self.error = HarnessError("windows_notifications_disabled")
        code, out, _ = self.cli("notify", "--test")
        self.assertEqual((code, json.loads(out)), (3, {"sent": False, "reason": "windows_notifications_disabled"}))
        with patch.object(notify.os, "name", "posix"), self.assertRaisesRegex(HarnessError, "notifications_need_windows"): self.real_send("<toast/>")

    def test_only_a_decision_seen_twice_is_told(self):
        notify.setting(self.store, True); watch = notify.Watch(self.store)
        queued = self.body(); self.store.create(queued)
        paused = self.body(); self.store.create(paused); self.store.control(paused["task_id"], "pause")
        self.twice(watch); self.assertEqual(self.sent, [])
        task = self.decision()
        watch.check(); self.assertEqual(self.sent, [])
        self.change(task, state="RUNNING", lease="x", pid=os.getpid())
        self.twice(watch); self.assertEqual(self.sent, [])
        self.change(task, state="REVIEW_REQUIRED", lease=None, pid=None)
        self.twice(watch); self.assertEqual(len(self.sent), 1); self.assertIn(task, self.sent[0])
        self.assertEqual({i["task"]: i["reason"] for i in inbox.waiting(self.store)}, {i["task"]: i["reason"] for i in inbox.pending(self.store)})

    def test_one_decision_is_told_once_across_commands_and_restarts(self):
        notify.setting(self.store, True); first, second = notify.Watch(self.store), notify.Watch(self.store)
        task = self.decision(); other = self.decision()
        self.twice(first); self.twice(second); self.twice(first); notify.Watch(self.store).check(last=True)
        self.assertEqual(len(self.sent), 1); self.assertIn("2건", lines(self.sent[0])[0])
        self.change(task, attempt=2)
        self.twice(first); self.assertEqual(len(self.sent), 2); self.assertNotIn(other, self.sent[1])
        self.change(task, state="COMPLETED"); self.twice(first); self.change(task, state="REVIEW_REQUIRED"); self.twice(first)
        self.assertEqual(len(self.sent), 3)
        notify.setting(self.store, True); self.twice(first); self.assertEqual(len(self.sent), 3)
        notify.setting(self.store, False); notify.setting(self.store, True); self.twice(first); self.assertEqual(len(self.sent), 4)

    def test_an_old_view_does_not_replace_or_forget_a_newer_decision(self):
        notify.setting(self.store, True); old = notify.Watch(self.store); task = self.decision(); self.twice(old)
        real, attempt = notify.waiting, 1
        def waiting(store):  # another command tells the next attempt right after this one read the inbox
            nonlocal attempt
            found = real(store); attempt += 1
            self.change(task, state="REVIEW_REQUIRED", attempt=attempt)
            with patch.object(notify, "waiting", real): notify.Watch(store).check(last=True)
            return found
        self.change(task, attempt=2); attempt = 2; old.check()  # attempt 2 is seen once and not told yet
        with patch.object(notify, "waiting", waiting): old.check()
        self.assertEqual((attempt, len(self.sent)), (3, 2))
        self.twice(old); self.assertEqual(len(self.sent), 2)
        self.change(task, state="RUNNING"); old.check()
        with patch.object(notify, "waiting", waiting): old.check()
        self.assertEqual((attempt, len(self.sent)), (4, 3))
        self.twice(old); self.assertEqual(len(self.sent), 3)

    def test_commands_that_check_together_tell_once(self):
        notify.setting(self.store, True); self.decision()
        watches = [notify.Watch(self.store) for _ in range(6)]
        for watch in watches: watch.check()
        gate = threading.Barrier(len(watches))
        threads = [threading.Thread(target=lambda w=watch: (gate.wait(), w.check())) for watch in watches]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(len(self.sent), 1)

    def test_an_experiment_is_told_until_it_runs_again(self):
        notify.setting(self.store, True); watch = notify.Watch(self.store)
        row = {"experiment": "EXP-1", "status": "paused", "reason": "checkpoint"}; elapsed = {"elapsed": 1.5}
        with patch.object(rd, "pending", lambda _: [row]), patch.object(rd.Experiments, "get", lambda *_: elapsed):
            self.twice(watch); self.twice(watch); self.assertEqual(len(self.sent), 1)
            self.assertEqual(lines(self.sent[0])[1], "EXP-1 (실험): 중간 점검 지점입니다")
            elapsed["elapsed"] = 3.25; self.twice(watch); self.assertEqual(len(self.sent), 2)

    def test_the_text_holds_names_and_fixed_reasons_only(self):
        items = [{"name": f"TASK-{n}", "reason": reason} for n, reason in enumerate(("review_required", "C:\\secret\\path token=abc", None, "auth", "auth"))]
        xml = notify.notice(Path("/work/<내 프로젝트> & \"x\""), items)
        self.assertTrue(xml.isascii()); title, body = lines(xml)
        self.assertEqual(title, "BATON <내 프로젝트> & \"x\": 결정할 일 5건")
        self.assertEqual(body.split("\n"), ["TASK-0: 승인을 기다립니다", "TASK-1: 확인이 필요합니다", "TASK-2: 확인이 필요합니다", "외 2건"])
        notify.setting(self.store, True); self.decision(); self.twice(notify.Watch(self.store))
        item, = inbox.pending(self.store)
        for hidden in (item["token"], item["objective"], item["changed_files"][0], str(self.root)): self.assertNotIn(hidden, "".join(lines(self.sent[0])))

    def test_the_text_reaches_powershell_as_data_only(self):
        xml = notify._xml("'; exit 9 #", "$(exit 9) 한글")
        with patch.object(notify.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run: notify.powershell(notify.LOAD + notify.SHOW, xml)
        self.assertNotIn("exit 9", " ".join(run.call_args.args[0])); self.assertEqual(run.call_args.kwargs["env"]["BATON_NOTICE"], xml)
        self.assertEqual(run.call_args.kwargs["timeout"], 10)
        for outcome, reason in ((SimpleNamespace(returncode=1), "notification_failed"), (SimpleNamespace(returncode=4), "windows_notifications_disabled"),
                                (subprocess.TimeoutExpired("x", 10), "notification_timeout"), (OSError(), "powershell_unavailable")):
            with patch.object(notify, "os", SimpleNamespace(name="nt")), patch.object(notify, "powershell", side_effect=[outcome]), \
                    self.assertRaisesRegex(HarnessError, reason): self.real_send(xml)
        if os.name == "nt":  # the real script up to the point of showing: Windows reads the same text back
            check = notify.LOAD + "[Console]::Out.Write((($notice.InnerText.ToCharArray() | ForEach-Object { [int]$_ }) -join ','))"
            done = notify.powershell(check, xml, 60)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual("".join(chr(int(n)) for n in done.stdout.decode("ascii").split(",")), "'; exit 9 #$(exit 9) 한글")

    def test_a_failure_is_retried_and_then_stops_quietly(self):
        notify.setting(self.store, True); self.decision(); watch = notify.Watch(self.store)
        self.error = HarnessError("notification_failed")
        watch.check(); watch.check(); self.error = None; watch.check(); watch.check()
        self.assertEqual(len(self.sent), 2)
        self.decision(); self.error = HarnessError("notification_failed"); err = io.StringIO()
        with redirect_stderr(err):
            for _ in range(8): watch.check()
        self.assertEqual((len(self.sent), err.getvalue().count("\n")), (5, 1)); self.assertIn("notification_failed", err.getvalue())
        self.error = None; self.twice(notify.Watch(self.store)); self.assertEqual(len(self.sent), 6)

    def test_the_commands_check_while_they_run_and_when_they_end(self):
        notify.setting(self.store, True)
        self.decision(); before = [row["state"] for row in self.store.tasks()]
        def run(*_, **__): raise HarnessError("task_not_ready")
        with patch("baton.managed_cli.Orchestrator.run", run): code, out, _ = self.cli("run", "--task", "TASK-CHAIN-1")
        self.assertEqual((code, json.loads(out)["error"], len(self.sent)), (2, "task_not_ready", 1))
        self.error = HarnessError("notification_failed"); self.decision()
        code, out, _ = self.cli("worker", "--once")
        self.assertEqual((code, len(json.loads(out)), len(self.sent)), (0, 2, 2)); self.assertEqual(before, ["REVIEW_REQUIRED"])
        self.error = None
        with patch.object(dashboard._Server, "serve_forever", side_effect=KeyboardInterrupt): code, _, _ = self.cli("dashboard", "--by", "operator", "--no-browser")
        self.assertEqual((code, len(self.sent)), (0, 3))
        self.decision()
        with patch.object(rd, "run", side_effect=HarnessError("unknown_experiment")): code, _, _ = self.cli("rd", "run", "--experiment", "EXP-1")
        self.assertEqual((code, len(self.sent)), (2, 4))
        self.decision()
        start = threading.Thread.start
        def refuse(thread):  # only the notifier's: on Windows a Git call of the worker needs threads too
            if thread.name == "baton-notify": raise RuntimeError
            start(thread)
        with patch.object(notify.Watch, "check", side_effect=KeyboardInterrupt), patch.object(threading.Thread, "start", refuse):
            code, out, _ = self.cli("worker", "--once")
        self.assertEqual((code, len(json.loads(out))), (0, 4))
        self.decision(); told = threading.Event()
        with patch.object(notify, "SECONDS", .01), patch.object(notify, "send", lambda _: told.set()), notify.watching(self.store):
            self.assertTrue(told.wait(20))


for name in [n for n in dir(chain_tests.ProviderChainTests) if n.startswith("test_")]:
    if name not in vars(NotifyTests): setattr(NotifyTests, name, None)
