"""Offline lounge launcher cases K, L and I (Plan PLAN-LOUNGE-WEB-001 unit 1).

Fake-adapter cases run the real decision code against a fake clock, fake server client,
fake starter, fake browser and a fake process table, with real OS byte-range locks and real
record files in a temporary data home.  Real-process cases start only test-owned launchers,
servers and sentinels in temporary folders and stop every one of them during cleanup.
Model, network and installation calls: 0.
"""
from __future__ import annotations

import hashlib
import io
import inspect
import itertools
import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import re
import tempfile
import textwrap
import threading
import time
import unittest
from collections import Counter
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

from baton import lounge_launcher as launcher  # noqa: E402
from baton import lounge_notify as notify  # noqa: E402
from baton import private_dir  # noqa: E402
from baton.lounge_launcher import ByteLock, Limits, Lounge, LoungePaths, OwnerUnverified  # noqa: E402

BASE_PYTHON = getattr(sys, "_base_executable", sys.executable) or sys.executable
_PORTS = itertools.count(41000)
_PIDS = itertools.count(5000)
SIX = ("starts", "tokens", "browser", "shutdowns", "opens", "terminations")


# --------------------------------------------------------------------------------------------
# Fakes
# --------------------------------------------------------------------------------------------
class FakeClock:
    def __init__(self, start: float = 1_800_000_000.0):
        self.now = start
        self.events: list[tuple[float, int, object]] = []
        self._seq = itertools.count()

    def time(self) -> float:
        return self.now

    def at(self, delay: float, action) -> None:
        self.events.append((self.now + delay, next(self._seq), action))
        self.events.sort(key=lambda e: (e[0], e[1]))

    def sleep(self, seconds: float) -> None:
        target = self.now + max(0.0, seconds)
        while self.events and self.events[0][0] <= target:
            when, _, action = self.events.pop(0)
            self.now = max(self.now, when)
            action()
        self.now = target


class FakeServer:
    """Holds the real ``server.lock`` in this process and writes a real ``instance.json``."""

    def __init__(self, rig, *, state="ready", started_ago=0.0, stopping_ago=None, responsive=True,
                 accept_shutdown=True, release_after=1.0, nonce=None, image=None, hello_silent=False):
        self.rig = rig
        self.port = next(_PORTS)
        self.pid = next(_PIDS)
        self.nonce = nonce or secrets.token_hex(8)
        self.image = image or r"C:\Python\pythonw.exe"
        self.created = 130_000_000_000_000_000 + self.pid
        self.launch_key = secrets.token_urlsafe(16)
        self.state = state
        self.started_at = rig.clock.time() - started_ago
        self.stopping_since = None if stopping_ago is None else rig.clock.time() - stopping_ago
        self.responsive = responsive
        self.hello_silent = hello_silent
        self.accept_shutdown = accept_shutdown
        self.release_after = release_after
        self.alive = True
        rig.paths.dir.mkdir(parents=True, exist_ok=True)
        launcher.secure_dir(rig.paths.dir)
        self.lock = ByteLock(rig.paths.server_lock)
        assert self.lock.try_acquire(), "fake server could not take server.lock"
        rig.servers.append(self)
        rig.client.servers[self.port] = self
        rig.processes.table[self.pid] = {"image": self.image, "created": self.created, "alive": True, "server": self}
        self.write()

    def record(self) -> dict:
        return {"server_pid": self.pid, "server_image": self.image, "server_created": self.created,
                "port": self.port if self.state != "starting" else None, "nonce": self.nonce,
                "launch_key": self.launch_key, "state": self.state, "started_at": self.started_at,
                "stopping_since": self.stopping_since}

    def write(self) -> None:
        self.rig.paths.instance.write_text(json.dumps(self.record()), encoding="utf-8")

    def set(self, **values) -> None:
        for key, value in values.items():
            setattr(self, key, value)
        self.write()

    def begin_stopping(self) -> None:
        self.set(state="stopping", stopping_since=self.rig.clock.time())
        if self.release_after is not None:
            self.rig.clock.at(self.release_after, self.release)

    def release(self, remove: bool = True) -> None:
        if not self.alive:
            return
        self.alive = False
        self.lock.close()
        self.rig.processes.table[self.pid]["alive"] = False
        if remove:
            try:
                rec = json.loads(self.rig.paths.instance.read_text(encoding="utf-8"))
                if rec.get("nonce") == self.nonce:
                    self.rig.paths.instance.unlink()
            except (OSError, ValueError):
                pass


class FakeClient:
    def __init__(self, clock: FakeClock):
        self.clock = clock
        self.servers: dict[int, FakeServer] = {}
        self.calls = Counter()
        self.shutdown_nonces: list[str] = []
        self.order: list[str] | None = None

    def _server(self, record):
        server = self.servers.get(record.port)
        return server if server is not None and server.alive else None

    def hello(self, record, timeout):
        self.calls["hello"] += 1
        server = self._server(record)
        if server is not None and server.responsive and not server.hello_silent and server.state == "ready":
            return server.nonce
        self.clock.sleep(timeout)
        return None

    def launch_token(self, record, timeout):
        server = self._server(record)
        if server is None or not server.responsive:
            self.clock.sleep(timeout)
            return None
        self.calls["launch_token"] += 1
        if self.order is not None:
            self.order.append("token")
        return f"tok{self.calls['launch_token']}-{secrets.token_hex(4)}"

    def shutdown(self, record, nonce, timeout):
        self.calls["shutdown"] += 1
        self.shutdown_nonces.append(nonce)
        server = self._server(record)
        if server is None or not server.responsive or not server.accept_shutdown:
            self.clock.sleep(timeout)
            return False
        if nonce != server.nonce:
            return False
        server.begin_stopping()
        return True


class FakeChild:
    def __init__(self, pid):
        self.pid = pid
        self.code = None

    def poll(self):
        return self.code


class FakeStarter:
    """Behaviours: ready, starting, deaf (ready but no hello), exit, exit_error."""

    def __init__(self, rig):
        self.rig = rig
        self.behaviours: list[str] = []
        self.starts = 0

    def start(self, paths):
        self.starts += 1
        if self.rig.client.order is not None:
            self.rig.client.order.append("start")
        behaviour = self.behaviours.pop(0) if self.behaviours else "ready"
        child = FakeChild(next(_PIDS))
        rig = self.rig
        if behaviour == "ready":
            rig.clock.at(1.0, lambda: FakeServer(rig))
        elif behaviour == "starting":
            rig.clock.at(1.0, lambda: FakeServer(rig, state="starting"))
        elif behaviour == "deaf":
            rig.clock.at(1.0, lambda: FakeServer(rig, responsive=False))
        elif behaviour == "exit_error":
            def fail():
                paths.startup_error.write_text(json.dumps({"code": "bind_failed", "detail": "C:\\Users\\secret token=abc"}),
                                               encoding="utf-8")
                child.code = 10
            rig.clock.at(1.0, fail)
        elif behaviour == "exit":
            rig.clock.at(1.0, lambda: setattr(child, "code", 10))
        else:
            raise AssertionError(behaviour)
        return child


class FakeBrowser:
    def __init__(self, rig):
        self.rig = rig
        self.results: list[bool] = []
        self.urls: list[str] = []

    def __call__(self, url):
        self.urls.append(url)
        if self.rig.client.order is not None:
            self.rig.client.order.append("browser")
        return self.results.pop(0) if self.results else True


class FakeHandle:
    _values = itertools.count(9000)

    def __init__(self, processes, pid, entry):
        self.processes = processes
        self.pid = pid
        self.entry = entry
        self.value = next(self._values)
        self.closed = False

    def created(self):
        hook = self.processes.created_override
        return hook(self.pid) if hook else self.entry["created"]

    def image(self):
        if self.processes.on_image:
            self.processes.on_image()
        return self.entry["image"]

    def terminate(self):
        self.processes.terminated.append(self.value)
        server = self.entry.get("server")
        if server is not None and self.processes.terminate_releases:
            server.release(remove=False)
        return True

    def close(self):
        self.closed = True
        self.processes.closed.append(self.value)


class FakeProcesses:
    def __init__(self):
        self.table: dict[int, dict] = {}
        self.opens: list[int] = []
        self.handles: list[FakeHandle] = []
        self.terminated: list[int] = []
        self.closed: list[int] = []
        self.fail: str | None = None
        self.created_override = None
        self.on_image = None
        self.terminate_releases = True

    def open(self, pid):
        self.opens.append(pid)
        if self.fail:
            raise OwnerUnverified(self.fail)
        entry = self.table.get(pid)
        if entry is None or not entry["alive"]:
            raise OwnerUnverified("not_found")
        handle = FakeHandle(self, pid, entry)
        self.handles.append(handle)
        return handle


class StubBox:
    """Message box stub: scripted return values and callbacks while the dialog is open."""

    def __init__(self, returns=None, during=None, raises=False):
        self.calls: list[tuple[str, str, int]] = []
        self.returns = dict(returns or {})
        self.during = dict(during or {})
        self.raises = raises
        self.on_call = None

    def __call__(self, title, body, flags):
        index = len(self.calls)
        self.calls.append((title, body, flags))
        if self.on_call:
            self.on_call()
        if index in self.during:
            self.during[index]()
        if self.raises:
            raise OSError("display failed")
        return self.returns.get(index, notify.CLOSE_VALUE[flags])


class TTY(io.StringIO):
    def isatty(self):
        return True


class OwnMutex(notify.WindowsMutex):
    """The real named mutex under a name of this process: all processes of a Windows session share the real name,
    and tests that run side by side would suppress each other's notices."""

    def acquire(self, name: str):
        return super().acquire(f"{name}-{os.getpid()}") if os.name == "nt" else (None, False)


class Rig:
    def __init__(self, test: unittest.TestCase, limits: Limits | None = None):
        self.test = test
        directory = tempfile.TemporaryDirectory(prefix="lounge-rig-")
        test.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)
        self.home = self.tmp / "데이터 홈"
        self.paths = LoungePaths(self.home)
        self.clock = FakeClock()
        self.client = FakeClient(self.clock)
        self.processes = FakeProcesses()
        self.servers: list[FakeServer] = []
        self.starter = FakeStarter(self)
        self.browser = FakeBrowser(self)
        self.limits = limits or Limits()
        self.make_dir = None
        self.held: list[ByteLock] = []
        test.addCleanup(self.close)

    def close(self):
        for server in self.servers:
            server.lock.close()
        for lock in self.held:
            lock.close()

    def lounge(self) -> Lounge:
        return Lounge(self.home, limits=self.limits, clock=self.clock, client=self.client, starter=self.starter,
                      browser=self.browser, processes=self.processes, make_dir=self.make_dir)

    def server(self, **kwargs) -> FakeServer:
        return FakeServer(self, **kwargs)

    def hold_launch(self) -> ByteLock:
        self.paths.dir.mkdir(parents=True, exist_ok=True)
        launcher.secure_dir(self.paths.dir)
        lock = ByteLock(self.paths.launch_lock)
        assert lock.try_acquire()
        self.held.append(lock)
        return lock

    def hold_server_lock_without_record(self) -> ByteLock:
        self.paths.dir.mkdir(parents=True, exist_ok=True)
        launcher.secure_dir(self.paths.dir)
        lock = ByteLock(self.paths.server_lock)
        assert lock.try_acquire()
        self.held.append(lock)
        return lock

    def home_unusable(self):
        if self.home.is_dir():
            shutil.rmtree(self.home)
        self.home.parent.mkdir(parents=True, exist_ok=True)
        self.home.write_bytes(b"not a directory")

    def counts(self) -> dict:
        return {"starts": self.starter.starts, "tokens": self.client.calls["launch_token"],
                "browser": len(self.browser.urls), "shutdowns": self.client.calls["shutdown"],
                "opens": len(self.processes.opens), "terminations": len(self.processes.terminated)}

    def notifier(self, box=None, *, console=False) -> notify.Notifier:
        return notify.Notifier(env={}, stderr=TTY() if console else None, messagebox=box or StubBox(), mutex=OwnMutex())

    def snapshot_bytes(self) -> dict:
        result = {}
        # server.lock is byte-range locked by its holder and is never read here.
        for path in (self.paths.instance, self.paths.registry):
            result[path.name] = path.read_bytes() if path.exists() else None
        return result


def zero(rig) -> dict:
    return dict.fromkeys(SIX, 0)


# --------------------------------------------------------------------------------------------
# Fake-adapter lifecycle cases
# --------------------------------------------------------------------------------------------
class LauncherFakeTests(unittest.TestCase):
    def test_l4_slow_hello_is_unresponsive_without_new_binding(self):
        rig = Rig(self)
        rig.server(responsive=False)
        before = rig.paths.instance.read_bytes()
        result = rig.lounge().admission()
        self.assertEqual(result.code, "lounge_unresponsive")
        self.assertEqual(rig.client.calls["hello"], 3)
        self.assertEqual(rig.starter.starts, 0)
        self.assertEqual(rig.paths.instance.read_bytes(), before)

    def test_l5_starting_server_that_becomes_ready_is_reused(self):
        rig = Rig(self)
        server = rig.server(state="starting")
        rig.clock.at(5.0, lambda: server.set(state="ready"))
        result = rig.lounge().admission()
        self.assertEqual(result.code, "opened")
        self.assertEqual(rig.starter.starts, 0)
        self.assertIn(f"127.0.0.1:{server.port}/?launch=", rig.browser.urls[0])

    def test_l13_recovery_targets_only_the_recorded_server_pid(self):
        rig = Rig(self)
        server = rig.server(responsive=False)
        # Fake process table: redirector 100, server (recorded), project Task 300, unrelated python 400.
        rig.processes.table[100] = {"image": r"C:\venv\Scripts\pythonw.exe", "created": 1, "alive": True}
        rig.processes.table[300] = {"image": r"C:\Python\python.exe", "created": 3, "alive": True}
        rig.processes.table[400] = {"image": r"C:\Python\python.exe", "created": 4, "alive": True}
        lounge = rig.lounge()
        lounge.launcher_child_pid = 100
        result = lounge.recover(snapshot=launcher.parse_record(rig.paths.instance.read_bytes()).snapshot)
        self.assertEqual(result.code, "opened")
        self.assertEqual(rig.processes.opens, [server.pid])
        self.assertEqual(len(rig.processes.terminated), 1)
        self.assertEqual(rig.processes.terminated, [rig.processes.handles[0].value])
        self.assertTrue(all(rig.processes.table[pid]["alive"] for pid in (100, 300, 400)))

    def test_l14_ownership_mismatch_terminates_nothing(self):
        cases = ["created", "image", "missing", "denied", "query"]
        for case in cases:
            with self.subTest(case=case):
                rig = Rig(self)
                server = rig.server(responsive=False, accept_shutdown=False)
                snapshot = launcher.parse_record(rig.paths.instance.read_bytes()).snapshot
                if case == "created":
                    rig.processes.created_override = lambda pid: 1
                elif case == "image":
                    rig.processes.table[server.pid]["image"] = r"C:\Other\pythonw.exe"
                elif case == "missing":
                    rig.processes.table[server.pid]["alive"] = False
                elif case == "denied":
                    rig.processes.fail = "access_denied"
                else:
                    rig.processes.fail = "query_failed"
                before = rig.paths.instance.read_bytes()
                result = rig.lounge().recover(snapshot=snapshot)
                self.assertEqual(result.code, "lounge_owner_unverified")
                self.assertEqual(rig.processes.terminated, [])
                self.assertEqual(rig.paths.instance.read_bytes(), before)
                self.assertTrue(all(h.closed for h in rig.processes.handles))

    def test_l15_unresponsive_first_notice_and_cancel_are_query_only(self):
        rig = Rig(self)
        rig.server(responsive=False)
        before = rig.snapshot_bytes()
        observed = {}
        box = StubBox(returns={0: notify.IDNO})
        box.on_call = lambda: observed.setdefault("at_first", rig.counts())
        code = launcher.run_icon(rig.lounge(), rig.notifier(box))
        self.assertEqual(observed["at_first"], zero(rig))
        self.assertEqual(rig.counts(), zero(rig))
        self.assertEqual(len(box.calls), 1)
        self.assertEqual(code, notify.EXIT_CODES["lounge_unresponsive"])
        self.assertEqual(rig.snapshot_bytes(), before)

    def test_l16_lock_held_after_termination_is_recovery_failed(self):
        rig = Rig(self)
        server = rig.server(responsive=False, accept_shutdown=False)
        rig.processes.terminate_releases = False
        snapshot = launcher.parse_record(rig.paths.instance.read_bytes()).snapshot
        result = rig.lounge().recover(snapshot=snapshot)
        self.assertEqual(result.code, "lounge_recovery_failed")
        self.assertEqual(rig.starter.starts, 0)
        self.assertEqual(rig.client.calls["shutdown"], 1)
        self.assertEqual(len(rig.processes.terminated), 1)
        self.assertTrue(server.alive)

    def test_l17_start_delay_first_notice_and_buttons(self):
        for ago, code, buttons in ((30.0, "lounge_starting", notify.MB_OK),
                                   (150.0, "lounge_unresponsive", notify.YESNO_DEFAULT_NO)):
            with self.subTest(ago=ago):
                rig = Rig(self)
                rig.server(state="starting", started_ago=ago)
                box = StubBox(returns={0: notify.IDNO})
                launcher.run_icon(rig.lounge(), rig.notifier(box))
                self.assertEqual(len(box.calls), 1)
                self.assertEqual(box.calls[0][2], buttons)
                self.assertEqual(box.calls[0][0], notify.FIRST[code][0])
                self.assertEqual(rig.counts(), zero(rig))

    def test_l18_unusable_home_starts_nothing_and_writes_nothing(self):
        for variant in ("file", "mkdir"):
            with self.subTest(variant=variant):
                rig = Rig(self)
                if variant == "file":
                    rig.home_unusable()
                else:
                    def refuse(path):
                        raise PermissionError("denied")
                    rig.make_dir = refuse
                box = StubBox()
                code = launcher.run_icon(rig.lounge(), rig.notifier(box))
                self.assertEqual(code, notify.EXIT_CODES["lounge_unavailable"])
                self.assertEqual(rig.starter.starts, 0)
                self.assertIn("`home_unusable`", box.calls[0][1])
                if variant == "file":
                    self.assertEqual(rig.home.read_bytes(), b"not a directory")
                else:
                    self.assertFalse(rig.home.exists())
                for name in ("startup-error.json", "launcher-last.json", "launcher.log"):
                    self.assertFalse((rig.paths.dir / name).exists())

    def test_l18b_server_exit_before_ready_is_server_exited_once(self):
        for behaviour in ("exit_error", "exit"):
            with self.subTest(behaviour=behaviour):
                rig = Rig(self)
                rig.starter.behaviours = [behaviour]
                box = StubBox()
                code = launcher.run_icon(rig.lounge(), rig.notifier(box))
                self.assertEqual(code, notify.EXIT_CODES["lounge_unavailable"])
                self.assertEqual(rig.starter.starts, 1)
                self.assertEqual(len(box.calls), 1)
                body = box.calls[0][1]
                self.assertIn("`server_exited`", body)
                self.assertNotIn("bind_failed", body)
                self.assertNotIn("secret", body)

    def test_l19_missing_or_damaged_record_is_owner_unverified(self):
        variants = {"missing": None, "truncated": b'{"server_pid": 12, "nonce"',
                    "no_created": json.dumps({"server_pid": 12, "server_image": "x", "port": 1, "nonce": "n",
                                              "launch_key": "k", "state": "ready", "started_at": 1}).encode()}
        for name, raw in variants.items():
            for call in ("admission", "stop"):
                with self.subTest(variant=name, call=call):
                    rig = Rig(self)
                    rig.hold_server_lock_without_record()
                    if raw is not None:
                        rig.paths.instance.write_bytes(raw)
                    before = rig.snapshot_bytes()
                    if call == "admission":
                        box = StubBox()
                        launcher.run_icon(rig.lounge(), rig.notifier(box))
                        self.assertEqual(box.calls[0][0], notify.FIRST["lounge_owner_unverified"][0])
                        self.assertEqual(box.calls[0][2], notify.MB_OK)
                    else:
                        self.assertEqual(rig.lounge().stop().code, "lounge_owner_unverified")
                    self.assertEqual(rig.counts(), zero(rig))
                    self.assertEqual(rig.snapshot_bytes(), before)

    def test_l20_replaced_target_during_dialog_is_not_terminated(self):
        for healthy in (True, False):
            with self.subTest(healthy=healthy):
                rig = Rig(self)
                old = rig.server(responsive=False)

                def replace():
                    old.release()
                    rig.server(responsive=healthy)
                box = StubBox(returns={0: notify.IDYES}, during={0: replace})
                launcher.run_icon(rig.lounge(), rig.notifier(box))
                self.assertEqual(rig.client.calls["shutdown"], 0)
                self.assertEqual(rig.processes.opens, [])
                self.assertEqual(rig.processes.terminated, [])
                if healthy:
                    self.assertEqual(len(box.calls), 1)
                    self.assertEqual(len(rig.browser.urls), 1)
                else:
                    self.assertEqual(len(box.calls), 2)
                    self.assertEqual(box.calls[1][0], notify.RESULT["lounge_recovery_skipped"][0])
                    self.assertEqual(box.calls[1][2], notify.MB_OK)

    def test_l21_recovered_or_stopping_target_during_dialog(self):
        for case in ("a", "b", "c"):
            with self.subTest(case=case):
                rig = Rig(self)
                server = rig.server(responsive=False)

                def change():
                    if case == "a":
                        server.responsive = True
                    else:
                        server.set(state="stopping", stopping_since=rig.clock.time())
                        if case == "b":
                            rig.clock.at(5.0, server.release)
                box = StubBox(returns={0: notify.IDYES}, during={0: change})
                launcher.run_icon(rig.lounge(), rig.notifier(box))
                self.assertEqual((rig.client.calls["shutdown"], len(rig.processes.opens), len(rig.processes.terminated)),
                                 (0, 0, 0))
                titles = [c[0] for c in box.calls]
                self.assertEqual(titles.count(notify.FIRST["lounge_unresponsive"][0]), 1)
                if case == "a":
                    self.assertEqual(rig.starter.starts, 0)
                    self.assertEqual(len(box.calls), 1)
                elif case == "b":
                    self.assertEqual(rig.starter.starts, 1)
                    self.assertEqual(len(box.calls), 1)
                else:
                    self.assertEqual(rig.starter.starts, 0)
                    self.assertEqual(box.calls[1], (notify.RESULT["lounge_stopping"][0],
                                                    notify.RESULT["lounge_stopping"][1], notify.MB_OK))

    def test_l22_termination_uses_only_the_verified_handle(self):
        for case in ("a", "b", "c"):
            with self.subTest(case=case):
                rig = Rig(self)
                server = rig.server(responsive=False, accept_shutdown=False)
                snapshot = launcher.parse_record(rig.paths.instance.read_bytes()).snapshot
                if case == "b":
                    rig.processes.created_override = lambda pid: server.created + 1
                if case == "c":
                    rig.processes.on_image = lambda: server.set(nonce="changed-after-handle")
                result = rig.lounge().recover(snapshot=snapshot)
                self.assertEqual(len(rig.processes.opens), 1)
                self.assertTrue(all(h.closed for h in rig.processes.handles))
                if case == "a":
                    self.assertEqual(result.code, "opened")
                    self.assertEqual(rig.processes.terminated, [rig.processes.handles[0].value])
                else:
                    self.assertEqual(result.code, "lounge_owner_unverified")
                    self.assertEqual(rig.processes.terminated, [])

    def test_l23_screen_stop_overlapping_launcher(self):
        cases = {"a": (0.0, 5.0, "opened", None), "b": (20.0, None, "lounge_stopping", notify.MB_OK),
                 "c": (70.0, None, "lounge_unresponsive", notify.YESNO_DEFAULT_NO)}
        for case, (ago, release, code, buttons) in cases.items():
            with self.subTest(case=case):
                rig = Rig(self)
                rig.server(state="stopping", stopping_ago=ago, release_after=release)
                if release is not None:
                    rig.servers[0].release_after = release
                    rig.clock.at(release, rig.servers[0].release)
                box = StubBox(returns={0: notify.IDNO})
                launcher.run_icon(rig.lounge(), rig.notifier(box))
                self.assertEqual(rig.client.calls["shutdown"], 0)
                if code == "opened":
                    self.assertEqual(box.calls, [])
                    self.assertEqual(rig.starter.starts, 1)
                else:
                    self.assertEqual(len(box.calls), 1)
                    self.assertEqual(box.calls[0][0], notify.FIRST[code][0])
                    self.assertEqual(box.calls[0][2], buttons)
                    self.assertEqual(rig.starter.starts, 0)

    def test_l24_stop_grace_exceeded_has_same_command_body_on_both_channels(self):
        for call in ("stop", "restart"):
            for history in ("S05", "S07"):
                for console in (True, False):
                    with self.subTest(call=call, history=history, console=console):
                        rig = Rig(self)
                        if history == "S05":
                            rig.server(release_after=None)
                        else:
                            rig.server(state="stopping", stopping_ago=20.0, release_after=None)
                        box = StubBox()
                        notifier = rig.notifier(box, console=console)
                        out = io.StringIO()
                        code = launcher.run_command(rig.lounge(), notifier, call, console=console, stdout=out)
                        self.assertEqual(code, notify.EXIT_CODES["lounge_stop_timeout"])
                        self.assertEqual(rig.client.calls["shutdown"], 1 if history == "S05" else 0)
                        self.assertEqual((rig.starter.starts, len(rig.processes.terminated)), (0, 0))
                        title, body = notify.COMMAND["lounge_stop_timeout"]
                        self.assertEqual(out.getvalue(), "")
                        if console:
                            self.assertEqual(box.calls, [])
                            self.assertEqual(notifier.stderr.getvalue(), f"lounge_stop_timeout: {title}\n{body}\n")
                        else:
                            self.assertEqual(box.calls, [(title, body, notify.MB_OK)])
                        self.assertNotIn("진단 식별자", notifier.stderr.getvalue() if console else "")

    def test_l26_unresponsive_diagnosis_prints_identifier_only_on_console(self):
        histories = {"a": dict(responsive=False), "n_start": dict(state="starting", started_ago=150.0),
                     "n_stop": dict(state="stopping", stopping_ago=70.0, release_after=None)}
        for name, options in histories.items():
            for console in (True, False):
                with self.subTest(history=name, console=console):
                    rig = Rig(self)
                    server = rig.server(**options)
                    before = rig.snapshot_bytes()
                    box = StubBox()
                    notifier = rig.notifier(box, console=console)
                    code = launcher.run_command(rig.lounge(), notifier, "recover", console=console, stdout=io.StringIO())
                    self.assertEqual(code, notify.EXIT_CODES["lounge_unresponsive"])
                    expected_id = launcher.diagnostic_id((server.nonce, server.pid, server.created, server.image))
                    title, body = notify.COMMAND["lounge_unresponsive"]
                    if console:
                        text = notifier.stderr.getvalue()
                        self.assertEqual(text, f"lounge_unresponsive: {title}\n{body}\n진단 식별자 {expected_id}\n")
                        self.assertEqual([l for l in text.splitlines() if l.startswith("진단 식별자 ")],
                                         [f"진단 식별자 {expected_id}"])
                        self.assertEqual(box.calls, [])
                    else:
                        self.assertEqual(box.calls, [(title, body, notify.MB_OK)])
                        self.assertNotIn(expected_id, json.dumps(box.calls, ensure_ascii=False))
                    self.assertEqual(rig.counts(), zero(rig))
                    self.assertEqual(rig.snapshot_bytes(), before)
                    self.assertTrue(rig.lounge().launch_lock is None)

    def test_l26_other_diagnoses_map_to_d_rows(self):
        def ready(rig):
            rig.server()

        def free(rig):
            pass

        def start_then_ready(rig):
            server = rig.server(state="starting")
            rig.clock.at(10.0, lambda: server.set(state="ready"))

        def start_timeout(rig):
            rig.server(state="starting")

        def stop_released(rig):
            server = rig.server(state="stopping", stopping_ago=0.0, release_after=None)
            rig.clock.at(5.0, server.release)

        def stop_timeout(rig):
            rig.server(state="stopping", stopping_ago=0.0, release_after=None)

        def damaged(rig):
            rig.hold_server_lock_without_record()
            rig.paths.instance.write_bytes(b"{")

        def record_wait_released(rig):
            lock = rig.hold_server_lock_without_record()
            rig.clock.at(5.0, lock.close)

        def launch_busy(rig):
            rig.hold_launch()

        def unusable(rig):
            rig.home_unusable()

        cases = {"d": (ready, "lounge_recovery_skipped"), "e": (free, "lounge_not_running"),
                 "f": (start_then_ready, "lounge_recovery_skipped"), "g": (start_timeout, "lounge_starting"),
                 "h": (stop_released, "lounge_not_running"), "i": (stop_timeout, "lounge_stopping"),
                 "j": (damaged, "lounge_owner_unverified"), "k": (record_wait_released, "lounge_not_running"),
                 "l": (launch_busy, "lounge_launch_busy"), "m": (unusable, "lounge_unavailable")}
        for case, (setup, code) in cases.items():
            for console in (True, False):
                with self.subTest(case=case, console=console):
                    rig = Rig(self)
                    setup(rig)
                    home_bytes = rig.home.read_bytes() if rig.home.is_file() else None
                    before = rig.snapshot_bytes() if home_bytes is None else None
                    box = StubBox()
                    notifier = rig.notifier(box, console=console)
                    lounge = rig.lounge()
                    launcher.run_command(lounge, notifier, "recover", console=console, stdout=io.StringIO())
                    shown = notifier.history[0]
                    self.assertEqual((shown.notice.code, shown.notice.stage), (code, "command"))
                    self.assertEqual(rig.counts(), zero(rig))
                    self.assertIsNone(lounge.launch_lock)
                    if console:
                        self.assertNotIn("진단 식별자", notifier.stderr.getvalue())
                    if home_bytes is not None:
                        self.assertEqual(rig.home.read_bytes(), home_bytes)
                    elif case not in ("f", "h", "k"):  # in f/h/k the fake server itself changes the record
                        after = rig.snapshot_bytes()
                        self.assertEqual(after["instance.json"], before["instance.json"])
                        self.assertEqual(after["lounge.sqlite3"], before["lounge.sqlite3"])
                    if case != "l":
                        probe = ByteLock(rig.paths.launch_lock) if rig.paths.dir.is_dir() else None
                        if probe is not None:
                            self.assertTrue(probe.try_acquire())
                            probe.close()

    def test_l26_confirm_after_console_diagnosis(self):
        # (b) the console identifier confirms the same target: ownership checks, then C06.
        rig = Rig(self)
        server = rig.server(responsive=False, accept_shutdown=False)
        diagnosis = rig.lounge().diagnose()
        self.assertEqual(diagnosis.code, "lounge_unresponsive")
        notifier = rig.notifier(StubBox(), console=True)
        out = io.StringIO()
        code = launcher.run_command(rig.lounge(), notifier, "recover_confirm", console=True, stdout=out,
                                    confirm_id=diagnosis.diag_id)
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), "opened\n")
        self.assertEqual(rig.processes.opens, [server.pid])
        self.assertEqual(rig.starter.starts, 1)
        self.assertNotIn("진단 식별자", notifier.stderr.getvalue())
        # (c) an old identifier while a new server is starting: C02, recovery skipped, nothing stopped.
        for console in (True, False):
            with self.subTest(console=console):
                rig = Rig(self)
                old = rig.server(responsive=False)
                old_id = rig.lounge().diagnose().diag_id
                old.release()
                rig.server(state="starting")
                box = StubBox()
                notifier = rig.notifier(box, console=console)
                code = launcher.run_command(rig.lounge(), notifier, "recover_confirm", console=console,
                                            stdout=io.StringIO(), confirm_id=old_id)
                self.assertEqual(code, notify.EXIT_CODES["lounge_recovery_skipped"])
                self.assertEqual((rig.client.calls["shutdown"], len(rig.processes.opens), rig.starter.starts), (0, 0, 0))
                self.assertEqual(notifier.history[0].notice.code, "lounge_recovery_skipped")
                text = notifier.stderr.getvalue() if console else json.dumps(box.calls, ensure_ascii=False)
                self.assertNotIn("진단 식별자", text)

    def _consent_then(self, change, *, browser_ok=True, behaviours=None):
        rig = Rig(self)
        server = rig.server(responsive=False)
        if behaviours:
            rig.starter.behaviours = list(behaviours)
        rig.browser.results = [browser_ok]
        box = StubBox(returns={0: notify.IDYES}, during={0: lambda: change(rig, server)})
        launcher.run_icon(rig.lounge(), rig.notifier(box))
        return rig, box

    def test_l27_other_results_after_recovery_consent(self):
        def released_ready(rig, server):
            server.release()
            rig.server()

        def released(rig, server):
            server.release()

        def busy(rig, server):
            rig.hold_launch()

        def replaced_starting(rig, server):
            server.release()
            rig.server(state="starting")

        def unusable(rig, server):
            server.release()
            shutil.rmtree(rig.home)
            rig.home_unusable()

        cases = {
            "a": (released_ready, {}, None, (0, 0)),
            "b": (released, {"behaviours": ["exit"]}, "lounge_unavailable", (1, 0)),
            "c": (released, {"behaviours": ["starting"]}, "lounge_starting", (1, 0)),
            "d": (busy, {}, "lounge_launch_busy", (0, 0)),
            "e": (replaced_starting, {}, "lounge_recovery_skipped", (0, 0)),
            "f": (unusable, {}, "lounge_unavailable", (0, 0)),
            "g": (lambda rig, server: None, {"browser_ok": False}, "lounge_browser_failed", (1, 1)),
        }
        for case, (change, options, final, (starts, shutdowns)) in cases.items():
            with self.subTest(case=case):
                rig, box = self._consent_then(change, **options)
                finals = [c for c in box.calls[1:]]
                self.assertLessEqual(len(finals), 1)
                if final is None:
                    self.assertEqual(finals, [])
                else:
                    title, body = notify.RESULT[final]
                    self.assertEqual(finals[0][0], title)
                    self.assertEqual(finals[0][2], notify.MB_OK)
                self.assertEqual(rig.starter.starts, starts)
                self.assertEqual(rig.client.calls["shutdown"], shutdowns)
                self.assertNotIn(notify.RESULT["lounge_unresponsive"][1], [c[1] for c in finals])
                if case == "d":
                    self.assertEqual(len(rig.processes.terminated), 0)
                if case == "g":
                    # The old server was ended through steps 4–6 before the replacement opened once.
                    self.assertEqual(len(rig.browser.urls), 1)
                    self.assertEqual(len(rig.processes.terminated), 1)

    def test_l27h_replacement_ready_but_silent_is_recovery_failed(self):
        for history in ("a_free", "b_shutdown"):
            for channel in ("icon", "console", "windowless"):
                with self.subTest(history=history, channel=channel):
                    rig = Rig(self)
                    # (a) the lock is already empty when consent re-acquires launch.lock;
                    # (b) the old server answers no hello but accepts the nonce-bound shutdown.
                    server = rig.server(hello_silent=True, accept_shutdown=history == "b_shutdown")
                    snapshot = launcher.parse_record(rig.paths.instance.read_bytes()).snapshot
                    rig.starter.behaviours = ["deaf"]
                    box = StubBox(returns={0: notify.IDYES})
                    if history == "a_free":
                        box.during = {0: server.release}
                    if channel == "icon":
                        notifier = rig.notifier(box)
                        launcher.run_icon(rig.lounge(), notifier)
                        stages = [(h.notice.code, h.notice.stage) for h in notifier.history]
                        self.assertEqual(stages, [("lounge_unresponsive", "first"), ("lounge_recovery_failed", "final")])
                        self.assertEqual(box.calls[1], (notify.RESULT["lounge_recovery_failed"][0],
                                                        notify.RESULT["lounge_recovery_failed"][1], notify.MB_OK))
                    else:
                        if history == "a_free":
                            server.release()
                        console = channel == "console"
                        notifier = rig.notifier(box, console=console)
                        launcher.run_command(rig.lounge(), notifier, "recover_confirm", console=console,
                                             stdout=io.StringIO(), confirm_id=launcher.diagnostic_id(snapshot))
                        self.assertEqual([(h.notice.code, h.notice.stage) for h in notifier.history],
                                         [("lounge_recovery_failed", "command")])
                        title, body = notify.COMMAND["lounge_recovery_failed"]
                        if console:
                            self.assertEqual(notifier.stderr.getvalue(), f"lounge_recovery_failed: {title}\n{body}\n")
                        else:
                            self.assertEqual(box.calls, [(title, body, notify.MB_OK)])
                    replacement = rig.servers[-1]
                    self.assertIsNot(replacement, server)
                    self.assertEqual(rig.starter.starts, 1)
                    self.assertEqual(rig.client.calls["hello"] - (3 if channel == "icon" else 0)
                                     - (3 if history == "b_shutdown" else 0), 3)
                    self.assertEqual((rig.client.calls["launch_token"], rig.browser.urls), (0, []))
                    self.assertNotIn(replacement.nonce, rig.client.shutdown_nonces)
                    self.assertNotIn(replacement.pid, rig.processes.opens)
                    self.assertEqual(rig.processes.terminated, [])
                    self.assertEqual(rig.client.calls["shutdown"], 0 if history == "a_free" else 1)

    def test_l28_stop_and_restart_result_table(self):
        def none(rig):
            pass

        def ready(rig):
            rig.server()

        def start_then_ready(rig):
            server = rig.server(state="starting")
            rig.clock.at(10.0, lambda: server.set(state="ready"))

        def start_stuck(rig):
            rig.server(state="starting")

        def stop20(rig):
            rig.server(state="stopping", stopping_ago=20.0, release_after=None)

        def stop70(rig):
            rig.server(state="stopping", stopping_ago=70.0, release_after=None)

        def deaf(rig):
            rig.server(responsive=False)

        def start150(rig):
            rig.server(state="starting", started_ago=150.0)

        def damaged(rig):
            rig.hold_server_lock_without_record()
            rig.paths.instance.write_bytes(b"[]")

        def busy(rig):
            rig.hold_launch()

        def unusable(rig):
            rig.home_unusable()

        table = {"none": (none, "lounge_not_running", 0), "ready": (ready, "lounge_stopped", 1),
                 "starting_ready": (start_then_ready, "lounge_stopped", 1),
                 "starting_stuck": (start_stuck, "lounge_starting", 0), "stopping20": (stop20, "lounge_stop_timeout", 0),
                 "stopping70": (stop70, "lounge_unresponsive", 0), "deaf": (deaf, "lounge_unresponsive", 0),
                 "starting150": (start150, "lounge_unresponsive", 0), "damaged": (damaged, "lounge_owner_unverified", 0),
                 "busy": (busy, "lounge_launch_busy", 0), "unusable": (unusable, "lounge_unavailable", 0)}
        for name, (setup, code, requests) in table.items():
            with self.subTest(state=name, call="stop"):
                rig = Rig(self)
                setup(rig)
                result = rig.lounge().stop()
                self.assertEqual(result.code, code)
                self.assertEqual(rig.client.calls["shutdown"], requests)
                self.assertEqual((len(rig.processes.opens), len(rig.processes.terminated)), (0, 0))
            with self.subTest(state=name, call="restart"):
                rig = Rig(self)
                setup(rig)
                result = rig.lounge().restart()
                self.assertEqual(rig.client.calls["shutdown"], requests)
                self.assertEqual(len(rig.processes.terminated), 0)
                if code in ("lounge_stopped", "lounge_not_running"):
                    self.assertEqual(result.code, "opened")
                    self.assertLessEqual(rig.starter.starts, 1)
                else:
                    self.assertEqual(result.code, code)
                    self.assertEqual(rig.starter.starts, 0)
        with self.subTest(state="opened_between"):
            rig = Rig(self)
            lounge = rig.lounge()
            original = lounge.admission

            def other_launcher_first():
                rig.server()
                return original()
            lounge.admission = other_launcher_first
            result = lounge.restart()
            self.assertEqual(result.code, "opened")
            self.assertEqual(rig.starter.starts, 0)

    def test_l28b_replacement_still_starting_after_restart(self):
        for console in (True, False):
            with self.subTest(console=console):
                rig = Rig(self)
                rig.server()
                rig.starter.behaviours = ["starting"]
                box = StubBox()
                notifier = rig.notifier(box, console=console)
                out = io.StringIO()
                code = launcher.run_command(rig.lounge(), notifier, "restart", console=console, stdout=out)
                self.assertEqual(code, notify.EXIT_CODES["lounge_starting"])
                self.assertEqual((rig.client.calls["shutdown"], rig.starter.starts), (1, 1))
                self.assertEqual((rig.client.calls["launch_token"], len(rig.browser.urls)), (0, 0))
                self.assertEqual(out.getvalue(), "")
                self.assertEqual(len(notifier.history), 1)
                title, body = notify.COMMAND["lounge_starting"]
                if console:
                    self.assertEqual(notifier.stderr.getvalue(), f"lounge_starting: {title}\n{body}\n")
                else:
                    self.assertEqual(box.calls, [(title, body, notify.MB_OK)])


# --------------------------------------------------------------------------------------------
# Real processes (test-owned only)
# --------------------------------------------------------------------------------------------
def _env(home: Path, **extra) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("BATON_")}
    env.update({"PYTHONPATH": str(SRC), "PYTHONDONTWRITEBYTECODE": "1", "BATON_HOME": str(home)})
    env.update(extra)
    return env


def _wait(predicate, timeout=20.0, step=0.05):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return predicate()


def _record(paths: LoungePaths):
    return launcher.read_record(paths)


def _ready(paths: LoungePaths):
    record = _record(paths)
    return record if record is not None and record.state == "ready" and not launcher.server_lock_free(paths) else None


def terminate_verified(pid: int, created: int, image: str, processes=None) -> bool:
    """Test cleanup: end a process only through a handle whose creation time and image still
    equal the recorded identity (never by PID alone; a reused PID is left alone)."""
    wait_for_exit = processes is None
    processes = processes or launcher.WindowsProcesses()
    try:
        handle = processes.open(pid)
    except OwnerUnverified as exc:
        if wait_for_exit and str(exc) != "not_found":
            raise
        return False
    try:
        if wait_for_exit:
            import _winapi
            if _winapi.WaitForSingleObject(handle.value, 0) == _winapi.WAIT_OBJECT_0:
                return False
        try:
            same = handle.created() == created and os.path.normcase(handle.image()) == os.path.normcase(image)
        except OwnerUnverified:
            # Image lookup can fail during normal interpreter exit before the
            # process handle is signalled. Wait on that same handle, never a PID.
            if wait_for_exit and _winapi.WaitForSingleObject(handle.value, 2000) != _winapi.WAIT_OBJECT_0:
                raise
            return False
        if not same:
            return False
        ended = handle.terminate()
        if wait_for_exit and _winapi.WaitForSingleObject(handle.value, 20000) != _winapi.WAIT_OBJECT_0:
            raise TimeoutError("fixture process did not exit")
        return ended
    finally:
        handle.close()


def register_fixture_process(path, identity):
    """Called by the fixture interpreter before any launcher/server/sentinel code."""
    from contextlib import closing
    try:
        with closing(sqlite3.connect(Path(path).as_uri() + "?mode=rw", uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT accepting FROM gate").fetchone()[0]:
                return False
            db.execute("INSERT OR IGNORE INTO owned VALUES(?,?,?)", identity)
            return True
    except sqlite3.Error:
        return False


class FixtureProcesses:
    """Seal registration and snapshot fixture-owned identities in the same transaction."""
    def __init__(self, directory):
        self.path = directory / "processes.sqlite"
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("CREATE TABLE gate(accepting); INSERT INTO gate VALUES(1); "
                             "CREATE TABLE owned(pid, image, created, PRIMARY KEY(pid, created));")

    def contains(self, pid, image, created):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT 1 FROM owned WHERE pid=? AND image=? AND created=?",
                              (pid, image, created)).fetchone() is not None

    def close(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE gate SET accepting=0")
            owned = db.execute("SELECT pid, created, image FROM owned").fetchall()
        with ExitStack() as cleanup:
            for pid, created, image in owned:
                cleanup.callback(terminate_verified, pid, created, image)


def reap_owned(process):
    if process.poll() is None:
        process.kill()
    process.wait(timeout=20)
    for stream in (process.stdout, process.stderr):
        if stream:
            stream.close()


# Test-owned instrumentation (never shipped).  With the approved production mode
# BATON_LOUNGE_BROWSER=none the launcher opens nothing; this observer records, per launcher,
# the URL prefix and an 8-hex SHA-256 prefix of the token (never the token) for freshness.
OBSERVER_MODULE = textwrap.dedent('''
    import hashlib, json, os, sqlite3, sys
    from pathlib import Path

    def claim():
        ledger = os.environ.get("BATON_TEST_PROCESS_LEDGER")
        if ledger:
            try:
                from baton.lounge_launcher import self_identity
                if register_fixture_process(ledger, self_identity()):
                    return
            except Exception:
                pass
            os._exit(91)  # retired fixture, including a shortcut that started after teardown

    def observe():
        folder = os.environ.get("BATON_TEST_OBSERVE")
        if folder:
            argv = getattr(sys, "orig_argv", [])
            role = "serve" if "--serve" in argv else ("launcher" if "lounge" in argv else "other")
            with open(os.path.join(folder, "%d.json" % os.getpid()), "w", encoding="utf-8") as stream:
                json.dump({"pid": os.getpid(), "role": role, "prefix": sys.prefix}, stream)

    def install_browser_log():
        target = os.environ.get("BATON_TEST_BROWSER_LOG")
        if not target:
            return
        from baton import lounge_launcher
        original = lounge_launcher.Browser.__call__
        if getattr(original, "_test_observed", False):
            return  # a .pth may run more than once per process; observe each call once

        def observed(self, url):
            prefix, _, token = url.partition("?launch=")
            with open(target, "a", encoding="utf-8") as stream:
                stream.write(json.dumps({"pid": os.getpid(), "url_prefix": prefix + "?launch=",
                                         "token_chars": len(token),
                                         "token_sha256_8": hashlib.sha256(token.encode()).hexdigest()[:8],
                                         "mode": self.env.get("BATON_LOUNGE_BROWSER", "")}) + "\\n")
            return original(self, url)
        observed._test_observed = True
        lounge_launcher.Browser.__call__ = observed
''')
OBSERVER_MODULE += "\n" + inspect.getsource(register_fixture_process)
LAUNCHER_WRAPPER = ("import sys, baton_test_observer\n"
                    "baton_test_observer.install_browser_log()\n"
                    "from baton.__main__ import main\n"
                    "raise SystemExit(main(['lounge', *sys.argv[1:]]))\n")


def startup_diagnostics(paths: LoungePaths, codes) -> dict:
    """Bounded, secret-free failure evidence: exit codes, fixed startup code, log codes, state."""
    try:
        error = json.loads(paths.startup_error.read_text(encoding="utf-8")).get("code")
    except (OSError, ValueError, AttributeError):
        error = None
    try:
        log = [(e.get("call"), e.get("code"), e.get("stage"))
               for e in map(json.loads, paths.log.read_text(encoding="utf-8").splitlines())][-6:]
    except (OSError, ValueError):
        log = None
    record = launcher.read_record(paths)
    return {"launcher_exit": list(codes)[-6:], "startup_error": error if error in (
        "lock_failed", "record_failed", "registry_failed", "bind_failed") else (None if error is None else "other"),
            "log": log, "record_state": record.state if record else None,
            "server_lock_free": launcher.server_lock_free(paths)}


def _sentinel(tmp: Path) -> subprocess.Popen:
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0
    return subprocess.Popen([BASE_PYTHON, "-c", "import time; time.sleep(120)"], creationflags=flags,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cleanup_fixture_directory(directory, timeout=5.0):
    """Windows can briefly retain file handles after the owning job has terminated."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            directory.cleanup()
            return
        except PermissionError as exc:
            if getattr(exc, "winerror", None) != 32 or time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


class FixtureJob:
    """Own even Windows redirectors and grandchildren that have not executed Python yet.

    Suspend at CreateProcess (before the initial thread runs), enroll by handle, then
    resume. Descendants inherit this unnamed, non-breakaway job. The fixture's
    normal Popen arguments, interpreter and detached launch paths still run.
    """
    def __init__(self, case):
        import ctypes
        from ctypes import wintypes
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        for name, result, args in (
            ("CreateJobObjectW", wintypes.HANDLE, [ctypes.c_void_p, wintypes.LPCWSTR]),
            ("AssignProcessToJobObject", wintypes.BOOL, [wintypes.HANDLE, wintypes.HANDLE]),
            ("IsProcessInJob", wintypes.BOOL, [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]),
            ("ResumeThread", wintypes.DWORD, [wintypes.HANDLE]),
            ("TerminateJobObject", wintypes.BOOL, [wintypes.HANDLE, wintypes.UINT]),
            ("QueryInformationJobObject", wintypes.BOOL, [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                         wintypes.DWORD, ctypes.c_void_p]),
        ):
            function = getattr(self.kernel, name)
            function.restype, function.argtypes = result, args
        self.handle = self.kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        case.addCleanup(self.close)

    def assign(self, process):
        import ctypes
        if not self.kernel.AssignProcessToJobObject(self.handle, process):
            raise ctypes.WinError(ctypes.get_last_error())

    def contains(self, process_handle):
        import ctypes
        from ctypes import wintypes
        member = wintypes.BOOL()
        if not self.kernel.IsProcessInJob(process_handle, self.handle, ctypes.byref(member)):
            raise ctypes.WinError(ctypes.get_last_error())
        return bool(member.value)

    def resume(self, thread):
        import ctypes
        if self.kernel.ResumeThread(thread) == 0xffffffff:
            raise ctypes.WinError(ctypes.get_last_error())

    @contextmanager
    def capture(self):
        import _winapi
        create = _winapi.CreateProcess
        owner = threading.get_ident()
        def create_owned(app, command, process_attrs, thread_attrs, inherit, flags, env, cwd, startup):
            if threading.get_ident() != owner:
                return create(app, command, process_attrs, thread_attrs, inherit, flags, env, cwd, startup)
            handles = create(app, command, process_attrs, thread_attrs, inherit, flags | 4, env, cwd, startup)
            process, thread = handles[:2]
            try:
                self.assign(process)
                self.resume(thread)
            except BaseException:
                try:
                    _winapi.TerminateProcess(process, 1)
                    if _winapi.WaitForSingleObject(process, 20000) != _winapi.WAIT_OBJECT_0:
                        raise TimeoutError("suspended fixture interpreter did not exit")
                finally:
                    _winapi.CloseHandle(thread)
                    _winapi.CloseHandle(process)
                raise
            return handles
        with mock.patch.object(_winapi, "CreateProcess", create_owned):
            yield

    def close(self):
        import _winapi
        import ctypes
        if self.handle is None:
            return
        try:
            if not self.kernel.TerminateJobObject(self.handle, 1):
                raise ctypes.WinError(ctypes.get_last_error())
            if _winapi.WaitForSingleObject(self.handle, 20000) != _winapi.WAIT_OBJECT_0:
                raise TimeoutError("terminated fixture job was not signalled")
            # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION, four LARGE_INTEGERs then
            # TotalPageFaultCount, TotalProcesses, ActiveProcesses, TotalTerminatedProcesses.
            class Accounting(ctypes.Structure):
                _fields_ = [("times", ctypes.c_int64 * 4), ("faults", ctypes.c_uint32),
                            ("total", ctypes.c_uint32), ("active", ctypes.c_uint32), ("ended", ctypes.c_uint32)]
            info = Accounting()
            def empty():
                if not self.kernel.QueryInformationJobObject(self.handle, 1, ctypes.byref(info), ctypes.sizeof(info), None):
                    raise ctypes.WinError(ctypes.get_last_error())
                return info.active == 0
            if not _wait(empty, timeout=20):
                raise TimeoutError("fixture job still has active processes")
        finally:
            _winapi.CloseHandle(self.handle)
            self.handle = None


class RealProcessCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="lounge-real-")
        self.addCleanup(cleanup_fixture_directory, directory)
        self.tmp = Path(directory.name)
        self.home = self.tmp / "홈 폴더"
        self.paths = LoungePaths(self.home)
        self.browser_file = self.tmp / "browser.jsonl"
        self.notify_file = self.tmp / "notify.jsonl"
        self.tools = self.tmp / "시험 도구"
        self.tools.mkdir()
        (self.tools / "baton_test_observer.py").write_text(OBSERVER_MODULE, encoding="utf-8")
        (self.tools / "run_lounge.py").write_text(LAUNCHER_WRAPPER, encoding="utf-8")
        self.job = FixtureJob(self)
        self.enterContext(self.job.capture())
        self.env = _env(self.home, PYTHONPATH=os.pathsep.join((str(self.tools), str(SRC))),
                        BATON_LOUNGE_BROWSER="none", BATON_TEST_BROWSER_LOG=str(self.browser_file),
                        BATON_LOUNGE_NOTIFY=f"file:{self.notify_file}")
        self.codes: list[int] = []

    def launcher_process(self, *args) -> subprocess.Popen:
        """The real ``baton lounge`` entry (``baton.__main__.main``) behind test-owned observation."""
        process = subprocess.Popen([BASE_PYTHON, str(self.tools / "run_lounge.py"), *args], env=self.env,
                                cwd=str(self.tmp), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        self.addCleanup(reap_owned, process)
        return process

    def run_launcher(self, *args, timeout=60) -> int:
        process = self.launcher_process(*args)
        process.communicate(timeout=timeout)
        self.codes.append(process.returncode)
        return process.returncode

    def evidence(self) -> str:
        return json.dumps(startup_diagnostics(self.paths, self.codes), ensure_ascii=True)

    def browser_lines(self):
        if not self.browser_file.exists():
            return []
        return [json.loads(line) for line in self.browser_file.read_text(encoding="utf-8").splitlines()]

    def notices(self):
        if not self.notify_file.exists():
            return []
        return [json.loads(line) for line in self.notify_file.read_text(encoding="utf-8").splitlines()]

class LauncherProcessTests(RealProcessCase):
    def test_one_shot_main_releases_live_child_without_resource_warning(self):
        self.env["PYTHONWARNINGS"] = "always::ResourceWarning"
        process = self.launcher_process()
        _, errors = process.communicate(timeout=45)
        self.assertEqual(process.returncode, 0)
        self.assertIsNotNone(_ready(self.paths))
        self.assertNotIn(b"ResourceWarning", errors)
        self.assertEqual(self.run_launcher("stop"), 0)

    def test_l1_second_launcher_reuses_server_with_new_token(self):
        self.assertEqual(self.run_launcher(), 0, self.evidence())
        first = _ready(self.paths)
        self.assertIsNotNone(first, self.evidence())
        with closing(launcher.WindowsProcesses().open(first.server_pid)) as handle:
            self.assertEqual((handle.created(), handle.image()), (first.server_created, first.server_image))
            self.assertTrue(self.job.contains(handle.value))
        self.assertEqual(self.run_launcher(), 0, self.evidence())
        second = _ready(self.paths)
        self.assertEqual(second.nonce, first.nonce)
        lines = self.browser_lines()
        self.assertEqual(len(lines), 2)
        self.assertEqual({l["mode"] for l in lines}, {"none"})
        self.assertEqual(lines[0]["url_prefix"], lines[1]["url_prefix"])
        self.assertEqual(lines[0]["url_prefix"], f"http://127.0.0.1:{first.port}/?launch=")
        self.assertNotEqual(lines[0]["token_sha256_8"], lines[1]["token_sha256_8"])
        log = [json.loads(l) for l in self.paths.log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["launcher_child_pid"] is not None for e in log], [True, False])
        self.assertEqual(self.notices(), [])

    def test_l2_killed_server_is_replaced_without_manual_cleanup(self):
        server = subprocess.Popen([BASE_PYTHON, "-m", "baton", "lounge", "--serve"], env=self.env,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(reap_owned, server)
        self.assertTrue(_wait(lambda: _ready(self.paths) is not None))
        old = _ready(self.paths)
        self.assertEqual(old.server_pid, server.pid)
        server.kill()
        server.wait(timeout=20)
        self.assertTrue(_wait(lambda: launcher.server_lock_free(self.paths)))
        self.assertEqual(self.run_launcher(), 0)
        new = _ready(self.paths)
        self.assertIsNotNone(new)
        self.assertNotEqual(new.nonce, old.nonce)
        self.assertNotEqual(new.server_pid, old.server_pid)

    def test_l3_concurrent_launchers_bind_exactly_one_server(self):
        first, second = self.launcher_process(), self.launcher_process()
        first.communicate(timeout=60)
        second.communicate(timeout=60)
        self.codes += [first.returncode, second.returncode]
        self.assertEqual((first.returncode, second.returncode), (0, 0), self.evidence())
        record = _ready(self.paths)
        lines = self.browser_lines()
        self.assertEqual(len(lines), 2)
        self.assertEqual({l["url_prefix"] for l in lines}, {f"http://127.0.0.1:{record.port}/?launch="})
        log = [json.loads(l) for l in self.paths.log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(sum(e["launcher_child_pid"] is not None for e in log), 1)

    def test_l6_killed_launcher_holding_launch_lock_does_not_block(self):
        self.paths.dir.mkdir(parents=True)
        launcher.secure_dir(self.paths.dir)
        held = ByteLock(self.paths.server_lock)
        self.addCleanup(held.close)
        self.assertTrue(held.try_acquire())
        self.paths.instance.write_text(json.dumps({
            "server_pid": os.getpid(), "server_image": sys.executable, "server_created": 1, "port": None,
            "nonce": "n", "launch_key": "k", "state": "starting", "started_at": time.time(), "stopping_since": None}),
            encoding="utf-8")
        stuck = self.launcher_process()
        probe = ByteLock(self.paths.launch_lock)
        self.addCleanup(probe.close)
        self.assertTrue(_wait(lambda: not probe.try_acquire() or (probe.release() and False), 20))
        probe.close()
        stuck.kill()
        stuck.communicate(timeout=20)
        held.close()
        self.paths.instance.unlink()
        started = time.monotonic()
        self.assertEqual(self.run_launcher(), 0)
        self.assertLess(time.monotonic() - started, 30)
        self.assertIsNotNone(_ready(self.paths))

    def test_l7_losing_server_exits_without_binding_or_writing(self):
        winner = subprocess.Popen([BASE_PYTHON, "-m", "baton", "lounge", "--serve"], env=self.env,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(reap_owned, winner)
        self.assertTrue(_wait(lambda: _ready(self.paths) is not None))
        before = self.paths.instance.read_bytes()
        loser = subprocess.run([BASE_PYTHON, "-m", "baton", "lounge", "--serve"], env=self.env, capture_output=True,
                               timeout=60)
        self.assertEqual(loser.returncode, notify.EXIT_CODES["lounge_already_running"])
        self.assertEqual(self.paths.instance.read_bytes(), before)
        self.assertFalse(self.paths.startup_error.exists())

    def test_l9_cli_stop_keeps_project_tasks_and_is_idempotent(self):
        self.assertEqual(self.run_launcher(), 0)
        sentinel = _sentinel(self.tmp)
        self.addCleanup(reap_owned, sentinel)
        processes = FakeProcesses()
        lounge = Lounge(self.home, processes=processes, env=self.env)
        started = time.monotonic()
        self.assertEqual(lounge.stop().code, "lounge_stopped")
        self.assertLess(time.monotonic() - started, 15)
        self.assertTrue(launcher.server_lock_free(self.paths))
        self.assertFalse(self.paths.instance.exists())
        self.assertIsNone(sentinel.poll())
        self.assertEqual((processes.opens, processes.terminated), ([], []))
        before = {p.name: p.read_bytes() for p in self.paths.dir.iterdir() if p.is_file()}
        self.assertEqual(Lounge(self.home, processes=processes, env=self.env).stop().code, "lounge_not_running")
        after = {p.name: p.read_bytes() for p in self.paths.dir.iterdir() if p.is_file()}
        self.assertEqual(after, before)

    def test_l12_unresponsive_recovery_terminates_only_the_verified_server(self):
        script = self.tmp / "hung.py"
        script.write_text(textwrap.dedent("""
            import json, os, socket, subprocess, sys, time
            from pathlib import Path
            from baton.lounge_launcher import ByteLock, LoungePaths, secure_dir, self_identity
            paths = LoungePaths(Path(sys.argv[1]))
            paths.dir.mkdir(parents=True, exist_ok=True)
            secure_dir(paths.dir)
            lock = ByteLock(paths.server_lock)
            assert lock.try_acquire()
            listener = socket.socket(); listener.bind(("127.0.0.1", 0)); listener.listen(16)
            child_script = ("import json, os, sys, time; from pathlib import Path; "
                            "from baton.lounge_launcher import self_identity; "
                            "Path(sys.argv[1]+'.tmp').write_text(json.dumps(self_identity())); "
                            "os.replace(sys.argv[1]+'.tmp', sys.argv[1]); time.sleep(120)")
            child = subprocess.Popen([sys.executable, "-c", child_script, sys.argv[2]], creationflags=0x208)
            pid, image, created = self_identity()
            paths.instance.write_text(json.dumps({"server_pid": pid, "server_image": image, "server_created": created,
                "port": listener.getsockname()[1], "nonce": "hung-nonce", "launch_key": "k", "state": "ready",
                "started_at": time.time(), "stopping_since": None}))
            time.sleep(120)
        """), encoding="utf-8")
        child_file = self.tmp / "child.pid"
        hung = subprocess.Popen([BASE_PYTHON, str(script), str(self.home), str(child_file)], env=self.env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(reap_owned, hung)
        unrelated = _sentinel(self.tmp)
        self.addCleanup(reap_owned, unrelated)
        self.assertTrue(_wait(lambda: child_file.exists() and _record(self.paths) is not None))
        sentinel_pid, sentinel_image, sentinel_created = json.loads(child_file.read_text())
        # The hung interpreter and this redirected child inherit the same fixture job.
        sentinel_handle = launcher.WindowsProcesses().open(sentinel_pid)
        self.addCleanup(sentinel_handle.close)
        self.assertEqual((sentinel_handle.created(), sentinel_handle.image()), (sentinel_created, sentinel_image))
        self.assertTrue(self.job.contains(sentinel_handle.value))

        class Counting(launcher.HttpServerClient):
            shutdowns: list = []

            def shutdown(self, record, nonce, timeout):
                self.shutdowns.append(nonce)
                return super().shutdown(record, nonce, timeout)
        client = Counting()
        limits = Limits(hello_timeout=0.5, release_wait=5.0, launch_wait=5.0)
        browser_calls = []
        lounge = Lounge(self.home, limits=limits, client=client, browser=lambda url: browser_calls.append(url) or True,
                        env=self.env)
        box = StubBox(returns={0: notify.IDYES})
        code = launcher.run_icon(lounge, notify.Notifier(env={}, stderr=None, messagebox=box, mutex=OwnMutex()))
        self.assertEqual(code, 0)
        self.assertEqual(len(box.calls), 1)
        self.assertEqual(client.shutdowns, ["hung-nonce"])
        self.assertTrue(_wait(lambda: hung.poll() is not None, 10))
        import _winapi
        self.assertEqual(_winapi.WaitForSingleObject(sentinel_handle.value, 0), _winapi.WAIT_TIMEOUT)
        self.assertIsNone(unrelated.poll())
        new = _ready(self.paths)
        self.assertIsNotNone(new)
        self.assertNotEqual(new.nonce, "hung-nonce")
        self.assertEqual(lounge.effects.server_starts, 1)
        self.assertEqual(len(browser_calls), 1)


# --------------------------------------------------------------------------------------------
# Real Windows shortcut in a temporary user folder (K1–K7, I0–I4)
# --------------------------------------------------------------------------------------------
OBSERVER_PTH = "import baton_test_observer; baton_test_observer.claim(); baton_test_observer.observe(); baton_test_observer.install_browser_log()\n"


def _make_venv(path: Path, *, with_baton: bool = True) -> Path:
    subprocess.run([BASE_PYTHON, "-m", "venv", "--without-pip", str(path)], check=True, capture_output=True, timeout=120)
    site = path / "Lib" / "site-packages"
    if with_baton:
        (site / "baton_checkout_src.pth").write_text(str(SRC) + "\n", encoding="utf-8")
        (site / "baton_test_observer.py").write_text(OBSERVER_MODULE, encoding="utf-8")
        (site / "baton_observer.pth").write_text(OBSERVER_PTH, encoding="utf-8")
    return path


def _clean_env(home: Path, **extra) -> dict:
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("BATON_") and k.upper() not in {"PYTHONPATH", "VIRTUAL_ENV", "PYTHONHOME"}}
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "BATON_HOME": str(home)})
    env.update(extra)
    return env


def _observations(folder: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]


def _same_dir(a, b) -> bool:
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def _remove_when_closed(directory, seconds: float = 30.0) -> None:
    """Windows keeps a started pythonw.exe locked until its process has ended. One that stays is still an error."""
    until = time.monotonic() + seconds
    while True:
        try:
            return directory.cleanup()
        except PermissionError:
            if time.monotonic() > until:
                raise
        time.sleep(0.2)


class RemoveWhenClosedTests(unittest.TestCase):
    def test_a_late_process_is_waited_for_and_one_that_stays_is_an_error(self):
        late = mock.Mock(**{"cleanup.side_effect": [PermissionError(), PermissionError(), None]})
        _remove_when_closed(late)
        self.assertEqual(late.cleanup.call_count, 3)
        with self.assertRaises(PermissionError):
            _remove_when_closed(mock.Mock(**{"cleanup.side_effect": PermissionError()}), seconds=0.3)



class ShortcutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.TemporaryDirectory(prefix="lounge-user-")
        cls.addClassCleanup(_remove_when_closed, cls._dir)
        cls.tmp = Path(cls._dir.name)
        cls.user = cls.tmp / "임시 사용자"
        cls.desktop = cls.user / "바탕 화면"
        cls.desktop.mkdir(parents=True)
        cls.venv = _make_venv(cls.tmp / "전용 환경 폴더" / "라운지 venv")
        cls.created = launcher.make_shortcut(str(cls.desktop), python=str(cls.venv / "Scripts" / "python.exe"))
        cls.lnk = cls.desktop / launcher.LNK_NAME
        com = launcher.read_shortcut(cls.lnk)
        cls.k1 = {"lnk": str(cls.lnk.resolve()), "sha256": hashlib.sha256(cls.lnk.read_bytes()).hexdigest(),
                  "target": com["target"], "arguments": com["arguments"]}
        cls.i0 = cls._check_environment_inheritance()

    @classmethod
    def _check_environment_inheritance(cls) -> bool:
        check = cls.tmp / "확인용"
        check.mkdir()
        marker = cls.tmp / "환경 확인.txt"
        lnk = check / "환경 확인.lnk"
        script = "import os; open(os.environ['BATON_TEST_I0'], 'w').write('ok')"
        launcher._shell_link("write", lnk, cls.venv / "Scripts" / "pythonw.exe", arguments=f'-c "{script}"')
        fixture = FixtureProcesses(check)
        cls.addClassCleanup(fixture.close)
        with mock.patch.dict(os.environ, {"BATON_TEST_I0": str(marker), "BATON_TEST_PROCESS_LEDGER": str(fixture.path)}):
            os.startfile(str(lnk))
        return _wait(lambda: marker.exists(), 30)

    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="shortcut-owned-")
        self.addCleanup(directory.cleanup)
        self.fixture = FixtureProcesses(Path(directory.name))
        self.addCleanup(self.fixture.close)

    def _shortcut_env(self, home: Path, observe: Path, browser: Path, env_extra=None) -> dict:
        """Approved K2 mode ``BATON_LOUNGE_BROWSER=none``; a file notifier so that an unexpected
        failure is recorded instead of opening a modal dialog; test-owned browser observation."""
        env = _clean_env(home, BATON_TEST_PROCESS_LEDGER=str(self.fixture.path), BATON_TEST_OBSERVE=str(observe), BATON_LOUNGE_BROWSER="none",
                         BATON_TEST_BROWSER_LOG=str(browser), BATON_LOUNGE_NOTIFY=f"file:{home.parent / (home.name + ' notify.jsonl')}")
        env.update(env_extra or {})
        return env

    def _run_shortcut_target(self, env: dict):
        codes = []
        for _ in range(2):
            process = subprocess.Popen([self.k1["target"], *self.k1["arguments"].split()], env=env,
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.addCleanup(reap_owned, process)
            codes.append(process.wait(timeout=90))
            self.assertEqual(codes[-1], 0, json.dumps(startup_diagnostics(LoungePaths(Path(env["BATON_HOME"])), codes)))

    def test_k1_shortcut_targets_dedicated_pythonw_with_lounge_arguments(self):
        self.assertEqual(self.created["status"], "created")
        self.assertEqual(sorted(p.name for p in self.desktop.iterdir()), [launcher.LNK_NAME])
        self.assertTrue(_same_dir(self.k1["target"], self.venv / "Scripts" / "pythonw.exe"))
        self.assertTrue(os.path.isabs(self.k1["target"]))
        self.assertEqual(self.k1["arguments"], "-m baton lounge")

    def test_k2_k7_shortcut_target_runs_one_server_from_the_dedicated_venv(self):
        home, observe, browser = self.tmp / "k2 home", self.tmp / "k2 observe", self.tmp / "k2 browser.jsonl"
        observe.mkdir()
        env = self._shortcut_env(home, observe, browser)
        self._run_shortcut_target(env)
        paths = LoungePaths(home)
        record = _ready(paths)
        self.assertIsNotNone(record)
        self.assertTrue(self.fixture.contains(record.server_pid, record.server_image, record.server_created))
        lines = [json.loads(l) for l in browser.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(lines), 2)
        self.assertEqual({l["mode"] for l in lines}, {"none"})
        self.assertEqual({l["url_prefix"] for l in lines}, {f"http://127.0.0.1:{record.port}/?launch="})
        self.assertNotEqual(lines[0]["token_sha256_8"], lines[1]["token_sha256_8"])
        seen = _observations(observe)
        launchers = [o for o in seen if o["role"] == "launcher"]
        servers = [o for o in seen if o["role"] == "serve" and o["pid"] == record.server_pid]
        self.assertEqual(len(launchers), 2)
        self.assertEqual(len(servers), 1)
        for observation in launchers + servers:
            self.assertTrue(_same_dir(observation["prefix"], self.venv), observation)
        # K7: OS-reported image and creation time of server_pid match the record.
        raw = json.loads(paths.instance.read_text(encoding="utf-8"))
        self.assertNotIn("launcher_child_pid", raw)
        handle = launcher.WindowsProcesses().open(record.server_pid)
        try:
            self.assertEqual(handle.created(), record.server_created)
            self.assertEqual(os.path.normcase(handle.image()), os.path.normcase(record.server_image))
        finally:
            handle.close()
        log = [json.loads(l) for l in paths.log.read_text(encoding="utf-8").splitlines()]
        child = log[0]["launcher_child_pid"]
        self.assertIsInstance(child, int)
        evidence = os.environ.get("BATON_TEST_EVIDENCE")
        if evidence:
            Path(evidence).write_text(json.dumps({
                "k1": self.k1, "server_pid": record.server_pid, "server_image": record.server_image,
                "launcher_child_pid": child, "pids_equal": child == record.server_pid,
                "launcher_prefixes": [o["prefix"] for o in launchers], "server_prefix": servers[0]["prefix"]},
                ensure_ascii=False, indent=1), encoding="utf-8")

    def test_k3_active_competing_venv_does_not_change_the_interpreter(self):
        competitor = _make_venv(self.tmp / "경쟁 venv")
        home, observe, browser = self.tmp / "k3 home", self.tmp / "k3 observe", self.tmp / "k3 browser.jsonl"
        observe.mkdir()
        extra = {"PATH": str(competitor / "Scripts") + os.pathsep + os.environ.get("PATH", ""),
                 "VIRTUAL_ENV": str(competitor)}
        env = self._shortcut_env(home, observe, browser, extra)
        self._run_shortcut_target(env)
        record = _ready(LoungePaths(home))
        self.assertIsNotNone(record)
        self.assertTrue(self.fixture.contains(record.server_pid, record.server_image, record.server_created))
        lines = [json.loads(l) for l in browser.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(({l["url_prefix"] for l in lines}, len({l["token_sha256_8"] for l in lines})),
                         ({f"http://127.0.0.1:{record.port}/?launch="}, 2))
        seen = _observations(observe)
        required = [o for o in seen if o["role"] == "launcher"] + [o for o in seen if o["pid"] == record.server_pid]
        self.assertEqual(len(required), 3)
        for observation in seen:
            self.assertFalse(_same_dir(observation["prefix"], competitor), observation)
        for observation in required:
            self.assertTrue(_same_dir(observation["prefix"], self.venv), observation)

    def test_k4_existing_shortcut_is_preserved_unless_replaced(self):
        dest = self.tmp / "k4 폴더"
        dest.mkdir()
        lnk = dest / launcher.LNK_NAME
        launcher._shell_link("write", lnk, self.venv / "Scripts" / "python.exe")
        before = lnk.read_bytes()
        with self.assertRaises(launcher.ShortcutError) as raised:
            launcher.make_shortcut(str(dest), python=str(self.venv / "Scripts" / "python.exe"))
        self.assertEqual(raised.exception.code, "shortcut_exists")
        self.assertEqual(lnk.read_bytes(), before)
        replaced = launcher.make_shortcut(str(dest), python=str(self.venv / "Scripts" / "python.exe"), replace=True)
        self.assertEqual(replaced["status"], "replaced")
        after = lnk.read_bytes()
        again = launcher.make_shortcut(str(dest), python=str(self.venv / "Scripts" / "python.exe"))
        self.assertEqual(again["status"], "unchanged")
        self.assertEqual(lnk.read_bytes(), after)
        self.assertTrue(_same_dir(launcher.read_shortcut(lnk)["target"], self.venv / "Scripts" / "pythonw.exe"))

    def test_k5_interpreter_without_baton_creates_nothing(self):
        bare = _make_venv(self.tmp / "baton 없는 venv", with_baton=False)
        dest = self.tmp / "k5 폴더"
        dest.mkdir()
        result = subprocess.run([BASE_PYTHON, "-m", "baton", "lounge", "shortcut", "--dest", str(dest), "--python",
                                 str(bare / "Scripts" / "python.exe")], env=_env(self.tmp / "k5 home"),
                                capture_output=True, timeout=120)
        self.assertEqual(result.returncode, launcher.SHORTCUT_EXIT["python_without_baton"])
        self.assertEqual(result.stderr.decode().strip(), "python_without_baton")
        self.assertEqual(list(dest.iterdir()), [])

    def test_k6_print_launcher_outputs_the_same_target_without_writing(self):
        before = sorted(p.name for p in self.desktop.iterdir())
        result = subprocess.run([str(self.venv / "Scripts" / "python.exe"), "-m", "baton", "lounge", "--print-launcher"],
                                env=_clean_env(self.tmp / "k6 home", PYTHONIOENCODING="utf-8"), capture_output=True,
                                timeout=60)
        self.assertEqual(result.returncode, 0)
        printed = json.loads(result.stdout.decode("utf-8"))
        self.assertTrue(_same_dir(printed["target"], self.k1["target"]))
        self.assertEqual(printed["arguments"], self.k1["arguments"])
        self.assertEqual(sorted(p.name for p in self.desktop.iterdir()), before)
        self.assertFalse((self.tmp / "k6 home").exists())

    # --- I: open the .lnk itself -------------------------------------------------------
    def _open_lnk(self, home: Path, notify_file: Path, browser: Path | None = None):
        if not self.i0:
            self.fail("lnk_env_not_inherited")
        self.assertEqual(str(self.lnk.resolve()), self.k1["lnk"])
        self.assertEqual(hashlib.sha256(self.lnk.read_bytes()).hexdigest(), self.k1["sha256"])
        values = {"BATON_TEST_PROCESS_LEDGER": str(self.fixture.path), "BATON_HOME": str(home), "BATON_LOUNGE_NOTIFY": f"file:{notify_file}", "BATON_LOUNGE_BROWSER": "none",
                  "BATON_TEST_BROWSER_LOG": str(browser) if browser else ""}
        removed = {k: os.environ.pop(k) for k in ("PYTHONPATH",) if k in os.environ}
        try:
            with mock.patch.dict(os.environ, values):
                os.startfile(str(self.lnk))
        finally:
            os.environ.update(removed)

    def _single_notice(self, notify_file: Path, timeout: float):
        self.assertTrue(_wait(lambda: notify_file.exists() and notify_file.read_text(encoding="utf-8").strip(), timeout))
        time.sleep(1.0)
        return [json.loads(l) for l in notify_file.read_text(encoding="utf-8").splitlines()]

    def test_i0_shortcut_inherits_the_test_environment(self):
        self.assertTrue(self.i0, "lnk_env_not_inherited")

    def test_i1_real_shortcut_while_launch_lock_is_busy(self):
        home, notify_file = self.tmp / "i1 home", self.tmp / "i1 notify.jsonl"
        paths = LoungePaths(home)
        paths.dir.mkdir(parents=True)
        held = ByteLock(paths.launch_lock)
        self.addCleanup(held.close)
        self.assertTrue(held.try_acquire())
        try:
            self._open_lnk(home, notify_file)
            records = self._single_notice(notify_file, 40)
        finally:
            held.close()
        self.assertEqual(len(records), 1)
        record = records[0]
        title, body, buttons = notify.FIRST["lounge_launch_busy"]
        self.assertEqual({k: record[k] for k in ("call", "code", "stage", "path", "title", "body", "buttons", "returned",
                                                  "stderr_none")},
                         {"call": "launcher", "code": "lounge_launch_busy", "stage": "first", "path": "messagebox",
                          "title": title, "body": body, "buttons": notify.MB_RETRYCANCEL, "returned": notify.IDCANCEL,
                          "stderr_none": True})
        self.assertFalse(paths.server_lock.exists())
        self.assertFalse(paths.instance.exists())

    def test_i2_real_shortcut_while_server_is_starting(self):
        home, notify_file = self.tmp / "i2 home", self.tmp / "i2 notify.jsonl"
        paths = LoungePaths(home)
        paths.dir.mkdir(parents=True)
        launcher.secure_dir(paths.dir)
        held = ByteLock(paths.server_lock)
        self.addCleanup(held.close)
        self.assertTrue(held.try_acquire())
        paths.instance.write_text(json.dumps({
            "server_pid": os.getpid(), "server_image": sys.executable, "server_created": 1, "port": None,
            "nonce": "starting", "launch_key": "k", "state": "starting", "started_at": time.time(),
            "stopping_since": None}), encoding="utf-8")
        before = paths.instance.read_bytes()
        try:
            started = time.monotonic()
            self._open_lnk(home, notify_file)
            records = self._single_notice(notify_file, 60)
            elapsed = time.monotonic() - started
        finally:
            held.close()
        self.assertEqual([(r["code"], r["stage"], r["buttons"]) for r in records],
                         [("lounge_starting", "first", notify.MB_OK)])
        self.assertGreaterEqual(elapsed, 19.0)
        self.assertEqual(paths.instance.read_bytes(), before)
        log = [json.loads(l) for l in paths.log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["launcher_child_pid"] for e in log], [None])

    def test_i3_real_shortcut_with_unusable_data_home(self):
        home, notify_file = self.tmp / "i3 home file", self.tmp / "i3 notify.jsonl"
        home.write_bytes(b"file")
        self._open_lnk(home, notify_file)
        records = self._single_notice(notify_file, 40)
        self.assertEqual([(r["code"], r["stage"]) for r in records], [("lounge_unavailable", "first")])
        self.assertIn("`home_unusable`", records[0]["body"])
        self.assertEqual(home.read_bytes(), b"file")

    def test_i4_real_shortcut_opens_one_ready_server(self):
        home, notify_file, browser = self.tmp / "i4 home", self.tmp / "i4 notify.jsonl", self.tmp / "i4 browser.jsonl"
        self._open_lnk(home, notify_file, browser)
        self.assertTrue(_wait(lambda: browser.exists() and browser.read_text(encoding="utf-8").strip(), 60))
        record = _ready(LoungePaths(home))
        self.assertIsNotNone(record)
        self.assertTrue(self.fixture.contains(record.server_pid, record.server_image, record.server_created))
        lines = [json.loads(l) for l in browser.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([l["url_prefix"] for l in lines], [f"http://127.0.0.1:{record.port}/?launch="])
        self.assertFalse(notify_file.exists())



# --------------------------------------------------------------------------------------------
# TASK-LOUNGE-WEB-UNIT1-FIX-001: startup races (R2-1, R2-2) with explicit synchronization points
# --------------------------------------------------------------------------------------------
class ThreadChild:
    """The ``Popen``-like object for a real ``serve()`` running in a thread of this process."""

    def __init__(self):
        self.pid = os.getpid()
        self.code = None

    def poll(self):
        return self.code


class InProcessStarter:
    """Starter adapter: runs the real ``lounge_server.serve`` in a thread; stopped in cleanup."""

    def __init__(self, test, events):
        self.events = events
        self.threads: list[threading.Thread] = []
        self.httpds = []
        self.children: list[ThreadChild] = []
        test.addCleanup(self.stop)

    @property
    def started(self) -> bool:
        return bool(self.threads)

    def start(self, paths):
        from baton import lounge_server
        child = ThreadChild()

        def run():
            child.code = lounge_server.serve(paths.home, ready=self.httpds.append, grace=1.0)
            self.events.append(f"server.exit_{child.code}")
        thread = threading.Thread(target=run, daemon=True)
        self.threads.append(thread)
        self.children.append(child)
        self.events.append("launcher.spawn")
        thread.start()
        return child

    def stop(self):
        for httpd in self.httpds:
            httpd.begin_shutdown()
        for thread in self.threads:
            thread.join(20)


class StartupRaceTests(unittest.TestCase):
    """Both diagnosed first-launch overlaps, forced deterministically, each with a serialized
    control.  Every case must give one server, a successful first launch, and a second launch
    that reuses it with a fresh token.  Failure messages carry only stage codes and results."""

    def setUp(self):
        from baton import lounge_server
        self.server_module = lounge_server
        directory = tempfile.TemporaryDirectory(prefix="lounge-race-")
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name) / "경합 홈"
        self.paths = LoungePaths(self.home)
        self.events: list[str] = []
        self.gates = {name: threading.Event() for name in (
            "server_ready_to_attempt", "probe_holding", "server_denied", "probe_released",
            "ready_begin", "reader_holding", "replaced", "reader_closed", "server_acquired")}
        self.starter = InProcessStarter(self, self.events)
        self.urls: list[str] = []

    def wait(self, name):
        self.assertTrue(self.gates[name].wait(15), self.evidence(f"gate:{name}"))

    def evidence(self, stage="") -> str:
        return json.dumps({"stage": stage, "events": self.events[-24:],
                           "child": [c.code for c in self.starter.children]}, ensure_ascii=True)

    def lounge(self) -> Lounge:
        return Lounge(self.home, starter=self.starter, browser=lambda url: self.urls.append(url) or True,
                      limits=Limits(start_wait=20.0, hello_timeout=2.0))

    def assert_one_server_and_fresh_second_launch(self, first):
        self.assertEqual(first.code, "opened", self.evidence("first_launch"))
        record = launcher.read_record(self.paths)
        self.assertIsNotNone(record, self.evidence("record"))
        second = self.lounge().admission()
        self.assertEqual(second.code, "opened", self.evidence("second_launch"))
        self.assertEqual(len(self.starter.threads), 1, self.evidence("starts"))
        self.assertEqual([c.code for c in self.starter.children], [None], self.evidence("child"))
        self.assertFalse(launcher.server_lock_free(self.paths))
        prefixes = {url.partition("?launch=")[0] for url in self.urls}
        self.assertEqual(prefixes, {f"http://127.0.0.1:{record.port}/"})
        digests = [hashlib.sha256(url.partition("?launch=")[2].encode()).hexdigest()[:8] for url in self.urls]
        self.assertEqual((len(digests), len(set(digests))), (2, 2))

    # --- R2-1: launcher probe holds server.lock at the server's first attempt ----------
    def _lock_case(self, overlap: bool):
        real_acquire = self.server_module._acquire_server_lock
        real_sleep = self.server_module._sleep
        real_free = launcher.server_lock_free
        probed = {"done": False}

        def acquire(lock):
            self.events.append("server.lock_attempt_ready")
            self.gates["server_ready_to_attempt"].set()
            self.wait("probe_holding" if overlap else "probe_released")
            try:
                return real_acquire(lock)
            finally:
                self.gates["server_acquired"].set()

        def sleep(seconds):
            if not self.gates["server_denied"].is_set():
                self.events.append("server.contender_denied")
                self.gates["server_denied"].set()
                self.wait("probe_released")
            real_sleep(seconds)

        def probe(paths):
            if not self.starter.started or probed["done"]:
                return real_free(paths)
            probed["done"] = True
            self.wait("server_ready_to_attempt")
            real_attempt = ByteLock.try_acquire
            def hold_actual_probe(lock):
                acquired = real_attempt(lock)
                if threading.current_thread() is threading.main_thread():
                    self.events.append("launcher.probe_acquired" if acquired else "launcher.probe_denied")
                    if overlap:
                        self.gates["probe_holding"].set()
                        self.wait("server_denied")
                return acquired
            with mock.patch.object(ByteLock, "try_acquire", hold_actual_probe):
                acquired = real_free(paths)
            self.events.append("launcher.probe_closed")
            self.gates["probe_released"].set()
            if not overlap:
                self.wait("server_acquired")  # serialized control: no later probe overlaps either
            return acquired
        with mock.patch.object(self.server_module, "_acquire_server_lock", acquire), \
                mock.patch.object(self.server_module, "_sleep", sleep), \
                mock.patch.object(launcher, "server_lock_free", probe):
            first = self.lounge().admission()
        self.assertEqual("server.contender_denied" in self.events, overlap, self.evidence("ordering"))
        self.assert_one_server_and_fresh_second_launch(first)

    def test_r2_1_probe_overlapping_the_server_lock_attempt_keeps_the_only_server(self):
        self._lock_case(overlap=True)

    def test_r2_1_control_probe_released_before_the_server_attempt(self):
        self._lock_case(overlap=False)

    # --- R2-2: a reader holds instance.json while ``ready`` is published ---------------
    def _record_case(self, reader: str, overlap: bool):
        real_replace = self.server_module._replace
        real_sleep = self.server_module._sleep
        real_read = launcher.read_record
        held = {"done": False}

        def replace(source, target):
            if (Path(target).name == "instance.json" and not self.gates["ready_begin"].is_set()
                    and json.loads(Path(source).read_text(encoding="utf-8")).get("state") == "ready"):
                self.events.append("server.ready_replace_begin")
                self.gates["ready_begin"].set()
                self.wait("reader_holding" if overlap else "reader_closed")
            try:
                real_replace(source, target)
            except PermissionError:
                self.events.append("server.ready_replace_denied")
                raise
            if Path(target).name == "instance.json" and self.gates["ready_begin"].is_set():
                self.events.append("server.ready_replace_ok")
                self.gates["replaced"].set()

        def sleep(seconds):
            if self.gates["ready_begin"].is_set() and not self.gates["server_denied"].is_set():
                self.gates["server_denied"].set()
                self.wait("reader_closed")
            real_sleep(seconds)

        def read(paths):
            if self.gates["ready_begin"].is_set() and not held["done"]:
                held["done"] = True
                stream = launcher.open_shared(paths.instance) if reader == "shared" else open(paths.instance, "rb")
                self.events.append(f"launcher.{reader}_reader_holding")
                try:
                    if overlap:
                        self.gates["reader_holding"].set()
                        # Windows refuses the replace while any reader holds the file; the
                        # server retries.  Meanwhile this reader sees the complete old record.
                        self.wait("server_denied")
                        old = launcher.parse_record(stream.read(launcher.RECORD_LIMIT + 1))
                        self.assertIsNotNone(old, self.evidence("old_record"))
                        self.assertEqual(old.state, "starting")
                        self.events.append("launcher.read_complete_old_record")
                finally:
                    stream.close()
                self.events.append("launcher.reader_closed")
                self.gates["reader_closed"].set()
                if not overlap:
                    self.wait("replaced")  # serialized control: no later poll overlaps either
            return real_read(paths)
        with mock.patch.object(self.server_module, "_replace", replace), \
                mock.patch.object(self.server_module, "_sleep", sleep), \
                mock.patch.object(launcher, "read_record", read):
            first = self.lounge().admission()
        self.assertFalse(self.paths.startup_error.exists(), self.evidence("startup_error"))
        self.assertEqual("server.ready_replace_denied" in self.events, overlap, self.evidence("ordering"))
        self.assertIn("server.ready_replace_ok", self.events, self.evidence("published"))
        self.assert_one_server_and_fresh_second_launch(first)

    def test_r2_2_launcher_shared_reader_overlap_is_retried_until_released(self):
        self._record_case("shared", overlap=True)

    def test_r2_2_ordinary_reader_overlap_is_retried_until_released(self):
        self._record_case("ordinary", overlap=True)

    def test_r2_2_control_reader_closed_before_publication(self):
        self._record_case("ordinary", overlap=False)

    def test_r2_2_reader_outlasting_the_window_is_still_a_startup_error(self):
        """Startup error handling still applies: a reader that outlasts the bounded window gives
        the fixed ``record_failed`` code, server exit 10 and ``server_exited`` for the launcher."""
        real_read = launcher.read_record
        real_replace = self.server_module._replace
        holder = {}

        def replace(source, target):
            if (Path(target).name == "instance.json" and not self.gates["ready_begin"].is_set()
                    and json.loads(Path(source).read_text(encoding="utf-8")).get("state") == "ready"):
                self.gates["ready_begin"].set()
                self.wait("reader_holding")
            real_replace(source, target)

        def read(paths):
            if self.gates["ready_begin"].is_set() and "stream" not in holder:
                holder["stream"] = open(paths.instance, "rb")  # held until after the launcher returns
                self.addCleanup(holder["stream"].close)
                self.gates["reader_holding"].set()
            return real_read(paths)
        with mock.patch.object(self.server_module, "REPLACE_RETRY_WINDOW", 0.3), \
                mock.patch.object(self.server_module, "_replace", replace), \
                mock.patch.object(launcher, "read_record", read):
            result = self.lounge().admission()
        self.assertEqual((result.code, result.cause), ("lounge_unavailable", "server_exited"), self.evidence())
        self.assertEqual(json.loads(self.paths.startup_error.read_text(encoding="utf-8")), {"code": "record_failed"})
        self.starter.threads[0].join(20)
        self.assertEqual([c.code for c in self.starter.children], [launcher.EXIT_CODE_UNAVAILABLE])
        self.assertTrue(launcher.server_lock_free(self.paths))

    def test_legacy_byte_zero_owner_exits_during_contender_startup(self):
        # e813973a wire protocol: an exclusive one-byte range at offset zero.
        # This fixture shares neither the current ByteLock nor its election code.
        import msvcrt
        self.paths.dir.mkdir(parents=True)
        launcher.secure_dir(self.paths.dir)
        self.paths.server_lock.write_bytes(b"0")
        with self.paths.server_lock.open("r+b") as legacy:
            msvcrt.locking(legacy.fileno(), msvcrt.LK_NBLCK, 1)
            released = False
            def stop_legacy(*_):
                nonlocal released
                if not released:
                    msvcrt.locking(legacy.fileno(), msvcrt.LK_UNLCK, 1)
                    released = True
            attempt = ByteLock.try_acquire
            def stop_after_denial(lock):
                acquired = attempt(lock)
                if not acquired:
                    stop_legacy()
                return acquired
            with mock.patch.object(ByteLock, "try_acquire", stop_after_denial), \
                    mock.patch.object(self.server_module, "_write_json", wraps=self.server_module._write_json) as publish, \
                    mock.patch.object(self.server_module, "LoungeHTTPServer", wraps=self.server_module.LoungeHTTPServer) as bind:
                code = self.server_module.serve(self.home, ready=lambda httpd: httpd.begin_shutdown())
            self.assertEqual((code, bind.call_count, publish.call_count), (21, 0, 0))
            self.assertTrue(released)

            def check_legacy_contender(httpd):
                try:
                    with self.assertRaises(OSError):
                        msvcrt.locking(legacy.fileno(), msvcrt.LK_NBLCK, 1)
                finally:
                    httpd.begin_shutdown()
            self.assertEqual(self.server_module.serve(self.home, ready=check_legacy_contender), 0)

    def test_losing_contender_cannot_bind_when_owner_stops_during_probe_window(self):
        self.assertEqual(self.lounge().admission().code, "opened")
        owner = self.starter.httpds[0]
        writes = []
        def stop_owner(_delay):
            owner.begin_shutdown()
            self.starter.threads[0].join(5)
        # If the contender waits on a serving owner, release it before the next
        # attempt. Bound even the failing implementation by stopping an illicit bind.
        contender_thread = threading.current_thread()
        original_close = ByteLock.close
        def close(lock):
            if (threading.current_thread() is contender_thread and lock.path == self.paths.server_lock
                    and self.starter.threads[0].is_alive()):
                stop_owner(0)  # winner exits before the losing serve() can return
            original_close(lock)

        contender_identity = mock.Mock(wraps=launcher.self_identity)
        with mock.patch.object(self.server_module, "_sleep", stop_owner), mock.patch.object(ByteLock, "close", close):
            code = self.server_module.serve(self.home, identity=contender_identity, ready=lambda httpd: (
                writes.append("bound"), httpd.begin_shutdown()))
        self.assertEqual((code, writes), (21, []))
        contender_identity.assert_not_called()
        self.assertFalse(self.starter.threads[0].is_alive())
        self.assertTrue(launcher.server_lock_free(self.paths))
        # Only a new invocation after shutdown may become the next owner.
        self.assertEqual(self.server_module.serve(self.home, ready=lambda httpd: httpd.begin_shutdown()), 0)

    def test_r2_real_second_server_is_still_excluded_after_the_retry_window(self):
        """L7 under the retry: a lock held by a real owner beyond the window still gives 21."""
        self.paths.dir.mkdir(parents=True)
        owner = ByteLock(self.paths.server_lock)
        self.assertTrue(owner.try_acquire())
        self.addCleanup(owner.close)
        with mock.patch.object(self.server_module, "LOCK_RETRY_WINDOW", 0.3):
            code = self.server_module.serve(self.home)
        self.assertEqual(code, notify.EXIT_CODES["lounge_already_running"])
        self.assertFalse(self.paths.instance.exists())
        self.assertFalse(self.paths.startup_error.exists())


# --------------------------------------------------------------------------------------------
# Corrective finding 1 and 9: current-user-only state directory and one absolute home
# --------------------------------------------------------------------------------------------
def _sddl(path: Path) -> str:
    """Test-side read of owner and DACL in SDDL (independent of the product's checker)."""
    import ctypes
    from ctypes import wintypes
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    advapi.GetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi.GetNamedSecurityInfoW.argtypes = (wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD) + (
        ctypes.POINTER(ctypes.c_void_p),) * 5
    advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = (
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(wintypes.LPWSTR), ctypes.c_void_p)
    descriptor = ctypes.c_void_p()
    error = advapi.GetNamedSecurityInfoW(str(path), 1, 0x1 | 0x4, None, None, None, None, ctypes.byref(descriptor))
    assert error == 0, error
    text = wintypes.LPWSTR()
    try:
        assert advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(descriptor, 1, 0x1 | 0x4,
                                                                          ctypes.byref(text), None)
        me = launcher.current_user_sid()[1]
        # SDDL writes the built-in Administrator, whose SID ends in 500, by its alias.
        return re.sub(r"(?<=O:)LA(?=D:)|(?<=;)LA(?=\))", me, text.value) if me.endswith("-500") else text.value
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(text, ctypes.c_void_p))
        ctypes.windll.kernel32.LocalFree(descriptor)


def _aces(sddl: str) -> list[tuple[str, str]]:
    dacl = sddl[sddl.index("D:"):]
    return [(ace.split(";")[0], ace.split(";")[5]) for ace in re.findall(r"\(([^)]*)\)", dacl)]


class PrivateHomeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="lounge-private-")
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)
        self.sid = launcher.current_user_sid()[1]

    def assert_private(self, path: Path):
        self.assertIsNone(launcher.private_state(path))
        sddl = _sddl(path)
        self.assertTrue(sddl.startswith(f"O:{self.sid}D:P"), "directory owner/protection")
        self.assertEqual(_aces(sddl), [("A", self.sid)])

    def assert_user_only_file(self, path: Path):
        self.assertEqual({sid for _, sid in _aces(_sddl(path))}, {self.sid})
        self.assertEqual({kind for kind, _ in _aces(_sddl(path))}, {"A"})

    def test_existing_and_replacement_files_require_effective_private_access(self):
        import ctypes
        from ctypes import wintypes
        from baton import lounge_server

        # Feed actual self-relative descriptors to the Windows decoder, entirely
        # in memory. No ACL on disk is loosened to exercise a rejected grant.
        api = private_dir._advapi32()
        acl = mock.Mock(wraps=api)
        record = self.tmp / "sample"
        record.touch()
        for flags, rights, trustee, directory, accepted in [
            ("OICI", "FA", self.sid, True, True), ("", "FA", self.sid, True, False),
            ("OI", "FA", self.sid, True, False), ("OICINP", "FA", self.sid, True, False),
            ("OICIIO", "FA", self.sid, True, False), ("OICI", "FR", self.sid, True, False),
            ("ID", "FA", self.sid, False, True), ("IO", "FA", self.sid, False, False),
            ("", "FR", self.sid, False, False), ("", "FA", "WD", False, False),
        ]:
            sddl = f"O:{self.sid}D:P(A;{flags};{rights};;;{trustee})"
            def descriptor(_path, _kind, _info, owner, _group, dacl, _sacl, output):
                sd = ctypes.c_void_p()
                defaulted, present = wintypes.BOOL(), wintypes.BOOL()
                self.assertTrue(api.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(sd), None))
                ctypes.cast(output, ctypes.POINTER(ctypes.c_void_p))[0] = sd
                self.assertTrue(api.GetSecurityDescriptorOwner(sd, owner, ctypes.byref(defaulted)))
                self.assertTrue(api.GetSecurityDescriptorDacl(sd, ctypes.byref(present), dacl, ctypes.byref(defaulted)))
                return 0
            acl.GetNamedSecurityInfoW.side_effect = descriptor
            with self.subTest(flags=flags, rights=rights, directory=directory, accepted=accepted), \
                    mock.patch.object(private_dir, "_advapi32", return_value=acl):
                if directory:
                    self.assertEqual(launcher.private_state(self.tmp) is None, accepted)
                elif accepted:
                    launcher.check_private_file(record)
                else:
                    with self.assertRaises(launcher.UnsafeHome):
                        launcher.check_private_file(record)
        paths = LoungePaths(self.tmp / "home")
        paths.dir.mkdir(parents=True)
        launcher.secure_dir(paths.dir)
        paths.instance.write_bytes(b"retained")
        real_state = private_dir._windows_state
        def metadata(path, sid):
            if path.suffix == ".tmp":
                self.assertEqual(path.stat().st_size, 0, "unverified temporary received a payload")
                return ("other", False, 0, 1)
            if path == paths.instance:
                return ("other", False, 0, 1)
            return real_state(path, sid)
        with mock.patch.object(private_dir, "_windows_state", metadata):
            starter = mock.Mock()
            lounge = Lounge(paths.home, starter=starter)
            decision = lounge.admission()
            self.assertEqual((decision.code, decision.cause), ("lounge_unavailable", "home_unusable"))
            starter.start.assert_not_called()
            self.assertEqual(lounge_server.serve(paths.home, ready=lambda s: s.begin_shutdown()), 10)
            self.assertEqual(paths.instance.read_bytes(), b"retained")
            paths.instance.unlink()
            with self.assertRaises(launcher.UnsafeHome):
                lounge_server._write_json(paths.dir, "instance.json", {"state": "starting"})
            self.assertFalse(paths.instance.exists())
            notify.Notifier(lounge_dir=paths.dir)._record_failure("lounge_unavailable", "first")
            self.assertFalse(paths.last.exists())
            self.assertEqual(list(paths.dir.glob("*.tmp")), [])
        lounge_server._write_json(paths.dir, "instance.json", {"state": "ready"})
        self.assert_user_only_file(paths.instance)

    def test_fresh_overridden_home_is_private_before_state_is_written(self):
        rig = Rig(self)
        protected_at_spawn = []
        real_start = rig.starter.start

        def start(paths):
            protected_at_spawn.append(launcher.private_state(paths.dir))
            return real_start(paths)
        rig.starter.start = start
        self.assertEqual(rig.lounge().admission().code, "opened")
        self.assertEqual(protected_at_spawn, [None])
        self.assert_private(rig.paths.dir)
        for name in ("launch.lock", "instance.json"):
            self.assert_user_only_file(rig.paths.dir / name)

    def test_existing_restricted_home_is_kept_and_permissive_home_is_restricted(self):
        for variant in ("restricted", "fresh"):
            with self.subTest(variant=variant):
                home = self.tmp / variant
                lounge_dir = LoungePaths(home).dir
                lounge_dir.mkdir(parents=True)
                (lounge_dir / "older.json").write_text("{}", encoding="utf-8")
                if variant == "restricted":
                    launcher.secure_dir(lounge_dir)
                    before = _sddl(lounge_dir)
                lounge = Lounge(home, starter=mock.Mock(side_effect=AssertionError("no start")),
                                client=mock.Mock(), browser=mock.Mock())
                self.assertIsNone(lounge._begin())
                lounge._release_launch()
                self.assert_private(lounge_dir)
                self.assert_user_only_file(lounge_dir / "older.json")
                if variant == "restricted":
                    self.assertEqual(_sddl(lounge_dir), before)

    def test_unsafe_home_fails_before_authority_lock_or_binding(self):
        def refuse(path):
            raise launcher.UnsafeHome("foreign_owner")
        rig = Rig(self)
        lounge = Lounge(rig.home, limits=rig.limits, clock=rig.clock, client=rig.client, starter=rig.starter,
                        browser=rig.browser, processes=rig.processes, protect=refuse)
        result = lounge.admission()
        self.assertEqual((result.code, result.cause), ("lounge_unavailable", "home_unusable"))
        self.assertEqual(rig.counts(), zero(rig))
        self.assertEqual(sorted(p.name for p in rig.paths.dir.iterdir()), [])
        from baton import lounge_server
        self.assertEqual(lounge_server.serve(rig.home, protect=refuse), launcher.EXIT_CODE_UNAVAILABLE)
        self.assertEqual(sorted(p.name for p in rig.paths.dir.iterdir()), [])

    def test_direct_server_entry_protects_before_the_launch_key_and_replacements(self):
        from baton import lounge_server
        home = self.tmp / "직접 서버 홈"
        paths = LoungePaths(home)
        paths.dir.mkdir(parents=True)
        observed, holder = [], {}

        def identity():
            observed.append(launcher.private_state(paths.dir))  # just before the first record write
            return launcher.self_identity()
        done = threading.Event()

        def run():
            holder["code"] = lounge_server.serve(home, identity=identity, ready=lambda h: (holder.update(h=h),
                                                                                         done.set()), grace=1.0)
            done.set()
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        self.addCleanup(lambda: (holder.get("h") and holder["h"].begin_shutdown(), thread.join(20)))
        self.assertTrue(done.wait(20))
        self.assertEqual(observed, [None])
        self.assert_private(paths.dir)
        for name in ("instance.json", "server.lock", "lounge.sqlite3"):
            self.assert_user_only_file(paths.dir / name)
        self.assertEqual(launcher.read_record(paths).state, "ready")

    def test_relative_home_resolves_once_for_launcher_and_detached_server(self):
        """Finding 9: a relative BATON_HOME becomes one absolute home; the child gets it."""
        work = self.tmp / "작업 위치"
        work.mkdir()
        captured = {}

        class Popen:
            def __init__(self, argv, **options):
                captured.update(options, argv=argv)
                self.pid = 4242

            def wait(self):
                return 0
        previous = os.getcwd()
        os.chdir(work)
        try:
            env = {"BATON_HOME": "상대 홈", "PATH": os.environ.get("PATH", "")}
            home = launcher.lounge_home(env)
            with mock.patch("subprocess.Popen", Popen):
                launcher.ProcessStarter(BASE_PYTHON, env=env).start(LoungePaths(home))
        finally:
            os.chdir(previous)
        self.assertEqual(home, work / "상대 홈")
        self.assertEqual(captured["env"]["BATON_HOME"], str(work / "상대 홈"))
        os.chdir(captured["cwd"])
        try:
            self.assertEqual(launcher.lounge_home(captured["env"]), home)  # the child's own resolution
        finally:
            os.chdir(previous)
        self.assertNotEqual(os.path.normcase(captured["cwd"]), os.path.normcase(str(work)))


class HiddenConsoleTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "console windows exist only on Windows")
    def test_commands_of_the_server_open_no_window(self):
        """A program the server starts without any flag must not show a console window."""
        captured = {}

        class Popen:
            def __init__(self, argv, **options):
                captured.update(options, argv=argv)

            def wait(self):
                return 0
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch("subprocess.Popen", Popen):
                launcher.ProcessStarter(BASE_PYTHON).start(LoungePaths(Path(folder)))
            command = ("import ctypes; w = ctypes.WinDLL('kernel32').GetConsoleWindow; w.restype = ctypes.c_void_p; "
                       "print(int(bool(ctypes.WinDLL('user32').IsWindowVisible(ctypes.c_void_p(w())))))")
            server = ("import subprocess, sys; out = subprocess.run([sys.argv[1], '-c', sys.argv[2]], capture_output=True).stdout; "
                      "open(sys.argv[3], 'wb').write(out)")
            answer = Path(folder) / "answer"
            subprocess.run([captured["argv"][0], "-c", server, BASE_PYTHON, command, str(answer)], timeout=60, check=True,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=captured["creationflags"] & ~0x01000000)
            self.assertEqual(answer.read_text().strip(), "0")
        self.assertEqual(Path(captured["argv"][0]).name.lower(), "python.exe")


class RelativeHomeProcessTests(RealProcessCase):
    def test_relative_home_real_launcher_and_server_share_one_home(self):
        self.env["BATON_HOME"] = self.home.name  # relative to the launcher's working directory (tmp)
        self.assertEqual(self.run_launcher(), 0, self.evidence())
        record = _ready(self.paths)
        self.assertIsNotNone(record, self.evidence())
        self.assertIsNone(launcher.private_state(self.paths.dir))
        self.env["BATON_HOME"] = str(self.home)


# --------------------------------------------------------------------------------------------
# Corrective findings 5, 7 and 8
# --------------------------------------------------------------------------------------------
class CleanupOwnershipTests(unittest.TestCase):
    def test_delayed_fixture_interpreter_is_owned_before_its_first_instruction(self):
        import _winapi
        events = []
        case = RealProcessCase()
        # Record whether even a delayed interpreter can execute before enrollment.
        native_create = mock.Mock(return_value=(101, 102, 103, 104))
        def started(argv, **options):
            flags = 0
            _winapi.CreateProcess(None, "fixture", None, None, False, flags, None, None, None)
            return mock.Mock(stdout=None, stderr=None)
        with mock.patch.object(_winapi, "CreateProcess", native_create), \
                mock.patch.object(subprocess, "Popen", side_effect=started):
            case.setUp()
            try:
                case.job.assign = lambda handle: events.append(("assign", handle))
                case.job.resume = lambda thread: events.append(("resume", thread))
                case.launcher_process()
                self.assertTrue(native_create.call_args.args[5] & 4, "interpreter was runnable at creation")
                self.assertEqual(events, [("assign", 101), ("resume", 102)])
            finally:
                case.doCleanups()

    def test_fixture_cleanup_ends_redirected_child_after_launcher_exit(self):
        import _winapi
        case = RealProcessCase()
        self.addCleanup(case.doCleanups)
        case.setUp()
        pythonw = _make_venv(case.tmp / "redirector") / "Scripts" / "pythonw.exe"
        marker = case.tmp / "child-ready"
        delayed = case.tmp / "before_server.py"
        delayed.write_text(textwrap.dedent("""
            import json, os, sys, time
            from pathlib import Path
            from baton.lounge_launcher import self_identity
            marker = Path(sys.argv[1])
            marker.with_suffix(".new").write_text(json.dumps(self_identity()))
            os.replace(marker.with_suffix(".new"), marker)
            # Stand in for a delay just before the persistent module entry.
            # Even a failing fixture can only keep this sentinel alive for 20s.
            time.sleep(20)
        """), encoding="utf-8")
        parent = subprocess.Popen([BASE_PYTHON, "-c", "import subprocess,sys; subprocess.Popen(sys.argv[1:])",
                                   str(pythonw), str(delayed), str(marker)], env=case.env,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        case.addCleanup(reap_owned, parent)
        self.assertEqual(parent.wait(timeout=10), 0)
        self.assertTrue(_wait(marker.is_file, timeout=10))
        pid, image, created = json.loads(marker.read_text())
        with closing(launcher.WindowsProcesses().open(pid)) as leaf:
            self.assertEqual((leaf.created(), leaf.image()), (created, image))
            self.assertTrue(case.job.contains(leaf.value))
            self.assertEqual(_winapi.WaitForSingleObject(leaf.value, 0), _winapi.WAIT_TIMEOUT)
            self.assertTrue(case.doCleanups())
            self.assertFalse(case.tmp.exists())
            self.assertEqual(_winapi.WaitForSingleObject(leaf.value, 2000), _winapi.WAIT_OBJECT_0)

    def test_directory_cleanup_retries_only_transient_windows_sharing_errors(self):
        sharing = PermissionError()
        sharing.winerror = 32
        fixture = mock.Mock()
        fixture.cleanup.side_effect = [sharing, None]
        with mock.patch.object(time, "sleep") as sleep:
            cleanup_fixture_directory(fixture)
        sleep.assert_called_once()
        self.assertEqual(fixture.cleanup.call_count, 2)
        for error, timeout in ((sharing, 0), (PermissionError("denied"), 5)):
            fixture = mock.Mock()
            fixture.cleanup.side_effect = error
            with self.assertRaises(PermissionError), mock.patch.object(time, "sleep") as sleep:
                cleanup_fixture_directory(fixture, timeout=timeout)
            sleep.assert_not_called()

    def test_failed_enrollment_ends_only_suspended_handles_before_any_resume(self):
        import _winapi
        job = FixtureJob(self)
        with mock.patch.object(_winapi, "CreateProcess", return_value=(101, 102, 103, 104)), \
                mock.patch.object(job, "assign", side_effect=OSError("denied")), \
                mock.patch.object(job, "resume") as resume, \
                mock.patch.object(_winapi, "TerminateProcess") as end, \
                mock.patch.object(_winapi, "WaitForSingleObject", return_value=0) as wait, \
                mock.patch.object(_winapi, "CloseHandle") as close, job.capture():
            with self.assertRaisesRegex(OSError, "denied"):
                _winapi.CreateProcess(None, "fixture", None, None, False, 0, None, None, None)
        resume.assert_not_called()
        end.assert_called_once_with(101, 1)
        wait.assert_called_once_with(101, 20000)
        self.assertEqual(close.call_args_list, [mock.call(102), mock.call(101)])

    def test_timeout_retains_shortcut_launcher_before_wait_and_seals_late_arrivals(self):
        case = ShortcutTests()
        case.k1 = {"target": "fixture", "arguments": "-m baton lounge"}
        child = mock.Mock()
        child.wait.side_effect = [subprocess.TimeoutExpired("fixture", 90), 0]
        child.poll.return_value = None
        with mock.patch.object(subprocess, "Popen", return_value=child):
            with self.assertRaises(subprocess.TimeoutExpired):
                case._run_shortcut_target({"BATON_HOME": "unused"})
        case.doCleanups()
        child.kill.assert_called_once_with()
        # A delayed shortcut/sentinel has no home or server record yet. Its fixture
        # registration must fail closed even if it first executes after teardown.
        with tempfile.TemporaryDirectory() as directory:
            ledger = FixtureProcesses(Path(directory))
            self.assertTrue(register_fixture_process(ledger.path, (700, "synthetic", 11)))
            with mock.patch(__name__ + ".terminate_verified") as terminate:
                ledger.close()
                terminate.assert_called_once_with(700, 11, "synthetic")
            self.assertFalse(register_fixture_process(ledger.path, (701, "late", 12)))
        self.assertFalse(register_fixture_process(ledger.path, (702, "removed", 13)))

    def test_cleanup_ends_only_a_process_whose_recorded_identity_still_matches(self):
        cases = {"same": (None, True), "created": ("created", False), "image": ("image", False),
                 "gone": ("gone", False), "denied": ("denied", False)}
        for name, (change, ended) in cases.items():
            with self.subTest(case=name):
                processes = FakeProcesses()
                processes.table[700] = {"image": r"C:\Python\pythonw.exe", "created": 11, "alive": True}
                if change == "created":
                    processes.table[700]["created"] = 12  # the PID was reused by another process
                elif change == "image":
                    processes.table[700]["image"] = r"C:\Other\unrelated.exe"
                elif change == "gone":
                    processes.table[700]["alive"] = False
                elif change == "denied":
                    processes.fail = "access_denied"
                result = terminate_verified(700, 11, r"c:\python\PYTHONW.exe", processes)
                self.assertEqual(result, ended)
                self.assertEqual(len(processes.terminated), 1 if ended else 0)
                if ended:
                    self.assertEqual(processes.terminated, [processes.handles[0].value])
                self.assertTrue(all(h.closed for h in processes.handles))
                self.assertLessEqual(len(processes.opens), 1)


class CommandContractTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="lounge-command-")
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)

    def test_malformed_confirmation_is_rejected_before_any_effect(self):
        home = self.tmp / "확인 홈"
        made = []
        for value in ("", "abc", "0123456789a", "0123456789abc", "0123456789AB", "0123456789ag", "--confirm",
                      "../../x", "０１２３４５６７８９ab"):
            with self.subTest(value=value):
                err = io.StringIO()
                code = launcher.main(["recover", "--confirm", value], env={"BATON_HOME": str(home)},
                                     stdout=io.StringIO(), stderr=err, lounge_factory=lambda: made.append(1))
                self.assertEqual(code, 2)
                self.assertEqual(err.getvalue().strip(), launcher.USAGE)
        self.assertEqual(made, [])
        self.assertFalse(home.exists())
        rig = Rig(self)
        with self.assertRaises(ValueError):
            rig.lounge().recover(confirm_id="not-hex")
        self.assertFalse(rig.home.exists())
        self.assertEqual(rig.counts(), zero(rig))
        # A well-formed identifier still reaches recovery (C02/C06 are covered by L26(b,c)/N14).
        reached = []

        class Probe:
            paths = LoungePaths(home)
            home_usable = False

            def recover(self, *, snapshot=None, confirm_id=None):
                reached.append(confirm_id)
                return launcher.Result("lounge_recovery_skipped")

            def log(self, *args):
                pass
        launcher.main(["recover", "--confirm", "0123456789ab"], env={"BATON_HOME": str(home)}, stdout=io.StringIO(),
                      stderr=TTY(), lounge_factory=Probe)
        self.assertEqual(reached, ["0123456789ab"])

    def test_s02_and_d02_exit_status_through_the_real_entry_point(self):
        """Empty test-owned home: ``stop`` succeeds (S02, 0); ``recover`` reports D02 (17)."""
        home, notices = self.tmp / "빈 홈", self.tmp / "notify.jsonl"
        env = _env(home, BATON_LOUNGE_NOTIFY=f"file:{notices}", BATON_LOUNGE_BROWSER="none")
        stop = subprocess.run([BASE_PYTHON, "-m", "baton", "lounge", "stop"], env=env, capture_output=True,
                              timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(stop.returncode, 0)
        self.assertFalse(notices.exists())
        recover = subprocess.run([BASE_PYTHON, "-m", "baton", "lounge", "recover"], env=env, capture_output=True,
                                 timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(recover.returncode, notify.EXIT_CODES["lounge_not_running"])
        [record] = [json.loads(l) for l in notices.read_text(encoding="utf-8").splitlines()]
        self.assertEqual((record["call"], record["code"], record["stage"]), ("recover", "lounge_not_running", "command"))
        # Console column: the same machine-readable result name, with the per-call status.
        for call, status in (("stop", 0), ("recover", 17)):
            rig = Rig(self)
            out, err = io.StringIO(), TTY()
            code = launcher.run_command(rig.lounge(), notify.Notifier(env={}, stderr=err, messagebox=StubBox(),
                                                                      mutex=OwnMutex()), call, console=True, stdout=out)
            self.assertEqual(code, status)
            self.assertEqual((out.getvalue() + err.getvalue()).split(":")[0].strip(), "lounge_not_running")

    def test_production_browser_has_only_the_approved_none_mode(self):
        target = self.tmp / "브라우저 기록.jsonl"
        for mode in (f"file:{target}", "fail", "", "other"):
            with self.subTest(mode=mode):
                with mock.patch("webbrowser.open", return_value=True) as opened:
                    self.assertTrue(launcher.Browser({"BATON_LOUNGE_BROWSER": mode})("http://127.0.0.1:1/?launch=x"))
                self.assertEqual(opened.call_count, 1)
                self.assertFalse(target.exists())
        with mock.patch("webbrowser.open") as opened:
            self.assertTrue(launcher.Browser({"BATON_LOUNGE_BROWSER": "none"})("http://127.0.0.1:1/?launch=x"))
        opened.assert_not_called()
        source = (SRC / "baton" / "lounge_launcher.py").read_text(encoding="utf-8")
        self.assertNotIn('"fail"', source)
        self.assertNotIn('startswith("file:")', source)


if __name__ == "__main__":
    unittest.main()
