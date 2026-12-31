"""Loopback lounge HTTP cases S1–S5 and HTTP-level A, L10, L11 and L25 (Spec AC-02/03/04).

Servers run in-process on ``port=0`` with a temporary data home, except the replacement
server of L11, which the real launcher starts as a test-owned process and stops in cleanup.
Model, installation and network calls beyond 127.0.0.1: 0.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import warnings
from pathlib import Path
from unittest import mock

from baton import lounge_launcher as launcher
from baton import lounge_server as server_module
from baton.lounge_launcher import Limits, Lounge, LoungePaths
from baton.lounge_session import LAUNCH_TOKEN_LIMIT

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PROOF = re.compile(r"[0-9a-f]{8}\.[A-Za-z0-9_-]{43}")
BASE_PYTHON = getattr(sys, "_base_executable", sys.executable) or sys.executable


def call(port, method, path, *, headers=(), body=None, host=None, raw=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        connection.putheader("Host", host or f"127.0.0.1:{port}")
        for name, value in headers:
            connection.putheader(name, value)
        data = raw if raw is not None else (json.dumps(body).encode("utf-8") if body is not None else b"")
        if data or method == "POST":
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Content-Length", str(len(data)))
        connection.endheaders(data)
        response = connection.getresponse()
        payload = response.read()
        return response.status, response.getheaders(), payload
    finally:
        connection.close()


class LoungePageTests(unittest.TestCase):
    """Run the shipped handlers with an offline DOM and controlled response promises."""

    HARNESS = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
class Element {
  children = []; events = {}; dataset = {}; value = ""; hidden = true; textContent = "";
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener(name, fn) { this.events[name] = fn; }
  fire(name) { return this.events[name]?.({preventDefault() {}}); }
}
const html = fs.readFileSync("src/baton/static/lounge.html", "utf8");
const nodes = Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m => [m[1], new Element()]));
const projects = ["project-A", "project-B"].map(project_id => ({
  name: project_id, project_id, path: "/" + project_id, state: "reconnect_required"
}));
const requests = [];
const stored = new Map([["baton.lounge.proof", "restored-tab"]]);
const ok = data => ({ok: true, status: 200, json: async () => data});
const mismatch = {ok: false, status: 409, json: async () => ({error: "identity_mismatch"})};
let respond = async path => path === "/api/projects" ? ok({projects, settings: {}}) : mismatch;
const flush = () => new Promise(resolve => setImmediate(resolve));
const rowButton = (row, text) => nodes.projects.children[row].children.find(e => e.textContent === text);
vm.runInNewContext(fs.readFileSync("src/baton/static/lounge.js", "utf8"), {
  window: {location: {search: ""}}, URLSearchParams,
  document: {getElementById: id => nodes[id], createElement: () => new Element()},
  sessionStorage: {getItem: k => stored.get(k), removeItem: k => stored.delete(k)},
  fetch: async (path, opts) => {
    requests.push({path, body: opts.body && JSON.parse(opts.body)});
    return respond(path, opts);
  }
});
"""

    def page(self, script):
        done = subprocess.run(["node", "-"], input=self.HARNESS + "\n(async () => { await flush();\n"
                              + script + "\nconsole.log('completed'); })().catch(e => { console.error(e); process.exitCode = 1; });",
                              cwd=ROOT, capture_output=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "completed", "page assertions did not finish")

    def test_confirmation_tracks_visible_project_destination_edit_selection_and_cancel(self):
        self.page(r"""
const path = nodes["register-path"], yes = nodes["reconnect-confirm-yes"];
path.value = "/first";
await rowButton(0, "다시 연결").fire("click");
assert.equal(nodes["reconnect-confirm"].hidden, false);
assert.ok(nodes["reconnect-confirm-text"].textContent.includes("project-A"));
assert.ok(nodes["reconnect-confirm-text"].textContent.includes("/first"));
path.value = "/second"; path.fire("input"); yes.fire("click"); await flush();
assert.equal(nodes["reconnect-confirm"].hidden, true);
assert.equal(requests.filter(r => r.body?.confirm).length, 0);
await rowButton(0, "다시 연결").fire("click");
nodes["reconnect-confirm-no"].fire("click"); yes.fire("click"); await flush();
assert.equal(requests.filter(r => r.body?.confirm).length, 0);
let release;
respond = path => path.includes("project-A") ? new Promise(r => release = r) : Promise.resolve(mismatch);
const first = rowButton(0, "다시 연결").fire("click");
await rowButton(1, "다시 연결").fire("click");
release(mismatch); await first;
assert.ok(nodes["reconnect-confirm-text"].textContent.includes("project-B"));
yes.fire("click"); await flush();
const sent = requests.filter(r => r.body?.confirm);
assert.deepEqual(sent, [{path: "/api/projects/project-B/reconnect", body: {path: "/second", confirm: true}}]);
""")

    def test_the_folder_button_fills_the_path_or_falls_back_to_the_list(self):
        self.page(r"""
const path = nodes["register-path"], fail = error => ({ok: false, status: 409, json: async () => ({error})});
const press = async answer => { respond = answer; await nodes["browse-open"].fire("click"); await flush(); };
await press(async () => ok({path: "C:\\work"}));
assert.equal(path.value, "C:\\work");
await press(async () => ok({path: null}));
assert.equal(path.value, "C:\\work");
await press(async () => fail("folder_window_open"));
assert.ok(nodes["register-result"].textContent.includes("이미 열려"));
assert.equal(requests.filter(r => r.path === "/api/browse").length, 0);
await press(async url => url === "/api/folder" ? fail("folder_window_unavailable") : ok({path: "/home", parent: null, entries: []}));
assert.equal(nodes["browse-path"].textContent, "/home");
assert.equal(nodes["browse-open"].disabled, false);
""")

    def test_folders_are_added_one_after_another_and_the_count_shows(self):
        self.page(r"""
const path = nodes["register-path"], result = nodes["register-result"], list = [];
let status = "created";
respond = async (url, opts) => {
  if (url !== "/api/projects") return ok({providers: []});
  if (opts.method === "POST") {
    if (status === "created") list.push({name: "p", project_id: "id-" + list.length, path: "/p", state: "active"});
    return ok({status});
  }
  return ok({projects: list, settings: {}});
};
const add = async value => { path.value = value; await nodes["register-form"].fire("submit"); await flush(); };
await add("/one"); await add("/two");
assert.equal(path.value, "");
assert.equal(nodes.projects.children.length, 2);
assert.equal(nodes["projects-title"].textContent, "등록한 프로젝트 2개");
assert.ok(result.textContent.includes("이어서"));
status = "existing"; await add("/two");
assert.ok(result.textContent.includes("이미 등록된"));
status = "reconnect_suggested"; await add("/moved");
assert.equal(path.value, "/moved");
const sent = requests.filter(r => r.body).length;
await add(" ");
assert.equal(requests.filter(r => r.body).length, sent);
respond = async () => ({ok: false, status: 400, json: async () => ({error: "not_git_worktree"})});
await add("/plain");
assert.ok(result.textContent.includes("Git 작업 폴더가 아닙니다"));
assert.equal(path.value, "/plain");
""")

    def test_restored_tab_stops_on_401_headers_and_discards_delayed_bodies(self):
        self.page(r"""
assert.deepEqual(requests.map(r => r.path), ["/api/projects", "/api/providers"]);
let release, forbiddenBodyReads = 0;
respond = async path => path.includes("project-A")
  ? {ok: false, status: 409, json: () => new Promise(r => release = r)}
  : {ok: false, status: 401, json: () => { forbiddenBodyReads++; return new Promise(() => {}); }};
nodes["register-path"].value = "/private";
const first = rowButton(0, "다시 연결").fire("click");
await flush();
nodes["browse-open"].fire("click"); await flush();
assert.equal(forbiddenBodyReads, 0);
assert.equal(stored.size, 0);
assert.equal(nodes.reopen.hidden, false);
const count = requests.length;
release({error: "identity_mismatch"}); await first;
nodes["browse-open"].fire("click"); await flush();
assert.equal(requests.length, count);
assert.equal(nodes["reconnect-confirm"].hidden, true);
assert.equal(nodes["reconnect-confirm-text"].textContent, "");
assert.equal(nodes.projects.children.length, 0);
assert.equal(nodes["register-path"].value, "");
""")
        self.page(r"""
let release, endBodyReads = 0;
respond = async path => path === "/api/session/end"
  ? {ok: true, status: 200, json: () => { endBodyReads++; return new Promise(() => {}); }}
  : {ok: true, status: 200, json: () => new Promise(r => release = r)};
nodes["register-path"].value = "/private";
const pending = nodes["register-form"].fire("submit");
await flush();
nodes["end-session"].fire("click"); await flush();
assert.equal(endBodyReads, 0);
assert.equal(nodes.reopen.hidden, false);
const count = requests.length;
release({status: "created"}); await pending;
assert.equal(requests.length, count);
assert.equal(nodes.message.textContent, "");
""")


class Browser:
    """One cookie jar shared by tabs; each tab keeps its own proof (sessionStorage)."""

    def __init__(self, port):
        self.port = port
        self.jar: dict[str, str] = {}
        self.extra: list[tuple[str, str]] = []

    def cookie_header(self):
        pairs = list(self.jar.items()) + self.extra
        return [("Cookie", "; ".join(f"{n}={v}" for n, v in pairs))] if pairs else []

    def absorb(self, headers):
        for name, value in headers:
            if name.lower() != "set-cookie":
                continue
            pair, *attributes = [part.strip() for part in value.split(";")]
            key, _, val = pair.partition("=")
            if "Max-Age=0" in attributes:
                self.jar.pop(key, None)
                self.extra = [(n, v) for n, v in self.extra if n != key]
            else:
                self.jar[key] = val

    def request(self, method, path, proof=None, *, body=None, origin=True, site="same-origin", extra=()):
        headers = list(self.cookie_header())
        if proof:
            headers.append(("X-Baton-Proof", proof))
        if origin:
            headers.append(("Origin", f"http://127.0.0.1:{self.port}"))
        if site:
            headers.append(("Sec-Fetch-Site", site))
        headers.extend(extra)
        status, response_headers, payload = call(self.port, method, path, headers=headers, body=body)
        self.absorb(response_headers)
        return status, response_headers, payload

    def exchange(self, token):
        status, headers, payload = self.request("POST", "/api/session", body={"token": token})
        return status, json.loads(payload).get("proof") if payload else None


def stop_replacement(lounge, stop):
    from tests.test_lounge_launcher import reap_owned
    try:
        stop()
    finally:
        if lounge.child is not None:
            reap_owned(lounge.child)


class ServerFixtureTests(unittest.TestCase):
    def test_restart_cleanup_reaps_starting_child_when_stop_misses_or_fails(self):
        for error in (None, RuntimeError("stop failed")):
            with self.subTest(stop_error=bool(error)):
                child = mock.Mock(stdout=None, stderr=None)
                child.poll.return_value = None
                child.wait.side_effect = lambda timeout: 0 if child.kill.called else self.fail("child still starting")
                stop = mock.Mock(side_effect=error, return_value=launcher.Result("lounge_not_running"))
                if error is None:
                    stop_replacement(mock.Mock(child=child), stop)
                else:
                    with self.assertRaisesRegex(RuntimeError, "stop failed"):
                        stop_replacement(mock.Mock(child=child), stop)
                child.kill.assert_called_once_with()
                child.wait.assert_called_once_with(timeout=20)

    def test_cleanup_is_armed_before_delayed_server_readiness(self):
        release = threading.Event()
        entered = threading.Event()
        stopped = threading.Event()
        threads, observations = [], []

        class DelayedCase(ServerCase):
            def start_server(self):
                return super().start_server(timeout=0)

            def runTest(self):
                self.fail("readiness unexpectedly succeeded")

        def serve(home, *, ready, **kwargs):
            threads.append(threading.current_thread())
            entered.set()
            if not release.wait(90):
                raise TimeoutError("test controller did not release the server")
            observations.append(home.parent.is_dir())
            ready(mock.Mock(stop_requested=stopped))
            observations.append(stopped.is_set())
            return 0

        case = DelayedCase()
        result = unittest.TestResult()
        with mock.patch.object(server_module, "serve", serve):
            try:
                case.run(result)
                self.assertTrue(entered.is_set())
                self.assertEqual(len(result.failures), 1)
                self.assertIn("readiness timed out", result.failures[0][1])
                self.assertEqual(len(result.errors), 1)
                self.assertIn("fixture server thread did not exit", result.errors[0][1])
                self.assertTrue(threads[0].is_alive())
                self.assertTrue(case.tmp.is_dir(), "teardown removed a running server's home")
            finally:
                release.set()
                for thread in threads:
                    thread.join(10)
        self.assertFalse(threads[0].is_alive())
        self.assertEqual(observations, [True, True])
        self.assertFalse(case.tmp.exists())

    def test_fixture_releases_directory_on_start_failure_and_normal_exit(self):
        class Case(ServerCase):
            def runTest(self):
                self.assertTrue(self.tmp.is_dir())

        for failure in ("start", "serve", None):
            with self.subTest(failure=failure):
                case = Case()
                result = unittest.TestResult()
                def serve(home, *, ready, **kwargs):
                    if failure == "serve":
                        raise RuntimeError("serve failed")
                    stopped = threading.Event()
                    ready(mock.Mock(stop_requested=stopped))
                    if not stopped.wait(10):
                        raise TimeoutError("missing cancellation")
                    return 0
                with mock.patch.object(server_module, "serve", serve):
                    if failure == "start":
                        with mock.patch.object(threading.Thread, "start", side_effect=RuntimeError("start failed")):
                            case.run(result)
                    else:
                        case.run(result)
                self.assertEqual(len(result.errors), int(failure is not None))
                self.assertEqual(result.failures, [])
                if failure:
                    self.assertIn(failure + " failed", result.errors[0][1])
                else:
                    self.assertFalse(case.thread.is_alive())
                    self.assertEqual(case.exit, {"code": 0})
                self.assertFalse(case.tmp.exists())


class ServerCase(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory(prefix="lounge-server-")
        self._owners_lock = threading.Lock()
        self._owners = 1  # The case and each running serve invocation own the directory.
        self.addCleanup(self._release_directory)
        self.tmp = Path(self._directory.name)
        self.home = self.tmp / "데이터 홈"
        self.paths = LoungePaths(self.home)
        self.httpd, self.thread, self.exit = self.start_server()

    def _release_directory(self):
        from tests.test_lounge_launcher import cleanup_fixture_directory
        with self._owners_lock:
            self._owners -= 1
            last = self._owners == 0
        if last:
            cleanup_fixture_directory(self._directory)

    def start_server(self, timeout=20):
        ready = threading.Event()
        lifecycle = threading.Lock()
        holder, result = {}, {}
        stopping = False

        def on_ready(httpd):
            with lifecycle:
                holder["httpd"] = httpd
                if stopping:
                    httpd.stop_requested.set()
            ready.set()

        def run():
            try:
                result["code"] = server_module.serve(self.home, identity=lambda: (os.getpid(), sys.executable, 1),
                                                     ready=on_ready, grace=2.0)
            except Exception as exc:
                result["error"] = exc
            finally:
                ready.set()
                self._release_directory()

        thread = threading.Thread(target=run, daemon=True)

        def stop():
            nonlocal stopping
            with lifecycle:
                stopping = True
                if "httpd" in holder and thread.is_alive():
                    # Fixture cancellation wakes the owned serve loop directly,
                    # including when the normal stop path cannot publish a record.
                    holder["httpd"].stop_requested.set()
            if thread.ident is not None:
                thread.join(20)
                if thread.is_alive():
                    raise TimeoutError("fixture server thread did not exit")

        self.addCleanup(stop)
        with self._owners_lock:
            self._owners += 1
        try:
            thread.start()
        except RuntimeError:
            self._release_directory()
            raise
        self.assertTrue(ready.wait(timeout), "fixture server readiness timed out")
        if "error" in result:
            raise result["error"]
        self.assertIn("httpd", holder, f"fixture server exited before readiness: {result.get('code')}")
        return holder["httpd"], thread, result

    @property
    def port(self):
        return self.httpd.server_port

    def record(self):
        return json.loads(self.paths.instance.read_text(encoding="utf-8"))

    def launch_token(self, port=None, record=None):
        record = record or self.record()
        status, _, payload = call(port or self.port, "POST", "/api/launch-token",
                                  headers=[("X-Baton-Launch-Key", record["launch_key"])])
        self.assertEqual(status, 200)
        return json.loads(payload)["token"]

    def enter(self, browser):
        status, proof = browser.exchange(self.launch_token())
        self.assertEqual(status, 200)
        return proof


class LoungeServerTests(ServerCase):
    def project_api(self):
        browser = Browser(self.port)
        proof = self.enter(browser)
        def request(method, path, body=None):
            status, _, payload = browser.request(method, path, proof, body=body)
            self.assertEqual(status, 200)
            return json.loads(payload)
        return request

    def test_history_pins_git_directories_even_when_worktree_inode_is_unchanged(self):
        from tests.test_lounge_projects import make_repo
        request = self.project_api()
        repo = make_repo(self.tmp / "original")
        other = make_repo(self.tmp / "other")
        project = request("POST", "/api/projects", {"path": str(repo)})["project_id"]
        base = "/api/projects/" + project
        registry = self.httpd.registry
        # Open an actual FIX-002 request table containing only the root's file ID.
        with registry._write() as db:
            db.execute("DROP TABLE requests")
            db.execute("CREATE TABLE requests(request_id TEXT PRIMARY KEY, project_id TEXT, root TEXT, "
                       "task_id TEXT, kind TEXT, state TEXT, last_observed TEXT, created_at REAL, source_identity TEXT)")
            db.execute("INSERT INTO requests SELECT 'old',project_id,root,'T0','query','done','old result',0,"
                       "fs_identity FROM projects WHERE project_id=?", (project,))
        registry = self.httpd.registry = type(registry)(self.paths.dir)
        registry.record_request(project, "new", "T1", "query", "done")
        with registry._write() as db:
            db.execute("UPDATE requests SET last_observed='new result' WHERE request_id='new'")
        before = request("GET", base + "/history")["requests"]
        with self.subTest(persisted="root only"):
            self.assertEqual([r["source"] for r in before], ["repository_missing", "observed"])
        original = registry.inspect(str(repo))
        (repo / ".git").rename(self.tmp / "original metadata")
        (repo / ".git").write_text("gitdir: " + (other / ".git").as_posix() + "\n", encoding="utf-8")
        changed = registry.inspect(str(repo))
        self.assertEqual(original["fs_identity"], changed["fs_identity"])
        for key in ("git_dir", "git_common_dir"):
            self.assertNotEqual(original[key], changed[key])
        history = request("GET", base + "/history")
        self.assertEqual([(r["source"], r["last_observed"]) for r in history["requests"]],
                         [("repository_missing", "old result"), ("repository_missing", "new result")])
        self.assertTrue(history["read_only"])
        self.assertNotEqual(request("POST", "/api/projects", {"path": str(repo)})["project_id"], project)

    def test_historical_request_resolves_only_after_verified_move_and_reconnect(self):
        from tests.test_lounge_projects import make_repo
        request = self.project_api()
        repo = make_repo(self.tmp / "before")
        moved = self.tmp / "after"
        project = request("POST", "/api/projects", {"path": str(repo)})["project_id"]
        base = "/api/projects/" + project
        registry = self.httpd.registry
        registry.record_request(project, "req", "T", "query", "done")
        with registry._write() as db:
            db.execute("UPDATE requests SET last_observed='stored result'")
        def check(source):
            [row] = request("GET", base + "/history")["requests"]
            self.assertEqual((row["project_id"], row["request_id"], row["task_id"], row["state"],
                              row["last_observed"], row["source"]), (project, "req", "T", "done", "stored result", source))
        check("observed")
        repo.rename(moved)
        check("repository_missing")
        make_repo(repo)
        check("repository_missing")
        request("POST", base + "/reconnect", {"path": str(repo), "confirm": True})
        check("repository_missing")
        request("POST", base + "/reconnect", {"path": str(moved), "confirm": True})
        check("observed")
        reads = []
        registry.history(project, lambda root, task: reads.append((root, task)) or "live")
        self.assertEqual(reads, [(os.path.normcase(str(moved.resolve())), "T")])

    def test_history_requires_verified_identity_at_the_reconnected_location(self):
        from tests.test_lounge_projects import make_repo
        request = self.project_api()
        original = make_repo(self.tmp / "A")
        destination = make_repo(self.tmp / "Y")
        project = request("POST", "/api/projects", {"path": str(original)})["project_id"]
        base = "/api/projects/" + project
        registry = self.httpd.registry
        registry.record_request(project, "a", "T", "query", "done")
        with registry._write() as db:
            db.execute("UPDATE requests SET last_observed='saved' WHERE request_id='a'")
        request("POST", base + "/reconnect", {"path": str(destination), "confirm": True})
        destination.rename(self.tmp / "B")
        original.rename(destination)

        def check(source):
            [row] = request("GET", base + "/history")["requests"]
            self.assertEqual((row["project_id"], row["request_id"], row["task_id"], row["state"],
                              row["last_observed"], row["source"]), (project, "a", "T", "done", "saved", source))

        check("repository_missing")
        reader = mock.Mock(return_value="live")
        registry.history(project, reader)
        reader.assert_not_called()
        request("POST", base + "/reconnect", {"path": str(destination), "confirm": True})
        check("observed")
        [restored] = registry.history(project, reader)["requests"]
        reader.assert_called_once_with(os.path.normcase(str(destination.resolve())), "T")
        self.assertEqual(restored["last_observed"], "live")

    def test_history_keeps_submission_identity_after_confirmed_same_path_reconnect(self):
        from tests.test_lounge_projects import make_repo
        repo = make_repo(self.tmp / "X")
        browser = Browser(self.port)
        proof = self.enter(browser)

        def request(method, path, body=None):
            status, _, payload = browser.request(method, path, proof, body=body)
            self.assertEqual(status, 200)
            return json.loads(payload)

        project = request("POST", "/api/projects", {"path": str(repo)})["project_id"]
        base = "/api/projects/" + project
        registry = self.httpd.registry
        # Restore the original on-disk requests schema and a pre-upgrade row.
        with registry._write() as db:
            db.execute("DROP TABLE requests")  # empty disposable table
            db.execute("CREATE TABLE requests(request_id TEXT PRIMARY KEY, project_id TEXT, root TEXT, "
                       "task_id TEXT, kind TEXT, state TEXT, last_observed TEXT, created_at REAL)")
            db.execute("INSERT INTO requests SELECT 'legacy',project_id,root,'TASK-C','query','done',"
                       "'retained',0 FROM projects WHERE project_id=?", (project,))
        registry = self.httpd.registry = type(registry)(self.paths.dir)
        registry.record_request(project, "old", "TASK-A", "query", "done")
        initial = {r["request_id"]: r for r in request("GET", base + "/history")["requests"]}
        self.assertEqual(initial["old"]["source"], "observed")
        self.assertEqual((initial["legacy"]["source"], initial["legacy"]["last_observed"]),
                         ("repository_missing", "retained"))
        repo.rename(self.tmp / "original")
        make_repo(repo)
        self.assertTrue(all(r["source"] == "repository_missing" for r in request("GET", base + "/history")["requests"]))
        request("POST", base + "/reconnect", {"path": str(repo), "confirm": True})
        registry.record_request(project, "new", "TASK-B", "query", "done")
        sources = {r["request_id"]: r["source"] for r in request("GET", base + "/history")["requests"]}
        self.assertEqual(sources, {"old": "repository_missing", "new": "observed", "legacy": "repository_missing"})

    def test_s1_wrong_host_is_421_without_state_change(self):
        browser = Browser(self.port)
        proof = self.enter(browser)
        for host in (f"localhost:{self.port}", f"127.0.0.1:{self.port + 1}"):
            with self.subTest(host=host):
                status, _, payload = call(self.port, "POST", "/api/settings", host=host,
                                          headers=browser.cookie_header() + [("X-Baton-Proof", proof),
                                                                             ("Origin", f"http://127.0.0.1:{self.port}")],
                                          body={"default_folder": str(self.tmp)})
                self.assertEqual(status, 421)
                self.assertNotIn(host.encode(), payload)
        self.assertIsNone(self.httpd.registry.lounge_settings()["default_folder"])

    def test_s2_api_without_session_is_401_and_shell_has_no_secret(self):
        for method, path in (("GET", "/api/projects"), ("POST", "/api/projects"), ("GET", "/api/settings")):
            with self.subTest(path=path):
                status, _, payload = call(self.port, method, path, body={} if method == "POST" else None,
                                          headers=[("Origin", f"http://127.0.0.1:{self.port}")])
                self.assertEqual((status, json.loads(payload)), (401, {"error": "proof_required"}))
        status, headers, payload = call(self.port, "GET", "/?launch=abc")
        self.assertEqual(status, 200)
        self.assertIsNone(PROOF.search(payload.decode("utf-8")))
        self.assertNotIn(b"csrf", payload.lower())
        self.assertNotIn(b"abc", payload)

    def test_s3_foreign_origin_or_other_session_changes_nothing(self):
        first, second = Browser(self.port), Browser(self.port)
        proof = self.enter(first)
        other = self.enter(second)
        status, _, _ = first.request("POST", "/api/settings", proof, body={"default_folder": str(self.tmp)}, origin=False,
                                     extra=[("Origin", "http://example.invalid")])
        self.assertEqual(status, 403)
        status, _, _ = first.request("POST", "/api/settings", other, body={"default_folder": str(self.tmp)})
        self.assertEqual(status, 401)
        self.assertIsNone(self.httpd.registry.lounge_settings()["default_folder"])

    def test_s4_vault_routes_absent_and_module_not_imported(self):
        browser = Browser(self.port)
        proof = self.enter(browser)
        for path in ("/api/credentials", "/api/credentials/x", "/api/gms/state"):
            with self.subTest(path=path):
                self.assertEqual(browser.request("GET", path, proof)[0], 404)
        probe = subprocess.run([BASE_PYTHON, "-c", "import sys, baton.lounge_server; "
                                "print('baton.credential_vault' in sys.modules)"],
                               env={**os.environ, "PYTHONPATH": str(SRC), "PYTHONDONTWRITEBYTECODE": "1"},
                               capture_output=True, timeout=60)
        self.assertEqual(probe.stdout.decode().strip(), "False")

    def test_s5_security_headers_size_limit_and_no_reflection(self):
        status, headers, _ = call(self.port, "GET", "/")
        names = {k.lower(): v for k, v in headers}
        self.assertEqual(names["cache-control"], "no-store")
        self.assertEqual(names["x-content-type-options"], "nosniff")
        self.assertEqual(names["x-frame-options"], "DENY")
        self.assertEqual(names["referrer-policy"], "no-referrer")
        self.assertIn("default-src 'self'", names["content-security-policy"])
        browser = Browser(self.port)
        proof = self.enter(browser)
        status, _, payload = browser.request("POST", "/api/settings", proof,
                                             body={"default_folder": "x" * (server_module.MAX_REQUEST_BYTES + 10)})
        self.assertEqual(status, 413)
        status, _, payload = call(self.port, "POST", "/api/settings", raw=b"{not json <script>",
                                  headers=browser.cookie_header() + [("X-Baton-Proof", proof),
                                                                     ("Origin", f"http://127.0.0.1:{self.port}")])
        self.assertEqual(status, 400)
        self.assertNotIn(b"<script>", payload)
        status, _, payload = browser.request("POST", "/api/settings", proof, body={"default_folder": "C:\\secret<x>"})
        self.assertEqual(status, 400)
        self.assertNotIn(b"secret", payload)

    def test_a3_cookie_alone_gets_only_the_static_shell(self):
        browser = Browser(self.port)
        proof = self.enter(browser)
        repo = self.tmp / "비밀 프로젝트"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True, timeout=60)
        browser.request("POST", "/api/projects", proof, body={"path": str(repo)})
        status, headers, payload = call(self.port, "GET", "/", headers=browser.cookie_header())
        self.assertEqual(status, 200)
        text = payload.decode("utf-8") + json.dumps(headers)
        self.assertIsNone(PROOF.search(text))
        self.assertNotIn("비밀 프로젝트", text)
        self.assertNotIn("set-cookie", text.lower())

    def test_a12_a16_tokens_and_launcher_only_routes_over_http(self):
        record = self.record()
        browser = Browser(self.port)
        token = self.launch_token()
        self.assertEqual(browser.exchange(token)[0], 200)
        sessions = len(self.httpd.sessions.sessions)
        status, proof = browser.exchange(token)
        self.assertEqual((status, proof), (401, None))
        status, headers, payload = call(self.port, "POST", "/api/session", body={"token": self.launch_token()})
        self.assertEqual(status, 403)  # no Origin
        self.assertNotIn("set-cookie", json.dumps(headers).lower())
        good = browser.request("GET", "/api/projects", None)[0]
        self.assertEqual(good, 401)
        for headers in ([("X-Baton-Launch-Key", record["launch_key"]), ("Origin", f"http://127.0.0.1:{self.port}")],
                        [("X-Baton-Launch-Key", "wrong")], browser.cookie_header()):
            for path in ("/api/launch-token", "/api/shutdown"):
                with self.subTest(path=path, headers=[h[0] for h in headers]):
                    status, _, payload = call(self.port, "POST", path,
                                              headers=list(headers) + [("X-Baton-Instance", record["nonce"])])
                    self.assertEqual((status, json.loads(payload)), (403, {"error": "launcher_only"}))
        self.assertFalse(self.httpd.stopping)
        self.assertEqual(len(self.httpd.sessions.sessions), sessions)

    def test_a14_cookie_only_calls_never_return_a_proof(self):
        browser = Browser(self.port)
        proof = self.enter(browser)
        self.assertEqual(browser.request("GET", "/api/projects", proof)[0], 200)  # reload of the same tab
        self.assertEqual(json.loads(browser.request("GET", "/api/projects", None)[2]), {"error": "proof_required"})
        routes = [("GET", "/"), ("GET", "/static/lounge.js"), ("GET", "/static/lounge.css"), ("GET", "/api/projects"),
                  ("GET", "/api/settings"), ("GET", "/api/browse"), ("POST", "/api/projects"), ("POST", "/api/settings"),
                  ("POST", "/api/select"), ("POST", "/api/session/end"), ("POST", "/api/lounge/stop"),
                  ("POST", "/api/session"), ("GET", "/api/hello"), ("POST", "/api/launch-token")]
        for method, path in routes:
            with self.subTest(path=path, method=method):
                status, headers, payload = browser.request(method, path, None, body={} if method == "POST" else None)
                text = payload.decode("utf-8", "replace") + json.dumps(headers)
                self.assertIsNone(PROOF.search(text), path)
        second = self.enter(browser)
        self.assertNotEqual(second, proof)
        self.assertEqual(browser.request("GET", "/api/projects", proof)[0], 200)
        self.assertFalse(self.httpd.stopping)

    def test_a17_options_never_grants_cors(self):
        status, headers, _ = call(self.port, "OPTIONS", "/api/projects",
                                  headers=[("Origin", "http://example.invalid"), ("Access-Control-Request-Method", "POST")])
        self.assertNotEqual(status, 200)
        self.assertFalse([k for k, _ in headers if k.lower().startswith("access-control-")])

    def test_a20_exchange_cookie_names_and_cleanup_over_http(self):
        browser = Browser(self.port)
        browser.extra = [(f"baton_lounge_sid_{i:012x}", "old") for i in range(20)]
        first = self.enter(browser)
        expired = 20 - sum(1 for n, _ in browser.extra if n.startswith("baton_lounge_sid_"))
        self.assertEqual(expired, 16)
        names_after_first = dict(browser.jar)
        second = self.enter(browser)
        self.assertEqual(len(browser.jar), 2)
        for name, value in names_after_first.items():
            self.assertEqual(browser.jar[name], value)
        self.assertEqual(browser.request("GET", "/api/projects", first)[0], 200)
        status, headers, _ = browser.request("POST", "/api/session/end", first, body={})
        self.assertEqual(status, 200)
        cookies = [v for k, v in headers if k.lower() == "set-cookie"]
        self.assertEqual(len(cookies), 1)
        self.assertTrue(cookies[0].startswith(next(iter(names_after_first))))
        self.assertEqual(json.loads(browser.request("GET", "/api/projects", first)[2]), {"error": "session_ended"})
        self.assertEqual(browser.request("GET", "/api/projects", second)[0], 200)
        self.assertFalse(self.httpd.stopping)

    def test_minimum_flow_register_select_and_restore(self):
        browser = Browser(self.port)
        proof = self.enter(browser)
        status, _, payload = browser.request("GET", "/api/projects", proof)
        self.assertEqual(json.loads(payload)["projects"], [])
        folder = self.tmp / "작업 폴더"
        repo = folder / "내 프로젝트"
        repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True, timeout=60)
        self.assertEqual(browser.request("POST", "/api/settings", proof, body={"default_folder": str(folder)})[0], 200)
        listing = json.loads(browser.request("GET", "/api/browse", proof)[2])
        self.assertEqual([e["name"] for e in listing["entries"]], ["내 프로젝트"])
        created = json.loads(browser.request("POST", "/api/projects", proof, body={"path": str(repo)})[2])
        self.assertEqual(created["status"], "created")
        self.assertEqual(browser.request("POST", "/api/select", proof, body={"project_id": created["project_id"]})[0], 200)
        data = json.loads(browser.request("GET", "/api/projects", proof)[2])
        selected = [p for p in data["projects"] if p["project_id"] == data["settings"]["last_selected"]]
        self.assertEqual([(p["name"], p["path"]) for p in selected],
                         [("내 프로젝트", os.path.normcase(str(repo.resolve())))])
        # Restart in-process: settings come back, the previous proof does not.
        self.httpd.begin_shutdown()
        self.thread.join(20)
        self.assertEqual(self.exit["code"], 0)
        self.httpd, self.thread, self.exit = self.start_server()
        browser.port = self.port
        self.assertEqual(json.loads(browser.request("GET", "/api/projects", proof)[2]), {"error": "instance_changed"})
        proof = self.enter(browser)
        data = json.loads(browser.request("GET", "/api/projects", proof)[2])
        self.assertEqual(data["settings"]["last_selected"], created["project_id"])
        self.assertEqual(data["settings"]["default_folder"], os.path.normcase(str(folder.resolve())))

    def test_l10_screen_stop_needs_proof_and_keeps_tasks(self):
        sentinel = subprocess.Popen([BASE_PYTHON, "-c", "import time; time.sleep(120)"], creationflags=0x208,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (sentinel.kill(), sentinel.wait(20)))
        browser = Browser(self.port)
        proof = self.enter(browser)
        status, _, payload = browser.request("POST", "/api/lounge/stop", None, body={})
        self.assertEqual((status, json.loads(payload)), (401, {"error": "proof_required"}))
        self.assertFalse(self.httpd.stopping)
        self.assertEqual(self.record()["state"], "ready")
        status, _, _ = browser.request("POST", "/api/lounge/stop", proof, body={})
        self.assertEqual(status, 200)
        self.thread.join(15)
        self.assertFalse(self.thread.is_alive())
        self.assertEqual(self.exit["code"], 0)
        self.assertTrue(launcher.server_lock_free(self.paths))
        self.assertFalse(self.paths.instance.exists())
        self.assertIsNone(sentinel.poll())

    def test_l25_shutdown_is_bound_to_the_current_nonce(self):
        record = self.record()
        key = ("X-Baton-Launch-Key", record["launch_key"])
        for name, headers in (("previous", [key, ("X-Baton-Instance", "previous-nonce")]), ("missing", [key])):
            with self.subTest(case=name):
                status, _, payload = call(self.port, "POST", "/api/shutdown", headers=headers)
                self.assertEqual((status, json.loads(payload)), (403, {"error": "launcher_only"}))
                self.assertFalse(self.httpd.stopping)
                status, _, payload = call(self.port, "GET", "/api/hello", headers=[key])
                self.assertEqual(json.loads(payload)["nonce"], record["nonce"])
        status, _, payload = call(self.port, "POST", "/api/shutdown", headers=[key, ("X-Baton-Instance", record["nonce"])])
        self.assertEqual((status, json.loads(payload)), (200, {"state": "stopping"}))
        self.thread.join(15)
        self.assertTrue(launcher.server_lock_free(self.paths))

    def test_l11_restart_invalidates_every_session_and_keeps_tasks_and_ledger(self):
        first, second = Browser(self.port), Browser(self.port)
        proofs = [self.enter(first), self.enter(second)]
        old_nonce = self.record()["nonce"]
        ledger = self.paths.registry.read_bytes()
        sentinel = subprocess.Popen([BASE_PYTHON, "-c", "import time; time.sleep(120)"], creationflags=0x208,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (sentinel.kill(), sentinel.wait(20)))
        env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONDONTWRITEBYTECODE": "1", "BATON_HOME": str(self.home)}
        opened = []
        lounge = Lounge(self.home, limits=Limits(), browser=lambda url: opened.append(url) or True,
                        starter=launcher.ProcessStarter(BASE_PYTHON, env=env), env=env)

        caught = warnings.catch_warnings(record=True)
        recorded = caught.__enter__()
        warnings.simplefilter("always", ResourceWarning)

        def check_warnings():
            caught.__exit__(None, None, None)
            leaks = [str(w.message) for w in recorded if issubclass(w.category, ResourceWarning)
                     and "subprocess" in str(w.message)]
            self.assertEqual(leaks, [])

        from tests.test_lounge_launcher import FixtureJob
        self.addCleanup(check_warnings)
        job = FixtureJob(self)
        self.addCleanup(stop_replacement, lounge, Lounge(self.home, env=env).stop)
        with job.capture():
            result = lounge.restart()
        self.assertEqual(result.code, "opened")
        self.assertEqual(lounge.effects.server_starts, 1)
        new = launcher.read_record(self.paths)
        self.assertNotEqual(new.nonce, old_nonce)
        for browser, proof in zip((first, second), proofs):
            browser.port = new.port
            status, _, payload = browser.request("GET", "/api/projects", proof)
            self.assertEqual((status, json.loads(payload)), (401, {"error": "instance_changed"}))
        self.assertIsNone(sentinel.poll())
        self.assertEqual(self.paths.registry.read_bytes(), ledger)
        self.assertEqual(len(opened), 1)

    # --- corrective findings 3 and 4 (TASK-LOUNGE-WEB-UNIT1-FIX-001) ----------------------
    def test_a18_http_concurrent_tabs_keep_one_use_tokens_and_eight_sessions(self):
        """Corrective finding 4 over the live threaded server: three rounds of four tabs (the
        unused-token bound is four) exchange at once; round one also replays one token."""
        statuses: list[tuple[str, int]] = []
        lock = threading.Lock()

        def tab(value, barrier):
            browser = Browser(self.port)
            barrier.wait(10)
            status, _ = browser.exchange(value)
            with lock:
                statuses.append((value, status))
        duplicate = None
        for round_number in range(3):
            tokens = [self.launch_token() for _ in range(LAUNCH_TOKEN_LIMIT)]
            senders = tokens + ([tokens[0]] if round_number == 0 else [])
            duplicate = duplicate or tokens[0]
            barrier = threading.Barrier(len(senders))
            threads = [threading.Thread(target=tab, args=(v, barrier)) for v in senders]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(30)
        by_token = {}
        for value, status in statuses:
            by_token.setdefault(value, []).append(status)
        self.assertEqual(sorted(by_token[duplicate]), [200, 401])
        self.assertEqual(len(by_token), 12)
        self.assertTrue(all(v == [200] for k, v in by_token.items() if k != duplicate))
        self.assertEqual(len(self.httpd.sessions.sessions), 8)
        self.assertEqual(sum(reason == "session_ended" for _, reason in self.httpd.sessions.ended), 4)
        self.assertEqual(len(self.httpd.sessions.launch_tokens), 0)

    def test_p_read_only_rows_history_settings_archive_and_reconnect_confirmation_over_http(self):
        browser = Browser(self.port)
        proof = self.enter(browser)
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "init.defaultBranch=main"]

        def repo(path):
            path.mkdir(parents=True)
            subprocess.run(git + ["init", "-q", str(path)], check=True, capture_output=True, timeout=60)
            subprocess.run(git + ["-C", str(path), "commit", "-q", "--allow-empty", "-m", "i"], check=True,
                           capture_output=True, timeout=60)
            return path
        x = repo(self.tmp / "X")
        a_id = json.loads(browser.request("POST", "/api/projects", proof, body={"path": str(x)})[2])["project_id"]
        self.assertEqual(browser.request("POST", f"/api/projects/{a_id}/settings", proof,
                                         body={"value": {"preset": "A"}})[0], 200)
        self.httpd.registry.record_request(a_id, "req-a", "LOUNGE-a", "query", "done")
        x.rename(self.tmp / "Y")
        repo(x)
        # No list call first: the history and the write re-observe the worktree themselves.
        status, _, payload = browser.request("GET", f"/api/projects/{a_id}/history", proof)
        history = json.loads(payload)
        self.assertEqual(status, 200)
        self.assertEqual((history["project"]["state"], history["read_only"]), ("reconnect_required", True))
        self.assertEqual([(r["request_id"], r["notice"]) for r in history["requests"]],
                         [("req-a", "원본 Task 저장소 없음")])
        self.assertEqual(json.loads(browser.request("GET", f"/api/projects/{a_id}/settings", proof)[2])["value"],
                         {"preset": "A"})
        status, _, payload = browser.request("POST", f"/api/projects/{a_id}/settings", proof,
                                             body={"value": {"preset": "changed"}})
        self.assertEqual((status, json.loads(payload)), (409, {"error": "project_not_active"}))
        b_id = json.loads(browser.request("POST", "/api/projects", proof, body={"path": str(x)})[2])["project_id"]
        listing = json.loads(browser.request("GET", "/api/projects", proof)[2])["projects"]
        self.assertEqual({p["project_id"]: (p["path"], p["state"]) for p in listing},
                         {a_id: (os.path.normcase(str(x.resolve())), "reconnect_required"),
                          b_id: (os.path.normcase(str(x.resolve())), "active")})
        other = repo(self.tmp / "Z")
        url = f"/api/projects/{a_id}/reconnect"
        status, _, payload = browser.request("POST", url, proof, body={"path": str(other)})
        self.assertEqual((status, json.loads(payload)), (409, {"error": "identity_mismatch"}))
        # Cancel = no confirming request: the row stays read-only with its history.
        self.assertTrue(json.loads(browser.request("GET", f"/api/projects/{a_id}/history", proof)[2])["read_only"])
        status, _, payload = browser.request("POST", url, proof, body={"path": str(other), "confirm": True})
        self.assertEqual((status, json.loads(payload)["project_id"]), (200, a_id))
        self.assertEqual(json.loads(browser.request("GET", f"/api/projects/{a_id}/settings", proof)[2])["value"],
                         {"preset": "A"})
        self.assertEqual(browser.request("POST", f"/api/projects/{b_id}/archive", proof, body={})[0], 409)
        shutil.rmtree(x, onerror=lambda f, p, e: (os.chmod(p, 0o700), f(p)))
        self.assertTrue(json.loads(browser.request("GET", f"/api/projects/{b_id}/history", proof)[2])["read_only"])
        self.assertEqual(json.loads(browser.request("POST", f"/api/projects/{b_id}/archive", proof, body={})[2]),
                         {"status": "archived", "project_id": b_id})
        archived = json.loads(browser.request("GET", f"/api/projects/{b_id}/history", proof)[2])
        self.assertEqual((archived["project"]["state"], archived["read_only"]), ("archived", True))


if __name__ == "__main__":
    unittest.main()
