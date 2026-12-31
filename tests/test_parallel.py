"""PARALLEL-001 AC-04, AC-05: independent Tasks side by side, in real processes, with a fake AI."""
import atexit
from contextlib import redirect_stderr, redirect_stdout
import functools
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from baton import managed_cli, parallel, rd
from baton.contracts import HarnessError
from baton.execution import ExecutionResult
from baton.isolation import prepare_worktree, process_alive
from baton.managed import ManagedStore
from baton.orchestrator import Orchestrator
from baton.runtime import execution_lock
from tests.repository import commit_fixture

# Stands in for the start line of one run: the same command line, with an author that only waits and writes a file.
FAKE = r'''
import json, os, sys, time
if sys.argv.pop(1) != %(source)r: sys.exit("not the source folder of BATON")
sys.path[:0] = [%(code)r + "/src", %(code)r]; sys.dont_write_bytecode = False  # the same code as in this checkout, compiled once
from pathlib import Path
import tests  # these processes too skip what no test is about
from baton import managed_cli, providers
from baton.execution import ExecutionResult
LOG = Path(%(log)r)
def note(*what):
    with open(LOG / f"{os.getpid()}.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps([time.time(), os.getpid(), *what]) + "\n")
class Author:
    external_calls = False
    def execute(_, request, stop):
        name = request.objective.split()[0]; note("author", name, "start")
        until = time.monotonic() + %(seconds)s
        while time.monotonic() < until or (LOG.parent / "hold").exists():
            if (reason := stop()): note("author", name, reason); return ExecutionResult("error", reason)
            time.sleep(0.05)
        (request.cwd / "src/value.py").write_text("value = 2\n", encoding="utf-8")
        note("author", name, "end")
        return ExecutionResult()
providers.create_providers = lambda **_: {"mock": Author()}
note("process", " ".join(sys.argv[1:]), "start")
sys.exit(managed_cli.main())
'''

CHECK = '''import json, os, time, unittest
from value import value
def note(what):
    folder = os.getcwd()
    while not os.path.isdir(os.path.join(folder, "log")) and folder != os.path.dirname(folder): folder = os.path.dirname(folder)  # beside the repository; its path is not written here, so the fixture stays the same
    with open(os.path.join(folder, "log", str(os.getpid()) + ".jsonl"), "a", encoding="utf-8") as f: f.write(json.dumps([time.time(), os.getpid(), "check", os.getcwd(), what]) + "\\n")
class ValueTests(unittest.TestCase):
    def test_value(self):
        note("start"); time.sleep(%(seconds)s); note("end")
        self.assertEqual(value, 2)
'''


@functools.cache
def code():
    """A copy of BATON whose compiled form is kept: a fresh checkout has none, and each run would compile it again."""
    kept = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); atexit.register(kept.cleanup); here = Path(__file__).resolve().parent
    for source, name in ((Path(parallel.__file__).resolve().parent, "src/baton"), (here.parent / "scripts", "scripts")): shutil.copytree(source, Path(kept.name, name), ignore=lambda folder, names: [name for name in names if name.startswith((".", "__pycache__")) or not (name.endswith(".py") or Path(folder, name).is_dir())])  # Python sources and nothing else
    Path(kept.name, "tests").mkdir()
    for name in ("__init__.py", "quick_git.py"): shutil.copy(here / name, Path(kept.name, "tests"))
    return Path(kept.name).resolve().as_posix()


def eventually(condition, seconds=60):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if (found := condition()): return found
        time.sleep(0.05)
    raise AssertionError("timed out")


class ParallelFixture(unittest.TestCase):
    author_seconds, check_seconds = 1.0, 0.0

    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve(); self.root = self.home / "repo"; self.log = self.home / "log"  # a file for each process: on Windows, appends of two processes can overwrite each other
        self.log.mkdir(); (self.root / "src").mkdir(parents=True); (self.root / "tests").mkdir()
        (self.root / "src/value.py").write_text("value = 1\n", encoding="utf-8")
        (self.root / "tests/test_value.py").write_text(CHECK % {"seconds": self.check_seconds}, encoding="utf-8")
        (self.root / ".gitignore").write_text(".local_runtime/\n__pycache__/\n", encoding="utf-8")
        commit_fixture(self.root, ("user.name", "Offline fixture"), ("user.email", "fixture@example.invalid"), ("core.autocrlf", "false"), branch="main")
        self.store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)
        start = patch.object(parallel, "_START", FAKE % {"code": code(), "source": str(Path(rd.__file__).resolve().parents[1]), "log": str(self.log), "seconds": self.author_seconds}); start.start(); self.addCleanup(start.stop)
        self.started = []
        (self.store.directory / "workers").mkdir()
        self.addCleanup(self.reap)

    def reap(self):
        (self.home / "hold").unlink(missing_ok=True)
        for process in self.started:
            try: process.wait(30)
            except subprocess.TimeoutExpired: process.kill(); process.wait()

    def hold(self): (self.home / "hold").touch()

    def release(self): (self.home / "hold").unlink()

    def task(self, name, **execution):
        depends = execution.pop("depends_on", [])
        self.store.create({"task_id": name, "objective": name + " makes value two", "acceptance_criteria": ["AC1"], "scope": {"allowed_paths": ["src"]},
                           "context_files": ["src/value.py"], "depends_on": depends,
                           "validation": [{"argv": ["python", "-m", "unittest", "discover", "-s", "tests"], "acs": ["AC1"]}],
                           "execution": {"preferred_provider": "mock", "max_attempts": 1, "timeout_seconds": 60, **execution}})

    def start(self, kind, name, stop_file=None):
        process = parallel.launch(parallel.command([], kind, name, stop_file or self.store.directory / "workers/none.stop"), self.store.root)
        self.started.append(process); return process

    def work(self, limit, **options):
        return parallel.work(Orchestrator(self.store, {}), limit, once=True, poll_seconds=0.2, start=self.start, **options)

    def together(self, limit):
        """Work until `limit` authors are at work at once, see that no other process starts, then let all go on."""
        self.hold(); done = threading.Thread(target=self.work, args=(limit,)); done.start()
        try:
            eventually(lambda: len(self.notes("author")) == limit); time.sleep(1)
            self.assertEqual(len(self.notes("process")), limit)
        finally: self.release(); done.join(120)

    def notes(self, kind):
        lines = [line for file in self.log.iterdir() for line in file.read_text(encoding="utf-8").splitlines()]
        return sorted(note for note in map(json.loads, lines) if note[2] == kind)

    def spans(self, kind):
        """{who: (start, end)}"""
        found = {}
        for at, pid, _, name, what in self.notes(kind): found.setdefault((pid, name), []).append(at)
        return {key: (times[0], times[-1]) for key, times in found.items()}

    def most(self, spans):
        """The largest number of spans that hold at the same time."""
        return max((sum(a <= start < b for a, b in spans.values()) for start, _ in spans.values()), default=0)

    def state(self, name): return self.store.get(name)["state"]


class WorkerTests(ParallelFixture):
    def test_ready_tasks_overlap_up_to_the_limit(self):
        for name in "ABCD": self.task(name)
        self.together(2)
        self.assertEqual([self.state(name) for name in "ABCD"], ["REVIEW_REQUIRED"] * 4)
        self.assertEqual(self.most(self.spans("author")), 2)
        self.assertEqual(len(self.notes("process")), 4)
        self.assertEqual(len({self.store.get(name)["worktree"] for name in "ABCD"}), 4)

    def test_a_task_that_must_wait_gets_no_process(self):
        self.task("FIRST"); self.task("AFTER", depends_on=["FIRST"])
        self.work(4)
        self.assertEqual([self.state("FIRST"), self.state("AFTER")], ["REVIEW_REQUIRED", "READY"])
        self.assertEqual(len(self.notes("process")), 1)

    def test_a_run_started_by_hand_takes_a_place(self):
        for name in "ABC": self.task(name)
        self.hold(); self.start("task", "A"); eventually(lambda: self.notes("author"))
        done = threading.Thread(target=self.work, args=(2,)); done.start()
        eventually(lambda: len(self.notes("author")) == 2); time.sleep(1)
        self.assertEqual(len(self.notes("process")), 2)
        self.release(); done.join(60)
        self.assertEqual([self.state(name) for name in "ABC"], ["REVIEW_REQUIRED"] * 3)

    def test_one_worker_for_each_repository(self):
        with execution_lock(self.root, "worker", "parallel"), self.assertRaisesRegex(HarnessError, "parallel_worker_running"): self.work(2)

    def test_a_run_that_never_starts_its_task_is_not_repeated_at_once(self):
        self.task("A"); calls = []
        def broken(kind, name):
            calls.append(name); process = subprocess.Popen([sys.executable, "-c", "raise SystemExit(3)"]); self.started.append(process); return process
        pool = parallel._Pool(Orchestrator(self.store, {}), 2, False, broken)
        with redirect_stderr(io.StringIO()) as said:
            for _ in range(5):
                pool.reap(); pool.fill()
                for process in self.started: process.wait(30)
        self.assertEqual(calls, ["A"])
        self.assertEqual(said.getvalue().count("\n"), 1)
        pool.held[("task", "A")] = 0; pool.fill()
        self.assertEqual(calls, ["A", "A"])

    def test_an_experiment_takes_turns_with_tasks_in_the_same_places(self):
        for name in "AB": self.task(name)
        pool = parallel._Pool(Orchestrator(self.store, {}), 2, False, lambda kind, name: type("Run", (), {"poll": lambda _: None})())
        with patch.object(rd, "ready_names", return_value=["EXP-1", "EXP-2"]): pool.fill()
        self.assertEqual(list(pool.runs), [("task", "A"), ("rd", "EXP-1")])

    def test_the_exit_code_tells_of_tasks_that_did_not_get_through(self):
        def row(name, state, attempt): return {"id": name, "state": state, "attempt": attempt}
        old = [row("OLD", "BLOCKED", 1), row("NEW", "READY", 0)]
        for options in ([], ["--parallel", "2"]):
            for after, code in (([row("OLD", "BLOCKED", 1), row("NEW", "REVIEW_REQUIRED", 1)], 0), ([row("OLD", "BLOCKED", 1), row("NEW", "READY", 0)], 0),
                                *(([row("OLD", "BLOCKED", 1), row("NEW", state, 1)], 3) for state in ("BLOCKED", "FAILED", "INTERRUPTED", "WAITING_FOR_PROVIDER")),
                                ([row("OLD", "BLOCKED", 2), row("NEW", "REVIEW_REQUIRED", 1)], 3), ([*old[:1], row("ADDED", "FAILED", 1)], 3), ([*old[:1], row("NEW", "BLOCKED", 0)], 3)):
                with self.subTest(options=options, after=after), patch.object(managed_cli, "Orchestrator") as runner, patch.object(managed_cli.ManagedStore, "tasks", return_value=old), \
                        patch.object(parallel, "work", return_value=after), redirect_stdout(io.StringIO()) as out:
                    runner.return_value.worker.return_value = after
                    self.assertEqual(managed_cli.main(["worker", "--once", *options], workspace=self.root), code)
                    self.assertEqual(json.loads(out.getvalue()), after)

    def test_the_limit_is_checked_and_one_is_the_plain_worker(self):
        for value in (0, 1, 5, True):
            with self.subTest(value=value), self.assertRaisesRegex(HarnessError, "invalid_parallel_limit"): self.work(value)
        with patch.object(managed_cli, "Orchestrator") as runner, redirect_stdout(io.StringIO()):
            runner.return_value.worker.return_value = []
            managed_cli.main(["worker", "--once"], workspace=self.root)
            runner.return_value.worker.assert_called_once_with(once=True)

    def test_many_worktrees_are_added_at_once(self):
        for n in range(8): self.task(f"T{n}")
        errors = []
        def add(name):
            try: prepare_worktree(self.store, self.store.claim(name))
            except BaseException as exc: errors.append(repr(exc))
        threads = [threading.Thread(target=add, args=(f"T{n}",)) for n in range(8)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(90)
        self.assertEqual(errors, [])


class WorkerProcessTests(ParallelFixture):
    def worker(self):
        code = (f"import sys; sys.path.insert(0, {str(Path(parallel.__file__).parents[1])!r}); from baton import confine, managed_cli, parallel, skills; confine.is_on = lambda store: False; skills.user_places = lambda: []; "
                f"parallel._START = {parallel._START!r}; parallel.follow({str(self.home / 'press')!r}); "  # stands in for Ctrl+C, also on Windows
                f"sys.exit(managed_cli.main(['worker', '--parallel', '2']))")
        process = subprocess.Popen([sys.executable, "-X", "utf8", "-c", code], cwd=self.root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {}))
        self.addCleanup(lambda: process.poll() is None and (process.kill(), process.wait()))
        return process

    def test_a_killed_worker_leaves_its_runs_and_the_next_one_counts_them(self):
        for name in "ABC": self.task(name)
        self.hold(); first = self.worker()
        eventually(lambda: len(self.notes("author")) == 2)
        first.kill(); first.wait(30)
        self.worker(); eventually(self.working); time.sleep(2)
        self.assertEqual(len(self.notes("process")), 2)
        self.release()
        eventually(lambda: all(self.state(name) == "REVIEW_REQUIRED" for name in "ABC"))
        self.assertEqual(sorted(note[3] for note in self.notes("author") if note[4] == "start"), ["A", "B", "C"])

    def working(self):
        """Whether a worker holds this repository."""
        try:
            with execution_lock(self.root, "worker", "parallel"): return False
        except HarnessError: return True

    def test_ctrl_c_on_the_next_worker_ends_the_runs_of_a_killed_one(self):
        for name in "AB": self.task(name)
        self.hold(); first = self.worker()
        eventually(lambda: len(self.notes("author")) == 2)
        first.kill(); first.wait(30); eventually(lambda: not self.working())
        with patch.object(parallel._Pool, "pause", side_effect=KeyboardInterrupt), redirect_stderr(io.StringIO()), self.assertRaises(KeyboardInterrupt):
            parallel.work(Orchestrator(self.store, {}), 2, start=self.start)
        self.assertEqual([self.state(name) for name in "AB"], ["INTERRUPTED"] * 2)
        self.assertEqual(self.started, [])

    def test_ctrl_c_while_a_run_is_being_started_ends_it_too(self):
        self.task("A"); self.hold(); real = parallel.launch
        def cut(argv, root): self.started.append(real(argv, root)); raise KeyboardInterrupt
        with patch.object(parallel, "launch", cut), self.assertRaises(KeyboardInterrupt): parallel.work(Orchestrator(self.store, {}), 2)
        self.started[0].wait(30)
        self.assertIn(self.state("A"), {"READY", "INTERRUPTED"})  # it may see the file before or after it takes the Task

    def test_ctrl_c_ends_the_runs(self):
        for name in "ABC": self.task(name)
        self.hold(); worker = self.worker()
        eventually(lambda: len(self.notes("author")) == 2)
        (self.home / "press").touch(); worker.wait(60)
        self.assertEqual(sorted(self.state(name) for name in "ABC"), ["INTERRUPTED", "INTERRUPTED", "READY"])

    def test_the_stop_file_ends_a_run_and_ctrl_c_writes_it(self):
        for name in "AB": self.task(name)
        self.hold(); runner = Orchestrator(self.store, {}); real, calls = parallel._Pool.pause, []
        def pressed(pool, seconds):
            real(pool, seconds)
            if len(self.notes("author")) == 2 and not calls: calls.append(1); raise KeyboardInterrupt
        with patch.object(parallel._Pool, "pause", pressed), redirect_stderr(io.StringIO()), self.assertRaises(KeyboardInterrupt):
            parallel.work(runner, 2, poll_seconds=0.2)
        self.assertEqual([self.state(name) for name in "AB"], ["INTERRUPTED"] * 2)
        self.assertFalse(any(process_alive(note[1]) for note in self.notes("process")))


class ChecksTurnTests(ParallelFixture):
    author_seconds, check_seconds = 0.2, 1.0

    def test_tests_run_one_at_a_time_while_authors_overlap(self):
        for name in "ABC": self.task(name)
        self.together(3)
        self.assertEqual([self.state(name) for name in "ABC"], ["REVIEW_REQUIRED"] * 3)
        self.assertEqual((len(self.spans("check")), self.most(self.spans("check"))), (3, 1))
        self.assertGreater(self.most(self.spans("author")), 1)

    def queued(self, name="A", **execution):
        """A run whose author is done and whose tests wait for a turn: (thread, runner)."""
        self.task(name, **execution)
        class Author:
            external_calls = False
            def execute(_, request, stop):
                (request.cwd / "src/value.py").write_text("value = 2\n", encoding="utf-8"); return ExecutionResult()
        runner = Orchestrator(self.store, {"mock": Author()}, queue_checks=True)
        thread = threading.Thread(target=runner.run, args=(name,)); thread.start()
        eventually(lambda: runner.queued > 0)
        return thread, runner

    def test_the_wait_is_recorded_and_is_not_the_tasks_time(self):
        later, real, wall = [], time.monotonic, time.time  # both clocks jump 22 seconds during the wait, which nobody sleeps through
        for name, clock in (("monotonic", real), ("time", wall)):
            jump = patch.object(time, name, lambda clock=clock: clock() + sum(later)); jump.start(); self.addCleanup(jump.stop)
        sleep = time.sleep
        def asleep(seconds):  # the jump comes while the run sleeps: between its look at the clock and its question about the time it would count as work
            sleep(seconds)
            if seconds == parallel.TURN_SECONDS and not later: later.append(22)
        with execution_lock(self.root, "checks", "repository"), patch.object(time, "sleep", asleep):
            thread, runner = self.queued(timeout_seconds=20, total_timeout_seconds=20)
            eventually(lambda: runner.queued > 20)
        thread.join(60); row = self.store.get("A")
        self.assertEqual(row["state"], "REVIEW_REQUIRED")
        self.assertLess(row["elapsed"], 20)
        waited = [event for event in self.store.events("A") if event["kind"] == "checks_waited"]
        self.assertEqual(len(waited), 1); self.assertGreater(waited[0]["body"]["seconds"], 20)

    def test_pause_and_cancel_count_while_waiting(self):
        with execution_lock(self.root, "checks", "repository"):
            for name, request, state in (("A", "pause", "PAUSED"), ("B", "cancel", "CANCELLED")):
                thread, _ = self.queued(name); self.store.control(name, request); thread.join(30)
                self.assertFalse(thread.is_alive())
                self.assertEqual(self.state(name), state)
                self.assertIsNot(self.store.get(name)["result"].get("validation_passed"), True)
        self.assertEqual(self.notes("check"), [])

    def test_the_stop_file_ends_a_run_that_waits(self):
        self.task("A"); stop_file = self.store.directory / "workers/now.stop"
        with execution_lock(self.root, "checks", "repository"):
            run = self.start("task", "A", stop_file)
            eventually(lambda: self.state("A") == "VALIDATING"); time.sleep(1); stop_file.touch(); run.wait(30)
        self.assertEqual(self.state("A"), "INTERRUPTED"); self.assertEqual(self.notes("check"), [])

    def test_a_plain_run_does_not_wait(self):
        self.task("A")
        with execution_lock(self.root, "checks", "repository"): Orchestrator(self.store, {"mock": _Now()}).run("A")
        self.assertEqual(self.state("A"), "REVIEW_REQUIRED")


class _Now:
    external_calls = False

    def execute(self, request, stop):
        (request.cwd / "src/value.py").write_text("value = 2\n", encoding="utf-8")
        return ExecutionResult()


if __name__ == "__main__":
    unittest.main()
