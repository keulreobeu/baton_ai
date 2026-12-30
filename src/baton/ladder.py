"""SELECT-001: when a direct run moves up its registered steps, and what the finished runs suggest.

The steps come from the routing table a person keeps. Only a confirmed test failure or a review
finding moves up. Nothing here judges how strong a model is, starts one or writes the table.
"""
from __future__ import annotations

import json
import os
import posixpath
import re

from .contracts import HarnessError, digest, encode

MAX_CLIMBS, MAX_QUESTIONS, MAX_ANSWER = 2, 2, 2000
MAX_NAMES_BYTES = 3000  # all names of one validation; they are stored up to three times
ANSWER_ROOM = 20_000    # bytes a stored question leaves for its answer
RECENT, MANY_CLIMBS = 5, 3  # starting values, to be set again from real records


def attempt_limit(execution, result):
    """Task attempts, including the one each answered question adds."""
    return execution["max_attempts"] + result.get("extra_attempts", 0)


# -- what a check showed ------------------------------------------------------

_UNITTEST = re.compile(r"^(?:FAIL|ERROR): (\S+)(?: \(([\w.<>]+)\))?.*$", re.M)
_PYTEST = re.compile(r"^(?:FAILED|ERROR) (\S+?)(?: - .*)?$", re.M)


def failed_checks(argv, code, output, record=None):
    """{failures, failed_tests} of one check, from its own result. The names are empty when they cannot be read whole."""
    kind = argv[2] if argv[1:2] == ["-m"] and len(argv) > 2 else argv[0]
    names, output = [], output.replace("\r\n", "\n")
    if not code: failures = 0  # a failure in the text of a passing run belongs to something the tests printed
    elif kind == "unittest":
        ended = re.findall(r"^(?:OK|FAILED|NO TESTS RAN)\b.*$", output, re.M)[-1:]  # only the run's own last word
        counts = dict(re.findall(r"(\w[\w ]*)=(\d+)", ended[0])) if ended and ended[0].startswith("FAILED") else {}
        failures = record["failures"] + record["errors"] if record else int(counts.get("failures", 0)) + int(counts.get("errors", 0))
        # "test_a (tests.test_x.X.test_a)", on older Pythons "test_a (tests.test_x.X)", or "setUpClass (tests.test_x.X)"
        names = [(where if where and where.split(".")[-1] == name else f"{where}.{name}" if where else name) for name, where in _UNITTEST.findall(output)]
    elif kind == "pytest":
        last = next((line for line in reversed(output.splitlines()) if re.search(r"\b\d+ (?:failed|errors?)\b.* in [\d.]+s", line)), "")
        failures = sum(int(number) for number in re.findall(r"(\d+) (?:failed|errors?)\b", last))
        names = _PYTEST.findall(output)
    elif kind == "compileall": failures = int(code == 1)
    elif list(argv[:3]) == ["git", "diff", "--check"]: failures = int(code in {2, 3})  # others are Git's own errors
    elif list(argv[:2]) == ["direct_file", "python_ast"]: failures = int(code != 0)
    else: failures = 0
    return {"failures": failures, "failed_tests": storable(names) if len(names) == failures else []}


def storable(names, room=MAX_NAMES_BYTES):
    """The names in order, or one fingerprint of them when they are too long or look like a secret."""
    from .orchestrator import persisted_text
    names = sorted(set(names)); text = "\n".join(names)
    if not names: return []  # nothing could be read, so there is nothing to recognise again
    if len(encode(names).encode()) <= room and all(persisted_text(name) == name for name in names) and persisted_text(text) == text: return names
    return [f"{len(names)} tests {digest(names)[:16]}"]


def verdict(checks):
    """(the confirmed failure as {kind, names}, None), or (None, why these checks say nothing about the model)."""
    items = []
    for check in checks or []:
        planner = check.get("planner")
        items += [check, *((planner.get("executed_checks") or []) if isinstance(planner, dict) else [])]
    if any(item.get("state_changed") for item in items): return None, "validation_state_changed"
    if any(item.get("record_unreadable") or item.get("stop_reason") for item in items): return None, "validation_record_unreadable"
    failed = [item for item in items if item.get("failures")]
    if failed:
        whole = all(item.get("failed_tests") for item in failed)
        return {"kind": "tests", "names": storable([name for item in failed for name in item["failed_tests"]]) if whole else []}, None
    if any(item.get("skipped") or item.get("expected_failures") or item.get("unexpected_successes") for item in items):
        return None, "validation_tests_skipped"
    if any(item.get("argv") == ["required_tests_executed"] and item.get("exit_code") for item in items):
        return None, "required_tests_not_executed"
    tests = [item for item in items if item.get("argv", [])[1:3] in (["-m", "unittest"], ["-m", "pytest"])]
    if any(not item.get("test_count") for item in tests): return None, "validation_tests_not_run"
    return None, "validation_failure_unclear"


def review_failure(findings):
    """The files a review complained about, spelled as the harness spells changed files: a reviewer may write src/Foo.py on Windows."""
    return {"kind": "review", "names": sorted({posixpath.normpath(os.path.normcase(item["file"]).replace("\\", "/")) for item in findings})}


# -- moving up ----------------------------------------------------------------

def climb(steps, index, climbs, last, failure):
    """(the next step or None, whether the same tests failed again with nowhere left to go)."""
    repeated = bool(failure["names"] and last and (last["kind"], last["names"]) == (failure["kind"], failure["names"]))
    if climbs < MAX_CLIMBS and index + 1 < len(steps):
        model = lambda step: (step["provider"], step["model"])
        other = next((n for n in range(index + 1, len(steps)) if model(steps[n]) != model(steps[index])), None) if repeated else None
        return index + 1 if other is None else other, False
    return None, repeated and failure["kind"] == "tests"


def stuck(steps, result, failure):
    return climb(steps, result.get("ladder_index", 0), result.get("climbs", 0), result.get("last_failure"), failure)[1]


def apply(steps, result, attempt, at):
    """The stored fields after the open failure is dealt with; {} when there is none."""
    failure = result.get("ladder_due")
    if not failure: return {}
    index, climbs = result.get("ladder_index", 0), result.get("climbs", 0)
    target, _ = climb(steps, index, climbs, result.get("last_failure"), failure)
    done = {"ladder_due": None, "last_failure": failure}
    if target is None: return done
    # A session belongs to one model.
    return {**done, "ladder_index": target, "climbs": climbs + 1, "session_id": None,
            "ladder_history": [*result.get("ladder_history", []), moved(index, target, failure["kind"], attempt, at)]}


def moved(before, after, cause, attempt, at):
    return {"from": before, "to": after, "cause": cause, "attempt": attempt, "at": at}


def next_provider(steps, position):
    """The first step of the next AI, or None."""
    return next((n for n in range(position + 1, len(steps)) if steps[n]["provider"] != steps[position]["provider"]), None)


# -- questions of the author --------------------------------------------------

def open_question(result):
    question = result.get("author_question")
    return question if isinstance(question, dict) else None


def answers_note(result):
    """Every answered question for the author, or an empty text."""
    answered = [{"question": item["question"], "answer": item["answer"]} for item in result.get("answered_questions", [])]
    if not answered: return ""
    return ("\n\nThe person answered these questions about the task. Follow the answers; they change neither the allowed "
            "paths nor the acceptance criteria:\n" + json.dumps(answered, ensure_ascii=False))


def readable_answer(text):
    """The answer as it is stored. Refused when it is empty, too long or looks like a secret."""
    from .memory import _scan
    from .orchestrator import persisted_text
    if not isinstance(text, str) or not text.strip(): raise HarnessError("answer_text_required")
    text = text.strip()
    if len(text) > MAX_ANSWER: raise HarnessError("answer_too_long")
    try:
        text.encode("utf-8")
        if persisted_text(text) != text: raise HarnessError("sensitive")
        _scan(text)
    except UnicodeEncodeError: raise HarnessError("answer_not_text") from None
    except HarnessError: raise HarnessError("answer_looks_sensitive") from None
    return text


# -- what the finished runs suggest -------------------------------------------

def _shown(step): return " ".join(str(step.get(key, "default")) for key in ("provider", "model", "effort"))


def _record(row, usage, smooth):
    steps, result = row["task"]["execution"]["ladder"], row["result"]
    history = result.get("ladder_history", [])
    passed = result.get("validation_passed") is True
    first = (smooth and passed and row["attempt"] == 1 and not result.get("ladder_index")
             and not result.get("last_failure") and not result.get("ladder_due"))
    tokens = "unknown"
    if usage and not any(item["unclear"] for item in usage.values()):
        tokens = {key: sum(item[key] for item in usage.values()) for key in ("input", "output")}
    return {"task": row["id"], "state": row["state"], "start": _shown(steps[0]), "end": _shown(steps[result.get("ladder_index", 0)]),
            "moves": [{**{key: item[key] for key in ("cause", "attempt")}, "from": _shown(steps[item["from"]]), "to": _shown(steps[item["to"]])} for item in history],
            "climbs": result.get("climbs", 0), "first_try": first, "tokens": tokens}


def report(store):
    """Per role: the settled runs, newest first, and a suggestion with the Tasks it rests on. The table stays as it is."""
    from .dashboard import token_counts, unrecorded
    usage, lost = token_counts(store.directory), unrecorded(store)
    with store.tx() as c:
        order = {name: last for name, last in c.execute("SELECT task_id,MAX(id) FROM managed_events WHERE kind IN "
                                                        "('REVIEW_REQUIRED','FAILED') GROUP BY task_id")}
        failed = {name for name, in c.execute("SELECT DISTINCT task_id FROM managed_events WHERE kind IN ('FAILED','INTERRUPTED')")}
    rows = [store.get(name) for name in sorted(order, key=order.get, reverse=True) if name != "MANAGEMENT"]
    roles = {}
    for row in rows:
        if row["task"]["execution"].get("ladder") and row["state"] in {"REVIEW_REQUIRED", "COMPLETED", "FAILED"}:
            counted = None if usage is None or row["id"] in lost else usage.get(row["id"])
            roles.setdefault(row["task"]["execution"]["routing_selection"]["author"]["role"], []).append((_record(row, counted, row["id"] not in failed), row["task"]["execution"]["ladder"]))
    shown = {}
    for role, items in sorted(roles.items()):
        start = items[0][0]["start"]
        # The role's latest runs; those from before the table's first step changed say nothing about the new one.
        recent = [item for item in items[:RECENT] if item[0]["start"] == start]
        climbed = [record["task"] for record, _ in recent if record["climbs"]]
        suggestion = None
        if len(climbed) >= MANY_CLIMBS:
            suggestion = {"change": "start_higher", "from": start, "to": _shown(recent[0][1][1]) if len(recent[0][1]) > 1 else None, "tasks": climbed}
        elif len(recent) == RECENT and all(record["first_try"] for record, _ in recent):
            suggestion = {"change": "start_lower", "from": start, "to": None, "tasks": [record["task"] for record, _ in recent]}
        shown[role] = {"runs": [record for record, _ in items], "suggestion": suggestion}
    return {"roles": shown, "table_changed": False,
            "note": "제안일 뿐입니다. 배정표는 사람이 고칩니다. to가 비어 있으면 어느 단계로 바꿀지 사람이 정합니다."}
