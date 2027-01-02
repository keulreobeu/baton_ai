"""Subscription-only checks shared by the quota scheduler and the local providers.

Nothing here sends a model request, and no credential file is read or copied. Findings are
setting names only, never values. PROVIDER-001 REQ-02.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import tomllib
from typing import Callable

from .contracts import HarnessError


@dataclass(frozen=True)
class Subscription:
    """How BATON knows that one CLI runs on the user's subscription login and nothing wider."""
    status_args: tuple[str, ...]
    signed_in: Callable  # (exit code, stdout, stderr) -> (kind, reason) of the status command
    billing: Callable    # (env, user_home, project) -> names of settings that could bill elsewhere
    policy: Callable = lambda env, user_home, project: []  # the same for wider permissions or models
    billing_env: tuple[str, ...] = ()  # blocks this CLI when set, and is removed from every AI's run
    own_env: tuple[str, ...] = ()      # only removed, and only from this CLI's own run


SUBSCRIPTION_AUTH = {"claude.ai", "oauth_token"}
API_AUTH = {"api_key", "api_key_helper", "third_party"}
AUTH_STATUS_TIMEOUT_SECONDS = 30
# The Claude desktop app gives every conversation Claude's own address. Only this exact value is no
# finding, and it is removed like the rest from every run that BATON starts itself (Orca starts its own).
HARMLESS_ENV = {"ANTHROPIC_BASE_URL": "https://api.anthropic.com"}


def _json_object(path):
    """The settings object, {} when the file is absent, None when it cannot be trusted."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def claude_settings(env, user_home):
    return _json_object(Path(env.get("CLAUDE_CONFIG_DIR") or Path(user_home) / ".claude") / "settings.json")


def antigravity_settings(user_home):
    return _json_object(Path(user_home) / ".gemini/antigravity-cli/settings.json")


def _codex_config(path):
    try:
        return tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
        return None


def _codex_findings(data):
    if data is None:
        return ["codex_config_unreadable"]
    found = []
    profiles = data.get("profiles") if isinstance(data.get("profiles"), dict) else {}
    active = profiles.get(data.get("profile")) if isinstance(data.get("profile"), str) else None
    active = active if isinstance(active, dict) else {}
    for where, value in (("config.model_provider", data.get("model_provider")),
                         ("config.profiles.model_provider", active.get("model_provider"))):
        if value not in (None, "openai"):
            found.append(where)
    if data.get("model_providers"):
        found.append("config.model_providers")
    for key in ("openai_base_url", "chatgpt_base_url"):
        if data.get(key) or active.get(key):
            found.append(f"config.{key}")
    for key in ("preferred_auth_method", "forced_login_method"):
        if "api" in str(data.get(key, "")).lower():
            found.append(f"config.{key}")
    return found


def _claude_billing(env, user_home, project):
    return _claude_findings(claude_settings(env, user_home))


def claude_project_findings(project):
    """The same for the project's own settings files, which only an interactive session loads.

    BATON's runs pass `--setting-sources user`. A session keeps the project's settings, so a file
    that bills elsewhere or switches the permission questions off has to be found before it opens.
    """
    found = []
    for name in ("settings.json", "settings.local.json"):
        data = _json_object(Path(project) / ".claude" / name)
        found += [f"project.{name}:{item}" for item in _claude_findings(data)]
        permissions = (data or {}).get("permissions")
        if isinstance(permissions, dict) and permissions.get("defaultMode") == "bypassPermissions":
            found.append(f"project.{name}:settings.permissions.defaultMode")
    return found


def _claude_findings(data):
    if data is None:
        return ["claude_settings_unreadable"]
    settings_env = data.get("env") if isinstance(data.get("env"), dict) else {}
    found = [f"settings.env.{name}" for name in CLAUDE.billing_env if name in settings_env]
    if data.get("apiKeyHelper"):
        found.append("settings.apiKeyHelper")
    return found


def _codex_billing(env, user_home, project):
    user = _codex_config(Path(env.get("CODEX_HOME") or Path(user_home) / ".codex") / "config.toml")
    found = _codex_findings(user)
    # Codex also loads the config of a trusted project, on top of the user's own profiles.
    local = _codex_config(Path(project) / ".codex/config.toml") if project is not None else {}
    if not found and local != {}:
        profiles = {}
        for source in (user, local or {}):
            for name, values in (source["profiles"] if isinstance(source.get("profiles"), dict) else {}).items():
                profiles[name] = {**profiles.get(name, {}), **(values if isinstance(values, dict) else {})}
        merged = None if local is None else {**user, **local, "profiles": profiles}
        found += ["project." + name for name in _codex_findings(merged)]
    return found


def _antigravity_billing(env, user_home, project):
    data = antigravity_settings(user_home)
    if data is None:
        return ["antigravity_settings_unreadable"]
    # useG1Credits spends paid credits after the quota; the others select an API/Cloud account.
    return [f"settings.{key}" for key in ("useG1Credits", "modelProvider", "customModelsConfig", "gcp") if data.get(key)]


def _rules(data):
    """Allow rules as (action, target); None when their shape is unknown."""
    permissions = data.get("permissions") or {}
    allow = permissions.get("allow") or [] if isinstance(permissions, dict) else None
    if not isinstance(allow, list) or any(not isinstance(rule, str) for rule in allow):
        return None
    return [(action.strip(), target.strip().removesuffix(")").strip())
            for action, _, target in (rule.partition("(") for rule in allow)]


def _outside(target):
    """A write rule that is blanket or can reach outside the worktree."""
    return (not target.strip("*/.\\") or target[0] in "/\\~" or ":" in target
            or ".." in target.replace("\\", "/").split("/"))


def _any_command(target):
    """A command or MCP rule that approves arbitrary input."""
    if not target.startswith("regex:"):
        return not target.strip("*/")
    try:
        # Antigravity matches each command token as a whole; a full command line is probed too.
        return any(re.fullmatch(target[6:], probe) for probe in ("rm", "zq", "zq/zq", "rm -rf x"))
    except re.error:
        return True


def _claude_policy(env, user_home, project):
    found = []
    data = claude_settings(env, user_home) or {}
    rules = _rules(data)
    if data.get("fallbackModel"):
        found.append("settings.fallbackModel")
    if rules is None or any(
            action == "*" or action in {"Edit", "Write", "MultiEdit", "NotebookEdit"} and _outside(target)
            for action, target in rules):
        found.append("settings.permissions.allow")
    if isinstance(data.get("permissions"), dict) and data["permissions"].get("additionalDirectories"):
        found.append("settings.permissions.additionalDirectories")
    return found


def _antigravity_policy(env, user_home, project):
    found = []
    data = antigravity_settings(user_home) or {}
    rules = _rules(data)
    if data.get("toolPermission") == "always-proceed":
        found.append("settings.toolPermission")
    if data.get("allowNonWorkspaceAccess"):
        found.append("settings.allowNonWorkspaceAccess")
    if rules is None or any(
            action in {"unsandboxed", "*"} or action == "write_file" and _outside(target)
            or action in {"command", "mcp"} and _any_command(target) for action, target in rules):
        found.append("settings.permissions.allow")
    # Antigravity loads these from the workspace; a Task must not bring its own hooks or servers.
    for name in ("hooks.json", "mcp_config.json"):
        folder = Path(project) / ".agents" if project is not None else None
        if folder and ((folder / name).exists() or any(folder.glob("plugins/*/" + name))):
            found.append("project.agents/" + name)
    return found


def _claude_login(rc, stdout, stderr):
    try:
        status = json.loads(stdout)
    except ValueError:
        status = None
    if not isinstance(status, dict):
        return "unverified", "auth_status_unparsed"
    method = status.get("authMethod")
    method = method if isinstance(method, str) else None
    if method in API_AUTH:
        return "billing", f"authMethod={method}"
    if status.get("loggedIn") is True and method in SUBSCRIPTION_AUTH:
        return None, f"authMethod={method}"
    # Unknown values are not repeated: they could hold an account name.
    return ("auth", "claude_not_logged_in") if status.get("loggedIn") is False else ("unverified", "auth_status_unknown")


def _codex_login(rc, stdout, stderr):
    text = (stdout + "\n" + stderr).lower()
    if "api key" in text:
        return "billing", "codex_api_key_login"
    if rc == 0 and "logged in using chatgpt" in text:
        return None, "chatgpt"
    return "auth" if "not logged in" in text else "unverified", "codex_not_logged_in_with_chatgpt"


def _antigravity_login(rc, stdout, stderr):
    if rc == 0:
        return None, "cached_login"
    return ("auth", "antigravity_not_logged_in") if rc == 1 else ("unverified", "auth_status_failed")


CLAUDE = Subscription(("auth", "status"), _claude_login, _claude_billing, _claude_policy, billing_env=(
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY", "CLAUDE_CODE_USE_MANTLE", "CLAUDE_CODE_USE_ANTHROPIC_AWS", "CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD",
    "CLAUDE_CODE_USE_GATEWAY", "ANTHROPIC_UNIX_SOCKET", "CLAUDE_CODE_API_BASE_URL", "CLAUDE_CODE_API_KEY_FILE_DESCRIPTOR"))
CODEX = Subscription(("login", "status"), _codex_login, _codex_billing,
                     billing_env=("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL"))
# Antigravity ignores these unless its settings select another provider (checked above), so a
# key kept for other tools is removed from the child instead of blocking the run.
ANTIGRAVITY = Subscription(("login", "--status"), _antigravity_login, _antigravity_billing, _antigravity_policy, own_env=(
    "GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_CLOUD_PROJECT", "GOOGLE_GEMINI_BASE_URL",
    "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_VERTEX_BASE_URL"))


def _checks(provider) -> Subscription:
    from .providers import PROVIDERS
    spec = PROVIDERS.get(provider)
    if spec is None or spec.subscription is None:
        raise HarnessError("provider_preflight_required")
    return spec.subscription


def strip_env(*names) -> tuple[str, ...]:
    """Variables removed from a run: every listed AI's billing settings, plus the `names`' own."""
    from .providers import PROVIDERS
    listed = {name: spec.subscription for name, spec in PROVIDERS.items() if spec.subscription}
    return tuple(sorted({variable for name, checks in listed.items()
                         for variable in checks.billing_env + (checks.own_env if name in names else ())}))


def billing_findings(provider, *, env, user_home, project=None):
    """Names of settings that could bill outside the subscription; empty when none is known."""
    checks = _checks(provider)
    return [name for name in checks.billing_env if name in env and not (name in HARMLESS_ENV and env[name] == HARMLESS_ENV[name])] + checks.billing(env, user_home, project)


def policy_findings(provider, *, env, user_home, project=None):
    """Settings that would widen the Task's permissions or model list.

    A write allowed outside the worktree would escape the scope check. Rules for relative
    paths and specific commands are the user's own and stay usable.
    """
    return _checks(provider).policy(env, user_home, project)


def login_status(provider, command, run):
    """(kind, reason); kind is None, auth, billing, not_installed or unverified.

    `run(argv)` returns run_process's tuple. Only a definite "signed out" answer is `auth`:
    a timeout or an unknown answer is `unverified`, which never selects another provider.
    """
    checks = _checks(provider)
    try:
        rc, stdout, stderr, stop = run([*command, *checks.status_args])
    except FileNotFoundError:
        return "not_installed", "cli_not_installed"
    except OSError:
        return "unverified", "auth_status_unavailable"
    if stop:
        return "unverified", "auth_status_timeout"
    return checks.signed_in(rc, stdout, stderr)


def preflight(provider, command, run, *, env=None, user_home=None, project=None):
    """(kind, reason) before a model run. `command()` may raise FileNotFoundError."""
    env = os.environ if env is None else env
    user_home = user_home or Path.home()
    billing = billing_findings(provider, env=env, user_home=user_home, project=project)
    if billing:
        return "billing", ",".join(billing)
    policy = policy_findings(provider, env=env, user_home=user_home, project=project)
    if policy:
        return "policy", ",".join(policy)
    try:
        argv = command()
    except FileNotFoundError:
        return "not_installed", "cli_not_installed"
    return login_status(provider, argv, run)
