"""Offline notification cases N1–N14 (Spec LOUNGE-WEB-001 AC-13, ADR D11).

Phrase dictionaries are compared with the approved Spec tables character by character.
Display coverage is collected by running every O/S/D/C matrix row through the real decision
code with fake adapters, not from a hand-written list.  Model and network calls: 0.
"""
from __future__ import annotations

import io
import json
import os
import re
import unittest
from pathlib import Path

from baton import lounge_launcher as launcher
from baton import lounge_notify as notify
from baton.lounge_launcher import ByteLock
from tests.test_lounge_launcher import TTY, OwnMutex, Rig, StubBox

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs/specs/lounge-web-001.md"


def spec_table(header: str) -> list[list[str]]:
    lines = SPEC.read_text(encoding="utf-8").splitlines()
    start = lines.index(header) + 2
    rows = []
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        rows.append([cell.strip() for cell in line.strip().strip("|").split(" | ")])
    return rows


def code_of(cell: str) -> str:
    match = re.fullmatch(r"`([a-z_]+)`", cell)
    assert match, cell
    return match.group(1)


FIRST_ROWS = spec_table("| 코드 | 제목 | 본문(고정) | 버튼(반환값) | 선택 결과 |")
RESULT_ROWS = spec_table("| 코드 | 본문(고정) | 다음 행동 |")
COMMAND_ROWS = spec_table("| 코드 | 제목 | 본문(고정) | 다음 행동 |")
ALLOWED_ACTIONS = ("아이콘", "SETUP", "브라우저 설정", "로그아웃", "PC 재시작", "`stop`", "`recover`",
                   "`recover --confirm`", "`baton lounge`", "같은 명령")
INJECTED = ("tok_SECRET_123", "user@example.com", "C:\\Users\\someone\\private", "Traceback (most recent call last)")


# --- matrix scenarios: setup(rig) -> expected code ---------------------------------------------
def _stopping(rig, ago=20.0):
    return rig.server(state="stopping", stopping_ago=ago, release_after=None)


O_ROWS = {
    "O01": (lambda r: r.home_unusable(), "lounge_unavailable"),
    "O02": (lambda r: r.hold_launch(), "lounge_launch_busy"),
    "O03": (lambda r: r.hold_server_lock_without_record(), "lounge_owner_unverified"),
    "O04": (lambda r: r.starter.behaviours.append("exit"), "lounge_unavailable"),
    "O05": (lambda r: r.starter.behaviours.append("starting"), "lounge_starting"),
    "O05b": (lambda r: r.server(state="starting", started_ago=30.0), "lounge_starting"),
    "O06": (lambda r: _stopping(r), "lounge_stopping"),
    "O07a": (lambda r: r.server(responsive=False), "lounge_unresponsive"),
    "O07b": (lambda r: r.server(state="starting", started_ago=150.0), "lounge_unresponsive"),
    "O07c": (lambda r: _stopping(r, 70.0), "lounge_unresponsive"),
    "O08": (lambda r: r.server(), "opened"),
    "O08b": (lambda r: None, "opened"),
    "O09": (lambda r: (r.server(), r.browser.results.append(False)), "lounge_browser_failed"),
    "O09b": (lambda r: r.browser.results.append(False), "lounge_browser_failed"),
}


def _start_then_ready(rig):
    server = rig.server(state="starting")
    rig.clock.at(10.0, lambda: server.set(state="ready"))


def _stop_released(rig):
    server = rig.server(state="stopping", stopping_ago=0.0, release_after=None)
    rig.clock.at(5.0, server.release)


S_ROWS = {
    "S01a": (lambda r: r.home_unusable(), "lounge_unavailable"),
    "S01b": (lambda r: r.hold_launch(), "lounge_launch_busy"),
    "S01c": (lambda r: r.hold_server_lock_without_record(), "lounge_owner_unverified"),
    "S02": (lambda r: None, "lounge_not_running"),
    "S03": (lambda r: r.server(state="starting"), "lounge_starting"),
    "S04": (lambda r: r.server(), "lounge_stopped"),
    "S05": (lambda r: r.server(release_after=None), "lounge_stop_timeout"),
    "S06": (_stop_released, "lounge_stopped"),
    "S07": (lambda r: _stopping(r), "lounge_stop_timeout"),
    "S08a": (lambda r: r.server(responsive=False), "lounge_unresponsive"),
    "S08b": (lambda r: r.server(state="starting", started_ago=150.0), "lounge_unresponsive"),
    "S08c": (lambda r: _stopping(r, 70.0), "lounge_unresponsive"),
}

D_ROWS = {
    "D01a": (lambda r: r.home_unusable(), "lounge_unavailable"),
    "D01b": (lambda r: r.hold_launch(), "lounge_launch_busy"),
    "D01c": (lambda r: r.hold_server_lock_without_record(), "lounge_owner_unverified"),
    "D02": (lambda r: None, "lounge_not_running"),
    "D02b": (_stop_released, "lounge_not_running"),
    "D03": (lambda r: r.server(state="starting"), "lounge_starting"),
    "D04": (lambda r: r.server(), "lounge_recovery_skipped"),
    "D04b": (_start_then_ready, "lounge_recovery_skipped"),
    "D05": (lambda r: _stopping(r), "lounge_stopping"),
    "D06a": (lambda r: r.server(responsive=False), "lounge_unresponsive"),
    "D06b": (lambda r: r.server(state="starting", started_ago=150.0), "lounge_unresponsive"),
    "D06c": (lambda r: _stopping(r, 70.0), "lounge_unresponsive"),
}


def _unusable_after(rig, server):
    server.release()
    rig.home_unusable()


def _replace(rig, server, **options):
    server.release()
    rig.server(**options)


# C rows: change(rig, unresponsive server) applied after consent/diagnosis -> expected code
C_ROWS = {
    "C01a": (_unusable_after, "lounge_unavailable"),
    "C01b": (lambda r, s: r.hold_launch(), "lounge_launch_busy"),
    "C01c": (lambda r, s: r.paths.instance.write_bytes(b"{"), "lounge_owner_unverified"),
    "C02a": (lambda r, s: _replace(r, s), "opened"),
    "C02b": (lambda r, s: _replace(r, s, state="starting"), "lounge_recovery_skipped"),
    "C02c": (lambda r, s: setattr(s, "responsive", True), "opened"),
    "C02d": (lambda r, s: _replace(r, s, responsive=False), "lounge_recovery_skipped"),
    "C03": (lambda r, s: s.set(state="stopping", stopping_since=r.clock.time()), "lounge_stopping"),
    "C04": (lambda r, s: (setattr(s, "accept_shutdown", False),
                          setattr(r.processes, "created_override", lambda pid: 1)), "lounge_owner_unverified"),
    "C05": (lambda r, s: (setattr(s, "accept_shutdown", False), setattr(r.processes, "terminate_releases", False)),
            "lounge_recovery_failed"),
    "C06a": (lambda r, s: s.release(), "opened"),
    "C06b": (lambda r, s: (s.release(), r.starter.behaviours.append("exit")), "lounge_unavailable"),
    "C06c": (lambda r, s: (s.release(), r.starter.behaviours.append("starting")), "lounge_starting"),
    "C06d": (lambda r, s: (s.release(), r.browser.results.append(False)), "lounge_browser_failed"),
    "C06e": (lambda r, s: (s.release(), r.starter.behaviours.append("deaf")), "lounge_recovery_failed"),
    "C06f": (lambda r, s: setattr(s, "hello_silent", True), "opened"),
}


def run_icon_row(test, setup) -> tuple:
    rig = Rig(test)
    setup(rig)
    box = StubBox()
    notifier = notify.Notifier(env={}, stderr=None, messagebox=box, mutex=OwnMutex())
    code = launcher.run_icon(rig.lounge(), notifier)
    return rig, notifier, code


def run_command_row(test, call, setup, console, *, change=None):
    rig = Rig(test)
    confirm = None
    if call == "recover_confirm":
        server = rig.server(responsive=False)
        confirm = launcher.diagnostic_id(launcher.parse_record(rig.paths.instance.read_bytes()).snapshot)
        change(rig, server)
    else:
        setup(rig)
    box = StubBox()
    notifier = notify.Notifier(env={}, stderr=TTY() if console else None, messagebox=box, mutex=OwnMutex())
    out = io.StringIO()
    code = launcher.run_command(rig.lounge(), notifier, call, console=console, stdout=out, confirm_id=confirm)
    return rig, notifier, box, out, code


def first_then(test, first_setup, choice, change):
    """Show a first notice, apply ``change`` while the dialog is open, answer ``choice``."""
    rig = Rig(test)
    first_setup(rig)
    box = StubBox(returns={0: choice}, during={0: lambda: change(rig)})
    notifier = notify.Notifier(env={}, stderr=None, messagebox=box, mutex=OwnMutex())
    code = launcher.run_icon(rig.lounge(), notifier)
    return rig, notifier, box, code


def _retry_change(setup):
    def change(rig):
        for lock in rig.held:
            lock.close()
        rig.held.clear()
        for server in list(rig.servers):
            server.release()
        rig.browser.results.clear()
        setup(rig)
    return change


class NotifyDictionaryTests(unittest.TestCase):
    def test_n1_display_path_selection(self):
        class Pipe(io.StringIO):
            def isatty(self):
                return False
        self.assertEqual(notify.choose_path(None), "messagebox")
        self.assertEqual(notify.choose_path(Pipe()), "messagebox")
        self.assertEqual(notify.choose_path(TTY()), "stderr")

    def test_n2_phrases_match_the_spec_tables_exactly(self):
        self.assertEqual([code_of(r[0]) for r in FIRST_ROWS], list(notify.FIRST))
        for code, title, body, buttons, _ in FIRST_ROWS:
            code = code_of(code)
            notice = notify.render(code, "first")
            self.assertEqual((notice.title, notice.body), (title, body))
            expected = (notify.MB_RETRYCANCEL if "다시 시도" in buttons else
                        notify.YESNO_DEFAULT_NO if "예(" in buttons else notify.MB_OK)
            self.assertEqual(notice.buttons, expected)
            if expected != notify.MB_OK:
                self.assertTrue(body.startswith("다시 시도는" if expected == notify.MB_RETRYCANCEL else "예는"))
        self.assertEqual({code_of(r[0]) for r in RESULT_ROWS}, set(notify.RESULT))
        for code, body, _ in RESULT_ROWS:
            notice = notify.render(code_of(code), "final")
            self.assertEqual(notice.body, body)
            self.assertEqual(notice.buttons, notify.MB_OK)
        self.assertEqual(notify.render("lounge_recovery_skipped", "final").title, "라운지를 복구하지 않음")
        self.assertEqual(notify.render("lounge_recovery_failed", "final").title, "라운지 복구 실패")
        for code in notify.FIRST:
            self.assertEqual(notify.render(code, "final").title, notify.FIRST[code][0])
        self.assertEqual([code_of(r[0]) for r in COMMAND_ROWS], list(notify.COMMAND))
        for code, title, body, _ in COMMAND_ROWS:
            notice = notify.render(code_of(code), "command")
            self.assertEqual((notice.title, notice.body, notice.buttons), (title, body, notify.MB_OK))
        self.assertEqual((len(notify.FIRST), len(notify.RESULT), len(notify.COMMAND)), (7, 9, 11))
        for table, stage in ((notify.FIRST, "first"), (notify.RESULT, "final"), (notify.COMMAND, "command")):
            for code in table:
                for injected in (None,) + INJECTED + notify.CAUSES:
                    notice = notify.render(code, stage, injected)
                    self.assertLessEqual(len(notice.title), notify.TITLE_LIMIT)
                    self.assertLessEqual(len(notice.body), notify.BODY_LIMIT)
                    for value in INJECTED:
                        self.assertNotIn(value, notice.title + notice.body)
                    if code == "lounge_unavailable" and injected in notify.CAUSES:
                        self.assertIn(f"`{injected}`", notice.body)
                        self.assertEqual(notice.body.replace(f"`{injected}`", notify.CAUSE_SLOT),
                                         notify.render(code, stage).body)

    def test_n4_open_identical_notice_is_not_shown_twice(self):
        class Mutex:
            def __init__(self, existing):
                self.existing = existing
                self.released = []

            def acquire(self, name):
                return (None, True) if name in self.existing else (name, False)

            def release(self, handle):
                self.released.append(handle)
        box = StubBox()
        mutex = Mutex({"Local\\BatonLoungeNotice-lounge_starting-first"})
        notifier = notify.Notifier(env={}, stderr=None, messagebox=box, mutex=mutex)
        first = notifier.show("launcher", "lounge_starting", "first")
        self.assertEqual((first.displayed, first.suppressed, len(box.calls), len(notifier.history)), (False, True, 0, 1))
        final = notifier.show("launcher", "lounge_starting", "final")
        self.assertEqual((final.displayed, len(box.calls)), (True, 1))
        self.assertEqual(mutex.released, ["Local\\BatonLoungeNotice-lounge_starting-final"])

    def test_a_notice_open_in_another_process_does_not_suppress_the_ones_of_these_tests(self):
        if os.name == "nt":
            shared = notify.WindowsMutex()
            handle, _ = shared.acquire("Local\\BatonLoungeNotice-lounge_unresponsive-first")
            self.addCleanup(shared.release, handle)
        box = StubBox()
        self.assertTrue(Rig(self).notifier(box).show("launcher", "lounge_unresponsive", "first").displayed)
        self.assertEqual(len(box.calls), 1)

    def test_n9_file_record_hook_accepts_only_absolute_file_paths(self):
        with self.subTest("absolute"):
            rig = Rig(self)
            target = rig.tmp / "기록.jsonl"
            notifier = notify.Notifier(env={"BATON_LOUNGE_NOTIFY": f"file:{target}"}, stderr=None,
                                       messagebox=StubBox(), mutex=OwnMutex())
            for code, stage in (("lounge_launch_busy", "first"), ("lounge_unresponsive", "first"),
                                ("lounge_starting", "final"), ("lounge_stop_timeout", "command")):
                notifier.show("launcher", code, stage)
            lines = [json.loads(l) for l in target.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([l["returned"] for l in lines], [notify.IDCANCEL, notify.IDNO, notify.IDOK, notify.IDOK])
            self.assertEqual(set(lines[0]), {"call", "code", "stage", "path", "title", "body", "buttons", "returned",
                                             "stderr_none"})
            self.assertEqual((lines[0]["path"], lines[0]["stderr_none"], lines[0]["buttons"]),
                             ("messagebox", True, notify.MB_RETRYCANCEL))
        for value in ("file:relative.jsonl", "relative", "stderr", "file:"):
            with self.subTest(value=value):
                box = StubBox()
                notifier = notify.Notifier(env={"BATON_LOUNGE_NOTIFY": value}, stderr=None, messagebox=box, mutex=OwnMutex())
                notifier.show("launcher", "lounge_starting", "first")
                self.assertEqual(len(box.calls), 1)

    def test_n9b_file_record_never_stores_the_diagnostic_id(self):
        """D06: the identifier is console-only. The test recording omits it in every mode, while
        a console still receives the identifier line exactly once."""
        diagnostic = "진단 식별자 0123456789ab"
        for console in (True, False):
            with self.subTest(console=console):
                rig = Rig(self)
                target = rig.tmp / "기록.jsonl"
                stderr = TTY() if console else None
                notifier = notify.Notifier(env={"BATON_LOUNGE_NOTIFY": f"file:{target}"}, stderr=stderr,
                                           messagebox=StubBox(), mutex=OwnMutex())
                notifier.show("recover", "lounge_unresponsive", "command", extra_line=diagnostic)
                recorded = target.read_text(encoding="utf-8")
                self.assertNotIn("0123456789ab", recorded)
                self.assertEqual(set(json.loads(recorded)), {"call", "code", "stage", "path", "title", "body",
                                                             "buttons", "returned", "stderr_none"})
                if console:
                    self.assertEqual(stderr.getvalue().splitlines(), [diagnostic])

    def test_n11_no_secret_path_clipboard_or_explorer(self):
        for name in ("lounge_launcher.py", "lounge_notify.py"):
            source = (ROOT / "src/baton" / name).read_text(encoding="utf-8")
            for forbidden in ("OpenClipboard", "SetClipboardData", "os.startfile", "explorer", "ShellExecute"):
                self.assertNotIn(forbidden, source, (name, forbidden))
        notices = []
        for table, stage in ((notify.FIRST, "first"), (notify.RESULT, "final"), (notify.COMMAND, "command")):
            for code in table:
                notice = notify.render(code, stage, "server_exited")
                notices.append(notice.title + notice.body)
        text = "\n".join(notices)
        self.assertNotIn("launch=", text)
        self.assertNotIn("X-Baton-Proof", text)
        self.assertIsNone(re.search(r"[A-Za-z]:\\\\Users", text))
        self.assertEqual(re.findall(r"BATON_HOME\\lounge\\launcher\.log", text).__len__(), text.count("launcher.log"))
        # Launcher records after an O09 history carry no token, URL or path.
        rig, notifier, _ = run_icon_row(self, O_ROWS["O09"][0])
        notifier.show("launcher", "lounge_browser_failed", "final")
        log = rig.paths.log.read_text(encoding="utf-8")
        self.assertNotIn("launch=", log)
        self.assertNotIn("tok", log)
        self.assertNotIn(str(rig.home), log)
        failing = notify.Notifier(env={}, stderr=None, messagebox=StubBox(returns={0: 0}), mutex=OwnMutex(),
                                  lounge_dir=rig.paths.dir)
        failing.show("launcher", "lounge_browser_failed", "first")
        last = rig.paths.last.read_text(encoding="utf-8")
        self.assertEqual(set(json.loads(last)), {"code", "stage", "at"})


class NotifyFlowTests(unittest.TestCase):
    def test_n3_first_then_at_most_one_result(self):
        for code, (setup, expected) in O_ROWS.items():
            if expected == "opened":
                continue
            with self.subTest(row=code):
                rig, notifier, _ = run_icon_row(self, setup)
                self.assertEqual([(h.notice.code, h.notice.stage) for h in notifier.history], [(expected, "first")])
        rig, notifier, box, code = first_then(self, O_ROWS["O02"][0], notify.IDRETRY, _retry_change(O_ROWS["O08"][0]))
        self.assertEqual(len(box.calls), 1)
        self.assertEqual(code, 0)
        for returned in (1, 0, 99):
            with self.subTest(result_return=returned):
                rig = Rig(self)
                rig.hold_launch()
                box = StubBox(returns={0: notify.IDRETRY, 1: returned})
                code = launcher.run_icon(rig.lounge(), notify.Notifier(env={}, stderr=None, messagebox=box, mutex=OwnMutex()))
                self.assertEqual(len(box.calls), 2)
                self.assertEqual(box.calls[1][2], notify.MB_OK)
                self.assertEqual(code, notify.EXIT_CODES["lounge_launch_busy"])
                self.assertEqual(rig.counts(), dict.fromkeys(rig.counts(), 0))

    def test_n5_notice_is_shown_outside_the_launch_lock(self):
        for name in ("O02", "O05", "O07a", "O09"):
            with self.subTest(row=name):
                rig = Rig(self)
                O_ROWS[name][0](rig)
                if name == "O02":
                    rig.held[0].close()
                    rig.held.clear()
                    rig.limits.launch_wait = 0.0
                    holder = ByteLock(rig.paths.launch_lock)
                    holder.try_acquire()
                    box = StubBox(during={0: holder.close})
                else:
                    box = StubBox()
                free = []

                def probe():
                    lock = ByteLock(rig.paths.launch_lock)
                    free.append(lock.try_acquire())
                    lock.close()
                box.on_call = probe if name != "O02" else None
                launcher.run_icon(rig.lounge(), notify.Notifier(env={}, stderr=None, messagebox=box, mutex=OwnMutex()))
                if name != "O02":
                    self.assertEqual(free, [True])

    def test_n6_recovery_results_after_yes(self):
        outcomes = {}
        for name, (change, expected) in C_ROWS.items():
            with self.subTest(row=name):
                rig, notifier, box, code = first_then(self, lambda r: r.server(responsive=False), notify.IDYES,
                                                      lambda r: change(r, r.servers[0]))
                stages = [(h.notice.code, h.notice.stage) for h in notifier.history]
                self.assertEqual(stages[0], ("lounge_unresponsive", "first"))
                if expected == "opened":
                    self.assertEqual(stages[1:], [])
                    self.assertGreaterEqual(len(rig.browser.urls), 1)
                else:
                    self.assertEqual(stages[1:], [(expected, "final")])
                    self.assertEqual(box.calls[1][2], notify.MB_OK)
                    self.assertEqual(box.calls[1][1], notify.render(expected, "final", "server_exited").body
                                     if expected == "lounge_unavailable" and name == "C06b"
                                     else notify.render(expected, "final", "home_unusable").body)
                self.assertLessEqual(rig.client.calls["shutdown"], 1)
                self.assertLessEqual(len(rig.processes.terminated), 1)
                self.assertLessEqual(rig.starter.starts, 1)
                outcomes[name] = expected
        failures = {code for code in outcomes.values() if code != "opened"}
        self.assertEqual(len(failures), 8)
        self.assertNotIn("lounge_unresponsive", failures)
        self.assertEqual(outcomes["C05"], outcomes["C06e"])

    def test_n7_display_failure_record_and_fixed_exit_code(self):
        for usable in (True, False):
            for mode in ("zero", "raise"):
                with self.subTest(usable=usable, mode=mode):
                    rig = Rig(self)
                    if usable:
                        rig.server(state="starting", started_ago=30.0)
                    else:
                        rig.home_unusable()
                    box = StubBox(returns={0: 0}, raises=mode == "raise")
                    code = launcher.run_icon(rig.lounge(), notify.Notifier(env={}, stderr=None, messagebox=box,
                                                                           mutex=OwnMutex()))
                    expected = "lounge_starting" if usable else "lounge_unavailable"
                    self.assertEqual(code, notify.EXIT_CODES[expected])
                    if usable:
                        last = json.loads(rig.paths.last.read_text(encoding="utf-8"))
                        self.assertEqual((last["code"], last["stage"]), (expected, "first"))
                        self.assertIsInstance(last["at"], int)
                    else:
                        self.assertFalse(rig.paths.dir.exists())
                        self.assertEqual(rig.home.read_bytes(), b"not a directory")

    def test_n8_startup_error_is_shown_without_reflection(self):
        rig, notifier, code = run_icon_row(self, lambda r: r.starter.behaviours.append("exit_error"))
        shown = notifier.history[0]
        self.assertEqual((shown.notice.code, shown.notice.stage), ("lounge_unavailable", "first"))
        self.assertIn("`server_exited`", shown.notice.body)
        for leaked in ("bind_failed", "secret", "token=abc", "C:\\Users"):
            self.assertNotIn(leaked, shown.notice.title + shown.notice.body)

    def test_n10_buttons_and_return_values(self):
        for table, stage in ((notify.FIRST, "first"), (notify.RESULT, "final"), (notify.COMMAND, "command")):
            for code in table:
                buttons = notify.render(code, stage).buttons
                self.assertIn(buttons, (notify.MB_OK, notify.MB_RETRYCANCEL, notify.YESNO_DEFAULT_NO))
                if stage != "first":
                    self.assertEqual(buttons, notify.MB_OK)
        self.assertEqual(notify.YESNO_DEFAULT_NO, 0x104)
        values = (notify.IDOK, notify.IDCANCEL, notify.IDRETRY, notify.IDYES, notify.IDNO, 0, 3)
        scenarios = {"lounge_launch_busy": (O_ROWS["O02"][0], notify.IDRETRY),
                     "lounge_browser_failed": (O_ROWS["O09"][0], notify.IDRETRY),
                     "lounge_unresponsive": (O_ROWS["O07a"][0], notify.IDYES)}
        for code, (setup, action) in scenarios.items():
            for value in values:
                with self.subTest(code=code, value=value):
                    rig = Rig(self)
                    setup(rig)
                    box = StubBox(returns={0: value})
                    launcher.run_icon(rig.lounge(), notify.Notifier(env={}, stderr=None, messagebox=box, mutex=OwnMutex()))
                    self.assertEqual(box.calls[0][2], notify.FIRST[code][2])
                    acted = value == action
                    if code == "lounge_unresponsive":
                        self.assertEqual(rig.client.calls["shutdown"], 1 if acted else 0)
                    elif code == "lounge_browser_failed":
                        self.assertEqual((rig.client.calls["launch_token"], len(rig.browser.urls)),
                                         (2, 2) if acted else (1, 1))
                    else:
                        self.assertEqual(len(box.calls), 2 if acted else 1)
                    if not acted:
                        self.assertEqual(len(box.calls), 1)
                    self.assertEqual(rig.paths.last.exists(), value == 0)

    def test_n12_retry_results(self):
        for first_name in ("O02", "O09"):
            for row, (setup, expected) in O_ROWS.items():
                with self.subTest(first=first_name, retry=row):
                    rig, notifier, box, code = first_then(self, O_ROWS[first_name][0], notify.IDRETRY,
                                                          _retry_change(setup) if row != "O02" else
                                                          (lambda r: None) if first_name == "O02" else
                                                          _retry_change(lambda r: r.hold_launch()))
                    stages = [(h.notice.code, h.notice.stage) for h in notifier.history]
                    first_code = O_ROWS[first_name][1]
                    self.assertEqual(stages[0], (first_code, "first"))
                    if expected == "opened":
                        self.assertEqual(stages[1:], [])
                        continue
                    self.assertEqual(stages[1:], [(expected, "final")])
                    self.assertEqual(box.calls[1][2], notify.MB_OK)
                    if expected == "lounge_unresponsive":
                        self.assertIn("아이콘을 다시 누르면 복구를 고를 수 있습니다", box.calls[1][1])
                        self.assertEqual((rig.client.calls["shutdown"], len(rig.processes.opens)), (0, 0))
                    if expected == "lounge_browser_failed":
                        # one browser attempt per judgment; none after the result notice
                        self.assertEqual(len(rig.browser.urls), (1 if first_name == "O09" else 0) + 1)
                    self.assertEqual(len(box.calls), 2)

    def test_n13_matrix_rows_cover_every_phrase_both_ways(self):
        first, final, command = set(), set(), set()
        for name, (setup, expected) in O_ROWS.items():
            rig, notifier, _ = run_icon_row(self, setup)
            first.update(h.notice.code for h in notifier.history if h.notice.stage == "first")
            for console in (True, False):
                _, notifier, _, _, _ = run_command_row(self, "launcher", setup, console)
                command.update(h.notice.code for h in notifier.history)
                if expected != "opened":
                    self.assertEqual([h.notice.code for h in notifier.history], [expected], name)
        for rows, call in ((S_ROWS, "stop"), (S_ROWS, "restart"), (D_ROWS, "recover")):
            for name, (setup, expected) in rows.items():
                for console in (True, False):
                    rig, notifier, box, out, code = run_command_row(self, call, setup, console)
                    command.update(h.notice.code for h in notifier.history)
                    if call != "restart":
                        shown = [h.notice.code for h in notifier.history]
                        self.assertEqual(shown, [] if expected in launcher.SUCCESS[call] else [expected], (name, call))
        for name, (change, expected) in C_ROWS.items():
            for console in (True, False):
                rig, notifier, box, out, code = run_command_row(self, "recover_confirm", None, console, change=change)
                shown = [h.notice.code for h in notifier.history]
                self.assertEqual(shown, [] if expected == "opened" else [expected], name)
                command.update(shown)
            rig, notifier, box, code = first_then(self, lambda r: r.server(responsive=False), notify.IDYES,
                                                  lambda r: change(r, r.servers[0]))
            final.update(h.notice.code for h in notifier.history if h.notice.stage == "final")
        for first_name in ("O02", "O09"):
            for row, (setup, expected) in O_ROWS.items():
                if row == "O02":
                    continue
                rig, notifier, box, code = first_then(self, O_ROWS[first_name][0], notify.IDRETRY, _retry_change(setup))
                final.update(h.notice.code for h in notifier.history if h.notice.stage == "final")
            rig, notifier, box, code = first_then(self, O_ROWS[first_name][0], notify.IDRETRY,
                                                  _retry_change(lambda r: r.hold_launch()))
            final.update(h.notice.code for h in notifier.history if h.notice.stage == "final")
        self.assertEqual(first, set(notify.FIRST))
        self.assertEqual(final, set(notify.RESULT))
        self.assertEqual(command, set(notify.COMMAND))
        for table, actions in ((RESULT_ROWS, 2), (COMMAND_ROWS, 3)):
            for row in table:
                self.assertTrue(any(word in row[actions] for word in ALLOWED_ACTIONS), row)
        for body in [b for _, b, _ in notify.FIRST.values()] + [b for _, b in notify.RESULT.values()] + \
                [b for _, b in notify.COMMAND.values()]:
            self.assertNotIn("설정 열기", body)
            self.assertNotIn("클립보드", body)
        self.assertIn("기본 브라우저 설정", notify.RESULT["lounge_browser_failed"][1])
        self.assertIn("기본 브라우저 설정", notify.COMMAND["lounge_browser_failed"][1])

    def test_n13b_first_browser_failure_effects_and_order(self):
        for name, starts in (("O09b", 1), ("O09", 0)):
            with self.subTest(row=name):
                rig = Rig(self)
                rig.client.order = []
                O_ROWS[name][0](rig)
                box = StubBox(returns={0: notify.IDCANCEL})
                box.on_call = lambda: rig.client.order.append("notice")
                launcher.run_icon(rig.lounge(), notify.Notifier(env={}, stderr=None, messagebox=box, mutex=OwnMutex()))
                expected = (["start"] if starts else []) + ["token", "browser", "notice"]
                self.assertEqual(rig.client.order, expected)
                self.assertEqual(rig.starter.starts, starts)
                self.assertEqual(len(box.calls), 1)

    def test_n14_command_display_columns(self):
        calls = {"launcher": O_ROWS, "stop": S_ROWS, "restart": S_ROWS, "recover": D_ROWS}
        for call, rows in calls.items():
            for name, (setup, expected) in rows.items():
                for console in (True, False):
                    if call == "launcher" and not console:
                        continue  # the windowless no-argument call is the icon column (I1)
                    with self.subTest(call=call, row=name, console=console):
                        rig, notifier, box, out, code = run_command_row(self, call, setup, console)
                        final = (notifier.history[0].notice.code if notifier.history else
                                 out.getvalue().strip() or None)
                        success = final is None or final in launcher.SUCCESS[call]
                        # Fixed per-command status: the call's success column is 0 (S02 stop with
                        # nothing running included); every other result keeps its code's value
                        # (D02 recover with nothing running is 17).
                        self.assertEqual(code, 0 if success else notify.EXIT_CODES[final])
                        if notifier.history:
                            self.assertEqual(len(notifier.history), 1)
                            self.assertEqual(notifier.history[0].notice.stage, "command")
                            if console:
                                self.assertEqual(box.calls, [])
                                text = notifier.stderr.getvalue()
                                self.assertTrue(text.startswith(final + ": "))
                            else:
                                self.assertEqual(len(box.calls), 1)
                                self.assertEqual(box.calls[0][2], notify.MB_OK)
                            self.assertEqual(out.getvalue(), "")
                        else:
                            self.assertTrue(success)
                            self.assertEqual(out.getvalue(), (final + "\n") if console else "")
                            self.assertEqual(box.calls, [])
                        if call == "restart":
                            self.assertNotIn("lounge_stopped", out.getvalue())
                            self.assertNotIn("lounge_not_running", out.getvalue())
                        if console and notifier.history:
                            lines = notifier.stderr.getvalue().splitlines()
                            ids = [l for l in lines if l.startswith("진단 식별자 ")]
                            self.assertEqual(len(ids), 1 if (call == "recover" and final == "lounge_unresponsive") else 0)
        for name, (change, expected) in C_ROWS.items():
            for console in (True, False):
                with self.subTest(call="recover_confirm", row=name, console=console):
                    rig, notifier, box, out, code = run_command_row(self, "recover_confirm", None, console, change=change)
                    self.assertEqual(code, 0 if expected == "opened" else notify.EXIT_CODES[expected])
                    if expected == "opened":
                        self.assertEqual(notifier.history, [])
                        self.assertEqual(out.getvalue(), "opened\n" if console else "")
                    else:
                        self.assertEqual([(h.notice.code, h.notice.stage) for h in notifier.history],
                                         [(expected, "command")])
                        self.assertEqual(len(box.calls), 0 if console else 1)
                        if console:
                            self.assertNotIn("진단 식별자 ", notifier.stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
