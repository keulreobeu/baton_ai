"""POLICY-001: how strictly one Task is checked, chosen by a person.

fast: the Task's tests. standard: also one review by a provider that did not write the change.
strict: also the same tests in a new worktree that holds only the change; approval needs both to pass.
Without a level a Task behaves as before. Nothing here changes a chosen level; it only advises.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath
import re
import tomllib

from .auto_review import eligible, manifest_hash
from .contracts import HarnessError, canonical_path
from .isolation import git

LEVELS = ("fast", "standard", "strict")
MANY_FILES, MANY_LINES, MAX_COUNTED_BYTES = 3, 80, 4 * 1024 * 1024
_AUTH = {"auth", "oauth", "login", "logout", "password", "credential", "credentials", "permission", "permissions", "security", "token", "tokens"}
_DATABASE = {"db", "database", "databases", "migration", "migrations", "schema", "schemas", "sql", "sqlite"}
_CI = {"ci", "jenkinsfile", "pipelines"}
# POLICY-001 AC-11: the only files of BATON itself that a small change may touch. Everything else, also a
# new module, is a contract or can take part in validating, approving, committing, paying or signing in.
_SMALL_FILES = {"readme.md", "setup.md", *("src/baton/" + name + ".py" for name in (
    "cli", "managed_cli", "input_check", "input_check_cli", "memory", "memory_cli", "memory_mcp", "metrics_cli", "notify", "observability", "planning", "wiki_cli"))}
_SMALL_FOLDERS = ("docs/", "tests/test_")
_CONTRACTS = ("docs/specs/", "docs/adr/", "docs/sdd", "docs/templates/",
              *("tests/test_" + name for name in ("adapt_docs", "assurance", "auto_review", "ci_", "flow_evidence", "gms", "harness_operations", "managed_harness",
                                                  "quota_wait", "run_tests_fast", "scope_path", "sdd", "verif")))


def settle(execution):
    """Check the level of a Task body and fill what it implies. Returns nothing; raises on a conflict."""
    if "assurance" not in execution: return
    level = execution["assurance"]
    if level not in LEVELS: raise HarnessError("invalid_assurance")
    if execution.get("runtime", "local") != "local": raise HarnessError("assurance_requires_local_runtime")
    if level == "fast":
        if "review_providers" in execution: raise HarnessError("fast_excludes_review_providers")
    elif "ladder" in execution and "review_providers" not in execution: raise HarnessError("registered_route_requires_new_task")
    elif "providers" not in execution: raise HarnessError("assurance_requires_providers")
    else: execution.setdefault("review_providers", execution["providers"])  # whoever writes it is left out later


def raised(execution, level):
    """The execution settings with a higher level. A lower one would hide a check that did not pass."""
    if level not in LEVELS: raise HarnessError("invalid_assurance")
    current = execution.get("assurance")
    if LEVELS.index(level) <= (LEVELS.index(current) if current else 0): raise HarnessError("assurance_can_only_be_raised")
    return {**execution, "assurance": level}


def standing(record, result):
    """The status of a stored record, or `stale` when it is about other files than the validated ones."""
    if not isinstance(record, dict): return None
    return record.get("status") if record.get("manifest_hash") == manifest_hash(result.get("changed_files"), result.get("base_commit")) else "stale"


def gap(task, result):
    """Why a result of a chosen level cannot be approved yet, or None. Records count only for the validated files."""
    level = task["execution"].get("assurance")
    review = standing(result.get("auto_review"), result)
    if level == "standard" and review in {None, "stale"}: return "auto_review_missing"  # its outcome is a person's choice
    if level == "strict":
        if review != "passed": return "auto_review_not_passed"
        if standing(result.get("clean_check"), result) != "passed": return "clean_check_not_passed"
    return None


def _reviewers(execution, result):
    return eligible(execution.get("review_providers", []), result.get("author_providers") or [])


def _small(row):
    """Whether a change to BATON itself is one that a person may complete with one answer.

    The review by another provider must have passed for these files, and each file must be on the list above
    and not ask for more than an ordinary Task in the SDD checker of the running BATON.
    """
    from .orchestrator import validation_planner
    files = row["result"].get("changed_files")
    if (row["task"]["execution"]["assurance"] == "fast" or not isinstance(files, dict) or not files
            or standing(row["result"].get("auto_review"), row["result"]) != "passed"): return False
    try: level = validation_planner().sdd.required_level
    except (HarnessError, AttributeError): return False
    names = [name.replace("\\", "/").lower() for name in files]
    return all(level(name) == 1 and (name in _SMALL_FILES or name.startswith(_SMALL_FOLDERS)) and not name.startswith(_CONTRACTS) for name in names)


def unverified(root, row):
    """AC-11: a change to BATON itself also needs a complete, passing V2 or V3 of the same files. A run ends with V1.

    V2 runs every test of the affected modules and the SDD check. The whole suite runs on the PR that collects the changes.
    """
    from .orchestrator import baton_development_root
    if baton_development_root(root) is False: return None
    if row["result"].get("deferred_modules"): return "related_tests_required"  # slow tests a V1 left out (VERIFY-LITE-001 AC-06)
    checks = row["result"].get("validation") or []
    planned = [check["planner"] for check in checks if isinstance(check, dict) and isinstance(check.get("planner"), dict)]
    passed = (len(planned) == 1 and planned[0].get("effective_tier") in {"V2", "V3"} and planned[0].get("actual_status") == "passed"
              and planned[0].get("execution_complete") is True
              and all(isinstance(check, dict) and check.get("exit_code") == 0 and not check.get("stop_reason") for check in checks))
    return None if passed else "related_tests_required"


def repeat(root, row):
    """Which validation to ask for again: the related tests where they are enough to approve, else the full one.

    A missing review or clean check comes with the full one, or with `checkpoint --review`.
    """
    from .orchestrator import baton_development_root
    return "checkpoint" if baton_development_root(root) is True and direct(root, row) and not gap(row["task"], row["result"]) else "validate"


def direct(root, row):
    """Whether one answer of a person completes this Task, without separately recorded evidence.

    Only where a level was chosen. In BATON's own repository only for a small change, and never in one that
    may be it: judged by the checkout and by the commit the Task started from, which an unfinished edit
    cannot change.
    """
    from .orchestrator import baton_development_root
    if row["task"]["execution"].get("assurance") not in LEVELS: return False
    own = baton_development_root(root)
    if own is None: return False
    base = row["result"].get("base_commit") or "HEAD"
    try:
        started = (bool(git(root, "ls-tree", "--name-only", base, "--", "pyproject.toml").strip())
                   and tomllib.loads(git(root, "show", base + ":pyproject.toml").lstrip("\ufeff")).get("project", {}).get("name") == "baton-ai")
    except (HarnessError, ValueError, AttributeError, RecursionError): return False
    if own != started: return False
    return _small(row) if own else True


# Asking again could only repeat these, or would put a change that was already judged before another judge.
_SETTLED = {"no_changes_to_review", "no_changes_after_findings", "findings_redacted", "unreadable_findings", "validation_not_run"}


def review_again(row):
    """(whether a person may ask for the review alone, why not when only the time is missing).

    Only for files that passed their tests and that no reviewer has judged. Findings are never asked about
    again on the same files: repeating a review until it passes would be a way around it.
    """
    task, result = row["task"], row["result"]
    if (task["execution"].get("assurance") not in LEVELS[1:] or row["state"] != "REVIEW_REQUIRED" or row["lease"] or row["control"]
            or result.get("validation_passed") is not True or result.get("official_v3_unresolved") is True): return False, None
    status = standing(result.get("auto_review"), result)
    if status not in {None, "stale", "stopped"} or status == "stopped" and result["auto_review"].get("reason") in _SETTLED: return False, None
    if not _reviewers(task["execution"], result): return False, None
    if row["elapsed"] >= task["execution"]["total_timeout_seconds"]: return False, "execution_budget_exhausted"
    return True, None


def next_step(task, result):
    """What a person can do about `gap`: `validate` (also `checkpoint`, see `repeat`), `edit` the files first, or `new_task`."""
    reason = gap(task, result)
    if reason is None: return None
    if reason == "auto_review_not_passed":
        if not _reviewers(task["execution"], result): return "new_task"
        status = standing(result.get("auto_review"), result)
        if status in {"unresolved", "changes_requested"}: return "edit"
        # The same files would end the same way: nothing to show a reviewer, or findings nobody has fixed.
        if status == "stopped" and str(result["auto_review"].get("reason")).startswith(("review_material_", "no_changes_")): return "edit"
    return "validate"


def touched(name):
    """Which sensitive areas a path belongs to, judged from its words alone."""
    path = PurePosixPath(name.replace("\\", "/"))
    words = {word for part in path.parts for word in re.findall(r"[a-z]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", part).lower())}
    parts = {part.lower() for part in path.parts}
    areas = []
    if words & {"test", "tests", "conftest"} or ".spec." in path.name.lower(): areas.append("tests")
    if words & _AUTH: areas.append("auth")
    if words & _DATABASE: areas.append("database")
    if words & _CI or parts & {".github", ".circleci"}: areas.append("ci")
    return areas


def measured(tree, base, files):
    """(real names, added plus removed lines) of `files`, whose names a snapshot has normalized for the platform.

    Content that is not text, or is very large, counts as many lines.
    """
    root, names, total = Path(tree), [], 0
    for record in git(tree, "diff", "--numstat", "--no-renames", "--no-ext-diff", "--no-textconv", "-z", base).split("\0"):
        if record:
            added, removed, name = record.split("\t", 2)
            if canonical_path(root, name) in files:
                names.append(name); total += MANY_LINES if added == "-" else int(added) + int(removed)
    for name in git(tree, "ls-files", "--others", "-z").split("\0"):
        if name and name not in names and canonical_path(root, name) in files and (root / name).is_file():
            data = (root / name).read_bytes() if (root / name).stat().st_size <= MAX_COUNTED_BYTES else b"\0"
            names.append(name); total += MANY_LINES if b"\0" in data else len(data.splitlines())
    return names, total


def advice(row, root, files):
    """{level, reasons, files, lines, possible, validate} when a higher level is worth it, else None.

    Never applied by itself. `possible` is false when this Task lists nobody left who could review, and
    `validate` says whether the missing checks can be asked for in the present state.
    """
    task = row["task"]; level = task["execution"].get("assurance")
    if level not in LEVELS[:-1] or not files or not row["worktree"]: return None
    try: names, lines = measured(row["worktree"], row["result"].get("base_commit") or "HEAD", files)
    except (HarnessError, OSError, ValueError): names, lines = list(files), None
    reasons = [*(["many_files"] if len(files) >= MANY_FILES else []), *(["many_lines"] if lines is not None and lines >= MANY_LINES else []),
               *sorted({area for name in names for area in touched(name)})]
    if not reasons: return None
    from .managed import validate
    higher = LEVELS[LEVELS.index(level) + 1]
    try: possible = bool(_reviewers(validate({**task, "execution": raised(task["execution"], higher)}, root)["execution"], row["result"]))
    except HarnessError: possible = False
    return {"level": higher, "reasons": reasons, "files": len(files), "lines": lines, "possible": possible,
            "validate": possible and not row["lease"] and row["state"] in {"WAITING_FOR_APPROVAL", "REVIEW_REQUIRED", "FAILED", "BLOCKED"}}


def advice_before(task, root, *, registered=False):
    """{level, reasons, possible} when a `fast` request names files that call for a review, else None.

    Judged from the allowed paths alone, before anything runs; the change itself is measured afterwards by
    `advice`. `possible` is whether this request names an AI of another provider that could review. Once
    registered, `next_step` says whether the level can still be raised or only a new Task can have it.
    """
    execution = task["execution"]
    if execution.get("assurance") != "fast": return None
    paths = task["scope"]["allowed_paths"]
    reasons = [*(["many_files"] if len(paths) >= MANY_FILES else []), *sorted({area for path in paths for area in touched(path)})]
    if not reasons: return None
    higher, routed = raised(execution, "standard"), "routing" in execution
    try:
        if routed:
            from .routing import resolve_local
            possible = not any(part.get("blocker") for name, part in resolve_local(root, higher).items() if name in {"author", "reviewer"})
        else:
            from .managed import validate
            possible = bool(validate({**task, "execution": higher}, root)["execution"].get("review_providers"))
    except HarnessError: possible = False
    return {"level": "standard", "reasons": reasons, "possible": possible,
            **({"next_step": "new_task" if routed or not possible else "assurance"} if registered else {})}
