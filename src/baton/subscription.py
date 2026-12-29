"""Subscription-only checks shared by the quota scheduler and the local providers.

Nothing here sends a model request, and no credential file is read or copied. Findings are
setting names only, never values. PROVIDER-001 REQ-02.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tomllib

# Any of these routes a request away from the subscription login; they are blocked and stripped.
BILLING_ENV = {"claude": ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                          "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY"),
               "codex": ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL")}
STRIP_ENV = tuple(sorted({name for names in BILLING_ENV.values() for name in names}))
# Antigravity ignores these unless its settings select another provider (checked below), so a
# key kept for other tools is removed from the child instead of blocking the run.
ANTIGRAVITY_STRIP_ENV = STRIP_ENV + ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS",
                                     "GOOGLE_CLOUD_PROJECT", "GOOGLE_GEMINI_BASE_URL",
                                     "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_VERTEX_BASE_URL")
SUBSCRIPTION_AUTH = {"claude.ai", "oauth_token"}
API_AUTH = {"api_key", "api_key_helper", "third_party"}
AUTH_STATUS_TIMEOUT_SECONDS = 30
STATUS_ARGS = {"claude": ("auth", "status"), "codex": ("login", "status"), "antigravity": ("login", "--status")}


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


def _codex_findings(path):
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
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


def billing_findings(provider, *, env, user_home, project=None):
    """Names of settings that could bill outside the subscription; empty when none is known."""
    found = [name for name in BILLING_ENV.get(provider, ()) if name in env]
    if provider == "claude":
        data = claude_settings(env, user_home)
        if data is None:
            return found + ["claude_settings_unreadable"]
        settings_env = data.get("env") if isinstance(data.get("env"), dict) else {}
        found += [f"settings.env.{name}" for name in BILLING_ENV["claude"] if name in settings_env]
        if data.get("apiKeyHelper"):
            found.append("settings.apiKeyHelper")
    elif provider == "codex":
        found += _codex_findings(Path(env.get("CODEX_HOME") or Path(user_home) / ".codex") / "config.toml")
        if project is not None:  # Codex also loads the config of a trusted project
            found += ["project." + name for name in _codex_findings(Path(project) / ".codex/config.toml")]
    elif provider == "antigravity":
        data = antigravity_settings(user_home)
        if data is None:
            return found + ["antigravity_settings_unreadable"]
        # useG1Credits spends paid credits after the quota; the others select an API/Cloud account.
        found += [f"settings.{key}" for key in ("useG1Credits", "modelProvider", "customModelsConfig", "gcp")
                  if data.get(key)]
    return found


def _match_all(rule):
    """An allow rule that approves every command, write or MCP tool."""
    if not isinstance(rule, str):
        return True
    action, _, target = rule.strip().partition("(")
    target = target.rstrip(")").strip()
    if action == "unsandboxed":
        return True
    return action in {"command", "write_file", "mcp"} and target in {"", "*", "*/*", "/", "regex:.*", "regex:.+"}


def policy_findings(provider, *, env, user_home):
    """User settings that would widen the Task's permissions or model list."""
    if provider == "claude":
        data = claude_settings(env, user_home)
        return ["settings.fallbackModel"] if data and data.get("fallbackModel") else []
    if provider == "antigravity":
        data = antigravity_settings(user_home) or {}
        found = ["settings.toolPermission"] if data.get("toolPermission") == "always-proceed" else []
        permissions = data.get("permissions") if isinstance(data.get("permissions"), dict) else {}
        allow = permissions.get("allow") or []
        if not isinstance(allow, list) or any(_match_all(rule) for rule in allow):
            found.append("settings.permissions.allow")
        return found
    return []


def login_status(provider, command, run):
    """(kind, reason); kind is None, auth, billing, not_installed or unverified.

    `run(argv)` returns run_process's tuple. Only a definite "signed out" answer is `auth`:
    a timeout or an unknown answer is `unverified`, which never selects another provider.
    """
    try:
        rc, stdout, stderr, stop = run([*command, *STATUS_ARGS[provider]])
    except FileNotFoundError:
        return "not_installed", "cli_not_installed"
    except OSError:
        return "unverified", "auth_status_unavailable"
    if stop:
        return "unverified", "auth_status_timeout"
    if provider == "claude":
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
        signed_out = status.get("loggedIn") is False
        return "auth" if signed_out else "unverified", f"loggedIn={status.get('loggedIn')},authMethod={method}"
    if provider == "codex":
        text = (stdout + "\n" + stderr).lower()
        if "api key" in text:
            return "billing", "codex_api_key_login"
        if rc == 0 and "logged in using chatgpt" in text:
            return None, "chatgpt"
        return "auth" if "not logged in" in text else "unverified", "codex_not_logged_in_with_chatgpt"
    if rc == 0:
        return None, "cached_login"
    return ("auth", "antigravity_not_logged_in") if rc == 1 else ("unverified", "auth_status_failed")


def preflight(provider, command, run, *, env=None, user_home=None, project=None):
    """(kind, reason) before a model run. `command()` may raise FileNotFoundError."""
    env = os.environ if env is None else env
    user_home = user_home or Path.home()
    billing = billing_findings(provider, env=env, user_home=user_home, project=project)
    if billing:
        return "billing", ",".join(billing)
    policy = policy_findings(provider, env=env, user_home=user_home)
    if policy:
        return "policy", ",".join(policy)
    try:
        argv = command()
    except FileNotFoundError:
        return "not_installed", "cli_not_installed"
    return login_status(provider, argv, run)
