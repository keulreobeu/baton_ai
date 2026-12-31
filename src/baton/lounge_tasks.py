"""LOUNGE-WORK-001 REQ-02: put one Task in the queue, and open the worker that runs the queue.

The approval in the lounge is the registration: whichever worker claims the Task runs the same
one. The lounge starts no AI process and never ends the worker.
"""
from __future__ import annotations

import hashlib
import secrets
import shlex
import threading
import time
from pathlib import Path

from .adapter_settings import disabled_ais
from .assurance import LEVELS
from .contracts import HarnessError
from .lounge_projects import is_link
from .lounge_setup import SetupError, _canonical, _target
from .lounge_work import STATE_DIR, baton_command, refused
from .managed import ManagedStore, validate
from .parallel import MAX_PARALLEL
from .providers import listed
from .routing import _floating_model, _support, resolve_local, show
from .runtime import lock_held

PROMPTS = ".baton/prompts"
PROMPT_LIMIT, PROMPT_BYTES = 100, 32 * 1024
FIELDS = {"prompt", "goal", "paths", "checks", "criterion", "ai", "reviewer", "role", "assurance", "task_id"}
STARTING_SECONDS = 20  # until a window that was just opened takes the worker's lock
CRITERION = "맡긴 목표를 이루고 적은 검사를 모두 통과한다"


def prompts(root: Path) -> list[str]:
    """The Markdown files directly in the project's prompt folder; links are not followed."""
    folder = root / PROMPTS
    if any(is_link(str(part)) for part in (folder.parent, folder)) or not folder.is_dir():
        return []
    return sorted(p.name for p in folder.iterdir() if p.suffix.lower() == ".md" and p.is_file() and not is_link(str(p)))[:PROMPT_LIMIT]


def read_prompt(root: Path, name: str) -> tuple[str, str]:
    if name not in prompts(root):
        raise SetupError("prompt_not_found", 404)
    try:
        with (root / PROMPTS / name).open("rb") as stream:
            raw = stream.read(PROMPT_BYTES + 1)
        if len(raw) > PROMPT_BYTES:
            raise SetupError("prompt_too_large", 400)
        text = raw.decode("utf-8-sig").replace("\r\n", "\n").strip()
    except (OSError, UnicodeDecodeError):
        raise SetupError("prompt_unreadable", 400) from None
    return text, hashlib.sha256(raw).hexdigest()


def _lines(value) -> list[str]:
    return [line.strip() for line in value.splitlines() if line.strip()]


class TaskDesk:
    def __init__(self, work, *, clock=time.time):
        self.work, self.clock = work, clock
        self._lock = threading.Lock()
        self._opened: dict[str, float] = {}  # project -> when its worker window was opened

    def options(self, project_id) -> dict:
        project, root = self.work.project(project_id)
        try:
            off = disabled_ais(root)
            roles = [{"role": name, "label": row["label"]} for name, row in show(root, None, None, None)["roles"].items() if row["group"] != "review"]
        except (HarnessError, OSError, ValueError) as error:
            raise refused(error if isinstance(error, HarnessError) else HarnessError("routing_unreadable")) from None
        return {"project_id": project["project_id"], "prompts": prompts(root), "folder": PROMPTS, "criterion": CRITERION,
                "ais": [name for name in listed() if name not in off], "roles": roles, "assurances": LEVELS,
                "worker": lock_held(root, "worker", "parallel"), "most": MAX_PARALLEL}

    # --- AC-04 --------------------------------------------------------------------------
    @staticmethod
    def _routed(root: Path, role: str) -> dict:
        """The routing request for a role that approves exactly the models it selects now."""
        every = [f"{m['provider']} {m['id']} {effort} normal" for m in _support(root)[1]
                 if m["status"] == "available" and not _floating_model(m["provider"], m["id"]) for effort in m["efforts"]][:128]
        intent = {"author": role, "approved": every}
        chosen = resolve_local(root, {"routing": intent})
        used = [step["supported"] for part in ("author", "reviewer") for step in (chosen.get(part) or {}).get("steps", []) if step["supported"]]
        names = list(dict.fromkeys(f"{s['provider']} {s['model']} {s['effort']} {s['speed']}" for s in used))
        return {**intent, "approved": names or every[:1]}

    def _plan(self, project_id, body: dict) -> dict:
        project, root = self.work.project(project_id)
        given = {key: value for key, value in body.items() if key not in ("revision", "confirmation")}
        if set(given) - FIELDS or any(not isinstance(value, str) for value in given.values()):
            raise SetupError("task_invalid", 400)
        given = {key: value.strip() for key, value in given.items() if value.strip()}
        if ("prompt" in given) == ("goal" in given):
            raise SetupError("task_goal_required", 400)
        if ("ai" in given) == ("role" in given) or "role" in given and "reviewer" in given:
            raise SetupError("task_ai_required", 400)
        if not _lines(given.get("paths", "")):
            raise SetupError("task_paths_required", 400)
        if not _lines(given.get("checks", "")):
            raise SetupError("task_checks_required", 400)
        for path in _lines(given["paths"]):
            parts = Path(path.replace("\\", "/")).parts
            if any(is_link(str(root.joinpath(*parts[:n]))) for n in range(1, len(parts) + 1)):
                raise SetupError("task_path_is_link", 400)
        text, digest = read_prompt(root, given["prompt"]) if "prompt" in given else (given["goal"], None)
        if not text:
            raise SetupError("task_goal_required", 400)
        criterion = given.get("criterion", CRITERION)
        if "\\" in given["checks"]:  # it would silently disappear from the command
            raise SetupError("task_check_unreadable", 400)
        try:
            checks = [{"argv": shlex.split(line), "acs": [criterion]} for line in _lines(given["checks"])]
        except ValueError:
            raise SetupError("task_check_unreadable", 400) from None
        name = given.get("task_id") or f"LOUNGE-{time.strftime('%Y%m%d', time.localtime(self.clock()))}-{secrets.token_hex(3)}"
        try:
            if "role" in given:
                execution = {"routing": self._routed(root, given["role"])}
            else:
                execution = {"providers": [{"provider": given["ai"]}]}
                if "reviewer" in given:
                    execution["review_providers"] = [{"provider": given["reviewer"]}]
            if "assurance" in given:
                execution["assurance"] = given["assurance"]
            request = {"task_id": name, "objective": text, "scope": {"allowed_paths": _lines(given["paths"]), "forbidden_paths": []},
                       "acceptance_criteria": [criterion], "validation": checks, "execution": execution}
            settled = validate(request, root, for_registration=True)
        except HarnessError as error:
            raise refused(error) from None
        except OSError:
            raise SetupError("routing_unreadable", 409) from None
        execution = settled["execution"]
        shown = {"task_id": name, "objective": text, "prompt": given.get("prompt"), "paths": settled["scope"]["allowed_paths"],
                 "checks": [" ".join(check["argv"]) for check in checks], "criterion": criterion,
                 "authors": execution.get("ladder") or execution["providers"], "reviewers": execution.get("review_providers") or [],
                 "assurance": execution.get("assurance"), "attempts": execution["max_attempts"]}
        return {"project": project, "root": root, "request": request, "shown": shown,
                "revision": _canonical({"request": request, "settled": settled, "prompt": digest})}

    def target(self, project: dict, body: dict) -> str | None:
        name = body.get("task_id")
        return _target(project["project_id"], name, project["path"], "task") if isinstance(name, str) and name else None

    def preview(self, project_id, body: dict, issue) -> dict:
        made = self._plan(project_id, body)
        name = made["shown"]["task_id"]
        return {"task": made["shown"], "revision": made["revision"], "worker": lock_held(made["root"], "worker", "parallel"),
                "confirmation": issue("add_task", self.target(made["project"], {"task_id": name}), made["revision"])}

    def add(self, project_id, body: dict, session_id=None, confirmation=None) -> dict:
        with self._lock:
            made = self._plan(project_id, body)
            if made["revision"] != body.get("revision"):
                raise SetupError("task_plan_changed", 409)
            directory = made["root"] / STATE_DIR
            try:
                store = self.work.store(made["root"]) or ManagedStore(directory, made["root"])
                row = store.create(made["request"])  # the same request twice is one Task
            except HarnessError as error:
                raise refused(error) from None
            return {"status": 200, "body": {"task": row["id"], "state": row["state"], "worker": lock_held(made["root"], "worker", "parallel")}}

    # --- AC-05 --------------------------------------------------------------------------
    @staticmethod
    def _count(body: dict) -> int:
        count = body.get("parallel", 2)
        if type(count) is not int or not 2 <= count <= MAX_PARALLEL:
            raise SetupError("worker_count_invalid", 400)
        return count

    def _worker(self, project_id, body: dict) -> dict:
        project, root = self.work.project(project_id)
        count = self._count(body)
        if lock_held(root, "worker", "parallel"):
            raise SetupError("worker_already_running", 409)
        if self.clock() - self._opened.get(project["project_id"], float("-inf")) < STARTING_SECONDS:
            raise SetupError("worker_starting", 409)
        try:
            store, off = self.work.store(root), disabled_ais(root)
            queued = sum(item["state"] == "READY" for item in store.tasks()) if store else 0
        except HarnessError as error:
            raise refused(error) from None
        shown = {"parallel": count, "folder": str(root), "ais": [name for name in listed() if name not in off],
                 "command": f"baton worker --parallel {count}"}
        return {"project": project, "root": root, "shown": shown, "queued": queued, "revision": _canonical(shown)}

    def worker_target(self, project: dict, body: dict) -> str | None:
        return _target(project["project_id"], "worker", project["path"])

    def worker_preview(self, project_id, body: dict, issue) -> dict:
        made = self._worker(project_id, body)
        return {"worker": {**made["shown"], "queued": made["queued"]}, "revision": made["revision"],
                "confirmation": issue("start_worker", self.worker_target(made["project"], body), made["revision"])}

    def start_worker(self, project_id, body: dict, session_id=None, confirmation=None) -> dict:
        with self._lock:
            made = self._worker(project_id, body)
            if made["revision"] != body.get("revision"):
                raise SetupError("worker_plan_changed", 409)
            # The environment stays as it is: the worker's own checks refuse an outside billing path.
            self.work.console(baton_command("worker", "--parallel", str(made["shown"]["parallel"])), str(made["root"]))
            self._opened[made["project"]["project_id"]] = self.clock()
            return {"status": 200, "body": {"state": "opened", "parallel": made["shown"]["parallel"]}}
