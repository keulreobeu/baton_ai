"""The request boundary shared by the local pages, and bounded cleanup of a rejected request."""
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
import secrets
import time
from urllib.parse import urlsplit

MAX_REQUEST_BYTES = 16 * 1024
REQUEST_TIMEOUT_SECONDS = 5
STATIC_ROOT = Path(__file__).with_name("static")


def discard_rejected_body(handler, limit):
    """Discard bytes without parsing; never wait more than 0.2 seconds."""
    if type(limit) is not int or limit < 0:
        return 0
    if handler.headers.get_all('Transfer-Encoding') is not None:
        return 0
    lengths = handler.headers.get_all('Content-Length', [])
    if len(lengths) != 1:
        return 0
    value = lengths[0].strip(' \t')
    if not value or any(c < '0' or c > '9' for c in value):
        return 0
    length = 0
    for character in value:
        length = length * 10 + ord(character) - ord('0')
        if length > limit:
            return 0
    if not length:
        return 0
    try:
        previous = handler.connection.gettimeout()
    except OSError:
        return 0
    discarded = 0
    deadline = time.monotonic() + .2
    try:
        while discarded < length:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            timeout = min(.2, remaining)
            handler.connection.settimeout(min(timeout, previous) if previous is not None else timeout)
            count = len(handler.rfile.read1(min(8192, length-discarded)))
            if not count:
                break
            discarded += count
    except OSError:
        pass
    finally:
        try:
            handler.connection.settimeout(previous)
        except OSError:
            pass
    return discarded


class LocalPageHandler(BaseHTTPRequestHandler):
    """Loopback-only responses. The server supplies `origin` and `csrf_token`."""
    protocol_version = "HTTP/1.1"

    def setup(self, seconds=REQUEST_TIMEOUT_SECONDS) -> None:
        self.request.settimeout(seconds)
        super().setup()

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        # Base HTTP parser errors must use the same non-reflecting response boundary.
        self._json(code, {"error": "지원하지 않거나 올바르지 않은 HTTP 요청입니다."})

    def log_message(self, _format: str, *args: object) -> None:
        # Request paths, headers, and error values must not reach application logs.
        return

    def _send(self, status: int, body: bytes = b"", *, content_type: str = "application/json; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        )
        self.send_header("Connection", "close")
        self.end_headers()
        if body and self.command != "HEAD":
            try:
                self.wfile.write(body)
            except ConnectionError:
                pass
        self.close_connection = True

    def _json(self, status: int, value: object) -> None:
        body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send(status, body)

    def _host_is_local(self) -> bool:
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def _route(self) -> str | None:
        try:
            parsed = urlsplit(self.path)
        except ValueError:
            self._json(400, {"error": "요청 경로가 올바르지 않습니다."})
            return None
        if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
            self._json(400, {"error": "요청 경로가 올바르지 않습니다."})
            return None
        return parsed.path

    def _origin_and_csrf_valid(self) -> bool:
        origin = self.headers.get("Origin", "")
        token = self.headers.get("X-Baton-CSRF", "")
        return origin == self.server.origin and token.isascii() and secrets.compare_digest(token, self.server.csrf_token)

    def _guard_request(self) -> bool:
        if not self._host_is_local():
            discard_rejected_body(self, MAX_REQUEST_BYTES)
            self._json(421, {"error": "이 로컬 서버 주소는 허용되지 않습니다."})
            return False
        return True

    def _send_static(self, filename: str, content_type: str) -> None:
        try:
            body = (STATIC_ROOT / filename).read_bytes()
        except OSError:
            self._json(404, {"error": "정적 파일을 찾을 수 없습니다."})
            return
        self._send(200, body, content_type=content_type)
