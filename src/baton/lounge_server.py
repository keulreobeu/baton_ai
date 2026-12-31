"""Loopback lounge HTTP server (``baton lounge --serve``), separate from the credential vault (ADR D1).

The server takes ``server.lock`` before binding and keeps it for life; only its holder writes
``instance.json``.  HTTP boundaries follow ``credential_server``: exact Host (421), no-store /
nosniff / frame DENY / same-origin CSP, bounded bodies, no reflected values.  Authority comes
from :mod:`baton.lounge_session` (cookie locates, proof header authorises).
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .http_helpers import discard_rejected_body
from .lounge_launcher import (EXIT_CODE_UNAVAILABLE, ByteLock, LoungePaths, ensure_private_file, json_replacement,
                              lounge_home, secure_dir, self_identity)
from .lounge_notify import EXIT_CODES
from .lounge_projects import ProjectError, Registry, browse
from .lounge_setup import LoungeSetup, SetupError
from .lounge_open import SessionOpener
from .lounge_skills import SkillDesk
from .lounge_chats import LoungeChats
from .lounge_summary import Summary
from .lounge_tasks import TaskDesk
from .lounge_work import LoungeWork
from .lounge_session import EXCHANGE, LAUNCHER, PRIVILEGED, PUBLIC, READ, WRITE, SessionStore, cookie_header_value

MAX_REQUEST_BYTES = 16 * 1024
REQUEST_TIMEOUT_SECONDS = 5
SHUTDOWN_GRACE = 10.0
# A launcher's liveness probe holds server.lock for a moment (it is the same byte-range lock);
# a reader without FILE_SHARE_DELETE makes os.replace fail with access denied.  Both are brief,
# so the elected server retries each within a bounded window. A competing server
# loses the server-only claim immediately, even if the winner exits during the window.
LOCK_RETRY_WINDOW = 2.0
REPLACE_RETRY_WINDOW = 2.0
RETRY_STEP = 0.02
_replace = os.replace
_sleep = time.sleep
_monotonic = time.monotonic
STATIC_ROOT = Path(__file__).with_name("static")
STATIC = {"/": ("lounge.html", "text/html; charset=utf-8"),
          "/static/lounge.js": ("lounge.js", "text/javascript; charset=utf-8"),
          "/static/words.js": ("words.js", "text/javascript; charset=utf-8"),
          "/static/lounge-work.js": ("lounge-work.js", "text/javascript; charset=utf-8"),
          "/static/lounge-home.js": ("lounge-home.js", "text/javascript; charset=utf-8"),
          "/static/lounge-session.js": ("lounge-session.js", "text/javascript; charset=utf-8"),
          "/static/lounge-tasks.js": ("lounge-tasks.js", "text/javascript; charset=utf-8"),
          "/static/lounge-chats.js": ("lounge-chats.js", "text/javascript; charset=utf-8"),
          "/static/lounge-skills.js": ("lounge-skills.js", "text/javascript; charset=utf-8"),
          "/static/lounge-summary.js": ("lounge-summary.js", "text/javascript; charset=utf-8"),
          "/static/credentials.css": ("credentials.css", "text/css; charset=utf-8"),
          "/static/lounge.css": ("lounge.css", "text/css; charset=utf-8")}
QUERY_PATHS = {"/", "/api/browse"}
PROJECT_STATUS = {"project_not_found": 404, "path_in_use": 409, "project_not_active": 409,
                  "identity_mismatch": 409, "project_active": 409}


def classify(method: str, path: str) -> tuple[str, str] | None:
    """Return (kind, route) for a known endpoint, else None (404)."""
    if method in ("GET", "HEAD") and path in STATIC:
        return PUBLIC, path
    fixed = {("GET", "/api/hello"): (LAUNCHER, "hello"),
             ("POST", "/api/launch-token"): (LAUNCHER, "launch_token"),
             ("POST", "/api/shutdown"): (LAUNCHER, "shutdown"),
             ("POST", "/api/session"): (EXCHANGE, "session"),
             ("GET", "/api/projects"): (READ, "projects"),
             ("GET", "/api/settings"): (READ, "settings"),
             ("GET", "/api/browse"): (READ, "browse"),
             ("GET", "/api/providers"): (READ, "providers"),
             ("GET", "/api/overview"): (READ, "overview"),
             ("GET", "/api/chats"): (READ, "chats"),
             ("POST", "/api/chats/collect"): (WRITE, "chats_collect"),
             ("POST", "/api/chats/import"): (WRITE, "chats_import"),
             ("POST", "/api/chats/plan"): (WRITE, "chats_plan"),
             ("POST", "/api/chats/analyse"): (WRITE, "chats_analyse"),
             ("POST", "/api/chats/daily"): (WRITE, "chats_daily"),
             ("POST", "/api/chats/problem"): (WRITE, "chats_problem"),
             ("POST", "/api/answer-name"): (WRITE, "answer_name"),
             ("POST", "/api/keys"): (WRITE, "open_keys"),
             ("POST", "/api/folder"): (WRITE, "choose_folder"),
             ("POST", "/api/projects"): (WRITE, "register"),
             ("POST", "/api/settings"): (WRITE, "save_settings"),
             ("POST", "/api/select"): (WRITE, "select"),
             ("POST", "/api/session/end"): (WRITE, "end_session"),
             ("POST", "/api/lounge/stop"): (WRITE, "stop")}
    if (method, path) in fixed:
        return fixed[(method, path)]
    parts = path.split("/")
    if method == "GET" and parts[1:4] == ["api", "chats", "day"] and len(parts) in (5, 6) and all(parts[4:]):
        return READ, "chats_day" if len(parts) == 5 else "chats_talk"
    if len(parts) == 5 and parts[1:3] == ["api", "providers"] and parts[3] and (method, parts[4]) == ("POST", "refresh"):
        return WRITE, "provider_refresh"
    if len(parts) == 5 and parts[1:3] == ["api", "projects"] and parts[3]:
        action = {("GET", "history"): (READ, "history"), ("GET", "settings"): (READ, "project_settings"),
                  ("POST", "reconnect"): (WRITE, "reconnect"), ("POST", "archive"): (WRITE, "archive"),
                  ("POST", "settings"): (WRITE, "save_project_settings"),
                  ("GET", "report"): (READ, "report"), ("POST", "answer"): (WRITE, "answer"),
                  ("GET", "skills"): (READ, "skills"), ("POST", "skills-fetch"): (WRITE, "skills_fetch"),
                  ("POST", "skills-answer"): (WRITE, "skills_answer"), ("POST", "skills-register"): (WRITE, "skills_register"),
                  ("GET", "session-options"): (READ, "session_options"),
                  ("POST", "session-preview"): (WRITE, "session_preview"),
                  ("POST", "session"): (PRIVILEGED, "open_session"),
                  ("GET", "task-options"): (READ, "task_options"),
                  ("POST", "task-preview"): (WRITE, "task_preview"), ("POST", "task"): (PRIVILEGED, "add_task"),
                  ("POST", "worker-preview"): (WRITE, "worker_preview"),
                  ("POST", "worker"): (PRIVILEGED, "start_worker"),
                  ("POST", "summary-preview"): (WRITE, "summary_preview"),
                  ("POST", "summary"): (PRIVILEGED, "summary"),
                  # Unit 2 (AC-06/07): settings, previews and the two privileged operations.
                  ("GET", "setup"): (READ, "setup"), ("POST", "policy"): (WRITE, "save_policy"),
                  ("POST", "policy-source"): (WRITE, "designate_policy"),
                  ("POST", "routing"): (WRITE, "save_routing"),
                  ("POST", "routing-preview"): (WRITE, "routing_preview"),
                  ("POST", "install-preview"): (WRITE, "install_preview"),
                  ("POST", "install"): (PRIVILEGED, "install"),
                  ("POST", "ai-preview"): (WRITE, "ai_preview"),
                  ("POST", "ai-request"): (PRIVILEGED, "ai_request")}.get((method, parts[4]))
        return action
    if (len(parts) == 6 and parts[1:3] == ["api", "projects"] and parts[3] and parts[4] == "operations"
            and parts[5] and method == "GET"):
        return READ, "operation"
    return None


class LoungeHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, port: int, *, nonce: str, launch_key: str, registry: Registry, clock=time.time,
                 on_stopping=None, setup: LoungeSetup | None = None, work: LoungeWork | None = None,
                 chats: LoungeChats | None = None):
        self.nonce = nonce
        self.launch_key = launch_key
        self.registry = registry
        self.setup = setup if setup is not None else LoungeSetup(registry, clock=clock)
        self.work = work if work is not None else LoungeWork(registry)
        self.opener = SessionOpener(self.work)
        self.desk = TaskDesk(self.work)
        self.skills = SkillDesk(self.work)
        self.setup.targets.update(open_session=self.opener.target, add_task=self.desk.target,
                                  start_worker=self.desk.worker_target)
        self.summary = Summary(self.work, self.setup)
        self.setup.targets["summary"] = self.summary.target
        self.chats = chats if chats is not None else LoungeChats(registry, delivery=self.setup.delivery, clock=clock)
        self.clock = clock
        self.on_stopping = on_stopping
        self.stopping = False
        self.stop_requested = threading.Event()
        self._active = 0
        self._active_lock = threading.Lock()
        super().__init__(("127.0.0.1", port), LoungeHandler)
        self.sessions = SessionStore(nonce, self.origin, clock=clock)

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"

    def process_request_thread(self, request, client_address):
        with self._active_lock:
            self._active += 1
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self._active_lock:
                self._active -= 1

    @property
    def active_requests(self) -> int:
        with self._active_lock:
            return self._active

    def begin_shutdown(self) -> None:
        """Record ``stopping``, refuse new requests and wake the owner thread."""
        if self.stopping:
            return
        self.stopping = True
        if self.on_stopping is not None:
            try:
                self.on_stopping()
            except OSError:
                pass
        self.stop_requested.set()


class LoungeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: LoungeHTTPServer

    def setup(self) -> None:
        self.request.settimeout(REQUEST_TIMEOUT_SECONDS)
        super().setup()

    def send_error(self, code, message=None, explain=None) -> None:
        self._json(400, {"error": "bad_request"})

    def log_message(self, _format, *args) -> None:
        return

    def _send(self, status: int, body: bytes = b"", *, content_type="application/json; charset=utf-8",
              cookies=()) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                         "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        for cookie in cookies:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Connection", "close")
        self.end_headers()
        if body and self.command != "HEAD":
            try:
                self.wfile.write(body)
            except ConnectionError:
                pass
        self.close_connection = True

    def _json(self, status: int, value, *, cookies=()) -> None:
        self._send(status, json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
                   cookies=cookies)

    def _reject(self, status: int, code: str) -> None:
        discard_rejected_body(self, MAX_REQUEST_BYTES)
        self._json(status, {"error": code})

    def do_GET(self):  # noqa: N802
        self._handle("GET")

    def do_HEAD(self):  # noqa: N802
        self._handle("HEAD")

    def do_POST(self):  # noqa: N802
        self._handle("POST")

    def do_PUT(self):  # noqa: N802
        self._handle("PUT")

    def do_PATCH(self):  # noqa: N802
        self._handle("PATCH")

    def do_DELETE(self):  # noqa: N802
        self._handle("DELETE")

    def do_OPTIONS(self):  # noqa: N802
        self._handle("OPTIONS")

    def _body(self) -> dict:
        if self.headers.get_all("Transfer-Encoding") is not None:
            raise ValueError("bad_request")
        lengths = self.headers.get_all("Content-Length", [])
        if not lengths:
            return {}
        if len(lengths) != 1 or not lengths[0].strip().isdigit():
            raise ValueError("bad_request")
        length = int(lengths[0].strip())
        if length == 0:
            return {}
        body = self.rfile.read(length)
        if len(body) != length:
            raise ValueError("bad_request")
        try:
            value = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ValueError("bad_request") from None
        if not isinstance(value, dict):
            raise ValueError("bad_request")
        return value

    def _too_large(self) -> bool:
        for value in self.headers.get_all("Content-Length", []):
            value = value.strip()
            if value.isdigit() and int(value) > MAX_REQUEST_BYTES:
                return True
        return False

    def _handle(self, method: str) -> None:
        server = self.server
        if self.headers.get("Host") != f"127.0.0.1:{server.server_port}":
            self._reject(421, "host_rejected")
            return
        if server.stopping:
            self._reject(503, "lounge_stopping")
            return
        try:
            parsed = urlsplit(self.path)
        except ValueError:
            self._reject(400, "bad_request")
            return
        path = parsed.path
        if parsed.scheme or parsed.netloc or parsed.fragment or (parsed.query and path not in QUERY_PATHS):
            self._reject(400, "bad_request")
            return
        if path.startswith("/api/credentials") or path.startswith("/api/gms"):
            self._reject(404, "not_found")
            return
        if method == "OPTIONS":
            self._reject(405, "method_not_allowed")
            return
        route = classify(method, path)
        if route is None:
            self._reject(404, "not_found")
            return
        if self._too_large():
            self._reject(413, "request_too_large")
            return
        kind, name = route
        if kind == PUBLIC:
            self._static(path)
            return
        if kind == LAUNCHER:
            decision = SessionStore.launcher_check(
                key_header=self.headers.get("X-Baton-Launch-Key"), launch_key=server.launch_key,
                origin_header=self.headers.get("Origin"), instance_header=self.headers.get("X-Baton-Instance"),
                nonce=server.nonce, need_instance=name == "shutdown")
            if not decision.allowed:
                self._reject(decision.status, decision.code)
                return
            self._launcher(name)
            return
        try:
            body = self._body() if method == "POST" else {}
        except ValueError:
            self._reject(400, "bad_request")
            return
        if kind == EXCHANGE:
            self._exchange(body)
            return
        project_id = path.split("/")[3] if path.startswith("/api/projects/") else None
        # A privileged approval is bound to (session, operation, project|host|destination, revision)
        # and consumed by the decision itself; nothing runs without it (AC-04, AC-07).
        confirmation = server.setup.confirmation_tuple(name, project_id, body) if kind == PRIVILEGED else None
        credentials = {"proof": self.headers.get("X-Baton-Proof"), "cookie_header": self.headers.get("Cookie"),
                       "sec_fetch_site": self.headers.get("Sec-Fetch-Site"), "origin": self.headers.get("Origin")}
        # The operation is recorded inside the same store transition that consumes the approval,
        # so a duplicate that arrives at any later moment sees "in progress" or the result.
        on_consume = (lambda session_id: server.setup.begin(confirmation, session_id)) if kind == PRIVILEGED else None
        decision = server.sessions.authorize(kind, confirmation=confirmation, on_consume=on_consume, **credentials)
        if not decision.allowed:
            if kind == PRIVILEGED and decision.code == "confirmation_required":
                # A repeated submission of an approval already used returns the recorded outcome
                # (or "in progress"); it never runs the operation a second time.
                again = server.sessions.authorize(WRITE, **credentials)
                replay = server.setup.replay(confirmation, again.session_id) if again.allowed else None
                if replay is not None:
                    self._json(replay["status"], replay["body"])
                    return
            self._json(decision.status, {"error": decision.code})
            return
        try:
            self._protected(name, path, parsed.query, body, decision.session_id, confirmation)
        except ProjectError as exc:
            self._json(PROJECT_STATUS.get(exc.code, 400), {"error": exc.code})
        except SetupError as exc:
            self._json(exc.status, {"error": exc.code, **exc.extra})
        except Exception:
            self._json(500, {"error": "internal_error"})

    def _static(self, path: str) -> None:
        filename, content_type = STATIC[path]
        try:
            body = (STATIC_ROOT / filename).read_bytes()
        except OSError:
            self._json(404, {"error": "not_found"})
            return
        self._send(200, body, content_type=content_type)

    def _launcher(self, name: str) -> None:
        server = self.server
        if name == "hello":
            self._json(200, {"nonce": server.nonce, "state": "ready"})
        elif name == "launch_token":
            self._json(200, {"token": server.sessions.issue_launch_token()})
        else:
            self._json(200, {"state": "stopping"})
            server.begin_shutdown()

    def _exchange(self, body: dict) -> None:
        result = self.server.sessions.exchange(
            body.get("token"), origin=self.headers.get("Origin"), sec_fetch_site=self.headers.get("Sec-Fetch-Site"),
            cookie_header=self.headers.get("Cookie"))
        if not result.decision.allowed:
            self._json(result.decision.status, {"error": result.decision.code})
            return
        cookies = [cookie_header_value(result.cookie_name, result.session_id)]
        cookies += [cookie_header_value(name, "", expire=True) for name in result.expire_cookies]
        self._json(200, {"proof": result.proof}, cookies=cookies)

    def _privileged(self, operation, project_id: str, body: dict, session_id: str, confirmation: tuple) -> None:
        setup = self.server.setup
        try:
            result = operation(project_id, body, session_id, confirmation)
        except ProjectError as exc:
            result = {"status": PROJECT_STATUS.get(exc.code, 400), "body": {"error": exc.code}}
        except SetupError as exc:
            result = {"status": exc.status, "body": {"error": exc.code, **exc.extra}}
        except Exception:
            result = {"status": 500, "body": {"error": "internal_error"}}
        if not result.get("deferred"):
            # A deferred operation (the AI request) records its own outcome when it finishes.
            setup.finish(confirmation, result)
        self._json(result["status"], result["body"])

    def _setup(self, name: str, project_id: str | None, body: dict, session_id: str, confirmation) -> bool:
        setup = self.server.setup

        def issue(action, target, revision):
            return self.server.sessions.issue_confirmation(session_id, action, target, revision)

        if name == "providers":
            self._json(200, setup.providers())
        elif name == "provider_refresh":
            self._json(200, setup.refresh_provider(self.path.split("/")[3]))
        elif name == "setup":
            self._json(200, setup.setup_view(project_id))
        elif name == "designate_policy":
            self._json(200, setup.designate_policy(project_id, body))
        elif name == "operation":
            self._json(200, setup.operation(project_id, self.path.split("/")[5], session_id))
        elif name == "save_policy":
            self._json(200, setup.save_policy(project_id, body))
        elif name == "save_routing":
            self._json(200, setup.save_routing(project_id, body))
        elif name == "routing_preview":
            self._json(200, setup.routing_preview(project_id, body))
        elif name == "install_preview":
            self._json(200, setup.install_preview(project_id, body, issue))
        elif name == "ai_preview":
            self._json(200, setup.ai_preview(project_id, body, issue))
        elif name == "install":
            self._privileged(setup.install, project_id, body, session_id, confirmation)
        elif name == "ai_request":
            self._privileged(setup.ai_request, project_id, body, session_id, confirmation)
        else:
            return False
        return True

    def _work(self, name: str, project_id: str | None, body: dict, session_id: str, confirmation) -> bool:
        """LOUNGE-WORK-001: the overview, the report box and what is started from them."""
        work, opener, desk = self.server.work, self.server.opener, self.server.desk

        def issue(action, target, revision):
            return self.server.sessions.issue_confirmation(session_id, action, target, revision)

        if name == "overview":
            due = self.server.chats.due()
            shown = work.overview()
            if due is not None:
                shown["schedule"] = sorted([*shown["schedule"], {"kind": "chats", "at": due}], key=lambda item: item["at"])
            self._json(200, shown)
        elif name == "report":
            self._json(200, work.report(project_id))
        elif name == "answer":
            self._json(200, work.answer(project_id, body))
        elif name == "answer_name":
            self._json(200, work.set_name(body))
        elif name == "open_keys":
            self._json(200, work.open_keys(self.server.origin))
        elif name == "choose_folder":
            self._json(200, work.choose_folder(lambda: self.server.stopping))
        elif name == "skills":
            self._json(200, self.server.skills.view(project_id))
        elif name == "skills_fetch":
            self._json(200, self.server.skills.fetch(project_id, body))
        elif name == "skills_answer":
            self._json(200, self.server.skills.answer(project_id, body))
        elif name == "skills_register":
            self._json(200, self.server.skills.register(project_id, body))
        elif name == "session_options":
            self._json(200, opener.options(project_id))
        elif name == "session_preview":
            self._json(200, opener.preview(project_id, body, issue))
        elif name == "open_session":
            self._privileged(opener.open, project_id, body, session_id, confirmation)
        elif name == "task_options":
            self._json(200, desk.options(project_id))
        elif name == "task_preview":
            self._json(200, desk.preview(project_id, body, issue))
        elif name == "add_task":
            self._privileged(desk.add, project_id, body, session_id, confirmation)
        elif name == "worker_preview":
            self._json(200, desk.worker_preview(project_id, body, issue))
        elif name == "start_worker":
            self._privileged(desk.start_worker, project_id, body, session_id, confirmation)
        elif name == "summary_preview":
            self._json(200, self.server.summary.preview(project_id, body, issue))
        elif name == "summary":
            self._privileged(self.server.summary.send, project_id, body, session_id, confirmation)
        else:
            return False
        return True

    def _chats(self, name: str, path: str, body: dict) -> bool:
        """LOUNGE-CHATS-001: the kept chats of this computer and what an analysis found in them."""
        chats, parts = self.server.chats, path.split("/")
        actions = {"chats": chats.view, "chats_collect": chats.start_collect, "chats_import": lambda: chats.import_old(body),
                   "chats_plan": lambda: chats.plan(body), "chats_analyse": lambda: chats.analyse(body),
                   "chats_daily": lambda: chats.set_daily(body), "chats_problem": lambda: chats.mark(body),
                   "chats_day": lambda: chats.day(parts[4]), "chats_talk": lambda: chats.talk(parts[5], parts[4])}
        if name not in actions:
            return False
        self._json(200, actions[name]())
        return True

    def _protected(self, name: str, path: str, query: str, body: dict, session_id: str, confirmation=None) -> None:
        registry = self.server.registry
        project_id = path.split("/")[3] if path.startswith("/api/projects/") else None
        if self._chats(name, path, body):
            return
        if self._setup(name, project_id, body, session_id, confirmation) or self._work(
                name, project_id, body, session_id, confirmation):
            return
        if name == "projects":
            self._json(200, {"projects": registry.list(), "settings": registry.lounge_settings()})
        elif name == "settings":
            self._json(200, registry.lounge_settings())
        elif name == "browse":
            values = parse_qs(query, max_num_fields=2).get("path", [])
            target = values[0] if values else (registry.lounge_settings()["default_folder"] or str(Path.home()))
            self._json(200, browse(target))
        elif name == "history":
            self._json(200, {"project_id": project_id, **registry.history(project_id)})
        elif name == "project_settings":
            self._json(200, registry.project_settings(project_id))
        elif name == "register":
            self._json(200, registry.register(body.get("path")))
        elif name == "reconnect":
            self._json(200, registry.reconnect(project_id, body.get("path"), confirm=body.get("confirm") is True))
        elif name == "archive":
            self._json(200, registry.archive(project_id))
        elif name == "save_project_settings":
            self._json(200, registry.save_project_settings(project_id, body.get("value")))
        elif name == "save_settings":
            self._json(200, registry.set_default_folder(body.get("default_folder")))
        elif name == "select":
            self._json(200, registry.select(body.get("project_id")))
        elif name == "end_session":
            cookie = self.server.sessions.end_session(session_id)
            self._json(200, {"state": "session_ended"},
                       cookies=[cookie_header_value(cookie, "", expire=True)] if cookie else [])
        elif name == "stop":
            self._json(200, {"state": "stopping"})
            self.server.begin_shutdown()
        else:
            self._json(404, {"error": "not_found"})


# --- server process ---------------------------------------------------------------------------
def _write_json(directory: Path, name: str, value: dict) -> None:
    """Atomically publish ``name``: readers see the complete old or new file, never a mix."""
    target = directory / name
    with json_replacement(target, value) as temporary:
        deadline = _monotonic() + REPLACE_RETRY_WINDOW
        while True:
            try:
                _replace(temporary, target)
                return
            except PermissionError:
                if _monotonic() >= deadline:
                    raise
                _sleep(RETRY_STEP)


def _acquire_server_lock(lock: ByteLock) -> bool:
    """Wait for a current launcher's probe, then contend for the original byte once.

    An e813973a server owns only byte zero. Retrying that byte could promote a
    loser as its owner shuts down. All three claims are released on handle close.
    """
    deadline = _monotonic() + LOCK_RETRY_WINDOW
    while not lock.claim_probe_gate():
        if _monotonic() >= deadline:
            return False
        _sleep(RETRY_STEP)
    return lock.try_acquire()


def _startup_error(paths: LoungePaths, code: str) -> None:
    try:
        if paths.dir.is_dir():
            _write_json(paths.dir, "startup-error.json", {"code": code})
    except OSError:
        pass


def serve(home: Path, *, port: int = 0, clock=time.time, identity=self_identity, grace: float = SHUTDOWN_GRACE,
          ready=None, protect=secure_dir) -> int:
    """Run one lounge server until a shutdown request; return a fixed exit code.

    The lounge directory is made (or verified) current-user-only before the lock, the
    record with its ``launch_key`` or any other state is touched.  An unsafe directory is
    left without any write from this process.
    """
    paths = LoungePaths(Path(os.path.abspath(home)))
    try:
        paths.dir.mkdir(parents=True, exist_ok=True)
        protect(paths.dir)
        ensure_private_file(paths.server_lock)
    except OSError:
        return EXIT_CODE_UNAVAILABLE
    try:
        lock = ByteLock(paths.server_lock)
    except OSError:
        _startup_error(paths, "lock_failed")
        return EXIT_CODE_UNAVAILABLE
    if not lock.claim_server() or not _acquire_server_lock(lock):
        lock.close()
        return EXIT_CODES["lounge_already_running"]
    httpd = None
    try:
        try:
            pid, image, created = identity()
            record = {"server_pid": pid, "server_image": image, "server_created": created, "port": None,
                      "nonce": secrets.token_hex(16), "launch_key": secrets.token_urlsafe(32), "state": "starting",
                      "started_at": clock(), "stopping_since": None}
            _write_json(paths.dir, "instance.json", record)
        except Exception:
            _startup_error(paths, "record_failed")
            return EXIT_CODE_UNAVAILABLE
        try:
            ensure_private_file(paths.registry)
            registry = Registry(paths.dir)
        except Exception:
            _startup_error(paths, "registry_failed")
            _remove(paths.instance)
            return EXIT_CODE_UNAVAILABLE

        def stopping():
            record.update(state="stopping", stopping_since=clock())
            _write_json(paths.dir, "instance.json", record)

        try:
            httpd = LoungeHTTPServer(port, nonce=record["nonce"], launch_key=record["launch_key"], registry=registry,
                                     clock=clock, on_stopping=stopping)
        except OSError:
            _startup_error(paths, "bind_failed")
            _remove(paths.instance)
            return EXIT_CODE_UNAVAILABLE
        record.update(port=httpd.server_port, state="ready")
        try:
            _write_json(paths.dir, "instance.json", record)
        except OSError:
            _startup_error(paths, "record_failed")
            _remove(paths.instance)
            return EXIT_CODE_UNAVAILABLE
        worker = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        worker.start()
        httpd.chats.watch()
        if ready is not None:
            ready(httpd)
        httpd.stop_requested.wait()
        deadline = time.monotonic() + grace
        while httpd.active_requests > 0 and time.monotonic() < deadline:
            time.sleep(0.05)
        httpd.shutdown()
        worker.join(timeout=5)
        _remove(paths.instance)
        return 0
    finally:
        if httpd is not None:
            httpd.chats.close()
            httpd.work.keys.close()
            httpd.server_close()
        lock.close()


def _remove(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def serve_main(env=None) -> int:
    return serve(lounge_home(env))
