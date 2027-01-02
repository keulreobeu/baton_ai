"""Bounded planner, scheduler, router, validation and recovery control loop."""
from __future__ import annotations

import json
import hashlib
import os
import re
import shutil
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from threading import Event

from .contracts import HarnessError, safe, digest, encode
from .isolation import check_scope, git, pack_context, prepare_worktree, repository_lock, snapshot
from .execution import RunRequest
from .group import earlier_note, spend
from . import ladder as steps
from .managed import ACTIVE, NOT_NOW, ManagedStore
from .providers import PROVIDERS, REFUSED, check_provider


# CI-VTIER-001 re-review N01: planner unittest checks record what actually ran through
# unittest's own TestResult callbacks instead of parsing console text (test bodies can
# print look-alike lines, and a prefix without a newline hides a real one).
_RECORDED_UNITTEST = r'''
import json, sys, unittest
out, names = sys.argv[1], sys.argv[2:]
record = {"schema": "unittest-record/1", "started": [], "passed": [], "failed": [], "skipped": []}
class Result(unittest.TextTestResult):
    def startTest(self, test):
        record["started"].append(test.id()); super().startTest(test)
    def addSuccess(self, test):
        record["passed"].append(test.id()); super().addSuccess(test)
    def addFailure(self, test, err):
        record["failed"].append(test.id()); super().addFailure(test, err)
    def addError(self, test, err):
        record["failed"].append(test.id()); super().addError(test, err)
    def addSkip(self, test, reason):
        record["skipped"].append(test.id()); super().addSkip(test, reason)
    def addSubTest(self, test, subtest, err):
        if err is not None: record["failed"].append(test.id())
        super().addSubTest(test, subtest, err)
    def addExpectedFailure(self, test, err):
        record["failed"].append(test.id()); super().addExpectedFailure(test, err)
    def addUnexpectedSuccess(self, test):
        record["failed"].append(test.id()); super().addUnexpectedSuccess(test)
result = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(
    unittest.defaultTestLoader.loadTestsFromNames(names))
record.update(tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
              skipped_count=len(result.skipped), expected_failures=len(result.expectedFailures),
              unexpected_successes=len(result.unexpectedSuccesses), successful=result.wasSuccessful())
with open(out, "w", encoding="utf-8") as stream:
    json.dump(record, stream)
sys.exit(0 if result.wasSuccessful() else 1)
'''


# VERIFY-LITE-001: V1 batches run at the same time. Four keeps room for other work on the PC.
FAST_WORKERS = min(4, os.cpu_count() or 1)


# VERIFY-LITE-001 AC-06: a V1 runs only the samples of these modules, which spend nearly all their time in Git.
# The other tests of them run in the V2 or V3 before an approval. tests/git_sites.py checks in every run of the
# whole suite that the samples still reach each place where these modules make BATON call Git.
SLOW_TESTS = ("tests.test_assurance", "tests.test_auto_review", "tests.test_rd")
SAMPLE_TESTS = (
    *("tests.test_assurance.AssuranceTests.test_" + name for name in (
        "a_change_that_cannot_be_committed_is_not_approved", "a_clean_check_that_just_failed_is_shown_as_failed",
        "a_dependent_task_waits_until_the_change_is_merged", "direct_approval_keeps_the_other_conditions",
        "strict_repeats_the_checks_in_a_new_folder", "the_page_takes_an_answer_to_a_question", "token_counts_never_guess",
        "upper_case_names_are_reviewed_and_committed_as_git_spells_them")),
    *("tests.test_auto_review.AutoReviewTests.test_" + name for name in (
        "a_reviewer_that_changes_files_is_void", "hidden_or_masked_content_is_never_passed", "the_fix_count_survives_an_automatic_retry")),
    *("tests.test_rd.RDTests.test_" + name for name in (
        "only_recorded_files_reach_the_evaluation", "promotion_writes_a_draft_and_never_merges", "the_critic_is_blind_first_and_reads_only")))


def split_slow(ids, failures=()):
    """(the selected tests a V1 runs, those left for the V2 or V3).

    What failed last time is never left: the test, or its module when a fixture failed. Nothing is left when a failure
    does not say which test it was, or when no other test would run."""
    names, modules = set(), set()
    for failure in failures:
        if not failure or failure.get("kind") != "tests": continue
        if not failure["names"] or not all(name.startswith("tests.") for name in failure["names"]): return sorted(ids), []
        for name in failure["names"]:
            if name.rsplit(".", 1)[1].startswith("test"): names.add(name)
            else: modules.add(".".join(name.split(".")[:2]))  # setUpClass and the like
    def leave(i):
        module = i.rsplit(".", 2)[0]
        return module in SLOW_TESTS and module not in modules and i not in SAMPLE_TESTS and i not in names
    left = [i for i in ids if leave(i)]
    kept = sorted(set(ids) - set(left))
    return (kept, left) if kept else (left, [])


def deferred_tests(checks):
    """How many selected V1 tests this validation did not run."""
    return sum(check["planner"].get("deferred", {}).get("tests", 0) for check in checks or [] if isinstance(check.get("planner"), dict))


def left_to_ci_tests(checks):
    """How many selected tests cannot run inside the restriction and are left to the CI (CHANGE-CHECK-001 AC-07)."""
    return sum(check["planner"].get("left_to_ci", {}).get("tests", 0) for check in checks or [] if isinstance(check.get("planner"), dict))


def owed_modules(checks):
    """{"deferred_modules": the slow test modules still to run before an approval}, or {} when these checks say nothing new."""
    left = [check["planner"]["deferred_modules"] for check in checks or [] if isinstance(check.get("planner"), dict) and "deferred_modules" in check["planner"]]
    return {"deferred_modules": left[0]} if left else {}


def direct_git_path(path, selected):
    """PATH that skips the launcher of Git for Windows: it adds a process to every git call of a test."""
    launcher = Path(selected) if selected else None
    if launcher and launcher.name.casefold() == "git.exe" and launcher.parent.name.casefold() in {"bin", "cmd"}:
        for system in ("mingw64", "ucrt64", "clangarm64"):
            direct = launcher.parent.parent / system / "bin"
            if (direct / "git.exe").is_file(): return os.pathsep.join([str(direct), path])
    return path


def fast_batches(ids, workers=None, limit=24000):
    """Deal the selected V1 test IDs out in turn, so slow neighbours in one module spread.

    Every ID lands in exactly one batch. A batch over the Windows argv bound is split."""
    count = workers or FAST_WORKERS
    batches = []
    for dealt in (ids[start::count] for start in range(min(count, len(ids)))):
        batch, size = [], 0
        for test in dealt:
            if batch and size + len(test) + 1 > limit:
                batches.append(batch)
                batch, size = [], 0
            batch.append(test)
            size += len(test) + 1
        batches.append(batch)
    return batches


def read_unittest_record(path):
    """The recorded run, or None when missing or malformed (never a pass)."""
    try:
        with open(path, encoding="utf-8") as stream:
            record = json.load(stream)
    except (OSError, ValueError):
        return None
    lists = ("started", "passed", "failed", "skipped")
    counts = ("tests_run", "failures", "errors", "skipped_count", "expected_failures", "unexpected_successes")
    if not (isinstance(record, dict) and record.get("schema") == "unittest-record/1"
            and all(isinstance(record.get(k), list) and all(isinstance(i, str) for i in record[k]) for k in lists)
            and all(type(record.get(k)) is int and record[k] >= 0 for k in counts)
            and type(record.get("successful")) is bool):
        return None
    # CI-VTIER-001 3rd review R01: the record must agree with itself. Deliberate forgery
    # by the test code in the same process is accepted as CI-OPT-001 RA-4.
    started, passed = record["started"], record["passed"]
    if not (len(set(started)) == len(started) == record["tests_run"]
            and len(set(passed)) == len(passed) and set(passed) <= set(started)
            and len(record["skipped"]) == record["skipped_count"]
            and len(record["failed"]) == (record["failures"] + record["errors"]
                                          + record["expected_failures"] + record["unexpected_successes"])
            and record["successful"] == (record["failures"] == 0 and record["errors"] == 0
                                         and record["unexpected_successes"] == 0)):
        return None
    # 4th review R401: a batch with no failure, error, skip, expected failure or
    # unexpected success must show a success for every test it started (a test whose
    # result never arrived is not proven). Failed batches keep fixture errors as is.
    clean = not (record["failures"] or record["errors"] or record["skipped_count"]
                 or record["expected_failures"] or record["unexpected_successes"])
    if clean and set(started) != set(passed):
        return None
    return record


def proven_tests(record):
    """IDs that started, succeeded and never failed (a failed subTest is a failure)."""
    return (set(record["started"]) & set(record["passed"])) - set(record["failed"]) - set(record["skipped"])


def validation_status(checks):
    """CI-VTIER-001 re-review N04: what the planner's own tests showed, apart from
    validation_passed (no declared or planner check failed). "not_run" means no planner
    test ran and is never test evidence; None means no planner (generic root)."""
    for check in checks or []:
        planner = check.get("planner") if isinstance(check, dict) else None
        if isinstance(planner, dict):
            status = planner.get("actual_status")
            return status if status in {"passed", "failed", "not_run"} else "failed"
    return None


STOP_REASONS = {"pause", "cancel", "timeout"}


def validation_stop_reason(checks):
    """5th review R502: a validation stopped by pause, cancel or the time budget, seen in
    the planner check or in any of its nested executed checks (a declared check that
    already failed does not receive the nested stop reason). None when not stopped."""
    # 6th review R603: every top-level check (a second declared check, a project without
    # a planner) and every nested planner check.
    for check in checks or []:
        if not isinstance(check, dict):
            continue
        planner = check.get("planner")
        nested = planner.get("executed_checks") or [] if isinstance(planner, dict) else []
        for item in [check, *nested]:
            if isinstance(item, dict) and item.get("stop_reason") in STOP_REASONS:
                return item["stop_reason"]
    return None


def mark_state_changed(results):
    """A check result whose tree changed after it ran proves nothing about the current tree.
    CI-VTIER-001 8th review R801: also applied when the change appears after validate returned."""
    for result in results or []:
        if not isinstance(result, dict):
            continue
        result["exit_code"] = 2
        result["state_changed"] = True
        # 6th review R603: a stop reason (pause/cancel/timeout) is kept.
        if result.get("stop_reason") not in STOP_REASONS:
            result["stop_reason"] = "validation_state_changed"
    return results


def official_v3_fields(checks, *, stopped=False):
    """CI-VTIER-001 3rd review R02: an unresolved official V3 failure is kept in the Task
    result apart from the latest validation. A V3 that failed sets it; only a complete,
    passing V3 clears it; a stopped V3 leaves it as it was. {} when no V3 ran."""
    for check in checks or []:
        planner = check.get("planner") if isinstance(check, dict) else None
        if isinstance(planner, dict) and planner.get("effective_tier") == "V3":
            # 4th review R402: a V3 whose own process was stopped (pause, cancel or the
            # Task time budget) is no result either.
            if stopped or check.get("stop_reason") or validation_stop_reason(checks):
                return {}
            ok = (planner.get("actual_status") == "passed" and planner.get("execution_complete") is True
                  and all(isinstance(c, dict) and c.get("exit_code") == 0 and not c.get("stop_reason") for c in checks))
            return {"official_v3_unresolved": not ok}
    return {}


def settled_validation(checks, *, stopped=False):
    """4th review R402: the one rule every path that ends a validation applies.

    A stopped validation (or none) is no result: validation_passed false, status
    null, the official V3 flag left as it was. Otherwise the status and V3 flag come
    from the checks; callers decide validation_passed from their own criteria."""
    if stopped or checks is None:
        owed = owed_modules(checks)  # a stopped validation settles nothing, but what it left out is still owed
        return {"validation_passed": False, "validation_status": None, **(owed if owed.get("deferred_modules") else {})}
    if validation_stop_reason(checks):
        # Callers route a stopped validation to their stop branch first (5th review R502);
        # this keeps the status empty and the V3 flag unchanged if one reaches here.
        return {"validation_status": None}
    return {"validation_status": validation_status(checks), **official_v3_fields(checks), **owed_modules(checks)}


CLEARED_VALIDATION = {"validation_passed": False, "validation_status": None}


def persisted_text(value):
    from .execution import redact
    value = redact(value)
    try: safe(value)
    except HarnessError: return "[diagnostic redacted]"
    return value


def validation_planner():
    """Load controller-owned policy, never an arbitrary connected-project script."""
    import importlib.util
    import types
    directory = Path(__file__).resolve().parents[2] / "scripts"
    if not (directory / "ci_plan.py").is_file():
        return None
    package_name = "_baton_validation_" + digest(str(directory))[:12]
    if package_name not in sys.modules:
        package = types.ModuleType(package_name)
        package.__path__ = [str(directory)]
        sys.modules[package_name] = package
    name = package_name + ".ci_plan"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, directory / "ci_plan.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException as exc:
            # Never reuse a partially initialised policy, including after an
            # interrupted import. Preserve cancellation/exit exceptions.
            sys.modules.pop(name, None)
            if not isinstance(exc, Exception):
                raise
            raise HarnessError("validation_planner_unavailable") from None
    return sys.modules[name]


BATON_MARKERS = ("src/baton/orchestrator.py", "scripts/verify_environment.py",
                 "scripts/check_sdd.py", "docs/sdd/traceability.json")


def baton_development_root(root):
    """Bounded development-root identity, independent of planner bootstrap.

    Reads only pyproject metadata and marker existence; never imports or executes
    candidate code. True = BATON development root, False = generic project,
    None = BATON markers present but the project name cannot be established.
    """
    import tomllib
    root = Path(root)
    try:
        if not all((root / marker).is_file() for marker in BATON_MARKERS):
            return False
        project = root / "pyproject.toml"
        if project.is_symlink() or not project.is_file() or project.stat().st_size > 256 * 1024:
            return None
        name = tomllib.loads(project.read_text(encoding="utf-8-sig")).get("project", {}).get("name")
    except (OSError, ValueError, UnicodeError, AttributeError, RecursionError):
        return None
    if not isinstance(name, str):
        return None
    return name == "baton-ai"


SUITE_EQUALITY = {"equal", "different", "unknown", "missing"}


def official_suite(summary):
    """CI-OPT-001 AC-12 rev5 fields of the official verifier summary, or None if malformed."""
    if not isinstance(summary, dict):
        return None
    execution = summary.get("suite_execution")
    fp, executed, reused = summary.get("suite_fingerprint"), summary.get("executed_tests"), summary.get("reused_test_count")
    refs, decision = summary.get("source_evidence", []), summary.get("reuse_decision")
    equality = summary.get("equality_checks", {})
    hexfp = isinstance(fp, str) and re.fullmatch(r"[a-f0-9]{64}", fp) is not None
    if (execution not in {"executed", "reused", "not_run"} or type(executed) is not int or executed < 0
            or not isinstance(refs, list) or not isinstance(equality, dict)
            or any(not isinstance(k, str) or v not in SUITE_EQUALITY for k, v in equality.items())
            or decision not in {"accepted", "rejected", "not_requested", "not_configured"}):
        return None
    # not_configured (reuse feature off, 2026-11-19): a full execution with no fingerprint.
    # It records only that reuse is off; success still comes from the executed counts.
    if execution == "executed" and not (reused is None and decision != "accepted"
                                        and (fp is None if decision == "not_configured" else hexfp)):
        return None
    if execution != "executed" and decision == "not_configured":
        return None
    if execution == "reused" and not (hexfp and type(reused) is int and reused > 0 and decision == "accepted"
                                      and len(refs) == 3 and all(isinstance(r, str) for r in refs)
                                      and summary.get("tests_run") == executed + reused):
        return None
    if execution == "executed" and summary.get("tests_run") != executed:
        return None
    return {"suite_execution": execution, "suite_fingerprint": fp if hexfp else None, "executed_tests": executed,
            "reused_test_count": reused if execution == "reused" else None, "source_evidence": list(refs),
            "reuse_decision": decision, "equality_checks": dict(sorted(equality.items()))}


def suite_observation(effective, status, suite):
    """Map a V3 result onto the ci.validation suite_execution table."""
    if effective != 3:
        return {"suite_execution": None, "suite_fingerprint": None, "reused_test_count": None}
    if suite is None or status == "not_run":
        # Planner/SDD or verifier failure before a trustworthy suite result.
        return {"suite_execution": "not_run", "suite_fingerprint": None, "reused_test_count": None}
    return {"suite_execution": suite["suite_execution"], "suite_fingerprint": suite["suite_fingerprint"],
            "reused_test_count": suite["reused_test_count"]}


class Orchestrator:
    def __init__(self, store: ManagedStore, providers=None, runtime_client=None, *, queue_checks=False):
        self.store = store
        self.queue_checks, self.queued = queue_checks, 0.0  # PARALLEL-001: test in turn; the wait is not the Task's time
        self._maintained, self._told = 0, False
        if providers is None:
            from .providers import create_providers
            providers = create_providers()
        self.providers = providers
        self.runtime_client = runtime_client

    def control(self, task, lease):
        row = self.store.get(task)
        if row["lease"] != lease: return "cancel"
        return row["control"]

    def finish(self, task, lease, state, **result):
        wiki_due = False
        if "changed_files" in result and "auto_review" not in result:
            # REVIEW-001: a review speaks only for the files it saw. Open findings stay for the unfinished fix.
            from .auto_review import outdated
            stored = self.store.get(task)["result"]
            review = stored.get("auto_review")
            if isinstance(review, dict) and (review.get("status") != "changes_requested" or result.get("validation_passed") is True):
                stale = outdated(review, result["changed_files"], stored.get("base_commit"))
                if stale: result["auto_review"] = stale
        waited = self.store.get(task)["result"].get("quota_wait")
        if "quota_wait" not in result and isinstance(waited, dict) and waited.get("status") == "resuming":
            # LIMIT-001: the resumed run stopped before it began.
            from .quota_wait import close
            result["quota_wait"] = close(waited, result.get("reason") or "not_resumed")
        if result.get("validation_passed") is True and result.get("validation_status") == "not_run":
            # 3rd review R03: no planner test ran, so nothing is recorded as verified.
            result["wiki"] = {"action": "SKIP", "reason": "validation_not_run", "blocking": False}
        elif result.get("validation_passed") is True:
            wiki_due = True
        # 5th review R501: a control that arrived after the last stop check turns this
        # settlement into PAUSED/CANCELLED in the same transaction (no validation result,
        # lease released) instead of failing and leaving the lease held.
        from .runtime import SETTLEMENT_HEADROOM, store_wiki_outcome
        try:
            # CI-VTIER-001 9th review R901: as on the Orca path, a first step that keeps the
            # lease for the Wiki outcome reserves that outcome's space.
            row = self.store.update(task, lease, state, result=result, release=not wiki_due, yield_to_control=True,
                                    headroom=SETTLEMENT_HEADROOM if wiki_due else steps.ANSWER_ROOM if result.get("author_question") else 0)
        except HarnessError as exc:
            if str(exc) != "unsafe_payload": raise
            row, wiki_due = self._settle_unrecordable(task, lease, result, None, "result_unrecordable"), False
        if wiki_due:
            # The Wiki records a verification only once the validation result is stored as
            # the settled result; the lease is held until the Wiki outcome is stored too.
            wiki = None
            if row["state"] == state:
                from .wiki_cli import assess
                wiki = assess(self.store, task, result)
                if state == "COMPLETED" and wiki.get("blocking"):
                    state = "REVIEW_REQUIRED"
            final = state if wiki else row["state"]
            row = store_wiki_outcome(
                lambda outcome: self.store.update(task, lease, final, result={"wiki": outcome},
                                                  release=True, yield_to_control=True),
                wiki,
                lambda outcome: self._settle_unrecordable(task, lease, result, outcome, "wiki_outcome_unrecordable"))
        state = row["state"]
        self.store.observe_idle_state(task)
        if state == "COMPLETED":
            from .autocommit import auto_commit_task
            return auto_commit_task(self.store, task)
        return self.store.export(task)

    def _settle_unrecordable(self, task, lease, result, wiki, reason):
        """CI-VTIER-001 9th review R901: a settlement the record cannot hold ends with no pass,
        in one write that also releases the lease. Stored fields count too, so the large
        validation and diagnostic fields are cleared (as in the Orca compact fallback)."""
        stored = self.store.get(task)["result"]
        compact = {"validation_passed": False, "validation_status": None, "reason": reason,
                   **({"official_v3_unresolved": True} if result.get("official_v3_unresolved") is True else {}),
                   "validation": [], "changed_files": {}, "summary": None, "provider_events": [],
                   "resume_point": None, "wiki": wiki,
                   "candidate": None, "review_evidence": None, "integration_evidence": None,
                   "base_history": [{"base_sha": item.get("base_sha")} for item in stored.get("base_history", [])]}
        return self.store.update(task, lease, "BLOCKED", result=compact, release=True, yield_to_control=True)

    def run(self, task_id):
        from .runtime import dispatch, execution_lock
        row = self.store.get(task_id)
        if row["task"]["execution"].get("runtime") == "orca":
            return dispatch(self.store, task_id, self.runtime_client)
        target = Path(row["worktree"]) if row["worktree"] else self.store.directory / "worktrees" / task_id
        with execution_lock(self.store.root, "task", task_id):
            from .runtime import assert_no_external_assignment
            assert_no_external_assignment(self.store, task_id, target)
            with execution_lock(self.store.root, "worktree", target.resolve()):
                assert_no_external_assignment(self.store, task_id, target)
                self._run(task_id)
                return self.store.export(task_id)

    def _run(self, task_id):
        from . import untouched
        from .confine import available
        untouched.check_repository(self.store)
        if self.store.startable(task_id): available(self.store)  # a PC that cannot run the checks says so before an AI starts or a try is used
        row = self.store.claim(task_id)
        lease, task = row["lease"], row["task"]
        limit = steps.attempt_limit(task["execution"], row["result"])
        started, self.queued = time.monotonic(), 0.0
        def spent():
            """The seconds of this run that count against the Task's time limit."""
            return time.monotonic() - started - self.queued
        metrics = None
        closed = False
        kept = {}  # SELECT-001: what this run already settled; a pause or an error on the way to storing it must not lose it
        def close_metrics():
            nonlocal closed
            if metrics and not closed:
                closed = True
                self.store.observe(task_id, "end_attempt", metrics, self.store.get(task_id), spent())
        def stop():
            reason = self.control(task_id, lease)
            if reason: return reason
            if spent() + row["elapsed"] >= task["execution"]["total_timeout_seconds"]:
                return "timeout"
            return None
        try:
            tree = prepare_worktree(self.store, row)
            base = row["result"].get("base_commit") or git(tree, "rev-parse", "HEAD").strip()
            if git(tree, "rev-parse", "HEAD").strip() != base:
                raise HarnessError("worktree_head_changed")
            # Measure the code/config actually executed, not the dirty controller
            # checkout. No model request occurs before these identities are fixed.
            metrics = self.store.observe(task_id, "begin", row, tree)
            if metrics:
                self.store.update(task_id, lease, "PLANNING", result={"metrics_run_id": metrics["run_id"]})
            self.store.update(task_id, lease, "PLANNING", worktree=str(tree), result={"base_commit": base, **CLEARED_VALIDATION,
                              "author_worker": "local:" + task_id + ":" + str(row["attempt"])})
            files, record = untouched.starting_files(self.store, row, tree, base, new=not row["worktree"])
            self.store.update(task_id, lease, "PLANNING", result={"file_record": record})
            before = snapshot(tree); check_scope(task, before)
            untouched.check_files(task, tree, files, before)
            packed = pack_context(task, tree, row["result"].get("validation"), keys=True) + earlier_note(self.store, task)
            from . import author_report, knowledge_use
            plain, used, given = packed, None, False
            if task["execution"].get("knowledge"):
                packed, used = knowledge_use.attach(task, self.store.root, packed, extra=author_report.GUIDE if task["execution"].get("author_report") is True else "")
                self.store.update(task_id, lease, "PLANNING", result={"knowledge": used})
            # PROVIDER-001: an automatic retry, or a workspace that already holds changes, stays on the
            # provider last reached. Only a clean operator resume starts from the first one again.
            ladder = task["execution"].get("ladder")
            chain = ladder or task["execution"].get("providers")
            position = row["result"].get("ladder_index", 0) if ladder else row["result"].get("provider_index", 0) if chain and (row["result"].get("retry_cause") or before) else 0
            provider_name = chain[position]["provider"] if chain else task["execution"]["preferred_provider"]
            if not chain and row["result"].get("retry_cause") == "answered":
                provider_name = row["result"].get("provider") or provider_name  # whoever asked goes on
            authors = list(row["result"].get("author_providers", []))
            history = list(row["result"].get("provider_attempts", []))
            switched, searched = False, len(history)
            from . import quota_wait
            from .routing import check_local
            reports = task["execution"].get("author_report") is True
            waited = row["result"].get("quota_wait")
            if chain and isinstance(waited, dict) and waited.get("status") == "resuming":
                # LIMIT-001: an automatic resume continues only the state that was stopped, inside its time limit.
                reason = ("quota_wait_expired" if quota_wait.expired(waited) else
                          "quota_wait_workspace_changed" if digest(before) != waited["files_hash"] else None)
                if reason:
                    return self.finish(task_id, lease, "WAITING_FOR_PROVIDER", reason=reason, quota_wait=quota_wait.close(waited, reason))
                position = waited["provider_index"]; provider_name = chain[position]["provider"]
                self.store.update(task_id, lease, "PLANNING", result={"quota_wait": {**waited, "status": "resumed"}, "reason": None})
            from .auto_review import fix_note
            review = row["result"].get("auto_review")

            def handover():
                """Tell a provider about unfinished files of an earlier one. Their HEAD and scope are checked."""
                if not chain or not before or not set(authors) - {provider_name}: return ""
                return ("\n\nUnfinished changes from an earlier attempt are already in this "
                        "workspace; inspect and continue them instead of starting over: " + ", ".join(list(before)[:50]))

            def exhausted(blocked):
                """No listed provider can go on: wait for the subscription window when the Task allows it."""
                if not task["execution"].get("wait_for_quota"):
                    return self.finish(task_id, lease, "WAITING_FOR_PROVIDER", reason=blocked)
                scope = {}
                if ladder:
                    # SELECT-001: only this search, from the confirmed step on. Earlier steps and searches do not count.
                    first = self.store.get(task_id)["result"].get("ladder_index", 0)
                    scope = {"names": list(dict.fromkeys(step["provider"] for step in ladder[first:])), "first": first}
                record = quota_wait.plan(task, waited, history[searched if ladder else 0:], position, before, blocked, attempt=row["attempt"],
                                         limit=steps.attempt_limit(task["execution"], row["result"]), **scope, elapsed=row["elapsed"] + spent())
                return self.finish(task_id, lease, "WAITING_FOR_PROVIDER", quota_wait=record,
                                   reason="quota_wait" if record["status"] == "waiting" else blocked)

            def leave(cause, detail, reset_at=None):
                """Move to the next listed provider: None, or the reason for stopping instead."""
                nonlocal position, provider_name, switched
                history.append({"attempt": row["attempt"], "provider": provider_name, "outcome": cause, "detail": detail,
                                "at": quota_wait.now(), **({"reset_at": reset_at} if reset_at else {})})
                # Any change in the workspace is unfinished work of an earlier provider, whichever attempt wrote it.
                following = steps.next_provider(ladder, position) if ladder else position + 1 if position + 1 < len(chain) else None
                blocked = ("provider_chain_exhausted" if following is None else
                           "partial_changes_require_review" if before and not task["execution"]["continue_partial"] else None)
                moved = {} if blocked else {"previous_provider": provider_name,
                                            "switch_reason": cause + ("_partial_changes" if before else "_no_new_changes")}
                self.store.update(task_id, lease, "RUNNING", result={"provider_attempts": history, "retry_cause": None, **moved})
                if blocked: return blocked
                position = following
                provider_name, switched = chain[position]["provider"], True
                return None

            while True:
                reason = stop()
                if reason:
                    return self.finish(task_id, lease, "PAUSED" if reason == "pause" else "CANCELLED" if reason == "cancel" else "INTERRUPTED", reason=reason)
                if ladder:
                    stored = self.store.get(task_id)["result"]
                    change = steps.apply(ladder, stored, row["attempt"], quota_wait.now())
                    if change:
                        self.store.update(task_id, lease, "RUNNING", result=change)
                        if "ladder_index" in change:
                            position, searched, row["result"]["session_id"] = change["ladder_index"], len(history), None
                            provider_name, switched = ladder[position]["provider"], False
                provider, spec = self.providers.get(provider_name), PROVIDERS.get(provider_name)
                if provider is None or spec is None:
                    if spec is None:  # a saved Task may name an AI that BATON no longer has; a person picks another
                        return self.finish(task_id, lease, "BLOCKED", reason="provider_removed", blocked_provider=provider_name)
                    return self.finish(task_id, lease, "WAITING_FOR_PROVIDER", reason="provider_unavailable")
                checked = check_provider(provider_name, provider, tree, stop, self.store.root)
                kind, detail = checked.refused, checked.detail
                if kind and not stop():  # a control or timeout during the check is handled above
                    detail = persisted_text(detail)[:500]
                    if chain and kind in {"not_installed", "auth"}:
                        blocked = leave(kind, detail)
                        if not blocked: continue
                        return exhausted(blocked)
                    state = "WAITING_FOR_PROVIDER" if kind in {"not_installed", "unavailable"} else "BLOCKED"
                    return self.finish(task_id, lease, state, reason=REFUSED[kind], blocked_provider=provider_name, provider_check=detail)
                if kind: continue
                if ladder: check_local(self.store.root, task["execution"], "author", position)
                earlier_authors = list(authors)
                if provider_name not in authors: authors.append(provider_name)
                if review and review.get("status") not in {"changes_requested", "stale"}:
                    review = {**review, "status": "stale"}  # the author is about to change what it covered
                self.store.update(task_id, lease, "RUNNING", result={"provider": provider_name, "retry_cause": None,
                                  **({"blocked_provider": None, "provider_check": None} if row["result"].get("blocked_provider") else {}),
                                  "author_providers": authors, **({"auto_review": review} if review else {}),
                                  **({"provider_index": position} if chain else {}),
                                  # A session belongs to one provider and must not be resumed by another.
                                  **({} if row["result"].get("provider") == provider_name and not switched else {"session_id": None})})
                fallback_run = provider_name != task["execution"]["preferred_provider"]
                values = {"attempt": row["attempt"], "fallback": fallback_run}
                if chain:
                    values.update(model=chain[position].get("model"), effort=chain[position].get("effort"))
                if (spec.resumes and not switched and row["result"].get("provider") == provider_name
                        and row["result"].get("session_id") and task["execution"].get("resume_session", True)):
                    values["session_id"] = row["result"]["session_id"]
                remaining = int(task["execution"]["total_timeout_seconds"] - row["elapsed"] - spent())
                values["timeout_seconds"] = min(task["execution"]["timeout_seconds"], max(1, remaining))
                cause = row["result"].get("retry_cause")
                purpose = ("fallback" if (switched if chain else fallback_run) else "repair" if fix_note(review) else "initial" if row["attempt"] == 1
                           else "repair" if cause == "validation_failed" else "retry" if cause in {"network", "rate_limit"} else "unknown")
                extra = handover() + fix_note(review) + steps.answers_note(row["result"]) + (author_report.GUIDE if reports else "")
                if used and used["items"] and not knowledge_use.fits(packed + extra):
                    if used.get("topic"): raise HarnessError("context_too_large")  # a cleanup never goes on with part of its notes
                    packed, used = plain, {**used, "items": used["items"] if given else [], "dropped": "no_room"}  # findings or a handover need the room; the notes are only reference
                    self.store.update(task_id, lease, "RUNNING", result={"knowledge": used})
                if task["execution"].get("group") and not spend(self.store, task["execution"]["group"]):
                    return self.finish(task_id, lease, "BLOCKED", reason="group_run_limit", changed_files=before)
                invocation = self.store.observe(task_id, "invocation", metrics, provider_name, purpose) if metrics else None
                row["result"]["retry_cause"] = None  # Consumed; immutable prior events retain the cause.
                if invocation:
                    values["usage_sink"] = lambda observation: self.store.observe(task_id, "usage", metrics, invocation, observation)
                invocation_started = time.monotonic()
                with untouched.guarded(self.store, tree):
                    outcome = checked.run(RunRequest.from_task(task, packed + extra, tree, **values))
                given = True
                if invocation:
                    self.store.observe(task_id, "end_invocation", metrics, invocation, outcome, time.monotonic() - invocation_started)
                if ladder and outcome.status == "success":
                    # This step's model ran to its end, so a later start or search begins here.
                    stored = self.store.get(task_id)["result"]; confirmed = stored.get("ladder_index", 0)
                    if position != confirmed:
                        kept.update(ladder_index=position, session_id=outcome.session_id, ladder_history=[
                            *stored.get("ladder_history", []), steps.moved(confirmed, position, history[-1]["outcome"], row["attempt"], quota_wait.now())])
                    searched = len(history)
                if git(tree, "rev-parse", "HEAD").strip() != base: raise HarnessError("worktree_head_changed")
                after = snapshot(tree); check_scope(task, after)
                untouched.check_files(task, tree, files, after)
                # Provider output is sanitized a second time at the persistence boundary.
                # The report is read before the summary is cut: it stands at the end of the answer.
                report = author_report.read(outcome.summary) if reports else None
                summary = persisted_text(author_report.without_dropped(outcome.summary, report) if report else outcome.summary)[:12000]
                ran = {"session_id": outcome.session_id, "usage": outcome.usage, "summary": summary, "changed_files": after,
                       "provider_events": outcome.events[-100:], **({"author_report": {**report, "provider": provider_name}} if report else {})}
                asked = outcome.status == "success" and report and report.get("question")
                if asked: kept["author_question"] = {"text": asked, "provider": provider_name, "files_hash": digest(after)}
                if kept: kept.update(ran)
                if report:
                    notes = knowledge_use.keep_notes(self.store.root, task_id, provider_name, report, self.store.get(task_id)["result"].get("memory_notes"))
                    try:
                        if notes: self.store.update(task_id, lease, "RUNNING", result={"memory_notes": notes})
                    except HarnessError as exc:
                        if str(exc) != "unsafe_payload": raise
                        # A full record cannot hold the list; the Task goes on and its history says so.
                        with self.store.tx() as c: self.store.event(c, task_id, "memory_notes", {"saved": len(notes["saved"]), "error": notes["error"] or "record_full"})
                reason = stop()
                if reason:
                    return self.finish(task_id, lease, "PAUSED" if reason == "pause" else "CANCELLED" if reason == "cancel" else "INTERRUPTED",
                                       reason=reason, **{"changed_files": after, **kept})
                if asked:
                    return self.finish(task_id, lease, "BLOCKED", reason="author_question", **kept)
                self.store.update(task_id, lease, "RUNNING", result={**ran, **kept})
                kept.clear()
                if outcome.status != "success":
                    error = outcome.error or "unknown"
                    if chain and error in {"quota", "quota_exhausted", "auth", "not_installed"}:
                        if error == "not_installed":
                            # The program vanished after the check: no process ran, so it wrote nothing.
                            authors[:] = earlier_authors
                            self.store.update(task_id, lease, "RUNNING", result={"author_providers": authors})
                        elif error != "auth":
                            self.store.update(task_id, lease, "QUOTA_EXHAUSTED", result={"reason": error})
                        before = after
                        blocked = leave(error, "during_run", outcome.reset_at)
                        if not blocked: continue
                        return exhausted(blocked)
                    if error in {"quota", "quota_exhausted"}:
                        self.store.update(task_id, lease, "QUOTA_EXHAUSTED", result={"reason": error})
                        fallback = task["execution"]["fallback_provider"]
                        if (task["execution"]["allow_fallback"] and fallback != provider_name and fallback in self.providers
                                and after == before):
                            self.store.update(task_id, lease, "RUNNING", result={"switch_reason": "quota_no_new_changes", "previous_provider": provider_name})
                            provider_name = fallback
                            # No fallback loops, even if another provider also reports quota.
                            task["execution"]["allow_fallback"] = False
                            continue
                        if task["execution"]["allow_fallback"] and fallback not in self.providers and fallback != "none":
                            return self.finish(task_id, lease, "WAITING_FOR_PROVIDER", reason="fallback_provider_disabled")
                        return self.finish(task_id, lease, "WAITING_FOR_PROVIDER", reason="quota_or_changes_require_review")
                    if error in {"rate_limit", "network"} and after == before:
                        if row["attempt"] < limit:
                            self.store.update(task_id, lease, "RETRYING", result={"reason": error, "retry_cause": error}, release=True)
                            close_metrics()
                            self.store.ready(task_id, automatic=True)
                            return self._run(task_id)
                    return self.finish(task_id, lease, "BLOCKED" if error in {"auth", "permission", "unknown"} else "FAILED", reason=error)
                self.store.update(task_id, lease, "VALIDATING")
                validation_started, queued = time.monotonic(), self.queued
                validation = self.validate_clean(task_id, task, tree, stop, base, after, files, stage="in_progress")
                if metrics:
                    self.store.observe(task_id, "phase", metrics, "validation", time.monotonic() - validation_started - (self.queued - queued))
                reason = stop() or validation_stop_reason(validation)
                if reason:
                    # 3rd review R02/R03: a stopped validation is no result; stale status is cleared.
                    return self.finish(task_id, lease, "PAUSED" if reason == "pause" else "CANCELLED" if reason == "cancel" else "INTERRUPTED", reason=reason,
                                       **settled_validation(validation, stopped=True), **self._confirmed_failure(task, validation, tree, base, after))
                final_changes = snapshot(tree); check_scope(task, final_changes)
                if git(tree, "rev-parse", "HEAD").strip() != base: raise HarnessError("worktree_head_changed")
                if final_changes != after:
                    # CI-VTIER-001 8th review R801: the checks ran on the files of `after`;
                    # different file contents now are no validated tree (BLOCKED, no pass).
                    raise HarnessError("validation_state_changed")
                passed = all(c["exit_code"] == 0 for c in validation)
                if passed:
                    # Kept now: a review that asks for changes or is stopped ends this pass without storing its result.
                    if owed_modules(validation):
                        kept.update(owed_modules(validation))
                        self.store.update(task_id, lease, "VALIDATING", result=owed_modules(validation))
                        kept.pop("deferred_modules")  # stored; the next author run keeps only what it settles itself
                    state = "REVIEW_REQUIRED"  # Completion always requires independent evidence.
                    if task["execution"].get("review_providers"):
                        review = self._auto_review(task_id, lease, task, tree, base, final_changes, validation, authors,
                                                   review, stop, metrics, lambda: int(task["execution"]["total_timeout_seconds"] - row["elapsed"] - spent()))
                        reason = stop()
                        if reason in {"pause", "cancel"}:
                            return self.finish(task_id, lease, "PAUSED" if reason == "pause" else "CANCELLED", reason=reason, **CLEARED_VALIDATION,
                                               **self._open_findings(task, review, tree, base, final_changes))
                        if git(tree, "rev-parse", "HEAD").strip() != base: raise HarnessError("worktree_head_changed")
                        if snapshot(tree) != final_changes: raise HarnessError("validation_state_changed")
                        if review["status"] == "changes_requested" and not reason:
                            # The author that wrote last fixes the findings; the checks then run again.
                            before = final_changes
                            continue
                        if task["execution"].get("assurance") == "strict" and review["status"] == "passed":
                            stopped = self._clean_check(task_id, lease, task, tree, base, final_changes, stop, "in_progress")
                            if stopped: return stopped
                    return self.finish(task_id, lease, state, validation=validation, validation_passed=True,
                                       changed_files=final_changes, **settled_validation(validation))
                due = {}
                if ladder:
                    failure, unclear = steps.verdict(validation)
                    again = failure and steps.stuck(ladder, self.store.get(task_id)["result"], failure)
                    if unclear or again:
                        # Not the model's fault as far as anyone can tell, or nothing left to try: a person decides.
                        return self.finish(task_id, lease, "FAILED", reason=unclear or "ladder_exhausted", validation=validation,
                                           validation_passed=False, changed_files=final_changes,
                                           **({"last_failure": failure} if failure else {}), **settled_validation(validation))
                    due = {"ladder_due": failure}
                    kept.update(due)
                if row["attempt"] < limit:
                    self.store.update(task_id, lease, "RETRYING", result={"validation": validation, "validation_passed": False, **due,
                                                                      "retry_cause": "validation_failed",
                                                                      **settled_validation(validation)}, release=True)
                    close_metrics()
                    self.store.ready(task_id, automatic=True)
                    return self._run(task_id)
                return self.finish(task_id, lease, "FAILED", reason="validation_failed", validation=validation, validation_passed=False, **due,
                                   **settled_validation(validation))
        except HarnessError as exc:
            if self.store.get(task_id)["lease"] != lease:
                return self.store.export(task_id)
            reason = self.control(task_id, lease)
            return self.finish(task_id, lease, "PAUSED" if reason == "pause" else "CANCELLED" if reason == "cancel" else "BLOCKED", reason=str(exc),
                               **CLEARED_VALIDATION, **kept)
        except BaseException as exc:
            # No reflected exception text or provider diagnostics in state.
            try:
                self.finish(task_id, lease, "INTERRUPTED" if isinstance(exc, (KeyboardInterrupt, SystemExit)) else "BLOCKED", reason="runtime_error",
                            **CLEARED_VALIDATION, **kept)
            finally:
                if isinstance(exc, (KeyboardInterrupt, SystemExit)): raise
            return self.store.export(task_id)
        finally:
            close_metrics()

    def _same_files(self, tree, base, files):
        try: return snapshot(tree) == files and git(tree, "rev-parse", "HEAD").strip() == base
        except (HarnessError, OSError): return False

    def _confirmed_failure(self, task, checks, tree, base, files):
        """SELECT-001: a stop that comes after the checks ended does not undo the failure they confirmed."""
        if "ladder" not in task["execution"] or validation_stop_reason(checks) or not self._same_files(tree, base, files): return {}
        failure = steps.verdict(checks)[0]
        return {"ladder_due": failure} if failure else {}

    def _open_findings(self, task, review, tree, base, files):
        """The same for a review that ended with findings."""
        if "ladder" not in task["execution"] or review["status"] != "changes_requested" or not self._same_files(tree, base, files): return {}
        return {"auto_review": review, "ladder_due": steps.review_failure(review["findings"])}

    def _auto_review(self, task_id, lease, task, tree, base, manifest, checks, authors, previous, stop, metrics, remaining):
        """REVIEW-001: the stored `auto_review` record of one review round.

        `changes_requested` asks for a fix. Every other status ends the loop and leaves the
        result to a person: `passed`, `unresolved` (fix limit) or `stopped` with its reason.
        """
        from .auto_review import eligible
        def save(record):
            if stop() not in {"pause", "cancel"}:
                due = {"ladder_due": steps.review_failure(record["findings"])}
                try:
                    self.store.update(task_id, lease, "VALIDATING", result={"auto_review": record, **(
                        due if record["status"] == "changes_requested" and "ladder" in task["execution"] else {})})
                except HarnessError as exc:
                    if str(exc) != "control_requested": raise  # a pause or cancel just now: the caller stops next
        entries = [(entry, task, position) for position, entry in enumerate(task["execution"]["review_providers"])
                   if entry in eligible(task["execution"]["review_providers"], authors)]
        group = task["execution"].get("group")
        return self.review_round(task_id, task, entries, tree, base, manifest, checks, authors, previous, stop, metrics, remaining, save,
                                 (lambda: spend(self.store, group)) if group else lambda: True)

    def review_round(self, key, task, entries, tree, base, manifest, checks, authors, previous, stop, metrics, remaining, save, count):
        """One round by the first of `entries` that can review: (reviewer, the Task it was registered for, its position there).

        `save(record)` stores the outcome and `count()` says whether one more AI run is allowed.
        """
        task_id = key
        from .untouched import guarded
        from .auto_review import COPY_ERRORS, MAX_FIX_ROUNDS, NEXT_REVIEWER, REVIEWERS, manifest_hash, prompt_problem, readable, rejects, review_copy, review_material
        previous = previous if isinstance(previous, dict) else {}
        history = list(previous.get("history", []))
        fixes = previous.get("fixes", 0) + (previous.get("status") == "changes_requested")
        identity = manifest_hash(manifest, base)

        def settle(status, reason=None, entry=None, findings=()):
            record = {"status": status, "reason": reason, "fixes": fixes, "manifest_hash": identity,
                      "reviewer_provider": entry and entry["provider"], "reviewer_model": entry and entry.get("model"),
                      "author_providers": list(authors), "findings": list(findings), "history": history[-20:]}
            save(record)
            return record

        if previous.get("status") == "changes_requested" and previous.get("manifest_hash") == identity:
            return settle("stopped", "no_changes_after_findings", findings=previous["findings"])
        if validation_status(checks) == "not_run":
            return settle("stopped", "validation_not_run")
        if not manifest:
            return settle("stopped", "no_changes_to_review")
        for entry, registered, position in entries:
            name = entry["provider"]
            if (reason := stop()): return settle("stopped", reason)
            note = lambda outcome: history.append({"round": fixes, "provider": name, "outcome": outcome})
            provider, reviewer = self.providers.get(name), REVIEWERS["cli"]
            named = reviewer.uses(entry)
            if not named or name not in named or set(named) & set(authors):
                note("reviewer_not_independent"); continue
            if provider is None:
                note("not_installed"); continue
            def unsupported():
                """Why this registered reviewer may no longer run, or None."""
                if "ladder" not in registered["execution"]: return None
                from .routing import check_local
                try: check_local(self.store.root, registered["execution"], "reviewer", position)
                except HarnessError as exc: return str(exc)
            if reason := unsupported():
                note(reason); return settle("stopped", reason, entry)
            ended, runs, touched, shown, rejected = None, 0, False, False, False

            def ask(objective, context):
                """The answer of one checked, read-only run in the copy. The first failure ends the review, whatever the reviewer returns."""
                nonlocal ended, runs, touched, shown, rejected
                if ended: return None
                if problem := prompt_problem(objective, context):
                    ended = (problem, problem, False); return None
                checked = check_provider(name, provider, copy, stop, self.store.root)
                if checked.refused:
                    ended = (checked.refused, REFUSED[checked.refused] + ":" + persisted_text(checked.detail)[:300], checked.refused in {"not_installed", "auth"})
                    return None
                if problem := unsupported():  # the copy and the checks above took time
                    ended = (problem, problem, False); return None
                if not count():
                    ended = ("group_run_limit", "group_run_limit", False); return None
                invocation = self.store.observe(task_id, "invocation", metrics, name, "review") if metrics else None
                record_usage = (lambda observation: self.store.observe(task_id, "usage", metrics, invocation, observation)) if invocation else None
                request = RunRequest(objective, context, copy, "read-only", min(task["execution"]["timeout_seconds"], max(1, remaining())),
                                     entry.get("model"), entry.get("effort"), review=True, listed=True, usage_sink=record_usage)
                began = time.monotonic(); runs += 1
                with guarded(self.store, tree, copy): outcome = checked.run(request)
                if invocation:
                    self.store.observe(task_id, "end_invocation", metrics, invocation, outcome, time.monotonic() - began)
                # After every run: a later one could put back what this one changed.
                touched = touched or snapshot(copy, base=base) != manifest or git(copy, "rev-parse", "HEAD").strip() != base
                if touched: ended = ("changed_files", "reviewer_changed_files", False); return None
                if outcome.status == "success":
                    shown = shown or material.shown_in(objective + "\n" + context)
                    rejected = rejected or rejects(outcome.summary)
                    return outcome.summary
                error = outcome.error or "unknown"
                shown = error if re.fullmatch(r"[A-Za-z_]{1,40}", error) else "unknown"
                ended = (shown, "review_failed:" + shown, error in NEXT_REVIEWER)
                return None
            try:
                with review_copy(self.store, task_id, tree, base, manifest) as (copy, diff):
                    material, missing = review_material(task, manifest, diff, checks)
                    if missing: return settle("stopped", missing)
                    answer = reviewer.review(material, ask)
            except (HarnessError, OSError) as exc:
                if isinstance(exc, HarnessError) and str(exc) not in COPY_ERRORS: raise
                reason = str(exc) if str(exc).startswith("review_material_") else "review_copy_unavailable"
                note(reason)
                return settle("stopped", reason, entry)
            if touched:
                note("changed_files")
                return settle("stopped", "reviewer_changed_files", entry)
            if ended:
                outcome, reason, move_on = ended
                if outcome.startswith("review_material_"): return settle("stopped", reason)
                note(outcome)
                if move_on: continue
                return settle("stopped", reason, entry)
            answer = readable(answer) if runs else None  # a verdict needs a run of the AI it is recorded for
            if answer is None:
                reason = "unreadable_findings" if rejected else "unreadable_verdict"
                note(reason)
                return settle("stopped", reason, entry)
            verdict, findings = answer
            if verdict == "PASS" and not shown:
                note("review_material_not_shown")  # an AI that never saw the whole change cannot pass it
                return settle("stopped", "review_material_not_shown", entry)
            findings = [{**item, "file": persisted_text(item["file"]), "problem": persisted_text(item["problem"])} for item in findings]
            if any("[diagnostic redacted]" in item.values() for item in findings):
                note("findings_redacted")
                return settle("stopped", "findings_redacted", entry)
            note(verdict)
            if verdict == "PASS": return settle("passed", None, entry)
            return settle("changes_requested" if fixes < MAX_FIX_ROUNDS else "unresolved",
                          None if fixes < MAX_FIX_ROUNDS else "fix_limit_reached", entry, findings)
        return settle("stopped", "no_independent_reviewer")

    def _clean_check(self, task_id, lease, task, tree, base, manifest, stop, stage):
        """POLICY-001: run the Task's checks again in a new worktree that holds only the change.

        Stores the `clean_check` record. Returns the finished Task when the run must end here: on a
        pause or cancel, or when the checks fail without the files left in the author's workspace.
        """
        from .auto_review import COPY_ERRORS, manifest_hash, review_copy
        from .untouched import guarded, standing
        checks, reason = [], None
        try:
            with review_copy(self.store, task_id, tree, base, manifest, patch=True) as (copy, _):
                git(copy, "reset", "--quiet")  # `git diff --check` must see the change, as in the author's workspace
                before = standing(copy)
                with guarded(self.store, tree, copy): checks = self.validate(task, copy, stop, stage=stage, target_base=base)
                if snapshot(copy, base=base) != manifest or standing(copy) != before or git(copy, "rev-parse", "HEAD").strip() != base: reason = "checks_changed_files"
        except HarnessError as exc:
            if str(exc) not in COPY_ERRORS: raise
            reason = "clean_copy_unavailable"
        halted = stop() or validation_stop_reason(checks)
        if halted in {"pause", "cancel"}:
            return self.finish(task_id, lease, "PAUSED" if halted == "pause" else "CANCELLED", reason=halted, **CLEARED_VALIDATION)
        failed = any(check["exit_code"] != 0 for check in checks) and not halted
        status = "failed" if failed else "stopped" if halted or reason or not checks or validation_status(checks) == "not_run" else "passed"
        record = {"status": status, "reason": None if status in {"passed", "failed"} else halted or reason or "validation_not_run",
                  "manifest_hash": manifest_hash(manifest, base),
                  "checks": [{key: check.get(key) for key in ("argv", "exit_code", "test_count")} for check in checks][:20]}
        if snapshot(tree) != manifest or git(tree, "rev-parse", "HEAD").strip() != base: raise HarnessError("validation_state_changed")
        if failed:
            return self.finish(task_id, lease, "FAILED", reason="clean_check_failed", validation=checks, validation_passed=False,
                               clean_check=record, changed_files=manifest, **settled_validation(checks))
        self.store.update(task_id, lease, "VALIDATING", result={"clean_check": record})
        return None

    def _assure(self, task_id, lease, task, tree, base, manifest, checks, stop, stage, remaining):
        """The review and the clean check a chosen level still lacks for these files, on a person's `validate`."""
        level = task["execution"].get("assurance")
        if level not in {"standard", "strict"}: return None
        from .auto_review import manifest_hash
        stored = self.store.get(task_id); review = stored["result"].get("auto_review")
        if (not isinstance(review, dict)
                # Findings the author left unchanged are still open for the same files.
                or review.get("status") == "stale"
                or review.get("status") == "stopped" and review.get("reason") != "no_changes_after_findings"
                or review.get("manifest_hash") != manifest_hash(manifest, base)):
            metrics = self.store.observe(task_id, "begin", stored, tree); began = time.monotonic()
            if metrics: self.store.update(task_id, lease, "VALIDATING", result={"metrics_run_id": metrics["run_id"]})
            try:
                review = self._auto_review(task_id, lease, task, tree, base, manifest, checks,
                                           list(stored["result"].get("author_providers", [])), review, stop, metrics, remaining)
            finally:
                if metrics: self.store.observe(task_id, "end_attempt", metrics, self.store.get(task_id), time.monotonic() - began)
            reason = stop()
            if reason in {"pause", "cancel"}:
                return self.finish(task_id, lease, "PAUSED" if reason == "pause" else "CANCELLED", reason=reason, **CLEARED_VALIDATION,
                                   **self._open_findings(task, review, tree, base, manifest))
            if snapshot(tree) != manifest or git(tree, "rev-parse", "HEAD").strip() != base: raise HarnessError("validation_state_changed")
        if level == "strict" and review["status"] == "passed":
            return self._clean_check(task_id, lease, task, tree, base, manifest, stop, stage)
        return None

    def validate(self, task, tree, stop, *, stage="task_complete", target_base=None):
        """The checks of one Task. A run of a parallel worker waits for its turn; stopped while waiting, it has no result."""
        from . import confine
        def run():
            with confine.checks(self.store, tree, stop) as place:
                results = self._validate(task, tree, stop, place, stage=stage, target_base=target_base)
                return [{**check, **place.mark} for check in results]
        if not self.queue_checks: return run()
        from .parallel import RECORD_SECONDS, checks_turn
        recorded = self.queued
        def record():
            nonlocal recorded
            seconds, recorded = self.queued - recorded, self.queued
            self.store.exclude_wait(task["task_id"], seconds)
        def waited(seconds):
            self.queued += seconds
            if self.queued - recorded >= RECORD_SECONDS: record()  # a run that dies while waiting keeps what it recorded
        try:
            with checks_turn(self.store.root, stop, waited) as reason:
                record()
                return [] if reason else run()
        finally: record()  # also when Ctrl+C ends the wait

    def validate_clean(self, task_id, task, tree, stop, base, manifest, files, *, stage):
        """CHANGE-CHECK-001: the checks see the starting files and the change, and nothing else the author left."""
        from . import untouched
        with untouched.clean_folder(self.store, task_id, tree, base, manifest, files) as copy:
            before = untouched.standing(copy)
            with untouched.guarded(self.store, tree, copy):  # a test can also write where the user can
                checks = untouched.relocated(self.validate(task, copy, stop, stage=stage, target_base=base), copy, tree)
            untouched.check_files(task, tree, files, manifest)
            if not validation_stop_reason(checks): untouched.checks_left_alone(copy, base, manifest, before)
        return checks

    def _validate(self, task, tree, stop, place, *, stage, target_base):
        from .confine import left_to_ci
        from .execution import redact
        results = []
        # The optional API exposes fast/checkpoint validation; current completion
        # callers retain task_complete. No public validation-command relaxation.
        planner = validation_planner()
        try:
            planner_root = planner is not None and planner.baton_root(tree)
        except Exception:
            raise HarnessError("validation_planner_failed") from None
        if not planner_root and baton_development_root(tree) is not False:
            # Missing policy or unknown/disagreeing BATON identity cannot
            # silently degrade to declared-only checks. Generic roots retain
            # their own validation contract.
            raise HarnessError("validation_planner_unavailable" if planner is None
                               else "validation_planner_failed")
        local_plan, owed = None, []
        started = time.monotonic()
        total = task["execution"]["total_timeout_seconds"]
        def bounded_stop():
            return stop() or ("timeout" if time.monotonic() - started >= total else None)
        if planner_root:
            try:
                target_base = target_base or self.store.get(task["task_id"])["result"].get("base_commit")
                if not target_base:
                    raise HarnessError("validation_base_required")
                # CI-VTIER-001 review P2: an unresolved failure of the previous official V3
                # (possibly outside the current selection) raises this plan to V3.
                extra = {"outside_failures": True} if self._previous_official_failed(task) else {}
                # AC-06: what an earlier V1 of this Task left out must be part of this V2, whatever the graph says now.
                known = self.store.get(task["task_id"])["result"]
                owed = known.get("deferred_modules") or []
                if stage == "checkpoint" and owed:
                    modules = planner.inventory(tree)["modules"]  # a module the change deleted has nothing to run
                    extra["required"] = sorted(i for name in owed for i in modules.get(name, []))
                local_plan = planner.plan(tree, base=target_base, stage=stage, should_stop=bounded_stop, **extra)
                target_base = local_plan["target_base"]
                execution_state = planner.freeze(tree)
            except Exception:
                # Bootstrap/SDD failure must not turn into a successful full plan.
                raise HarnessError("validation_planner_failed") from None
            if execution_state != local_plan["code_identity"]:
                raise HarnessError("validation_state_changed")
        checks = list(task["validation"])
        internal, deferred, left = [], [], set()
        if local_plan is not None:
            tier = local_plan["effective_tier"]
            # CHANGE-CHECK-001 AC-07: tests that cannot run inside the restriction belong to the CI of the pull request.
            unable = left_to_ci(tree, target_base) if place.command else frozenset()
            left = unable if tier == "V3" else unable & (set(local_plan["selected_ids"]) | set(local_plan.get("required_ids", [])))
            if tier == "V3":
                # CI-OPT-001 2026-11-19: the separated offline_suite reuse feature is off, so
                # the official verifier executes the whole suite (reuse_decision
                # not_configured); sdd_static always runs inside the verifier.
                internal.append({"argv": [sys.executable, "-X", "utf8", str(tree / "scripts/verify_environment.py"), "--base", target_base],
                                 "acs": [], "official": True})
                if left:
                    names = place.notes / "left-to-ci.txt"; names.write_text("\n".join(sorted(left)), encoding="utf-8")
                    internal[-1]["argv"] += ["--left-to-ci", str(names)]
            else:
                here = [i for i in local_plan["selected_ids"] if i not in left]
                if here and tier == "V1":
                    failures = known.get("ladder_due"), known.get("last_failure"), steps.verdict(known.get("validation"))[0]
                    kept, deferred = split_slow(here, failures)
                    internal.extend({"argv": ["python", "-m", "unittest", *batch], "acs": [], "recorded": True,
                                     "parallel": True} for batch in fast_batches(kept))
                elif here:
                    targets = local_plan.get("selected_modules", here)
                    cut = {i.rsplit(".", 2)[0] for i in left}
                    targets = [t for t in targets if t not in cut] + [i for i in here if i.rsplit(".", 2)[0] in cut] if cut else targets
                    # Bound argv size on Windows, preserving the entire selection.
                    batches, batch, size = [], [], 0
                    for target in targets:
                        if batch and size + len(target) + 1 > 24000:
                            batches.append(batch); batch, size = [], 0
                        batch.append(target); size += len(target) + 1
                    if batch: batches.append(batch)
                    for batch in batches:
                        # Runs through _RECORDED_UNITTEST; the recorded IDs are checked
                        # against the plan below (re-review N01).
                        internal.append({"argv": ["python", "-m", "unittest", *batch], "acs": [], "recorded": True})
                if tier == "V2":
                    internal.append({"argv": [sys.executable, "-X", "utf8", str(tree / "scripts/check_sdd.py"), "--base", target_base], "acs": []})
                for direct in local_plan["direct_checks"]:
                    # AST/UTF-8 checks execute here without writing bytecode. They
                    # are fast feedback with test_count=0, not AC test evidence.
                    code = 0
                    try:
                        if bounded_stop():
                            raise HarnessError("validation_stopped")
                        file = planner.sdd.path(tree, direct["file"], exists=False)
                        if direct["kind"] == "deleted":
                            if file.exists(): raise ValueError()
                        elif direct["kind"] == "python_ast":
                            planner.ast.parse(planner.sdd.read(tree, direct["file"]))
                        else:
                            planner.sdd.read(tree, direct["file"])
                    except Exception:
                        code = 2
                    results.append({"argv": ["direct_file", direct["kind"], direct["file"]], "acs": [],
                                    "exit_code": code, "test_count": 0, "skipped": 0,
                                    "expected_failures": 0, "unexpected_successes": 0,
                                    "output": "direct_file_passed" if code == 0 else "direct_file_failed",
                                    "stop_reason": bounded_stop(), "_planner_internal": True})
                    if "ladder" in task["execution"]: results[-1].update(steps.failed_checks(results[-1]["argv"], code, ""))
            # Retain every declared Task/AC check, including generic commands.
            checks.extend(internal)
        internal_ids = {id(check) for check in internal}
        executed_ids, duplicate_ids, batch_runs, room = set(), set(), {}, steps.MAX_NAMES_BYTES
        from .runtime import project_paths
        source_paths = os.pathsep.join(str(tree / p) for p in project_paths(tree)["source_roots"] + ["."])

        def execute(check, stop_now=bounded_stop if local_plan else stop):
            argv = list(check["argv"])
            if argv[0] == "python": argv[0] = sys.executable
            if argv[1:3] == ["-m", "pytest"]:
                argv[3:3] = ["-o", "addopts=", "-p", "no:cacheprovider"]
            timeout, longer = min(300, task["execution"]["timeout_seconds"]), {}
            if check.get("official") or id(check) in internal_ids:
                # CI-VTIER-001 review P2: planner checks (a V2 module run can exceed 300 s)
                # are bounded by the Task's remaining total time, like the official V3.
                timeout = max(0.05, total - (time.monotonic() - started))
                longer = {"limit": total}  # the full suite can take more than an hour on a PC
            # The tests of a V1 may answer Git's plain questions from the files. All else always starts Git (VERIFY-LITE-001 AC-07).
            overrides = {"PYTHONPATH": source_paths, "PYTHONDONTWRITEBYTECODE": "1", "BATON_V1_QUICK_GIT": "1" if check.get("parallel") else "0"}
            if not check.get("recorded"):
                return *place.run(argv, timeout, stop_now, env_overrides=overrides, **longer), None
            overrides["PATH"] = direct_git_path(os.environ.get("PATH", ""), shutil.which("git.exe"))
            record_dir = tempfile.mkdtemp(prefix="baton-unittest-", dir=place.scratch)
            try:
                record_path = os.path.join(record_dir, "record.json")
                argv = [sys.executable, "-X", "utf8", "-c", _RECORDED_UNITTEST, record_path, *argv[3:]]
                ran = place.run(argv, timeout, stop_now, env_overrides=overrides, **longer)
                return *ran, read_unittest_record(record_path)
            finally:
                shutil.rmtree(record_dir, ignore_errors=True)

        def execute_together(group):
            """A stop or an error in one batch, or Ctrl+C here, ends the other batches too."""
            halt, reasons = Event(), []

            def one(check):
                try:
                    ran = execute(check, lambda: (reasons or ["cancel"])[0] if halt.is_set() else bounded_stop())
                    if ran[3]:  # also run_process's own time limit, which bounded_stop does not know
                        reasons.append(ran[3])
                        halt.set()
                    return ran
                except BaseException:
                    halt.set()
                    raise

            with ThreadPoolExecutor(max_workers=FAST_WORKERS) as pool:
                try:
                    futures = [pool.submit(one, check) for check in group]
                    # A timed wait: Windows does not deliver Ctrl+C during an untimed one.
                    while wait(futures, timeout=0.2).not_done:
                        pass
                    return {id(check): future.result() for check, future in zip(group, futures)}
                except BaseException:
                    halt.set()
                    raise

        for check in checks:
            argv = check["argv"]
            if local_plan is not None and bounded_stop():
                results.append({"argv": check["argv"], "acs": check["acs"], "exit_code": -1,
                                "test_count": 0, "skipped": 0, "expected_failures": 0, "unexpected_successes": 0,
                                "output": "validation_stopped", "stop_reason": bounded_stop(),
                                "_planner_internal": id(check) in internal_ids})
                break
            if check.get("parallel"):
                # VERIFY-LITE-001: the V1 batches run together; the first one starts them all.
                if not batch_runs:
                    batch_runs = execute_together([c for c in checks if c.get("parallel")])
                rc, out, err, reason, record = batch_runs[id(check)]
            else:
                rc, out, err, reason, record = execute(check)
            output = out + "\n" + err
            counts = re.findall(r"Ran (\d+) tests?", output) if argv[1:3] == ["-m", "unittest"] else re.findall(r"(\d+) passed", output) if argv[1:3] == ["-m", "pytest"] else []
            skipped = sum(int(n) for n in re.findall(r"(?:skipped[= ]|skip=)(\d+)", output))
            skipped += sum(int(n) for n in re.findall(r"(\d+) skipped", output))
            expected = sum(int(n) for n in re.findall(r"expected failures[= ](\d+)", output))
            expected += sum(int(n) for n in re.findall(r"(\d+) xfailed", output))
            unexpected = sum(int(count) for pair in re.findall(r"(\d+) xpassed|unexpected successes[= ](\d+)", output) for count in pair if count)
            code = rc if rc is not None else -1
            if check.get("recorded"):
                # Counts come from the record only; a missing/malformed record is a failure.
                counts = [str(record["tests_run"])] if record else []
                skipped = record["skipped_count"] if record else 0
                expected = record["expected_failures"] if record else 0
                unexpected = record["unexpected_successes"] if record else 0
                if record is None or not record["successful"] or record["tests_run"] <= 0 or skipped or expected or unexpected:
                    code = code or 2
            if check.get("official"):
                summary = None
                for line in output.splitlines():
                    try:
                        value = json.loads(line)
                        if isinstance(value, dict) and value.get("scope") == "offline_tests_only": summary = value
                    except (ValueError, TypeError):
                        continue
                suite = official_suite(summary)
                valid = (summary is not None and summary.get("status") == "PASS"
                         # Tests left to the CI make the run no evidence for the whole suite, which the CI then gives.
                         and (summary.get("verified_evidence_eligible") is True or bool(summary.get("left_to_ci")) and isinstance(summary["left_to_ci"], list) and all(isinstance(i, str) and i in left for i in summary["left_to_ci"]))
                         and type(summary.get("tests_run")) is int and summary["tests_run"] > 0
                         and all(type(summary.get(k)) is int and summary[k] == 0
                                 for k in ("failures", "errors", "skipped", "expected_failures"))
                         and suite is not None and suite["suite_execution"] in {"executed", "reused"})
                if not valid: code = 2
                counts = [str(summary["tests_run"])] if summary and type(summary.get("tests_run")) is int else []
                skipped = summary.get("skipped", 0) if summary else 0
                expected = summary.get("expected_failures", 0) if summary else 0
            if argv[1:3] in (["-m", "unittest"], ["-m", "pytest"]) and (sum(int(n) for n in counts) <= 0 or skipped or expected or unexpected):
                code = 2
            if reason and local_plan is not None:
                code = code or 2
            results.append({"argv": check["argv"], "acs": check["acs"], "exit_code": code,
                            "test_count": int(counts[-1]) if counts else 0, "skipped": skipped, "expected_failures": expected, "unexpected_successes": unexpected,
                            "output": persisted_text(output)[-6000:], "stop_reason": reason,
                            **({"record_unreadable": True} if check.get("recorded") and record is None and not reason else {})})
            if "ladder" in task["execution"] or local_plan is not None and not check.get("official"):  # the next V1 runs what failed here
                if check.get("official"):
                    counted = summary if summary and suite and all(type(summary.get(key)) is int for key in ("tests_run", "failures", "errors")) else None
                    if counted is None and not reason: results[-1]["record_unreadable"] = True
                    # The verifier prints unittest's own output; its summary gives the counts.
                    shown = steps.failed_checks(["python", "-m", "unittest"], rc, output, counted) if counted else {"failures": 0, "failed_tests": []}
                else: shown = steps.failed_checks(check["argv"], rc, output, record)
                room -= len(encode(shown["failed_tests"]).encode())
                results[-1].update(shown if room >= 0 else {**shown, "failed_tests": steps.storable(shown["failed_tests"], 0)})
            if check.get("official"):
                results[-1]["suite"] = suite
            if local_plan is not None:
                results[-1]["_planner_internal"] = id(check) in internal_ids
                if id(check) in internal_ids and record is not None:
                    proven = proven_tests(record)
                    duplicate_ids |= executed_ids & proven
                    executed_ids |= proven
            if reason: break
        if local_plan is not None:
            try:
                stable = execution_state == planner.freeze(tree)
            except Exception:
                stable = False
            if not stable:
                mark_state_changed(results)
            if not results:
                self._record_ci_observation(task, tree, planner, local_plan, results, time.monotonic() - started)
                raise HarnessError("validation_not_run")
            coverage = None
            if local_plan["effective_tier"] != "V3" and not any(r.get("stop_reason") for r in results):
                # CI-VTIER-001 review P1 / re-review N01: every selected and required test
                # ID (a V2 selection is every inventoried test of its modules, required
                # regression modules included) must be recorded as run and passed; a test
                # dropped by load_tests or never started fails the check.
                wanted = set(local_plan.get("selected_ids", [])) | set(local_plan.get("required_ids", []))
                wanted -= {*deferred, *left}  # counted in the plan below; only a V1 has deferred ones
                missing = sorted(wanted - executed_ids)
                missing = sorted({m for m in local_plan.get("required_modules", [])
                                  if any(i.startswith(m + ".") for i in missing)
                                  or not any(i.startswith(m + ".") for i in executed_ids | left)}) + missing
                missing += ["duplicate:" + i for i in sorted(duplicate_ids)]
                coverage = {"argv": ["required_tests_executed"], "acs": [], "exit_code": 2 if missing else 0,
                            "test_count": 0, "skipped": 0, "expected_failures": 0, "unexpected_successes": 0,
                            "output": ("required_tests_not_executed: " + " ".join(missing[:20])) if missing
                            else "required_tests_executed", "stop_reason": None, "_planner_internal": True}
                results.append(coverage)
            # evidence.py intentionally requires one result per declared check.
            # Keep planner checks in separate metadata, propagate their failures
            # into a declared result, and never credit their counts/ACs as tests.
            feedback, declared = [], []
            for result in results:
                (feedback if result.pop("_planner_internal", False) else declared).append(result)
            if not declared:
                self._record_ci_observation(task, tree, planner, local_plan, results, time.monotonic() - started)
                raise HarnessError("validation_not_run")
            execution_complete = (len(declared) == len(task["validation"])
                                  and len(feedback) == len(internal) + len(local_plan["direct_checks"]) + (1 if coverage else 0)
                                  and not any(r.get("stop_reason") for r in results))
            failed = [r for r in feedback if r["exit_code"] != 0 or r.get("stop_reason")]
            if failed and declared[0]["exit_code"] == 0:
                declared[0]["exit_code"] = failed[0]["exit_code"]
                declared[0]["stop_reason"] = failed[0]["stop_reason"]
            if not execution_complete and declared[0]["exit_code"] == 0:
                declared[0]["exit_code"] = 2
            declared[0]["planner"] = {**local_plan, "executed_checks": feedback,
                                       "execution_complete": execution_complete,
                                       "actual_status": "failed" if failed or any(r["exit_code"] != 0 for r in declared)
                                       else "not_run" if local_plan["effective_tier"] != "V3" and not sum(
                                           r.get("test_count", 0) for r in feedback if r["argv"][1:3] == ["-m", "unittest"])
                                       else "passed",
                                       "final_evidence_eligible": False,
                                       **({"deferred": {"tests": len(deferred), "modules": sorted({i.rsplit(".", 2)[0] for i in deferred})}}
                                          if deferred else {}),
                                       **({"left_to_ci": {"tests": len(left), "modules": sorted({i.rsplit(".", 2)[0] for i in left})}} if left else {}),
                                       # A passed V2 or V3 settles what the V1s before it left out.
                                       **({"deferred_modules": sorted({*owed, *(i.rsplit(".", 2)[0] for i in deferred)})
                                           if local_plan["effective_tier"] == "V1" or failed or not execution_complete
                                           or any(r["exit_code"] != 0 for r in declared) else []} if owed or deferred else {})}
            results = declared
            self._record_ci_observation(task, tree, planner, local_plan, results, time.monotonic() - started)
        return results

    def _previous_official_failed(self, task):
        """True while an official V3 failure of this Task is unresolved (3rd review R02:
        kept apart from the latest validation, cleared only by a complete passing V3).
        An unreadable store fails closed (True: the next plan is V3)."""
        try:
            result = self.store.get(task["task_id"]).get("result") or {}
            checks = result.get("validation") or []
            if result.get("official_v3_unresolved") is not None:
                return result["official_v3_unresolved"] is True
            from .managed import legacy_official_v3_failed
            return legacy_official_v3_failed(checks)
        except Exception:
            return True

    def _record_ci_observation(self, task, tree, planner, local_plan, results, validation_seconds):
        """Record execution facts without changing validation or Task outcomes."""
        if not hasattr(self.store, "observe"):
            return
        try:
            run_id = self.store.get(task["task_id"])["result"].get("metrics_run_id")
        except (KeyError, TypeError, AttributeError):
            return
        if not run_id:
            return
        details = results[0].get("planner", {}) if results else {}
        graph = local_plan.get("graph", {})
        requested = int(local_plan["requested_tier"][1:])
        effective = int(local_plan["effective_tier"][1:])
        freshness = graph.get("freshness", "unknown")
        freshness = {"checked": "fresh", "metadata_match": "fresh"}.get(freshness, freshness)
        if graph.get("state") == "failed":
            freshness = "failed"
        if freshness not in {"fresh", "stale", "failed", "partial", "unknown", "not_run"}:
            freshness = "unknown"
        coverage = graph.get("coverage", "unknown")
        coverage = {"mapped": "complete"}.get(coverage, coverage)
        if coverage not in {"complete", "partial", "unknown", "unavailable", "not_run"}:
            coverage = "unknown"
        if graph.get("state") == "not_run":
            freshness = coverage = "not_run"
        status = details.get("actual_status")
        status = status if status in {"passed", "failed"} else "not_run"
        executed = list(details.get("executed_checks", [])) + [
            {key: check.get(key) for key in ("exit_code", "test_count", "skipped", "expected_failures", "unexpected_successes", "stop_reason")}
            for check in results]
        suites = [check.get("suite") for check in details.get("executed_checks", []) if "suite" in check]
        suite = suites[-1] if suites else None
        # A reused offline_suite is not a new run: count only what actually ran.
        executed_test_count = sum(check.get("test_count", 0) for check in details.get("executed_checks", [])
                                  if "suite" not in check and type(check.get("test_count", 0)) is int)
        executed_test_count += sum(check.get("test_count", 0) for check in results
                                   if type(check.get("test_count", 0)) is int)
        if suite is not None:
            executed_test_count += suite["executed_tests"]
        if effective == 3:
            # AC-12 rev5 table: a V3 event counts only the offline_suite tests
            # this run actually executed (declared checks stay in evidence).
            executed_test_count = suite["executed_tests"] if suite is not None else 0
        # Direct-file checks may succeed without producing test evidence. Keep
        # the observation instead of sending an invalid passed/tests0 event to
        # the shadow collector and silently losing it.
        reused_suite = suite is not None and suite["suite_execution"] == "reused"
        if status == "passed" and ((executed_test_count <= 0 and not reused_suite) or local_plan.get("inventory_count") == 0):
            status = "not_run"
        digest_basis = {"code_identity": local_plan["code_identity"], "target_base": local_plan["target_base"],
                        "task_ids": local_plan["task_ids"], "acs": local_plan["acs"],
                        "selected_ids": local_plan["selected_ids"], "effective_tier": local_plan["effective_tier"],
                        "execution_complete": details.get("execution_complete", False), "status": status,
                        "checks": [{key: check.get(key) for key in ("exit_code", "test_count", "skipped", "expected_failures", "unexpected_successes", "stop_reason")}
                                   for check in executed]}
        escalations = [f"V{requested}_TO_V{effective}"] if effective > requested else []
        observation = {
            "run_id": run_id, "event_id": uuid.uuid4().hex,
            "evidence_sha256": planner.fingerprint(digest_basis),
            "task_id": task["task_id"], "commit_sha": local_plan["code_identity"]["head"],
            "worktree": hashlib.sha256(os.fsencode(str(Path(tree).resolve()))).hexdigest(),
            "target_base": local_plan["target_base"], "index_id": graph.get("index_id"),
            "generation": graph.get("generation"), "freshness": freshness, "coverage": coverage,
            "requested_level": requested, "effective_level": effective, "stage": local_plan["stage"],
            "status": status, "selected_tests": local_plan["selected_ids"],
            "total_tests": local_plan.get("inventory_count"),
            "executed_test_count": executed_test_count,
            "selection_reasons": local_plan["reasons"],
            "graph_seconds": graph.get("seconds"), "ci_seconds": None,
            "validation_seconds": round(max(0.0, validation_seconds), 3),
            "escalations": escalations, "fallback_reasons": local_plan["reasons"] if escalations else [],
            "reuse_decision": suite["reuse_decision"] if suite else "not_requested",
            "equality_checks": suite["equality_checks"] if suite else {},
            "source_evidence": (suite["source_evidence"] if suite and suite["suite_execution"] == "reused"
                                else ["task:" + task_id for task_id in local_plan["task_ids"]]),
            "v3_only_defects": [], "measurement_kind": "measured",
            "coverage_state": "complete" if effective == 3 and status == "passed"
                              and details.get("execution_complete") is True else "partial",
            **suite_observation(effective, status, suite),
        }
        self.store.observe(task["task_id"], "record_ci_validation", observation)

    def verify(self, task_id, *, base_sha=None, stage="task_complete", review=False):
        """`review` asks a checkpoint for the missing review and clean check too, as the full validation always does."""
        if stage not in {"in_progress", "checkpoint", "task_complete"} or review and stage == "in_progress":  # CI-VTIER-001 AC-05
            raise HarnessError("invalid_validation_stage")
        from .runtime import execution_lock
        row = self.store.get(task_id)
        if review and row["task"]["execution"].get("assurance") not in {"standard", "strict"}: raise HarnessError("review_requires_assurance")
        if row["lease"] and not self.store.validation_interrupted(row): raise HarnessError("worker_busy")
        with execution_lock(self.store.root, "task", task_id):
            target = Path(row["worktree"]) if row["worktree"] else self.store.directory / "worktrees" / task_id
            with execution_lock(self.store.root, "worktree", target.resolve()):
                if base_sha is not None:
                    self._adopt_base(task_id, base_sha)
                return self._verify(task_id, stage=stage, review=review)

    def _adopt_base(self, task_id, base_sha):
        """Accept a Git-owner-prepared source; never checkout/rebase/reset here."""
        from .runtime import repository_key
        row = self.store.get(task_id)
        if row["lease"] or row["state"] in {"COMPLETED", "CANCELLED"} or row["control"] or not row["worktree"]:
            raise HarnessError("base_adoption_requires_idle_source")
        if not self.store.author_finished(task_id): raise HarnessError("validation_not_ready")
        if steps.open_question(row["result"]): raise HarnessError("author_question")
        review = row["result"].get("review_runtime", {})
        external = row["result"].get("runtime", {})
        if review and not review.get("settled") or external and not external.get("settled"):
            raise HarnessError("orca_settlement_required")
        if not isinstance(base_sha, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", base_sha):
            raise HarnessError("invalid_base_sha")
        source = Path(row["worktree"])
        if repository_key(source) != repository_key(self.store.root): raise HarnessError("foreign_source_repository")
        if git(self.store.root, "rev-parse", "HEAD").strip() != base_sha:
            raise HarnessError("base_adoption_requires_current_target")
        if git(source, "rev-parse", "HEAD").strip() != base_sha:
            raise HarnessError("source_base_not_prepared")
        changes = snapshot(source, base=base_sha); check_scope(row["task"], changes)
        result = dict(row["result"])
        history = list(result.get("base_history", []))
        history.append({"base_sha": result.get("base_commit"), "candidate": result.get("candidate"),
                        "review_evidence": result.get("review_evidence"), "integration_evidence": result.get("integration_evidence")})
        if len(history) > 20: raise HarnessError("base_history_limit")
        for key in ("candidate", "review_evidence", "integration_evidence", "review_runtime"):
            result.pop(key, None)
        from .auto_review import outdated
        stale = outdated(result.get("auto_review"), changes, base_sha)
        if stale: result["auto_review"] = stale
        result.update(base_commit=base_sha, changed_files=changes, validation_passed=False, validation_status=None,
                      base_history=history, reason="base_adopted_requires_revalidation")
        safe(result)
        with self.store.tx() as c:
            current = self.store.row(c, task_id)
            if current["lease"] or current["control"] or digest(json.loads(current["result"])) != digest(row["result"]):
                raise HarnessError("base_adoption_state_changed")
            c.execute("UPDATE managed_tasks SET state='FAILED',result=? WHERE id=?", (encode(result), task_id))
            self.store.event(c, task_id, "base_adopted", {"base_sha": base_sha, "previous_base": row["result"].get("base_commit")})

    def _verify(self, task_id, *, stage="task_complete", review=False):
        row = self.store.claim(task_id, validation_only=True)
        lease, task = row["lease"], row["task"]
        started = time.monotonic()
        try:
            from . import untouched
            untouched.check_repository(self.store)
            tree = prepare_worktree(self.store, row)
            from .auto_review import judged_again, outdated
            def mark(files):
                # REVIEW-001: before any check that can stop here. Open findings stay for the unfinished fix, as in finish().
                review = row["result"].get("auto_review")
                if back := judged_again(review, files, row["result"].get("base_commit")): return {"auto_review": back}
                stale = outdated(review, files, row["result"].get("base_commit"))
                return {"auto_review": stale} if stale and review["status"] != "changes_requested" else {}
            base = row["result"].get("base_commit") or git(tree, "rev-parse", "HEAD").strip()
            files, record = untouched.starting_files(self.store, row, tree, base)
            before = snapshot(tree)
            # 4th review R402: a new validation replaces the previous result even when it
            # ends by an error or an interruption.
            self.store.update(task_id, lease, "VALIDATING", result={**CLEARED_VALIDATION, "file_record": record, "reason": None, **mark(before)})
            check_scope(task, before)
            if git(tree, "rev-parse", "HEAD").strip() != base: raise HarnessError("worktree_head_changed")
            untouched.check_files(task, tree, files, before)
            def stop():
                return self.control(task_id, lease) or ("timeout" if row["elapsed"] + time.monotonic() - started >= task["execution"]["total_timeout_seconds"] else None)
            checks = self.validate_clean(task_id, task, tree, stop, base, before, files, stage=stage)
            reason = stop() or validation_stop_reason(checks)
            if reason:
                return self.finish(task_id, lease, "PAUSED" if reason == "pause" else "CANCELLED" if reason == "cancel" else "INTERRUPTED", reason=reason,
                                   **settled_validation(checks, stopped=True),
                                   **self._confirmed_failure(task, checks, tree, row["result"].get("base_commit"), before))
            changes = snapshot(tree)
            if mark(changes): self.store.update(task_id, lease, "VALIDATING", result=mark(changes))
            check_scope(task, changes)
            if git(tree, "rev-parse", "HEAD").strip() != row["result"].get("base_commit"):
                raise HarnessError("worktree_head_changed")
            if changes != before:
                raise HarnessError("validation_state_changed")  # 8th review R801, as in _run.
            passed = bool(checks) and all(check["exit_code"] == 0 for check in checks)
            due = {}
            if "ladder" in task["execution"]:
                # The next author run answers for this failure; a pass settles an open one but keeps it on record.
                failure = None if passed else steps.verdict(checks)[0]
                opened = row["result"].get("ladder_due")
                due = {"ladder_due": failure, **({"last_failure": opened} if passed and opened else {})}
                if passed: self.store.update(task_id, lease, "VALIDATING", result=due); due = {}
            if passed and (review or stage == "task_complete"):
                done = self._assure(task_id, lease, task, tree, row["result"].get("base_commit"), changes, checks, stop, stage,
                                    lambda: int(task["execution"]["total_timeout_seconds"] - row["elapsed"] - (time.monotonic() - started)))
                if done: return done
                if self.control(task_id, lease) == "worker_stopped":  # what was missing may still be: it is no result yet
                    return self.finish(task_id, lease, "INTERRUPTED", reason="worker_stopped", **settled_validation(checks, stopped=True))
            return self.finish(task_id, lease, "REVIEW_REQUIRED" if passed else "FAILED", validation=checks, validation_passed=passed,
                               changed_files=changes, **due, **settled_validation(checks))
        except HarnessError as exc:
            return self.finish(task_id, lease, "BLOCKED", reason=str(exc), **CLEARED_VALIDATION)
        except BaseException as exc:
            self.finish(task_id, lease, "INTERRUPTED" if isinstance(exc, (KeyboardInterrupt, SystemExit)) else "BLOCKED", reason="runtime_error",
                        **CLEARED_VALIDATION)
            if isinstance(exc, (KeyboardInterrupt, SystemExit)): raise
            return self.store.export(task_id)

    def maintain(self):
        """The hourly upkeep of a worker."""
        if time.monotonic() - self._maintained < 3600: return
        self._maintained = time.monotonic()
        from .wiki import Wiki
        try:
            Wiki(self.store.root).maintain()
        except (HarnessError, OSError):
            with self.store.tx() as c:
                self.store.event(c, "MANAGEMENT", "wiki_maintenance_failed", {"reason": "wiki_storage_or_export_unavailable"})

    def run_if_possible(self, task_id):
        """A worker's try at a ready Task: one that has to wait for something else stays queued."""
        try:
            self.run(task_id)
        except HarnessError as exc:
            if str(exc) not in NOT_NOW | {"git_settings_changed", "checks_confinement_unavailable", "dependency_not_merged", "task_not_ready", "external_assignment_active", "external_assignment_owned_elsewhere", "skills_not_approved", "skills_unreadable", "skills_record_unreadable"}: raise
            if str(exc).startswith("skills_"): print(json.dumps({"status": "error", "error": str(exc), "task": task_id, "where": getattr(exc, "where", [])}, ensure_ascii=True), file=sys.stderr)
            if str(exc) == "checks_confinement_unavailable" and not self._told: self._told = True; print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)

    def worker(self, *, once=False, poll_seconds=2):
        from .group_run import advance, due
        from .quota_wait import postponed, resume_due, still_valid
        from .rd import Experiments, run_ready
        from .confine import available
        available(self.store)  # a worker that can check nothing says so at once
        experiments = Experiments(self.store)
        while True:
            self.maintain()
            resume_due(self.store)
            for task in self.store.tasks("READY"):
                if not once and self.store.get(task["id"])["task"]["execution"].get("runtime") == "orca":
                    continue  # Delegated tasks are advanced by coordinator notifications, not this polling daemon.
                if not still_valid(self.store, task["id"]) or postponed(self.store, task["id"]): continue
                self.run_if_possible(task["id"])
            run_ready(experiments, self.providers)
            if due(self.store):
                together = Orchestrator(self.store, self.providers, queue_checks=True)
                while advance(together) and once: pass
            if once: return self.store.tasks()
            time.sleep(poll_seconds)
