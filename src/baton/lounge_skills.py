"""SKILL-GUARD-001 REQ-04: the lounge's page about skills. It shows what `skills` found and passes on a person's answer."""
from __future__ import annotations

import threading
from pathlib import Path

from . import skills
from .contracts import HarnessError
from .lounge_setup import SetupError
from .managed import TERMINAL


def _refused(error: HarnessError) -> SetupError:
    return SetupError(str(error), 409, where=list(getattr(error, "where", None) or []))


def _text(body, *names):
    values = [body.get(name) or None for name in names]
    if set(body) - set(names) or any(value is not None and not isinstance(value, str) for value in values): raise SetupError("bad_request", 400)
    return values


def _strings(value): return isinstance(value, list) and all(isinstance(item, str) for item in value)


class SkillDesk:
    def __init__(self, work):
        self.work, self._lock = work, threading.Lock()

    def folders(self, root: Path) -> list[Path]:
        """The project and the workspaces of its unfinished Tasks, where an AI works too."""
        try:
            store = self.work.store(root)
            rows = [store.get(item["id"]) for item in store.tasks()] if store else []
        except HarnessError as error: raise _refused(error) from None
        trees = []
        for row in rows:
            if row["state"] in TERMINAL: continue
            trees += [row["worktree"], *((row["result"].get(key) or {}).get("workspace_id") for key in ("runtime", "review_runtime"))]  # Orca's workspace comes before the Task gets it
        found = [Path(str(tree).split("::", 1)[-1]) for tree in trees if tree]
        return list(dict.fromkeys([root, *(tree for tree in found if tree.is_absolute() and tree.is_dir())]))

    def _by(self):
        name = self.work.registry.answer_name()
        if name is None: raise SetupError("answer_name_required", 409)
        return name

    def view(self, project_id) -> dict:
        _, root = self.work.project(project_id)
        try:
            rows = skills.listing(*self.folders(root))
            return {"waiting": skills.waiting(root), "skills": rows, "by": self.work.registry.answer_name()}
        except HarnessError as error: raise _refused(error) from None

    def fetch(self, project_id, body: dict) -> dict:
        source, folder, path, commit = _text(body, "source", "folder", "path", "commit")
        _, root = self.work.project(project_id)
        try: return skills.fetch(root, source, folder=folder, path=path, commit=commit)
        except HarnessError as error: raise _refused(error) from None

    def answer(self, project_id, body: dict) -> dict:
        """Approve what was shown, or throw it away."""
        if body.get("answer") not in ("approve", "discard") or not isinstance(body.get("id"), str): raise SetupError("bad_request", 400)
        _, root = self.work.project(project_id)
        try:
            with self._lock:
                if skills._waiting(body["id"])["root"] != str(root): raise HarnessError("skill_unknown")
                if body["answer"] == "discard": return skills.discard(body["id"])
                if not isinstance(body.get("token"), str) or not _strings(body.get("hosts")) or not _strings(body.get("exceptions")): raise SetupError("bad_request", 400)
                return skills.approve(body["id"], body["token"], body["hosts"], self._by(), body["exceptions"])
        except HarnessError as error: raise _refused(error) from None

    def register(self, project_id, body: dict) -> dict:
        """Approve skills that are already there: {"skills": {id: shown token}, "rules": the kinds of finding accepted for all of them}."""
        chosen, rules = body.get("skills"), body.get("rules")
        if not isinstance(chosen, dict) or not chosen or not all(isinstance(token, str) for token in chosen.values()) or not _strings(rules): raise SetupError("bad_request", 400)
        _, root = self.work.project(project_id)
        by = self._by()
        try:
            with self._lock:
                folders = self.folders(root)
                rows = {row["id"]: row for row in skills.listing(*folders) if row["id"]}
                if set(chosen) - set(rows): raise HarnessError("skill_changed_since_shown")
                return skills.register(folders, [{"id": key, "token": token, "exceptions": [item["id"] for item in rows[key]["findings"] if item["refused"] and item["rule"] in rules]}
                                                 for key, token in chosen.items()], by)
        except HarnessError as error: raise _refused(error) from None
