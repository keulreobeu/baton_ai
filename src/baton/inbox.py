"""LIMIT-001: the Tasks that need a person's decision, and one fixed answer to each.

Reading changes nothing. An answer applies once, only to the state that was shown, and never
merges or pushes.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import assurance, group as groups
from .contracts import HarnessError, digest, person
from .isolation import process_alive, snapshot
from .ladder import MAX_QUESTIONS, attempt_limit, open_question
from .lost_tests import UNKNOWN, lost
from .managed import TERMINAL
from .quota_wait import expired

SHOWN_FILES = 50
DIRECT = "완료로 승인하고 변경을 별도 브랜치에 커밋. 병합은 직접 해야 함"
ANSWERS = {"approve": "검증과 독립 검토 증거를 확인하고 완료로 승인",
           "retry": "남은 실행 횟수 안에서 AI가 다시 실행",
           "recover": "멈춘 실행을 정리하고 다시 실행 대기로 전환",
           "answer": "작성 AI의 질문에 글로 답하고 이어서 실행",
           "restart": "이 Task의 변경을 버리고 묶음 브랜치의 최신 상태에서 다시 작성",
           "review": "작성은 그대로 두고 테스트와 교차 검토만 worker가 다시 함. 검토 AI를 부를 수 있음",
           "collect": "검토 지적이 남은 채로 묶음 브랜치에 모음",
           "cancel": "이 Task를 취소"}
_STOPPED = {"REVIEW_REQUIRED", "WAITING_FOR_APPROVAL", "WAITING_FOR_PROVIDER", "FAILED", "BLOCKED", "INTERRUPTED",
            "RETRYING", "QUOTA_EXHAUSTED"}  # the last two without a lease: the process ended between two steps


def _stored(row):
    return digest({key: row[key] for key in ("state", "hash", "attempt", "control", "lease", "worktree", "result")})


def _exhausted(row):
    execution = row["task"]["execution"]
    return row["attempt"] >= attempt_limit(execution, row["result"]) or row["elapsed"] >= execution["total_timeout_seconds"]


def _options(row, direct=False, unverified=None, group=None):
    """(answers that can be given, {answer: why it cannot})"""
    state, result = row["state"], row["result"]
    if group and not row["lease"] and not open_question(result):
        answers, refused = groups.options(row, group)
        if state != "REVIEW_REQUIRED":
            plain, why = _options(row)
            answers, refused = [*plain[:-1], *answers], {**why, **refused}
        return answers, refused
    if row["task"]["execution"].get("runtime") == "orca":
        return [], {"all": "orca_runtime_commands_required"}
    if row["lease"]:
        return (["cancel"], {"recover": "uncertain_dispatch_requires_review"}) if result.get("uncertain_dispatch") else (["recover", "cancel"], {})
    if open_question(result):
        refused = ("question_limit_reached" if len(result.get("answered_questions", [])) >= MAX_QUESTIONS else
                   "execution_budget_exhausted" if row["elapsed"] >= row["task"]["execution"]["total_timeout_seconds"] else None)
        return (["cancel"], {"answer": refused}) if refused else (["answer", "cancel"], {})
    if state == "REVIEW_REQUIRED":
        missing = ("validation_required" if result.get("validation_passed") is not True else
                   "official_v3_unresolved" if result.get("official_v3_unresolved") is True else
                   assurance.gap(row["task"], result) or unverified if direct or assurance.gap(row["task"], result) else
                   "independent_review_required" if not result.get("review_evidence") else
                   "integration_evidence_required" if not result.get("integration_evidence") else None)
        again, late = assurance.review_again(row)
        return ([*([] if missing else ["approve"]), *(["review"] if again else []), "cancel"],
                {**({"approve": missing} if missing else {}), **({"review": late} if late else {})})
    if state == "WAITING_FOR_APPROVAL" or state == "READY" and not _overdue(row):
        return ["cancel"], {}
    refused = ("uncertain_dispatch_requires_review" if result.get("uncertain_dispatch") else
               "execution_budget_exhausted" if _exhausted(row) else None)
    return (["cancel"], {"retry": refused}) if refused else (["retry", "cancel"], {})


def _overdue(row):
    """An automatic resume that no worker carried out within its limit: only a person can go on."""
    wait = row["result"].get("quota_wait")
    return isinstance(wait, dict) and wait.get("status") in {"waiting", "resuming"} and expired(wait)


def _stuck(store, row):
    """Why no worker can ever start this READY Task, or None."""
    if row["task"]["execution"].get("runtime") == "orca":
        return None
    if any(store.get(name)["state"] == "CANCELLED" for name in row["task"]["depends_on"]):
        return "dependency_cancelled"
    if store.unmerged(row): return "dependency_not_merged"
    return "execution_budget_exhausted" if _exhausted(row) else None


def _group(store, row):
    name = row["task"]["execution"].get("group")
    return groups.get(store, name) if name else None


def _pending(store, row): return waits(store, row, _group(store, row))


def waits(store, row, group=None):
    """Whether a person has to decide about this Task. One of a group is often the group's matter."""
    if group and groups.quiet(row, group): return False
    if store.review_queued(row): return False  # a worker repeats its review
    if row["lease"]:  # only a local worker that no longer exists
        return row["task"]["execution"].get("runtime") != "orca" and not process_alive(row["pid"])
    if open_question(row["result"]) and row["state"] not in TERMINAL: return True  # also after a pause that came at the same moment
    if row["state"] == "READY":
        return bool(_stuck(store, row)) or _overdue(row)
    if row["state"] not in _STOPPED:
        return False
    wait = row["result"].get("quota_wait")
    waiting = row["state"] == "WAITING_FOR_PROVIDER" and isinstance(wait, dict) and wait.get("status") == "waiting"
    return not waiting or _overdue(row)


def _reason(store, row, group=None):
    return (groups.held(row, group) if group and row["state"] == "REVIEW_REQUIRED" and not row["lease"] else
            "worker_stopped" if row["lease"] else "author_question" if open_question(row["result"]) else "quota_wait_expired" if _overdue(row) else
            _stuck(store, row) if row["state"] == "READY" else
            "review_required" if row["state"] == "REVIEW_REQUIRED" else row["result"].get("reason") or row["state"].lower())


def _describe(store, row):
    from .orchestrator import left_to_ci_tests
    result, group = row["result"], _group(store, row)
    try:
        files = snapshot(Path(row["worktree"]), base=result.get("base_commit") or "HEAD") if row["worktree"] else {}
    except (HarnessError, OSError):
        files = None
    review, wait, clean = result.get("auto_review"), result.get("quota_wait"), result.get("clean_check")
    direct = not group and assurance.direct(store.root, row)
    unverified = assurance.unverified(store.root, row) if direct else None
    answers, refused = _options(row, direct, unverified, group)
    step = (assurance.repeat(store.root, row) if unverified and refused.get("approve") == unverified or store.validation_interrupted(row) else
            assurance.next_step(row["task"], result) if (assurance.gap(row["task"], result) if group else refused.get("approve") == assurance.gap(row["task"], result)) else None)
    return {"task": row["id"], "state": row["state"], "reason": _reason(store, row, group), "group": group and group["id"],
            "requested": row["control"],  # a pause or cancel nobody has carried out yet
            "objective": row["task"]["objective"],
            "attempt": row["attempt"], "max_attempts": attempt_limit(row["task"]["execution"], result),
            "changed_files": None if files is None else sorted(files)[:SHOWN_FILES],
            "changed_file_count": None if files is None else len(files),
            "lost_tests": lost(row["worktree"], result.get("base_commit") or "HEAD", tuple(sorted(files.items()))) if files else {"message": UNKNOWN, "lines": []} if files is None else None,
            "validation_passed": result.get("validation_passed") is True,
            # A stopped or changed run keeps older checks; the flag above says whether they count.
            "checks": [{key: check.get(key) for key in ("argv", "exit_code", "test_count")}
                       for check in result.get("validation") or [] if isinstance(check, dict)],
            "write_limit_off": any(isinstance(check, dict) and check.get("write_limit") == "off" for check in result.get("validation") or []),
            "left_to_ci": left_to_ci_tests(result.get("validation")),
            "auto_review": {key: review.get(key) for key in ("status", "reason", "reviewer_provider", "fixes", "findings")}
            if isinstance(review, dict) else None,
            "question": open_question(result) and open_question(result)["text"],
            "answered_questions": [{key: item[key] for key in ("question", "answer")} for item in result.get("answered_questions", [])],
            "assurance": row["task"]["execution"].get("assurance"),
            "choice_reason": (row["task"]["execution"].get("routing") or {}).get("reason") or None,
            "clean_check": {"status": assurance.standing(clean, result), "reason": clean.get("reason")} if isinstance(clean, dict) else None,
            "advice": assurance.advice(row, store.root, files),
            "blocked_provider": result.get("blocked_provider"), "provider_check": result.get("provider_check"),
            "quota_wait": {key: wait.get(key) for key in ("status", "reason", "count")} if isinstance(wait, dict) else None,
            "next_step": None if step != "new_task" and row["elapsed"] >= row["task"]["execution"]["total_timeout_seconds"] else step,  # no time is left to check
            "answers": {name: DIRECT if direct and name == "approve" else ANSWERS[name] for name in answers}, "unavailable": refused,
            "token": digest({"stored": _stored(row), "files": files})[:16]}


def pending(store):
    """Every Task that waits for a person, in priority order."""
    rows = [store.get(item["id"]) for item in store.tasks()]
    return [_describe(store, row) for row in rows if _pending(store, row)]


def waiting(store):
    """NOTIFY-001: the same Tasks as `pending`, without reading their files."""
    rows = [store.get(item["id"]) for item in store.tasks()]
    return [{"task": row["id"], "state": row["state"], "reason": _reason(store, row, _group(store, row)), "attempt": row["attempt"]}
            for row in rows if _pending(store, row)]


def answer(store, task, choice, token, by, text=None):
    """Apply one answer to the state shown with `token`; a changed state is refused."""
    by = person(by)
    if choice not in ANSWERS:
        raise HarnessError("unknown_answer")
    if (choice == "answer") != (text is not None): raise HarnessError("answer_text_required" if text is None else "answer_text_not_expected")
    row = store.get(task)
    if not _pending(store, row):
        raise HarnessError("no_decision_required")
    item = _describe(store, row)
    if item["token"] != token:
        raise HarnessError("state_changed_since_shown")
    if choice not in item["answers"]:
        raise HarnessError(item["unavailable"].get(choice, "answer_not_available"))
    decision = {"answer": choice, "by": by, "token": token, "stored": _stored(row)}
    if choice == "approve":
        return store.approve(task, by, decision=decision)
    if choice == "answer":
        return store.answer_question(task, text, by=by, decision=decision)
    if choice == "restart":
        from .group_run import restart
        return restart(store, task, decision)
    if choice == "review": return groups.review_again(store, task, decision) if row["task"]["execution"].get("group") else store.queue_review(task, decision)
    if choice == "collect": return groups.collect_anyway(store, task, decision)
    if choice == "retry" and row["state"] == "REVIEW_REQUIRED": return groups.try_again(store, task, decision)
    if choice == "cancel":
        return store.control(task, "cancel", decision=decision)
    return store.ready(task, recover=choice == "recover", decision=decision)


def respond(store, experiments, *, task=None, experiment=None, group=None, choice, token, by, text=None):
    """One answer from the command or the screen, with the same rules: never a merge or push."""
    from . import rd
    if experiment:
        if text is not None: raise HarnessError("answer_text_not_expected")
        row = rd.answer(experiments, experiment, choice, token, by)
        return {"experiment": experiment, "answer": choice, "state": row["status"], "draft": row["result"].get("draft")}
    if group:
        if text is not None: raise HarnessError("answer_text_not_expected")
        row = groups.answer(store, group, choice, token, by)
        return {"group": group, "answer": choice, "state": row["status"], "branch": groups.branch(group) if row["result"]["base"] else None}
    if choice == "approve":
        # As `approve`: a local commit when auto-commit is on.
        from .autocommit import auto_commit_task
        from .isolation import repository_lock
        with repository_lock(store.root):
            answer(store, task, choice, token, by, text)
            row = auto_commit_task(store, task)
    else: row = answer(store, task, choice, token, by, text)
    return {"task": task, "answer": choice, "state": row["state"], **({"commit": commit(row["result"])} if choice == "approve" else {})}


def commit(result):
    """Where an approved change is: {status, branch, error}, or None when no commit was asked for."""
    return {"status": result["commit_status"], "branch": result.get("branch"), "error": result.get("commit_error")} if result.get("commit_status") else None


def record(store, c, row, decision):
    """Inside the transaction of the transition: refuse a changed state, then log who chose what."""
    if _stored({**dict(row), "result": json.loads(row["result"])}) != decision["stored"]:
        raise HarnessError("state_changed_since_shown")
    store.event(c, row["id"], "decision", {"answer": decision["answer"], "by": decision["by"], "token": decision["token"]})
