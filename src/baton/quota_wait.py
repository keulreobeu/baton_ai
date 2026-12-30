"""LIMIT-001: wait for a used-up subscription window, then continue the same Task.

BATON never asks a CLI for the remaining quota. The time comes from the error the CLI reported
itself, or is five hours after the stop. A running worker resumes the Task; nothing here starts
a process, registers a schedule or wakes the PC.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import time

from .contracts import HarnessError, digest, encode
from .isolation import git, snapshot
from .ladder import attempt_limit

MAX_WAITS = 3
MAX_SPAN_SECONDS = 24 * 3600  # from the first stop of the Task
DEFAULT_SECONDS = 5 * 3600
PASSED_SECONDS = 15 * 60  # the shortest wait, also when the stated time is already over
GRACE_SECONDS = 60
_QUOTA = {"quota", "quota_exhausted"}
_MONTHS = {name: number for number, name in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
# "Resets in 157h40m21s", "try again in 2 days 3 hours 5 minutes"
_UNIT = r"(\d{1,4})\s*(d|h|m|s)(?:ays?|rs?|ours?|ins?|inutes?|ecs?|econds?)?(?![a-z])"
_SPAN = re.compile(r"\b(?:resets?|try again) in ((?:" + _UNIT.replace("(\\d", "(?:\\d").replace("(d|", "(?:d|") + r"[\s,]*){1,4})")
# "resets 3pm (Asia/Seoul)", "resets Oct 6, 1pm", "try again at 3:45 PM", "try again at Oct 10th, 2025 3:00 PM"
_CLOCK = re.compile(r"\b(?:resets?(?: at)?|try again at) (?:([a-z]{3})[a-z]* (\d{1,2})(?:st|nd|rd|th)?,?(?: (\d{4}),?)?(?: at)? )?"
                    r"(\d{1,2})(?::(\d{2}))? ?([ap]m)\b(?: \(([a-z_/+0-9-]+)\)| (?!or\b|and\b)([a-z]+)\b)?")
_UTC = {"utc", "gmt", "etc/utc"}


def now():
    return time.time()


def _clock(match, current):
    month, day, year, hour, minute, half, zone, bare = match.groups()
    hour, minute = int(hour), int(minute or 0)
    if not 1 <= hour <= 12 or minute > 59 or month and month not in _MONTHS:
        return None
    if bare and bare not in _UTC:
        return None  # it may name a zone, and then this is not the local time
    # The CLI prints the user's local time. Only UTC is told apart; other zone names need tzdata.
    today = datetime.fromtimestamp(current, timezone.utc if (bare or zone) in _UTC else None)
    clock = {"hour": hour % 12 + (12 if half == "pm" else 0), "minute": minute, "second": 0, "microsecond": 0}
    try:
        if not month:
            # A time that has only just passed is this reset, not tomorrow's; also just after midnight.
            return next(moment for moment in ((today + timedelta(days=day)).replace(**clock).timestamp() for day in (-1, 0, 1, 2))
                        if moment > current - PASSED_SECONDS)
        years = [int(year)] if year else [today.year, today.year + 1]
        for value in years:
            moment = today.replace(year=value, month=_MONTHS[month], day=int(day), **clock).timestamp()
            if moment > current - PASSED_SECONDS: return moment
    except (ValueError, OverflowError, OSError):
        pass
    return None


def parse_reset(text, current=None):
    """The latest reset time stated in a limit error as a timestamp, or None when none can be read."""
    current = now() if current is None else current
    text = re.sub(r"\s+", " ", str(text)).lower()
    found = []
    for match in _SPAN.finditer(text):
        seconds = sum(int(number) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[unit] for number, unit in re.findall(_UNIT, match[1]))
        found.append(current + seconds)
    found += [value for value in (_clock(match, current) for match in _CLOCK.finditer(text)) if value is not None]
    return max(found) if found else None


def plan(task, previous, history, position, files, blocked, *, attempt, elapsed, limit=None, names=None, first=None):
    """The `quota_wait` record of a stopped provider chain: `waiting`, or `ended` with its reason.

    `history` holds one entry per provider that was left, with the time of its stop. For a step list
    (SELECT-001) `names` are the AIs from the confirmed step on and `first` is that step.
    """
    current = now()
    previous = previous if isinstance(previous, dict) else {}
    execution = task["execution"]
    record = {"count": previous.get("count", 0), "first_stopped_at": previous.get("first_stopped_at", current),
              "stopped_at": current}
    ended = lambda reason: {**record, "status": "ended", "reason": reason}
    if blocked != "provider_chain_exhausted":
        return ended(blocked)
    latest = {entry["provider"]: entry for entry in history}
    listed = names if names is not None else [entry["provider"] for entry in execution["providers"]]
    if any(latest.get(name, {}).get("outcome") not in _QUOTA for name in listed):
        return ended("not_only_quota")
    if attempt >= (limit or execution["max_attempts"]) or elapsed >= execution["total_timeout_seconds"]:
        return ended("execution_budget_exhausted")
    if record["count"] >= MAX_WAITS:
        return ended("quota_wait_limit")
    # Unfinished files may continue with another provider only when the Task allows it.
    if names is None:
        first = position if files and not execution["continue_partial"] else 0
        listed = listed[first:]
    times = []
    for name in listed:
        entry = latest[name]
        reported, at = entry.get("reset_at"), entry.get("at", current)
        if reported and reported > at:
            # A subscription window does not open again within minutes.
            times.append((max(reported + GRACE_SECONDS, at + PASSED_SECONDS), "reported"))
        elif reported and previous.get("basis") != "passed":
            times.append((at + PASSED_SECONDS, "passed"))  # once: the next wait must not burn another try in minutes
        else:
            times.append((at + DEFAULT_SECONDS, "default"))
    resume_at, basis = min(times)
    resume_at = max(resume_at, current + GRACE_SECONDS)
    if resume_at > record["first_stopped_at"] + MAX_SPAN_SECONDS:
        return ended("quota_reset_after_limit")
    return {**record, "status": "waiting", "reason": None, "count": record["count"] + 1, "resume_at": resume_at,
            "basis": basis, "provider_index": first, "files_hash": digest(files)}


def close(record, reason):
    return {**record, "status": "ended", "reason": reason}


def expired(record):
    return now() > record["first_stopped_at"] + MAX_SPAN_SECONDS


def _broken(store, row, record):
    """Why a due Task must go to a person instead, or None."""
    execution = row["task"]["execution"]
    if expired(record):
        return "quota_wait_expired"
    if row["attempt"] >= attempt_limit(execution, row["result"]) or row["elapsed"] >= execution["total_timeout_seconds"]:
        return "execution_budget_exhausted"
    try:
        tree = Path(row["worktree"])
        same = (digest(snapshot(tree)) == record["files_hash"]
                and git(tree, "rev-parse", "HEAD").strip() == row["result"].get("base_commit"))
    except (HarnessError, OSError, TypeError):
        same = False
    return None if same else "quota_wait_workspace_changed"


def _settle(store, task, record, reason, state="WAITING_FOR_PROVIDER"):
    """Move a Task that nobody touched since `record` was read. False when someone was faster."""
    with store.tx() as c:
        r = store.row(c, task); values = json.loads(r["result"])
        if (r["state"] not in {"WAITING_FOR_PROVIDER", "READY"} or r["lease"] or r["control"]
                or values.get("quota_wait") != record):
            return False
        values["quota_wait"] = close(record, reason) if reason else {**record, "status": "resuming"}
        if reason: values["reason"] = reason
        c.execute("UPDATE managed_tasks SET state=?,result=? WHERE id=?", (state, encode(values), task))
        store.event(c, task, state, {"reason": reason or "quota_wait_over"})
    store.observe_idle_state(task)
    return True


def resume_due(store):
    """Queue every waiting Task whose time has come. Returns the queued ids."""
    queued = []
    for item in store.tasks("WAITING_FOR_PROVIDER"):
        row = store.get(item["id"]); record = row["result"].get("quota_wait")
        if not isinstance(record, dict) or record.get("status") != "waiting" or now() < record["resume_at"]: continue
        reason = _broken(store, row, record)
        if _settle(store, item["id"], record, reason, "WAITING_FOR_PROVIDER" if reason else "READY") and not reason:
            queued.append(item["id"])
    return queued


def postponed(store, task):
    """PARALLEL-001 AC-06: whether a worker leaves this Task queued, because other Tasks met the limit of every AI it could use.

    Only a limit that came with its reset time counts, and no quota is asked for. It is no try.
    """
    row = store.get(task); execution, result = row["task"]["execution"], row["result"]
    if row["state"] != "READY" or execution.get("wait_for_quota") is not True: return False
    record = result.get("postponed") or {}
    if record.get("person"): return False  # one was asked already and wants it started
    steps = execution["ladder"][result.get("ladder_index", 0):] if execution.get("ladder") else execution["providers"]
    current, latest = now(), {}
    with store.tx() as c:
        for stored, in c.execute("SELECT result FROM managed_tasks WHERE id<>?", (task,)):
            for entry in json.loads(stored).get("provider_attempts") or []:
                if entry.get("outcome") in _QUOTA and entry.get("at", 0) >= latest.get(entry["provider"], {}).get("at", 0): latest[entry["provider"]] = entry
    resets = [(latest.get(step["provider"]) or {}).get("reset_at") or 0 for step in steps]
    if min(resets) <= current: return False
    try:
        if not store.startable(task): return False  # it waits for something else first
    except HarnessError: return False  # the start itself says what is wrong
    until, since = min(resets) + GRACE_SECONDS, record.get("since", current)
    late = until > since + MAX_SPAN_SECONDS
    if not late and record.get("until") == until: return True
    with store.tx() as c:
        r = store.row(c, task)
        if r["state"] != "READY" or r["lease"] or json.loads(r["result"]) != result: return True
        values = {**result, "postponed": {"since": since, "until": until, **({"person": True} if late else {})}, **({"reason": "quota_reset_after_limit"} if late else {})}
        c.execute("UPDATE managed_tasks SET state=?,result=? WHERE id=?", ("WAITING_FOR_PROVIDER" if late else "READY", encode(values), task))
        store.event(c, task, "WAITING_FOR_PROVIDER" if late else "postponed", {"until": until, **({"reason": "quota_reset_after_limit"} if late else {})})
    return True


def still_valid(store, task):
    """Check a queued resume again before it is claimed: a refused one must not use up an attempt."""
    row = store.get(task); record = row["result"].get("quota_wait")
    if row["state"] != "READY" or not isinstance(record, dict) or record.get("status") != "resuming": return True
    reason = _broken(store, row, record)
    if reason: _settle(store, task, record, reason)
    return not reason
