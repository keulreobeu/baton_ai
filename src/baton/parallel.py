"""PARALLEL-001: `baton worker --parallel N` runs independent ready Tasks side by side.

Each one is a `baton run` of its own in its own process, so that a dead run is recovered as before.
This process only starts them. It holds no result, and may end at any time without harming them.
"""
from __future__ import annotations

import _thread
import atexit
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import uuid

from .contracts import HarnessError
from .isolation import process_alive
from .runtime import execution_lock

MAX_PARALLEL = 4
RETRY_SECONDS = 60  # before a run that ended without starting its Task is tried again
STOP_SECONDS = 30  # how long Ctrl+C waits for the runs to record where they stopped
STALE_SECONDS = 24 * 3600
POLL_SECONDS = 0.1
TURN_SECONDS = 0.5
RECORD_SECONDS = 30  # how much of a wait a run that dies meanwhile may lose


# -- one set of tests at a time ------------------------------------------------

@contextmanager
def checks_turn(root, stop, waited):
    """Wait until no other run started by a parallel worker tests in this repository.

    Yields None, or the reason of `stop` when it came first. `waited(seconds)` hears of the time
    that passes, before `stop` is asked, so that a time limit need not count it.
    """
    reason, since = None, time.monotonic()
    def again():
        nonlocal reason, since
        time.sleep(TURN_SECONDS)
        now = time.monotonic(); waited(now - since); since = now
        reason = stop()
        return not reason
    with ExitStack() as stack:
        try: stack.enter_context(execution_lock(root, "checks", "repository", again=again))
        except HarnessError:
            if not reason: raise
        yield reason


# -- a run started by a worker -------------------------------------------------

def follow(path):
    """End this run as Ctrl+C would once a worker writes `path`. A worker that is gone writes nothing.

    The run says where it looks, so that a worker started after that one can stop it too.
    """
    sign = Path(path).parent / f"{os.getpid()}.run"
    sign.write_text(str(path), encoding="utf-8")
    atexit.register(sign.unlink, missing_ok=True)
    def watch():
        while not os.path.exists(path): time.sleep(0.5)
        _thread.interrupt_main()
    signal.signal(signal.SIGINT, signal.default_int_handler)  # a shell's background job inherits an ignored one
    threading.Thread(target=watch, name="baton-worker-stop", daemon=True).start()


_START = "import sys; sys.path.insert(0, sys.argv.pop(1)); from baton.managed_cli import main; sys.exit(main())"


def command(options, kind, name, stop_file):
    """The argv of one run, with the BATON of this process whatever the working folder holds."""
    chosen = ["run", "--task", name] if kind == "task" else ["rd", "run", "--experiment", name]
    return [sys.executable, "-X", "utf8", "-P", "-c", _START, str(Path(__file__).resolve().parents[1]),
            *options, *chosen, "--worker-child", str(stop_file)]


def launch(argv, root):
    """Outside this console and process group: closing or killing the worker must not end a run.

    Not through `run_process`, whose Windows job ends its programs together with this process.
    """
    apart = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    return subprocess.Popen(argv, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **apart)


# -- the worker ----------------------------------------------------------------

def _followers(folder):
    """{pid: stop file} of the living runs that any worker of this state directory started."""
    found = {}
    for sign in folder.glob("*.run"):
        try: path = sign.read_text(encoding="utf-8")
        except OSError: continue  # it just ended
        if path and process_alive(int(sign.stem)): found[int(sign.stem)] = Path(path)
    return found


def _stop_runs(pool, folder, stop_file):
    """Ctrl+C: end the runs, also those of a worker that died, and wait until they stored where they stopped."""
    stop_file.touch()  # always: the interrupt may have come while a run was being started
    followers = _followers(folder)
    for path in set(followers.values()): path.touch()
    def left(): return [pid for pid in {*followers, *(process.pid for process, _ in pool.runs.values() if process.poll() is None)} if process_alive(pid)]
    if not pool.runs and not followers: return
    print(f"BATON: 실행 중인 {max(len(pool.runs), len(followers))}건을 멈춥니다.", file=sys.stderr, flush=True)
    until = time.monotonic() + STOP_SECONDS
    while time.monotonic() < until and left():
        for process, _ in pool.runs.values(): process.poll()  # a finished child counts as alive until it is asked
        time.sleep(POLL_SECONDS)


def _leased(store):
    """The local Tasks and experiments that a living process holds, whoever started it."""
    with store.tx() as c:
        tasks = [(row["id"], row["pid"]) for row in c.execute("SELECT id,pid,body FROM managed_tasks WHERE lease IS NOT NULL")
                 if json.loads(row["body"])["execution"].get("runtime") != "orca"]
        experiments = c.execute("SELECT id,pid FROM rd_experiments WHERE lease IS NOT NULL").fetchall()
    return {("task", name) for name, pid in tasks if process_alive(pid)} | {("rd", row["id"]) for row in experiments if process_alive(row["pid"])}


class _Together:
    """Puts the Tasks of groups together beside the runs, one step at a time and without taking a place."""
    def __init__(self, runner):
        from .orchestrator import Orchestrator
        self.runner = Orchestrator(runner.store, runner.providers, queue_checks=True)
        self.runner.control = lambda task, lease: "worker_stopped" if self.halted.is_set() else Orchestrator.control(self.runner, task, lease)
        self.thread, self.halted, self.fresh, self.error = None, threading.Event(), True, None

    def _work(self):
        from .group_run import advance
        try:
            if advance(self.runner, lambda: "cancel" if self.halted.is_set() else None): self.fresh = True
        except BaseException as exc: self.error = exc

    def busy(self): return self.thread is not None and self.thread.is_alive()

    def go_on(self):
        """Start the next step. True while one is at work."""
        from .group_run import due
        if self.error: raise self.error
        if self.busy(): return True
        if not self.fresh or not due(self.runner.store): return False
        self.fresh = False
        self.thread = threading.Thread(target=self._work, name="baton-groups", daemon=True); self.thread.start()
        return True

    def halt(self):
        self.halted.set()
        if self.thread: self.thread.join(STOP_SECONDS)


class _Pool:
    def __init__(self, runner, limit, once, start):
        from .rd import Experiments
        self.runner, self.store, self.limit, self.once, self.start = runner, runner.store, limit, once, start
        self.experiments = Experiments(self.store)
        self.runs, self.held, self.tried = {}, {}, set()
        self.last = "rd"

    def reap(self):
        """Note the runs that ended. True when there were any."""
        before = len(self.runs)
        for key, (process, attempt) in list(self.runs.items()):
            code = process.poll()
            if code is None: continue
            del self.runs[key]
            kind, name = key
            if kind == "task":
                row = self.store.get(name)
                idle = row["state"] == "READY" and row["attempt"] == attempt
            else: idle = code != 0
            if idle:
                # It never got to its work, for example because another process holds the Task.
                self.held[key] = time.monotonic() + RETRY_SECONDS
                print(f"BATON: {name} 실행을 시작하지 못했습니다(종료 코드 {code})." + ("" if self.once else f" {RETRY_SECONDS}초 뒤 다시 시도합니다."),
                      file=sys.stderr, flush=True)
        return len(self.runs) < before

    def free(self, key, busy):
        return key not in busy and key not in self.tried and time.monotonic() >= self.held.get(key, 0)

    def next_task(self, busy):
        from .quota_wait import postponed, still_valid
        for item in self.store.tasks("READY"):
            name = item["id"]
            if not self.free(("task", name), busy): continue
            if self.store.get(name)["task"]["execution"].get("runtime") == "orca":
                if self.once:  # as the plain worker: a short request, not a run of this PC
                    self.tried.add(("task", name))
                    self.runner.run_if_possible(name)
                continue
            if still_valid(self.store, name) and self.store.startable(name) and not postponed(self.store, name): return name
        return None

    def next_experiment(self, busy):
        from .rd import ready_names
        return next((name for name in ready_names(self.experiments) if self.free(("rd", name), busy)), None)

    def fill(self):
        """Start what is ready while there is room; Tasks and experiments take turns when both wait."""
        busy = set(self.runs) | _leased(self.store)
        while len(busy) < self.limit:
            kinds = [("rd", self.next_experiment), ("task", self.next_task)]
            if self.last == "rd": kinds.reverse()
            key = next(((kind, name) for kind, find in kinds if (name := find(busy))), None)
            if key is None: return False
            attempt = self.store.get(key[1])["attempt"] if key[0] == "task" else None
            self.runs[key] = (self.start(*key), attempt)
            self.last = key[0]
            busy.add(key)
            if self.once:
                self.tried.add(key)
                if key[0] == "rd": self.tried |= {("rd", name) for name in self.experiments.names()}  # one step, as the plain worker
        return True  # there may be more

    def pause(self, seconds):
        """Until a run ends or the time is over."""
        until = time.monotonic() + seconds
        while time.monotonic() < until and all(process.poll() is None for process, _ in self.runs.values()): time.sleep(POLL_SECONDS)


def work(runner, limit, *, once=False, poll_seconds=2, options=(), start=None):
    """The loop of `baton worker --parallel`. `start(kind, name)` is the process of one run."""
    from .quota_wait import resume_due
    if type(limit) is not int or not 2 <= limit <= MAX_PARALLEL: raise HarnessError("invalid_parallel_limit")
    store = runner.store
    from .confine import available
    available(store)  # its runs would each fail without a word
    folder = store.directory / "workers"
    folder.mkdir(exist_ok=True)
    living = _followers(folder)
    for old in folder.iterdir():  # a stop file stays a while for a run that has yet to look for it
        try:
            if (int(old.stem) not in living if old.suffix == ".run" else True) and time.time() - old.stat().st_mtime > STALE_SECONDS: old.unlink()
        except OSError: pass
    stop_file = folder / (uuid.uuid4().hex + ".stop")
    start = start or (lambda kind, name: launch(command(options, kind, name, stop_file), store.root))
    with ExitStack() as stack:
        try: stack.enter_context(execution_lock(store.root, "worker", "parallel"))
        except HarnessError as exc:
            raise HarnessError("parallel_worker_running" if str(exc) == "worker_busy" else str(exc)) from None
        pool, together = _Pool(runner, limit, once, start), _Together(runner)
        try:
            while True:
                runner.maintain()
                if pool.reap() or not once: together.fresh = True
                resume_due(store); pool.experiments.resume_due()
                joining = together.go_on()
                more = pool.fill()
                if once and not more and not pool.runs and not joining: return store.tasks()
                pool.pause(poll_seconds)
        except KeyboardInterrupt:
            together.halted.set()
            _stop_runs(pool, folder, stop_file)
            together.halt()
            raise
