"""Run BATON's existing offline tests and SDD; no provider/auth/install commands."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
LEFT, FOUND = set(), set()  # --left-to-ci: the names, and those of them in the suite


def prepare_git_path():
    """Use the selected Git for Windows installation without its launcher."""
    if sys.platform != "win32":
        return
    selected = shutil.which("git.exe")
    if not selected:
        return
    launcher = Path(selected)
    if launcher.name.casefold() != "git.exe" or launcher.parent.name.casefold() not in {"bin", "cmd"}:
        return
    for system in ("mingw64", "ucrt64", "clangarm64"):
        direct = launcher.parent.parent / system / "bin"
        if (direct / "git.exe").is_file():
            os.environ["PATH"] = os.pathsep.join([str(direct), os.environ.get("PATH", "")])
            return


class ModuleProgressResult(unittest.TextTestResult):
    """Observe module transitions without changing unittest's suite or accounting."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._module = None
        self._started = time.monotonic()

    def startTest(self, test):
        module = type(test).__module__
        if module != self._module:
            if self._module is not None:
                self.stream.write("\n")
            self.stream.write(
                f"[verify] {module} start: {self.testsRun} tests done, "
                f"{time.monotonic() - self._started:.1f}s elapsed\n")
            self.stream.flush()
            self._module = module
        super().startTest(test)


def _summary(result, **suite):
    eligible = (result.wasSuccessful() and result.testsRun > 0 and not result.skipped
                and not result.expectedFailures)
    value = {"status": "PASS" if result.wasSuccessful() and result.testsRun > 0 else "FAIL",
             "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
             "skipped": len(result.skipped), "expected_failures": len(result.expectedFailures),
             "verified_evidence_eligible": eligible,
             "scope": "offline_tests_only", "live_provider_validation": "NOT_RUN"}
    value.update(suite)
    return value


def _discover():
    found = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    if not LEFT:
        return found
    from scripts import suite_groups
    tests = list(suite_groups.flatten(found))
    FOUND.update(test.id() for test in tests if test.id() in LEFT)
    return unittest.TestSuite(test for test in tests if test.id() not in LEFT)


def _run_suite(names=None):
    suite = unittest.defaultTestLoader.loadTestsFromNames(names) if names is not None else _discover()
    return unittest.TextTestRunner(verbosity=1, resultclass=ModuleProgressResult).run(suite)


def _run_split(group, workers, left=None):
    """(result, what a machine group adds to the summary). One process when there is nothing to share."""
    if not group and workers == 1:
        return _run_suite(), {}
    from scripts import suite_groups
    tests = everything = list(suite_groups.flatten(_discover()))
    if group:
        tests = suite_groups.machine_group(everything, *group)
    workers = min(workers, len(suite_groups.parts(tests)))
    if workers > 1:
        result = suite_groups.run_parallel(ROOT, tests, workers, group and "/".join(map(str, group)), left)
    else:
        result = unittest.TextTestRunner(verbosity=1, resultclass=ModuleProgressResult).run(unittest.TestSuite(tests))
    if not group:
        return result, {}
    names = sorted(test.id() for test in everything)
    # One group is never evidence for the whole suite, so it has its own scope and is not eligible.
    return result, {"scope": "offline_tests_group", "group": "/".join(map(str, group)), "group_tests": len(tests),
                    "suite_tests": len(names), "suite_ids": hashlib.sha256("\n".join(names).encode()).hexdigest(),
                    "verified_evidence_eligible": False}


def _group(value):
    index, count = (int(part) for part in value.split("/"))
    if not 1 <= index <= count:
        raise ValueError(value)
    return index, count


def disabled_suite_fields(result):
    """Summary fields when the separated suite reuse feature is off (2026-11-19 user
    decision): the whole offline_suite was executed; reuse is not configured, which is
    neither a pass nor a failure of the run."""
    return {"suite_execution": "executed", "suite_fingerprint": None, "executed_tests": result.testsRun,
            "reused_test_count": None, "source_evidence": [], "reuse_decision": "not_configured",
            "reuse_reasons": [], "equality_checks": {}}


REUSE_ONLY_OPTIONS = (("--evidence-dir", "evidence_dir"), ("--lock-home", "lock_home"), ("--readset-out", "readset_out"))


def main(argv=None):
    for name in ("BATON_V1_QUICK_GIT", "BATON_V1_QUICK_GIT_OUTSIDE"): os.environ.pop(name, None)  # the whole suite asks the real Git (VERIFY-LITE-001 AC-07)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base")
    parser.add_argument("--ci", action="store_true")
    parser.add_argument("--enable-suite-reuse", action="store_true",
                        help="Opt in to the separated, disabled-by-default CI-OPT-001 AC-12 rev5 "
                             "offline_suite reuse and input observation (scripts/suite_reuse.py)")
    parser.add_argument("--readset-out", metavar="PATH", help="Requires --enable-suite-reuse")
    parser.add_argument("--evidence-dir", metavar="DIR",
                        help="Requires --enable-suite-reuse: Task evidence directory for offline_suite reuse/evidence")
    parser.add_argument("--lock-home", metavar="DIR", help="Requires --evidence-dir: directory for the per-fingerprint lock")
    parser.add_argument("--workers", type=int, metavar="N",
                        help="Processes that share the suite on this machine (default: one per CPU, at most 8; 1 is the old order)")
    parser.add_argument("--group", type=_group, metavar="I/N",
                        help="Only part I of N of the suite, for N machines. Never evidence for the whole suite by itself")
    parser.add_argument("--left-to-ci", type=Path, metavar="FILE",
                        help="Test names that cannot run here. They do not run, and the result is no evidence for the whole suite")
    parser.add_argument("--worker", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--worker-folder", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.workers is not None and args.workers < 1:
        parser.error("--workers must be at least 1")
    if args.left_to_ci and (args.ci or args.group or args.enable_suite_reuse):
        parser.error("--left-to-ci is for a local run of the whole suite")
    if args.left_to_ci:
        LEFT.update(args.left_to_ci.read_text(encoding="utf-8").split())
    if args.enable_suite_reuse and (args.group or args.workers is not None):
        parser.error("--enable-suite-reuse runs the whole suite in one process")
    # 23rd review R2304: an option is given when it is not None; an empty value is an error.
    for flag, name in REUSE_ONLY_OPTIONS:
        value = getattr(args, name)
        if value is not None and not args.enable_suite_reuse:
            parser.error(f"{flag} requires --enable-suite-reuse")
        if value is not None and not value.strip():
            parser.error(f"{flag} must not be empty")
    if args.enable_suite_reuse and args.evidence_dir is None and args.readset_out is None:
        parser.error("--enable-suite-reuse requires --evidence-dir or --readset-out")
    if args.lock_home is not None and args.evidence_dir is None:
        parser.error("--lock-home requires --evidence-dir")
    prepare_git_path()
    if args.worker is not None:  # a process of run_parallel: the caller has checked SDD and adds up the results
        sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
        from scripts import suite_groups
        tests = list(suite_groups.flatten(_discover()))
        if args.group:
            tests = suite_groups.machine_group(tests, *args.group)
        return suite_groups.run_worker(tests, args.worker_folder, args.worker, ModuleProgressResult)
    # sdd_static always runs first on the current state and is never reused.
    command = [sys.executable, "-X", "utf8", str(ROOT / "scripts/check_sdd.py")]
    if args.base: command += ["--base", args.base]
    if args.ci: command += ["--ci"]
    checked = subprocess.run(command, cwd=ROOT, timeout=120)
    if checked.returncode: return checked.returncode
    # Environment inputs before any recorder additions; collected only for the opted-in
    # reuse feature (23rd review R2302: no input observation while it is off).
    environ = dict(os.environ) if args.enable_suite_reuse else None
    sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    if args.enable_suite_reuse:
        # The only import of the reuse feature (and of scripts/readset.py).
        from scripts import suite_reuse
        return suite_reuse.verify_main(args, environ, root=ROOT, run_suite=_run_suite, summarize=_summary,
                                       disabled_fields=disabled_suite_fields)
    from scripts import suite_groups
    result, extra = _run_split(args.group, args.workers or suite_groups.default_workers(), args.left_to_ci)
    if FOUND:
        extra.update(left_to_ci=sorted(FOUND), verified_evidence_eligible=False)
    print(json.dumps(_summary(result, **disabled_suite_fields(result), **extra), sort_keys=True))
    return 0 if result.wasSuccessful() and result.testsRun > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
