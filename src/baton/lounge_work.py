"""LOUNGE-WORK-001: every project's open decisions in one place, answered through the inbox.

The lounge owns no Task and no AI process. It reads the records that `baton` keeps in each
project, answers only through `inbox.respond`, and opens programs only in windows of their own.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from . import dashboard, group, inbox, lounge_home, rd, skills
from .contracts import HarnessError, identifier
from .isolation import process_alive
from .lounge_folder import pick_folder
from .lounge_keys import KeyPage
from .lounge_projects import ACTIVE, ARCHIVED, ProjectError
from .lounge_setup import SetupError, _safe_code, child_python
from .managed import ManagedStore
from .runtime import lock_held

STATE_DIR = ".local_runtime/harness-managed"
_CLI = "import sys; sys.path.insert(0, sys.argv.pop(1)); from baton.__main__ import main; sys.exit(main())"


def baton_command(*args) -> list[str]:
    """This BATON's own command, whatever the working folder holds."""
    return [child_python(), "-X", "utf8", "-P", "-c", _CLI, str(Path(__file__).resolve().parents[1]), *args]


def open_console(argv, cwd, env_remove=()) -> None:
    """Start ``argv`` in a new console window that outlives the lounge."""
    if os.name != "nt":
        raise SetupError("console_unsupported", 501)
    env = {key: value for key, value in os.environ.items() if key not in set(env_remove)}
    command = [child_python(), "-X", "utf8", "-P", str(Path(__file__).with_name("lounge_console.py")), *argv]
    window = subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(command, cwd=cwd, env=env, creationflags=window | 0x01000000)  # + BREAKAWAY_FROM_JOB
    except OSError:
        try:
            subprocess.Popen(command, cwd=cwd, env=env, creationflags=window)
        except OSError:
            raise SetupError("console_failed", 500) from None


def refused(error: HarnessError) -> SetupError:
    return SetupError(_safe_code(str(error), "record_unavailable"), 409)


def is_running(row) -> bool:
    """As the dashboard says it: the lease of a delegated Orca Task has no local process."""
    delegated = row.get("task", {}).get("execution", {}).get("runtime") == "orca"
    return bool(row["lease"]) and (delegated or process_alive(row["pid"]))


class LoungeWork:
    def __init__(self, registry, *, console=open_console, picker=pick_folder, keys=None):
        self.registry, self.console, self.picker = registry, console, picker
        self.keys = keys or KeyPage()

    # --- records ----------------------------------------------------------------------
    def store(self, root: Path) -> ManagedStore | None:
        """The project's record, or None without one. Looking never creates it."""
        directory = (root / STATE_DIR).resolve()
        if not directory.is_relative_to(root / ".local_runtime"):
            raise HarnessError("state_directory_must_be_local_runtime")
        return ManagedStore(directory, root) if (directory / "state.sqlite3").is_file() else None

    def project(self, project_id) -> tuple[dict, Path]:
        project = self.registry.ensure_active(project_id)
        return project, Path(project["path"]).resolve()

    def task(self, root: Path, name: str) -> tuple[dict, dict | None]:
        """One Task's record, and its inbox item while it waits for a person."""
        try:
            store = self.store(root)
            if store is None:
                raise HarnessError("unknown_task")
            return store.get(name), next((item for item in inbox.pending(store) if item["task"] == name), None)
        except HarnessError as error:
            raise refused(error) from None

    # --- AC-02 --------------------------------------------------------------------------
    def _summary(self, project: dict) -> dict:
        row = {**project, "record": "inactive", "decisions": None, "running": None, "queued": None, "worker": None}
        if project["state"] != ACTIVE:
            return row
        try:
            root = Path(project["path"]).resolve()
            store = self.store(root)
            if store is None:
                return {**row, "record": "none", "decisions": skills.count(root) or None}
            tasks = store.tasks()
            experiments = rd.Experiments(store)
            trials = [experiments.get(name) for name in experiments.names()]
            rows = [store.get(item["id"]) for item in tasks]
            return {**row, "record": "ok", "notices": lounge_home.notices(store), "waits": lounge_home.waits(rows, trials),
                    "decisions": len(inbox.waiting(store)) + len(rd.pending(experiments)) + len(group.pending(store)) + skills.count(root),
                    "running": sum(is_running(row) for row in rows + trials),
                    "queued": sum(item["state"] == "READY" for item in tasks),
                    "worker": lock_held(root, "worker", "parallel")}
        except Exception:  # one unreadable project must not hide the others
            return {**row, "record": "unreadable"}

    def overview(self) -> dict:
        rows = [self._summary(project) for project in self.registry.list() if project["state"] != ARCHIVED]
        rows.sort(key=lambda row: -(row["decisions"] or 0))  # stable: the rest keeps its order
        named = [({"project_id": row["project_id"], "project": row["name"]}, row.pop("notices", []), row.pop("waits", [])) for row in rows]
        quota = lounge_home.quota(self.registry.path.parent.parent)
        due = [{**name, **item} for name, _, waits in named for item in waits] + quota["items"]
        return {"projects": rows, "by": self.registry.answer_name(), "quota": quota["state"], "schedule": sorted(due, key=lambda item: item["at"]),
                "notices": lounge_home.latest([{**name, **item} for item in notices] for name, notices, _ in named)}

    # --- AC-03 --------------------------------------------------------------------------
    def report(self, project_id) -> dict:
        project, root = self.project(project_id)
        by = self.registry.answer_name()
        try:
            store = self.store(root)
            if store is None:
                return {"project": project, "record": "none", "by": by, "skills": skills.count(root)}
            return {"project": project, "record": "ok", "skills": skills.count(root), "worker": lock_held(root, "worker", "parallel"),
                    **dashboard.state(store, rd.Experiments(store), by)}
        except HarnessError as error:
            raise refused(error) from None

    def set_name(self, body: dict) -> dict:
        try:
            name = identifier(body.get("name"))
        except HarnessError:
            raise SetupError("answer_name_invalid", 400) from None
        self.registry.set_answer_name(name)
        return {"by": name}

    def answer(self, project_id, body: dict) -> dict:
        """One answer to the state that was shown, by the same function as `baton inbox`."""
        subject = {key: body[key] for key in ("task", "experiment", "group") if key in body}
        given = {**subject, **{key: body[key] for key in ("answer", "token", "text") if key in body}}
        if (len(subject) != 1 or set(body) != set(given) or not {"answer", "token"} <= set(given)
                or any(not isinstance(value, str) or not value for value in given.values())):
            raise SetupError("bad_request", 400)
        by = self.registry.answer_name()
        if by is None:
            raise SetupError("answer_name_required", 409)
        _, root = self.project(project_id)
        try:
            store = self.store(root)
            if store is None:
                raise HarnessError("unknown_task")
            return inbox.respond(store, rd.Experiments(store), choice=given["answer"], token=given["token"], by=by,
                                 text=given.get("text"), **subject)
        except HarnessError as error:
            raise refused(error) from None

    # --- AC-01 --------------------------------------------------------------------------
    def choose_folder(self, stopping=lambda: False) -> dict:
        """The folder the user picked in the Windows window; nothing is registered by it."""
        folder = self.registry.lounge_settings()["default_folder"]
        start = folder if folder and os.path.isdir(folder) else str(Path.home())
        return {"path": self.picker(start, stopping)}

    def open_keys(self, lounge: str) -> dict:
        """The key page is a program of its own; the lounge never reads a key."""
        return {"url": self.keys.open(lounge)}
