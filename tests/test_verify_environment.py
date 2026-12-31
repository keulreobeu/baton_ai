"""Official runner compatibility checks using fake suites, clocks and SDD runner."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from scripts import suite_groups as split, verify_environment as verify
from tests import quick_git
from tests.repository import commit_fixture


# CI-OPT-001 2026-11-19: run in a fresh interpreter. An audit hook or a patched
# builtin cannot be removed, so a process that already ran tests.test_readset cannot
# show that the default verifier installs nothing. Everything is compared with the
# probe's own start (an outer opted-in recorder may already be present).
REUSE_OFF_PROBE = r"""
import builtins, io, json, os, socket, sqlite3, subprocess, sys, types, unittest
from unittest.mock import patch
def current():
    return {"builtins.open": builtins.open, "io.open": io.open, "os.open": os.open, "os.rename": os.rename,
            "os.replace": os.replace, "os.remove": os.remove, "os.unlink": os.unlink, "os.mkdir": os.mkdir,
            "os.listdir": os.listdir, "os.scandir": os.scandir, "sqlite3.connect": sqlite3.connect,
            "subprocess.Popen": subprocess.Popen, "socket.bind": socket.socket.bind}
def env_marks(environ):
    return {"env": sorted(k for k in environ if k.startswith("BATON_READSET")),
            "site": "readset_site" in environ.get("PYTHONPATH", "")}
original, start_env = current(), env_marks(os.environ)
class CountingEnviron(type(os.environ)):
    # 23rd review R2302: a whole-environment enumeration (the fingerprint's input).
    enumerations = 0
    def __iter__(self):
        type(self).enumerations += 1
        return super().__iter__()
    def keys(self):
        type(self).enumerations += 1
        return super().keys()
    def items(self):
        type(self).enumerations += 1
        return super().items()
    def copy(self):
        type(self).enumerations += 1
        return super().copy()
REUSE_MODULES = ("scripts.readset", "readset", "scripts.suite_reuse", "suite_reuse")
start_modules = {m for m in REUSE_MODULES if m in sys.modules}
from scripts import verify_environment as verify
CHILD = ("import json, os, sys; print(json.dumps({'env': sorted(k for k in os.environ if k.startswith('BATON_READSET')),"
         " 'site': 'readset_site' in os.environ.get('PYTHONPATH', '')}))")
class Case(unittest.TestCase):
    def test_ok(self):
        pass
seen = []
def fake_suite(names=None):
    enumerated = CountingEnviron.enumerations  # before this probe's own reads below
    child = real_run([sys.executable, "-X", "utf8", "-c", CHILD], capture_output=True, text=True, timeout=60)
    seen.append({"changed": sorted(k for k, v in current().items() if v is not original[k]),
                 "modules": sorted(m for m in REUSE_MODULES if m in sys.modules and m not in start_modules
                                   and not getattr(sys.modules[m], "POISON", False)),
                 "env": env_marks(os.environ) == start_env, "child": json.loads(child.stdout) == start_env,
                 "environ_enumerations": enumerated})
    return unittest.TextTestRunner(stream=io.StringIO()).run(unittest.TestSuite([Case("test_ok")]))
real_run = subprocess.run
def fake_run(command, *args, **kwargs):
    if any(str(part).endswith("check_sdd.py") for part in command):
        return subprocess.CompletedProcess(command, 0)
    return real_run(command, *args, **kwargs)
touched = []
class Poison(types.ModuleType):
    POISON = True
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        touched.append(name)
        raise RuntimeError("reuse feature touched while off: " + name)
codes, summaries = [], []
for poisoned in (False, True):
    out = io.StringIO()
    with patch.object(verify, "prepare_git_path"), patch.object(subprocess, "run", fake_run), \
            patch.object(verify, "_run_suite", fake_suite), patch("sys.stdout", out):
        if poisoned:
            # Every fingerprint/recorder entry point would raise if it were reached.
            import scripts
            for name in REUSE_MODULES:
                if name not in start_modules:
                    sys.modules[name] = Poison(name)
                    if name.startswith("scripts."):
                        setattr(scripts, name.split(".")[1], sys.modules[name])
        os.environ.__class__, CountingEnviron.enumerations = CountingEnviron, 0
        try:
            codes.append(verify.main(["--base", "fake-base", "--workers", "1"]))
        finally:
            os.environ.__class__ = CountingEnviron.__bases__[0]
    summaries.append(json.loads(out.getvalue().strip().splitlines()[-1]))
print(json.dumps({"codes": codes, "seen": seen, "touched": touched, "summaries": summaries}))
"""


def case(module, behavior, events=None):
    def test(self):
        if events is not None:
            events.append(module)
        if behavior == "failure":
            self.fail("ordinary failure")
        if behavior == "error":
            raise RuntimeError("ordinary error")
    if behavior == "skip":
        test = unittest.skip("synthetic skip")(test)
    elif behavior in {"expected", "unexpected"}:
        if behavior == "expected":
            def test(self):
                self.fail("expected failure")
        test = unittest.expectedFailure(test)
    return type("SyntheticCase", (unittest.TestCase,), {"__module__": module, "test_case": test})("test_case")


class GitPathTests(unittest.TestCase):
    def test_windows_bin_and_cmd_use_same_install_case_insensitively(self):
        with tempfile.TemporaryDirectory() as folder:
            for directory, system in ((d, s) for d in ("bin", "cmd", "BiN", "CMD") for s in ("mingw64", "ucrt64", "clangarm64")):
                install = Path(folder) / system / "Selected Git"
                direct = install / system / "bin"
                direct.mkdir(parents=True, exist_ok=True)
                (direct / "git.exe").touch()
                with self.subTest(directory=directory, system=system), patch.object(sys, "platform", "win32"), \
                        patch.object(verify.shutil, "which", return_value=str(install / directory / "GiT.ExE")) as which, \
                        patch.dict(os.environ, {"PATH": "original;other-install"}):
                    verify.prepare_git_path()
                    which.assert_called_once_with("git.exe")
                    self.assertEqual(os.environ["PATH"], str(direct) + os.pathsep + "original;other-install")

    def test_missing_custom_and_already_direct_preserve_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            direct = root / "mingw64" / "bin"
            direct.mkdir(parents=True)
            (direct / "git.exe").touch()
            selections = (None, root / "custom" / "git.exe", direct / "git.exe",
                          root / "bin" / "custom.exe", root / "missing-install" / "cmd" / "git.exe")
            for selected in selections:
                with self.subTest(selected=selected), patch.object(sys, "platform", "win32"), \
                        patch.object(verify.shutil, "which", return_value=str(selected) if selected else None), \
                        patch.dict(os.environ, {"PATH": "keep-selected-install"}):
                    verify.prepare_git_path()
                    self.assertEqual(os.environ["PATH"], "keep-selected-install")

    def test_non_windows_never_resolves_or_changes_git(self):
        for platform in ("linux", "darwin"):
            with self.subTest(platform=platform), patch.object(sys, "platform", platform), \
                    patch.object(verify.shutil, "which") as which, patch.dict(os.environ, {"PATH": "unchanged"}):
                verify.prepare_git_path()
                which.assert_not_called()
                self.assertEqual(os.environ["PATH"], "unchanged")


class OfficialRunnerTests(unittest.TestCase):
    def test_progress_is_flushed_on_module_start_and_keeps_nested_order(self):
        class Stream(io.StringIO):
            def __init__(self):
                super().__init__()
                self.flushed = []
            def flush(self):
                self.flushed.append(self.getvalue())
        events, stream = [], Stream()
        suite = unittest.TestSuite([
            unittest.TestSuite([case("alpha", "pass", events), case("alpha", "pass", events)]),
            case("beta", "pass", events), case("alpha", "pass", events)])
        with patch.object(verify.time, "monotonic", side_effect=[10, 11, 14, 15]):
            result = unittest.TextTestRunner(stream=stream, resultclass=verify.ModuleProgressResult).run(suite)
        self.assertEqual(events, ["alpha", "alpha", "beta", "alpha"])
        self.assertEqual(result.testsRun, 4)
        self.assertTrue(result.wasSuccessful())
        lines = ["[verify] alpha start: 0 tests done, 1.0s elapsed\n",
                 "[verify] beta start: 2 tests done, 4.0s elapsed\n",
                 "[verify] alpha start: 3 tests done, 5.0s elapsed\n"]
        for line in lines:
            self.assertTrue(any(snapshot.endswith(line) for snapshot in stream.flushed))
        self.assertIn("..\n" + lines[1], stream.getvalue())
        self.assertEqual(stream.getvalue().count("[verify]"), 3)

    def test_main_preserves_json_exit_and_unittest_accounting(self):
        for behavior in ("pass", "failure", "error", "skip", "expected", "unexpected", "empty"):
            with self.subTest(behavior=behavior):
                items = [] if behavior == "empty" else [case("synthetic", behavior)]
                baseline = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.TestSuite(items))
                suite = unittest.TestSuite([] if behavior == "empty" else [case("synthetic", behavior)])
                stdout, stderr = io.StringIO(), io.StringIO()
                with patch.object(verify, "prepare_git_path") as prepare, \
                        patch.object(verify.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as checked, \
                        patch.object(verify.unittest.defaultTestLoader, "discover", return_value=suite) as discover, \
                        patch.object(verify.time, "monotonic", return_value=20), \
                        patch.dict(os.environ), patch.object(sys, "path", list(sys.path)), \
                        contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    code = verify.main(["--base", "fake-base", "--ci"])
                prepare.assert_called_once_with()
                checked.assert_called_once_with(
                    [sys.executable, "-X", "utf8", str(verify.ROOT / "scripts/check_sdd.py"),
                     "--base", "fake-base", "--ci"], cwd=verify.ROOT, timeout=120)
                discover.assert_called_once_with(str(verify.ROOT / "tests"), top_level_dir=str(verify.ROOT))
                passed = baseline.wasSuccessful() and baseline.testsRun > 0
                expected = {"status": "PASS" if passed else "FAIL", "tests_run": baseline.testsRun,
                            "failures": len(baseline.failures), "errors": len(baseline.errors),
                            "skipped": len(baseline.skipped), "expected_failures": len(baseline.expectedFailures),
                            "verified_evidence_eligible": bool(passed and not baseline.skipped and not baseline.expectedFailures),
                            "scope": "offline_tests_only", "live_provider_validation": "NOT_RUN",
                            "suite_execution": "executed", "suite_fingerprint": None,
                            "executed_tests": baseline.testsRun, "reused_test_count": None, "source_evidence": [],
                            "reuse_decision": "not_configured", "reuse_reasons": [], "equality_checks": {}}
                self.assertEqual(code, 0 if passed else 1)
                self.assertEqual(json.loads(stdout.getvalue()), expected)
                self.assertNotIn("[verify]", stdout.getvalue())

    def test_sdd_failure_stops_before_discovery(self):
        with patch.object(verify, "prepare_git_path") as prepare, \
                patch.object(verify.subprocess, "run", return_value=subprocess.CompletedProcess([], 7)), \
                patch.object(verify.unittest.defaultTestLoader, "discover") as discover, \
                contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(verify.main([]), 7)
        prepare.assert_called_once_with()
        discover.assert_not_called()
        self.assertEqual(stdout.getvalue(), "")

    def test_the_whole_suite_never_uses_the_quick_git_answers_of_a_v1(self):
        seen = []
        def check(*args, **kwargs):
            seen.append([name for name in os.environ if name.startswith("BATON_V1_")]); return subprocess.CompletedProcess([], 7)
        with patch.dict(os.environ, {quick_git.FLAG: "1", quick_git.OUTSIDE: "[]"}), patch.object(verify, "prepare_git_path"), \
                patch.object(verify.subprocess, "run", check):
            self.assertEqual(verify.main([]), 7)
        self.assertEqual(seen, [[]])

    def test_readset_flag_writes_json_without_changing_final_stdout_line(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "readset.json"
            suite = unittest.TestSuite([case("synthetic", "pass")])
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch.object(verify, "ROOT", Path(folder)), \
                    patch.object(verify, "prepare_git_path"), \
                    patch.object(verify.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)), \
                    patch.object(verify.unittest.defaultTestLoader, "discover", return_value=suite), \
                    patch.object(verify.time, "monotonic", return_value=20), \
                    patch.dict(os.environ), patch.object(sys, "path", list(sys.path)), \
                    contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                self.assertEqual(verify.main(["--enable-suite-reuse", "--readset-out", str(out)]), 0)
            expected = {"status": "PASS", "tests_run": 1, "failures": 0, "errors": 0, "skipped": 0,
                        "expected_failures": 0, "verified_evidence_eligible": True,
                        "scope": "offline_tests_only", "live_provider_validation": "NOT_RUN",
                        "suite_execution": "executed", "suite_fingerprint": None, "executed_tests": 1,
                        "reused_test_count": None, "source_evidence": [], "reuse_decision": "not_configured",
                        "reuse_reasons": [], "equality_checks": {}}
            self.assertEqual(stdout.getvalue().splitlines()[-1], json.dumps(expected, sort_keys=True))
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema"], "readset/1")
            self.assertTrue(payload["root"].endswith(folder.replace("\\", "/").split("/")[-1]))
            self.assertEqual(stdout.getvalue().count("\n"), 1)


class SplitTests(unittest.TestCase):
    """V3-SPLIT-001: machines and processes share the suite and no test is lost or run twice."""

    def synthetic(self, sizes):
        return [case(name, "pass") for name, count in sizes.items() for _ in range(count)]

    def test_machine_groups_hold_every_test_once_and_keep_the_git_place_modules_together(self):
        tests = self.synthetic({**{name: 9 for name in split.TOGETHER}, "tests.test_verification_shadow": 29, "tests.test_new": 3, "other": 1})
        for count in (1, 2, 3, 5, 9):
            groups = [split.machine_group(tests, index, count) for index in range(1, count + 1)]
            with self.subTest(count=count):
                self.assertEqual(sorted(id(test) for group in groups for test in group), sorted(map(id, tests)))
                self.assertEqual(groups, [split.machine_group(tests, index, count) for index in range(1, count + 1)])
                self.assertEqual(sum(any(type(test).__module__ in split.TOGETHER for test in group) for group in groups), 1)
        for index, count in ((0, 2), (3, 2)):
            with self.assertRaises(ValueError): split.machine_group(tests, index, count)

    def test_a_windows_pc_runs_the_tests_at_lower_priority_and_ci_does_not(self):
        with patch.object(split.os, "name", "nt"), patch.object(split.subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0x4000, create=True):
            self.assertEqual((split.priority(None), split.priority("1/3")), ({"creationflags": 0x4000}, {}))
        with patch.object(split.os, "name", "posix"):
            self.assertEqual(split.priority(None), {})

    def test_each_part_is_taken_by_one_process(self):
        tests = self.synthetic({"tests.test_verification_shadow": 29, "a": 2, "b": 1})
        units = split.parts(tests)
        self.assertGreater(len(units), 3)
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "alive").touch()
            results = [unittest.TestResult(), unittest.TestResult()]
            for result in results: split.Claims(units, Path(folder))(result)
        self.assertEqual([result.testsRun for result in results], [len(tests), 0])

    def test_module_fixtures_hold_for_every_part_of_a_module(self):
        """Two parts of one module in a row: the second must not run with the fixture already gone."""
        module, state, seen = types.ModuleType("synthetic_fixture"), [], []
        module.setUpModule, module.tearDownModule = lambda: state.append(1), state.pop
        def tests(name, count):
            kind = type("T", (unittest.TestCase,), {"__module__": name, "test_case": lambda self: seen.append((name, len(state)))})
            return [kind("test_case") for _ in range(count)]
        a, b = tests("synthetic_fixture", 4), tests("other", 1)
        with tempfile.TemporaryDirectory() as folder, patch.dict(sys.modules, {"synthetic_fixture": module}):
            (Path(folder) / "alive").touch()
            result = unittest.TestResult()
            split.Claims([(1, "", a[:1]), (1, "", a[1:3]), (1, "", b), (1, "", a[3:])], Path(folder))(result)
        self.assertEqual((result.testsRun, result.errors, state), (5, [], []))
        self.assertEqual(seen, [("synthetic_fixture", 1)] * 3 + [("other", 0), ("synthetic_fixture", 1)])

    def test_a_process_stops_taking_parts_when_its_starter_is_gone(self):
        tests = self.synthetic({"a": 1})
        with tempfile.TemporaryDirectory() as folder, patch.object(split.time, "sleep") as wait:
            alive = Path(folder) / "alive"; alive.touch()
            os.utime(alive, (1, 1))
            result = unittest.TestResult()
            split.Claims(split.parts(tests), Path(folder))(result)
            self.assertEqual(result.testsRun, 0)
            wait.side_effect = lambda seconds: alive.touch()  # the PC only slept
            os.utime(alive, (1, 1))
            split.Claims(split.parts(tests), Path(folder))(result)
            self.assertEqual(result.testsRun, 1)

    def report(self, tests, **changes):
        return {"ran": [test.id() for test in tests], "tests_run": len(tests), "failures": 0, "errors": 0, "skipped": 0,
                "expected_failures": 0, "unexpected_successes": 0, "git_places": [], **changes}

    def test_a_lost_repeated_or_failed_test_or_process_fails_the_whole(self):
        a, b = self.synthetic({"a": 1, "b": 1})
        self.assertTrue(split.Total([a, b], [self.report([a]), self.report([b])], [0, 0]).wasSuccessful())
        for name, reports, codes in (
                ("lost", [self.report([a]), self.report([])], [0, 0]),
                ("twice", [self.report([a]), self.report([a])], [0, 0]),
                ("extra", [self.report([a, b]), self.report([b])], [0, 0]),
                ("no report", [self.report([a, b]), None], [0, 0]),
                ("exit code", [self.report([a]), self.report([b])], [0, 1]),
                ("failure", [self.report([a], failures=1), self.report([b])], [0, 0]),
                ("error", [self.report([a], errors=1), self.report([b])], [0, 0]),
                ("unexpected success", [self.report([a], unexpected_successes=1), self.report([b])], [0, 0])):
            with self.subTest(name):
                total = split.Total([a, b], reports, codes)
                self.assertFalse(total.wasSuccessful())
                self.assertGreater(len(total.failures) + len(total.errors), 0)
        skipped = split.Total([a, b], [self.report([a], skipped=1), self.report([b])], [0, 0])
        self.assertIs(verify._summary(skipped)["verified_evidence_eligible"], False)

    def test_git_places_are_compared_over_all_processes(self):
        from baton.orchestrator import SAMPLE_TESTS
        tests = self.synthetic({"tests.test_rd": 1})
        samples = sorted(SAMPLE_TESTS)
        half = [[name, ["place"]] for name in samples[:7]], [[name, []] for name in samples[7:]]
        check = lambda *places: split.unreached(tests, [self.report([], git_places=list(part)) for part in places])
        self.assertEqual(check(*half), [])
        self.assertEqual(len(check(half[0], half[1] + [["other", ["place", "new"]]])), 1)
        self.assertEqual(check(half[0]), ["SAMPLE_TESTS did not all run"])
        self.assertEqual(split.unreached(self.synthetic({"a": 1}), []), [])

    def test_real_processes_run_all_and_report_a_failure(self):
        """The real entry point on a small checkout: two processes, then a failing test, then one machine group."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("scripts", "tests", "src"): (root / name).mkdir()
            for name in ("verify_environment.py", "suite_groups.py"):
                (root / "scripts" / name).write_bytes((verify.ROOT / "scripts" / name).read_bytes())
            (root / "scripts/check_sdd.py").write_text("", encoding="utf-8")
            (root / "tests/__init__.py").write_text("", encoding="utf-8")
            for name in "abc":
                (root / f"tests/test_{name}.py").write_text(
                    "import os, unittest\nclass T(unittest.TestCase):\n def test_1(self): pass\n"
                    f" def test_2(self): print(); print('{{\"scope\": 1}}'); self.assertNotEqual(os.environ.get('BREAK'), '{name}')\n", encoding="utf-8")

            def run(*args, **env):
                done = subprocess.run([sys.executable, "-X", "utf8", str(root / "scripts/verify_environment.py"), *args], cwd=root,
                                      env={**os.environ, "PYTHONPATH": str(root / "src"), **env}, capture_output=True, text=True,
                                      encoding="utf-8", timeout=120)
                return done.returncode, json.loads(done.stdout.splitlines()[-1]), done.stderr
            code, summary, log = run("--workers", "2")
            self.assertEqual((code, summary["status"], summary["tests_run"], summary["verified_evidence_eligible"]), (0, "PASS", 6, True), log)
            self.assertIn("process 2/2 ended with 0", log)
            self.assertEqual([line for line in log.splitlines() if line.startswith("{")], [])  # only one summary
            self.assertIn('> {"scope": 1}', log)
            code, summary, log = run("--workers", "2", BREAK="b")
            self.assertEqual((code, summary["status"], summary["failures"]), (1, "FAIL", 1))
            self.assertIn("test_2 (tests.test_b.T", log)
            names = root / "left.txt"; names.write_text("tests.test_a.T.test_1\ntests.test_gone.T.test_1", encoding="utf-8")
            for workers in "12":  # CHANGE-CHECK-001 AC-07: what cannot run here is counted and makes the run no evidence
                code, summary, log = run("--workers", workers, "--left-to-ci", str(names))
                self.assertEqual((code, summary["tests_run"], summary["left_to_ci"], summary["verified_evidence_eligible"]), (0, 5, ["tests.test_a.T.test_1"], False), log)
            seen = [run("--group", f"{index}/2", "--workers", "1")[1] for index in (1, 2)]
            self.assertEqual(sum(part["tests_run"] for part in seen), 6)
            self.assertEqual({(part["scope"], part["verified_evidence_eligible"], part["suite_tests"]) for part in seen},
                             {("offline_tests_group", False, 6)})
            self.assertEqual(len({part["suite_ids"] for part in seen}), 1)


class EvidenceReuseTests(unittest.TestCase):
    """CI-OPT-001-AC-12 rev5 offline_suite reuse through --enable-suite-reuse --evidence-dir
    (separated, off by default since 2026-11-19; fake suite/recorder/SDD)."""

    def setUp(self):
        from scripts import suite_reuse
        self.sr = suite_reuse
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.evidence = Path(self.temp.name) / "evidence"
        self.home = Path(self.temp.name) / "home"
        self.readset = {"schema": "readset/1", "complete": True, "partial_reasons": [], "repo_reads": [],
                        "outside_reads": [], "env_reads": [], "listings": [], "aliases": [], "trust_store": False,
                        "children": {"allowed": {}, "disallowed": [], "disallowed_count": 0}, "added_env": []}
        keep = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "HOME", "PATHEXT", "COMSPEC")
        self.environ = {**{k: os.environ[k] for k in keep if k in os.environ}, "OTHER": "1"}
        self.suite_runs = []
        # Synthetic temporary repository: no Git call touches the real checkout.
        self.repo = Path(self.temp.name) / "repo"
        (self.repo / "tests").mkdir(parents=True)
        (self.repo / "tests" / "test_x.py").write_text("x = 1\n", encoding="utf-8")
        commit_fixture(self.repo, ("user.name", "Offline fixture"), ("user.email", "offline@example.invalid"))

    def test_suite_lock_key_is_per_repository_not_per_commit_or_worktree(self):
        """CI-OPT-001 final cross review F05: equal input fingerprints from a docs-only
        commit or another worktree of the same repository wait on the same lock."""
        git = lambda *args: subprocess.run(["git", "--no-optional-locks", "-C", str(self.repo), *args],
                                           check=True, capture_output=True)
        before = self.sr.suite_lock_key(self.repo)
        (self.repo / "README.md").write_text("docs only\n", encoding="utf-8")
        git("add", "."); git("commit", "-q", "-m", "docs")
        other = Path(self.temp.name) / "other-worktree"
        git("worktree", "add", "-q", str(other))
        self.assertEqual(self.sr.suite_lock_key(self.repo), before)
        self.assertEqual(self.sr.suite_lock_key(other), before)
        elsewhere = Path(self.temp.name) / "elsewhere"
        elsewhere.mkdir()
        subprocess.run(["git", "--no-optional-locks", "-C", str(elsewhere), "init", "-q"], check=True, capture_output=True)
        self.assertNotEqual(self.sr.suite_lock_key(elsewhere), before)

    def fake_recorder(test):
        class Recorder:
            def __init__(self, root): pass
            def stop(self): pass
            def as_dict(self): return dict(test.readset)
            def write(self, path): Path(path).write_text(json.dumps(test.readset), encoding="utf-8")
        return Recorder

    def run_main(self, behavior="pass", environ=None, sdd_code=0):
        def run_suite(names=None):
            self.suite_runs.append(names)
            if getattr(self, "during_suite", None):
                self.during_suite()
            suite = unittest.TestSuite([case("synthetic", behavior), case("synthetic", "pass")])
            return unittest.TextTestRunner(stream=io.StringIO()).run(suite)
        stdout = io.StringIO()
        fixed = {"digest": "f" * 64, "files": 1}
        git = {"exe_sha256": "a" * 64, "version": "git version x", "config": "b" * 64}
        real_run = subprocess.run
        def selective_run(command, *args, **kwargs):
            # Only the SDD step is faked; Git calls of the fingerprint stay real.
            if any(str(part).endswith("check_sdd.py") for part in command):
                return subprocess.CompletedProcess(command, sdd_code)
            return real_run(command, *args, **kwargs)
        with patch.object(verify, "prepare_git_path"), patch.object(verify, "ROOT", self.repo), \
                patch.object(verify.subprocess, "run", side_effect=selective_run), \
                patch.object(verify, "_run_suite", side_effect=run_suite), \
                patch("scripts.readset.Recorder", self.fake_recorder()), \
                patch.object(self.sr, "runtime_manifest", return_value=fixed), \
                patch.object(self.sr, "git_identity", return_value=git), \
                patch.dict(os.environ, environ or self.environ, clear=True), patch.object(sys, "path", list(sys.path)), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            code = verify.main(["--base", "fake-base", "--enable-suite-reuse", "--evidence-dir", str(self.evidence),
                                "--lock-home", str(self.home)])
        lines = stdout.getvalue().strip().splitlines()
        return code, (json.loads(lines[-1]) if lines else None)

    def test_execute_then_reuse_then_reexecute_after_input_change(self):
        code, first = self.run_main()
        self.assertEqual((code, first["suite_execution"], first["executed_tests"], first["tests_run"]), (0, "executed", 2, 2))
        self.assertRegex(first["suite_fingerprint"], r"^[0-9a-f]{64}$")
        files = list(self.evidence.glob("suite-*.json"))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].name, "suite-" + first["evidence_sha256"] + ".json")
        code, second = self.run_main()
        self.assertEqual((code, second["suite_execution"], second["executed_tests"], second["reused_test_count"]),
                         (0, "reused", 0, 2))
        self.assertEqual(second["tests_run"], 2)
        self.assertEqual(second["source_evidence"][2], "evidence:" + first["evidence_sha256"])
        self.assertEqual(len(self.suite_runs), 1)  # the reuse did not run the suite
        code, third = self.run_main(environ={**self.environ, "OTHER": "2"})
        self.assertEqual(third["suite_execution"], "executed")
        self.assertEqual(third["reuse_decision"], "rejected")
        self.assertIn("FINGERPRINT_CHANGED", third["reuse_reasons"])
        self.check_reuse_off_installs_no_recorder_child_hook_or_fingerprint()

    def check_reuse_off_installs_no_recorder_child_hook_or_fingerprint(self):
        """CI-OPT-001 2026-11-19: without --enable-suite-reuse the verifier never imports
        the reuse feature or scripts/readset.py, patches no builtin/os/sqlite3/Popen/socket
        entry, adds no BATON_READSET_* or readset_site to itself or a child, and computes no
        fingerprint (poisoned modules stay untouched); the summary is not_configured."""
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join([str(verify.ROOT / "src"), str(verify.ROOT)])
        probe = subprocess.run([sys.executable, "-X", "utf8", "-c", REUSE_OFF_PROBE], cwd=verify.ROOT, env=env,
                               capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(probe.returncode, 0, probe.stderr[-3000:])
        data = json.loads(probe.stdout.strip().splitlines()[-1])
        self.assertEqual((data["codes"], data["touched"], len(data["seen"])), ([0, 0], [], 2))
        for seen in data["seen"]:
            self.assertEqual(seen, {"changed": [], "modules": [], "env": True, "child": True,
                                    "environ_enumerations": 0})
        for summary in data["summaries"]:
            self.assertEqual((summary["status"], summary["suite_execution"], summary["suite_fingerprint"],
                              summary["reuse_decision"], summary["executed_tests"], summary["tests_run"]),
                             ("PASS", "executed", None, "not_configured", 1, 1))
            self.assertNotIn("evidence_sha256", summary)

    def test_failed_run_is_recorded_but_never_reused_and_sdd_failure_runs_nothing(self):
        code, first = self.run_main(behavior="failure")
        self.assertEqual((code, first["status"], first["suite_execution"]), (1, "FAIL", "executed"))
        code, second = self.run_main()
        self.assertEqual(second["suite_execution"], "executed")
        self.assertEqual(len(self.suite_runs), 2)
        code, third = self.run_main(sdd_code=5)
        self.assertEqual((code, third), (5, None))
        self.assertEqual(len(self.suite_runs), 2)

    def test_tampered_or_renamed_evidence_is_ignored(self):
        self.run_main()
        file = next(self.evidence.glob("suite-*.json"))
        file.write_text(file.read_text(encoding="utf-8").replace('"tests_run": 2', '"tests_run": 9'), encoding="utf-8")
        code, again = self.run_main()
        self.assertEqual(again["suite_execution"], "executed")

    def test_resolver_change_during_suite_makes_evidence_unstable(self):
        """Review P1 (4506c02): resolver state is compared before and after the suite."""
        calls = iter(range(1000))
        with patch.object(self.sr, "resolver_identity", side_effect=lambda: "r%d" % next(calls)):
            code, summary = self.run_main()
        self.assertEqual((code, summary["status"], summary["verified_evidence_eligible"]), (1, "FAIL", False))

    def test_listing_changed_by_the_suite_uses_the_fallback_and_is_not_reused(self):
        """CI-OPT-001 re-review N03/N05: a directory the suite listed and then wrote into
        takes the exact-state fallback (whose record must be valid), keeps the passing run
        as evidence that is not reusable, and the next run executes again."""
        watched = Path(self.temp.name) / "watched"
        watched.mkdir()
        self.readset = dict(self.readset, listings=[{"path": str(watched), "scope": "outside", "ok": True,
                                                     "entries": []}])
        self.during_suite = lambda: (watched / "own-output.txt").write_text("x", encoding="utf-8")
        self.assertTrue(self.sr.valid_readset({**self.readset, "complete": False, "partial_reasons": ["EXACT_STATE"],
                                               "listings": []}))
        code, first = self.run_main()
        self.assertEqual((code, first["status"], first["verified_evidence_eligible"]), (0, "PASS", True))
        self.assertFalse(first["readset_complete"])
        self.assertRegex(first["suite_fingerprint"], r"^[0-9a-f]{64}$")
        self.assertIn("evidence_sha256", first)
        evidence = json.loads(next(self.evidence.glob("suite-*.json")).read_text(encoding="utf-8"))
        self.assertIn("FINGERPRINT_LISTING_CHANGED_DURING_RUN", json.dumps(evidence))
        self.during_suite = None
        code, second = self.run_main()
        self.assertEqual(second["suite_execution"], "executed")
        self.assertEqual(len(self.suite_runs), 2)

    def test_listing_and_content_change_together_is_unstable(self):
        """CI-OPT-001 3rd review R301 (reviewer's reproduction): a listing change and an
        outside content change in one run fail the run; a change the recorder itself saw
        (INPUT_CHANGED_DURING_RUN in its read set) fails it too."""
        base = self.readset
        watched = Path(self.temp.name) / "watched"
        watched.mkdir()
        outside = Path(self.temp.name) / "outside.cfg"
        outside.write_text("before", encoding="utf-8")
        self.readset = dict(self.readset, listings=[{"path": str(watched), "scope": "outside", "ok": True, "entries": []}],
                            outside_reads=[{"path": str(outside), "via": "open", "sha256": self.sr._content(outside)}])
        def change():
            (watched / "new.txt").write_text("x", encoding="utf-8")
            outside.write_text("after", encoding="utf-8")
        self.during_suite = change
        code, summary = self.run_main()
        self.assertEqual((code, summary["status"], summary["verified_evidence_eligible"]), (1, "FAIL", False))
        self.during_suite = None
        self.readset = dict(self.readset, listings=[], outside_reads=[], complete=False,
                            partial_reasons=["INPUT_CHANGED_DURING_RUN"])
        code, summary = self.run_main()
        self.assertEqual((code, summary["status"], summary["verified_evidence_eligible"]), (1, "FAIL", False))
        self.check_unreadable_input_and_a_changed_input_is_unstable(base)  # 4th review R402

    def check_unreadable_input_and_a_changed_input_is_unstable(self, base):
        """CI-OPT-001 4th review R402 (reviewer's reproduction): one input becomes
        unreadable, another changes and a listed directory gets a new file; the run
        is unstable, not eligible evidence."""
        watched = Path(self.temp.name) / "watched-r402"
        watched.mkdir()
        first = Path(self.temp.name) / "a.cfg"
        second = Path(self.temp.name) / "b.cfg"
        for path in (first, second):
            path.write_text("before", encoding="utf-8")
        self.readset = dict(base, listings=[{"path": str(watched), "scope": "outside", "ok": True, "entries": []}],
                            outside_reads=[{"path": str(p), "via": "open", "sha256": self.sr._content(p)}
                                           for p in (first, second)])
        real = self.sr._content
        def change():
            (watched / "new.txt").write_text("x", encoding="utf-8")
            second.write_text("after", encoding="utf-8")
        self.during_suite = change
        with patch.object(self.sr, "_content", lambda path: None if Path(path) == first else real(path)):
            code, summary = self.run_main()
        self.assertEqual((code, summary["status"], summary["verified_evidence_eligible"]), (1, "FAIL", False))

    def test_lock_home_requires_evidence_dir(self):
        with patch.object(verify, "prepare_git_path"), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit):
            verify.main(["--lock-home", str(self.home)])
        with patch.object(verify, "prepare_git_path"), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit):
            verify.main(["--enable-suite-reuse", "--readset-out", "x.json", "--lock-home", str(self.home)])
        self.check_reuse_options_require_the_switch_and_run_nothing()

    def check_reuse_options_require_the_switch_and_run_nothing(self):
        """CI-OPT-001 2026-11-19: the reuse feature is off unless --enable-suite-reuse; its
        options alone are a usage error (exit 2) before SDD or any suite runs."""
        for argv in (["--evidence-dir", str(self.evidence)], ["--lock-home", str(self.home)],
                     ["--readset-out", "x.json"], ["--evidence-dir", str(self.evidence), "--lock-home", str(self.home)],
                     ["--enable-suite-reuse"],
                     # 23rd review R2304: an explicitly empty value is given, and invalid.
                     ["--evidence-dir", ""], ["--lock-home", ""], ["--readset-out", ""],
                     ["--enable-suite-reuse", "--evidence-dir", ""], ["--enable-suite-reuse", "--readset-out", " "],
                     ["--enable-suite-reuse", "--evidence-dir", str(self.evidence), "--lock-home", ""]):
            with self.subTest(argv=argv), patch.object(verify, "prepare_git_path") as prepare, \
                    patch.object(verify.subprocess, "run") as checked, patch.object(verify, "_run_suite") as suite, \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                verify.main(["--base", "fake-base", *argv])
            self.assertEqual(caught.exception.code, 2)
            prepare.assert_not_called(); checked.assert_not_called(); suite.assert_not_called()


if __name__ == "__main__":
    unittest.main()
