"""LOUNGE-WORK-001 REQ-03: an interactive AI session in a terminal of its own.

The lounge checks the subscription login, writes an optional handoff file and opens a window.
It never reads the conversation, answers the inbox or changes a Task. What the person wrote
goes into the handoff file, never into the command line.
"""
from __future__ import annotations

import re
import threading
from pathlib import Path

from . import research
from .contracts import HarnessError, safe
from .lounge_projects import is_link
from .lounge_setup import SetupError, _canonical, _target
from .lounge_work import is_running
from .model_notes import research_guide
from .providers import PROVIDERS, REFUSED, check_provider
from .routing import EFFORTS, MODEL, _floating_model, _support, show
from .subscription import claude_project_findings, strip_env

AIS = ("codex", "claude", "antigravity")
PURPOSES = {"new": "새 대화", "research": "리서치", "models": "모델 조사", "continue": "이어서 작업", "investigate": "원인 조사", "decide": "내 결정 전달"}
GOALS = {
    "research": "사용자가 적은 주제를 조사해 출처가 달린 보고서를 쓴다.",
    "models": "사용자가 적은 모델과 일의 종류를 웹에서 조사해 모델 조사 카드의 초안을 쓴다.",
    "new": "사용자의 메모를 읽고 그 일을 함께 시작한다.",
    "continue": "이 작업을 멈춘 곳부터 이어서 한다. 허용된 경로만 고친다. 파일을 고치면 앞의 테스트와 검토 결과는 더 이상 맞지 않으니, 끝난 뒤 사용자에게 다시 검증하라고 알린다.",
    "investigate": "왜 멈췄는지 원인을 찾아 설명하고 고칠 방법을 제안한다. 사용자가 부탁하기 전에는 파일을 고치지 않는다.",
    "decide": "사용자의 결정을 읽고 다음에 할 일을 정리한다. 파일을 고치기 전에 사용자에게 확인한다.",
}
FOLDER = ".local_runtime/lounge-handoff"
WITHOUT_TASK = ("new", "research", "models")
ROLE = "implement-local"  # the routing role whose choice fills in the model and the effort
MEMO_LIMIT = 4000


def session_argv(ai: str, command: list[str], model: str | None, effort: str | None, sentence: str | None) -> list[str]:
    """The interactive form of each CLI. No option here skips a permission question."""
    if ai == "codex":
        options = [*(["-c", f'model="{model}"'] if model else []), *(["-c", f'model_reasoning_effort="{effort}"'] if effort else [])]
    else:
        options = [*(["--model", model] if model else []), *(["--effort", effort] if effort else [])]
    if sentence:
        options += ["-i", sentence] if ai == "antigravity" else [sentence]
    return [*command, *options]


def _bullets(values) -> str:
    return "\n".join(f"- {value}" for value in values) or "- 없음"


def handoff(purpose: str, row: dict | None, item: dict | None, memo: str, guide: str = "") -> str:
    """What the AI reads first. Only facts BATON recorded and the person's own note."""
    lines = [f"# BATON 라운지 인계: {PURPOSES[purpose]}", "", f"목적: {GOALS[purpose]}"]
    if row is not None:
        task, result = row["task"], row["result"]
        checks = result.get("validation") or []
        review = result.get("auto_review") if isinstance(result.get("auto_review"), dict) else {}
        findings = [f"{f.get('file')}: {f.get('problem')}" for f in review.get("findings") or [] if isinstance(f, dict)]
        files = item.get("changed_files") if item else None
        lines += ["", f"## 작업 {row['id']}", "", task["objective"], "",
                  f"- 상태: {row['state']}", f"- 이유: {(item or {}).get('reason') or result.get('reason') or '기록 없음'}",
                  f"- 시도: {row['attempt']}회", f"- 작성한 AI: {', '.join(result.get('author_providers') or []) or '기록 없음'}",
                  f"- 작업 폴더: {row['worktree'] or '아직 없음'}",
                  f"- 질문: {item['question']}" if item and item.get("question") else "- 질문: 없음",
                  "", "바꿔도 되는 경로:", _bullets(task["scope"]["allowed_paths"]),
                  "", "바뀐 파일:", _bullets(files) if files is not None else "- 알 수 없음",
                  "", "검사 결과:", _bullets(f"{' '.join(c.get('argv') or [])}: 종료 코드 {c.get('exit_code')}" for c in checks if isinstance(c, dict)),
                  "", "검토 지적:", _bullets(findings)]
    lines += ["", "## 사용자의 메모", "", memo or "없음", "", *([guide, ""] if guide else []),
              "이 파일은 라운지가 만든 기록이다. 병합, push, 비밀값 읽기는 하지 않는다. 작업의 승인은 사용자가 보고함에서 한다.", ""]
    return "\n".join(lines)


class SessionOpener:
    """Preview one session, then open exactly what was shown."""

    def __init__(self, work, *, providers=None):
        self.work = work
        self._providers = providers or {name: PROVIDERS[name].adapter() for name in AIS}
        self._lock = threading.Lock()

    # --- what can be chosen -------------------------------------------------------------
    def options(self, project_id) -> dict:
        """Models and efforts per AI, filled in from the project's routing when it names one."""
        project, root = self.work.project(project_id)
        try:
            models = [m for m in _support(root)[1] if m["status"] == "available"]
        except (HarnessError, OSError, ValueError):
            models = []  # no confirmed list: the CLI's own default stays
        rows = []
        for ai in AIS:
            try:
                role = show(root, ai, None, None)["roles"][ROLE]["choice"]
            except (HarnessError, OSError, ValueError, KeyError):
                role = None
            own = sorted((m for m in models if m["provider"] == ai and not _floating_model(ai, m["id"])),
                         key=lambda m: (m["released"], m["id"]), reverse=True)
            chosen = next((m["id"] for m in own if role and role["provider"] == ai and m["family"] == role["family"]), None)
            efforts = [e for e in EFFORTS if e in PROVIDERS[ai].efforts]
            rows.append({"ai": ai, "title": PROVIDERS[ai].title, "models": [m["id"] for m in own], "model": chosen, "efforts": efforts,
                         "effort": role["effort"] if role and role["provider"] == ai and role["effort"] in efforts else None})
        return {"project_id": project["project_id"], "ais": rows, "purposes": PURPOSES, "about": {"research": research.about()}}

    # --- the plan -----------------------------------------------------------------------
    def _plan(self, project_id, body: dict) -> dict:
        project, root = self.work.project(project_id)
        ai, purpose = body.get("ai"), body.get("purpose", "new")
        model, effort, task, memo = (body.get(key) or None for key in ("model", "effort", "task", "memo"))
        if (ai not in AIS or purpose not in PURPOSES or any(v is not None and not isinstance(v, str) for v in (model, effort, task, memo))
                or (purpose in WITHOUT_TASK) != (task is None)):
            raise SetupError("session_invalid", 400)
        if model and (not MODEL.fullmatch(model) or model.startswith("-")) or effort and effort not in PROVIDERS[ai].efforts:
            raise SetupError("session_model_invalid", 400)
        memo = (memo or "").strip()
        if len(memo) > MEMO_LIMIT:
            raise SetupError("session_memo_too_long", 400)
        if purpose in ("decide", "research", "models") and not memo:
            raise SetupError("session_memo_required", 400)
        try:
            safe(memo)
        except HarnessError:
            raise SetupError("session_memo_sensitive", 400) from None
        cwd, row, item = root, None, None
        if task:
            row, item = self.work.task(root, task)
            running = is_running(row)
            tree = Path(row["worktree"]) if row["worktree"] else None
            if purpose == "continue":
                if running:
                    raise SetupError("session_task_running", 409)
                if tree is None or not tree.is_dir():
                    raise SetupError("session_no_workspace", 409)
                cwd = tree
        guide = research_guide(root) if purpose == "models" else research.guide(FOLDER) if purpose == "research" else ""
        text = handoff(purpose, row, item, memo, guide) if task or memo else None
        name = f"{task or 'new'}-{_canonical({'text': text, 'ai': ai})[:12]}.md" if text else None
        # Always in the project: any file in a Task's own folder, even an ignored one, would make its evidence stale.
        shown = f"{FOLDER}/{name}" if cwd == root else str(root / FOLDER / f"{name}")
        sentence = f"먼저 {shown} 파일을 읽고, 거기 적힌 목적대로 진행해 줘." if text else None
        plan = {"ai": ai, "title": PROVIDERS[ai].title, "purpose": purpose, "task": task, "model": model, "effort": effort,
                "folder": str(cwd), "handoff_file": f"{FOLDER}/{name}" if name else None, "handoff": text,
                "command": session_argv(ai, ["agy" if ai == "antigravity" else ai], model, effort, sentence)}
        return {"project": project, "root": root, "cwd": cwd, "sentence": sentence, "plan": plan, "revision": _canonical(plan)}

    def target(self, project: dict, body: dict) -> str | None:
        """What the one-use approval is bound to, next to the plan's revision."""
        ai = body.get("ai")
        return _target(project["project_id"], ai, project["path"], "session") if ai in AIS else None

    def preview(self, project_id, body: dict, issue) -> dict:
        made = self._plan(project_id, body)
        return {"plan": made["plan"], "revision": made["revision"],
                "confirmation": issue("open_session", self.target(made["project"], body), made["revision"])}

    # --- opening ------------------------------------------------------------------------
    @staticmethod
    def _write(root: Path, relative: str, text: str, extra: dict[str, bytes] | None = None) -> None:
        folder = root / FOLDER
        for part in (folder.parent, folder):
            if is_link(str(part)):
                raise SetupError("session_folder_is_link", 409)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            ignore, target = folder / ".gitignore", root / relative
            if is_link(str(ignore)) or is_link(str(target)):
                raise SetupError("session_folder_is_link", 409)
            ignore.write_text("*\n", encoding="utf-8")  # also in a project that does not ignore .local_runtime
            target.write_text(text, encoding="utf-8")
            for name, data in (extra or {}).items():
                copy = folder / name
                parents = [folder.joinpath(*Path(name).parts[:depth]) for depth in range(1, len(Path(name).parts) + 1)]
                if any(is_link(str(part)) for part in parents):
                    raise SetupError("session_folder_is_link", 409)
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_bytes(data)
        except OSError:
            raise SetupError("session_handoff_failed", 500) from None

    def open(self, project_id, body: dict, session_id=None, confirmation=None) -> dict:
        with self._lock:
            made = self._plan(project_id, body)
            plan, ai = made["plan"], made["plan"]["ai"]
            if made["revision"] != body.get("revision"):
                raise SetupError("session_plan_changed", 409)
            provider = self._providers[ai]
            try:
                checked = check_provider(ai, provider, made["cwd"], lambda: None, made["root"])
            except HarnessError:
                raise SetupError("session_check_failed", 409) from None
            if checked.refused:
                names = checked.detail.split(",") if checked.refused in ("billing", "policy", "skills") else []
                raise SetupError("session_" + REFUSED.get(checked.refused, "unavailable"), 409, ai=ai, settings=names)
            settings = claude_project_findings(made["cwd"]) if ai == "claude" else []
            if settings:
                raise SetupError("session_billing_path_blocked", 409, ai=ai, settings=settings)
            try:
                command = provider._command()
            except FileNotFoundError:
                raise SetupError("session_provider_unavailable", 409, ai=ai, settings=[]) from None
            if self._plan(project_id, body)["revision"] != made["revision"]:  # the login check took a while
                raise SetupError("session_plan_changed", 409)
            if plan["handoff"] is not None:
                self._write(made["root"], plan["handoff_file"], plan["handoff"], research.files() if plan["purpose"] == "research" else None)
            argv = session_argv(ai, command, plan["model"], plan["effort"], made["sentence"])
            hidden = AIS if plan["purpose"] == "research" else (ai,)  # a skill may look for any AI's API key
            self.work.console(argv, str(made["cwd"]), strip_env(*hidden))
            return {"status": 200, "body": {"state": "opened", "ai": ai, "folder": plan["folder"], "handoff_file": plan["handoff_file"]}}
