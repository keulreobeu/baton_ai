"""What the home page shows at a glance: the latest notices and what is due (LOUNGE-WORK-001 AC-02).

Everything is read from records BATON already keeps. Nothing is created, answered or started here.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timedelta
import json
import sqlite3
from pathlib import Path

from . import notify
from .quota_window import QuotaWindow

NOTICES = 12
# States worth telling. The steps of a run that goes well are not notices.
TASK_KINDS = ("REVIEW_REQUIRED", "WAITING_FOR_APPROVAL", "WAITING_FOR_PROVIDER", "QUOTA_EXHAUSTED", "PAUSED", "FAILED", "BLOCKED",
              "INTERRUPTED", "COMPLETED", "CANCELLED")
TRIAL_KINDS = ("paused", "waiting", "closed")


def notices(store) -> list[dict]:
    """The open decisions of one project first, then the last things that happened, each with its time."""
    waiting = {key: item["reason"] for key, item in notify.waiting(store).items()}
    with closing(sqlite3.connect(f"{store.path.as_uri()}?mode=ro", uri=True, timeout=2)) as c:
        rows = _events(c, "managed_events", "task_id", TASK_KINDS)
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='rd_events'").fetchone():
            rows += [("EXPERIMENT:" + name, *rest) for name, *rest in _events(c, "rd_events", "experiment_id", TRIAL_KINDS)]
        found = []
        for key, reason in waiting.items():
            kind, name = key.split(":", 1)
            table, column = ("rd_events", "experiment_id") if kind == "experiment" else ("managed_events", "task_id")
            at = c.execute(f"SELECT at FROM {table} WHERE {column}=? ORDER BY id DESC LIMIT 1", ("GROUP:" * (kind == "group") + name,)).fetchone()
            found.append({"kind": kind, "name": name, "state": None, "reason": reason, "at": at and at[0], "open": True})
    told = set(waiting)
    for subject, state, body, at in sorted(rows, key=lambda row: -row[3]):
        prefix, _, rest = subject.partition(":")
        kind, name = (prefix.lower(), rest) if prefix in ("GROUP", "EXPERIMENT") else ("task", subject)
        if f"{kind}:{name}" in told:  # its newest event is the open decision above
            told.discard(f"{kind}:{name}")
            continue
        found.append({"kind": kind, "name": name, "state": state, "reason": json.loads(body).get("reason"), "at": at, "open": False})
    return sorted(found, key=_order)[:NOTICES]


def _order(item):
    return not item["open"], -(item["at"] or 0)


def _events(c, table, column, kinds):
    marks = ",".join("?" * len(kinds))
    return c.execute(f"SELECT {column},kind,body,at FROM {table} WHERE kind IN ({marks}) ORDER BY id DESC LIMIT ?",
                     (*kinds, NOTICES * 2)).fetchall()


def latest(rows) -> list[dict]:
    """The notices of all projects as one list."""
    return sorted((item for row in rows for item in row), key=_order)[:NOTICES]


def waits(tasks, trials) -> list[dict]:
    """What starts again by itself when a subscription limit is over."""
    found = [(row["id"], row["result"].get("quota_wait")) for row in tasks]
    found += [(row["id"], row["result"].get("quota_wait")) for row in trials if row["status"] == "waiting"]
    return [{"kind": "resume", "name": name, "at": wait["resume_at"]} for name, wait in found
            if isinstance(wait, dict) and wait.get("status") == "waiting" and wait.get("resume_at")]


def quota(home: Path, window=None) -> dict:
    """The daily quota-window times. Whether Windows has them registered is not known here."""
    if window is None and not (home / "quota_window.sqlite3").is_file():
        return {"state": "off", "items": []}  # never used: looking does not create its record
    try:
        window = window or QuotaWindow(home)
        status, now = window.status(), window.clock()
    except Exception:
        return {"state": "unreadable", "items": []}
    items = {}
    if status["config"]["enabled"]:
        for row in status["trigger_status"]:
            at = datetime.fromisoformat(row["scheduled_at"])
            item = items.setdefault(row["trigger"], {"kind": "quota", "at": (at if at > now else at + timedelta(days=1)).timestamp(),
                                                     "providers": [], "today": {}})
            item["providers"].append(row["provider"])
            if at <= now:
                item["today"][row["provider"]] = row["state"]
    resets = [{"kind": "reset", "provider": row["provider"], "at": at.timestamp()} for row in status["windows"]
              if row["expected_reset_at"] and (at := datetime.fromisoformat(row["expected_reset_at"])) > now]
    state = "off" if not status["config"]["enabled"] else "trial" if status["config"]["dry_run"] else "on"
    return {"state": state, "items": [*items.values(), *resets]}
