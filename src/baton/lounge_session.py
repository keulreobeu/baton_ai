"""Login-free admission, sessions and origin-bound proofs for the lounge (ADR D3).

Everything here is a pure decision over in-memory state, an injected clock and an injected
random source.  The HTTP layer turns decisions into responses.  A session cookie only locates
a session; authority comes from the ``X-Baton-Proof`` header that the page keeps in
per-origin ``sessionStorage``.  Proofs and tokens are kept only as SHA-256 hashes.
"""
from __future__ import annotations

import functools
import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field

LAUNCH_TOKEN_TTL = 60.0
LAUNCH_TOKEN_LIMIT = 4
IDLE_TTL = 30 * 60.0
ABSOLUTE_TTL = 12 * 3600.0
SESSION_LIMIT = 8
ENDED_LIMIT = 32
UNKNOWN_COOKIE_EXPIRY_LIMIT = 16
CONFIRMATION_TTL = 5 * 60.0
COOKIE_PREFIX = "baton_lounge_sid_"
COOKIE_MAX_AGE = int(ABSOLUTE_TTL)
_TAG = re.compile(r"[0-9a-f]{12}")

PUBLIC, LAUNCHER, EXCHANGE, READ, WRITE, PRIVILEGED = "public", "launcher", "exchange", "read", "write", "privileged"
ERROR_CODES = ("proof_required", "proof_expired", "session_ended", "instance_changed",
               "origin_rejected", "confirmation_required", "launcher_only")


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def instance_tag(nonce: str) -> str:
    return _hash(nonce)[:8]


def parse_cookies(header: str | None) -> list[tuple[str, str]]:
    """All ``name=value`` pairs in order, keeping duplicate names (planted cookies)."""
    pairs = []
    for part in (header or "").split(";"):
        name, sep, value = part.strip().partition("=")
        if sep and name:
            pairs.append((name.strip(), value.strip()))
    return pairs


def _serialized(method):
    """Run one store transition under the store lock (the HTTP server calls from many threads)."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


@dataclass(frozen=True)
class Decision:
    allowed: bool
    status: int = 200
    code: str | None = None
    session_id: str | None = None

    @staticmethod
    def deny(status: int, code: str) -> "Decision":
        return Decision(False, status, code)


@dataclass
class Session:
    session_id: str
    tag: str
    proof_hash: str
    issued: float
    last_used: float


@dataclass
class Exchange:
    decision: Decision
    proof: str | None = None
    cookie_name: str | None = None
    session_id: str | None = None
    expire_cookies: list[str] = field(default_factory=list)
    ended_session_tag: str | None = None


class SessionStore:
    """Per server instance. Restarting the server creates a new store and a new nonce.

    Every public transition (token issue, exchange with one-use consumption and the
    eight-session bound, authorisation with expiry, session end, confirmations) runs under one
    re-entrant lock, so concurrent request threads see whole transitions only.
    """

    def __init__(self, nonce: str, origin: str, *, clock=time.time, token=secrets.token_urlsafe,
                 hex_token=secrets.token_hex):
        self.nonce = nonce
        self.origin = origin
        self.tag = instance_tag(nonce)
        self.clock = clock
        self._token = token
        self._hex = hex_token
        self.launch_tokens: OrderedDict[str, float] = OrderedDict()
        self.sessions: OrderedDict[str, Session] = OrderedDict()  # session_id -> Session
        self.ended: deque[tuple[str, str]] = deque(maxlen=ENDED_LIMIT)  # (proof hash, reason)
        self.confirmations: dict[str, tuple[str, str, str, str, float]] = {}
        self._lock = threading.RLock()

    # --- launcher-only admission -------------------------------------------------------
    @_serialized
    def issue_launch_token(self) -> str:
        now = self.clock()
        self._drop_expired_tokens(now)
        while len(self.launch_tokens) >= LAUNCH_TOKEN_LIMIT:
            self.launch_tokens.popitem(last=False)
        token = self._token(32)
        self.launch_tokens[_hash(token)] = now + LAUNCH_TOKEN_TTL
        return token

    def _drop_expired_tokens(self, now: float) -> None:
        for key in [k for k, expiry in self.launch_tokens.items() if expiry <= now]:
            del self.launch_tokens[key]

    @staticmethod
    def launcher_check(*, key_header: str | None, launch_key: str, origin_header: str | None,
                       instance_header: str | None = None, nonce: str | None = None,
                       need_instance: bool = False) -> Decision:
        """Launcher-only routes: exact ``launch_key``, no ``Origin``, current nonce for shutdown."""
        if origin_header is not None:
            return Decision.deny(403, "launcher_only")
        if not isinstance(key_header, str) or not key_header.isascii() or not hmac.compare_digest(key_header, launch_key):
            return Decision.deny(403, "launcher_only")
        if need_instance and (not isinstance(instance_header, str) or not instance_header.isascii()
                              or nonce is None or not hmac.compare_digest(instance_header, nonce)):
            return Decision.deny(403, "launcher_only")
        return Decision(True)

    # --- session exchange --------------------------------------------------------------
    @_serialized
    def exchange(self, token: object, *, origin: str | None, sec_fetch_site: str | None,
                 cookie_header: str | None) -> Exchange:
        if origin != self.origin or (sec_fetch_site is not None and sec_fetch_site != "same-origin"):
            return Exchange(Decision.deny(403, "origin_rejected"))
        now = self.clock()
        self._drop_expired_tokens(now)
        if not isinstance(token, str) or not token or not token.isascii() or len(token) > 128:
            return Exchange(Decision.deny(401, "proof_required"))
        key = _hash(token)
        if key not in self.launch_tokens:
            return Exchange(Decision.deny(401, "proof_required"))
        del self.launch_tokens[key]
        ended_tag = None
        for session in list(self.sessions.values()):
            if self._expired(session, now):
                self._end(session, "proof_expired")
        if len(self.sessions) >= SESSION_LIMIT:
            oldest = min(self.sessions.values(), key=lambda s: s.last_used)
            ended_tag = oldest.tag
            self._end(oldest, "session_ended")
        tag = self._new_tag()
        session_id = self._token(32)
        proof = f"{self.tag}.{self._token(32)}"
        self.sessions[session_id] = Session(session_id, tag, _hash(proof), now, now)
        live = {s.tag for s in self.sessions.values()}
        expire = []
        for name, _ in parse_cookies(cookie_header):
            if name.startswith(COOKIE_PREFIX) and name[len(COOKIE_PREFIX):] not in live and name not in expire:
                if len(expire) >= UNKNOWN_COOKIE_EXPIRY_LIMIT:
                    break
                expire.append(name)
        return Exchange(Decision(True, 200, None, session_id), proof, COOKIE_PREFIX + tag, session_id, expire,
                        ended_tag)

    def _new_tag(self) -> str:
        while True:
            tag = self._hex(6)
            if _TAG.fullmatch(tag) and all(s.tag != tag for s in self.sessions.values()):
                return tag

    @staticmethod
    def _expired(session: Session, now: float) -> bool:
        return now - session.last_used >= IDLE_TTL or now - session.issued >= ABSOLUTE_TTL

    def _end(self, session: Session, reason: str) -> None:
        self.sessions.pop(session.session_id, None)
        self.ended.append((session.proof_hash, reason))

    # --- protected requests ------------------------------------------------------------
    @_serialized
    def authorize(self, kind: str, *, proof: str | None, cookie_header: str | None,
                  sec_fetch_site: str | None, origin: str | None,
                  confirmation: tuple | None = None, on_consume=None) -> Decision:
        """Decision order of ADR D3 step 4–6 for read, write and privileged requests.

        ``on_consume(session_id)`` runs under the store lock right after a privileged
        confirmation is consumed, so the caller can record the operation before any duplicate
        submission of the same approval is judged (no window between use and record).
        """
        if kind not in (READ, WRITE, PRIVILEGED):
            raise ValueError("kind")
        if not isinstance(proof, str) or not proof:
            return Decision.deny(401, "proof_required")
        tag, sep, _ = proof.partition(".")
        if not sep or tag != self.tag:
            return Decision.deny(401, "instance_changed")
        digest = _hash(proof)
        for ended_hash, reason in self.ended:
            if hmac.compare_digest(ended_hash, digest):
                return Decision.deny(401, reason)
        session = next((s for s in self.sessions.values() if hmac.compare_digest(s.proof_hash, digest)), None)
        if session is None:
            return Decision.deny(401, "proof_required")
        now = self.clock()
        if self._expired(session, now):
            self._end(session, "proof_expired")
            return Decision.deny(401, "proof_expired")
        name = COOKIE_PREFIX + session.tag
        if not any(n == name and hmac.compare_digest(v, session.session_id)
                   for n, v in parse_cookies(cookie_header) if v.isascii()):
            return Decision.deny(401, "proof_required")
        if sec_fetch_site is not None and sec_fetch_site != "same-origin":
            return Decision.deny(403, "origin_rejected")
        if kind in (WRITE, PRIVILEGED) and origin != self.origin:
            return Decision.deny(403, "origin_rejected")
        if kind == PRIVILEGED:
            if not self._consume_confirmation(session.session_id, confirmation):
                return Decision.deny(403, "confirmation_required")
            if on_consume is not None:
                on_consume(session.session_id)
        session.last_used = now
        return Decision(True, 200, None, session.session_id)

    @_serialized
    def end_session(self, session_id: str) -> str | None:
        """End one session (``이 탭 연결 끝내기``); return its cookie name to expire."""
        session = self.sessions.get(session_id)
        if session is None:
            return None
        self._end(session, "session_ended")
        return COOKIE_PREFIX + session.tag

    # --- privileged confirmation -------------------------------------------------------
    @_serialized
    def issue_confirmation(self, session_id: str, action: str, target: str, content_hash: str) -> str:
        token = self._token(32)
        self.confirmations[_hash(token)] = (session_id, action, target, content_hash, self.clock() + CONFIRMATION_TTL)
        return token

    def _consume_confirmation(self, session_id: str, confirmation: tuple | None) -> bool:
        if not isinstance(confirmation, tuple) or len(confirmation) != 4:
            return False
        token, action, target, content_hash = confirmation
        if not isinstance(token, str) or not token.isascii():
            return False
        record = self.confirmations.pop(_hash(token), None)
        if record is None:
            return False
        owner, recorded_action, recorded_target, recorded_hash, expiry = record
        return (owner == session_id and recorded_action == action and recorded_target == target
                and recorded_hash == content_hash and self.clock() <= expiry)


def cookie_header_value(name: str, value: str, *, expire: bool = False) -> str:
    age = 0 if expire else COOKIE_MAX_AGE
    return f"{name}={'' if expire else value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={age}"
