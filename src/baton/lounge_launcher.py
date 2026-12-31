"""BATON lounge launcher, lifecycle commands and Windows shortcut (ADR D2, D9, D11).

``baton lounge`` is a short-lived launcher.  The server is a separate ``--serve`` process that
holds ``BATON_HOME/lounge/server.lock`` for its whole life and alone writes ``instance.json``.
Launchers serialise on ``launch.lock``.  The observed state maps to the O/S/D/C rows of the
Spec AC-13 command matrix; display goes through :mod:`baton.lounge_notify`.

All OS access is behind small adapters (clock, server client, server starter, browser,
process table) so the decision rules run offline against fakes.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from . import lounge_notify as notify

ARGUMENTS = "-m baton lounge"
LNK_NAME = "BATON 라운지.lnk"
LOG_LIMIT = 64 * 1024
RECORD_LIMIT = 64 * 1024
SNAPSHOT_FIELDS = ("nonce", "server_pid", "server_created", "server_image")
STATES = ("starting", "ready", "stopping")
EXIT_CODE_UNAVAILABLE = notify.EXIT_CODES["lounge_unavailable"]
DIAGNOSTIC_ID = re.compile(r"[0-9a-f]{12}")

FREE, READY, UNRESPONSIVE, STARTING, STOPPING, NO_RECORD = (
    "free", "ready", "unresponsive", "starting", "stopping", "no_record")


@dataclass
class Limits:
    """ADR O7 initial values; tests inject smaller ones."""
    launch_wait: float = 10.0
    start_wait: float = 20.0
    start_stale: float = 120.0
    record_wait: float = 20.0
    hello_timeout: float = 2.0
    hello_tries: int = 3
    stop_wait: float = 15.0
    stop_stale: float = 60.0
    release_wait: float = 10.0
    poll: float = 0.1


class SystemClock:
    def time(self) -> float:
        return time.time()

    def sleep(self, seconds: float) -> None:
        time.sleep(max(0.0, seconds))


def lounge_home(env=None) -> Path:
    """Absolute data home. A relative ``BATON_HOME`` is resolved once against this process's
    working directory; :class:`ProcessStarter` passes the absolute result to the server."""
    env = os.environ if env is None else env
    if env.get("BATON_HOME"):
        return Path(os.path.abspath(env["BATON_HOME"]))
    base = env.get("LOCALAPPDATA")
    return Path(os.path.abspath(Path(base) / "baton" if base else Path.home() / ".baton"))


# --- current-user-only state directory (ADR D2) ----------------------------------------------
class UnsafeHome(OSError):
    """The lounge directory cannot be made or verified current-user-only."""


def is_reparse(path) -> bool:
    try:
        info = os.lstat(path)
    except OSError:
        return False
    attributes = getattr(info, "st_file_attributes", 0)
    return stat.S_ISLNK(info.st_mode) or bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


_OWNER, _DACL, _PROTECTED = 0x1, 0x4, 0x80000000
_SE_FILE_OBJECT, _SE_DACL_PROTECTED, _ACCESS_ALLOWED = 1, 0x1000, 0


def _advapi32():
    import ctypes
    from ctypes import wintypes
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    p = ctypes.c_void_p
    advapi.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE))
    advapi.GetTokenInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, p, wintypes.DWORD,
                                           ctypes.POINTER(wintypes.DWORD))
    advapi.EqualSid.argtypes = (p, p)
    advapi.CopySid.argtypes = (wintypes.DWORD, p, p)
    advapi.GetLengthSid.restype = wintypes.DWORD
    advapi.GetLengthSid.argtypes = (p,)
    advapi.ConvertSidToStringSidW.argtypes = (p, ctypes.POINTER(wintypes.LPWSTR))
    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(p), ctypes.POINTER(wintypes.ULONG))
    advapi.GetSecurityDescriptorDacl.argtypes = (p, ctypes.POINTER(wintypes.BOOL), ctypes.POINTER(p),
                                                 ctypes.POINTER(wintypes.BOOL))
    advapi.GetSecurityDescriptorOwner.argtypes = (p, ctypes.POINTER(p), ctypes.POINTER(wintypes.BOOL))
    advapi.GetSecurityDescriptorControl.argtypes = (p, ctypes.POINTER(wintypes.WORD), ctypes.POINTER(wintypes.DWORD))
    advapi.SetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi.SetNamedSecurityInfoW.argtypes = (wintypes.LPWSTR, ctypes.c_int, wintypes.DWORD, p, p, p, p)
    advapi.GetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi.GetNamedSecurityInfoW.argtypes = (wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, ctypes.POINTER(p),
                                             ctypes.POINTER(p), ctypes.POINTER(p), ctypes.POINTER(p), ctypes.POINTER(p))
    advapi.GetAclInformation.argtypes = (p, p, wintypes.DWORD, ctypes.c_int)
    advapi.GetAce.argtypes = (p, wintypes.DWORD, ctypes.POINTER(p))
    return advapi


def _local_free(pointer) -> None:
    import ctypes
    if pointer:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(pointer))


def _token_sid(cls: int):
    """SID copied from this process token: class 1 = TokenUser, 4 = TokenOwner (default owner)."""
    import ctypes
    from ctypes import wintypes
    advapi = _advapi32()
    kernel32 = _kernel32()
    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(kernel32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
        raise UnsafeHome("token_unavailable")
    try:
        size = wintypes.DWORD(0)
        advapi.GetTokenInformation(token, cls, None, 0, ctypes.byref(size))
        buffer = ctypes.create_string_buffer(max(size.value, 16))
        if not advapi.GetTokenInformation(token, cls, buffer, size, ctypes.byref(size)):
            raise UnsafeHome("token_unavailable")
        sid_pointer = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p))[0]
        length = advapi.GetLengthSid(sid_pointer)
        sid = ctypes.create_string_buffer(length)
        if not advapi.CopySid(length, sid, sid_pointer):
            raise UnsafeHome("token_unavailable")
        return sid
    finally:
        kernel32.CloseHandle(token)


def current_user_sid():
    """(SID buffer, SID string) of the token user of this process (Windows only)."""
    import ctypes
    from ctypes import wintypes
    advapi = _advapi32()
    sid = _token_sid(1)
    text = wintypes.LPWSTR()
    if not advapi.ConvertSidToStringSidW(sid, ctypes.byref(text)):
        raise UnsafeHome("token_unavailable")
    try:
        value = text.value
    finally:
        _local_free(ctypes.cast(text, ctypes.c_void_p).value)
    return sid, value


def _effective_private_allow(flags: int, mask: int, *, directory: bool) -> bool:
    # FILE_ALL_ACCESS (or GENERIC_ALL), applicable to the object itself. A
    # directory must also pass the full grant to both files and subdirectories.
    full = (mask & 0x001F01FF) == 0x001F01FF or bool(mask & 0x10000000)
    return full and not (flags & 0x08) and (not directory or (flags & 0x07) == 0x03)


def _windows_state(path: Path, sid) -> tuple[str, bool, int, int]:
    """(owner kind, DACL protected, allow ACEs for the user, any other ACE) read from the path.

    Owner kind is ``user`` (the token user), ``default`` (this token's default owner, e.g. the
    Administrators group of an elevated token that created the folder) or ``other``.
    """
    import ctypes
    from ctypes import wintypes
    advapi = _advapi32()
    owner, dacl, descriptor = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    error = advapi.GetNamedSecurityInfoW(str(path), _SE_FILE_OBJECT, _OWNER | _DACL, ctypes.byref(owner), None,
                                         ctypes.byref(dacl), None, ctypes.byref(descriptor))
    if error in (2, 3):
        raise FileNotFoundError(str(path))
    if error:
        raise UnsafeHome("acl_unreadable")
    try:
        if owner.value and advapi.EqualSid(owner, sid):
            kind = "user"
        elif owner.value and advapi.EqualSid(owner, _token_sid(4)):
            kind = "default"
        else:
            kind = "other"
        control, revision = wintypes.WORD(), wintypes.DWORD()
        if not advapi.GetSecurityDescriptorControl(descriptor, ctypes.byref(control), ctypes.byref(revision)):
            raise UnsafeHome("acl_unreadable")
        if not dacl.value:  # a NULL DACL grants everyone everything
            return kind, False, 0, 1

        class Size(ctypes.Structure):
            _fields_ = (("count", wintypes.DWORD), ("used", wintypes.DWORD), ("free", wintypes.DWORD))
        size = Size()
        if not advapi.GetAclInformation(dacl, ctypes.byref(size), ctypes.sizeof(size), 2):  # AclSizeInformation
            raise UnsafeHome("acl_unreadable")
        mine = others = 0
        directory = path.is_dir()
        for index in range(size.count):
            ace = ctypes.c_void_p()
            if not advapi.GetAce(dacl, index, ctypes.byref(ace)):
                raise UnsafeHome("acl_unreadable")
            header = ctypes.cast(ace, ctypes.POINTER(ctypes.c_ubyte))
            mask = wintypes.DWORD.from_address(ace.value + 4).value
            if (header[0] == _ACCESS_ALLOWED and advapi.EqualSid(ctypes.c_void_p(ace.value + 8), sid)
                    and _effective_private_allow(header[1], mask, directory=directory)):
                mine += 1  # ACCESS_ALLOWED_ACE: 4-byte header, 4-byte mask, then the SID
            else:
                others += 1
        return kind, bool(control.value & _SE_DACL_PROTECTED), mine, others
    finally:
        _local_free(descriptor.value)


def _windows_restrict(path: Path, sid, text: str, *, owner: bool) -> None:
    import ctypes
    from ctypes import wintypes
    advapi = _advapi32()
    descriptor = ctypes.c_void_p()
    flags = "OICI" if path.is_dir() else ""
    sddl = f"O:{text}D:P(A;{flags};FA;;;{text})"
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(descriptor), None):
        raise UnsafeHome("acl_unwritable")
    try:
        dacl, present, defaulted = ctypes.c_void_p(), wintypes.BOOL(), wintypes.BOOL()
        if not advapi.GetSecurityDescriptorDacl(descriptor, ctypes.byref(present), ctypes.byref(dacl),
                                                ctypes.byref(defaulted)):
            raise UnsafeHome("acl_unwritable")
        info = _DACL | _PROTECTED | (_OWNER if owner else 0)
        error = advapi.SetNamedSecurityInfoW(str(path), _SE_FILE_OBJECT, info, sid if owner else None, None,
                                             dacl, None)
        if error:
            raise UnsafeHome("acl_unwritable")
    finally:
        _local_free(descriptor.value)


def private_state(path: Path) -> str | None:
    """Return None when ``path`` is a current-user-only directory, else a fixed reason code."""
    path = Path(path)
    if is_reparse(path):
        return "reparse_point"
    if not path.is_dir():
        return "not_directory"
    if os.name != "nt":
        info = os.stat(path)
        if info.st_uid != os.geteuid():
            return "foreign_owner"
        return "shared_access" if info.st_mode & 0o077 else None
    sid, _ = current_user_sid()
    kind, protected, mine, others = _windows_state(path, sid)
    if kind == "other":
        return "foreign_owner"
    if kind != "user" or not protected or mine < 1 or others:
        return "shared_access"
    return None


def check_private_file(path: Path, *, fresh: bool = False) -> None:
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & 0x400):
        raise UnsafeHome("unsafe_state_file")
    if os.name != "nt":
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise UnsafeHome("shared_state_file")
        return
    sid, text = current_user_sid()
    kind, _, mine, others = _windows_state(path, sid)
    if fresh and kind == "default" and mine and not others:
        _windows_restrict(path, sid, text, owner=True)
        kind, _, mine, others = _windows_state(path, sid)
    # An elevated process creates files owned by its Administrators group. The access list still names
    # only this user, and an administrator could take any file anyway.
    if kind not in ("user", "default") or not mine or others:
        raise UnsafeHome("shared_state_file")


def check_existing_file(path: Path) -> None:
    try:
        check_private_file(path)
    except FileNotFoundError:
        pass  # an optional record or a concurrent completed replacement


def ensure_private_file(path: Path) -> None:
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
    except FileExistsError:
        check_private_file(path)
    else:
        try:
            check_private_file(path, fresh=True)
        finally:
            os.close(fd)


@contextmanager
def json_replacement(target: Path, value: dict):
    """Write only into a newly created private file in the protected directory."""
    if private_state(target.parent) is not None:
        raise UnsafeHome("shared_directory")
    check_existing_file(target)
    fd, name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            check_private_file(temporary, fresh=True)
            json.dump(value, stream, ensure_ascii=False)
        check_private_file(temporary)
        yield temporary
    finally:
        temporary.unlink(missing_ok=True)


def _check_retained_state(path: Path) -> None:
    for entry in path.iterdir():
        name = entry.name.casefold()
        if (name in {"instance.json", "startup-error.json", "launcher-last.json", "launcher.log",
                     "launcher.log.1", "lounge.sqlite3"} or name.startswith("lounge.sqlite3-")
                or name.endswith(".tmp")):
            check_existing_file(entry)


def secure_dir(path: Path) -> None:
    """Make ``path`` (an existing directory) current-user-only, then verify it; raise UnsafeHome.

    Windows: owner = token user and a protected DACL with one inheritable full-control ACE for
    that user, so files and temporary replacements created inside inherit only that ACE.
    A directory owned by anyone other than this user or this token's default owner is never
    taken over; it is refused.
    """
    path = Path(path)
    reason = private_state(path)
    if reason in ("reparse_point", "not_directory", "foreign_owner"):
        raise UnsafeHome(reason)
    # A previously disclosed record cannot become trustworthy by propagating
    # a new directory ACL. Inspect retained state before changing inheritance.
    _check_retained_state(path)
    if reason is None:
        return
    if os.name != "nt":
        os.chmod(path, 0o700)
    else:
        sid, text = current_user_sid()
        kind, _, _, _ = _windows_state(path, sid)
        _windows_restrict(path, sid, text, owner=kind != "user")
    reason = private_state(path)
    if reason is not None:
        raise UnsafeHome(reason)
    _check_retained_state(path)


class LoungePaths:
    def __init__(self, home: Path):
        self.home = Path(home)
        self.dir = self.home / "lounge"
        self.launch_lock = self.dir / "launch.lock"
        self.server_lock = self.dir / "server.lock"
        self.instance = self.dir / "instance.json"
        self.startup_error = self.dir / "startup-error.json"
        self.log = self.dir / "launcher.log"
        self.last = self.dir / "launcher-last.json"
        self.registry = self.dir / "lounge.sqlite3"


# --- OS byte-range locks (same primitive as runtime.execution_lock) ----------------------
class ByteLock:
    def __init__(self, path: Path, *, create: bool = True):
        self.path = Path(path)
        self.stream = None
        self.held = False
        self.directory_locks = []
        if create:
            self.stream = self.path.open("a+b")
            if self.path.stat().st_size == 0:
                self.stream.write(b"0")
                self.stream.flush()
        else:
            self.stream = self.path.open("rb")

    def claim_server(self) -> bool:
        """Elect one current server before it waits for any current launcher probe."""
        return self._claim(1, self.path.parent)

    def claim_probe_gate(self) -> bool:
        """Serialize launcher observation with the server's one ownership attempt."""
        return self._claim(2, self.path.parent.parent)

    def _claim(self, offset: int, directory: Path) -> bool:
        try:
            if os.name == "nt":
                import msvcrt
                self.stream.seek(offset)
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fd = os.open(directory, os.O_RDONLY)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    os.close(fd)
                    raise
                self.directory_locks.append(fd)
            return True
        except OSError:
            return False

    def try_acquire(self) -> bool:
        if self.held:
            return True
        self.stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        self.held = True
        return True

    def release(self) -> None:
        if self.held:
            self.stream.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(self.stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.stream, fcntl.LOCK_UN)
            except OSError:
                pass
            self.held = False

    def close(self) -> None:
        self.release()
        if self.stream is not None:
            self.stream.close()
            self.stream = None
        while self.directory_locks:
            os.close(self.directory_locks.pop())


def server_lock_free(paths: LoungePaths) -> bool:
    """Non-blocking test of ``server.lock`` without creating or writing it."""
    try:
        lock = ByteLock(paths.server_lock, create=False)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    try:
        return lock.claim_probe_gate() and lock.try_acquire()
    finally:
        lock.close()


# --- instance record -----------------------------------------------------------------------
@dataclass(frozen=True)
class Record:
    server_pid: int
    server_image: str
    server_created: int
    port: int | None
    nonce: str
    launch_key: str
    state: str
    started_at: float
    stopping_since: float | None

    @property
    def snapshot(self) -> tuple:
        return (self.nonce, self.server_pid, self.server_created, self.server_image)


def parse_record(raw: bytes) -> Record | None:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(value, dict) or "launcher_child_pid" in value:
        return None
    try:
        pid, image, created = value["server_pid"], value["server_image"], value["server_created"]
        port, nonce, key, state = value["port"], value["nonce"], value["launch_key"], value["state"]
        started, stopping = value["started_at"], value.get("stopping_since")
    except KeyError:
        return None
    if (type(pid) is not int or pid <= 0 or not isinstance(image, str) or not image
            or type(created) is not int or not isinstance(nonce, str) or not nonce
            or not isinstance(key, str) or not key or state not in STATES
            or not isinstance(started, (int, float)) or isinstance(started, bool)):
        return None
    if port is not None and (type(port) is not int or not 0 < port < 65536):
        return None
    if state == "ready" and port is None:
        return None
    if stopping is not None and (not isinstance(stopping, (int, float)) or isinstance(stopping, bool)):
        return None
    if state == "stopping" and stopping is None:
        return None
    return Record(pid, image, created, port, nonce, key, state, float(started),
                  None if stopping is None else float(stopping))


def open_shared(path: Path):
    """Open ``path`` for binary reading, sharing read, write and delete access.

    The handle never blocks the server's final ``instance.json`` removal and always reads one
    complete file.  Windows still refuses ``os.replace`` onto a file that any reader holds open,
    so publication itself relies on the server's bounded replace retry (lounge_server).
    """
    if os.name != "nt":
        return open(path, "rb")
    import ctypes
    import msvcrt
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                     wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    # GENERIC_READ, FILE_SHARE_READ | WRITE | DELETE, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL
    handle = kernel32.CreateFileW(str(path), 0x80000000, 0x7, None, 3, 0x80, None)
    if handle is None or handle == wintypes.HANDLE(-1).value:
        error = ctypes.get_last_error()
        if error in (2, 3):
            raise FileNotFoundError(error, "not found")
        raise OSError(error, "open failed")
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    except OSError:
        kernel32.CloseHandle(handle)
        raise
    return os.fdopen(descriptor, "rb")


def read_shared(path: Path, limit: int = RECORD_LIMIT) -> bytes:
    """At most ``limit + 1`` bytes through :func:`open_shared`."""
    with open_shared(path) as stream:
        return stream.read(limit + 1)


def read_record(paths: LoungePaths) -> Record | None:
    try:
        check_private_file(paths.instance)
        raw = read_shared(paths.instance)
    except OSError:
        return None
    if len(raw) > RECORD_LIMIT:
        return None
    return parse_record(raw)


def diagnostic_id(snapshot: tuple) -> str:
    """SHA-256 prefix (12) of (nonce, server_pid, server_created, server_image)."""
    canonical = json.dumps(list(snapshot), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


# --- adapters --------------------------------------------------------------------------------
class HttpServerClient:
    """Launcher-only HTTP calls: exact Host, ``launch_key`` header, never an Origin header."""

    def _call(self, record: Record, method: str, path: str, timeout: float, headers=None):
        import http.client
        if record.port is None:
            return None
        connection = http.client.HTTPConnection("127.0.0.1", record.port, timeout=timeout)
        try:
            all_headers = {"X-Baton-Launch-Key": record.launch_key, "Content-Length": "0"}
            all_headers.update(headers or {})
            connection.request(method, path, headers=all_headers)
            response = connection.getresponse()
            body = response.read(4096)
            if response.status != 200:
                return None
            value = json.loads(body.decode("utf-8"))
            return value if isinstance(value, dict) else None
        except (OSError, ValueError, http.client.HTTPException):
            return None
        finally:
            connection.close()

    def hello(self, record: Record, timeout: float) -> str | None:
        value = self._call(record, "GET", "/api/hello", timeout)
        return value.get("nonce") if value else None

    def launch_token(self, record: Record, timeout: float) -> str | None:
        value = self._call(record, "POST", "/api/launch-token", timeout)
        token = value.get("token") if value else None
        return token if isinstance(token, str) and token.isascii() else None

    def shutdown(self, record: Record, nonce: str, timeout: float) -> bool:
        value = self._call(record, "POST", "/api/shutdown", timeout, {"X-Baton-Instance": nonce})
        return bool(value)


def server_interpreter(executable: str | None = None) -> str:
    """``python.exe``, never ``pythonw.exe``: only a console program can hold the hidden console below."""
    path = Path(executable or sys.executable)
    if os.name == "nt" and path.name.lower() == "pythonw.exe" and (path.parent / "python.exe").is_file():
        return str(path.parent / "python.exe")
    return str(path)


class ProcessStarter:
    """Start ``-m baton lounge --serve`` as a detached process of this interpreter.

    The child always receives the launcher's absolute data home, so a relative ``BATON_HOME``
    cannot resolve differently under the child's working directory.
    """

    def __init__(self, executable: str | None = None, env=None):
        self.executable = executable
        self.env = env

    def start(self, paths: LoungePaths):
        argv = [server_interpreter(self.executable), "-m", "baton", "lounge", "--serve"]
        env = dict(os.environ if self.env is None else self.env)
        env["BATON_HOME"] = str(paths.home)
        options = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       close_fds=True, env=env, cwd=str(Path(argv[0]).parent))
        if os.name == "nt":
            # A console of its own that is never shown.  Git and every other command the server runs
            # inherit it; with no console at all, each of them would open a window for a moment.
            base = 0x08000000 | 0x00000200  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
            try:
                child = subprocess.Popen(argv, creationflags=base | 0x01000000, **options)  # + BREAKAWAY
            except OSError:
                child = subprocess.Popen(argv, creationflags=base, **options)
        else:
            child = subprocess.Popen(argv, start_new_session=True, **options)
        # Embedded launchers reap the child when it exits. A one-shot launcher may exit
        # immediately: the daemon owns the Popen until then and never joins at shutdown.
        threading.Thread(target=child.wait, name="lounge-child-wait", daemon=True).start()
        return child


class Browser:
    """Open the default browser; ``BATON_LOUNGE_BROWSER=none`` (Plan K2) skips opening."""

    def __init__(self, env=None):
        self.env = os.environ if env is None else env

    def __call__(self, url: str) -> bool:
        if self.env.get("BATON_LOUNGE_BROWSER", "") == "none":
            return True
        import webbrowser
        try:
            return bool(webbrowser.open(url))
        except Exception:
            return False


class OwnerUnverified(Exception):
    pass


class WindowsProcesses:
    """``OpenProcess`` once, then read creation time and image through that same handle."""
    ACCESS = 0x1000 | 0x0001 | 0x00100000  # QUERY_LIMITED_INFORMATION | TERMINATE | SYNCHRONIZE

    def open(self, pid: int):
        import ctypes
        kernel32 = _kernel32()
        handle = kernel32.OpenProcess(self.ACCESS, False, int(pid))
        if not handle:
            error = ctypes.get_last_error()
            raise OwnerUnverified({87: "not_found", 5: "access_denied"}.get(error, "query_failed"))
        return WindowsHandle(handle)


def _kernel32():
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
    kernel32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD))
    kernel32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    return kernel32


def _handle_created(kernel32, handle) -> int:
    import ctypes
    from ctypes import wintypes
    times = [wintypes.FILETIME() for _ in range(4)]
    if not kernel32.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
        raise OwnerUnverified("query_failed")
    return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime


def _handle_image(kernel32, handle) -> str:
    import ctypes
    from ctypes import wintypes
    size = wintypes.DWORD(32768)
    buffer = ctypes.create_unicode_buffer(size.value)
    if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
        raise OwnerUnverified("query_failed")
    return buffer.value


class WindowsHandle:
    def __init__(self, handle):
        self.value = handle
        self._kernel32 = _kernel32()

    def created(self) -> int:
        return _handle_created(self._kernel32, self.value)

    def image(self) -> str:
        return _handle_image(self._kernel32, self.value)

    def terminate(self) -> bool:
        return bool(self._kernel32.TerminateProcess(self.value, 1))

    def close(self) -> None:
        if self.value:
            self._kernel32.CloseHandle(self.value)
            self.value = None


def self_identity() -> tuple[int, str, int]:
    """(pid, OS-reported image path, OS-reported creation time) of this process."""
    if os.name != "nt":
        return os.getpid(), sys.executable, int(time.time() * 10_000_000)
    kernel32 = _kernel32()
    handle = kernel32.GetCurrentProcess()
    return os.getpid(), _handle_image(kernel32, handle), _handle_created(kernel32, handle)


# --- decisions -------------------------------------------------------------------------------
@dataclass
class Result:
    code: str
    cause: str | None = None
    snapshot: tuple | None = None
    diag_id: str | None = None


@dataclass
class Observation:
    kind: str
    record: Record | None = None
    released_from: str | None = None


@dataclass
class Effects:
    """Per-call effect counters, kept for logging and offline assertions."""
    server_starts: int = 0
    tokens: int = 0
    browser_opens: int = 0
    shutdown_requests: int = 0
    handle_opens: int = 0
    terminations: int = 0
    log: list = field(default_factory=list)


class Lounge:
    def __init__(self, home: Path, *, limits: Limits | None = None, clock=None, client=None, starter=None,
                 browser=None, processes=None, make_dir=None, protect=None, env=None):
        self.paths = LoungePaths(Path(os.path.abspath(home)))
        self.limits = limits or Limits()
        self.clock = clock or SystemClock()
        self.client = client or HttpServerClient()
        self.starter = starter or ProcessStarter(env=env)
        self.browser = browser or Browser(env)
        self.processes = processes or WindowsProcesses()
        self.make_dir = make_dir or (lambda path: path.mkdir(parents=True, exist_ok=True))
        self.protect = protect or secure_dir
        self.effects = Effects()
        self.launch_lock: ByteLock | None = None
        self.home_usable = False
        self.launcher_child_pid: int | None = None
        self.child = None  # the started server process object; never waited on by the launcher
        self._skip_on_failure = False

    # --- data home and launch.lock ---------------------------------------------------
    def _prepare_home(self) -> bool:
        """Data home check before any lock. Unusable: nothing is written anywhere.

        ``BATON_HOME/lounge`` must be (or become) current-user-only before any state in it is
        read, trusted or written (ADR D2), whether the home is the default or overridden.
        """
        self.home_usable = False
        home = self.paths.home
        try:
            if home.exists() and not home.is_dir():
                return False
            self.make_dir(self.paths.dir)
            if not self.paths.dir.is_dir():
                return False
            self.protect(self.paths.dir)
            check_existing_file(self.paths.server_lock)
            ensure_private_file(self.paths.launch_lock)
            self.launch_lock = ByteLock(self.paths.launch_lock)
        except OSError:
            self.launch_lock = None
            return False
        self.home_usable = True
        return True

    def _acquire_launch(self) -> bool:
        deadline = self.clock.time() + self.limits.launch_wait
        while True:
            if self.launch_lock.try_acquire():
                return True
            if self.clock.time() >= deadline:
                return False
            self.clock.sleep(self.limits.poll)

    def _release_launch(self) -> None:
        if self.launch_lock is not None:
            self.launch_lock.close()
            self.launch_lock = None

    def _begin(self) -> Result | None:
        if not self._prepare_home():
            return Result("lounge_unavailable", "home_unusable")
        if not self._acquire_launch():
            self._release_launch()
            return Result("lounge_launch_busy")
        return None

    # --- observation -----------------------------------------------------------------
    def _hello_ok(self, record: Record) -> bool:
        for _ in range(self.limits.hello_tries):
            if self.client.hello(record, self.limits.hello_timeout) == record.nonce:
                return True
        return False

    def _wait_released(self, seconds: float) -> bool:
        deadline = self.clock.time() + seconds
        while True:
            if server_lock_free(self.paths):
                return True
            if self.clock.time() >= deadline:
                return False
            self.clock.sleep(self.limits.poll)

    def observe(self) -> Observation:
        """Classify the server: free, ready (hello nonce matched), unresponsive, starting, stopping, no record."""
        record_deadline = start_deadline = stop_deadline = None
        phase = None
        while True:
            if server_lock_free(self.paths):
                return Observation(FREE, released_from=phase)
            record = read_record(self.paths)
            now = self.clock.time()
            if record is None:
                if record_deadline is None:
                    record_deadline = now + self.limits.record_wait
                if now >= record_deadline:
                    return Observation(NO_RECORD)
                phase = phase or "record"
                self.clock.sleep(self.limits.poll)
                continue
            record_deadline = None
            if record.state == "ready":
                if self._hello_ok(record):
                    return Observation(READY, record)
                if server_lock_free(self.paths):
                    return Observation(FREE, released_from="ready")
                return Observation(UNRESPONSIVE, record)
            if record.state == "starting":
                if start_deadline is None:
                    if now - record.started_at > self.limits.start_stale:
                        return Observation(UNRESPONSIVE, record)
                    start_deadline = now + self.limits.start_wait
                if now >= start_deadline:
                    return Observation(STARTING, record)
                phase = "starting"
                self.clock.sleep(self.limits.poll)
                continue
            if stop_deadline is None:
                if now - record.stopping_since > self.limits.stop_stale:
                    return Observation(UNRESPONSIVE, record)
                stop_deadline = now + self.limits.stop_wait
            if now >= stop_deadline:
                return Observation(STOPPING, record)
            phase = "stopping"
            self.clock.sleep(self.limits.poll)

    # --- admission (O rows) ----------------------------------------------------------
    def _issue(self, record: Record):
        token = self.client.launch_token(record, self.limits.hello_timeout)
        if token is None:
            return None
        self.effects.tokens += 1
        return f"http://127.0.0.1:{record.port}/?launch={token}"

    def _start_server(self, *, replacement: bool = False):
        """Start one server from a free lock and wait for ``ready`` (O04/O05/O08/O09, C06)."""
        old = read_record(self.paths)
        old_nonce = old.nonce if old else None
        try:
            self.paths.startup_error.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass
        self.effects.server_starts += 1
        try:
            child = self.starter.start(self.paths)
        except OSError:
            return Result("lounge_unavailable", "server_exited"), None
        self.child = child
        self.launcher_child_pid = getattr(child, "pid", None)
        deadline = self.clock.time() + self.limits.start_wait
        while True:
            if self.paths.startup_error.exists():
                return Result("lounge_unavailable", "server_exited"), None
            free = server_lock_free(self.paths)
            record = read_record(self.paths)
            if not free and record is not None and record.nonce != old_nonce and record.state == "ready":
                if not self._hello_ok(record):
                    return Result("lounge_recovery_failed" if replacement else "lounge_unresponsive",
                                  snapshot=None if replacement else record.snapshot), None
                url = self._issue(record)
                if url is None:
                    return Result("lounge_recovery_failed" if replacement else "lounge_unresponsive",
                                  snapshot=None if replacement else record.snapshot), None
                return None, url
            if free and child.poll() is not None:
                return Result("lounge_unavailable", "server_exited"), None
            if self.clock.time() >= deadline:
                return Result("lounge_starting"), None
            self.clock.sleep(self.limits.poll)

    def _admit_locked(self):
        """One O-row judgment under ``launch.lock``. Returns (failure Result | None, url | None)."""
        observation = self.observe()
        if observation.kind == FREE:
            return self._start_server()
        if observation.kind == READY:
            url = self._issue(observation.record)
            if url is None:
                return Result("lounge_unresponsive", snapshot=observation.record.snapshot), None
            return None, url
        if observation.kind == UNRESPONSIVE:
            return Result("lounge_unresponsive", snapshot=observation.record.snapshot), None
        if observation.kind == STARTING:
            return Result("lounge_starting"), None
        if observation.kind == STOPPING:
            return Result("lounge_stopping"), None
        return Result("lounge_owner_unverified"), None

    def _open(self, url: str) -> Result:
        self.effects.browser_opens += 1
        try:
            opened = bool(self.browser(url))
        except Exception:
            opened = False
        return Result("opened") if opened else Result("lounge_browser_failed")

    def admission(self) -> Result:
        failure = self._begin()
        if failure:
            return failure
        try:
            failure, url = self._admit_locked()
        finally:
            self._release_launch()
        return failure if failure else self._open(url)

    # --- stop and restart (S rows) ---------------------------------------------------
    def stop(self) -> Result:
        failure = self._begin()
        if failure:
            return failure
        try:
            observation = self.observe()
            if observation.kind == FREE:
                return Result("lounge_stopped" if observation.released_from == "stopping" else "lounge_not_running")
            if observation.kind == READY:
                self.effects.shutdown_requests += 1
                self.client.shutdown(observation.record, observation.record.nonce, self.limits.hello_timeout)
                released = self._wait_released(self.limits.stop_wait)
                return Result("lounge_stopped" if released else "lounge_stop_timeout")
            if observation.kind == STARTING:
                return Result("lounge_starting")
            if observation.kind == STOPPING:
                return Result("lounge_stop_timeout")
            if observation.kind == UNRESPONSIVE:
                return Result("lounge_unresponsive")
            return Result("lounge_owner_unverified")
        finally:
            self._release_launch()

    def restart(self) -> Result:
        result = self.stop()
        if result.code not in ("lounge_stopped", "lounge_not_running"):
            return result
        self.home_usable = False
        return self.admission()

    # --- diagnosis (D rows): query only ----------------------------------------------
    def diagnose(self) -> Result:
        failure = self._begin()
        if failure:
            return failure
        try:
            observation = self.observe()
        finally:
            self._release_launch()
        kind = observation.kind
        if kind == FREE:
            return Result("lounge_not_running")
        if kind == READY:
            return Result("lounge_recovery_skipped")
        if kind == STARTING:
            return Result("lounge_starting")
        if kind == STOPPING:
            return Result("lounge_stopping")
        if kind == UNRESPONSIVE:
            snapshot = observation.record.snapshot
            return Result("lounge_unresponsive", snapshot=snapshot, diag_id=diagnostic_id(snapshot))
        return Result("lounge_owner_unverified")

    # --- recovery (C rows) -----------------------------------------------------------
    def recover(self, *, snapshot: tuple | None = None, confirm_id: str | None = None) -> Result:
        if confirm_id is not None and not (isinstance(confirm_id, str) and DIAGNOSTIC_ID.fullmatch(confirm_id)):
            raise ValueError("confirm_id")  # validated before any lock, directory or process effect
        failure = self._begin()
        if failure:
            return failure
        try:
            failure, url = self._recover_locked(snapshot, confirm_id)
        finally:
            self._release_launch()
        if url is None:
            return failure
        result = self._open(url)
        if self._skip_on_failure and result.code != "opened":
            return Result("lounge_recovery_skipped")
        return result

    def _skipped(self):
        """C02: one judgment without recovery; anything other than ``opened`` is skipped."""
        failure, url = self._admit_locked()
        if failure:
            return Result("lounge_recovery_skipped"), None
        self._skip_on_failure = True
        return None, url

    def _recover_locked(self, snapshot, confirm_id):
        self._skip_on_failure = False
        if server_lock_free(self.paths):
            return self._start_server(replacement=True)
        record = read_record(self.paths)
        if record is None:
            return Result("lounge_owner_unverified"), None
        if confirm_id is not None:
            if diagnostic_id(record.snapshot) != confirm_id:
                return self._skipped()
            snapshot = record.snapshot
        if snapshot is None or record.snapshot != tuple(snapshot):
            return self._skipped()
        if record.port is not None and self._hello_ok(record):
            return self._skipped()
        now = self.clock.time()
        if record.state == "stopping" and now - record.stopping_since <= self.limits.stop_stale:
            if self._wait_released(self.limits.stop_wait):
                return self._start_server(replacement=True)
            return Result("lounge_stopping"), None
        self.effects.shutdown_requests += 1
        self.client.shutdown(record, snapshot[0], self.limits.hello_timeout)
        if self._wait_released(self.limits.release_wait):
            return self._start_server(replacement=True)
        self.effects.handle_opens += 1
        try:
            handle = self.processes.open(record.server_pid)
        except OwnerUnverified:
            return Result("lounge_owner_unverified"), None
        try:
            try:
                created, image = handle.created(), handle.image()
            except OwnerUnverified:
                return Result("lounge_owner_unverified"), None
            if created != snapshot[2] or os.path.normcase(image) != os.path.normcase(snapshot[3]):
                return Result("lounge_owner_unverified"), None
            again = read_record(self.paths)
            if again is None or again.snapshot != tuple(snapshot):
                return Result("lounge_owner_unverified"), None
            self.effects.terminations += 1
            handle.terminate()
        finally:
            handle.close()
        if self._wait_released(self.limits.release_wait):
            return self._start_server(replacement=True)
        return Result("lounge_recovery_failed"), None

    # --- launcher.log ----------------------------------------------------------------
    def log(self, call: str, code: str, stage: str) -> None:
        if not self.home_usable:
            return
        entry = {"at": int(self.clock.time()), "call": call, "code": code, "stage": stage,
                 "launcher_child_pid": self.launcher_child_pid}
        self.effects.log.append(entry)
        try:
            ensure_private_file(self.paths.log)
            if self.paths.log.stat().st_size > LOG_LIMIT:
                previous = self.paths.dir / "launcher.log.1"
                check_existing_file(previous)
                os.replace(self.paths.log, previous)
                ensure_private_file(self.paths.log)
            with self.paths.log.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry) + "\n")
        except OSError:
            pass


# --- presentation (Spec AC-13 matrix columns) ------------------------------------------------
SUCCESS = {"launcher": {"opened"}, "stop": {"lounge_stopped", "lounge_not_running"},
           "restart": {"opened"}, "recover": set(), "recover_confirm": {"opened"}}


def exit_code(code: str) -> int:
    return notify.EXIT_CODES.get(code, 1)


def command_exit_code(call: str, code: str) -> int:
    """Process status of a lounge command: 0 for that call's success column, else the code's
    fixed value.  ``stop`` with nothing running (S02) is a success (0); the same result name
    from ``recover`` (D02) is a diagnostic failure (17)."""
    return 0 if code in SUCCESS[call] else exit_code(code)


def run_icon(lounge: Lounge, notifier: notify.Notifier) -> int:
    """Icon column: first notice, at most one retry/recovery, then at most one result notice."""
    result = lounge.admission()
    notifier.lounge_dir = lounge.paths.dir if lounge.home_usable else None
    if result.code == "opened":
        lounge.log("launcher", "opened", "first")
        return 0
    shown = notifier.show("launcher", result.code, "first", result.cause)
    lounge.log("launcher", result.code, "first")
    choice = notify.interpret_first(shown.notice.buttons, shown.returned)
    second = None
    if choice == "retry" and result.code in ("lounge_launch_busy", "lounge_browser_failed"):
        second = lounge.admission()
    elif choice == "yes" and result.code == "lounge_unresponsive" and result.snapshot is not None:
        second = lounge.recover(snapshot=result.snapshot)
    if second is None:
        return exit_code(result.code)
    notifier.lounge_dir = lounge.paths.dir if lounge.home_usable else None
    if second.code == "opened":
        lounge.log("launcher", "opened", "final")
        return 0
    notifier.show("launcher", second.code, "final", second.cause)
    lounge.log("launcher", second.code, "final")
    return exit_code(second.code)


def run_command(lounge: Lounge, notifier: notify.Notifier, call: str, *, console: bool,
                stdout=None, confirm_id: str | None = None) -> int:
    """Console and windowless columns: success output or nothing, else one ``command`` notice."""
    if call == "launcher":
        result = lounge.admission()
    elif call == "stop":
        result = lounge.stop()
    elif call == "restart":
        result = lounge.restart()
    elif call == "recover":
        result = lounge.diagnose()
    elif call == "recover_confirm":
        result = lounge.recover(confirm_id=confirm_id)
    else:
        raise ValueError("call")
    notifier.lounge_dir = lounge.paths.dir if lounge.home_usable else None
    if result.code in SUCCESS[call]:
        if console and stdout is not None:
            try:
                stdout.write(result.code + "\n")
                stdout.flush()
            except (OSError, ValueError):
                pass
        lounge.log(call, result.code, "command")
        return command_exit_code(call, result.code)
    extra = f"진단 식별자 {result.diag_id}" if console and result.diag_id else None
    notifier.show(call, result.code, "command", result.cause, extra_line=extra)
    lounge.log(call, result.code, "command")
    return command_exit_code(call, result.code)


# --- shortcut (ADR D9) ----------------------------------------------------------------------
SHORTCUT_EXIT = {"shortcut_exists": 30, "python_not_found": 31, "python_without_baton": 32,
                 "dest_invalid": 33, "shortcut_failed": 34}
_CLSID_SHELL_LINK = "00021401-0000-0000-c000-000000000046"
_IID_SHELL_LINK_W = "000214f9-0000-0000-c000-000000000046"
_IID_PERSIST_FILE = "0000010b-0000-0000-c000-000000000046"


class ShortcutError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def launcher_target(python: str | None = None) -> Path:
    """Absolute ``pythonw.exe`` of the given (or running) interpreter; never PATH/VIRTUAL_ENV."""
    path = Path(python or sys.executable)
    if not path.is_absolute():
        raise ShortcutError("python_not_found")
    if os.name == "nt":
        if path.name.lower() == "python.exe":
            path = path.parent / "pythonw.exe"
        if path.name.lower() != "pythonw.exe":
            raise ShortcutError("python_not_found")
    if not path.is_file():
        raise ShortcutError("python_not_found")
    return Path(os.path.abspath(path))


def check_baton_import(target: Path) -> None:
    console = target.parent / "python.exe" if os.name == "nt" else target
    if not console.is_file():
        console = target
    env = {k: v for k, v in os.environ.items() if k.upper() not in {"PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"}}
    try:
        done = subprocess.run([str(console), "-I", "-B", "-c", "import baton.lounge_launcher"], capture_output=True,
                              timeout=60, env=env, stdin=subprocess.DEVNULL, cwd=str(target.parent))
    except (OSError, subprocess.TimeoutExpired):
        raise ShortcutError("python_without_baton") from None
    if done.returncode != 0:
        raise ShortcutError("python_without_baton")


def _shell_link(mode: str, lnk: Path, target: Path | None = None, arguments: str = ARGUMENTS) -> dict:
    """Write or read one ``.lnk`` through IShellLinkW, so that a name outside the system code page works."""
    import ctypes
    import uuid
    pointer, text, number = ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int

    def guid(value):
        return ctypes.create_string_buffer(uuid.UUID(value).bytes_le, 16)

    def call(this, slot, kinds, *values):  # one COM method by its place in the interface; a failure raises OSError
        table = ctypes.cast(this, ctypes.POINTER(ctypes.POINTER(pointer))).contents
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, pointer, *kinds)(table[slot])(this, *values)

    def release(this):
        table = ctypes.cast(this, ctypes.POINTER(ctypes.POINTER(pointer))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, pointer)(table[2])(this)

    ole32, link, file = ctypes.WinDLL("ole32"), pointer(), pointer()
    entered = ole32.CoInitializeEx(None, 2) >= 0  # already entered in another mode is fine too
    try:
        create = ole32.CoCreateInstance
        create.restype = ctypes.HRESULT
        create.argtypes = (pointer, pointer, ctypes.c_ulong, pointer, ctypes.POINTER(pointer))
        create(guid(_CLSID_SHELL_LINK), None, 1, guid(_IID_SHELL_LINK_W), ctypes.byref(link))
        call(link, 0, (pointer, pointer), guid(_IID_PERSIST_FILE), ctypes.byref(file))
        if mode == "write":
            call(link, 20, (text,), str(target))         # SetPath
            call(link, 11, (text,), arguments)           # SetArguments
            call(link, 9, (text,), str(target.parent))   # SetWorkingDirectory
            call(file, 6, (text, number), str(lnk), 1)   # IPersistFile.Save
        call(file, 5, (text, ctypes.c_ulong), str(lnk), 0)  # IPersistFile.Load
        path, given = ctypes.create_unicode_buffer(32768), ctypes.create_unicode_buffer(32768)
        call(link, 3, (pointer, number, pointer, ctypes.c_ulong), path, 32768, None, 4)  # GetPath, as stored
        call(link, 10, (pointer, number), given, 32768)  # GetArguments
        return {"target": path.value, "arguments": given.value}
    except OSError:
        raise ShortcutError("shortcut_failed") from None
    finally:
        for this in (file, link):
            if this:
                release(this)
        if entered:
            ole32.CoUninitialize()


def read_shortcut(lnk: Path) -> dict:
    return _shell_link("read", Path(lnk))


def _same_target(found: dict, target: Path) -> bool:
    # Windows may store the long form of a short (8.3) name.
    return (os.path.normcase(os.path.realpath(found["target"])) == os.path.normcase(os.path.realpath(target))
            and found["arguments"] == ARGUMENTS)


def make_shortcut(dest: str, *, python: str | None = None, replace: bool = False) -> dict:
    folder = Path(dest) if dest else None
    if folder is None or not folder.is_absolute() or not folder.is_dir():
        raise ShortcutError("dest_invalid")
    target = launcher_target(python)
    check_baton_import(target)
    lnk = Path(os.path.abspath(folder / LNK_NAME))
    status = "created"
    if lnk.exists():
        existing = read_shortcut(lnk)
        if _same_target(existing, target):
            return {"status": "unchanged", "path": str(lnk), "target": str(target), "arguments": ARGUMENTS}
        if not replace:
            raise ShortcutError("shortcut_exists")
        status = "replaced"
    written = _shell_link("write", lnk, target)
    if not _same_target(written, target):
        raise ShortcutError("shortcut_failed")
    return {"status": status, "path": str(lnk), "target": written["target"], "arguments": written["arguments"]}


# --- CLI ---------------------------------------------------------------------------------------
USAGE = ("usage: baton lounge [stop | restart | recover [--confirm <진단 식별자>] | "
         "shortcut --dest <폴더> [--python <인터프리터>] [--replace] | --print-launcher]")


def _write(stream, text: str) -> None:
    if stream is not None:
        try:
            stream.write(text + "\n")
            stream.flush()
        except (OSError, ValueError):
            pass


def main(argv=None, *, env=None, stdout=None, stderr=None, lounge_factory=None, notifier_factory=None) -> int:
    argv = list(sys.argv[2:] if argv is None else argv)
    env = os.environ if env is None else env
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    if argv == ["--serve"]:
        from .lounge_server import serve_main
        return serve_main(env)
    if argv == ["--print-launcher"]:
        try:
            target = launcher_target()
        except ShortcutError as exc:
            _write(stderr, exc.code)
            return SHORTCUT_EXIT[exc.code]
        _write(stdout, json.dumps({"target": str(target), "arguments": ARGUMENTS}, ensure_ascii=False))
        return 0
    if argv[:1] == ["shortcut"]:
        options, rest, replace = {}, argv[1:], False
        while rest:
            item = rest.pop(0)
            if item == "--replace":
                replace = True
            elif item in ("--dest", "--python") and rest:
                options[item] = rest.pop(0)
            else:
                _write(stderr, USAGE)
                return 2
        if "--dest" not in options:
            _write(stderr, USAGE)
            return 2
        try:
            result = make_shortcut(options["--dest"], python=options.get("--python"), replace=replace)
        except ShortcutError as exc:
            _write(stderr, exc.code)
            return SHORTCUT_EXIT[exc.code]
        _write(stdout, json.dumps(result, ensure_ascii=False))
        return 0
    if argv == []:
        call = "launcher"
    elif argv in (["stop"], ["restart"], ["recover"]):
        call = argv[0]
    elif len(argv) == 3 and argv[:2] == ["recover", "--confirm"] and DIAGNOSTIC_ID.fullmatch(argv[2]):
        call = "recover_confirm"  # only a 12-hex diagnostic ID reaches recovery; else usage, no effects
    else:
        _write(stderr, USAGE)
        return 2
    console = notify.choose_path(stderr) == "stderr"
    lounge = (lounge_factory or (lambda: Lounge(lounge_home(env), env=env)))()
    notifier = (notifier_factory or (lambda: notify.Notifier(env=env, stderr=stderr)))()
    if call == "launcher" and not console:
        return run_icon(lounge, notifier)
    return run_command(lounge, notifier, call, console=console, stdout=stdout,
                       confirm_id=argv[2] if call == "recover_confirm" else None)
