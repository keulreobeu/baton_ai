"""NOTIFY-001: tell the person at this PC that the inbox has something new to decide.

Off until `baton notify --enable`. While a worker, a run or the dashboard is open, a thread looks
at the inbox and asks Windows for one notification per new decision. Nothing here answers, starts
a model, merges or pushes, and no failure here reaches the command it accompanies.
"""
from __future__ import annotations

import base64
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
from xml.sax.saxutils import escape

from .contracts import HarnessError, encode

SECONDS, SEND_SECONDS, TRIES, SHOWN = 10, 10, 3, 3
SETTING, SENT = "notify", "notify_sent"
REASONS = {"review_required": "승인을 기다립니다", "worker_stopped": "실행이 중간에 끊겼습니다", "quota_wait_expired": "한도 대기 시간이 끝났습니다",
           "validation_failed": "테스트가 실패했습니다", "clean_check_failed": "새 폴더에서 테스트가 실패했습니다", "auth": "로그인이 필요합니다",
           "quota": "구독 한도에 걸렸습니다", "provider_chain_exhausted": "쓸 수 있는 AI가 없습니다", "execution_budget_exhausted": "실행 횟수나 시간을 다 썼습니다",
           "dependency_cancelled": "선행 Task가 취소됐습니다", "dependency_not_merged": "선행 Task의 병합이 필요합니다", "checkpoint": "중간 점검 지점입니다",
           "experiment_limit": "실험 횟수를 다 썼습니다", "time_limit": "시간 상한에 닿았습니다",
           "group_plan_ready": "나눈 계획의 승인을 기다립니다", "group_review_required": "모은 변경 전체의 승인을 기다립니다", "group_review_findings": "전체 검토에 지적이 남았습니다", "group_review_missing": "전체 검토가 끝나지 않았습니다", "group_checks_failed": "함께 모은 상태에서 테스트가 실패했습니다",
           "group_run_limit": "AI 실행 횟수의 상한에 닿았습니다", "auto_review_not_passed": "검토 지적이 남았습니다"}
UNKNOWN = "확인이 필요합니다"

# Windows PowerShell 5.1 reads the notice from its environment, as ASCII XML: never as part of the script.
LOAD = """$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$notice = New-Object Windows.Data.Xml.Dom.XmlDocument
$notice.LoadXml($env:BATON_NOTICE)
"""
SHOW = """$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'
$notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app)
$setting = 'unknown'
try { $setting = [string]$notifier.Setting } catch { }
if ($setting -like 'Disabled*') { exit 4 }
$notifier.Show((New-Object Windows.UI.Notifications.ToastNotification $notice))
"""


# -- the setting --------------------------------------------------------------

def _read(store, key):
    """Without the write lock, so that a switched-off project never waits for it."""
    with closing(sqlite3.connect(f"{store.path.as_uri()}?mode=ro", uri=True, timeout=2)) as c:
        row = c.execute("SELECT value FROM managed_settings WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def setting(store, enabled=None):
    if enabled is not None:
        with store.tx() as c:
            row = c.execute("SELECT value FROM managed_settings WHERE key=?", (SETTING,)).fetchone()
            if enabled and not (row and json.loads(row[0])):  # what already waits is told once more after switching on
                c.execute("DELETE FROM managed_settings WHERE key=?", (SENT,))
            c.execute("INSERT OR REPLACE INTO managed_settings VALUES(?,?)", (SETTING, encode(enabled)))
            store.event(c, "MANAGEMENT", "notify_setting", {"enabled": enabled})
    return {"enabled": _read(store, SETTING) is True}


# -- one notification ---------------------------------------------------------

def notice(root, items):
    """The ASCII XML of one notification: folder, count, names and fixed reasons only."""
    def text(value): return escape("".join(ch if ch.isprintable() or ch == "\n" else " " for ch in value))
    lines = [f"{item['name']}: {REASONS.get(str(item['reason']), UNKNOWN)}" for item in items[:SHOWN]]
    if len(items) > SHOWN: lines.append(f"외 {len(items) - SHOWN}건")
    return _xml(text(f"BATON {Path(root).name[:40]}: 결정할 일 {len(items)}건"), text("\n".join(lines)))


def _xml(title, body):
    value = f'<toast><visual><binding template="ToastGeneric"><text>{title}</text><text>{body}</text></binding></visual></toast>'
    return value.encode("ascii", "xmlcharrefreplace").decode("ascii")


def powershell(script, xml, seconds=SEND_SECONDS):
    windows = Path(os.environ.get("SystemRoot") or r"C:\Windows")
    environment = {key: value for key, value in os.environ.items() if key.upper() != "PSMODULEPATH"}  # PowerShell 7 leaves its own here
    return subprocess.run([str(windows / "System32/WindowsPowerShell/v1.0/powershell.exe"), "-NoLogo", "-NoProfile", "-NonInteractive",
                           "-EncodedCommand", base64.b64encode(script.encode("utf-16-le")).decode("ascii")],
                          env={**environment, "BATON_NOTICE": xml}, cwd=windows, stdin=subprocess.DEVNULL, capture_output=True,
                          timeout=seconds, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def send(xml):
    """Ask Windows to show it. Acceptance does not prove that it was visible."""
    if os.name != "nt": raise HarnessError("notifications_need_windows")
    try: code = powershell(LOAD + SHOW, xml).returncode
    except subprocess.TimeoutExpired: raise HarnessError("notification_timeout") from None
    except OSError: raise HarnessError("powershell_unavailable") from None
    if code: raise HarnessError("windows_notifications_disabled" if code == 4 else "notification_failed")


def test():
    try: send(_xml("BATON 시험 알림", "승인함에 새로 결정할 일이 생기면 이렇게 알립니다."))
    except HarnessError as exc: return {"sent": False, "reason": str(exc)}
    return {"sent": True, "note": "Windows가 요청을 받았습니다. 보이지 않으면 방해 금지와 Windows 알림 설정(Windows PowerShell)을 확인하세요."}


# -- what is new --------------------------------------------------------------

def waiting(store):
    """{key: {name, reason, mark}} of everything in the inbox; a different mark is a new decision."""
    from . import group, inbox, rd
    found = {"task:" + item["task"]: {"name": item["task"], "reason": item["reason"], "mark": [item["state"], item["reason"], item["attempt"]]}
             for item in inbox.waiting(store)}
    experiments = rd.Experiments(store)
    for item in rd.pending(experiments):
        name = item["experiment"]
        found["experiment:" + name] = {"name": f"{name} (실험)", "reason": item["reason"],
                                       "mark": [item["status"], item["reason"], experiments.get(name)["elapsed"]]}
    for item in group.waiting(store):
        found["group:" + item["group"]] = {"name": f"{item['group']} (묶음)", "reason": item["reason"], "mark": item["mark"]}
    return found


class Watch:
    """The checks of one command. A decision counts once two checks in a row saw it, or the last one did."""
    def __init__(self, store):
        self.store, self.seen, self.gone, self.failures = store, {}, set(), 0
        self.stop = threading.Event()

    def check(self, *, last=False):
        if self.failures >= TRIES: return
        try:
            if _read(self.store, SETTING) is not True:
                self.seen, self.gone = {}, set(); return
            before = _read(self.store, SENT) or {}
            found = waiting(self.store)
            ready = {key: item for key, item in found.items() if last or self.seen.get(key) == item["mark"]}
            self.seen = {key: item["mark"] for key, item in found.items()}
            new = self._claim(ready, found, before)
            if new:
                try: send(notice(self.store.root, list(new.values())))
                except BaseException:
                    self._release(new); raise
            self.failures = 0
        except Exception as exc:
            self.failures += 1
            if self.failures >= TRIES:
                reason = str(exc) if isinstance(exc, HarnessError) else "inbox_check_failed"
                print(f"BATON 알림을 이 명령에서는 멈춥니다: {reason}", file=sys.stderr, flush=True)

    def _claim(self, ready, found, before):
        """Mark as told before telling, so that two commands never tell the same decision.

        `before` is the record from before the inbox was read. Where it changed since, another command
        told something at least as new as `found`, so this older view neither replaces nor forgets it.
        """
        absent = set(before) - set(found)
        forget, self.gone = absent & self.gone, absent  # twice absent: a decision may have come up between two reads
        if not forget and all(before.get(key) == item["mark"] for key, item in ready.items()): return {}
        with self.store.tx() as c:
            told = self._told(c)
            same = {key for key in set(before) | set(ready) if told.get(key) == before.get(key)}
            for key in forget & same: del told[key]
            new = {key: item for key, item in ready.items() if key in same and told.get(key) != item["mark"]}
            told.update({key: item["mark"] for key, item in new.items()})
            self._keep(c, told)
        return new

    def _release(self, new):
        with self.store.tx() as c:
            told = self._told(c)
            self._keep(c, {key: mark for key, mark in told.items() if key not in new or new[key]["mark"] != mark})

    @staticmethod
    def _told(c):
        row = c.execute("SELECT value FROM managed_settings WHERE key=?", (SENT,)).fetchone()
        return json.loads(row[0]) if row else {}

    @staticmethod
    def _keep(c, told): c.execute("INSERT OR REPLACE INTO managed_settings VALUES(?,?)", (SENT, encode(told)))

    def loop(self):
        while True:
            self.check()
            if self.stop.wait(SECONDS): return


@contextmanager
def watching(store):
    """Check while the command runs and once when it ends, without changing its result."""
    watch = Watch(store)
    thread = threading.Thread(target=watch.loop, name="baton-notify", daemon=True)
    try: thread.start()
    except RuntimeError: thread = None  # no room for a thread: only the check at the end
    try: yield watch
    finally:
        try:
            watch.stop.set()
            if thread: thread.join(2 * SEND_SECONDS)
            if not thread or not thread.is_alive(): watch.check(last=True)
        except KeyboardInterrupt: pass  # an impatient Ctrl+C ends the wait, not the command's own result
