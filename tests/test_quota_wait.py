"""LIMIT-001: waiting for a subscription window and the inbox. Fake CLIs and a fake clock; no model is called."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from baton import inbox, quota_wait
from baton.contracts import HarnessError
from baton.isolation import git
from baton.managed import validate
from baton.managed_cli import main
from baton.orchestrator import Orchestrator
from tests import test_provider_chain as chain_tests

HOUR = 3600
LIMIT = {"error": "You've hit your session limit · resets in 2h0m0s"}
SILENT = {"error": "You've hit your session limit"}


class QuotaWaitTests(chain_tests.ProviderChainTests):
    """Reuses the chain fixture only; its own tests are removed below."""
    def setUp(self):
        super().setUp()
        self.clock = datetime(2026, 12, 29, 12, 0).timestamp()
        patcher = patch.object(quota_wait, "now", lambda: self.clock); patcher.start(); self.addCleanup(patcher.stop)

    def wait_body(self, chain=("claude",), **execution):
        return self.body(chain, **{"wait_for_quota": True, "max_attempts": 5, **execution})

    def stop(self, body=None):
        """A Task that stopped at the limit: (id, state, quota_wait)."""
        state, result, task = self.run_chain(body or self.wait_body())
        return task, state, result.get("quota_wait")

    def tick(self, hours=0.0):
        self.clock += hours * HOUR
        Orchestrator(self.store, self.providers).worker(once=True)

    def row(self, task):
        row = self.store.get(task)
        return row["state"], row["result"]

    def test_only_an_opted_in_task_waits(self):
        self.plan(claude=LIMIT)
        state, result, task = self.run_chain(self.body(("claude",)))
        self.assertEqual((state, result["reason"]), ("WAITING_FOR_PROVIDER", "provider_chain_exhausted"))
        self.assertNotIn("quota_wait", result)
        self.tick(30)
        self.assertEqual((self.row(task)[0], len(self.names())), ("WAITING_FOR_PROVIDER", 1))
        with self.assertRaisesRegex(HarnessError, "invalid_wait_for_quota"): validate(self.body(wait_for_quota=1), self.root)
        plain = self.body(); del plain["execution"]["providers"]; plain["execution"].pop("continue_partial", None)
        plain["execution"]["wait_for_quota"] = True
        with self.assertRaisesRegex(HarnessError, "wait_for_quota_requires_providers"): validate(plain, self.root)

    def test_a_worker_resumes_at_the_reported_time(self):
        self.plan(claude=LIMIT)
        task, state, wait = self.stop()
        self.assertEqual((state, wait["status"], wait["basis"], wait["count"]), ("WAITING_FOR_PROVIDER", "waiting", "reported", 1))
        self.assertAlmostEqual(wait["resume_at"], self.clock + 2 * HOUR + 60, delta=2)
        self.assertEqual(self.row(task)[1]["reason"], "quota_wait")
        self.plan(claude={"write": "tests/new.txt"})
        self.tick(1.9)
        self.assertEqual((self.row(task)[0], len(self.names())), ("WAITING_FOR_PROVIDER", 1))
        self.tick(0.2)
        state, result = self.row(task)
        self.assertEqual((state, result["quota_wait"]["status"], len(self.names())), ("REVIEW_REQUIRED", "resumed", 2))
        self.assertIsNone(result["reason"])

    def test_an_unreadable_time_waits_five_hours(self):
        self.plan(claude=SILENT)
        task, _, wait = self.stop()
        self.assertEqual((wait["basis"], wait["resume_at"]), ("default", self.clock + 5 * HOUR))
        self.tick(4.9); self.assertEqual(len(self.names()), 1)
        self.tick(0.2); self.assertEqual(len(self.names()), 2)

    def test_every_provider_must_have_stopped_at_its_limit(self):
        for other, reason in (({"login": False}, "not_only_quota"), (LIMIT, None)):
            self.plan(claude=other, codex=LIMIT)
            _, state, wait = self.stop(self.wait_body(("claude", "codex")))
            self.assertEqual((state, wait["status"], wait["reason"]), ("WAITING_FOR_PROVIDER", "ended" if reason else "waiting", reason))
        # An uncertain result stops as before, without any waiting record.
        self.plan(claude=LIMIT, codex={"error": "something odd"})
        _, state, wait = self.stop(self.wait_body(("claude", "codex")))
        self.assertEqual((state, wait), ("BLOCKED", None))

    def test_the_earliest_provider_decides_and_the_order_starts_again(self):
        self.plan(claude={"error": "You've hit your weekly limit · resets in 3d"}, codex={"error": "You've hit your usage limit. Try again at 3:00 PM."})
        task, _, wait = self.stop(self.wait_body(("claude", "codex")))
        self.assertEqual(wait["resume_at"], self.clock + 3 * HOUR + 60)
        self.plan(claude=LIMIT, codex={"write": "tests/new.txt"})
        self.tick(3.1)
        self.assertEqual((self.row(task)[0], self.names()), ("REVIEW_REQUIRED", ["claude", "codex", "claude", "codex"]))

    def test_three_waits_and_twenty_four_hours_are_the_limit(self):
        self.plan(claude=LIMIT)
        task, _, _ = self.stop()
        for count in (2, 3):
            self.tick(2.1); self.assertEqual(self.row(task)[1]["quota_wait"]["count"], count)
        self.tick(2.1)
        state, result = self.row(task)
        self.assertEqual((state, result["quota_wait"]["status"], result["quota_wait"]["reason"]), ("WAITING_FOR_PROVIDER", "ended", "quota_wait_limit"))
        self.tick(30); self.assertEqual(len(self.names()), 4)
        self.plan(claude={"error": "You've hit your weekly limit · resets in 3d"})
        self.assertEqual(self.stop()[2]["reason"], "quota_reset_after_limit")
        # A worker that comes back within the span still resumes; later it does not.
        self.plan(claude=LIMIT)
        early, late = self.stop()[0], self.stop()[0]
        with patch.object(self.store, "tasks", side_effect=lambda state=None: [{"id": early}] if state == "WAITING_FOR_PROVIDER" else []):
            self.clock += 20 * HOUR
            self.assertEqual(quota_wait.resume_due(self.store), [early])
        self.clock += 5 * HOUR
        self.assertEqual(quota_wait.resume_due(self.store), [])
        self.assertEqual(self.row(late)[1]["quota_wait"]["reason"], "quota_wait_expired")

    def test_a_resume_that_starts_too_late_does_not_run(self):
        """Independent review P2-1 and P2-2: also when the worker queued it in time, or never ran."""
        self.plan(claude=LIMIT)
        queued, unseen = self.stop()[0], self.stop()[0]
        self.assertEqual(inbox.pending(self.store), [])
        self.clock += 2.1 * HOUR
        with patch.object(self.store, "tasks", side_effect=lambda state=None: [{"id": queued}] if state == "WAITING_FOR_PROVIDER" else []):
            self.assertEqual(quota_wait.resume_due(self.store), [queued])
        self.clock += 72 * HOUR
        items = {item["task"]: item for item in inbox.pending(self.store)}
        for task in (queued, unseen):
            self.assertEqual((items[task]["reason"], set(items[task]["answers"])), ("quota_wait_expired", {"retry", "cancel"}))
        self.tick()
        for task in (queued, unseen):
            state, result = self.row(task)
            self.assertEqual((state, result["quota_wait"]["status"], result["quota_wait"]["reason"]), ("WAITING_FOR_PROVIDER", "ended", "quota_wait_expired"))
            self.assertEqual(self.store.get(task)["attempt"], 1)
        # A run that is started directly checks the limit too.
        self.plan(claude=LIMIT); direct = self.stop()[0]; self.clock += 2.1 * HOUR; quota_wait.resume_due(self.store); self.clock += 72 * HOUR
        Orchestrator(self.store, self.providers).run(direct)
        self.assertEqual(self.row(direct)[1]["quota_wait"]["reason"], "quota_wait_expired")
        self.assertEqual(len(self.names()), 3)

    def test_a_time_that_is_already_over_does_not_burn_the_waits(self):
        self.plan(claude={"error": "You've hit your session limit · resets 12pm"})
        self.clock += 300
        task, _, wait = self.stop()
        self.assertEqual((wait["basis"], wait["resume_at"]), ("passed", self.clock + 15 * 60))
        self.tick(0.26)
        wait = self.row(task)[1]["quota_wait"]
        self.assertEqual((wait["count"], wait["status"]), (2, "waiting"))
        self.assertGreater(wait["resume_at"], self.clock + 4 * HOUR)
        self.plan(claude={"error": "You've hit your session limit · resets in 1m"})
        self.assertEqual(self.stop()[2]["resume_at"], self.clock + 15 * 60)

    def test_the_existing_attempt_limit_still_applies(self):
        self.plan(claude=LIMIT)
        self.assertEqual(self.stop(self.wait_body(max_attempts=1))[2]["reason"], "execution_budget_exhausted")
        task, _, wait = self.stop(self.wait_body(max_attempts=2))
        self.assertEqual(wait["status"], "waiting")
        self.tick(2.1)
        self.assertEqual(self.row(task)[1]["quota_wait"]["reason"], "execution_budget_exhausted")

    def test_a_changed_workspace_goes_to_a_person(self):
        self.plan(claude={**LIMIT, "write": "tests/new.txt"})
        task, _, wait = self.stop()
        self.assertEqual(wait["status"], "waiting")
        tree = Path(self.store.get(task)["worktree"])
        (tree / "tests/new.txt").write_text("a person", encoding="utf-8")
        self.tick(2.1)
        state, result = self.row(task)
        self.assertEqual((state, result["quota_wait"]["reason"], len(self.names()), self.store.get(task)["attempt"]),
                         ("WAITING_FOR_PROVIDER", "quota_wait_workspace_changed", 1, 1))
        # The same check holds when the files change between queueing and the run.
        task, _, _ = self.stop()
        self.clock += 2.1 * HOUR
        self.assertEqual(quota_wait.resume_due(self.store), [task])
        (Path(self.store.get(task)["worktree"]) / "tests/new.txt").write_text("a person", encoding="utf-8")
        Orchestrator(self.store, self.providers).run(task)
        self.assertEqual((self.row(task)[1]["quota_wait"]["reason"], len(self.names())), ("quota_wait_workspace_changed", 2))

    def test_unfinished_files_stay_with_their_provider_unless_handover_is_on(self):
        self.plan(claude=LIMIT, codex={**LIMIT, "write": "tests/new.txt"})
        task, _, wait = self.stop(self.wait_body(("claude", "codex")))
        self.assertEqual((wait["status"], wait["provider_index"]), ("waiting", 1))
        self.plan(codex={})
        self.tick(2.1)
        self.assertEqual((self.row(task)[0], self.names()), ("REVIEW_REQUIRED", ["claude", "codex", "codex"]))
        self.plan(claude={**LIMIT, "write": "tests/new.txt"}, codex=LIMIT)
        self.assertEqual(self.stop(self.wait_body(("claude", "codex")))[2]["reason"], "partial_changes_require_review")
        task, _, wait = self.stop(self.wait_body(("claude", "codex"), continue_partial=True))
        self.assertEqual((wait["status"], wait["provider_index"]), ("waiting", 0))

    def test_a_person_can_pause_cancel_or_resume_a_waiting_task(self):
        self.plan(claude=LIMIT)
        paused, cancelled, resumed = (self.stop()[0] for _ in range(3))
        self.store.control(paused, "pause"); self.store.control(cancelled, "cancel")
        self.store.ready(resumed)
        (Path(self.store.get(resumed)["worktree"]) / "tests/mine.txt").write_text("x", encoding="utf-8")
        self.plan(claude={})
        self.tick(3)
        self.assertEqual([self.row(t)[0] for t in (paused, cancelled, resumed)], ["PAUSED", "CANCELLED", "REVIEW_REQUIRED"])
        self.assertEqual([self.row(t)[1]["quota_wait"]["reason"] for t in (paused, cancelled, resumed)],
                         ["pause_requested", "cancel_requested", "resumed_by_person"])

    def test_reset_times_are_read_only_from_known_formats(self):
        at = lambda *parts: datetime(*parts).timestamp()
        for text, expected in (
                ("You've hit your session limit · resets 3pm (Asia/Seoul)", at(2026, 12, 29, 15)),
                ("resets 1:50am (Asia/Tokyo)", at(2026, 12, 30, 1, 50)), ("resets 12am", at(2026, 12, 30)),
                ("hit your weekly limit · resets Jan 2, 1pm", at(2027, 1, 2, 13)), ("resets Dec 30 at 9:15am", at(2026, 12, 30, 9, 15)),
                ("You’ve hit your usage limit. Upgrade or try again at 3:45 PM.", at(2026, 12, 29, 15, 45)),
                ("try again at Jan 3rd, 2027 3:00 PM.", at(2027, 1, 3, 15)),
                ("Individual quota reached. Resets in 157h40m21s.", self.clock + 157 * HOUR + 40 * 60 + 21),
                ("resets 11:55am", at(2026, 12, 29, 11, 55)), ("resets 3pm, or resets 5pm", at(2026, 12, 29, 17)),
                ("Try again in 2 days 3 hours 5 minutes.", self.clock + 51 * HOUR + 300), ("resets in 2 hr 5 min", self.clock + 2 * HOUR + 300),
                ("resets 3pm (UTC)", None), ("try again at 3:00 PM UTC", None), ("resets 3pm PST", None), ("resets 3pm PT", None), ("resets 3pm AEST", None), ("try again later", None), ("resets 25pm", None), ("resets Feb 30, 1pm", None),
                ("resets soon", None), ("try again at Jan 3rd, 2020 3:00 PM", None), ("the reset time is 3pm", None)):
            with self.subTest(text=text):
                if "UTC" in text:
                    parsed = datetime.fromtimestamp(quota_wait.parse_reset(text), timezone.utc)
                    self.assertEqual((parsed.hour, parsed.minute), (15, 0))
                else:
                    self.assertEqual(quota_wait.parse_reset(text), expected)
        self.assertEqual(quota_wait.parse_reset("resets 11:58pm", at(2026, 12, 30, 0, 3)), at(2026, 12, 29, 23, 58))

    # -- inbox ---------------------------------------------------------------

    def cli(self, *arguments):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["inbox", *arguments], workspace=self.root)
        return code, json.loads(output.getvalue())

    def test_the_inbox_lists_only_decisions(self):
        self.plan(claude=LIMIT)
        waiting = self.stop()[0]
        stopped = self.stop(self.body(("claude",), max_attempts=2))[0]
        self.plan(claude={"write": "tests/new.txt"})
        review = self.stop(self.body(("claude",)))[0]
        paused = self.body(); self.store.create(paused); self.store.control(paused["task_id"], "pause")
        queued = self.body(); self.store.create(queued)
        before = self.store.events()
        code, shown = self.cli()
        self.assertEqual(self.store.events(), before)
        items = {item["task"]: item for item in shown["pending"]}
        self.assertEqual((code, set(items)), (0, {stopped, review}))
        self.assertNotIn(waiting, items)
        self.assertEqual((items[stopped]["reason"], set(items[stopped]["answers"])), ("provider_chain_exhausted", {"retry", "cancel"}))
        self.assertEqual((items[review]["changed_files"], items[review]["validation_passed"], items[review]["checks"][0]["exit_code"]), (["tests/new.txt"], True, 0))
        self.assertEqual((set(items[review]["answers"]), items[review]["unavailable"]), ({"cancel"}, {"approve": "independent_review_required"}))

    def test_an_answer_is_recorded_and_applies_once(self):
        self.plan(claude=LIMIT)
        task = self.stop(self.body(("claude",), max_attempts=2))[0]
        item, = inbox.pending(self.store)
        code, result = self.cli("--task", task, "--answer", "retry", "--token", item["token"], "--by", "operator")
        self.assertEqual((code, result["state"]), (0, "READY"))
        event = [e for e in self.store.events(task) if e["kind"] == "decision"]
        self.assertEqual([(e["body"]["answer"], e["body"]["by"]) for e in event], [("retry", "operator")])
        self.assertGreater(event[0]["at"], 0)
        for answer in ("retry", "cancel"):
            with self.assertRaisesRegex(HarnessError, "no_decision_required"): inbox.answer(self.store, task, answer, item["token"], "operator")
        self.assertEqual(self.row(task)[0], "READY")

    def test_a_state_that_changed_after_showing_is_refused(self):
        self.plan(claude=LIMIT)
        task = self.stop(self.body(("claude",), max_attempts=3))[0]
        item, = inbox.pending(self.store)
        (Path(self.store.get(task)["worktree"]) / "tests/later.txt").write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(HarnessError, "state_changed_since_shown"): inbox.answer(self.store, task, "retry", item["token"], "operator")
        item, = inbox.pending(self.store)
        real = self.store.ready
        def raced(*args, **kwargs):  # another answer lands between the check and the write
            self.store.control(task, "cancel"); return real(*args, **kwargs)
        with patch.object(self.store, "ready", side_effect=raced), self.assertRaises(HarnessError):
            inbox.answer(self.store, task, "retry", item["token"], "operator")
        self.assertEqual(self.row(task)[0], "CANCELLED")
        self.assertFalse([e for e in self.store.events(task) if e["kind"] == "decision"])

    def test_answers_that_do_not_fit_are_refused(self):
        self.plan(claude=LIMIT)
        task = self.stop(self.body(("claude",), max_attempts=1))[0]
        item, = inbox.pending(self.store)
        self.assertEqual((set(item["answers"]), item["unavailable"]), ({"cancel"}, {"retry": "execution_budget_exhausted"}))
        give = lambda choice, by="operator": inbox.answer(self.store, task, choice, item["token"], by)
        for call, error in ((lambda: give("retry"), "execution_budget_exhausted"), (lambda: give("approve"), "answer_not_available"),
                            (lambda: give("merge"), "unknown_answer"), (lambda: give("cancel", "a person"), "invalid_identifier")):
            with self.assertRaisesRegex(HarnessError, error): call()
        self.assertEqual(self.cli("--task", task, "--answer", "cancel")[1]["error"], "inbox_answer_requires_task_token_by")
        self.assertEqual(give("cancel")["state"], "CANCELLED")
        self.assertEqual(inbox.pending(self.store), [])

    def test_approval_keeps_its_evidence_and_never_merges(self):
        self.plan(claude={"write": "tests/new.txt"})
        task = self.stop(self.body(("claude",)))[0]
        with self.store.tx() as c:  # evidence that only looks complete
            row = json.loads(self.store.row(c, task)["result"]); row.update(review_evidence={"x": 1}, integration_evidence={"x": 1})
            c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (json.dumps(row), task))
        item, = inbox.pending(self.store)
        self.assertIn("approve", item["answers"])
        head = git(self.root, "rev-parse", "HEAD")
        code, result = self.cli("--task", task, "--answer", "approve", "--token", item["token"], "--by", "operator")
        self.assertEqual((code, result["error"]), (2, "independent_review_required"))
        # With proof accepted, the approval only completes the Task.
        with patch("baton.evidence.approval_proof", return_value={}), patch("baton.evidence.validate_member_records"):
            with self.store.tx() as c:
                row["integration_evidence"] = {"members": {}}
                c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (json.dumps(row), task))
            item, = inbox.pending(self.store)
            self.assertEqual(inbox.answer(self.store, task, "approve", item["token"], "operator")["state"], "COMPLETED")
        self.assertEqual(git(self.root, "rev-parse", "HEAD"), head)
        self.assertEqual([e["body"]["answer"] for e in self.store.events(task) if e["kind"] == "decision"], ["approve"])

    def test_a_dead_worker_is_recovered_only_by_answer(self):
        body = self.body(("claude",), max_attempts=1); self.store.create(body); task = body["task_id"]
        self.store.claim(task)
        self.assertEqual(inbox.pending(self.store), [])  # this process is alive
        gone = subprocess.Popen([sys.executable, "-c", ""]); gone.wait()
        with self.store.tx() as c: c.execute("UPDATE managed_tasks SET pid=? WHERE id=?", (gone.pid, task))
        item, = inbox.pending(self.store)
        self.assertEqual((item["reason"], set(item["answers"])), ("worker_stopped", {"recover", "cancel"}))
        inbox.answer(self.store, task, "recover", item["token"], "operator")
        item, = inbox.pending(self.store)  # no attempt is left, so only cancelling remains
        self.assertEqual((item["state"], item["reason"], set(item["answers"])), ("READY", "execution_budget_exhausted", {"cancel"}))

    def test_a_cancel_the_dead_worker_never_applied_can_be_finished(self):
        body = self.body(("claude",)); self.store.create(body); task = body["task_id"]
        lease = self.store.claim(task)["lease"]; self.store.control(task, "cancel")
        gone = subprocess.Popen([sys.executable, "-c", ""]); gone.wait()
        with self.store.tx() as c: c.execute("UPDATE managed_tasks SET pid=? WHERE id=?", (gone.pid, task))
        item, = inbox.pending(self.store)
        self.assertEqual(item["requested"], "cancel")
        self.assertEqual(inbox.answer(self.store, task, "cancel", item["token"], "operator")["state"], "CANCELLED")
        self.assertIsNone(self.store.get(task)["lease"])
        self.assertEqual(inbox.pending(self.store), [])
        with self.assertRaisesRegex(HarnessError, "stale_lease"): self.store.update(task, lease, "RUNNING")

    def test_tasks_no_worker_can_start_are_shown(self):
        first = self.body(("claude",)); self.store.create(first)
        second = {**self.body(("claude",)), "depends_on": [first["task_id"]]}; self.store.create(second)
        self.assertEqual(inbox.pending(self.store), [])
        self.store.control(first["task_id"], "cancel")
        item, = inbox.pending(self.store)
        self.assertEqual((item["task"], item["reason"], set(item["answers"])), (second["task_id"], "dependency_cancelled", {"cancel"}))
        with self.store.tx() as c: c.execute("UPDATE managed_tasks SET state='RETRYING' WHERE id=?", (first["task_id"],))
        self.assertEqual({i["task"]: set(i["answers"]) for i in inbox.pending(self.store)}, {first["task_id"]: {"retry", "cancel"}})


for _name in dir(chain_tests.ProviderChainTests):
    if _name.startswith("test_") and _name not in vars(QuotaWaitTests):
        setattr(QuotaWaitTests, _name, None)
