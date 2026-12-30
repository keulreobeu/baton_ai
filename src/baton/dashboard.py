"""POLICY-001: the local page with progress, scores, token counts and the inbox.

It listens on 127.0.0.1 under a random address and never starts a model, merges or pushes. It registers
Tasks only when a person approves the shown plan of a group. An answer goes through the same function as `baton inbox`.
"""
from __future__ import annotations

from contextlib import closing
from http.server import ThreadingHTTPServer
import json
import secrets
import sqlite3
import threading
import webbrowser

from . import assurance, group, inbox, rd
from .contracts import HarnessError, identifier
from .http_helpers import MAX_REQUEST_BYTES, STATIC_ROOT, LocalPageHandler, discard_rejected_body
from .isolation import process_alive
from .ladder import attempt_limit
from .managed import TERMINAL
from .observability import count_usage

SHOWN_TASKS, SHOWN_TEXT = 100, 300
ASSETS = {"/static/credentials.css": "text/css; charset=utf-8", "/static/dashboard.css": "text/css; charset=utf-8",
          "/static/common.js": "text/javascript; charset=utf-8", "/static/dashboard.js": "text/javascript; charset=utf-8"}


# -- what the page shows ------------------------------------------------------

def token_counts(directory):
    """{task: {provider: {calls, unclear, input, output}}} from the numbers the CLIs printed, or None when unreadable."""
    path = directory / "metrics.sqlite3"
    if not path.is_file(): return {}
    calls = {}
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=2)) as c:
            for task, call, event, kind, body in c.execute(
                    "SELECT r.task_id,e.invocation_id,e.event_id,e.kind,e.body FROM events e JOIN runs r ON r.run_id=e.run_id "
                    "WHERE e.kind IN ('invocation.started','invocation.finished','usage.observed') ORDER BY e.seq"):
                item = calls.setdefault(call, {"task": task, "provider": None, "seen": {}, "whole": False})
                body = json.loads(body)
                if kind == "invocation.started": item["provider"] = body["provider"]
                elif kind == "invocation.finished": item["whole"] = not set(body["flags"]) - {"unsupported_version"}
                else:
                    item["seen"].pop(body.get("supersedes_event_id"), None)
                    item["seen"][event] = {"usage": body["raw_allowed_usage"], "invalid_usage": body["coverage_state"] == "invalid"}
        totals = {}
        for item in calls.values():
            totals[item["task"]] = count_usage(totals.get(item["task"], {}), item["provider"], list(item["seen"].values()), item["whole"])
        return totals
    except (sqlite3.Error, OSError, ValueError, KeyError, TypeError):
        return None


def unrecorded(store):
    """The Tasks whose measurement failed at some time: their numbers are not whole."""
    with store.tx() as c:
        return {row[0].split(":", 1)[1] for row in c.execute("SELECT key FROM managed_settings WHERE key LIKE 'metrics_error:%'")}


def _task(row, usage, lost):
    execution, result = row["task"]["execution"], row["result"]
    review, clean, wait = (result.get(key) if isinstance(result.get(key), dict) else {} for key in ("auto_review", "clean_check", "quota_wait"))
    return {"task": row["id"], "state": row["state"], "objective": row["task"]["objective"][:SHOWN_TEXT],
            "assurance": execution.get("assurance"), "providers": [entry["provider"] for entry in execution.get("providers", [])] or [execution["preferred_provider"]],
            "authors": result.get("author_providers") or [], "attempt": row["attempt"], "max_attempts": attempt_limit(execution, result),
            "step": [result.get("ladder_index", 0) + 1, len(execution["ladder"])] if execution.get("ladder") else None,
            "running": bool(row["lease"]) and (execution.get("runtime") == "orca" or process_alive(row["pid"])),
            "tests_passed": result.get("validation_passed") is True, "review": review.get("status"), "clean_check": assurance.standing(clean or None, result),
            "resume_at": wait.get("resume_at") if wait.get("status") == "waiting" else None,
            "reason": result.get("reason"), "usage": None if usage is None else usage.get(row["id"], {}),
            "usage_incomplete": row["id"] in lost, "commit": inbox.commit(result)}


def _experiment(row):
    shown = rd.describe(row)
    keys = ("experiment", "status", "objective", "reason", "metric", "baseline", "best", "experiments_done", "experiment_limit", "draft")
    wait = row["result"].get("quota_wait") or {}
    return {**{key: shown[key] for key in keys}, "objective": shown["objective"][:SHOWN_TEXT],
            "running": bool(row["lease"]) and process_alive(row["pid"]),
            "resume_at": wait.get("resume_at") if row["status"] == "waiting" else None,
            "nodes": [{key: node.get(key) for key in ("n", "hypothesis", "outcome", "score", "cause", "error")} for node in row["nodes"]],
            "usage": row["result"].get("usage") or {}}


def state(store, experiments, by):
    rows = [store.get(item["id"]) for item in store.tasks()]
    rows.sort(key=lambda row: row["state"] in TERMINAL)  # stable: the rest keeps its priority order
    trials = [experiments.get(name) for name in experiments.names()]
    usage, lost = token_counts(store.directory), unrecorded(store)
    return {"by": by, "pending": inbox.pending(store), "pending_experiments": rd.pending(experiments), "groups": [group.describe(store, name) for name in reversed(group.names(store))],
            "tasks": [_task(row, usage, lost) for row in rows[:SHOWN_TASKS]], "tasks_hidden": max(0, len(rows) - SHOWN_TASKS),
            "experiments": [_experiment(row) for row in trials]}


# -- the page -----------------------------------------------------------------

class _Server(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, port, store, by):
        self.store, self.by = store, identifier(by)
        self.experiments = rd.Experiments(store)
        self.csrf_token, self.secret = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        self.one = threading.Lock()  # one reading or answer at a time
        super().__init__(("127.0.0.1", port), _Handler)

    @property
    def origin(self): return f"http://127.0.0.1:{self.server_port}"

    @property
    def url(self): return f"{self.origin}/{self.secret}/"


class _Handler(LocalPageHandler):
    server: _Server

    def _inside(self):
        """The path behind the secret address, or None after an answer that says nothing about it."""
        path = self._route()
        if path is None: return None
        prefix = "/" + self.server.secret
        if not path.isascii() or not secrets.compare_digest(path[:len(prefix)], prefix) or path[len(prefix):len(prefix) + 1] != "/":
            self._json(404, {"error": "요청한 경로를 찾을 수 없습니다."}); return None
        return path[len(prefix):]

    def do_GET(self):  # noqa: N802
        if not self._guard_request(): return
        path = self._inside()
        if path is None: return
        if path == "/":
            page = (STATIC_ROOT / "dashboard.html").read_text(encoding="utf-8").replace("__BATON_CSRF_TOKEN__", self.server.csrf_token)
            self._send(200, page.encode("utf-8"), content_type="text/html; charset=utf-8")
        elif path in ASSETS: self._send_static(path.removeprefix("/static/"), ASSETS[path])
        elif path == "/api/state":
            self._reply(lambda: state(self.server.store, self.server.experiments, self.server.by))
        else: self._json(404, {"error": "요청한 경로를 찾을 수 없습니다."})

    def do_POST(self):  # noqa: N802
        if not self._guard_request(): return
        if not self._origin_and_csrf_valid():
            discard_rejected_body(self, MAX_REQUEST_BYTES)
            self._json(403, {"error": "로컬 화면에서 다시 요청해 주세요."}); return
        path = self._inside()
        if path is None: return
        if path != "/api/answer":
            self._json(404, {"error": "요청한 경로를 찾을 수 없습니다."}); return
        body = self._body()
        if body is None:
            self._json(400, {"error": "요청 형식이 올바르지 않습니다."}); return
        self._reply(lambda: inbox.respond(self.server.store, self.server.experiments, by=self.server.by, task=body.get("task"),
                                          experiment=body.get("experiment"), group=body.get("group"), choice=body["answer"], token=body["token"], text=body.get("text")))

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length") or -1)
            if self.headers.get_content_type() != "application/json" or not 0 < length <= MAX_REQUEST_BYTES: return None
            value = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, OSError, RecursionError):
            return None
        names = {"answer", "token"}
        if not isinstance(value, dict) or set(value) not in (names | {"task"}, names | {"task", "text"}, names | {"experiment"}, names | {"group"}): return None
        return value if all(isinstance(item, str) and item for item in value.values()) else None

    def _reply(self, work):
        """A stable code for an expected refusal; no exception text for anything else."""
        try:
            with self.server.one: value = work()
        except HarnessError as exc: self._json(409, {"error": str(exc)})
        except Exception: self._json(500, {"error": "로컬 기록을 읽거나 저장할 수 없습니다."})
        else: self._json(200, value)


def create_server(store, by, *, port=0):
    return _Server(port, store, by)


def serve(store, by, *, port=0, open_browser=True):
    server = create_server(store, by, port=port)
    print(f"BATON 관제 화면: {server.url}\n이 주소는 이번 실행에만 쓰이며 남에게 주면 안 됩니다. 종료하려면 Ctrl+C를 누르세요.", flush=True)
    if open_browser:
        try: webbrowser.open(server.url, new=2, autoraise=False)
        except Exception: pass
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
