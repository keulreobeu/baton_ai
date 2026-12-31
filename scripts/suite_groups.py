"""Split the offline suite over machines and processes without losing a test (V3-SPLIT-001).

A machine group is a fixed part of the suite: every machine that checks out the same commit
computes the same groups, and together they hold every test once. Inside a machine, processes
take the next free part until none is left. The caller compares what ran with what it found.
"""
from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

CI_GROUPS = 3  # machines for each Python version, .github/workflows/verify.yml
MAX_WORKERS = 8
# tests/git_sites.py compares what these reach, so one machine runs all of them.
TOGETHER = frozenset({"tests.test_assurance", "tests.test_auto_review", "tests.test_rd"})
PART_SECONDS = 30
ALIVE_SECONDS = 60
# Seconds on GitHub Windows (run 52752917455). They only balance the parts: an old or missing
# number makes a run slower, never smaller.
SECONDS = {
    "tests.test_verification_shadow": 563, "tests.test_assurance": 194, "tests.test_handoff_flow_cli": 162,
    "tests.test_flow_runtime": 154, "tests.test_rd": 148, "tests.test_ladder": 128, "tests.test_auto_review": 121,
    "tests.test_handoff": 111, "tests.test_ci_plan": 91, "tests.test_flow_evidence": 85, "tests.test_parallel": 80,
    "tests.test_quota_wait": 66, "tests.test_git_lifecycle": 65, "tests.test_provider_chain": 64,
    "tests.test_wiki_memory": 63, "tests.test_managed_harness": 42, "tests.test_notify": 29,
    "tests.test_observability": 28, "tests.test_adapter_contract": 24, "tests.test_readset": 16,
    "tests.test_wiki_lifecycle": 15, "tests.test_memory": 15, "tests.test_knowledge": 13,
    "tests.test_verify_environment": 11, "tests.test_harness_operations": 10, "tests.test_sdd": 10}


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def parts(tests):
    """[(seconds, module, tests)], the slowest first. A slow module becomes several parts."""
    modules = {}
    for test in tests:
        modules.setdefault(type(test).__module__, []).append(test)
    found = []
    for name, items in modules.items():
        seconds = SECONDS.get(name, max(1, len(items) / 20))
        count = min(len(items), max(1, round(seconds / PART_SECONDS)))
        found.extend((seconds / count, name, items[index::count]) for index in range(count))
    return sorted(found, key=lambda part: (-part[0], part[1]))


def machine_group(tests, index, count):
    """The tests of machine `index` (from 1) of `count`, in the order they were found."""
    if not 1 <= index <= count:
        raise ValueError("GROUP")
    groups = [[0, set()] for _ in range(count)]
    units = parts(tests)
    together = [part for part in units if part[1] in TOGETHER]
    units = [part for part in units if part[1] not in TOGETHER]
    if together:
        units.insert(0, (sum(part[0] for part in together), "", [test for part in together for test in part[2]]))
    for seconds, _, items in units:
        group = min(groups, key=lambda group: group[0])
        group[0] += seconds
        group[1].update(id(test) for test in items)
    return [test for test in tests if id(test) in groups[index - 1][1]]


def default_workers():
    return max(1, min(MAX_WORKERS, os.cpu_count() or 1))


def abandoned(folder):
    """The process that started this one is gone: it touches this file all the time."""
    late = lambda: time.time() - (folder / "alive").stat().st_mtime > ALIVE_SECONDS
    if not late():
        return False
    time.sleep(2)  # after the PC slept, the file is old for a moment
    return late()


class Claims(unittest.TestSuite):
    """The parts of the suite as one suite. Each process takes the next part nobody took.

    One suite, so that unittest sees every change of module and class and runs their fixtures.
    """
    _cleanup = False

    def __init__(self, units, folder):
        super().__init__()
        self.units, self.folder = units, folder

    def __iter__(self):
        for index, (_, _, items) in enumerate(self.units):
            if (self.folder / f"{index}.claim").exists():
                continue
            if abandoned(self.folder):
                return
            try:
                os.close(os.open(self.folder / f"{index}.claim", os.O_CREAT | os.O_EXCL))
            except FileExistsError:
                continue
            yield from items


def git_places():
    """What tests/git_sites.py saw in this process."""
    module = sys.modules.get("tests.git_sites")
    return [[test, sorted(places)] for test, places in module._sites.items()] if module else []


def run_worker(tests, folder, number, result_class):
    ran, seconds = [], Counter()

    class Recorded(result_class):
        def startTest(self, test):
            ran.append(test.id())
            self.began = time.monotonic()
            super().startTest(test)

        def stopTest(self, test):
            super().stopTest(test)
            seconds[type(test).__module__] += time.monotonic() - self.began
    result = unittest.TextTestRunner(verbosity=1, resultclass=Recorded).run(Claims(parts(tests), folder))
    report = {"ran": ran, "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
              "skipped": len(result.skipped), "expected_failures": len(result.expectedFailures),
              "unexpected_successes": len(result.unexpectedSuccesses), "git_places": git_places(), "seconds": seconds}
    (folder / f"{number}.json").write_text(json.dumps(report), encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


class Total:
    """The processes' results with the fields of a unittest result that the summary reads."""

    def __init__(self, tests, reports, codes):
        count = lambda key: sum(report[key] for report in reports if report)
        self.testsRun = count("tests_run")
        self.failures, self.errors, self.skipped, self.expectedFailures = (
            range(count(key)) for key in ("failures", "errors", "skipped", "expected_failures"))
        self.problems = []
        if not all(reports) or any(codes):
            self.problems.append(f"a process failed: exit codes {codes}")
        if count("unexpected_successes"):
            self.problems.append("unexpected successes")
        found = Counter(test.id() for test in tests)
        ran = Counter(name for report in reports if report for name in report["ran"])
        if found != ran or self.testsRun != len(tests):
            self.problems.append(f"found {len(tests)} tests and ran {self.testsRun}: missing {sorted((found - ran))[:5]}, "
                                 f"extra {sorted((ran - found))[:5]}")
        self.problems.extend(unreached(tests, reports))
        if self.problems and not (self.failures or self.errors):
            self.errors = range(len(self.problems))  # the summary must not say that nothing failed

    def wasSuccessful(self):
        return not (self.problems or self.failures or self.errors)


def unreached(tests, reports):
    """The check of tests/git_sites.py over all processes. One process alone holds only some of the tests."""
    if not any(type(test).__module__ in TOGETHER for test in tests):
        return []
    from baton.orchestrator import SAMPLE_TESTS
    from tests import git_sites
    seen = {}
    for report in reports:
        for test, places in (report or {}).get("git_places", []):
            seen.setdefault(test, set()).update(places)
    left = git_sites.missing(seen, SAMPLE_TESTS)
    if left is None:
        return ["SAMPLE_TESTS did not all run"]
    return [f"SAMPLE_TESTS no longer reach {place} ({test})" for place, test in sorted(left.items())]


def priority(group):
    """On someone's Windows PC the tests, and what they start, give way to the programs in use. A CI machine has no other user."""
    return {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name == "nt" and not group else {}


def run_parallel(root, tests, workers, group=None):
    """Run the tests in several processes of this machine. Prints each process's output when all have ended."""
    began = time.monotonic()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        folder, jobs = Path(name), []
        try:
            (folder / "alive").touch()
            for number in range(workers):
                log = open(folder / f"{number}.log", "wb")
                command = [sys.executable, "-X", "utf8", str(root / "scripts/verify_environment.py"), "--worker", str(number),
                           "--worker-folder", str(folder), *(["--group", group] if group else [])]
                jobs.append((subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                              **priority(group)), log))
            waiting = set(range(workers))
            while waiting:
                for number in sorted(waiting):
                    if jobs[number][0].poll() is not None:
                        waiting.discard(number)
                        print(f"[verify] process {number + 1}/{workers} ended with {jobs[number][0].returncode} after "
                              f"{time.monotonic() - began:.1f}s", file=sys.stderr, flush=True)
                (folder / "alive").touch()
                time.sleep(0.2)
        finally:
            for process, log in jobs:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                log.close()
        codes = [process.returncode for process, _ in jobs]
        reports = []
        for number in range(workers):
            path = folder / f"{number}.json"
            reports.append(json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None)
        for number in sorted(range(workers), key=lambda number: codes[number] != 0):  # what failed is printed last
            for line in (folder / f"{number}.log").read_text(encoding="utf-8", errors="replace").splitlines():
                # Callers look for the summary as a JSON line. What a test printed must not look like one.
                print("> " + line if line.lstrip().startswith("{") else line, file=sys.stderr)
    seconds = Counter()
    for report in reports: seconds.update((report or {}).get("seconds", {}))
    print("[verify] seconds by module: " + ", ".join(f"{name} {spent:.0f}" for name, spent in seconds.most_common() if spent >= 1),
          file=sys.stderr, flush=True)  # to correct SECONDS by
    total = Total(tests, reports, codes)
    for problem in total.problems:
        print(f"[verify] {problem}", file=sys.stderr, flush=True)
    return total
