"""LOUNGE-WORK-001 REQ-01: the overview and the report box. No model is called and no window is opened."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from baton import inbox, lounge_folder, lounge_home, lounge_keys
from baton.lounge_projects import ProjectError, Registry
from baton.lounge_server import classify
from baton.lounge_session import READ, WRITE
from baton.lounge_setup import SetupError
from baton.lounge_work import STATE_DIR, LoungeWork, is_running
from baton.managed import ManagedStore
from baton.quota_window import QuotaWindow
from baton.runtime import execution_lock, lock_held
from tests import test_group

ROOT = Path(__file__).resolve().parents[1]


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


class WorkCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="lounge-work-", ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        lounge = self.tmp / "lounge"
        lounge.mkdir()
        self.registry = Registry(lounge)
        self.opened = []
        self.work = LoungeWork(self.registry, console=lambda argv, cwd, env_remove=(): self.opened.append((argv, cwd, env_remove)))

    def project(self, name):
        root = self.tmp / name
        (root / "src").mkdir(parents=True)
        (root / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
        (root / ".gitignore").write_text(".local_runtime/\n", encoding="utf-8")
        git(root, "init", "-q", "-b", "main")
        git(root, "add", ".")
        git(root, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "base")
        return root, self.registry.register(str(root))["project_id"]

    def task(self, root, name, state=None, **result):
        store = ManagedStore(root / STATE_DIR, root)
        store.create({"task_id": name, "objective": "목표 " + name, "scope": {"allowed_paths": ["src/a.py"]},
                      "acceptance_criteria": ["AC1"], "execution": {"providers": [{"provider": "claude"}]},
                      "validation": [{"argv": ["python", "-m", "unittest"], "acs": ["AC1"]}]})
        if state:
            with store.tx() as c:
                c.execute("UPDATE managed_tasks SET state=?,result=? WHERE id=?", (state, json.dumps(result), name))
        return store

    def refused(self, code, work, *args):
        with self.assertRaises(SetupError) as caught:
            work(*args)
        self.assertEqual(caught.exception.code, code)
        return caught.exception


class OverviewTests(WorkCase):
    def test_every_project_is_listed_with_open_decisions_first_and_nothing_is_created(self):
        empty, _ = self.project("빈 프로젝트")
        busy, _ = self.project("바쁜 프로젝트")
        self.task(busy, "T1", "BLOCKED", reason="validation_failed")
        self.task(busy, "T2")
        rows = self.work.overview()["projects"]
        self.assertEqual([(r["name"], r["record"], r["decisions"], r["running"], r["queued"], r["worker"]) for r in rows],
                         [("바쁜 프로젝트", "ok", 1, 0, 1, False), ("빈 프로젝트", "none", None, None, None, None)])
        self.assertFalse((empty / ".local_runtime").exists())

    def test_the_home_page_reads_notices_and_due_times_from_the_records(self):
        first, first_id = self.project("first")
        second, _ = self.project("second")
        store = self.task(first, "T1", "BLOCKED", reason="validation_failed")
        self.task(first, "T2", "WAITING_FOR_PROVIDER", quota_wait={"status": "waiting", "resume_at": 2e9, "first_stopped_at": 2e9})
        other = self.task(second, "T3", "COMPLETED")
        with store.tx() as c:
            store.event(c, "T1", "PAUSED", {"reason": "checkpoint"})
            store.event(c, "T1", "BLOCKED", {"reason": "validation_failed"})
            store.event(c, "T1", "PLANNING")
        with other.tx() as c:
            other.event(c, "T3", "COMPLETED", {"reviewer": "me"})
        seen = self.work.overview()
        self.assertEqual([(n["project"], n["name"], n["state"], n["reason"], n["open"]) for n in seen["notices"]],
                         [("first", "T1", None, "validation_failed", True), ("second", "T3", "COMPLETED", None, False),
                          ("first", "T1", "PAUSED", "checkpoint", False)])
        self.assertTrue(all(n["at"] for n in seen["notices"]))
        self.assertEqual(seen["schedule"], [{"project_id": first_id, "project": "first", "kind": "resume", "name": "T2", "at": 2e9}])
        self.assertEqual(seen["quota"], "off")
        self.assertFalse((self.tmp / "quota_window.sqlite3").exists())
        self.assertNotIn("notices", seen["projects"][0])

    def test_the_daily_quota_times_are_the_next_ones(self):
        now = datetime(2026, 12, 31, 0, 0, tzinfo=timezone.utc)  # 09:00 in Korea, between the two times
        window = QuotaWindow(self.tmp / "home", clock=lambda: now, env={})
        self.assertEqual(lounge_home.quota(self.tmp, window), {"state": "off", "items": []})
        window.configure(enabled=True)
        found = lounge_home.quota(self.tmp, window)
        self.assertEqual(found["state"], "trial")
        self.assertEqual([(datetime.fromtimestamp(i["at"], timezone.utc).isoformat(), i["today"]) for i in found["items"]],
                         [("2026-12-31T22:00:00+00:00", {"claude": "MISSING", "codex": "MISSING"}), ("2026-12-31T03:05:00+00:00", {})])
        window.config_path.write_text("[]", encoding="utf-8")
        self.assertEqual(lounge_home.quota(self.tmp, window)["state"], "unreadable")

    def test_one_unreadable_record_does_not_hide_the_others(self):
        broken, _ = self.project("broken")
        good, _ = self.project("good")
        (broken / STATE_DIR).mkdir(parents=True)
        (broken / STATE_DIR / "state.sqlite3").write_bytes(b"not a database" * 100)
        self.task(good, "T1")
        self.assertEqual({r["name"]: (r["record"], r["decisions"]) for r in self.work.overview()["projects"]},
                         {"broken": ("unreadable", None), "good": ("ok", 0)})

    def test_a_running_worker_is_seen_without_taking_its_lock(self):
        root, _ = self.project("p")
        self.task(root, "T1")
        self.assertFalse(lock_held(root, "worker", "parallel"))
        self.assertFalse((root / ".local_runtime" / "baton-locks").exists())
        # Another process holds it, as a worker would.
        code = ("import sys; from pathlib import Path; from baton.runtime import execution_lock\n"
                "with execution_lock(Path(sys.argv[1]), 'worker', 'parallel'): print('held', flush=True); sys.stdin.read()")
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        with subprocess.Popen([sys.executable, "-c", code, str(root)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as child:
            self.assertEqual(child.stdout.readline().strip(), b"held")
            self.assertTrue(self.work.overview()["projects"][0]["worker"])
            child.stdin.close()
        self.assertFalse(self.work.overview()["projects"][0]["worker"])
        with execution_lock(root, "worker", "parallel"):
            pass  # looking did not keep it


    def test_a_delegated_task_counts_as_running_without_a_local_process(self):
        local = {"lease": "x", "pid": None, "task": {"execution": {"runtime": "local"}}}
        orca = {"lease": "x", "pid": None, "task": {"execution": {"runtime": "orca"}}}
        self.assertEqual([is_running(local), is_running(orca), is_running({**orca, "lease": None})], [False, True, False])


class PageTests(unittest.TestCase):
    """The shipped page scripts on an offline DOM."""

    HARNESS = r"""
const assert = require("node:assert/strict"), fs = require("node:fs"), vm = require("node:vm");
class Element {
  children = []; events = {}; dataset = {}; value = ""; hidden = true; textContent = "";
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener(name, fn) { this.events[name] = fn; }
  fire(name) { return this.events[name]?.({preventDefault() {}}); }
}
const read = name => fs.readFileSync("src/baton/static/" + name, "utf8");
const nodes = Object.fromEntries([...read("lounge.html").matchAll(/id="([^"]+)"/g)].map(m => [m[1], new Element()]));
const rows = ["A", "B"].map(id => ({name: id, project_id: id, path: "/" + id, state: "active", record: "ok", decisions: 1, running: 0, queued: 0, worker: false}));
const settings = {last_selected: "A"}, requests = [], timers = [];
const reply = (status, data) => ({ok: status === 200, status, json: async () => data});
const entry = {task: "T1", state: "BLOCKED", reason: "author_question", objective: "o", question: "q", attempt: 1, max_attempts: 2, changed_files: null,
  answers: {answer: "글로 답"}, unavailable: {}, token: "t"};
const report = {record: "ok", by: "me", pending: [entry], pending_experiments: [], tasks: [], groups: [], tasks_hidden: 0};
const now = Date.now() / 1000, home = {projects: rows, quota: "off",
  notices: [{project_id: "B", project: "B", kind: "task", name: "T9", state: null, reason: "author_question", at: now - 300, open: true},
    {project_id: "A", project: "A", kind: "group", name: "G1", state: "COMPLETED", reason: null, at: now - 7200, open: false}],
  schedule: [{project_id: "A", project: "A", kind: "resume", name: "T3", at: now + 60}, {kind: "quota", at: now + 90000, providers: ["codex"], today: {codex: "SENT"}}]};
let respond = async (path, opts) => path === "/api/projects" ? reply(200, {projects: rows, settings}) : path === "/api/overview" ? reply(200, home)
  : path.endsWith("/report") ? reply(200, report) : reply(404, {error: "x"});
const flush = async () => { for (let i = 0; i < 5; i++) await new Promise(r => setImmediate(r)); };
const all = node => [node, ...(node.children || []).flatMap(all)];
const find = (id, text) => all(nodes[id]).find(e => e.textContent === text);
const context = vm.createContext({window: {location: {search: ""}}, URLSearchParams, setTimeout, setInterval: fn => timers.push(fn),
  document: {getElementById: id => nodes[id], createElement: () => new Element(), addEventListener() {}},
  sessionStorage: {getItem: () => "proof", removeItem() {}},
  fetch: async (path, opts) => { requests.push(path); return respond(path, opts); }});
for (const name of ["lounge.js", "words.js", "lounge-work.js", "lounge-home.js"]) vm.runInContext(read(name), context);
"""

    def page(self, script):
        done = subprocess.run(["node", "-"], input=self.HARNESS + "(async () => { await flush();" + script
                              + "\nconsole.log('completed'); })().catch(e => { console.error(e); process.exitCode = 1; });",
                              cwd=ROOT, capture_output=True, encoding="utf-8", timeout=120)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "completed"), done.stderr)

    def test_a_refresh_that_was_on_its_way_does_not_erase_an_answer(self):
        self.page(r"""
await nodes["menu-report"].fire("click"); await flush();
let release;
const before = respond;
respond = (path, opts) => path.endsWith("/report") ? new Promise(r => { release = () => r(reply(200, report)); }) : before(path, opts);
timers[0]();
find("report-items", "답하기").fire("click");
const field = all(nodes["report-items"]).find(e => e.maxLength === 2000);
field.value = "쓰던 답";
release(); await flush();
assert.ok(all(nodes["report-items"]).includes(field));
""")

    def test_lost_tests_are_shown_with_the_decision(self):
        self.page(r"""
report.pending[0].lost_tests = {message: "테스트가 줄었습니다", lines: ["tests/test_a.py: 없어진 테스트 1개"]};
await nodes["menu-report"].fire("click"); await flush();
const shown = all(nodes["report-items"]).map(e => e.textContent);
assert.ok(shown.includes("주의: 테스트가 줄었습니다") && shown.includes("tests/test_a.py: 없어진 테스트 1개"));
""")

    def test_a_session_offers_a_survey_only_without_a_task(self):
        self.page(r"""
vm.runInContext(read("lounge-session.js"), context);
const ai = {ai: "claude", title: "Claude", models: [], model: null, efforts: [], effort: null};
const before = respond;
respond = (path, opts) => path.endsWith("/session-options")
  ? reply(200, {project_id: "A", ais: [ai], purposes: {new: "새 대화", research: "리서치", models: "모델 조사", continue: "이어서 작업", decide: "내 결정 전달"},
      about: {research: {text: "조사합니다", skills: [{name: "deep-research", does: "찾기", when: "항상"}]}}}) : before(path, opts);
const shown = () => nodes["session-purpose"].children.map(e => e.value);
await context.window.batonLounge.show("session"); await flush();
assert.deepEqual(shown(), ["new", "research", "models"]);
assert.equal(nodes["session-explain"].hidden, true);
nodes["session-purpose"].value = "research"; nodes["session-purpose"].fire("change");
assert.deepEqual([nodes["session-explain"].hidden, nodes["session-explain-text"].textContent, nodes["session-skills"].children.map(e => e.textContent)],
  [false, "조사합니다", ["deep-research: 찾기. 쓰는 때: 항상."]]);
await nodes["menu-report"].fire("click"); await flush();
find("report-items", "내 결정 전달").fire("click"); await flush();
assert.deepEqual([shown(), nodes["session-purpose"].value], [["continue", "decide"], "decide"]);
assert.equal(nodes["session-explain"].hidden, true);
""")

    def test_the_home_page_shows_notices_and_what_is_due_and_leads_to_them(self):
        self.page(r"""
rows[1].queued = 2;
const said = id => all(nodes[id]).map(e => e.textContent).filter(Boolean).join(" | ");
await nodes["menu-home"].fire("click"); await flush();
assert.ok(said("home-notices").includes("B | T9: 작성 AI가 질문했습니다 | 5분 전 | 결정하기"));
assert.ok(said("home-notices").includes("G1 (묶음): 완료 | 2시간 전 | 보기"));
assert.ok(said("home-schedule").includes("A의 T3: 한도가 풀리면 이어서 실행"));
assert.ok(said("home-schedule").includes("구독 한도 시간 맞추기 (Codex), 오늘 결과: Codex 보냄"));
assert.ok(said("home-schedule").includes("B: 기다리는 작업 2건, 동시 실행 창이 꺼져 있음"));
assert.ok(nodes["home-quota"].textContent.includes("꺼져 있습니다"));
const before = respond;
respond = (path, opts) => path === "/api/select" ? (settings.last_selected = "B", reply(200, {})) : before(path, opts);
await find("home-notices", "결정하기").fire("click"); await flush();
assert.equal(nodes["view-report"].hidden, false);
assert.ok(requests.some(p => p.includes("/B/report")));
assert.ok(!requests.some(p => p.includes("/A/report")));
await nodes["go-session"].fire("click"); await flush();
assert.equal(nodes["view-session"].hidden, false);
assert.equal(requests.filter(p => p === "/api/keys").length, 1);  // started once, with the page
""")

    def test_a_project_that_cannot_be_selected_does_not_open_another_ones_report(self):
        self.page(r"""
await flush();
const before = respond;
respond = (path, opts) => path === "/api/select" ? reply(404, {error: "project_not_found"}) : before(path, opts);
await all(nodes["home-projects"].children[1]).find(e => e.events.click).fire("click"); await flush();
assert.equal(requests.filter(p => p.endsWith("/report")).length, 0);
assert.equal(nodes["view-report"].hidden, true);
assert.ok(nodes.message.textContent);
""")


    def test_the_plan_of_a_group_is_shown_and_answered_as_a_group(self):
        self.page(r"""
report.pending = [];
report.groups = [{group: "G", status: "planned", paused: false, reason: "group_plan_ready", where: null, objective: "o", runs: 0, run_limit: 6, run_limit_after: null,
  plan: [{task: "G-a", objective: "write a", acceptance_criteria: ["AC1"], depends_on: [], allowed_paths: ["src/a.py"], checks: [["python", "-m", "unittest"]], ai: ["claude opus medium"], reviewers: ["codex"]}],
  final_checks: [["python", "-m", "unittest"]], cancels: [], stopped_tasks: [], tasks: [], changed_files: [], changed_file_count: 0, changed_tests: [], branch: null, final: null,
  whole_review_impossible: false, answers: {accept_plan: "계획대로 실행", cancel: "취소"}, unavailable: {}, token: "t"}];
const sent = [], before = respond;
respond = (path, opts) => path.endsWith("/answer") ? (sent.push(JSON.parse(opts.body)), reply(200, {group: "G", answer: "accept_plan"})) : before(path, opts);
await nodes["menu-report"].fire("click"); await flush();
assert.ok(all(nodes["report-items"]).some(e => e.textContent.includes("나눈 작업 G-a: write a") && e.textContent.includes("src/a.py")));
assert.ok(nodes["report-title"].textContent.includes("1건"));
find("report-items", "계획 승인").fire("click");
await find("report-items", "계획 승인 확정").fire("click"); await flush();
assert.deepEqual(sent, [{group: "G", answer: "accept_plan", token: "t"}]);
""")


class ReportTests(WorkCase):
    def test_a_group_waits_in_the_report_and_is_answered_through_the_inbox(self):
        fixture = test_group.GroupTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.create(test_group.item("a"), test_group.item("b"))
        project = self.registry.register(str(fixture.root))["project_id"]
        self.work.store = lambda root: fixture.store  # the fixture keeps its record elsewhere
        self.registry.set_answer_name("me")
        self.assertEqual(self.work.overview()["projects"][0]["decisions"], 1)
        shown = self.work.report(project)["groups"][0]
        self.assertEqual(shown["reason"], "group_plan_ready")
        self.work.answer(project, {"group": "G", "answer": "cancel", "token": shown["token"]})
        self.assertEqual(self.work.overview()["projects"][0]["decisions"], 0)

    def test_the_report_is_the_inbox_and_an_answer_goes_through_it(self):
        root, project = self.project("p")
        store = self.task(root, "T1", "BLOCKED", reason="validation_failed",
                          validation=[{"argv": ["python", "-m", "unittest"], "exit_code": 1, "test_count": 3}])
        shown = self.work.report(project)
        self.assertEqual(shown["pending"], inbox.pending(store))
        item = shown["pending"][0]
        self.assertEqual((item["reason"], item["checks"][0]["exit_code"]), ("validation_failed", 1))
        body = {"task": "T1", "answer": "retry", "token": item["token"]}
        self.refused("answer_name_required", self.work.answer, project, body)
        self.refused("answer_name_invalid", self.work.set_name, {"name": "이름 with space"})
        self.work.set_name({"name": "operator"})
        with patch("baton.inbox.respond", side_effect=inbox.respond) as respond:
            self.assertEqual(self.work.answer(project, body)["state"], "READY")
        self.assertEqual(respond.call_args.kwargs["by"], "operator")
        self.assertEqual([e["body"]["by"] for e in store.events("T1") if e["kind"] == "decision"], ["operator"])

    def test_a_state_that_changed_after_it_was_shown_is_refused(self):
        root, project = self.project("p")
        store = self.task(root, "T1", "BLOCKED", reason="validation_failed")
        self.work.set_name({"name": "operator"})
        token = self.work.report(project)["pending"][0]["token"]
        with store.tx() as c:
            c.execute("UPDATE managed_tasks SET attempt=1 WHERE id='T1'")
        error = self.refused("state_changed_since_shown", self.work.answer, project, {"task": "T1", "answer": "cancel", "token": token})
        self.assertEqual(error.status, 409)
        self.assertEqual(store.get("T1")["state"], "BLOCKED")

    def test_only_the_fields_of_an_answer_are_taken(self):
        root, project = self.project("p")
        self.task(root, "T1", "BLOCKED")
        self.work.set_name({"name": "operator"})
        for body in ({}, {"task": "T1", "answer": "cancel"}, {"answer": "cancel", "token": "x"},
                     {"task": "T1", "experiment": "E", "answer": "cancel", "token": "x"},
                     {"task": "T1", "answer": "cancel", "token": "x", "by": "someone"}, {"task": 1, "answer": "cancel", "token": "x"}):
            with self.subTest(body=body):
                self.refused("bad_request", self.work.answer, project, body)

    def test_a_project_without_a_record_stays_without_one(self):
        root, project = self.project("p")
        self.assertEqual(self.work.report(project)["record"], "none")
        self.work.set_name({"name": "operator"})
        self.refused("unknown_task", self.work.answer, project, {"task": "T1", "answer": "cancel", "token": "x"})
        self.assertFalse((root / ".local_runtime").exists())
        with self.assertRaises(ProjectError):
            self.work.report("no-such-project")

    def key_page(self, code):
        page = lounge_keys.KeyPage([sys.executable, "-c", code])
        self.addCleanup(page.close)
        self.work.keys = page
        return page

    def test_the_key_page_is_one_process_that_ends_with_the_lounge(self):
        page = self.key_page("import json, sys; print(json.dumps({'url': sys.argv[1] + '/keys'}), flush=True); sys.stdin.read()")
        self.assertEqual(self.work.open_keys("http://x"), {"url": "http://x/keys"})
        process = page.process
        self.work.open_keys("http://x")
        self.assertIs(page.process, process)
        page.close()
        self.assertEqual(process.returncode, 0)
        self.work.open_keys("http://x")  # a page that ended is started again
        self.assertIsNot(page.process, process)

    def test_a_key_page_that_cannot_start_says_why(self):
        for code, expected in (('print(\'{"error": "credentials_extra_required"}\')', "credentials_extra_required"),
                               ("print('no')", "keys_unavailable"), ("raise SystemExit(1)", "keys_unavailable")):
            with self.subTest(code=code):
                self.key_page(code)
                self.refused(expected, self.work.open_keys, "http://x")
        with patch.dict(sys.modules, {"baton.credential_server": None}), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(lounge_keys.main(["http://x"]), 2)
        self.assertEqual(json.loads(output.getvalue()), {"error": "credentials_extra_required"})

    def test_the_key_page_stops_by_its_lifeline(self):
        class Handler(BaseHTTPRequestHandler):
            pass
        thread = threading.Thread(target=lounge_keys.serve, args=(ThreadingHTTPServer(("127.0.0.1", 0), Handler), lambda: None), daemon=True)
        thread.start()
        thread.join(10)
        self.assertFalse(thread.is_alive())

    def test_the_folder_window_starts_at_the_default_folder(self):
        starts = []
        self.work.picker = lambda start, stopping: starts.append(start) or None
        self.assertEqual(self.work.choose_folder(), {"path": None})
        folder = os.path.realpath(self.tmp)
        self.registry.set_default_folder(folder)
        self.work.choose_folder()
        self.assertEqual([os.path.normcase(s) for s in starts], [os.path.normcase(s) for s in (str(Path.home()), folder)])

    def test_the_answer_of_the_folder_window(self):
        def window(code):
            return subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
        self.assertEqual(lounge_folder._answer(window('print(\'{"path": "x"}\')'), lambda: False), "x")
        self.assertIsNone(lounge_folder._answer(window('print(\'{"path": null}\')'), lambda: False))
        for code in ("raise SystemExit(1)", "print('{}')", "print('x')"):
            with self.subTest(code=code):
                self.refused("folder_window_unavailable", lounge_folder._answer, window(code), lambda: False)
        waiting = window("import time; time.sleep(60)")
        self.refused("lounge_stopping", lounge_folder._answer, waiting, lambda: True)
        self.assertIsNotNone(waiting.returncode)

    def test_only_one_folder_window_at_a_time(self):
        with lounge_folder._open, patch.object(lounge_folder.os, "name", "nt"):
            self.refused("folder_window_open", lounge_folder.pick_folder, "x")

    def test_the_folder_window_is_on_top_and_prints_a_native_path(self):
        dialog = Mock(askdirectory=Mock(side_effect=["a/b", ""]))
        root = Mock(**{"winfo_screenwidth.return_value": 900, "winfo_screenheight.return_value": 800})
        toolkit = Mock(Tk=Mock(return_value=root), filedialog=dialog)
        output = io.StringIO()
        with patch.dict(sys.modules, {"tkinter": toolkit, "tkinter.filedialog": dialog, "ctypes": Mock()}), \
                contextlib.redirect_stdout(output):
            lounge_folder.main(["start"])
            lounge_folder.main(["start"])
        self.assertEqual([json.loads(line)["path"] for line in output.getvalue().splitlines()], [os.path.join("a", "b"), None])
        root.attributes.assert_called_with("-alpha", 0.0, "-topmost", True)
        self.assertEqual(dialog.askdirectory.call_args.kwargs["initialdir"], "start")

    def test_routes(self):
        self.assertEqual(classify("POST", "/api/folder"), (WRITE, "choose_folder"))
        self.assertEqual(classify("GET", "/api/overview"), (READ, "overview"))
        self.assertEqual(classify("GET", "/api/projects/x/report"), (READ, "report"))
        self.assertEqual(classify("POST", "/api/projects/x/answer"), (WRITE, "answer"))
        self.assertIsNone(classify("POST", "/api/projects/x/report"))

    def test_the_lounge_says_what_the_dashboard_says(self):
        def words(name, start):
            text = (ROOT / "src/baton/static" / name).read_text(encoding="utf-8")
            body = re.search(re.escape(start) + r"(\{.*?\n\s*\});\n", text, re.S).group(1)
            return re.sub(r"\s+", " ", body)
        self.assertEqual(words("words.js", "window.batonWords = "), words("dashboard.js", "const words = "))


if __name__ == "__main__":
    unittest.main()
