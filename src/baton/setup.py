"""`baton setup`: one guided pass over what a new PC and a project need before the first Task (FIRST-SETUP-001).

`--check` only looks and prints JSON, for an AI that guides the setup. Without it a person answers in a terminal window.
Nothing here signs in, calls a model, or approves a skill without that person's own answer.
"""
from __future__ import annotations

from argparse import Namespace
from contextlib import closing
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile

from . import routing
from .cli import error_help
from .contracts import HarnessError

CONFIRMED_DAYS = 30
SKIP = "건너뛰기"
AIS = {  # name: title, sign-in command, official install guide
    "claude": ("Claude Code", "claude auth login", "https://code.claude.com/docs/en/setup"),
    "codex": ("Codex", "codex login", "https://developers.openai.com/codex/cli"),
    "antigravity": ("Antigravity", "agy login", "https://antigravity.google/docs/"),
}
PLANS = {"claude": ("pro", "max", "ultra"), "codex": ("plus", "pro"),
         "antigravity": ("free", "plus", "trial", "pro", "device-trial", "ultra")}
# What the person confirms, as the routing document asks for it.
CONDITIONS = {
    "claude": ("구독에 포함된 사용량만 쓴다(추가 사용 크레딧이 꺼져 있다)", "Fast 모드가 꺼져 있다", "지금 한도가 남아 있다"),
    "codex": ("구독에 포함된 사용량만 쓴다(추가 크레딧을 쓰지 않는다)", "Fast 모드가 꺼져 있다", "지금 한도가 남아 있다"),
    "antigravity": ("구독에 포함된 사용량만 쓴다(AI Credit Overages가 Never다)", "모델 하나만 쓰는 채널이다(Orchestrator가 아니다)", "지금 한도가 남아 있다"),
}
STATES = {"ok": "됨", "todo": "할 일", "optional": "선택"}
MODEL_GUIDE = "https://github.com/keulreobeu/baton_ai/blob/main/skills/baton-flow/references/model-routing.md"
NEW_FILE = f"""# BATON 지원 목록

이 PC에서만 쓰는 구독 정보다. `baton setup`에서 사용자가 답한 내용이며 커밋하지 않는다.
모델 목록은 {MODEL_GUIDE} 의 "로컬 모델 목록 갱신"을 따라 `[[models]]`로 더한다.

~~~toml
schema = 1
~~~
"""


def parser(sub):
    p = sub.add_parser("setup", help="Guide you through the first setup: sign-in checks, skill approval and your subscription plans")
    p.add_argument("--check", action="store_true", help="Only look and print JSON; asks and changes nothing.")


def _git(root, *args):
    """(exit code, output); None as the code when there is no Git."""
    try: done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=15, stdin=subprocess.DEVNULL)
    except OSError: return None, ""
    except subprocess.TimeoutExpired: return -1, ""
    return done.returncode, os.fsdecode(done.stdout).strip()


def _item(key, state, message, **more):
    return {"id": key, "state": state, "message": message, **more}


# --- what is there ------------------------------------------------------------------------------
def _git_items(root):
    if _git(root, "--version")[0] != 0:
        return [_item("git", "todo", "Git이 없습니다. https://git-scm.com/downloads 에서 설치하고 새 터미널에서 다시 실행해 주세요.")]
    named = all(_git(root, "config", name)[1] for name in ("user.name", "user.email"))
    found = [_item("git", "ok", "Git을 쓸 수 있고 커밋에 남길 이름이 있습니다.") if named else
             _item("git", "todo", "Git에 커밋에 남길 이름과 이메일이 없습니다.", reason="git_identity_missing")]
    code, top = _git(root, "rev-parse", "--show-toplevel")
    if code != 0 or Path(top).resolve() != root:
        return [*found, _item("project", "todo", "여기는 Git 프로젝트의 최상위 폴더가 아닙니다. BATON을 쓸 프로젝트 폴더에서 다시 실행해 주세요.")]
    if _git(root, "rev-parse", "--verify", "-q", "HEAD")[0] != 0:
        return [*found, _item("project", "todo", "이 프로젝트에는 아직 커밋이 없습니다. 첫 커밋을 만든 뒤 쓸 수 있습니다.", reason="no_commit")]
    return [*found, _item("project", "ok", "이 폴더는 Git 프로젝트입니다.")]


def _ai(root, name, providers):
    from .adapter_settings import disabled_ais
    title, login, guide = AIS[name]
    try:
        if name in disabled_ais(root): return _item("ai." + name, "optional", f"{title}: BATON 설정에서 꺼 두었습니다.", reason="disabled")
    except HarnessError: return _item("ai." + name, "todo", "BATON의 AI 설정 파일을 읽을 수 없습니다.", reason="invalid_adapter_settings")
    kind, detail = providers[name].preflight(root, lambda: None)
    if kind is None: return _item("ai." + name, "ok", f"{title}: 구독 계정으로 로그인되어 있습니다.")
    message = {"not_installed": f"{title}: 설치되어 있지 않습니다. 쓰려면 {guide} 를 보고 설치한 뒤 새 터미널에서 다시 실행해 주세요.",
               "auth": f"{title}: 로그인되어 있지 않습니다. 새 터미널에서 `{login}`을 실행해 구독 계정으로 로그인해 주세요.",
               "billing": f"{title}: 구독 밖으로 과금될 수 있는 설정이 있어 쓸 수 없습니다: {detail}",
               "policy": f"{title}: 작업 폴더 밖까지 허용하는 설정이 있어 쓸 수 없습니다: {detail}"}.get(
                   kind, f"{title}: 로그인을 확인하지 못했습니다. 새 터미널에서 `{login}`을 실행해 보세요.")
    return _item("ai." + name, "todo", message, reason=kind)


def _ai_items(root, providers):
    """One AI is enough to start. The others are then only told about."""
    found = [_ai(root, name, providers) for name in AIS]
    if any(item["state"] == "ok" for item in found):
        found = [{**item, "state": "optional"} if item["state"] == "todo" else item for item in found]
    return found


def _skill_item(root):
    from . import skills
    try: names = skills.unapproved(root)
    except HarnessError as error: return _item("skills", "todo", error_help(str(error)) or str(error), reason=str(error))
    if not names: return _item("skills", "ok", "승인하지 않은 스킬이 없습니다.")
    return _item("skills", "todo", f"승인하지 않은 스킬이 {len(names)}개 있어 AI를 시작할 수 없습니다.", reason="skills_not_approved", names=names[:50])


def _limit_on(directory):
    """`confine.is_on` without opening the store, which would create or change it."""
    from .confine import SETTING
    from .memory import read_only_uri
    path = directory / "state.sqlite3"
    if not path.is_file(): return True
    try:
        with closing(sqlite3.connect(read_only_uri(path), uri=True, timeout=10)) as c:
            row = c.execute("SELECT value FROM managed_settings WHERE key=?", (SETTING,)).fetchone()
        return row is None or json.loads(row[0]) != "off"
    except (sqlite3.Error, ValueError): return True  # a run would refuse it or ask the same


def _write_limit_item(root, directory):
    """What `confine.available` asks before an AI starts."""
    from . import confine
    on = _limit_on(directory)
    try:
        if on:
            with tempfile.TemporaryDirectory(prefix=confine.PREFIX, ignore_cleanup_errors=True) as folder:
                work = Path(folder) / "work"; work.mkdir()
                with confine.confined(work) as place:
                    place.verify(); place.folder = root; place._refuse_other_folder()
    except HarnessError as error:
        return _item("write_limit", "todo", "테스트가 작업 폴더 밖에 쓰지 못하게 막을 수 없어 작업이 시작되지 않습니다. Windows 11에서 최신 Codex를 설치해 주세요. "
                     "프로젝트의 `.codex/config.toml`에 `TEMP`나 `TMP`를 정해 두었다면 그 줄을 빼 주세요. 이 프로젝트에서 제한 없이 테스트하려면 직접 `baton write-limit --set off`를 실행해 주세요.", reason=str(error))
    return _item("write_limit", "ok", "테스트가 작업 폴더 밖에 쓰지 못하게 막을 수 있습니다." if on else "테스트의 쓰기 제한을 이 프로젝트에서 꺼 두었습니다.")


def _plan_items(root, ais):
    """The plan of each AI that can be used. Only the routing table needs it, so the first Task does not wait for it."""
    ready = [item["id"].removeprefix("ai.") for item in ais if item["state"] == "ok"]
    if not ready: return []
    hosts, models = {}, []
    if (root / routing.SUPPORT).exists() or (root / routing.SUPPORT).is_symlink():
        try: hosts, models, _ = routing._support(root)
        except HarnessError as error:
            return [_item("plans", "todo", f"`{routing.SUPPORT.as_posix()}`을 읽을 수 없어 구독 정보를 확인하지 못했습니다. 이 파일을 고치거나 다른 이름으로 옮긴 뒤 다시 실행해 주세요.", reason=str(error))]
    found, today = [], date.today()
    for name in ready:
        host = hosts.get(name)
        current = host is not None and date.fromisoformat(host["confirmed"]) <= today <= date.fromisoformat(host["expires"])
        found.append(_item("plan." + name, "ok", f"{AIS[name][0]} 요금제는 {host['plan']}이고 {host['expires']}까지 확인되어 있습니다.") if current else
                     _item("plan." + name, "optional", f"{AIS[name][0]}의 요금제를 " + ("다시 확인할 때가 됐습니다." if host else "아직 적지 않았습니다.") + " AI 자동 선택에 필요합니다."))
    if not any(model["provider"] in ready for model in models):
        found.append(_item("models", "optional", "AI 자동 선택에 쓸 모델 목록이 없습니다. 쓰려면 AI에게 이 문서의 '로컬 모델 목록 갱신'을 따라 채워 달라고 부탁해 주세요: " + MODEL_GUIDE))
    return found


def check(root, directory, providers=None) -> dict:
    from .providers import create_providers
    providers = providers or create_providers()
    items = _git_items(root)
    project = any(item["id"] == "project" and item["state"] == "ok" for item in items)
    ais = _ai_items(root, providers)
    items += [*ais, _skill_item(root), _write_limit_item(root, directory), *(_plan_items(root, ais) if project else [])]
    return {"ready": not any(item["state"] == "todo" for item in items), "items": items}


# --- the person's subscription ------------------------------------------------------------------
def _with_host(text, name, values):
    """The same document with this AI's table replaced or added; everything else stays as it is."""
    found = list(routing.FENCE.finditer(text))
    if len(found) != 1: raise HarnessError("invalid_routing_document")
    lines = found[0][2].splitlines()
    table = [f"[hosts.{name}]", *(f'{key} = "{value}"' if isinstance(value, str) else f"{key} = {str(value).lower()}" for key, value in values.items())]
    start = next((n for n, line in enumerate(lines) if re.match(rf"\s*\[\s*hosts\s*\.\s*[\"']?{name}[\"']?\s*\]", line)), None)
    if start is None:
        start = end = next((n for n, line in enumerate(lines) if line.lstrip().startswith("[[")), len(lines))
        table = ["", *table] if start == len(lines) else [*table, ""]
    else:
        end = start + 1
        for n in range(start + 1, len(lines)):
            if lines[n].lstrip().startswith("["): break
            if lines[n].strip() and not lines[n].lstrip().startswith("#"): end = n + 1  # a comment after the last value may belong to the next table
    lines[start:end] = table
    return text[:found[0].start(2)] + "\n".join(lines) + "\n" + text[found[0].end(2):]


def save_plan(root, name, plan, *, today=None, astra=False):
    """Write what the person confirmed. The result is read back as routing reads it before it replaces the file."""
    target, today = root / routing.SUPPORT, today or date.today()
    for path in (target, target.parent):
        if path.is_symlink() or path.exists() and path.resolve() != path: raise HarnessError("invalid_routing_document")
    before = routing._support(root)[1] if target.exists() else []
    text = target.read_text(encoding="utf-8") if target.exists() else NEW_FILE
    values = {"plan": plan, "confirmed": today.isoformat(), "expires": (today + timedelta(days=CONFIRMED_DAYS)).isoformat(),
              "subscription_only": True, "overages_disabled": True, "normal_speed": True, "quota_available": True,
              **({"single_model": True} if name == "antigravity" else {}), **({"plus_astra_ack": True} if astra else {})}
    data = _with_host(text, name, values).encode("utf-8")
    with tempfile.TemporaryDirectory(prefix="baton-setup-") as folder:
        trial = Path(folder) / routing.SUPPORT
        trial.parent.mkdir(); trial.write_bytes(data)
        hosts, models, _ = routing._support(Path(folder))
        if models != before or hosts[name] != values: raise HarnessError("invalid_routing_document")
    target.parent.mkdir(exist_ok=True)
    ignore = target.parent / ".gitignore"
    if not ignore.exists() and _git(root, "check-ignore", "-q", routing.SUPPORT.as_posix())[0] != 0:
        ignore.write_text("*\n", encoding="utf-8")  # also in a project that does not ignore .local_runtime
    stage = target.with_name(target.name + ".new")
    stage.write_bytes(data)
    os.replace(stage, target)


# --- the conversation ---------------------------------------------------------------------------
def _ask(question):
    """A person's own answer, as `baton skills` asks. The end of the input stops the setup instead of answering."""
    if not sys.stdin.isatty() or not sys.stderr.isatty(): raise HarnessError("setup_needs_window")
    print(question, end=" ", file=sys.stderr, flush=True)
    line = sys.stdin.readline()
    if not line: raise KeyboardInterrupt
    return line.strip()


def _say(*lines): print(*lines, sep="\n", file=sys.stderr, flush=True)


def _show(items): _say("", *(f"[{STATES[item['state']]}] {item['message']}" for item in items))


def _yes(ask, question): return ask(question + " (예/아니요)") in {"예", "yes", "y"}


def _identity(root, ask):
    _say("", "Git 커밋에 남길 이름과 이메일을 정합니다. 이 PC의 모든 프로젝트에 적용됩니다. 비워 두면 넘어갑니다.")
    for key, label in (("user.name", "이름"), ("user.email", "이메일")):
        if _git(root, "config", key)[1]: continue
        value = ask(label + ":")
        if not value: return
        if _git(root, "config", "--global", key, value)[0] != 0: _say("저장하지 못했습니다. `git config --global`로 직접 정해 주세요."); return


def _sign_in(root, item, providers, ask):
    """Wait while the person signs in or changes a setting in another window."""
    name = item["id"].removeprefix("ai.")
    while item["state"] != "ok" and item.get("reason") not in {"not_installed", "disabled"}:
        _say("", item["message"])
        if ask(f"마쳤으면 Enter를 눌러 주세요. 이 AI를 쓰지 않으면 `{SKIP}`라고 적어 주세요:") == SKIP: return
        item = _ai(root, name, providers)
    if item["state"] == "ok": _say(item["message"])


def _approve_skills(root, ask):
    from .skills_cli import run
    _say("", "스킬은 AI에게 주는 지시와 프로그램입니다. 지금 설치된 스킬을 보고 승인해야 AI가 시작됩니다.", "모르는 스킬이 있으면 승인하지 말고 `baton skills`로 먼저 확인해 주세요.")
    by = ask("기록에 남길 이름을 글자, 숫자, -, _로 적어 주세요. 나중에 하려면 비워 두세요:")
    if not by: return
    try:
        from .contracts import person
        by = person(by)
        done = run(Namespace(skills_command="register", by=by, name=None, folder=[]), root, ask)
        _say(f"스킬 {len(done['approved'])}개를 승인했습니다.")
    except HarnessError as error:
        _say({"invalid_identifier": "이름에는 글자, 숫자, -, _만 쓸 수 있습니다. 다시 실행해 주세요.",
              "skill_not_confirmed": "승인하지 않았습니다."}.get(str(error)) or error_help(str(error)) or str(error))


def _plan(root, name, ask):
    title, options = AIS[name][0], PLANS[name]
    _say("", f"{title} 요금제를 골라 주세요.", *(f"  {n}. {plan}" for n, plan in enumerate(options, 1)))
    answer = ask("번호를 적어 주세요. 나중에 하려면 비워 두세요:")
    if answer not in {str(n) for n in range(1, len(options) + 1)}:
        _say(f"{title} 요금제는 적지 않았습니다."); return
    plan = options[int(answer) - 1]
    _say("", "아래가 모두 맞는지 그 AI의 설정 화면에서 확인해 주세요.", *("  - " + line for line in CONDITIONS[name]))
    if not _yes(ask, "모두 맞나요?"):
        _say(f"{title} 요금제는 적지 않았습니다. 설정을 바꾼 뒤 다시 실행해 주세요."); return
    astra = name == "codex" and plan == "plus" and _yes(ask, "Plus에서 Astra 모델은 한도를 빨리 씁니다. 자동 선택에서 Astra도 쓸까요?")
    try: save_plan(root, name, plan, astra=astra)
    except (HarnessError, OSError): _say(f"`{routing.SUPPORT.as_posix()}`을 고칠 수 없어 적지 않았습니다. 원래 파일은 그대로입니다."); return
    _say(f"{title} 요금제를 적었습니다. {CONFIRMED_DAYS}일 뒤에 다시 확인합니다.")


def guide(root, directory, ask=_ask, providers=None) -> int:
    from .providers import create_providers
    if ask is _ask and not (sys.stdin.isatty() and sys.stderr.isatty()): raise HarnessError("setup_needs_window")
    providers = providers or create_providers()
    try:
        _say("BATON 첫 설정을 시작합니다. 언제든 Ctrl+C로 멈출 수 있고, 다시 실행하면 남은 것만 묻습니다.", "지금 상태를 확인하고 있습니다. 스킬이 많으면 1분쯤 걸립니다.")
        result = check(root, directory, providers); _show(result["items"])
        for item in result["items"]:
            if item.get("reason") == "git_identity_missing": _identity(root, ask)
            elif item["id"].startswith("ai.") and item["state"] != "ok": _sign_in(root, item, providers, ask)
            elif item.get("reason") == "skills_not_approved": _approve_skills(root, ask)
        if any(item["id"] == "project" and item["state"] == "ok" for item in result["items"]):
            for item in _plan_items(root, _ai_items(root, providers)):
                if item["id"].startswith("plan.") and item["state"] != "ok": _plan(root, item["id"].removeprefix("plan."), ask)
        _say("", "마지막으로 다시 확인합니다.")
        result = check(root, directory, providers); _show([item for item in result["items"] if item["state"] != "ok"])
    except KeyboardInterrupt:
        _say("", "멈췄습니다. `baton setup`을 다시 실행하면 남은 것부터 이어 갑니다."); return 130
    _say("", "준비가 끝났습니다. 첫 작업 안내: https://github.com/keulreobeu/baton_ai/blob/main/docs/guides/first-task.md\n구독 구성에 맞는 작업 구조는 `baton routing structure`로 볼 수 있습니다." if result["ready"] else
         "`할 일`로 남은 것을 마친 뒤 `baton setup`을 다시 실행해 주세요.")
    return 0 if result["ready"] else 3
