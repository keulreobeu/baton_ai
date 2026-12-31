"""A folder only the current user can read, for local pages that keep private records (lounge, chat records)."""
from __future__ import annotations

import json
import os
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path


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
