"""Notification layer for the windowless lounge launcher and lounge commands (ADR D11).

Results go to a Windows message box when there is no console and to standard error when
there is one.  Titles, bodies and buttons are the fixed dictionaries of Spec
LOUNGE-WEB-001 AC-13; no raw exception, environment value, token, proof or user path is
ever placed in a notice.  ``BATON_LOUNGE_NOTIFY=file:<absolute path>`` is the offline test
hook: it replaces only the output device and records the would-be display as one JSON line.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

MB_OK = 0x0
MB_RETRYCANCEL = 0x5
MB_YESNO = 0x4
MB_DEFBUTTON2 = 0x100
MB_ICONWARNING = 0x30
MB_SETFOREGROUND = 0x10000
YESNO_DEFAULT_NO = MB_YESNO | MB_DEFBUTTON2

IDOK, IDCANCEL, IDRETRY, IDYES, IDNO = 1, 2, 4, 6, 7
CLOSE_VALUE = {MB_OK: IDOK, MB_RETRYCANCEL: IDCANCEL, YESNO_DEFAULT_NO: IDNO}
CHOICES = {MB_OK: {IDOK}, MB_RETRYCANCEL: {IDRETRY, IDCANCEL}, YESNO_DEFAULT_NO: {IDYES, IDNO}}

TITLE_LIMIT, BODY_LIMIT = 40, 300
CAUSE_SLOT = "`home_unusable` 또는 `server_exited`"
CAUSES = ("home_unusable", "server_exited")
LOG_HINT = "BATON_HOME\\lounge\\launcher.log"
STAGES = ("first", "final", "command")
CALLS = ("launcher", "stop", "restart", "recover", "recover_confirm")

# Spec AC-13 "첫 알림": code -> (title, body, buttons)
FIRST = {
    "lounge_launch_busy": ("BATON 라운지를 여는 중",
                           "다시 시도는 한 번 더 확인하고, 취소는 닫습니다. 다른 실행 창이 라운지를 여는 중입니다.",
                           MB_RETRYCANCEL),
    "lounge_starting": ("BATON 라운지 시작 중",
                        "라운지가 아직 시작하는 중입니다. 잠시 뒤 아이콘을 다시 누르세요.", MB_OK),
    "lounge_stopping": ("이전 라운지 종료 중",
                        "이전 라운지가 종료하는 중입니다. 잠시 뒤 아이콘을 다시 누르세요.", MB_OK),
    "lounge_unresponsive": ("BATON 라운지 응답 없음",
                            "예는 이 라운지 서버만 확인한 뒤 다시 시작하고, 아니요는 아무것도 바꾸지 않고 닫습니다. "
                            "라운지가 응답하지 않습니다. 실행 중인 프로젝트 작업은 멈추지 않습니다.", YESNO_DEFAULT_NO),
    "lounge_owner_unverified": ("라운지를 확인할 수 없음",
                                "라운지 잠금을 가진 프로세스가 이 라운지 서버인지 확인할 수 없어 아무것도 종료하지 않았습니다. "
                                "실행 중인 작업이 끝난 뒤 Windows에서 로그아웃하거나 PC를 다시 시작하세요. 기록: " + LOG_HINT,
                                MB_OK),
    "lounge_unavailable": ("라운지를 시작할 수 없음",
                           "라운지를 시작할 수 없습니다(원인 " + CAUSE_SLOT + "). SETUP.md의 라운지 준비 절을 확인하세요.",
                           MB_OK),
    "lounge_browser_failed": ("브라우저를 열지 못함",
                              "다시 시도는 브라우저 열기를 한 번 더 하고, 취소는 닫습니다. 라운지는 열렸지만 기본 브라우저를 열지 못했습니다.",
                              MB_RETRYCANCEL),
}

# Spec AC-13 "결과 알림": code -> (title, body); always MB_OK.
RESULT = {
    "lounge_launch_busy": (FIRST["lounge_launch_busy"][0],
                           "아직 다른 실행 창이 라운지를 여는 중입니다. 잠시 뒤 아이콘을 다시 누르세요."),
    "lounge_starting": (FIRST["lounge_starting"][0],
                        "라운지가 아직 시작하는 중입니다. 잠시 뒤 아이콘을 다시 누르세요."),
    "lounge_stopping": (FIRST["lounge_stopping"][0],
                        "이전 라운지가 아직 종료하는 중입니다. 잠시 뒤 아이콘을 다시 누르세요."),
    "lounge_unresponsive": (FIRST["lounge_unresponsive"][0],
                            "라운지가 여전히 응답하지 않습니다. 아이콘을 다시 누르면 복구를 고를 수 있습니다."),
    "lounge_owner_unverified": (FIRST["lounge_owner_unverified"][0], FIRST["lounge_owner_unverified"][1]),
    "lounge_unavailable": (FIRST["lounge_unavailable"][0],
                           "라운지를 시작할 수 없습니다(원인 " + CAUSE_SLOT + "). SETUP.md의 라운지 준비 절을 확인한 뒤 아이콘을 다시 누르세요."),
    "lounge_browser_failed": (FIRST["lounge_browser_failed"][0],
                              "기본 브라우저를 열지 못했습니다. 라운지는 실행 중입니다. 기본 브라우저 설정을 확인한 뒤 아이콘을 다시 누르세요."),
    "lounge_recovery_skipped": ("라운지를 복구하지 않음",
                                "복구 대상이 바뀌었거나 회복되어 아무것도 종료하지 않았습니다. 잠시 뒤 아이콘을 다시 누르세요."),
    "lounge_recovery_failed": ("라운지 복구 실패",
                               "라운지를 복구하지 못했습니다. 실행 중인 작업이 끝난 뒤 Windows에서 로그아웃하거나 PC를 다시 시작하세요. 기록: "
                               + LOG_HINT),
}

# Spec AC-13 "명령 결과": code -> (title, body); always MB_OK.
COMMAND = {
    "lounge_launch_busy": ("라운지 작업이 진행 중",
                           "다른 실행 창이나 명령이 라운지를 다루는 중입니다. 잠시 뒤 같은 명령을 다시 실행하세요."),
    "lounge_unavailable": ("라운지를 사용할 수 없음",
                           "라운지를 사용할 수 없습니다(원인 " + CAUSE_SLOT + "). SETUP.md의 라운지 준비 절을 확인한 뒤 같은 명령을 다시 실행하세요."),
    "lounge_starting": ("BATON 라운지 시작 중",
                        "라운지가 아직 시작하는 중입니다. 잠시 뒤 같은 명령을 다시 실행하세요."),
    "lounge_stopping": ("이전 라운지 종료 중",
                        "라운지가 아직 종료하는 중입니다. 잠시 뒤 같은 명령을 다시 실행하세요."),
    "lounge_stop_timeout": ("라운지 종료 대기 시간 초과",
                            "15초 안에 라운지 종료를 확인하지 못했습니다. 잠시 뒤 baton lounge stop을 다시 실행하세요. "
                            "60초가 지나도 남으면 baton lounge recover를 실행하세요."),
    "lounge_unresponsive": ("BATON 라운지 응답 없음",
                            "라운지가 응답하지 않습니다. 복구하려면 아이콘을 눌러 첫 알림에서 예를 고르거나, "
                            "콘솔에서 baton lounge recover가 출력한 진단 식별자로 baton lounge recover --confirm을 실행하세요."),
    "lounge_owner_unverified": ("라운지를 확인할 수 없음",
                                "라운지 잠금을 가진 프로세스의 소유권을 확인할 수 없습니다. 실행 중인 작업이 끝난 뒤 Windows에서 "
                                "로그아웃하거나 PC를 다시 시작하세요. 기록: " + LOG_HINT),
    "lounge_browser_failed": ("브라우저를 열지 못함",
                              "기본 브라우저를 열지 못했습니다. 라운지는 실행 중입니다. 기본 브라우저 설정을 확인한 뒤 아이콘을 누르거나 "
                              "baton lounge를 실행하세요."),
    "lounge_not_running": ("라운지가 실행 중이 아님",
                           "실행 중인 라운지가 없어 복구할 것이 없습니다. 아이콘을 누르면 라운지가 열립니다."),
    "lounge_recovery_skipped": ("라운지를 복구하지 않음",
                                "라운지가 응답하고 있거나 진단한 대상이 바뀌었습니다. 잠시 뒤 아이콘을 누르세요."),
    "lounge_recovery_failed": ("라운지 복구 실패",
                               "라운지를 복구하지 못했습니다. 실행 중인 작업이 끝난 뒤 Windows에서 로그아웃하거나 PC를 다시 시작하세요. 기록: "
                               + LOG_HINT),
}

# Fixed process exit codes per result code; independent of whether a notice could be shown.
EXIT_CODES = {
    "opened": 0, "lounge_stopped": 0,
    "lounge_unavailable": 10, "lounge_launch_busy": 11, "lounge_owner_unverified": 12,
    "lounge_starting": 13, "lounge_stopping": 14, "lounge_unresponsive": 15,
    "lounge_browser_failed": 16, "lounge_not_running": 17, "lounge_stop_timeout": 18,
    "lounge_recovery_skipped": 19, "lounge_recovery_failed": 20, "lounge_already_running": 21,
}


class NoticeError(ValueError):
    """An unknown (code, stage) pair; never displayed."""


@dataclass(frozen=True)
class Notice:
    code: str
    stage: str
    title: str
    body: str
    buttons: int


def render(code: str, stage: str, cause: str | None = None) -> Notice:
    """Return the fixed notice for (code, stage). ``cause`` fills only the fixed cause slot."""
    if stage == "first" and code in FIRST:
        title, body, buttons = FIRST[code]
    elif stage == "final" and code in RESULT:
        (title, body), buttons = RESULT[code], MB_OK
    elif stage == "command" and code in COMMAND:
        (title, body), buttons = COMMAND[code], MB_OK
    else:
        raise NoticeError("unknown_notice")
    if CAUSE_SLOT in body:
        # Only a fixed cause code may enter the body; anything else falls back to the fixed slot text.
        body = body.replace(CAUSE_SLOT, f"`{cause}`" if cause in CAUSES else CAUSE_SLOT)
    return Notice(code, stage, title, body, buttons)


def choose_path(stderr) -> str:
    """``messagebox`` when standard error is missing or not a console, else ``stderr``."""
    if stderr is None:
        return "messagebox"
    try:
        return "stderr" if stderr.isatty() else "messagebox"
    except (AttributeError, OSError, ValueError):
        return "messagebox"


def file_target(env) -> Path | None:
    """The test-only record path from ``BATON_LOUNGE_NOTIFY=file:<absolute path>``; else None."""
    value = (env or {}).get("BATON_LOUNGE_NOTIFY", "")
    if not isinstance(value, str) or not value.startswith("file:"):
        return None
    candidate = value[5:]
    if not candidate or "\0" in candidate or not os.path.isabs(candidate):
        return None
    return Path(candidate)


class WindowsMutex:
    """Named mutex ``Local\\BatonLoungeNotice-<code>-<stage>``: detects an open identical notice."""

    def acquire(self, name: str):
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(None, True, name)
        if not handle:
            return None, False
        exists = ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
        if exists:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
            return None, True
        return handle, False

    def release(self, handle) -> None:
        if handle:
            import ctypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.ReleaseMutex(ctypes.c_void_p(handle))
            kernel32.CloseHandle(ctypes.c_void_p(handle))


def message_box(title: str, body: str, flags: int) -> int:
    import ctypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.MessageBoxW.restype = ctypes.c_int
    return int(user32.MessageBoxW(None, body, title, flags | MB_ICONWARNING | MB_SETFOREGROUND))


@dataclass
class Shown:
    notice: Notice
    path: str
    returned: int
    displayed: bool
    suppressed: bool = False
    failed: bool = False


class Notifier:
    """Select the display path, suppress duplicates, and record display failures.

    ``lounge_dir`` is the usable ``BATON_HOME/lounge`` directory or None when the data home
    cannot be used; ``launcher-last.json`` is written only in the first case.
    """

    def __init__(self, *, env=None, stderr=None, messagebox=message_box, mutex=None,
                 lounge_dir: Path | None = None, clock=time.time):
        self.env = os.environ if env is None else env
        self.stderr = stderr
        self.messagebox = messagebox
        self.mutex = mutex if mutex is not None else (WindowsMutex() if os.name == "nt" else None)
        self.lounge_dir = lounge_dir
        self.clock = clock
        self.history: list[Shown] = []

    def show(self, call: str, code: str, stage: str, cause: str | None = None,
             extra_line: str | None = None) -> Shown:
        notice = render(code, stage, cause)
        path = choose_path(self.stderr)
        target = file_target(self.env)
        close = CLOSE_VALUE[notice.buttons]
        if target is not None:
            returned = close
            # The diagnostic ID is console-only (Spec D06): the recording never stores it, in any
            # mode.  On a console the ID line itself still goes to standard error, exactly once.
            record = {"call": call, "code": code, "stage": stage, "path": path, "title": notice.title,
                      "body": notice.body, "buttons": notice.buttons, "returned": returned,
                      "stderr_none": self.stderr is None}
            try:
                with target.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                shown = Shown(notice, path, returned, True)
            except OSError:
                shown = Shown(notice, path, 0, False, failed=True)
            if extra_line is not None and path == "stderr":
                try:
                    self.stderr.write(extra_line + "\n")
                    self.stderr.flush()
                except (OSError, ValueError, AttributeError):
                    pass
        elif path == "stderr":
            try:
                self.stderr.write(f"{code}: {notice.title}\n{notice.body}\n")
                if extra_line is not None:
                    self.stderr.write(extra_line + "\n")
                self.stderr.flush()
                shown = Shown(notice, path, close, True)
            except (OSError, ValueError, AttributeError):
                shown = Shown(notice, path, 0, False, failed=True)
        else:
            handle, exists = (None, False)
            if self.mutex is not None:
                try:
                    handle, exists = self.mutex.acquire(f"Local\\BatonLoungeNotice-{code}-{stage}")
                except Exception:
                    handle, exists = None, False
            if exists:
                shown = Shown(notice, path, close, False, suppressed=True)
            else:
                try:
                    returned = int(self.messagebox(notice.title, notice.body, notice.buttons))
                except Exception:
                    returned = 0
                finally:
                    if self.mutex is not None and handle:
                        try:
                            self.mutex.release(handle)
                        except Exception:
                            pass
                shown = Shown(notice, path, returned, returned != 0, failed=returned == 0)
        if shown.failed:
            self._record_failure(code, stage)
        self.history.append(shown)
        return shown

    def _record_failure(self, code: str, stage: str) -> None:
        if self.lounge_dir is None:
            return
        try:
            if not self.lounge_dir.is_dir():
                return
            from .lounge_launcher import json_replacement
            target = self.lounge_dir / "launcher-last.json"
            with json_replacement(target, {"code": code, "stage": stage, "at": int(self.clock())}) as temporary:
                os.replace(temporary, target)
        except OSError:
            pass


def interpret_first(buttons: int, returned: int) -> str:
    """Map a first-notice return value: ``retry``, ``yes``, ``failed`` (0) or ``close``."""
    if returned == 0:
        return "failed"
    if buttons == MB_RETRYCANCEL and returned == IDRETRY:
        return "retry"
    if buttons == YESNO_DEFAULT_NO and returned == IDYES:
        return "yes"
    return "close"
