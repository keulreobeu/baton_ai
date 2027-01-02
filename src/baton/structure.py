"""STRUCTURE-001: how work is split for the subscriptions of this project.

The plans in the local support list decide the recommendation; the person's choice is one line in the
routing table. Nothing here asks an AI, reads what is left of a limit or writes a file.
"""
from __future__ import annotations

from datetime import date

from .contracts import HarnessError

BASIC = {"codex": {"plus"}, "claude": {"pro"}, "antigravity": {"pro"}}
HIGHER = {"codex": {"pro"}, "claude": {"max", "ultra"}, "antigravity": {"ultra"}}
SHAPES = {
    "solo": {"label": "솔로", "workers": 1, "planner": "conversation", "review": "tests_and_person"},
    "combo": {"label": "콤보", "workers": 2, "planner": "conversation", "review": "another_ai_for_important_changes"},
    "power": {"label": "파워", "workers": 4, "planner": "lead_ai", "review": "another_ai"},
}


def chosen(root):
    """The structure that the person wrote in the routing table, or None."""
    from .routing import _profile
    return _profile(root)[3]["structure"]


def usable(hosts, today):
    """({AI: plan} that count, {AI: why not}) of the confirmed subscriptions."""
    from .routing import _host_reason
    found, left_out = {}, {}
    for name, host in sorted(hosts.items()):
        reason = _host_reason(name, "", "normal", host, today)
        if not reason and host["plan"] not in BASIC[name] | HIGHER[name]: reason = "plan_too_small"
        if reason: left_out[name] = reason
        else: found[name] = host["plan"]
    return found, left_out


def recommend(plans):
    if any(plan in HIGHER[name] for name, plan in plans.items()): return "power"
    return "combo" if len(plans) > 1 else "solo" if plans else None


def overview(root):
    from .routing import _support, profile_path
    picked, problem = chosen(root), None
    try: hosts = _support(root)[0]
    except HarnessError as exc:
        if str(exc) != "routing_support_missing": raise
        hosts, problem = {}, str(exc)
    plans, left_out = usable(hosts, date.today())
    advised = recommend(plans)
    name = picked or advised
    own, source = root / "baton-routing.md", profile_path(root)
    return {"chosen": picked, "recommended": advised, "subscriptions": plans, "not_counted": left_out,
            "problem": problem or (None if advised else "no_usable_subscription"),
            "structure": name and {"name": name, **SHAPES[name]},
            # A cross review needs an AI of another company than the author.
            "cross_review_possible": len(plans) > 1,
            # Without a table of its own the project still reads the one that comes with BATON, which nobody should edit.
            "table": str(own), "copy_from": None if source == own else str(source),
            "line": None if picked or not advised else f'structure = "{advised}"'}


def check_lead(root, max_runs, agreed):
    """A lead AI costs many runs, so a smaller structure asks the person once more before one starts."""
    picked = chosen(root)
    if picked in {None, "power"} or agreed: return
    error = HarnessError("group_lead_needs_agreement")
    error.where = {"structure": picked, "max_ai_runs": max_runs, "agree_with": "--use-lead"}
    raise error
