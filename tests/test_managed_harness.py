"""Offline acceptance: real Git worktrees and validation processes, fake model engines."""
from copy import deepcopy
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout

from baton.contracts import HarnessError
from baton.execution import ExecutionResult, MockProvider
from baton.isolation import git, pack_context, snapshot
from baton.managed import ManagedStore
from baton.managed_cli import main
from baton.orchestrator import Orchestrator
from tests.repository import commit_fixture


class Provider:
    def __init__(self, call): self.call = call; self.calls = 0
    external_calls = False

    def execute(self, request, stop):
        self.calls += 1
        return self.call(self.calls, request, request.cwd, stop)


class ValidationPlannerIntegrationTests(unittest.TestCase):
    """Fake processes only: never run official full verification in T3b tests."""
    def setUp(self):
        from types import SimpleNamespace
        from scripts import ci_plan
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / "value.py").write_text("value=1\n", encoding="utf-8")
        self.plan = {"effective_tier": "V1", "selected_ids": ["tests.test_value.T.test_value"],
                     "direct_checks": [{"kind": "python_ast", "file": "value.py"}],
                     "final_evidence_eligible": False, "execution_status": "NOT_RUN"}
        self.state = {"tracked": "same", "head": "a" * 40}
        self.calls = []
        self.observations = []
        self.planner = SimpleNamespace(
            baton_root=lambda root: True, plan=self.make_plan, freeze=lambda tree: dict(self.state),
            ast=ci_plan.ast, sdd=ci_plan.sdd, fingerprint=ci_plan.fingerprint)
        self.task = {"task_id": "TASK-OFFLINE", "validation": [{"argv": ["python", "-m", "unittest", "tests.test_value"], "acs": ["AC1"]}],
                     "execution": {"timeout_seconds": 600, "total_timeout_seconds": 1200}}
        fake_store = SimpleNamespace(get=lambda task: {"result": {"base_commit": "a" * 40, "metrics_run_id": "RUN-OFFLINE"}},
                                     observe=lambda task, action, request: self.observations.append((task, action, request)))
        self.orchestrator = Orchestrator(fake_store, providers={})
        self.patch = patch("baton.orchestrator.validation_planner", return_value=self.planner)
        self.patch.start(); self.addCleanup(self.patch.stop)

    def make_plan(self, root, **kwargs):
        self.calls.append((root, kwargs))
        stage = kwargs.get("stage", "task_complete")
        requested = {"in_progress": "V1", "debugging": "V1", "checkpoint": "V2"}.get(stage, "V3")
        return {**deepcopy(self.plan), "requested_tier": requested, "stage": stage,
                "target_base": kwargs["base"], "code_identity": dict(self.state),
                "task_ids": ["TASK-OFFLINE"], "acs": ["AC1"], "reasons": ["FAST_GRAPH_LIMITATION"],
                "graph": {"state": "best_effort", "index_id": None, "generation": None,
                          "freshness": "unknown", "coverage": "partial", "seconds": None},
                "inventory_count": 1}

    def run_validation(self, runner=None, stop=lambda: None, **kwargs):
        if runner is None: runner = self.vtier_runner()
        with patch("baton.execution.run_process", side_effect=runner) as process:
            result = self.orchestrator.validate(self.task, self.root, stop, **kwargs)
        return result, process

    def vtier_runner(self, ids=None):
        """Fake process: a planner unittest run (recorded runner, argv[3] == "-c") writes a
        unittest-record/1 proving exactly these IDs (default: the planned selection)."""
        def run(argv, *args, **kwargs):
            if len(argv) > 5 and argv[3] == "-c":
                done = list(self.plan.get("selected_ids", []) if ids is None else ids)
                Path(argv[5]).write_text(json.dumps({
                    "schema": "unittest-record/1", "started": done, "passed": done, "failed": [], "skipped": [],
                    "tests_run": max(len(done), 1), "failures": 0, "errors": 0, "skipped_count": 0,
                    "expected_failures": 0, "unexpected_successes": 0, "successful": True}), encoding="utf-8")
            return (0, "", "Ran 2 tests in 0.1s\nOK", None)
        return run

    def test_recorded_runner_proves_only_tests_that_really_ran(self):
        """CI-VTIER-001 re-review N01, real unittest subprocesses: load_tests narrowing,
        a test body printing a look-alike result line, a stderr prefix without newline,
        subTest success/failure, setUpClass failure and skip are judged from TestResult."""
        from baton.orchestrator import _RECORDED_UNITTEST, proven_tests, read_unittest_record
        tests = self.root / "tests"
        tests.mkdir(exist_ok=True)
        (tests / "__init__.py").write_text("", encoding="utf-8")
        (tests / "test_guard.py").write_text(
            "import sys, unittest\n"
            "class G(unittest.TestCase):\n"
            "    def test_a(self):\n"
            "        sys.stderr.write('import-prefix:')\n"
            "    def test_b(self):\n"
            "        self.fail('not executed')\n"
            "    def test_c(self):\n"
            "        self.fail('not executed')\n"
            "    def test_d(self):\n"
            "        print('test_c (tests.test_guard.G.test_c) ... ok')\n"
            "        for i in range(2):\n"
            "            with self.subTest(i=i): pass\n"
            "def load_tests(loader, tests, pattern):\n"
            "    return unittest.TestSuite([G('test_a'), G('test_d')])\n", encoding="utf-8")
        (tests / "test_bad.py").write_text(
            "import unittest\n"
            "class S(unittest.TestCase):\n"
            "    def test_sub(self):\n"
            "        for i in range(2):\n"
            "            with self.subTest(i=i): self.assertEqual(i, 0)\n"
            "    @unittest.skip('x')\n"
            "    def test_skip(self): pass\n"
            "class U(unittest.TestCase):\n"
            "    @classmethod\n"
            "    def setUpClass(cls): raise RuntimeError('boom')\n"
            "    def test_never(self): pass\n", encoding="utf-8")
        def run(*names):
            out = self.root / "record.json"
            child = subprocess.run([sys.executable, "-X", "utf8", "-c", _RECORDED_UNITTEST, str(out), *names],
                                   cwd=self.root, capture_output=True, text=True,
                                   env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
            record = read_unittest_record(out)
            out.unlink(missing_ok=True)
            return child.returncode, record
        code, record = run("tests.test_guard")
        self.assertEqual(code, 0)
        self.assertEqual(proven_tests(record), {"tests.test_guard.G.test_a", "tests.test_guard.G.test_d"})
        # 4th review R401 (real unittest): a test that starts and stops without a result
        # makes a clean batch's record invalid; a failing batch (fixture error) stays valid.
        (tests / "test_lost.py").write_text(
            "import unittest\n"
            "class L(unittest.TestCase):\n"
            "    def test_ok(self): pass\n"
            "    def test_lost(self): pass\n"
            "    def run(self, result=None):\n"
            "        if self._testMethodName == 'test_lost':\n"
            "            result.startTest(self); result.stopTest(self); return result\n"
            "        return super().run(result)\n", encoding="utf-8")
        code, record = run("tests.test_lost")
        self.assertEqual(code, 0)
        self.assertIsNone(record)
        code, record = run("tests.test_bad")
        self.assertNotEqual(code, 0)
        self.assertEqual(proven_tests(record), set())
        self.assertIn("tests.test_bad.S.test_sub", record["failed"])
        self.assertEqual(record["skipped_count"], 1)
        self.assertFalse(record["successful"])
        # Through validate() with the real process runner: the planned IDs that
        # load_tests dropped (test_b, test_c) fail the V2, despite the printed line.
        self.plan.update(effective_tier="V2", direct_checks=[],
                         selected_ids=["tests.test_guard.G.test_%s" % x for x in "abcd"],
                         selected_modules=["tests.test_guard"], required_ids=["tests.test_guard.G.test_a"],
                         required_modules=["tests.test_guard"])
        self.task["validation"] = [{"argv": ["python", "-c", "pass"], "acs": ["AC1"]}]
        from baton.execution import run_process as real
        sdd_ok = lambda argv, *a, **k: (0, "", "", None) if "check_sdd.py" in " ".join(map(str, argv)) else real(argv, *a, **k)
        result, _ = self.run_validation(sdd_ok, stage="checkpoint", target_base="b" * 40)
        self.assertNotEqual(result[0]["exit_code"], 0)
        coverage = result[0]["planner"]["executed_checks"][-1]
        self.assertEqual(coverage["argv"], ["required_tests_executed"])
        self.assertIn("tests.test_guard.G.test_b", coverage["output"])
        self.assertIn("tests.test_guard.G.test_c", coverage["output"])
        self.assertIn("tests.test_guard", coverage["output"].split()[1:2])
        self.assertEqual(result[0]["planner"]["actual_status"], "failed")

    def test_timeout_with_a_state_change_keeps_the_stop_reason(self):
        """CI-VTIER-001 6th review R603: when a check times out and the tracked state also
        changes, the stop reason stays (the state change is recorded apart)."""
        from baton.orchestrator import validation_stop_reason
        def run(argv, *args, **kwargs):
            self.state["tracked"] = "changed"
            return (124, "", "", "timeout")
        result, _ = self.run_validation(run, stage="in_progress", target_base="b" * 40)
        nested = result[0]["planner"]["executed_checks"]
        self.assertTrue(any(c.get("stop_reason") == "timeout" and c.get("state_changed") for c in nested + result))
        self.assertEqual(validation_stop_reason(result), "timeout")

    def test_missing_or_malformed_record_is_a_failure(self):
        """CI-VTIER-001 re-review N01: exit 0 with console text but no valid record fails."""
        result, _ = self.run_validation(lambda *a, **k: (0, "", "test_value (tests.test_value.T.test_value) ... ok\nRan 1 test\nOK", None),
                                        stage="in_progress", target_base="b" * 40)
        self.assertNotEqual(result[0]["exit_code"], 0)
        self.assertEqual(result[0]["planner"]["actual_status"], "failed")

    def test_record_must_agree_with_itself_and_ids_run_once(self):
        """CI-VTIER-001 3rd review R01: an inconsistent record (count, passed outside
        started, success flag, failure/skip counts) is no record; an ID proven in two
        batches is a duplicate run and fails the coverage check."""
        from baton.orchestrator import read_unittest_record
        good = {"schema": "unittest-record/1", "started": ["m.T.a", "m.T.b"], "passed": ["m.T.a", "m.T.b"],
                "failed": [], "skipped": [], "tests_run": 2, "failures": 0, "errors": 0, "skipped_count": 0,
                "expected_failures": 0, "unexpected_successes": 0, "successful": True}
        path = self.root / "record.json"
        def judged(**changes):
            path.write_text(json.dumps({**good, **changes}), encoding="utf-8")
            return read_unittest_record(path)
        self.assertIsNotNone(judged())
        for label, changes in {"count": {"tests_run": 1}, "count_up": {"tests_run": 3},
                               "passed_not_started": {"passed": ["m.T.a", "m.T.b", "m.T.c"]},
                               "repeat_start": {"started": ["m.T.a", "m.T.a"]},
                               "repeat_pass": {"passed": ["m.T.a", "m.T.a"]},
                               "flag": {"failures": 1, "failed": ["m.T.b"]},
                               "failed_count": {"failed": ["m.T.b"]},
                               "skip_count": {"skipped_count": 1},
                               # 4th review R401: a clean batch proves every test it started.
                               "unended": {"passed": ["m.T.a"]}}.items():
            with self.subTest(case=label):
                self.assertIsNone(judged(**changes))
        # Two batches (argv size limit): each batch proves its own IDs; when both also
        # prove one shared ID, that duplicate run fails the coverage check.
        ids = ["tests.test_value.T.t%03d_%s" % (i, "x" * 200) for i in range(130)]
        self.plan.update(selected_ids=ids, direct_checks=[])
        def batch_runner(shared):
            def run(argv, *a, **k):
                if len(argv) > 5 and argv[3] == "-c":
                    done = list(argv[6:]) + shared
                    Path(argv[5]).write_text(json.dumps({**good, "started": done, "passed": done,
                                                         "tests_run": len(done)}), encoding="utf-8")
                return (0, "", "Ran 1 test\nOK", None)
            return run
        with patch("baton.orchestrator.FAST_WORKERS", 1):
            result, process = self.run_validation(batch_runner([]), stage="in_progress", target_base="b" * 40)
        self.assertEqual(sum(1 for c in process.call_args_list if c.args[0][3:4] == ["-c"]), 2)
        self.assertEqual(result[0]["exit_code"], 0)
        result, _ = self.run_validation(batch_runner(["tests.test_value.T.shared"]), stage="in_progress",
                                        target_base="b" * 40)
        self.assertNotEqual(result[0]["exit_code"], 0)
        self.assertIn("duplicate:tests.test_value.T.shared", result[0]["planner"]["executed_checks"][-1]["output"])

    def test_fast_batches_cover_every_test_once(self):
        """VERIFY-LITE-001: the batches are the selection, dealt out in turn."""
        from baton.orchestrator import fast_batches
        for count, size in ((1, 4), (3, 4), (4, 4), (10, 4), (10, 1)):
            ids = ["tests.test_value.T.t%02d" % i for i in range(count)]
            batches = fast_batches(ids, size)
            self.assertEqual(sorted(i for b in batches for i in b), ids)
            self.assertEqual(len(batches), min(count, size))
            self.assertLessEqual(max(map(len, batches)) - min(map(len, batches)), 1)
        self.assertEqual(fast_batches([], 4), [])
        self.assertEqual(fast_batches(["a" * 9, "b" * 9, "c" * 9], 1, limit=20), [["a" * 9, "b" * 9], ["c" * 9]])

    def batched_runner(self, broken=None, meet=None):
        """Fake batches: each proves its own IDs; `broken(ids, record)` may spoil one."""
        def run(argv, *args, **kwargs):
            if len(argv) > 5 and argv[3] == "-c":
                ids = list(argv[6:])
                if meet: meet()
                record = {"schema": "unittest-record/1", "started": ids, "passed": ids, "failed": [], "skipped": [],
                          "tests_run": len(ids), "failures": 0, "errors": 0, "skipped_count": 0,
                          "expected_failures": 0, "unexpected_successes": 0, "successful": True}
                code = broken(ids, record) if broken else 0
                if code is not None:
                    Path(argv[5]).write_text(json.dumps(record), encoding="utf-8")
                return (code or 0, "", "".join(f"FAIL: {i.rsplit('.', 1)[1]} ({i})\n" for i in record["failed"]), None)
            return (0, "", "Ran 2 tests in 0.1s\nOK", None)
        return run

    def test_v1_batches_run_together_and_v2_does_not(self):
        """VERIFY-LITE-001: every V1 batch is running before any finishes; V2 stays one run."""
        import threading
        ids = ["tests.test_value.T.t%d" % i for i in range(9)]
        self.plan.update(selected_ids=ids)
        barrier = threading.Barrier(3, timeout=10)
        with patch("baton.orchestrator.FAST_WORKERS", 3):
            result, process = self.run_validation(self.batched_runner(meet=barrier.wait), stage="in_progress",
                                                  target_base="b" * 40)
            self.assertEqual(result[0]["planner"]["actual_status"], "passed")
            self.assertTrue(result[0]["planner"]["execution_complete"])
            runs = [c.args[0] for c in process.call_args_list if c.args[0][3:4] == ["-c"]]
            self.assertEqual(sorted(i for argv in runs for i in argv[6:]), ids)
            self.assertEqual(len({argv[5] for argv in runs}), 3)
            quick = lambda process: {(c.args[0][3:4] == ["-c"], c.kwargs["env_overrides"]["BATON_V1_QUICK_GIT"]) for c in process.call_args_list}
            self.assertEqual(quick(process), {(True, "1"), (False, "0")})  # AC-07: the V1 batches only, not the Task's own check
            # A V2 selection over the argv bound splits, but its batches never overlap.
            modules = ["tests.test_%03d_%s" % (i, "x" * 200) for i in range(130)]
            self.plan.update(effective_tier="V2", selected_modules=modules, selected_ids=modules)
            running, most, lock = [0], [0], threading.Lock()
            def overlap():
                with lock:
                    running[0] += 1; most[0] = max(most[0], running[0])
                threading.Event().wait(0.2)
                with lock: running[0] -= 1
            _, process = self.run_validation(self.batched_runner(meet=overlap), stage="checkpoint", target_base="b" * 40)
        self.assertEqual(sum(1 for c in process.call_args_list if c.args[0][3:4] == ["-c"]), 2)
        self.assertEqual(most[0], 1); self.assertEqual(quick(process), {(True, "0"), (False, "0")})

    def test_one_failed_or_unrecorded_batch_fails_v1(self):
        """VERIFY-LITE-001: one bad batch fails the V1 and the other batches are still reported."""
        ids = ["tests.test_value.T.t%d" % i for i in range(6)]
        self.plan.update(selected_ids=ids)
        def failed(batch, record):
            if ids[4] not in batch: return 0
            record.update(passed=[i for i in batch if i != ids[4]], failed=[ids[4]], failures=1, successful=False)
            return 1
        def unrecorded(batch, record):
            return None if ids[4] in batch else 0
        for broken in (failed, unrecorded):
            with self.subTest(broken=broken.__name__), patch("baton.orchestrator.FAST_WORKERS", 3):
                result, _ = self.run_validation(self.batched_runner(broken), stage="in_progress", target_base="b" * 40)
                self.assertNotEqual(result[0]["exit_code"], 0)
                self.assertEqual(result[0]["planner"]["actual_status"], "failed")
                checks = [c for c in result[0]["planner"]["executed_checks"] if c["argv"][1:3] == ["-m", "unittest"]]
                self.assertEqual([c["exit_code"] == 0 for c in checks].count(True), 2)
                self.assertIn(ids[4], result[0]["planner"]["executed_checks"][-1]["output"])

    def test_a_v1_leaves_slow_tests_to_the_check_before_an_approval(self):
        """VERIFY-LITE-001 AC-06: the samples run, the rest is owed until a V2 or V3 that holds it passes."""
        from baton.orchestrator import SAMPLE_TESTS, settled_validation
        sample = next(i for i in SAMPLE_TESTS if i.startswith("tests.test_rd."))
        quick, slow = ["tests.test_value.T.t%d" % i for i in range(3)], ["tests.test_rd.RDTests.test_%d" % i for i in range(3)]
        stored = {"base_commit": "a" * 40, "metrics_run_id": "RUN-OFFLINE"}
        self.orchestrator.store.get = lambda task: {"result": stored}
        self.planner.inventory = lambda tree: {"modules": {"tests.test_rd": [sample, *slow], "tests.test_value": quick}}
        ran = lambda process: sorted(i for c in process.call_args_list if c.args[0][3:4] == ["-c"] for i in c.args[0][6:])
        def validate(stage="in_progress", broken=None):
            result, process = self.run_validation(self.batched_runner(broken), stage=stage, target_base="b" * 40)
            stored.update(settled_validation(result))
            return result[0]["planner"], ran(process)
        self.plan.update(selected_ids=[*quick, sample, *slow])
        plan, tests = validate()
        self.assertEqual((plan["actual_status"], plan["execution_complete"], tests), ("passed", True, sorted([*quick, sample])))
        self.assertEqual(plan["deferred"], {"tests": 3, "modules": ["tests.test_rd"]})
        self.assertEqual(stored["deferred_modules"], ["tests.test_rd"])
        # A later V1 that selects none of them still owes them, and so does a V2 that fails.
        self.plan.update(selected_ids=quick)
        plan, _ = validate()
        self.assertEqual(("deferred" in plan, stored["deferred_modules"]), (False, ["tests.test_rd"]))
        self.plan.update(effective_tier="V2", selected_modules=quick)
        validate("checkpoint", lambda batch, record: None)
        self.assertEqual(stored["deferred_modules"], ["tests.test_rd"])
        # The planner is told to add them, whatever the graph selects this time.
        validate("checkpoint")
        self.assertEqual(self.calls[-1][1]["required"], sorted([sample, *slow]))
        self.assertEqual(stored["deferred_modules"], [])
        validate("checkpoint")
        self.assertNotIn("required", self.calls[-1][1])
        # A test that failed last time runs, and nothing is left when nothing else would run.
        self.plan.update(effective_tier="V1", selected_ids=[*quick, *slow])
        failed = lambda *names, kind="tests": {"kind": kind, "names": list(names)}
        for failure, kept in ((failed(slow[1]), slow[1:2]), (failed("tests.test_rd.RDTests.setUpClass"), slow), (failed("tests.test_rd.setUpModule"), slow),
                              (failed("400 tests ef548e350f8acd90"), slow), (failed("unittest.loader._FailedTest.tests.test_x"), slow), (failed(), slow),
                              (failed("tests/test_rd.py", kind="review"), [])):
            for name in ("ladder_due", "last_failure"):
                with self.subTest(failure=failure, name=name):
                    stored.update({"ladder_due": None, "last_failure": None, name: failure})
                    self.assertEqual(validate()[1], sorted([*quick, *kept]))
        # A Task without steps has only the checks themselves.
        stored.update(last_failure=None); self.plan.update(selected_ids=slow, selected_modules=slow, effective_tier="V2")
        def fails(batch, record):
            record.update(passed=[i for i in batch if i != slow[2]], failed=[slow[2]], failures=1, successful=False); return 1
        stored["validation"], _ = self.run_validation(self.batched_runner(fails), stage="checkpoint", target_base="b" * 40)
        self.plan.update(effective_tier="V1", selected_ids=[*quick, *slow])
        self.assertEqual(validate()[1], sorted([*quick, slow[2]])); del stored["validation"]
        self.plan.update(selected_ids=slow)
        plan, tests = validate()
        self.assertEqual(("deferred" in plan, tests), (False, slow))

    def test_tests_that_cannot_run_inside_are_left_to_the_ci(self):
        """CHANGE-CHECK-001 AC-07: they do not run, they are counted, and they are never evidence for the whole suite."""
        from contextlib import contextmanager
        from baton import confine
        ids, unable = ["tests.test_a.T.t1", "tests.test_a.T.t2", "tests.test_b.T.t1", "tests.test_c.T.t1"], frozenset({"tests.test_a.T.t2", "tests.test_b.T.t1", "tests.test_x.T.t1"})
        self.plan.update(selected_ids=ids, selected_modules=["tests.test_a", "tests.test_b", "tests.test_c"], required_ids=ids, required_modules=["tests.test_b"])
        class Inside(confine.Confinement):
            def argv(self, argv): return list(argv)
        @contextmanager
        def checks(store, folder, stop): yield Inside(folder, self.root, "codex.exe")
        def validate(stage, tier, runner):
            self.plan.update(effective_tier=tier)
            with patch.object(confine, "checks", checks), patch.object(confine, "left_to_ci", return_value=unable) as listed:
                result, process = self.run_validation(runner, stage=stage, target_base="b" * 40)
            listed.assert_called_once_with(self.root, "b" * 40); return result[0], [c.args[0] for c in process.call_args_list]
        def recorded(argv, *args, **options):
            names = argv[6:] if argv[3:4] == ["-c"] else []
            done = [i for name in names for i in (ids if name in ids else [i for i in ids if i.startswith(name + ".")]) if i == name or name not in ids]
            return self.vtier_runner(done)(argv, *args, **options)
        for stage, tier in (("in_progress", "V1"), ("checkpoint", "V2")):
            with self.subTest(tier):
                first, commands = validate(stage, tier, recorded)
                self.assertEqual(sorted(i for argv in commands if argv[3:4] == ["-c"] for i in argv[6:]), ["tests.test_a.T.t1", "tests.test_c" if tier == "V2" else "tests.test_c.T.t1"])
                self.assertEqual((first["exit_code"], first["planner"]["actual_status"], first["planner"]["left_to_ci"]), (0, "passed", {"tests": 2, "modules": ["tests.test_a", "tests.test_b"]}))
        told = []; self.plan["direct_checks"] = []
        for changes, passes in (({"left_to_ci": sorted(unable)}, True), ({"left_to_ci": ids[1:3]}, True), ({"left_to_ci": ids[:1]}, False), ({"left_to_ci": []}, False), ({"left_to_ci": 3}, False), ({}, False), ({"left_to_ci": ids[1:3], "skipped": 1}, False)):
            def official(argv, *args, **options):
                if "--base" not in argv: return 0, "", "Ran 2 tests in 0.1s\nOK", None
                names = Path(argv[argv.index("--left-to-ci") + 1]); told.append(names.read_text(encoding="utf-8").split())
                self.assertFalse(names.is_relative_to(self.root / "temp"))  # a check can write there
                return 0, self.official_output(verified_evidence_eligible=False, **changes), "", None
            with self.subTest(changes): first = validate("task_complete", "V3", official)[0]; self.assertEqual(first["exit_code"] == 0, passes, first)
        self.assertEqual(told[0], sorted(unable))

    def test_the_real_planner_adds_what_is_owed(self):
        """Also without any answer of the graph: `choose` keeps every module of a required test in a V2."""
        from scripts import ci_plan
        inv = {"complete": True, "count": 3, "modules": {"tests.test_notify": ["tests.test_notify.T.a"], "tests.test_rd": ["tests.test_rd.T.a", "tests.test_rd.T.b"]}}
        inv["tests"] = {i: {"file": i.rsplit(".", 2)[0].replace(".", "/") + ".py"} for ids in inv["modules"].values() for i in ids}
        chosen = lambda required: ci_plan.choose("checkpoint", ["src/baton/notify.py"], inv, {"complete": False, "selected": []}, required)
        self.assertEqual((chosen(())["effective_tier"], chosen(())["selected_modules"]), ("V2", ["tests.test_notify"]))
        self.assertEqual(chosen(["tests.test_rd.T.a"])["selected_ids"], ["tests.test_notify.T.a", "tests.test_rd.T.a", "tests.test_rd.T.b"])

    def test_samples_are_checked_against_the_places_that_call_git(self):
        from baton.orchestrator import SAMPLE_TESTS, SLOW_TESTS
        from tests import git_sites
        for name in SAMPLE_TESTS:
            module, case, test = name.rsplit(".", 2)
            self.assertIn(module, SLOW_TESTS)
            self.assertTrue(callable(getattr(getattr(importlib.import_module(module), case), test, None)), name)
        sites = {"a": {"x", "y"}, "b": {"y", "z"}, "c": {"z"}}
        self.assertEqual(git_sites.missing(sites, ["a"]), {"z": "c"})
        self.assertEqual(git_sites.missing(sites, ["a", "c"]), {})
        self.assertIsNone(git_sites.missing(sites, ["a", "d"]))  # part of the suite proves nothing
        # The hook itself: a real call from the product, as this system reports it.
        from types import SimpleNamespace
        from baton.runtime import assert_no_external_assignment
        saved = dict(git_sites._state); seen = dict(git_sites._sites)
        start, _ = git_sites.watch(); start()
        try:
            with self.assertRaisesRegex(HarnessError, "git_operation_failed"):  # not a repository
                assert_no_external_assignment(SimpleNamespace(root=self.root), "TASK-NONE")
        finally:
            mine = git_sites._sites.pop(self.id(), set()); hooked = git_sites._state["hooked"]
            git_sites._state.update(saved, hooked=hooked); git_sites._sites.clear(); git_sites._sites.update(seen)
        self.assertEqual([place.split(":")[:2] for place in mine], [["rev-parse runtime.py", "assert_no_external_assignment"]])

    def slow_batches(self):
        """Two real 60 s tests that each leave a file when they start."""
        tests = self.root / "tests"
        tests.mkdir(exist_ok=True)
        (tests / "__init__.py").write_text("", encoding="utf-8")
        (tests / "test_slow.py").write_text(
            "import pathlib, time, unittest\n"
            "class S(unittest.TestCase):\n"
            "    def wait(self):\n"
            "        pathlib.Path(self._testMethodName).touch(); time.sleep(60)\n"
            "    test_a = test_b = wait\n", encoding="utf-8")
        self.plan.update(selected_ids=["tests.test_slow.S.test_a", "tests.test_slow.S.test_b"], direct_checks=[])
        self.task["validation"] = [{"argv": ["python", "-c", "pass"], "acs": ["AC1"]}]

    def test_a_stop_reaches_every_v1_batch(self):
        """VERIFY-LITE-001, real processes: a pause ends all running batches and is no pass."""
        import time
        self.slow_batches()
        started = time.monotonic()
        both = lambda: "pause" if all((self.root / n).exists() for n in ("test_a", "test_b")) else None
        with patch("baton.orchestrator.FAST_WORKERS", 2):
            result = self.orchestrator.validate(self.task, self.root, both, stage="in_progress", target_base="b" * 40)
        self.assertLess(time.monotonic() - started, 40)
        from baton.orchestrator import validation_stop_reason
        self.assertEqual(validation_stop_reason(result), "pause")
        self.assertNotEqual(result[0]["planner"]["actual_status"], "passed")

    def test_a_stop_returned_by_one_batch_ends_the_others(self):
        """VERIFY-LITE-001: a batch that hits its own time limit stops the running batch with the
        same reason, and the batches still waiting never start."""
        import time
        from baton.orchestrator import validation_stop_reason
        ids = ["tests.test_value.T.t%d_%s" % (i, "x" * 9000) for i in range(6)]
        self.plan.update(selected_ids=ids, direct_checks=[])
        started = []
        def run(argv, tree, text, timeout, stop, **kwargs):
            if argv[3:4] != ["-c"]: return (0, "", "Ran 2 tests in 0.1s\nOK", None)
            if stop(): return (-1, "", "", stop())
            started.append(argv[6])
            if ids[0] in argv: return (-1, "", "", "timeout")
            limit = time.monotonic() + 20
            while time.monotonic() < limit:
                if stop(): return (-1, "", "", stop())
                time.sleep(0.01)
            self.fail("the other batch was not stopped")
        with patch("baton.orchestrator.FAST_WORKERS", 2):
            result, _ = self.run_validation(run, stage="in_progress", target_base="b" * 40)
        self.assertLessEqual(len(started), 2)
        self.assertEqual(validation_stop_reason(result), "timeout")
        self.assertNotEqual(result[0]["planner"]["actual_status"], "passed")

    def test_planner_tests_use_git_without_its_launcher(self):
        install = self.root / "Git"
        for name in ("cmd", "ucrt64/bin"):
            (install / name).mkdir(parents=True); (install / name / "git.exe").touch()
        with patch("baton.orchestrator.shutil.which", return_value=str(install / "cmd/git.exe")), patch.dict(os.environ, {"PATH": "original"}):
            _, process = self.run_validation(stage="in_progress", target_base="b" * 40)
        paths = [call.kwargs["env_overrides"].get("PATH") for call in process.call_args_list if call.args[0][3:4] == ["-c"]]
        self.assertTrue(paths)
        self.assertEqual(set(paths), {os.pathsep.join([str(install / "ucrt64/bin"), "original"])})

    def test_an_error_or_ctrl_c_ends_every_v1_batch(self):
        """VERIFY-LITE-001, real processes: neither an error in one batch's stop check nor
        Ctrl+C in the waiting thread leaves the other batches running."""
        import threading
        import time
        from concurrent.futures import wait as real_wait
        self.slow_batches()
        both = lambda: all((self.root / n).exists() for n in ("test_a", "test_b"))
        raised = []
        def broken_stop():
            if threading.current_thread() is not threading.main_thread() and both() and not raised:
                raised.append(1)
                raise HarnessError("storage_unavailable")
        def interrupted_wait(futures, timeout=None):
            if both(): raise KeyboardInterrupt
            return real_wait(futures, timeout=timeout)
        for stop, wait, error in ((broken_stop, real_wait, HarnessError), (lambda: None, interrupted_wait, KeyboardInterrupt)):
            with self.subTest(error=error.__name__):
                for name in ("test_a", "test_b"): (self.root / name).unlink(missing_ok=True)
                started = time.monotonic()
                with patch("baton.orchestrator.FAST_WORKERS", 2), patch("baton.orchestrator.wait", wait):
                    with self.assertRaises(error):
                        self.orchestrator.validate(self.task, self.root, stop, stage="in_progress", target_base="b" * 40)
                self.assertLess(time.monotonic() - started, 40)

    def test_validation_status_separates_not_run_from_passed(self):
        """CI-VTIER-001 re-review N04: validation_passed is "no check failed"; whether the
        planner's tests ran is validation_status (not_run is never test evidence)."""
        from baton.orchestrator import validation_status
        self.plan.update(selected_ids=[])
        result, _ = self.run_validation(stage="in_progress", target_base="b" * 40)
        self.assertTrue(all(c["exit_code"] == 0 for c in result))
        self.assertEqual(validation_status(result), "not_run")
        self.plan.update(selected_ids=["tests.test_value.T.test_value"])
        result, _ = self.run_validation(self.vtier_runner(["tests.test_value.T.test_value"]),
                                        stage="in_progress", target_base="b" * 40)
        self.assertEqual(validation_status(result), "passed")
        self.assertIsNone(validation_status([{"exit_code": 0}]))
        self.assertEqual(validation_status([{"planner": {"actual_status": "odd"}}]), "failed")

    def test_vtier_required_tests_must_actually_run(self):
        """CI-VTIER-001 review P1: a required test or required regression module that did
        not run (e.g. emptied by load_tests) fails a V1/V2 even when the totals look fine."""
        self.plan.update(effective_tier="V2", required_ids=["tests.test_value.T.test_value"],
                         required_modules=["tests.test_guard"], selected_modules=["tests.test_guard", "tests.test_value"])
        result, _ = self.run_validation(self.vtier_runner(["tests.test_value.T.test_value"]),
                                        stage="checkpoint", target_base="b" * 40)
        self.assertNotEqual(result[0]["exit_code"], 0)
        check = result[0]["planner"]["executed_checks"][-1]
        self.assertEqual(check["argv"], ["required_tests_executed"])
        self.assertIn("tests.test_guard", check["output"])
        self.assertEqual(result[0]["planner"]["actual_status"], "failed")
        ok, _ = self.run_validation(self.vtier_runner(["tests.test_value.T.test_value", "tests.test_guard.T.test_guard"]),
                                    stage="checkpoint", target_base="b" * 40)
        self.assertEqual(ok[0]["exit_code"], 0)
        self.plan.update(required_ids=["tests.test_value.T.test_missing"], required_modules=[])
        missing, _ = self.run_validation(self.vtier_runner(["tests.test_value.T.test_value"]),
                                         stage="checkpoint", target_base="b" * 40)
        self.assertNotEqual(missing[0]["exit_code"], 0)

    def test_vtier_v1_without_tests_is_not_run_and_planner_checks_use_total_time(self):
        """CI-VTIER-001 review P2: a V1 that ran no test reports not_run (not passed), and a
        planner unittest run is bounded by the Task's remaining total time, not 300 s."""
        self.plan.update(selected_ids=[])
        result, process = self.run_validation(lambda *a, **k: (0, "", "Ran 1 test in 0.1s\nOK", None),
                                              stage="in_progress", target_base="b" * 40)
        self.assertEqual(result[0]["planner"]["actual_status"], "not_run")
        self.plan.update(selected_ids=["tests.test_value.T.test_value"])
        _, process = self.run_validation(self.vtier_runner(["tests.test_value.T.test_value"]),
                                         stage="in_progress", target_base="b" * 40)
        timeouts = [c.args[3] for c in process.call_args_list]
        self.assertEqual(timeouts[0], 300)  # declared check keeps its limit
        self.assertGreater(timeouts[1], 300)  # planner unittest uses the remaining total (1200 s)
        limits = [c.kwargs.get("limit") for c in process.call_args_list]
        self.assertEqual(limits, [None, self.task["execution"]["total_timeout_seconds"]])  # and may exceed an hour

    def test_vtier_previous_failed_official_v3_is_an_outside_failure(self):
        """CI-VTIER-001 review P2: after a failed official V3, the planner is told about the
        unresolved outside-scope failure (and therefore plans V3)."""
        failed = [{"planner": {"effective_tier": "V3", "actual_status": "failed"}}]
        self.orchestrator.store.get = lambda task: {"result": {"base_commit": "a" * 40, "validation": failed}}
        self.run_validation(self.vtier_runner(["tests.test_value.T.test_value"]), stage="in_progress", target_base="b" * 40)
        self.assertIs(self.calls[-1][1].get("outside_failures"), True)
        self.orchestrator.store.get = lambda task: {"result": {"base_commit": "a" * 40, "validation": []}}
        self.run_validation(self.vtier_runner(["tests.test_value.T.test_value"]), stage="in_progress", target_base="b" * 40)
        self.assertNotIn("outside_failures", self.calls[-1][1])

    def test_v1_direct_and_selected_checks_preserve_declared_ac_checks(self):
        result, process = self.run_validation(stage="in_progress", target_base="b" * 40)
        self.assertEqual(self.calls[0][0], self.root)
        self.assertEqual({key: value for key, value in self.calls[0][1].items() if key != "should_stop"},
                         {"base": "b" * 40, "stage": "in_progress"})
        self.assertTrue(callable(self.calls[0][1]["should_stop"]))
        self.assertEqual(len(result), len(self.task["validation"]))
        feedback = result[0]["planner"]["executed_checks"]
        self.assertEqual(len(feedback), 3)  # direct file, selected unittest, required-tests check
        self.assertEqual(feedback[-1]["argv"], ["required_tests_executed"])
        self.assertEqual(feedback[0]["test_count"], 0)
        self.assertEqual(feedback[0]["acs"], [])
        self.assertEqual(result[0]["acs"], ["AC1"])
        self.assertTrue(all(check["exit_code"] == 0 for check in result))
        self.assertTrue(all(not check["planner"]["final_evidence_eligible"] for check in result))
        self.assertEqual(process.call_count, 2)
        self.assertEqual(process.call_args_list[0].args[3], 300)
        task, action, event = self.observations[-1]
        self.assertEqual((task, action), ("TASK-OFFLINE", "record_ci_validation"))
        self.assertEqual((event["stage"], event["status"], event["requested_level"], event["effective_level"]),
                         ("in_progress", "passed", 1, 1))
        self.assertEqual(event["coverage_state"], "partial")
        self.assertIsNone(event["graph_seconds"])

    def test_failed_direct_check_or_executed_test_makes_fast_fail(self):
        (self.root / "value.py").write_text("invalid !!!\n", encoding="utf-8")
        result, _ = self.run_validation(stage="in_progress")
        self.assertNotEqual(result[0]["exit_code"], 0)
        result, _ = self.run_validation(lambda *a, **k: (1, "", "Ran 2 tests\nFAILED (failures=1)", None), stage="in_progress")
        self.assertTrue(any(c["exit_code"] != 0 for c in result))

    def test_no_checks_not_run_never_pass(self):
        self.task["validation"] = []
        self.plan.update(selected_ids=[], direct_checks=[])
        with self.assertRaisesRegex(HarnessError, "validation_not_run"):
            self.run_validation(stage="in_progress")
        self.assertEqual(self.observations[-1][2]["status"], "not_run")

    def test_v2_uses_same_planner_and_base_sdd_preserving_commands(self):
        self.plan.update(effective_tier="V2", direct_checks=[])
        result, process = self.run_validation(stage="checkpoint")
        self.assertEqual(self.calls[0][1]["stage"], "checkpoint")
        self.assertEqual(result[0]["argv"], self.task["validation"][0]["argv"])
        self.assertIn(str(self.root / "scripts/check_sdd.py"), process.call_args_list[-1].args[0])
        self.assertEqual(process.call_args_list[-1].args[0][-2:], ["--base", "a" * 40])

    def official_output(self, **changes):
        value = dict(status="PASS", scope="offline_tests_only", tests_run=5, failures=0, errors=0,
                     skipped=0, expected_failures=0, verified_evidence_eligible=True,
                     suite_execution="executed", suite_fingerprint="e" * 64, executed_tests=5,
                     reused_test_count=None, source_evidence=[], reuse_decision="not_requested", equality_checks={})
        value.update(changes)
        if "tests_run" in changes and "executed_tests" not in changes and value["suite_execution"] == "executed":
            value["executed_tests"] = value["tests_run"]
        return json.dumps(value)

    def v3_argv(self):
        # CI-OPT-001 2026-11-19: no reuse/observation options (the separated feature is off).
        return [sys.executable, "-X", "utf8", str(self.root / "scripts/verify_environment.py"), "--base", "a" * 40]

    def test_an_official_run_shows_which_tests_failed_or_that_its_record_is_missing(self):
        """SELECT-001: only for a Task with steps, and an unreadable record never counts against the model."""
        from baton import ladder
        self.plan.update(effective_tier="V3", direct_checks=[])
        text = "FAIL: test_a (tests.test_x.X.test_a)\n\nRan 5 tests in 0.1s\n\nFAILED (failures=1)\n"
        failed = self.official_output(status="FAIL", failures=1, verified_evidence_eligible=False)
        def runner(official):
            def run(argv, *args, **kw):
                return (1, official, text, None) if "--base" in argv else (1, "", text, None)
            return run
        result, _ = self.run_validation(runner(failed)); self.assertFalse({"failures", "record_unreadable"} & set(result[0]["planner"]["executed_checks"][-1]))
        self.task["execution"]["ladder"] = [{"provider": "codex", "model": "m"}]
        result, _ = self.run_validation(runner(failed)); official = result[0]["planner"]["executed_checks"][-1]
        self.assertEqual((official["failures"], official["failed_tests"]), (1, ["tests.test_x.X.test_a"]))
        self.assertEqual(ladder.verdict(result), ({"kind": "tests", "names": ["tests.test_x.X.test_a"]}, None))
        result, _ = self.run_validation(runner(self.official_output(status="FAIL", failures=2)))
        self.assertEqual(result[0]["planner"]["executed_checks"][-1]["failed_tests"], [])
        for broken in ("", "{", self.official_output(failures="1"), self.official_output(suite_execution="odd")):
            with self.subTest(broken=broken[:20]):
                result, _ = self.run_validation(runner(broken)); self.assertEqual(ladder.verdict(result), (None, "validation_record_unreadable"))

    def test_v3_reused_suite_is_recorded_without_counting_as_new_run(self):
        """CI-OPT-001-AC-12 rev5: a reused suite keeps evidence counts but executed_test_count is only what ran."""
        self.plan.update(effective_tier="V3", direct_checks=[])
        refs = ["run:run-1", "commit:" + "c" * 40, "evidence:" + "d" * 64]
        reused = self.official_output(tests_run=5, suite_execution="reused", executed_tests=0, reused_test_count=5,
                                      source_evidence=refs, reuse_decision="accepted",
                                      equality_checks={"files": "equal"})
        def runner(argv, *args, **kw):
            if "--base" in argv: return 0, reused, "", None
            return 0, "", "Ran 2 tests\nOK", None
        result, _ = self.run_validation(runner)
        self.assertEqual(result[0]["exit_code"], 0)
        official = result[0]["planner"]["executed_checks"][-1]
        self.assertEqual((official["test_count"], official["suite"]["suite_execution"]), (5, "reused"))
        event = self.observations[-1][2]
        self.assertEqual((event["status"], event["suite_execution"], event["executed_test_count"], event["reused_test_count"]),
                         ("passed", "reused", 0, 5))
        self.assertEqual((event["reuse_decision"], event["source_evidence"]), ("accepted", refs))
        self.check_reuse_off_summary_is_judged_by_the_executed_suite()

    def check_reuse_off_summary_is_judged_by_the_executed_suite(self):
        """CI-OPT-001 2026-11-19: the default V3 caller passes no reuse option, and the
        verifier's reuse-off summary (reuse_decision not_configured, no fingerprint) is
        accepted only on the executed suite's own nonzero/no-skip success."""
        self.plan.update(effective_tier="V3", direct_checks=[])
        off = dict(suite_fingerprint=None, reuse_decision="not_configured")
        def runner_for(summary):
            def runner(argv, *args, **kw):
                if "--base" in argv: return 0, summary, "", None
                return 0, "", "Ran 2 tests\nOK", None
            return runner
        result, process = self.run_validation(runner_for(self.official_output(**off)))
        self.assertEqual(process.call_args_list[-1].args[0], self.v3_argv())
        for option in ("--evidence-dir", "--lock-home", "--readset-out", "--enable-suite-reuse"):
            self.assertNotIn(option, process.call_args_list[-1].args[0])
        self.assertEqual(result[0]["exit_code"], 0)
        event = self.observations[-1][2]
        self.assertEqual((event["status"], event["suite_execution"], event["suite_fingerprint"],
                          event["reuse_decision"], event["executed_test_count"], event["reused_test_count"]),
                         ("passed", "executed", None, "not_configured", 5, None))
        for changes in (dict(status="FAIL"), dict(failures=1), dict(skipped=1), dict(expected_failures=1),
                        dict(tests_run=0), dict(verified_evidence_eligible=False), dict(suite_fingerprint="e" * 64),
                        dict(suite_execution="reused", executed_tests=0, reused_test_count=5,
                             source_evidence=["run:run-1", "commit:" + "c" * 40, "evidence:" + "d" * 64])):
            with self.subTest(changes=changes):
                result, _ = self.run_validation(runner_for(self.official_output(**{**off, **changes})))
                self.assertNotEqual(result[0]["exit_code"], 0)
                self.assertEqual(self.observations[-1][2]["status"], "failed")

    def test_v3_executed_suite_event_and_malformed_suite_fail_closed(self):
        self.plan.update(effective_tier="V3", direct_checks=[])
        def runner_for(summary):
            def runner(argv, *args, **kw):
                if "--base" in argv: return 0, summary, "", None
                return 0, "", "Ran 2 tests\nOK", None
            return runner
        self.run_validation(runner_for(self.official_output()))
        event = self.observations[-1][2]
        self.assertEqual((event["suite_execution"], event["suite_fingerprint"], event["executed_test_count"]),
                         ("executed", "e" * 64, 5))
        bad = [dict(suite_execution=None), dict(suite_fingerprint="short"), dict(executed_tests=4),
               dict(suite_execution="reused", reused_test_count=None), dict(suite_execution="executed", reuse_decision="accepted"),
               dict(suite_execution="reused", executed_tests=0, reused_test_count=5, reuse_decision="accepted", source_evidence=["x"]),
               dict(equality_checks={"files": "maybe"}), dict(suite_execution="not_run")]
        for changes in bad:
            with self.subTest(changes=changes):
                result, _ = self.run_validation(runner_for(self.official_output(**changes)))
                self.assertNotEqual(result[0]["exit_code"], 0)
                event = self.observations[-1][2]
                self.assertEqual(event["status"], "failed")
                self.assertIn(event["suite_execution"], {"not_run", "executed", "reused"})

    def test_default_v3_actual_target_base_full_budget_and_accounting(self):
        self.plan.update(effective_tier="V3", direct_checks=[])
        def runner(argv, *args, **kw):
            if "--base" in argv: return 0, self.official_output(), "", None
            return 0, "", "Ran 2 tests\nOK", None
        result, process = self.run_validation(runner)
        self.assertEqual(self.calls[0][1]["stage"], "task_complete")
        call = process.call_args_list[-1]
        self.assertEqual(call.args[0], self.v3_argv())
        self.assertEqual(call.args[1], self.root)
        self.assertGreater(call.args[3], 1100)
        self.assertLessEqual(call.args[3], 1200)
        self.assertEqual(len(result), len(self.task["validation"]))
        official = result[0]["planner"]["executed_checks"][-1]
        self.assertEqual(official["test_count"], 5)
        self.assertEqual(official["acs"], [])
        self.assertEqual(result[0]["test_count"], 2)
        self.assertTrue(result[0]["planner"]["execution_complete"])
        self.assertEqual(self.observations[-1][2]["coverage_state"], "complete")

    def test_zero_exit_with_cancel_or_timeout_never_records_full_success(self):
        self.plan.update(effective_tier="V3", direct_checks=[])
        for reason in ("cancel", "timeout", "pause"):
            with self.subTest(reason=reason):
                result, process = self.run_validation(
                    lambda *a, **kw: (0, "", "Ran 2 tests\nOK", reason))
                self.assertEqual(process.call_count, 1)
                self.assertFalse(any("--base" in c.args[0] for c in process.call_args_list))
                self.assertNotEqual(result[0]["exit_code"], 0)
                self.assertEqual(result[0]["stop_reason"], reason)
                self.assertFalse(result[0]["planner"]["execution_complete"])
                event = self.observations[-1][2]
                self.assertEqual(event["status"], "failed")
                self.assertEqual(event["coverage_state"], "partial")

    def test_cancel_on_final_official_process_is_partial_despite_success_summary(self):
        self.plan.update(effective_tier="V3", direct_checks=[])
        def runner(argv, *args, **kw):
            if "--base" in argv: return 0, self.official_output(), "", "cancel"
            return 0, "", "Ran 2 tests\nOK", None
        result, process = self.run_validation(runner)
        self.assertEqual(process.call_count, 2)
        self.assertNotEqual(result[0]["exit_code"], 0)
        self.assertFalse(result[0]["planner"]["execution_complete"])
        self.assertEqual(self.observations[-1][2]["status"], "failed")
        self.assertEqual(self.observations[-1][2]["coverage_state"], "partial")

    def test_official_zero_skip_fail_missing_summary_are_failure(self):
        self.plan.update(effective_tier="V3", direct_checks=[])
        for summary in (self.official_output(tests_run=0), self.official_output(skipped=1),
                        self.official_output(status="FAIL"), self.official_output(verified_evidence_eligible=False),
                        "Ran 5 tests\nOK"):
            result, _ = self.run_validation(lambda *a, **k: (0, summary, "", None))
            self.assertNotEqual(result[-1]["exit_code"], 0)

    def test_stop_and_state_change_invalidate_no_summary_success(self):
        result, process = self.run_validation(stop=lambda: "cancel")
        self.assertTrue(any(c["exit_code"] != 0 for c in result))
        self.assertEqual(process.call_count, 0)
        def changed(*a, **kw):
            self.state["tracked"] = "changed"
            return 0, "", "Ran 2 tests\nOK", None
        result, _ = self.run_validation(changed)
        self.assertTrue(all(c["exit_code"] != 0 for c in result))
        self.assertEqual(result[-1]["stop_reason"], "validation_state_changed")

    def test_bootstrap_failure_and_foreign_root_generic_behavior(self):
        self.planner.plan = lambda *a, **kw: (_ for _ in ()).throw(ValueError("never leak diagnostics"))
        with self.assertRaisesRegex(HarnessError, "validation_planner_failed"): self.run_validation()
        self.planner.baton_root = lambda tree: False
        result, process = self.run_validation()
        self.assertEqual(len(result), 1)
        self.assertNotIn("planner", result[0])
        self.assertEqual(result[0]["acs"], ["AC1"])
        self.assertEqual(process.call_args.args[3], 300)

    def test_plan_identity_changed_before_execution_runs_no_checks(self):
        def changed_plan(*args, **kwargs):
            result = self.make_plan(*args, **kwargs)
            self.state["tracked"] = "changed-between-plan-and-execution"
            return result
        self.planner.plan = changed_plan
        with patch("baton.execution.run_process") as process:
            with self.assertRaisesRegex(HarnessError, "validation_state_changed"):
                self.orchestrator.validate(self.task, self.root, lambda: None, stage="in_progress")
        process.assert_not_called()
        self.assertEqual(self.observations, [])

    def test_evidence_checks_keep_one_result_per_declared_check_and_nonzero_acs(self):
        from baton.evidence import _checks
        self.plan.update(effective_tier="V3", direct_checks=[])
        task = {**self.task, "acceptance_criteria": ["AC1"]}
        def runner(argv, *a, **kw):
            if "--base" in argv: return 0, self.official_output(), "", None
            return 0, "", "Ran 2 tests\nOK", None
        with patch("baton.execution.run_process", side_effect=runner):
            checks = _checks(self.orchestrator.store, {"task": task}, self.root)
        self.assertEqual(len(checks), 1)
        self.assertEqual(checks[0]["test_count"], 2)
        self.assertEqual(checks[0]["acs"], ["AC1"])

    def test_final_evidence_rejects_zero_exit_timeout_before_official_v3(self):
        from baton.evidence import _checks
        self.plan.update(effective_tier="V3", direct_checks=[])
        task = {**self.task, "acceptance_criteria": ["AC1"]}
        with patch("baton.execution.run_process", return_value=(0, "", "Ran 2 tests\nOK", "timeout")) as process:
            with self.assertRaisesRegex(HarnessError, "evidence_validation_failed"):
                _checks(self.orchestrator.store, {"task": task}, self.root)
        self.assertEqual(process.call_count, 1)
        self.assertNotIn("--base", process.call_args.args[0])
        self.assertEqual(self.observations[-1][2]["status"], "failed")

    def test_direct_only_feedback_keeps_not_run_observation_and_unqueried_graph(self):
        task = {**self.task, "validation": [{"argv": ["python", "--version"], "acs": []}]}
        plan = self.make_plan(self.root, base="a" * 40, stage="in_progress")
        plan["selected_ids"] = []
        plan["graph"]["state"] = "not_run"
        results = [{"exit_code": 0, "test_count": 0, "planner": {
            "actual_status": "passed", "execution_complete": True,
            "executed_checks": [{"exit_code": 0, "test_count": 0}]}}]
        self.orchestrator._record_ci_observation(task, self.root, self.planner, plan, results, 0.1)
        event = self.observations[-1][2]
        self.assertEqual(event["status"], "not_run")
        self.assertEqual(event["executed_test_count"], 0)
        self.assertEqual((event["freshness"], event["coverage"]), ("not_run", "not_run"))


class PlannerUnavailableTests(unittest.TestCase):
    """Absent, broken or disagreeing controller policy fails closed for BATON.

    Fake/synthetic trees and a copied package layout only; no official verifier,
    no model, CBM or network.
    """
    MARKERS = ("src/baton/orchestrator.py", "scripts/verify_environment.py",
               "scripts/check_sdd.py", "docs/sdd/traceability.json")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.task = {"task_id": "TASK-OFFLINE", "acceptance_criteria": ["AC1"],
                     "validation": [{"argv": ["python", "-m", "unittest", "tests.test_value"], "acs": ["AC1"]}],
                     "execution": {"timeout_seconds": 60, "total_timeout_seconds": 120}}
        store = type("Store", (), {"get": lambda self, task: {"result": {"base_commit": "a" * 40}}})()
        self.orchestrator = Orchestrator(store, providers={})

    def tree(self, name, *, markers=MARKERS, project='[project]\nname = "baton-ai"\n'):
        root = self.base / name
        for marker in markers:
            (root / marker).parent.mkdir(parents=True, exist_ok=True)
            (root / marker).write_text("# marker\n", encoding="utf-8")
        root.mkdir(parents=True, exist_ok=True)
        if project is not None:
            (root / "pyproject.toml").write_text(project, encoding="utf-8")
        return root

    def validate(self, root, planner=None):
        with patch("baton.orchestrator.validation_planner", return_value=planner), \
             patch("baton.execution.run_process", return_value=(0, "", "Ran 1 test in 0.1s\nOK", None)) as process:
            return self.orchestrator.validate(self.task, root, lambda: None), process

    def test_identity_detector_is_positive_bounded_and_marks_unknown(self):
        from baton.orchestrator import baton_development_root as detect
        self.assertIs(detect(self.tree("baton")), True)
        self.assertIs(detect(self.tree("generic", markers=(), project='[project]\nname = "jipdam"\n')), False)
        self.assertIs(detect(self.tree("other-name", project='[project]\nname = "jipdam"\n')), False)
        self.assertIs(detect(self.tree("partial", markers=self.MARKERS[:2])), False)
        for name, project in (("missing", None), ("invalid", "[project\n"), ("nonstring", "[project]\nname = 3\n"),
                              ("noname", "[tool.x]\ny = 1\n")):
            with self.subTest(name=name):
                self.assertIsNone(detect(self.tree(name, project=project)))
        big = self.tree("big", project="#" * (256 * 1024 + 1))
        self.assertIsNone(detect(big))
        deep = self.tree("deep", project='[project]\nname = ' + '[' * 2000 + '0' + ']' * 2000)
        self.assertIsNone(detect(deep))

    def test_absent_planner_blocks_baton_and_unknown_identity_without_running_checks(self):
        for root in (self.tree("baton"), self.tree("unknown", project="[project\n")):
            with self.subTest(root=root.name):
                with self.assertRaisesRegex(HarnessError, "validation_planner_unavailable"):
                    self.validate(root)

    def test_absent_planner_keeps_generic_declared_only_validation(self):
        for root in (self.tree("generic", markers=(), project=None),
                     self.tree("named-other", project='[project]\nname = "jipdam"\n'),
                     self.tree("partial", markers=self.MARKERS[:1])):
            rejecting = type("Planner", (), {"baton_root": lambda self, tree: False})()
            for planner in (None, rejecting):
                with self.subTest(root=root.name, planner_present=planner is not None):
                    result, process = self.validate(root, planner)
                    self.assertEqual(process.call_count, 1)
                    self.assertEqual([r["exit_code"] for r in result], [0])
                    self.assertNotIn("planner", result[0])

    def test_present_planner_blocks_unknown_or_disagreeing_baton_identity(self):
        rejecting = type("Planner", (), {"baton_root": lambda self, tree: False})()
        for name, project in (("invalid", "[project\n"), ("missing", None),
                              ("disagreeing", '[project]\nname = "baton-ai"\n')):
            root = self.tree(name, project=project)
            with self.subTest(name=name), \
                 patch("baton.orchestrator.validation_planner", return_value=rejecting), \
                 patch("baton.execution.run_process") as process:
                with self.assertRaisesRegex(HarnessError, "validation_planner_failed"):
                    self.orchestrator.validate(self.task, root, lambda: None)
                process.assert_not_called()

    def test_interrupted_policy_import_is_not_cached_and_next_load_can_succeed(self):
        import baton.orchestrator as controller
        directory = self.base / "lib" / "scripts"
        directory.mkdir(parents=True)
        fake_source = self.base / "lib" / "site-packages" / "baton" / "orchestrator.py"
        name = "_baton_validation_" + controller.digest(str(directory))[:12] + ".ci_plan"
        self.addCleanup(sys.modules.pop, name, None)
        for exception in (KeyboardInterrupt, SystemExit):
            with self.subTest(exception=exception.__name__), patch.object(controller, "__file__", str(fake_source)):
                (directory / "ci_plan.py").write_text(
                    "baton_root = lambda root: False\nraise " + exception.__name__ + "\n", encoding="utf-8")
                with self.assertRaises(exception):
                    controller.validation_planner()
                self.assertNotIn(name, sys.modules)
                (directory / "ci_plan.py").write_text("loaded = True\n", encoding="utf-8")
                self.assertTrue(controller.validation_planner().loaded)
                sys.modules.pop(name)

    def test_final_evidence_rejects_baton_candidate_when_planner_absent(self):
        from baton.evidence import _checks
        root = self.tree("baton")
        with patch("baton.orchestrator.validation_planner", return_value=None), \
             patch("baton.execution.run_process", return_value=(0, "", "Ran 1 test in 0.1s\nOK", None)) as process:
            with self.assertRaisesRegex(HarnessError, "validation_planner_unavailable"):
                _checks(self.orchestrator.store, {"task": self.task}, root)
        self.assertEqual(process.call_count, 0)

    def test_packaged_layout_absent_and_broken_controller_in_real_process(self):
        # Copy the package as a non-editable install would: no repository scripts/.
        import shutil
        source = Path(__file__).resolve().parents[1] / "src" / "baton"
        site = self.base / "lib" / "site-packages"
        shutil.copytree(source, site / "baton", ignore=shutil.ignore_patterns("__pycache__"))
        baton_root, generic = self.tree("baton"), self.tree("generic", markers=(), project=None)
        program = (
            "import json, sys\n"
            "from pathlib import Path\n"
            "import baton.orchestrator as o\n"
            "from baton.contracts import HarnessError\n"
            "from baton import confine, skills; confine.is_on = lambda store: False; skills.user_places = lambda: []\n"
            "store = type('S', (), {'get': lambda self, t: {'result': {'base_commit': 'a' * 40}}})()\n"
            "task = {'task_id': 'T', 'validation': [{'argv': [sys.executable, '-c', 'pass'], 'acs': []}],\n"
            "        'execution': {'timeout_seconds': 30, 'total_timeout_seconds': 60}}\n"
            "out = {}\n"
            "for label in sys.argv[1:]:\n"
            "    tree = Path(label)\n"
            "    try:\n"
            "        out[tree.name] = [r['exit_code'] for r in o.Orchestrator(store, providers={}).validate(task, tree, lambda: None)]\n"
            "    except HarnessError as exc:\n"
            "        out[tree.name] = str(exc)\n"
            "out['cached'] = any(n.endswith('.ci_plan') for n in sys.modules)\n"
            "print(json.dumps(out))\n")
        env = {**os.environ, "PYTHONPATH": str(site), "PYTHONDONTWRITEBYTECODE": "1"}

        def run():
            completed = subprocess.run([sys.executable, "-X", "utf8", "-c", program, str(baton_root), str(generic)],
                                       capture_output=True, text=True, env=env, cwd=self.base, timeout=60)
            self.assertEqual(completed.returncode, 0, completed.stderr[-2000:])
            return json.loads(completed.stdout.strip().splitlines()[-1])

        absent = run()
        self.assertEqual(absent["baton"], "validation_planner_unavailable")
        self.assertEqual(absent["generic"], [0])
        # Broken/unloadable controller policy: fail closed for every target, never cached.
        (self.base / "lib" / "scripts").mkdir()
        (self.base / "lib" / "scripts" / "ci_plan.py").write_text("raise RuntimeError('broken policy')\n", encoding="utf-8")
        broken = run()
        self.assertEqual(broken["baton"], "validation_planner_unavailable")
        self.assertEqual(broken["generic"], "validation_planner_unavailable")
        self.assertFalse(broken["cached"])


class ManagedHarnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "tests").mkdir()
        (self.root / "tests/test_value.py").write_text("import unittest\nclass ValueTest(unittest.TestCase):\n def test_value(self): self.assertTrue(True)\n", encoding="utf-8")
        (self.root / ".gitignore").write_text(".local_runtime/\n__pycache__/\nignored/\n", encoding="utf-8")
        commit_fixture(self.root, ("user.email", "offline@example.invalid"), ("user.name", "Offline test"))
        self.store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)
        self.body = {"task_id": "TASK-ONE", "objective": "Offline acceptance fixture", "scope": {"allowed_paths": ["tests"], "forbidden_paths": []},
                     "acceptance_criteria": ["AC1"], "validation": [{"argv": ["python", "-m", "unittest", "discover", "-s", "tests"], "acs": ["AC1"]}],
                     "execution": {"preferred_provider": "mock", "fallback_provider": "mock", "timeout_seconds": 30, "total_timeout_seconds": 120}}
        self.store.create(self.body)

    def runner(self, provider=None): return Orchestrator(self.store, {"mock": provider or MockProvider()})

    def test_persistence_management_and_approval(self):
        self.assertEqual(self.store.create(self.body)["state"], "READY")
        bad = deepcopy(self.body); bad["objective"] = "changed"
        with self.assertRaisesRegex(HarnessError, "task_id_conflict"): self.store.create(bad)
        self.store.configure("TASK-ONE", priority="high")
        result = self.runner().run("TASK-ONE")
        self.assertEqual(result["state"], "REVIEW_REQUIRED")
        self.assertTrue(result["result"]["validation_passed"])
        self.assertEqual(git(self.root, "status", "--porcelain").strip(), "")
        reopened = ManagedStore(self.store.directory, self.root)
        with self.assertRaisesRegex(HarnessError, "independent_review_required"):
            reopened.approve("TASK-ONE", "operator")
        self.assertEqual(reopened.get("TASK-ONE")["state"], "REVIEW_REQUIRED")
        self.assertTrue((self.store.directory / "reports/TASK-ONE.json").exists())
        self.assertTrue((self.store.directory / "events.jsonl").exists())

    def test_worker_uses_v1_and_checkpoint_cli_does_not_complete_task(self):
        stages = []
        original = Orchestrator.validate
        def capture(runner, task, tree, stop, **kwargs):
            stages.append(kwargs.get("stage", "task_complete"))
            return original(runner, task, tree, stop, **kwargs)
        with patch.object(Orchestrator, "validate", capture):
            result = self.runner().run("TASK-ONE")
            self.assertEqual(result["state"], "REVIEW_REQUIRED")
            with redirect_stdout(io.StringIO()) as out:
                code = main(["--state-dir", ".local_runtime/harness-managed", "validate", "--task", "TASK-ONE",
                             "--stage", "checkpoint"], workspace=self.root)
            checkpoint = json.loads(out.getvalue())
            self.assertEqual(code, 0)
            self.assertEqual(checkpoint["state"], "REVIEW_REQUIRED")
            with redirect_stdout(io.StringIO()) as out:  # CI-VTIER-001 AC-05: managed CLI V1
                code = main(["--state-dir", ".local_runtime/harness-managed", "validate", "--task", "TASK-ONE",
                             "--stage", "in_progress"], workspace=self.root)
            fast = json.loads(out.getvalue())
            self.assertEqual(code, 0)
            self.assertEqual(fast["state"], "REVIEW_REQUIRED")
            with redirect_stdout(io.StringIO()) as out:
                code = main(["--state-dir", ".local_runtime/harness-managed", "validate", "--task", "TASK-ONE"],
                            workspace=self.root)
            final = json.loads(out.getvalue())
            self.assertEqual(code, 0)
            self.assertEqual(final["state"], "REVIEW_REQUIRED")
        self.assertEqual(stages, ["in_progress", "checkpoint", "in_progress", "task_complete"])

    def test_v1_worker_writes_a_bounded_metrics_event_without_finishing_task(self):
        from scripts import ci_plan
        identity = {"state": "fixed", "head": git(self.root, "rev-parse", "HEAD").strip()}
        plan = {"requested_tier": "V1", "effective_tier": "V1", "selected_ids": ["tests.test_value.ValueTest.test_value"],
                "direct_checks": [], "final_evidence_eligible": False, "execution_status": "NOT_RUN",
                "stage": "in_progress", "target_base": git(self.root, "rev-parse", "HEAD").strip(),
                "code_identity": dict(identity),
                "task_ids": ["TASK-ONE"], "acs": ["AC1"], "reasons": ["FAST_GRAPH_LIMITATION"],
                "graph": {"state": "best_effort", "index_id": None, "generation": None,
                          "freshness": "unknown", "coverage": "partial", "seconds": None},
                "inventory_count": 1}
        planner = type("FakePlanner", (), {"baton_root": staticmethod(lambda root: True),
                                            "plan": staticmethod(lambda root, **kwargs: {**plan, "stage": kwargs["stage"],
                                                                                         "target_base": kwargs["base"]}),
                                            "freeze": staticmethod(lambda root: dict(identity)),
                                            "fingerprint": staticmethod(ci_plan.fingerprint)})
        with patch("baton.orchestrator.validation_planner", return_value=planner):
            result = self.runner().run("TASK-ONE")
        self.assertEqual(result["state"], "REVIEW_REQUIRED")
        events = result["measurement"]["ci_validations"]
        self.assertEqual(len(events), 1)
        self.assertEqual((events[0]["stage"], events[0]["status"], events[0]["effective_level"]),
                         ("in_progress", "passed", 1))
        self.assertGreater(events[0]["executed_test_count"], 0)
        self.assertEqual(events[0]["coverage_state"], "partial")

    def test_failed_official_v3_then_passing_v3_returns_to_v1(self):
        """CI-VTIER-001 re-review (test item): through the real ManagedStore, a failed
        official V3 stored by validate is an outside failure for the next plan; a later
        passing V3 replaces it, and the next worker plan is a plain V1 again."""
        runner = self.runner()
        self.assertEqual(runner.run("TASK-ONE")["state"], "REVIEW_REQUIRED")
        self.assertIsNone(self.store.get("TASK-ONE")["result"]["validation_status"])  # generic root: no planner
        def official(ok):
            return [{"argv": ["python", "-m", "unittest", "discover", "-s", "tests"], "acs": ["AC1"],
                     "exit_code": 0 if ok else 2, "test_count": 1, "skipped": 0, "expected_failures": 0,
                     "unexpected_successes": 0, "output": "", "stop_reason": None,
                     "planner": {"effective_tier": "V3", "actual_status": "passed" if ok else "failed",
                                 "execution_complete": True}}]
        task = self.store.get("TASK-ONE")["task"]
        def next_plan_kwargs():
            seen = []
            def plan(root, **kwargs):
                seen.append(kwargs)
                raise RuntimeError("stop after planning arguments")
            planner = type("FakePlanner", (), {"baton_root": staticmethod(lambda root: True), "plan": staticmethod(plan)})
            with patch("baton.orchestrator.validation_planner", return_value=planner), \
                    self.assertRaisesRegex(HarnessError, "validation_planner_failed"):
                runner.validate(task, self.root, lambda: None, stage="in_progress", target_base="a" * 40)
            return seen[-1]
        self.assertNotIn("outside_failures", next_plan_kwargs())
        with patch.object(Orchestrator, "validate", lambda *a, **k: official(False)):
            self.assertEqual(runner._verify("TASK-ONE")["state"], "FAILED")
        self.assertEqual(self.store.get("TASK-ONE")["result"]["validation_status"], "failed")
        self.assertIs(next_plan_kwargs().get("outside_failures"), True)
        with patch.object(Orchestrator, "validate", lambda *a, **k: official(True)):
            self.assertEqual(runner._verify("TASK-ONE")["state"], "REVIEW_REQUIRED")
        self.assertEqual(self.store.get("TASK-ONE")["result"]["validation_status"], "passed")
        self.assertNotIn("outside_failures", next_plan_kwargs())
        # 3rd review R02: a failure survives a stopped (paused/cancelled/timed-out) V3 and
        # is cleared only by a complete passing one; an unreadable store fails closed.
        with patch.object(Orchestrator, "validate", lambda *a, **k: official(False)):
            runner._verify("TASK-ONE")
        for control in ("pause", "cancel", "timeout"):
            with self.subTest(stopped_by=control):
                def stopped_validate(runner_self, task_arg, tree, stop, **kwargs):
                    return official(True)
                with patch.object(Orchestrator, "validate", stopped_validate), \
                        patch.object(Orchestrator, "control", lambda *a, **k: control):
                    state = runner._verify("TASK-ONE")["state"]
                self.assertIn(state, {"PAUSED", "CANCELLED", "INTERRUPTED"})
                result = self.store.get("TASK-ONE")["result"]
                self.assertIs(result["official_v3_unresolved"], True)
                self.assertIsNone(result["validation_status"])
                self.assertIs(next_plan_kwargs().get("outside_failures"), True)
                with self.store.tx() as c:  # back to a validatable state for the next case
                    c.execute("UPDATE managed_tasks SET state='FAILED',control=NULL WHERE id=?", ("TASK-ONE",))
        incomplete = official(True)
        incomplete[0]["planner"]["execution_complete"] = False
        with patch.object(Orchestrator, "validate", lambda *a, **k: incomplete):
            runner._verify("TASK-ONE")
        self.assertIs(self.store.get("TASK-ONE")["result"]["official_v3_unresolved"], True)
        with patch.object(Orchestrator, "validate", lambda *a, **k: official(True)):
            runner._verify("TASK-ONE")
        self.assertIs(self.store.get("TASK-ONE")["result"]["official_v3_unresolved"], False)
        broken = Orchestrator(type("Broken", (), {"get": lambda self, task: (_ for _ in ()).throw(OSError("db"))})(), providers={})
        self.assertTrue(broken._previous_official_failed(task))

    def v3_checks(self, ok=True, nested_stop=None, declared_exit=None):
        planner = {"effective_tier": "V3", "actual_status": "passed" if ok else "failed", "execution_complete": ok,
                   "executed_checks": [{"argv": ["python", "-m", "unittest"], "exit_code": 0 if ok else 2,
                                        "stop_reason": nested_stop}]}
        return [{"argv": ["python", "-m", "unittest", "discover", "-s", "tests"], "acs": ["AC1"],
                 "exit_code": (0 if ok else 2) if declared_exit is None else declared_exit, "test_count": 1,
                 "skipped": 0, "expected_failures": 0, "unexpected_successes": 0, "output": "", "stop_reason": None,
                 "planner": planner}]

    def set_result(self, state="REVIEW_REQUIRED", **values):
        with self.store.tx() as c:
            result = json.loads(c.execute("SELECT result FROM managed_tasks WHERE id='TASK-ONE'").fetchone()[0])
            result.update(values)
            c.execute("UPDATE managed_tasks SET state=?,control=NULL,lease=NULL,result=? WHERE id='TASK-ONE'",
                      (state, json.dumps(result)))

    def test_latest_control_member_flags_and_member_evidence(self):
        """CI-VTIER-001 6th review R602/R604/R605: a cancel that arrives after a PAUSED or
        INTERRUPTED decision wins; a member with an unresolved official V3 failure cannot be
        bound or approved; an integration tree's failure is recorded on the integration Task
        and never removes a (COMPLETED) member's evidence."""
        from baton import evidence
        for decided in ("PAUSED", "INTERRUPTED"):
            with self.subTest(decided=decided):
                self.set_result(state="READY")
                lease = self.store.claim("TASK-ONE")["lease"]
                self.store.control("TASK-ONE", "cancel")
                row = self.store.update("TASK-ONE", lease, decided, release=True, yield_to_control=True)
                self.assertEqual(row["state"], "CANCELLED")
                with self.store.tx() as c:
                    c.execute("UPDATE managed_tasks SET control=NULL WHERE id='TASK-ONE'")
        member = deepcopy(self.body); member["task_id"] = "TASK-TWO"
        self.store.create(member)
        with self.store.tx() as c:
            values = json.loads(c.execute("SELECT result FROM managed_tasks WHERE id='TASK-TWO'").fetchone()[0])
            values.update(official_v3_unresolved=True, review_evidence={"kept": True})
            c.execute("UPDATE managed_tasks SET state='COMPLETED',result=? WHERE id='TASK-TWO'", (json.dumps(values),))
        with self.assertRaisesRegex(HarnessError, "integration_member_official_v3_unresolved"):
            evidence._member_proofs(self.store, ["TASK-TWO"], "TASK-ONE")
        with self.assertRaisesRegex(HarnessError, "integration_member_official_v3_unresolved"), self.store.tx() as c:
            evidence.validate_member_records(c, {"TASK-TWO": {}})
        self.set_result(state="REVIEW_REQUIRED")
        owner, completed = self.store.get("TASK-ONE"), self.store.get("TASK-TWO")
        with patch.object(Orchestrator, "validate", lambda *a, **k: self.v3_checks(ok=False)), \
                self.assertRaisesRegex(HarnessError, "evidence_validation_failed"):
            evidence._checks(self.store, completed, self.root, note_row=owner)
        self.assertEqual(self.store.get("TASK-TWO")["result"]["review_evidence"], {"kept": True})
        self.assertIs(self.store.get("TASK-ONE")["result"]["official_v3_unresolved"], True)

    def test_every_check_stop_counts_and_state_change_keeps_it(self):
        """CI-VTIER-001 6th review R603: a stop in a second declared check or in a project
        without a planner is a stop (no V3 failure recorded)."""
        from baton.orchestrator import official_v3_fields, validation_stop_reason
        second = self.v3_checks() + [{"argv": ["python", "-m", "unittest"], "acs": ["AC1"], "exit_code": 2,
                                      "stop_reason": "timeout"}]
        self.assertEqual(validation_stop_reason(second), "timeout")
        self.assertEqual(official_v3_fields(second), {})
        generic = [{"argv": ["python", "-m", "unittest"], "acs": ["AC1"], "exit_code": 2, "stop_reason": "cancel"}]
        self.assertEqual(validation_stop_reason(generic), "cancel")
        self.assertIsNone(validation_stop_reason(self.v3_checks(ok=False)))

    def test_late_control_and_nested_stop_leave_no_result_and_release(self):
        """CI-VTIER-001 5th review R501/R502: a pause that arrives after the last stop
        check settles PAUSED (lease released, no pass, no Wiki); a passing validation
        records the Wiki only after the result is stored; a V3 whose nested check timed out
        (the declared check already failed) is a stop: status null, V3 flag unchanged."""
        runner = self.runner()
        self.assertEqual(runner.run("TASK-ONE")["state"], "REVIEW_REQUIRED")
        self.set_result(validation_passed=True, validation_status="passed", official_v3_unresolved=False)
        from baton import orchestrator as orch
        real_scope = orch.check_scope
        calls = {"n": 0}
        def scope_then_pause(task, changes):
            calls["n"] += 1
            if calls["n"] == 2:  # the check after validation: control arrives now
                self.store.control("TASK-ONE", "pause")
            return real_scope(task, changes)
        with patch.object(Orchestrator, "validate", lambda *a, **k: self.v3_checks()), \
                patch.object(orch, "check_scope", scope_then_pause), \
                patch("baton.wiki_cli.assess", side_effect=AssertionError("no Wiki for a stopped settlement")):
            row = runner._verify("TASK-ONE")
        self.assertEqual(row["state"], "PAUSED")
        self.assertIsNone(row["lease"])
        self.assertIs(row["result"]["validation_passed"], False)
        self.assertIsNone(row["result"]["validation_status"])
        self.assertIs(row["result"]["official_v3_unresolved"], False)
        self.set_result()
        seen = []
        def assess(store, task, result):
            stored = store.get(task)
            seen.append((stored["result"]["validation_passed"], stored["lease"] is not None))
            return {"action": "SKIP", "reason": "test", "blocking": False}
        with patch.object(Orchestrator, "validate", lambda *a, **k: self.v3_checks()), \
                patch("baton.wiki_cli.assess", assess):
            row = runner._verify("TASK-ONE")
        self.assertEqual((row["state"], row["lease"], seen), ("REVIEW_REQUIRED", None, [(True, True)]))
        self.assertEqual(row["result"]["wiki"]["reason"], "test")
        from baton.orchestrator import validation_stop_reason
        stopped = self.v3_checks(ok=False, nested_stop="timeout", declared_exit=2)
        self.assertEqual(validation_stop_reason(stopped), "timeout")
        self.set_result(official_v3_unresolved=False)
        with patch.object(Orchestrator, "validate", lambda *a, **k: stopped):
            row = runner._verify("TASK-ONE")
        self.assertEqual(row["state"], "INTERRUPTED")
        self.assertIsNone(row["result"]["validation_status"])
        self.assertIs(row["result"]["official_v3_unresolved"], False)

    def test_failed_gate_v3_invalidates_evidence_and_blocks_approval(self):
        """CI-VTIER-001 5th review R504: an official V3 failure at the evidence gate removes
        the earlier review/integration evidence and approval refuses while it is unresolved;
        evidence recorded from a complete passing V3 resolves it in the same transaction."""
        from baton import evidence
        self.assertEqual(self.runner().run("TASK-ONE")["state"], "REVIEW_REQUIRED")
        self.set_result(review_evidence={"old": True}, integration_evidence={"members": {}})
        row = self.store.get("TASK-ONE")
        with patch.object(Orchestrator, "validate", lambda *a, **k: self.v3_checks(ok=False)), \
                self.assertRaisesRegex(HarnessError, "evidence_validation_failed"):
            evidence._checks(self.store, row, self.root)
        result = self.store.get("TASK-ONE")["result"]
        self.assertNotIn("review_evidence", result)
        self.assertNotIn("integration_evidence", result)
        self.assertIs(result["official_v3_unresolved"], True)
        self.set_result(integration_evidence={"members": {}})
        checked = self.store.get("TASK-ONE")
        with self.assertRaisesRegex(HarnessError, "official_v3_unresolved"):
            self.store._approve("TASK-ONE", "reviewer", checked, {})
        evidence._write(self.store, checked, "review_evidence", {"checks": self.v3_checks()})
        self.assertIs(self.store.get("TASK-ONE")["result"]["official_v3_unresolved"], False)

    def test_new_validation_that_errors_or_is_interrupted_leaves_no_pass(self):
        """CI-VTIER-001 4th review R402/R403: a new validation that ends by a planner error
        or an interruption does not keep the previous pass; a record from before the
        official V3 flag keeps its V3 failure when its validation list is replaced."""
        runner = self.runner()
        self.assertEqual(runner.run("TASK-ONE")["state"], "REVIEW_REQUIRED")
        def reset(**result):
            with self.store.tx() as c:
                values = json.loads(c.execute("SELECT result FROM managed_tasks WHERE id='TASK-ONE'").fetchone()[0])
                values.update(validation_passed=True, validation_status="passed", **result)
                c.execute("UPDATE managed_tasks SET state='REVIEW_REQUIRED',control=NULL,result=? WHERE id='TASK-ONE'",
                          (json.dumps(values),))
        for label, error in {"planner_error": HarnessError("validation_planner_failed"),
                             "keyboard_interrupt": KeyboardInterrupt()}.items():
            with self.subTest(ended_by=label):
                reset()
                with patch.object(Orchestrator, "validate", side_effect=error):
                    if isinstance(error, KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            runner._verify("TASK-ONE")
                    else:
                        runner._verify("TASK-ONE")
                row = self.store.get("TASK-ONE")
                self.assertIn(row["state"], {"BLOCKED", "INTERRUPTED"})
                self.assertIs(row["result"]["validation_passed"], False)
                self.assertIsNone(row["result"]["validation_status"])
        legacy = [{"argv": ["python", "-m", "unittest"], "acs": ["AC1"], "exit_code": 2, "test_count": 1,
                   "planner": {"effective_tier": "V3", "actual_status": "failed"}}]
        reset(validation=legacy)
        with self.store.tx() as c:
            values = json.loads(c.execute("SELECT result FROM managed_tasks WHERE id='TASK-ONE'").fetchone()[0])
            values.pop("official_v3_unresolved", None)
            c.execute("UPDATE managed_tasks SET result=? WHERE id='TASK-ONE'", (json.dumps(values),))
        task = self.store.get("TASK-ONE")["task"]
        self.assertTrue(runner._previous_official_failed(task))
        with patch.object(Orchestrator, "validate", lambda *a, **k: []):
            runner._verify("TASK-ONE")
        result = self.store.get("TASK-ONE")["result"]
        self.assertEqual(result["validation"], [])
        self.assertIs(result["official_v3_unresolved"], True)
        self.assertTrue(runner._previous_official_failed(task))

    def test_evidence_gate_v3_failure_stays_unresolved(self):
        """CI-VTIER-001 4th review R403: an official V3 failure found by the evidence gate
        is recorded for later plans (and the gate fails)."""
        from baton import evidence
        self.assertEqual(self.runner().run("TASK-ONE")["state"], "REVIEW_REQUIRED")
        failed = [{"argv": ["python", "-m", "unittest"], "acs": ["AC1"], "exit_code": 2, "test_count": 1,
                   "stop_reason": None, "planner": {"effective_tier": "V3", "actual_status": "failed",
                                                    "execution_complete": True}}]
        row = self.store.get("TASK-ONE")
        with patch.object(Orchestrator, "validate", lambda *a, **k: failed), \
                self.assertRaisesRegex(HarnessError, "evidence_validation_failed"):
            evidence._checks(self.store, row, self.root)
        self.assertIs(self.store.get("TASK-ONE")["result"]["official_v3_unresolved"], True)
        self.assertTrue(self.runner()._previous_official_failed(row["task"]))

    def test_not_run_is_never_wiki_verified_and_new_base_clears_status(self):
        """CI-VTIER-001 3rd review R03: a passing validation whose planner ran no test does
        not record a Wiki task_verified event; adopting a new base clears the old status."""
        runner = self.runner()
        self.assertEqual(runner.run("TASK-ONE")["state"], "REVIEW_REQUIRED")
        with patch("baton.wiki_cli.assess", side_effect=AssertionError("assess must not run")):
            lease = self.store.claim("TASK-ONE", validation_only=True)["lease"]
            runner.finish("TASK-ONE", lease, "REVIEW_REQUIRED", validation_passed=True, validation_status="not_run")
        self.assertEqual(self.store.get("TASK-ONE")["result"]["wiki"]["reason"], "validation_not_run")
        head = git(self.root, "rev-parse", "HEAD").strip()
        with patch("baton.orchestrator.snapshot", return_value={}), patch("baton.orchestrator.check_scope"), \
                patch("baton.runtime.repository_key", return_value="same"), \
                patch("baton.orchestrator.git", return_value=head + "\n"):
            try:
                runner._adopt_base("TASK-ONE", head)
            except HarnessError as exc:
                self.skipTest("fixture cannot adopt a base here: %s" % exc)
        result = self.store.get("TASK-ONE")["result"]
        self.assertIsNone(result["validation_status"])
        self.assertIs(result["validation_passed"], False)

    def test_objective_mode_is_explicit_and_existing_defaults_stay_compatible(self):
        self.assertNotIn("objective_mode", self.store.get("TASK-ONE")["task"]["execution"])
        bad = deepcopy(self.body); bad["task_id"] = "TASK-BAD-OBJECTIVE"
        bad["execution"]["objective_mode"] = "invalid"
        with self.assertRaisesRegex(HarnessError, "invalid_objective_mode"):
            self.store.create(bad)
        good = deepcopy(self.body); good["task_id"] = "TASK-ONCE"
        good["execution"]["objective_mode"] = "once"
        self.assertEqual(self.store.create(good)["task"]["execution"]["objective_mode"], "once")

    def test_validation_failure_then_bounded_repair(self):
        def repair(count, task, cwd, stop):
            (cwd / "tests/test_value.py").write_text("import unittest\nclass Test(unittest.TestCase):\n def test_value(self): self.assertTrue(" + str(count > 1) + ")\n", encoding="utf-8")
            return ExecutionResult()
        provider = Provider(repair)
        result = self.runner(provider).run("TASK-ONE")
        self.assertEqual(result["state"], "REVIEW_REQUIRED")
        self.assertEqual(result["attempt"], 2)
        self.assertEqual(provider.calls, 2)
        self.assertIn("RETRYING", [e["kind"] for e in self.store.events()])

    def test_duplicate_claim_and_dead_process_recovery(self):
        script = "from pathlib import Path; from baton.managed import ManagedStore; import sys; s=ManagedStore(Path(sys.argv[1]),Path(sys.argv[2])); s.claim('TASK-ONE')"
        completed = subprocess.run([sys.executable, "-c", script, str(self.store.directory), str(self.root)], capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr.decode(errors="replace"))
        row = self.store.get("TASK-ONE"); old = row["lease"]
        with self.assertRaisesRegex(HarnessError, "task_not_ready"): self.store.claim("TASK-ONE")
        with self.assertRaisesRegex(HarnessError, "recovery_confirmation"): self.store.ready("TASK-ONE")
        self.store.ready("TASK-ONE", recover=True)
        row = self.store.claim("TASK-ONE")
        self.assertNotEqual(row["lease"], old)
        with self.assertRaisesRegex(HarnessError, "stale_lease"): self.store.update("TASK-ONE", old, "COMPLETED")
        self.store.update("TASK-ONE", row["lease"], "INTERRUPTED", release=True)

    def test_pause_resume_cancel(self):
        started = threading.Event()
        def work(count, task, cwd, stop):
            started.set()
            while not stop(): time.sleep(.01)
            return ExecutionResult("error", stop())
        thread = threading.Thread(target=lambda: self.runner(Provider(work)).run("TASK-ONE"))
        thread.start(); self.assertTrue(started.wait(10))
        self.store.control("TASK-ONE", "pause"); thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(self.store.get("TASK-ONE")["state"], "PAUSED")
        self.store.ready("TASK-ONE")
        self.store.control("TASK-ONE", "cancel")
        self.assertEqual(self.store.get("TASK-ONE")["state"], "CANCELLED")

    def test_quota_switch_and_changed_worktree_guard(self):
        body = deepcopy(self.body); body["task_id"] = "TASK-SWITCH"; body["execution"].update(preferred_provider="codex", allow_fallback=True)
        self.store.create(body)
        provider = Provider(lambda *args: ExecutionResult("error", "quota"))
        result = Orchestrator(self.store, {"codex": provider, "mock": MockProvider()}).run("TASK-SWITCH")
        self.assertEqual(result["state"], "REVIEW_REQUIRED")
        self.assertEqual(result["result"]["provider"], "mock")
        body["task_id"] = "TASK-DIRTY"; self.store.create(body)
        def dirty(count, task, cwd, stop):
            (cwd / "tests/change.txt").write_text("partial edit")
            return ExecutionResult("error", "quota")
        result = Orchestrator(self.store, {"codex": Provider(dirty), "mock": MockProvider()}).run("TASK-DIRTY")
        self.assertEqual(result["state"], "WAITING_FOR_PROVIDER")

    def test_the_default_fallback_is_none_and_unknown_providers_are_refused(self):
        body = deepcopy(self.body); body["task_id"] = "TASK-DEFAULTS"; body["execution"] = {}
        self.assertEqual(self.store.create(body)["task"]["execution"]["fallback_provider"], "none")
        body = deepcopy(self.body); body["task_id"] = "TASK-NONE-FALLBACK"
        body["execution"].update(preferred_provider="codex", fallback_provider="none", allow_fallback=True); self.store.create(body)
        quota = Provider(lambda *args: ExecutionResult("error", "quota"))
        result = Orchestrator(self.store, {"codex": quota, "mock": MockProvider()}).run("TASK-NONE-FALLBACK")
        self.assertEqual(result["state"], "WAITING_FOR_PROVIDER")
        for bad in ({"preferred_provider": "none"}, {"fallback_provider": "bogus"}, {"preferred_provider": "gms"}, {"fallback_provider": "gms"}):
            body = deepcopy(self.body); body["task_id"] = "TASK-BAD-PROVIDER"; body["execution"].update(bad)
            with self.assertRaisesRegex(HarnessError, "unsupported_provider"):
                self.store.create(body)

    def test_skipped_disabled_fallback_has_its_own_reason(self):
        body = deepcopy(self.body); body["task_id"] = "TASK-FALLBACK-OFF"
        body["execution"].update(preferred_provider="codex", fallback_provider="mock", allow_fallback=True)
        self.store.create(body)
        quota = Provider(lambda *args: ExecutionResult("error", "quota"))
        result = Orchestrator(self.store, {"codex": quota}).run("TASK-FALLBACK-OFF")
        self.assertEqual((result["state"], result["result"]["reason"]), ("WAITING_FOR_PROVIDER", "fallback_provider_disabled"))

    def test_draft_apply_revalidate_and_tamper_gate(self):
        # Only Tasks saved before VAULT-001 hold this state; they stay usable.
        self.runner().run("TASK-ONE")
        with self.store.tx() as c: c.execute("UPDATE managed_tasks SET state='WAITING_FOR_APPROVAL' WHERE id='TASK-ONE'")
        with self.assertRaises(HarnessError): self.store.approve("TASK-ONE", "operator")
        result = self.runner().verify("TASK-ONE")
        self.assertEqual(result["state"], "REVIEW_REQUIRED")
        (Path(result["worktree"]) / "tests/new.py").write_text("changed after testing")
        with self.assertRaisesRegex(HarnessError, "changes_since_validation"): self.store.approve("TASK-ONE", "operator")

    def test_scope_ignored_data_and_runtime_error(self):
        def dirty(count, task, cwd, stop):
            (cwd / "ignored").mkdir(); (cwd / "ignored/data.txt").write_text("outside scope")
            return ExecutionResult()
        result = self.runner(Provider(dirty)).run("TASK-ONE")
        self.assertEqual(result["state"], "BLOCKED")
        self.assertEqual(result["result"]["reason"], "changed_files_outside_scope")
        body = deepcopy(self.body); body["task_id"] = "TASK-EXCEPTION"; self.store.create(body)
        def broken(*args): raise RuntimeError("sensitive provider diagnostic")
        result = self.runner(Provider(broken)).run("TASK-EXCEPTION")
        self.assertEqual(result["result"]["reason"], "runtime_error")
        self.assertNotIn("sensitive provider", self.store.path.read_bytes().decode(errors="replace"))

    def test_dependency_and_context_boundaries(self):
        body = deepcopy(self.body); body["task_id"] = "TASK-DEP"; body["depends_on"] = ["TASK-ONE"]
        self.store.create(body)
        with self.assertRaisesRegex(HarnessError, "dependency_not_completed"): self.store.claim("TASK-DEP")
        body = deepcopy(self.body); body["task_id"] = "TASK-BAD"; body["context_files"] = ["data/raw.db"]
        with self.assertRaisesRegex(HarnessError, "context_not_code"): self.store.create(body)
        body = deepcopy(self.body); body["task_id"] = "TASK-BAD"; body["validation"][0]["argv"] = ["python", "-c", "print('unsafe')"]
        with self.assertRaisesRegex(HarnessError, "command_not_allowed"): self.store.create(body)
        body["validation"][0]["argv"] = ["python", "-m", "pytest", "--basetemp=C:/outside-never-executed"]
        with self.assertRaisesRegex(HarnessError, "unsafe_validation_arguments"): self.store.create(body)
        body["validation"][0]["argv"] = ["python", "-m", "pytest", "--basetemp=../outside-never-executed"]
        with self.assertRaisesRegex(HarnessError, "unsafe_validation_arguments"): self.store.create(body)

    def test_cli_management(self):
        for argv in (["status"], ["tasks", "--state", "READY"], ["priority", "--task", "TASK-ONE", "--value", "low"], ["report", "--task", "TASK-ONE"]):
            out = io.StringIO()
            with redirect_stdout(out): rc = main(argv, workspace=self.root)
            self.assertEqual(rc, 0); json.loads(out.getvalue())

    def test_exact_scope_validation_does_not_create_bytecode(self):
        body = deepcopy(self.body); body["task_id"] = "TASK-EXACT"
        body["scope"]["allowed_paths"] = ["tests/test_value.py"]
        self.store.create(body)
        result = self.runner().run("TASK-EXACT")
        self.assertEqual(result["state"], "REVIEW_REQUIRED")
        self.assertEqual(result["result"]["changed_files"], {})

    def test_cross_state_directory_lock_and_retry_pause_race(self):
        from baton.isolation import repository_lock
        other = ManagedStore(self.root / ".local_runtime/another-state", self.root)
        other.create(self.body)
        from baton.runtime import execution_lock
        with execution_lock(self.root, "task", "TASK-ONE"):
            with self.assertRaisesRegex(HarnessError, "worker_busy"): Orchestrator(other, {"mock": MockProvider()}).run("TASK-ONE")
        row = self.store.claim("TASK-ONE")
        self.store.update("TASK-ONE", row["lease"], "RETRYING", release=True)
        self.store.control("TASK-ONE", "pause")
        with self.assertRaisesRegex(HarnessError, "automatic_retry_interrupted"): self.store.ready("TASK-ONE", automatic=True)
        self.assertEqual(self.store.get("TASK-ONE")["state"], "PAUSED")

    def test_verify_exception_releases_lease_and_provider_attempt_budget(self):
        from unittest.mock import patch
        provider = Provider(lambda *args: ExecutionResult("draft", summary="draft"))
        self.runner(provider).run("TASK-ONE")
        with patch.object(Orchestrator, "validate", side_effect=RuntimeError("private diagnostic")):
            result = self.runner().verify("TASK-ONE")
        self.assertEqual(result["state"], "BLOCKED")
        self.assertIsNone(result["lease"])
        self.assertEqual(result["attempt"], 1)

    def test_validation_imports_worktree_code_instead_of_controller_checkout(self):
        body = deepcopy(self.body); body["task_id"] = "TASK-IMPORT"; body["scope"]["allowed_paths"] = ["src", "tests"]
        self.store.create(body)
        def write(count, task, cwd, stop):
            (cwd / "src").mkdir(); (cwd / "src/only_in_worktree.py").write_text("VALUE = 42\n")
            (cwd / "tests/test_value.py").write_text("import unittest\nfrom only_in_worktree import VALUE\nclass Test(unittest.TestCase):\n def test_actual_code(self): self.assertEqual(VALUE,42)\n")
            return ExecutionResult()
        row = self.runner(Provider(write)).run("TASK-IMPORT")
        self.assertEqual(row["state"], "REVIEW_REQUIRED", row["result"])
