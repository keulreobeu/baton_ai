"""LOUNGE-CHATS-001 AC-08: the chat page on its own, for `baton chats`. It imports nothing of the lounge.

It listens on 127.0.0.1 under a random address. Collecting reads files only; a request goes to Claude after the
button of the page, or at the daily time the owner switched on.
"""
from __future__ import annotations

from contextlib import closing
from http.server import ThreadingHTTPServer
import json
import secrets
import webbrowser

from .ai_delivery import AiDelivery, SetupError
from .chat_records import read_only
from .chats import ChatHistory, route
from .http_helpers import MAX_REQUEST_BYTES, STATIC_ROOT, LocalPageHandler, discard_rejected_body
from .memory import baton_home
from .private_dir import secure_dir

ASSETS = {"/static/credentials.css": "text/css; charset=utf-8", "/static/page.css": "text/css; charset=utf-8",
          "/static/chats-page.js": "text/javascript; charset=utf-8", "/static/chats.js": "text/javascript; charset=utf-8"}


class _Server(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, port, chats):
        self.chats = chats
        self.csrf_token, self.secret = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        super().__init__(("127.0.0.1", port), _Handler)

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.server_port}"

    @property
    def url(self):
        return f"{self.origin}/{self.secret}/"


class _Handler(LocalPageHandler):
    server: _Server

    def _inside(self):
        """The path behind the secret address, or None after an answer that says nothing about it."""
        path = self._route()
        if path is None:
            return None
        prefix = "/" + self.server.secret
        if not path.isascii() or not secrets.compare_digest(path[:len(prefix)], prefix) or path[len(prefix):len(prefix) + 1] != "/":
            self._json(404, {"error": "not_found"})
            return None
        return path[len(prefix):]

    def do_GET(self):  # noqa: N802
        if not self._guard_request():
            return
        path = self._inside()
        if path is None:
            return
        if path == "/":
            page = (STATIC_ROOT / "chats.html").read_text(encoding="utf-8").replace("__BATON_CSRF_TOKEN__", self.server.csrf_token)
            self._send(200, page.encode("utf-8"), content_type="text/html; charset=utf-8")
        elif path in ASSETS:
            self._send_static(path.removeprefix("/static/"), ASSETS[path])
        else:
            self._answer(route("GET", path), path, {})

    def do_POST(self):  # noqa: N802
        if not self._guard_request():
            return
        if not self._origin_and_csrf_valid():
            discard_rejected_body(self, MAX_REQUEST_BYTES)
            self._json(403, {"error": "request_not_allowed"})
            return
        path = self._inside()
        if path is None:
            return
        body = self._body()
        if body is None:
            self._json(400, {"error": "bad_request"})
            return
        self._answer(route("POST", path), path, body)

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length") or -1)
            if self.headers.get_content_type() != "application/json" or not 0 < length <= MAX_REQUEST_BYTES:
                return None
            value = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, OSError, RecursionError):
            return None
        return value if isinstance(value, dict) else None

    def _answer(self, name, path, body):
        """A fixed code for a refusal; never the text of an exception."""
        if name is None:
            self._json(404, {"error": "not_found"})
            return
        try:
            value = self.server.chats.act(name, body, *path.split("/")[4:])
        except SetupError as error:
            self._json(error.status, {"error": error.code})
        except Exception:
            self._json(500, {"error": "storage_unavailable"})
        else:
            self._json(200, value)


def connected(path):
    """The projects connected in the lounge, read only: their names, and Claude switched off, hold here too."""
    with closing(read_only(path)) as db:
        return [dict(row) for row in db.execute("SELECT name,root path,state FROM projects ORDER BY state='archived',registered_at")]


def create_server(*, port=0, home=None, chats=None):
    if chats is None:
        folder = (home or baton_home()) / "lounge"
        folder.mkdir(parents=True, exist_ok=True)
        secure_dir(folder)  # it keeps the text of private chats
        lounge = folder / "lounge.sqlite3"
        chats = ChatHistory(folder / "chats.sqlite3", projects=(lambda: connected(lounge)) if lounge.is_file() else None, delivery=AiDelivery())
    return _Server(port, chats)


def serve(*, port=0, open_browser=True):
    server = create_server(port=port)
    print(f"BATON 채팅 기록: {server.url}\n이 주소는 이번 실행에만 쓰이며 남에게 주면 안 됩니다. 매일 자동 실행은 이 창이 켜져 있는 동안만 됩니다. 종료하려면 Ctrl+C를 누르세요.", flush=True)
    server.chats.watch()
    if open_browser:
        try:
            webbrowser.open(server.url, new=2, autoraise=False)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.chats.close()
        server.server_close()
