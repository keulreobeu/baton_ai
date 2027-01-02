"""PARALLEL-001: several Tasks for one goal. A person approves their plan once, and the result once.

This module holds the records and the rules: what a list of Tasks may say, when a Task of a group may
start, and what a person can answer. `group_run` puts finished Tasks together. No AI is started here.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import time

from .assurance import LEVELS, gap, review_again as reviewable, standing, touched
from .auto_review import manifest_hash
from .contracts import HarnessError, digest, encode, identifier, overlaps, person, safe
from .isolation import check_context, git, process_alive
from .ladder import attempt_limit, open_question
from .structure import check_lead
from .lost_tests import lost

MAX_TASKS, MIN_TASKS, MAX_REPLANS, RUNS_PER_TASK, MAX_RUNS = 8, 2, 2, 5, 400
LEAD_RUNS = 10  # before there is a plan, and so a number of Tasks
SHOWN_FILES = 100
BRANCH = "codex/group-"
SPLITTING, PLANNED, STOPPED, RUNNING, COMPLETED, CANCELLED = "splitting", "planned", "stopped", "running", "completed", "cancelled"
ENDED = {COMPLETED, CANCELLED}
ITEM = {"name", "objective", "acceptance_criteria", "role", "allowed_paths", "depends_on", "context_files", "validation"}
OPTIONAL = {"depends_on", "context_files"}
ROLE_GROUPS = {"writing", "design", "investigation"}
LIMITS = {"max_attempts", "timeout_seconds", "total_timeout_seconds"}
ANSWERS = {"accept_plan": "보여 준 계획 그대로 Task를 등록하고 시작",
           "discard": "새 계획을 버리고 지금 Task들로 계속",
           "approve": "모은 변경 전체를 완료로 승인. 병합은 직접 해야 함",
           "retry": "끝내지 못한 단계를 다시 실행",
           "replan": "남은 일을 총괄 AI가 다시 나눔. 새 계획도 승인해야 시작함",
           "raise_limit": "AI 실행 횟수의 상한을 올리고 계속",
           "cancel": "끝나지 않은 Task를 모두 취소. 모은 브랜치는 남음"}


class PlanRefused(HarnessError):
    """Why a list of Tasks is not a plan, and which entry it is about."""
    def __init__(self, code, where=None):
        super().__init__(code)
        self.where = where if where is None else str(where)[:200].encode("utf-8", "replace").decode("utf-8")  # it may quote what an AI wrote


# -- what a person asks for ---------------------------------------------------

def _tested(checks):
    return any(check["argv"][1:3] in (["-m", "unittest"], ["-m", "pytest"]) for check in checks)


def _plain_checks(checks):
    """Whether each check says only what it runs and for which criteria: that is all a person is shown."""
    return isinstance(checks, list) and all(isinstance(check, dict) and set(check) == {"argv", "acs"} for check in checks)


def settle(body, root):
    """The request of a group as it is stored."""
    try: return _settle(body, root)
    except HarnessError: raise
    except (ValueError, OSError, RecursionError): raise HarnessError("invalid_group") from None  # text or paths that no file system or file could hold


def _settle(body, root):
    from .managed import validate
    from .orchestrator import baton_development_root
    if baton_development_root(root) is not False: raise HarnessError("group_not_for_baton")
    safe(body)
    known = {"group_id", "objective", "acceptance_criteria", "scope", "validation", "routing", "assurance", "limits",
             "wait_for_quota", "author_report", "priority"}
    if not isinstance(body, dict) or set(body) - known or not isinstance(body.get("scope"), dict): raise HarnessError("invalid_group")
    name, limits, routing = identifier(body.get("group_id")), body.get("limits", {}), body.get("routing")
    if len(name) > 40: raise HarnessError("invalid_group")
    if not isinstance(limits, dict) or set(limits) - LIMITS - {"max_runs"}: raise HarnessError("invalid_group_limits")
    runs = limits.get("max_runs")
    if runs is not None and (type(runs) is not int or not 2 <= runs <= MAX_RUNS): raise HarnessError("invalid_group_limits")
    if not isinstance(routing, dict) or set(routing) - {"preset", "provider", "reviewer", "review_provider", "approved", "reason"}:
        raise HarnessError("invalid_routing_request")  # the author's role belongs to each Task
    level = body.get("assurance", "standard")
    if level not in LEVELS: raise HarnessError("invalid_assurance")
    flags = {key: body.get(key, False) for key in ("wait_for_quota", "author_report")}
    if any(type(value) is not bool for value in flags.values()): raise HarnessError("invalid_group")
    if not _plain_checks(body.get("validation")): raise HarnessError("invalid_validation")
    # A group is checked like one Task over everything it may change.
    whole = validate({"task_id": name, "objective": body.get("objective"), "acceptance_criteria": body.get("acceptance_criteria"),
                      "scope": body["scope"], "validation": body.get("validation"), "priority": body.get("priority", "normal"),
                      "execution": {"max_attempts": 3, **{key: value for key, value in limits.items() if key in LIMITS}}}, root)
    if not _tested(whole["validation"]): raise HarnessError("group_test_required")
    return {"group_id": name, **{key: whole[key] for key in ("objective", "acceptance_criteria", "scope", "validation", "priority")},
            "assurance": level, "routing": routing, **flags,
            "limits": {**{key: whole["execution"][key] for key in sorted(LIMITS)}, "max_runs": runs}}


def whole_task(body):
    """The group as the one Task that its final checks and the whole review see."""
    return {"task_id": body["group_id"], **{key: body[key] for key in ("objective", "acceptance_criteria", "scope", "validation")},
            "execution": {**{key: body["limits"][key] for key in LIMITS}, "ladder": []}}


# -- what a list of Tasks may say ----------------------------------------------

def _inside(path, allowed):
    return any(overlaps(path, parent) and len(path.rstrip("/")) >= len(parent.rstrip("/")) for parent in allowed)


def _earlier(bodies):
    """{Task: every Task it waits for, directly or through others}"""
    direct = {body["task_id"]: set(body["depends_on"]) for body in bodies}
    found = {}
    def walk(name):
        if name not in found:
            found[name] = set()
            for dep in direct.get(name, ()): found[name] |= {dep} | walk(dep)
        return found[name]
    for name in direct: walk(name)
    return found


def _roles(root):
    from .routing import _profile
    return {name: role for name, role in _profile(root)[2].items() if role["group"] in ROLE_GROUPS}


def plan(body, items, root, kept=()):
    """The Tasks a list describes, ready to be registered, or PlanRefused. `kept` are the collected ones, which stay."""
    from .managed import _registration, validate
    from .planning import build_plan
    group = body["group_id"]
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items): raise PlanRefused("plan_not_a_list")
    if not items or not (MIN_TASKS if not kept else 1) <= len(items) + len(kept) <= MAX_TASKS: raise PlanRefused("plan_task_count")
    roles, names = _roles(root), {}
    for number, item in enumerate(items, 1):
        name = item.get("name")
        try: identifier(name)
        except HarnessError: raise PlanRefused("invalid_identifier", f"#{number}") from None
        if set(item) - ITEM: raise PlanRefused("plan_field_not_allowed", f"{name}: {sorted(set(item) - ITEM)[0]}")
        if ITEM - OPTIONAL - set(item): raise PlanRefused("plan_field_missing", f"{name}: {sorted(ITEM - OPTIONAL - set(item))[0]}")
        if name.casefold() in names: raise PlanRefused("plan_name_repeated", name)
        names[name.casefold()] = group + "-" + name
    known = {**{task["task_id"].removeprefix(group + "-"): task["task_id"] for task in kept}, **{item["name"]: names[item["name"].casefold()] for item in items}}
    bodies = []
    for item in items:
        name, after = item["name"], item.get("depends_on", [])
        if not isinstance(item["role"], str) or item["role"] not in roles: raise PlanRefused("plan_role_not_allowed", name)
        if not isinstance(after, list) or any(not isinstance(dep, str) or dep not in known for dep in after): raise PlanRefused("plan_unknown_dependency", name)
        if len(set(after)) != len(after): raise PlanRefused("plan_unknown_dependency", name)
        if not _plain_checks(item["validation"]): raise PlanRefused("plan_field_not_allowed", f"{name}: validation")
        try:
            task = validate({"task_id": known[name], "objective": item["objective"], "acceptance_criteria": item["acceptance_criteria"],
                             "scope": {"allowed_paths": item["allowed_paths"], "forbidden_paths": body["scope"]["forbidden_paths"]},
                             "depends_on": [known[dep] for dep in after], "context_files": item.get("context_files", []),
                             "validation": item["validation"], "priority": body["priority"],
                             "execution": {"routing": {**body["routing"], "author": item["role"]}, "assurance": body["assurance"], "continue_partial": True,
                                           **({"wait_for_quota": True} if body["wait_for_quota"] else {}), **({"author_report": True} if body["author_report"] else {}),
                                           **{key: body["limits"][key] for key in LIMITS}}}, root)
            if not all(_inside(path, body["scope"]["allowed_paths"]) for path in task["scope"]["allowed_paths"]): raise PlanRefused("plan_path_outside_group")
            if not _tested(task["validation"]): raise PlanRefused("plan_test_required")
            # A run gets no other files. Sizes count for the first plan only: a later one starts from the branch and not from this checkout.
            check_context({**task, "depends_on": task["depends_on"] or [other["task_id"] for other in kept]}, root)
            task = _registration(task, root)
        except HarnessError as exc:
            exc.where = name; raise
        except (ValueError, OSError, RecursionError): raise PlanRefused("plan_not_a_list", name) from None
        task["execution"]["group"] = group
        bodies.append(task)
    try: build_plan([{**task, "depends_on": [dep for dep in task["depends_on"] if dep in {b["task_id"] for b in bodies}]} for task in bodies])
    except ValueError: raise PlanRefused("plan_cycle") from None
    earlier = _earlier(bodies)
    for n, one in enumerate(bodies):
        for other in bodies[n + 1:]:
            if (any(overlaps(a, b) for a in one["scope"]["allowed_paths"] for b in other["scope"]["allowed_paths"])
                    and other["task_id"] not in earlier[one["task_id"]] and one["task_id"] not in earlier[other["task_id"]]):
                raise PlanRefused("plan_paths_overlap", f"{short(one)}, {short(other)}")
    missing = [ac for ac in body["acceptance_criteria"] if not any(ac in task["acceptance_criteria"] for task in [*bodies, *kept])]
    if missing: raise PlanRefused("plan_criterion_without_task", missing[0])
    if body["assurance"] == "strict" and not whole_reviewers([*bodies, *kept]): raise PlanRefused("group_reviewer_required")
    return bodies


def short(task): return task["task_id"].removeprefix(task["execution"]["group"] + "-")


def whole_reviewers(bodies, authors=None):
    """[(entry, Task that registered it, its position there)] of the reviewers that wrote, or could write, nothing."""
    writing = set(authors) if authors is not None else {entry["provider"] for task in bodies for entry in task["execution"]["providers"]}
    found = {}
    for task in bodies:
        for position, entry in enumerate(task["execution"].get("review_providers", [])):
            if entry["provider"] not in writing: found.setdefault(entry["provider"], (entry, task, position))
    return list(found.values())


# -- the records --------------------------------------------------------------

def branch(name): return BRANCH + name


def branch_sha(root, name):
    """The commit the group's branch points to, or None."""
    return git(root, "for-each-ref", "--format=%(objectname)", "refs/heads/" + branch(name)).strip() or None


def _row(c, name):
    r = c.execute("SELECT * FROM managed_groups WHERE id=?", (name,)).fetchone()
    if r is None: raise HarnessError("unknown_group")
    return {**dict(r), "body": json.loads(r["body"]), "result": json.loads(r["result"])}


def _save(c, row):
    c.execute("UPDATE managed_groups SET status=?,control=?,result=? WHERE id=?", (row["status"], row["control"], encode(row["result"]), row["id"]))


def _member(c, name):
    r = dict(c.execute("SELECT * FROM managed_tasks WHERE id=?", (name,)).fetchone())
    return {**r, "task": json.loads(r.pop("body")), "result": json.loads(r["result"])}


def members(c, row):
    """The Tasks that count: the ones of the present plan, without those a new plan replaced."""
    return [_member(c, name) for name in row["result"]["members"]]


def collected(row): return {item["task"]: item for item in row["result"]["collected"]}


def _live(row, rows): return [r for r in rows if r["state"] != "CANCELLED" or r["id"] in collected(row)]


def get(store, name):
    with store.tx() as c: return _row(c, name)


def names(store, *, active=False):
    with store.tx() as c:
        return [r["id"] for r in c.execute("SELECT id,status FROM managed_groups ORDER BY rowid") if not active or r["status"] not in ENDED]


@contextmanager
def edit(store, name):
    """One change of a group's record, all of it or nothing: (connection, row)."""
    with store.tx() as c:
        row = _row(c, name)
        yield c, row
        _save(c, row)


def _event(store, c, name, kind, body=None): store.event(c, "GROUP:" + name, kind, body)


def create(store, request, *, use_lead=False):
    """Store a group. With `tasks` the list is already written, and no lead AI is asked."""
    if not isinstance(request, dict): raise HarnessError("invalid_group")
    body = settle({key: value for key, value in request.items() if key != "tasks"}, store.root)
    items = request.get("tasks")
    with store.tx() as c: old = c.execute("SELECT hash FROM managed_groups WHERE id=?", (body["group_id"],)).fetchone()
    if old:
        if old["hash"] != digest([body, items]): raise HarnessError("group_id_conflict")
        return get(store, body["group_id"])
    if items is None: check_lead(store.root, body["limits"]["max_runs"] or RUNS_PER_TASK * MAX_TASKS, use_lead)
    result = {"base": None, "members": [], "replaced": [], "collected": [], "moving": None, "plan": None, "runs": 0, "cap": body["limits"]["max_runs"] or LEAD_RUNS,
              "replans": 0, "accepted": {}, "stops": {}, "fixes": {}, "recheck": [], "too_large": None, "trouble": None, "final": None, "reason": None, "paused": []}
    if items is not None: result["plan"] = _planned(store, body, items, by="person")
    with store.tx() as c:
        if c.execute("SELECT 1 FROM managed_groups WHERE lower(id)=lower(?)", (body["group_id"],)).fetchone(): raise HarnessError("group_id_conflict")  # one branch file on Windows
        c.execute("INSERT INTO managed_groups VALUES(?,?,?,?,NULL,?)", (body["group_id"], encode(body), digest([body, items]), PLANNED if items is not None else SPLITTING, encode(result)))
        _event(store, c, body["group_id"], "CREATED", {"tasks": None if items is None else len(items)})
    return get(store, body["group_id"])


def _kept(c, row): return [_member(c, name)["task"] for name in collected(row)]


def _planned(store, body, items, *, by, kept=()):
    bodies = plan(body, items, store.root, kept)
    with store.tx() as c:
        for task in bodies:
            if c.execute("SELECT 1 FROM managed_tasks WHERE lower(id)=lower(?)", (task["task_id"],)).fetchone(): raise PlanRefused("plan_name_taken", short(task))
    return {"tasks": bodies, "by": by}


def propose(store, name, items, *, by="person", expected=None):
    """Put a list of Tasks forward for approval: the first one, one instead of it, or a new one for what is left."""
    row = get(store, name)
    if row["result"]["moving"]: row = _finish_move(store, name)
    with store.tx() as c: kept = _kept(c, row)
    again = row["result"]["base"] is not None
    if row["status"] in ENDED: raise HarnessError("group_ended")
    planned = _planned(store, row["body"], items, by=by, kept=kept)
    with edit(store, name) as (c, now):
        if now["status"] in ENDED or expected and now["status"] != expected or [i["task"] for i in now["result"]["collected"]] != [i["task"] for i in row["result"]["collected"]]:
            raise HarnessError("group_changed")
        if again and now["status"] == RUNNING: _count_replan(now)
        now["result"].update(plan=planned, reason=None)
        now["status"] = PLANNED
        _event(store, c, name, "PLANNED", {"by": by, "tasks": [task["task_id"] for task in planned["tasks"]], "plan": digest(planned["tasks"])})
    return get(store, name)


def _finish_move(store, name):
    """A worker stopped while it moved the branch: settle that first, so a new plan sees what is really in it."""
    from .group_run import recover
    from .runtime import execution_lock
    with execution_lock(store.root, "group", name): recover(store, name)
    row = get(store, name)
    if row["result"]["moving"]: raise HarnessError("group_branch_moved")
    return row


def _count_replan(row):
    if refused := _no_replan(row): raise HarnessError(refused)
    row["result"]["replans"] += 1


def _no_replan(row):
    if row["result"]["replans"] >= MAX_REPLANS: return "replan_limit_reached"
    return "group_is_full" if len(row["result"]["collected"]) >= MAX_TASKS else None


# -- rules other parts of BATON ask --------------------------------------------

def reserve(row):
    """The runs kept back for the one review of the whole change."""
    return int(row["body"]["assurance"] != "fast" and not (row["result"]["final"] or {}).get("review"))


def out_of_runs(row, *, whole=False):
    return row["result"]["runs"] + 1 > row["result"]["cap"] - (0 if whole else reserve(row))


def admit(store, c, task, *, validation_only=False):
    """Refuse the start of a Task whose group is not ready for it."""
    row = _row(c, task["execution"]["group"])
    if task["task_id"] in collected(row): raise HarnessError("group_task_collected")
    if row["control"] or row["status"] != RUNNING: raise HarnessError("group_not_running")
    if validation_only: return
    if row["result"]["too_large"] and row["body"]["assurance"] == "strict": raise HarnessError("group_review_too_large")
    if any(_member(c, name)["lease"] for name in row["result"]["replaced"]): raise HarnessError("group_waits_for_old_tasks")
    if any(dep not in collected(row) for dep in task["depends_on"]): raise HarnessError("dependency_not_completed")
    if out_of_runs(row): raise HarnessError("group_run_limit")


def refuse_collected(c, task):
    """A Task whose change is in the group's branch stays as it is until the group is approved or cancelled."""
    name = task["execution"].get("group")
    if not name: return
    row = _row(c, name)
    if task["task_id"] in collected(row) or task["task_id"] == (row["result"]["moving"] or {}).get("task"): raise HarnessError("group_task_collected")


def spend(store, name, *, whole=False):
    """Count one AI run before it starts. False when the limit is reached: only a person raises it."""
    with edit(store, name) as (_, row):
        if out_of_runs(row, whole=whole): return False
        row["result"]["runs"] += 1
    return True


def start_point(store, task):
    """Where the workspace of a Task begins: the group's branch as it is now, or the checkout's HEAD."""
    name = task["execution"].get("group")
    if not name: return "HEAD"
    sha = branch_sha(store.root, name)
    if sha is None: raise HarnessError("group_branch_missing")
    return sha


def earlier_note(store, task):
    """For the author: which Tasks came before and which files they changed, and nothing they said."""
    name = task["execution"].get("group")
    if not name or not task["depends_on"]: return ""
    done = collected(get(store, name))
    lines = [f"{dep}: " + (", ".join(done[dep]["files"][:50]) or "no files") for dep in task["depends_on"] if dep in done]
    return "\n\nTasks finished before this one, whose changes are already in this workspace, and the files they changed:\n" + "\n".join(lines)


# -- one Task of a group --------------------------------------------------------

def held(row, group):
    """Why a validated Task is not put together with the others by itself, or None."""
    result = row["result"]
    if stop := group["result"]["stops"].get(row["id"]): return stop["reason"]
    if result.get("validation_passed") is not True or result.get("official_v3_unresolved") is True: return "validation_required"
    if missing := gap(row["task"], result): return missing
    if row["task"]["execution"]["assurance"] == "standard" and standing(result.get("auto_review"), result) != "passed":
        if group["result"]["accepted"].get(row["id"]) != manifest_hash(result.get("changed_files"), result.get("base_commit")): return "auto_review_not_passed"
    return None


def budget_left(row):
    execution = row["task"]["execution"]
    return row["attempt"] < attempt_limit(execution, row["result"]) and row["elapsed"] < execution["total_timeout_seconds"]


def options(row, group):
    """(answers, {answer: why not}) for one stopped Task. It is never approved alone."""
    reason = held(row, group) if row["state"] == "REVIEW_REQUIRED" else None
    if row["state"] == "READY": return ["cancel"], {}
    answers, refused = [], {"approve": "group_task_approved_with_group"} if row["state"] == "REVIEW_REQUIRED" else {}
    if row["id"] in group["result"]["stops"]: answers.append("retry")
    elif reason == "auto_review_not_passed":
        if row["task"]["execution"]["assurance"] == "standard": answers.append("collect")
        else: refused["collect"] = reason
    if reason in {"auto_review_not_passed", "auto_review_missing"}:
        again, late = reviewable(row)
        if again and out_of_runs(group): again, late = False, "group_run_limit"
        if again: answers.insert(0, "review")
        elif late: refused["review"] = late
    if budget_left(row): answers.append("restart")
    else: refused["restart"] = "execution_budget_exhausted"
    return [*answers, "cancel"], refused


def quiet(row, group):
    """Whether a stopped Task waits for its group and not for a person."""
    if group["status"] != RUNNING or group["control"] or row["id"] not in group["result"]["members"] or row["id"] in collected(group): return True
    if row["id"] in group["result"]["recheck"]: return True  # a worker repeats its checks
    if row["lease"]: return False
    if row["state"] == "REVIEW_REQUIRED": return held(row, group) is None
    return row["state"] == "BLOCKED" and row["result"].get("reason") == "group_run_limit"


def collect_anyway(store, task, decision):
    """A person takes the change with its open review. It still has to pass the checks together with the others."""
    with store.tx() as c:
        r = store.row(c, task); body, result = json.loads(r["body"]), json.loads(r["result"])
        store._decide(c, r, decision)
        row = _row(c, body["execution"]["group"])
        row["result"]["accepted"][task] = manifest_hash(result.get("changed_files"), result.get("base_commit"))
        _save(c, row)
        _event(store, c, row["id"], "accepted", {"task": task})
    return store.get(task)


def review_again(store, task, decision):
    """A worker repeats the checks and the review of the finished change. Its author is not asked."""
    with store.tx() as c:
        r = store.row(c, task); store._decide(c, r, decision)
        row = _row(c, json.loads(r["body"])["execution"]["group"])
        if task not in row["result"]["recheck"]: row["result"]["recheck"].append(task)
        _save(c, row)
    return store.get(task)


def try_again(store, task, decision):
    """Put a Task together with the others once more after its stop."""
    with store.tx() as c:
        r = store.row(c, task); store._decide(c, r, decision)
        row = _row(c, json.loads(r["body"])["execution"]["group"])
        if row["result"]["stops"].pop(task, None) is None: raise HarnessError("no_decision_required")
        _save(c, row)
    return store.get(task)


# -- the whole group ------------------------------------------------------------

def _needs_person(store, group, rows):
    """The Tasks a person has to decide about before the group can go on."""
    from .inbox import waits
    return [r["id"] for r in rows if r["id"] not in collected(group) and waits(store, r, group)]


def outcome(final):
    """How the last look at the whole ended, or None: `passed` only when the checks and the review that belongs to it passed.

    The record keeps the two apart, because a person may approve open findings but never failed checks.
    """
    if not final or final["status"] != "passed" or not final["review"]: return final and final["status"]
    return {"passed": "passed", "unresolved": "unresolved"}.get(final["review"]["status"], "not_reviewed")


def standing_of(store, row, rows):
    """(what the group waits a person for or None, answers, {answer: why not})"""
    status, result = row["status"], row["result"]
    if status in ENDED or row["control"]: return None, [], {}
    if status == SPLITTING: return ("group_run_limit", ["raise_limit", "cancel"], {}) if out_of_runs(row) else (None, [], {})
    if status == STOPPED: return result["reason"], ["retry", *(["discard"] if result["base"] else []), "cancel"], {}
    if status == PLANNED: return "group_plan_ready", ["accept_plan", *(["discard"] if result["base"] else []), "cancel"], {}
    refused = {"replan": _no_replan(row)} if _no_replan(row) else {}
    replan = [] if refused else ["replan"]
    live, final = _live(row, rows), result["final"]
    if result["trouble"]: return result["trouble"], ["cancel"], {}  # looked at again by every worker
    if result["too_large"] and row["body"]["assurance"] == "strict": return "group_review_too_large", ["cancel"], {}
    if live and all(r["id"] in collected(row) for r in live):
        if final is None: return None, [], {}
        if final["status"] == "failed": return "group_checks_failed", [*replan, "cancel"], refused
        if final["status"] != "passed": return final["reason"], ["retry", *replan, "cancel"], refused
        tip = _tip(store, row)
        if tip != final["sha"]: return "group_branch_moved" if tip else "group_branch_missing", ["cancel"], {"approve": "group_branch_moved" if tip else "group_branch_missing"}
        review = final["review"] and final["review"]["status"]
        again = ["retry"] if review == "stopped" else []
        limit = ["raise_limit"] if (final["review"] or {}).get("reason") == "group_run_limit" else []
        if row["body"]["assurance"] == "strict" and review != "passed":
            return "group_review_not_passed", [*limit, *again, *replan, "cancel"], {**refused, "approve": "auto_review_not_passed"}
        reason = {"passed": "group_review_required", "unresolved": "group_review_findings"}.get(outcome(final), "group_review_missing")
        return reason, ["approve", *limit, *again, *replan, "cancel"], refused
    if not live: return "group_has_no_tasks", [*replan, "cancel"], refused
    if out_of_runs(row) and not any(r["lease"] for r in rows) and any(
            r["state"] == "READY" or "group_run_limit" in (r["result"].get("reason"), (r["result"].get("auto_review") or {}).get("reason")) for r in live if r["id"] not in collected(row)):
        return "group_run_limit", ["raise_limit", *replan, "cancel"], refused
    if _needs_person(store, row, live): return "group_task_stopped", [*replan, "cancel"], refused
    return None, [], {}


def raised(row, rows):
    """The next limit: again the usual number for each Task that is not finished."""
    return row["result"]["cap"] + RUNS_PER_TASK * max(1, len([r for r in _live(row, rows) if r["id"] not in collected(row)]))


def _next_cap(row, tasks):
    """The limit once a plan with this number of Tasks is accepted."""
    return row["result"]["cap"] if row["body"]["limits"]["max_runs"] else max(row["result"]["cap"], RUNS_PER_TASK * tasks)


def _task_line(row, group):
    done, result = collected(group).get(row["id"]), row["result"]
    review = result.get("auto_review") or {}
    return {"task": row["id"], "state": "COLLECTED" if done and row["state"] == "REVIEW_REQUIRED" else row["state"], "objective": row["task"]["objective"],
            "reason": None if done else held(row, group) if row["state"] == "REVIEW_REQUIRED" else result.get("reason"),
            "attempt": row["attempt"], "authors": result.get("author_providers") or [], "tests_passed": result.get("validation_passed") is True,
            "review": review.get("status"), "findings": review.get("findings") or [], "commit": done and done["commit"]}


def _plan_line(task):
    execution = task["execution"]
    return {"task": task["task_id"], "objective": task["objective"], "acceptance_criteria": task["acceptance_criteria"], "depends_on": task["depends_on"],
            "allowed_paths": task["scope"]["allowed_paths"], "context_files": task["context_files"], "checks": [check["argv"] for check in task["validation"]],
            "role": execution["routing"]["author"], "ai": [" ".join(str(step.get(key, "default")) for key in ("provider", "model", "effort")) for step in execution["ladder"]],
            "reviewers": [entry["provider"] for entry in execution.get("review_providers", [])]}


def _tip(store, row):
    try: return branch_sha(store.root, row["id"]) if row["result"]["base"] else None
    except HarnessError: return None


def _token(store, row, rows, old):
    return digest([row, [{key: r[key] for key in ("id", "state", "hash", "attempt", "control", "lease", "result")} for r in [*rows, *old]], _tip(store, row)])[:16]


def describe(store, name):
    """What a person sees of one group, with the token an answer has to name."""
    with store.tx() as c:
        row = _row(c, name); rows = members(c, row)
        old = [_member(c, task) for task in row["result"]["replaced"]]
    result, final = row["result"], row["result"]["final"]
    reason, answers, refused = standing_of(store, row, rows)
    tip = _tip(store, row)
    files = sorted({file for item in result["collected"] for file in item["files"]})
    said = {**ANSWERS, "raise_limit": f"AI 실행 횟수의 상한을 {result['cap']}회에서 {raised(row, rows)}회로 올리고 계속"}
    ended = outcome(final)
    if ended == "unresolved": said["approve"] = "전체 검토의 지적이 남은 채로 모은 변경 전체를 완료로 승인. 병합은 직접 해야 함"
    if ended == "not_reviewed": said["approve"] = "전체 검토 없이 모은 변경 전체를 완료로 승인. 병합은 직접 해야 함"
    shown = result["plan"]["tasks"] if result["plan"] and row["status"] == PLANNED else []
    level = row["body"]["assurance"]
    return {"group": name, "status": row["status"], "paused": row["control"] == "pause", "objective": row["body"]["objective"], "assurance": level, "reason": reason, "where": result.get("where") if row["status"] == STOPPED else None,
            "acceptance_criteria": row["body"]["acceptance_criteria"], "allowed_paths": row["body"]["scope"]["allowed_paths"],
            "forbidden_paths": row["body"]["scope"]["forbidden_paths"], "final_checks": [check["argv"] for check in row["body"]["validation"]],
            "plan": [_plan_line(task) for task in shown], "plan_by": result["plan"]["by"] if shown else None,
            "whole_reviewers": [entry["provider"] for entry, *_ in whole_reviewers([*shown, *(r["task"] for r in rows if r["id"] in collected(row))])] if shown else [],
            "cancels": [r["id"] for r in rows if r["id"] not in collected(row) and r["state"] != "CANCELLED"] if shown else [],
            "tasks": [_task_line(r, row) for r in rows], "replaced": [r["id"] for r in old],
            "stopped_tasks": _needs_person(store, row, rows) if row["status"] == RUNNING and not row["control"] else [],
            "runs": result["runs"], "run_limit": result["cap"], "run_limit_after": _next_cap(row, len(result["collected"]) + len(shown)) if shown else None, "replans": result["replans"], "branch": branch(name) if result["base"] else None, "base": result["base"], "commit": tip,
            "changed_files": files[:SHOWN_FILES], "changed_file_count": len(files), "changed_tests": [file for file in files if "tests" in touched(file)],
            "lost_tests": lost(store.root, result["base"], None, tip) if files and tip and row["status"] not in ENDED else None,
            "final": final and {**final, "status": ended, "checks_status": final["status"]}, "whole_review_impossible": result["too_large"] if level != "fast" else None,
            "answers": {answer: said[answer] for answer in answers}, "unavailable": refused,
            "token": _token(store, row, rows, old)}


def pending(store): return [item for name in names(store, active=True) if (item := describe(store, name))["reason"]]


def waiting(store):
    """NOTIFY-001: the decisions about whole groups; one about a single Task is told with that Task."""
    found = []
    for name in names(store, active=True):
        with store.tx() as c: row = _row(c, name); rows = members(c, row)
        reason = standing_of(store, row, rows)[0]
        if reason and reason != "group_task_stopped": found.append({"group": name, "reason": reason, "mark": [row["status"], reason, row["result"]["replans"], len(row["result"]["collected"])]})
    return found


# -- answers ---------------------------------------------------------------------

def answer(store, name, choice, token, by):
    """Apply one answer to the group shown with `token`; a group that changed since is refused."""
    from .runtime import execution_lock
    from .untouched import check_repository
    if choice == "approve": check_repository(store)
    by = person(by)
    if choice not in ANSWERS: raise HarnessError("unknown_answer")
    lock = execution_lock(store.root, "group", name) if choice in {"approve", "accept_plan"} else None
    if lock is None: return _answer(store, name, choice, token, by)
    with lock:
        if get(store, name)["result"]["moving"]:
            from .group_run import recover
            recover(store, name)  # what was shown is then out of date, and the answer is refused
        return _answer(store, name, choice, token, by)


def _answer(store, name, choice, token, by):
    item = describe(store, name)
    if not item["reason"]: raise HarnessError("no_decision_required")
    if item["token"] != token: raise HarnessError("state_changed_since_shown")
    if choice not in item["answers"]: raise HarnessError(item["unavailable"].get(choice, "answer_not_available"))
    ref = None
    try:
        with edit(store, name) as (c, row):
            rows, old, result = members(c, row), [_member(c, task) for task in row["result"]["replaced"]], row["result"]
            if _token(store, row, rows, old) != token: raise HarnessError("state_changed_since_shown")
            _event(store, c, name, "decision", {"answer": choice, "by": by, "token": token})
            if choice == "accept_plan": ref = _register(store, c, row, rows)
            elif choice == "discard": row["status"] = RUNNING; result.update(plan=None, reason=None)
            elif choice == "cancel": _cancel(store, c, row, rows)
            elif choice == "raise_limit":
                result["cap"] = raised(row, rows)
                for r in rows:
                    if r["lease"]: continue
                    if r["state"] == "BLOCKED" and r["result"].get("reason") == "group_run_limit":
                        # The try that was refused started no AI, so it is given back.
                        c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (encode({**r["result"], "extra_attempts": r["result"].get("extra_attempts", 0) + 1}), r["id"]))
                        _ready(store, c, r["id"], "group_limit_raised")
                    elif r["state"] == "REVIEW_REQUIRED" and (r["result"].get("auto_review") or {}).get("reason") == "group_run_limit" and r["id"] not in collected(row):
                        result["recheck"].append(r["id"])  # only its review is missing; a worker does it
                if result["final"] and result["final"]["status"] == "passed": result["final"] = None
            elif choice == "replan": _count_replan(row); row["status"] = SPLITTING; result.update(plan=None, reason=None)
            elif choice == "retry":
                if row["status"] == STOPPED: row["status"] = SPLITTING; result["reason"] = None
                else: result["final"] = None
            elif choice == "approve": _approve(store, c, row, rows, by)
    except BaseException:
        if ref: git(store.root, "update-ref", "-d", "refs/heads/" + branch(name), ref)  # nothing was registered
        raise
    return get(store, name)


def _ready(store, c, task, reason):
    c.execute("UPDATE managed_tasks SET state='READY',lease=NULL,pid=NULL,control=NULL WHERE id=?", (task,))
    store.event(c, task, "READY", {"reason": reason})


def _register(store, c, row, rows):
    """Every Task of the shown plan, or none. Returns the commit of a branch it created."""
    from .managed import PRIORITIES
    from .planning import build_plan
    result, name = row["result"], row["id"]
    if result["moving"]: raise HarnessError("group_branch_moved")
    tasks = result["plan"]["tasks"]
    known = [json.loads(r[0]) for r in c.execute("SELECT body FROM managed_tasks")]
    if {task["task_id"].lower() for task in known} & {task["task_id"].lower() for task in tasks}: raise HarnessError("task_id_conflict")
    try: build_plan(known + tasks)
    except ValueError as exc: raise HarnessError("invalid_dependency_graph_" + str(exc)) from None
    done = collected(row)
    for r in rows:
        if r["id"] not in done: _cancel_task(store, c, r); result["replaced"].append(r["id"])
    for task in tasks:
        c.execute("INSERT INTO managed_tasks(id,body,hash,state,priority) VALUES(?,?,?,'READY',?)", (task["task_id"], encode(task), digest(task), PRIORITIES[task["priority"]]))
        store.event(c, task["task_id"], "CREATED", {"spec_hash": digest(task), "group": name}); store.event(c, task["task_id"], "READY")
    result["members"] = [*done, *(task["task_id"] for task in tasks)]
    first = result["base"] is None
    result["cap"] = _next_cap(row, len(result["members"]))
    result.update(plan=None, reason=None, final=None, stops={}, fixes={}, accepted={}, recheck=[], trouble=None)
    row["status"] = RUNNING
    _event(store, c, name, "REGISTERED", {"tasks": result["members"]})
    if not first: return None
    head = git(store.root, "rev-parse", "HEAD").strip()
    taken = [ref for ref in git(store.root, "for-each-ref", "--format=%(refname:short)", "refs/heads/codex").split() if ref.lower() == branch(name).lower()]
    if taken: raise HarnessError("group_branch_exists")
    result["base"] = head
    git(store.root, "update-ref", "refs/heads/" + branch(name), head, "0" * len(head))
    return head


def _cancel_task(store, c, r):
    from .managed import TERMINAL
    if r["state"] in TERMINAL: return
    if r["lease"]: c.execute("UPDATE managed_tasks SET control='cancel' WHERE id=?", (r["id"],))
    else:
        c.execute("UPDATE managed_tasks SET state='CANCELLED',control='cancel' WHERE id=?", (r["id"],))
    store.event(c, r["id"], "control_requested", {"action": "cancel", "by": "group"})


def _cancel(store, c, row, rows):
    for r in rows: _cancel_task(store, c, r)
    row["status"], row["control"] = CANCELLED, None
    _event(store, c, row["id"], "CANCELLED")


def _approve(store, c, row, rows, by):
    """Every Task that was not cancelled is completed, or none of them."""
    result, done = row["result"], collected(row)
    final, tip = result["final"], branch_sha(store.root, row["id"])
    if not final or final["status"] != "passed" or final["sha"] != tip: raise HarnessError("group_checks_required")
    for r in _live(row, rows):
        item = done.get(r["id"])
        if not item or r["state"] != "REVIEW_REQUIRED" or r["lease"] or r["control"]: raise HarnessError("group_task_not_collected")
        commit = {"direct_approval": True, "commit_status": "committed" if item["commit"] else "no_changes", "commit_error": None,
                  "commit_sha": item["commit"], "branch": branch(row["id"])}
        c.execute("UPDATE managed_tasks SET state='COMPLETED',result=? WHERE id=?", (encode({**r["result"], **commit}), r["id"]))
        store.event(c, r["id"], "auto_commit", commit)
        store.event(c, r["id"], "COMPLETED", {"reviewer": by, "group": row["id"], "result_hash": digest(r["result"]), "proof": digest([row["id"], tip, final])})
    row["status"] = COMPLETED
    _event(store, c, row["id"], "COMPLETED", {"reviewer": by, "commit": tip})


def dead(c, row):
    """The Tasks that were asked to stop and whose process ended without saying so, for example when the PC was switched off."""
    found = [_member(c, task) for task in [*row["result"]["members"], *row["result"]["replaced"]]]
    return [r for r in found if r["lease"] and r["control"] in {"cancel", "pause"} and not process_alive(r["pid"])]


def settle_dead(store, c, row):
    for r in dead(c, row):
        state = "CANCELLED" if r["control"] == "cancel" else "PAUSED"
        c.execute("UPDATE managed_tasks SET state=?,lease=NULL,pid=NULL,elapsed=? WHERE id=?", (state, r["elapsed"] + max(0, time.time() - r["started"]), r["id"]))
        store.event(c, r["id"], state, {"reason": "dead_worker"})


# -- pause, resume, cancel by command ----------------------------------------------

def control(store, name, action):
    """pause: nothing new starts and the running Tasks stop. resume: exactly those go on. Finished Tasks are not touched."""
    with edit(store, name) as (c, row):
        if row["status"] in ENDED: raise HarnessError("group_ended")
        rows = members(c, row)
        if action == "cancel": _cancel(store, c, row, rows)
        elif action == "pause":
            if row["control"]: return row
            row["control"] = "pause"
            stopping = [r["id"] for r in rows if r["lease"] and not r["control"]]
            for task in stopping:
                c.execute("UPDATE managed_tasks SET control='pause' WHERE id=?", (task,))
                store.event(c, task, "control_requested", {"action": "pause", "by": "group"})
            row["result"]["paused"] = stopping
        elif action == "resume":
            if row["control"] != "pause": raise HarnessError("group_not_paused")
            settle_dead(store, c, row); rows = members(c, row)
            if any(r["lease"] and r["control"] == "pause" and r["id"] in row["result"]["paused"] for r in rows): raise HarnessError("group_still_stopping")
            for r in rows:
                # One that asked a question meanwhile waits for the answer, and one whose checks are repeated needs no author.
                if r["id"] in row["result"]["paused"] and r["state"] == "PAUSED" and not open_question(r["result"]) and r["id"] not in row["result"]["recheck"]: _ready(store, c, r["id"], "group_resumed")
                elif r["id"] in row["result"]["paused"] and r["id"] in row["result"]["recheck"] and r["control"] == "pause": c.execute("UPDATE managed_tasks SET control=NULL WHERE id=?", (r["id"],))
            row["control"], row["result"]["paused"] = None, []
        else: raise HarnessError("invalid_control")
        _event(store, c, name, action)
    return get(store, name)

