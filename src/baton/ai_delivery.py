"""One approved request to a subscription CLI, with no tools and in an empty folder (LOUNGE-WEB-001 AC-07).

Shared by the pages that ask an AI something. It imports nothing of the lounge, so it works where the lounge is not installed.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

PROVIDERS = ("codex", "claude")
# LOUNGE-WORK-001: Antigravity's login is shown and it can hold a session; it gets no skill install or setup request.
CONNECTIONS = (*PROVIDERS, "antigravity")
VERIFIED_VERSIONS = {"codex": "0.174.0", "claude": "2.1.332", "antigravity": None}
STATUS_ARGS = {"codex": ("login", "status"), "claude": ("auth", "status", "--json"), "antigravity": ("login", "--status")}
_VERSION = re.compile(r"(?<![0-9.])(\d{1,4}\.\d{1,4}\.\d{1,6})(?![0-9])")


class SetupError(Exception):
    """Fixed error code, HTTP status and safe extra fields (never raw output or exceptions)."""

    def __init__(self, code: str, status: int = 400, **extra):
        super().__init__(code)
        self.code = code
        self.status = status
        self.extra = extra


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(value) -> str:
    return _sha(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _lines(*streams: bytes) -> list[str]:
    result = []
    for stream in streams:
        if isinstance(stream, bytes):
            text = stream.decode("utf-8", errors="replace")
        elif isinstance(stream, str):
            text = stream
        else:
            continue
        result.extend(line.strip() for line in text.splitlines() if line.strip())
    return result


def parse_codex_status(returncode: int, stdout: bytes, stderr: bytes) -> tuple[str, str]:
    """Codex CLI 0.174.0 ``codex login status`` (message on stderr): ChatGPT login only."""
    kinds = set()
    for line in _lines(stdout, stderr):
        if line == "Logged in using ChatGPT":
            kinds.add("subscription")
        elif line.startswith("Logged in using an API key"):
            kinds.add("api_key")
        elif line == "Not logged in":
            kinds.add("none")
    if len(kinds) != 1:
        return "unknown", "unrecognized_output"
    kind = kinds.pop()
    if kind == "subscription" and returncode == 0:
        return "logged_in", "subscription"
    if kind == "api_key" and returncode == 0:
        return "logged_out", "non_subscription_auth"
    if kind == "none" and returncode != 0:
        return "logged_out", "not_logged_in"
    return "unknown", "unrecognized_output"


def parse_claude_status(returncode: int, stdout: bytes, stderr: bytes) -> tuple[str, str]:
    """Claude Code 2.1.332 ``claude auth status --json``: first-party claude.ai login only."""
    try:
        data = json.loads(stdout.decode("utf-8") if isinstance(stdout, bytes) else stdout)
    except (UnicodeDecodeError, ValueError, TypeError, AttributeError, RecursionError):
        return "unknown", "unrecognized_output"
    if not isinstance(data, dict) or type(data.get("loggedIn")) is not bool:
        return "unknown", "unrecognized_output"
    if data["loggedIn"] is False:
        return "logged_out", "not_logged_in"
    method, provider = data.get("authMethod"), data.get("apiProvider")
    if not isinstance(method, str):
        return "unknown", "auth_not_confirmed"
    if provider in ("bedrock", "vertex", "foundry") or method in ("api_key", "apiKey", "console"):
        return "logged_out", "non_subscription_auth"
    if method == "claude.ai" and provider == "firstParty" and returncode == 0:
        return "logged_in", "subscription"
    return "unknown", "unrecognized_output"


def parse_antigravity_status(returncode: int, stdout: bytes, stderr: bytes) -> tuple[str, str]:
    """``agy login --status`` answers with its exit code only and does not name the plan."""
    return {0: ("logged_in", "cached_login"), 1: ("logged_out", "not_logged_in")}.get(returncode, ("unknown", "command_failed"))


PARSERS = {"codex": parse_codex_status, "claude": parse_claude_status, "antigravity": parse_antigravity_status}
AI_TIMEOUT = 300.0
AI_CHECK_TIMEOUT = 30.0
AI_REPLY_LIMIT = 64 * 1024
# The only host whose isolation is established from its own offline help (Claude Code 2.1.332):
# no built-in tools, no MCP server, user customisations off (managed policy/hooks still apply), user /
# project / local settings files ignored, nobody answers a permission prompt, nothing persisted.
# Subscription login is kept (help: "Auth ... work normally"; OAuth is not a settings file).
AI_ARGS = {"claude": ("-p", "--output-format", "json", "--tools", "", "--strict-mcp-config",
                      "--no-session-persistence", "--safe-mode", "--restricted", "--disable-slash-commands",
                      "--permission-prompts", "none")}
# Each control must appear in the installed CLI's own help before anything is sent.
AI_HELP_ARGS = {"claude": ("--help",)}
AI_REQUIRED_FLAGS = {"claude": ("--print", "--output-format", "--tools", "--strict-mcp-config",
                                "--no-session-persistence", "--safe-mode", "--restricted",
                                "--disable-slash-commands", "--permission-prompts")}
# Codex 0.174.0 has no documented control that keeps the model from reading local files (the
# read-only sandbox limits writes only). Until the separate isolation assessment verifies a control,
# a Codex AI request is refused before any process starts.  Codex status and installs stay.
AI_BLOCKED_HOSTS = {"codex": "host_isolation_unsupported"}
AI_PERMISSIONS = {
    "codex": {"cli": None, "tools": "blocked", "blocked": "host_isolation_unsupported"},
    "claude": {"cli": "claude " + " ".join('""' if a == "" else a for a in AI_ARGS["claude"]), "tools": "none",
               "mcp_servers": "none", "hooks_plugins_skills": "user_disabled", "user_settings_files": "ignored",
               "permission_prompts": "denied", "managed_policy": "applies_if_present"},
}
_SECRET_ENV = re.compile(r"KEY|TOKEN|SECRET|PASSW|CREDENTIAL|COOKIE|AUTH|SESSION", re.I)


def _flag_present(text: str, flag: str) -> bool:
    return re.search(r"(?<![\w-])" + re.escape(flag) + r"(?![\w-])", text) is not None


def child_env_remove(env) -> tuple[str, ...]:
    """Variables the CLI child (and every pre-delivery check) does not inherit: both hosts'
    billing variables (``subscription.strip_env``) and any secret-looking name.  The CLI's own
    subscription channel (``CODEX_HOME``/``CLAUDE_CONFIG_DIR`` and its stored login) is kept."""
    from .subscription import strip_env
    return tuple(sorted(set(strip_env()) | {name for name in env if _SECRET_ENV.search(name)}))


def _config_revision(host: str, env, user_home) -> str:
    """Hash of the host's own billing-relevant config file, so a change after the preview is seen."""
    if host == "claude":
        path = Path(env.get("CLAUDE_CONFIG_DIR") or Path(user_home) / ".claude") / "settings.json"
    else:
        path = Path(env.get("CODEX_HOME") or Path(user_home) / ".codex") / "config.toml"
    try:
        return _sha(path.read_bytes()) if path.is_file() else "absent"
    except OSError:
        return "unreadable"


def _default_ai_run(argv, cwd, input_text, timeout, env_remove):
    """The existing trusted process runner (capped streams, timeout, whole process tree ended)."""
    from .execution import run_process
    return run_process(argv, cwd, input_text, timeout, lambda: None, env_remove=env_remove)


def _default_ai_resolve(host):
    """The existing quota-window resolution of each subscription CLI (Codex via node + codex.js)."""
    if host == "antigravity":
        from .cli_providers import AntigravityCLIProvider
        try:
            return AntigravityCLIProvider()._command()
        except FileNotFoundError:
            return None
    from .quota_window import _resolve
    return _resolve(host, shutil.which)


def _codex_reply(stdout: str) -> tuple[str | None, str | None]:
    """Last agent message of a completed ``codex exec --json`` turn, else a fixed code."""
    text, completed, failed = None, False, False
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "turn.completed":
            completed = True
        elif kind in ("error", "turn.failed"):
            failed = True
        item = event.get("item")
        if kind == "item.completed" and isinstance(item, dict) and item.get("type") == "agent_message" \
                and isinstance(item.get("text"), str):
            text = item["text"]
    if failed:
        return None, "cli_reported_error"
    if not completed or text is None:
        return None, "reply_unrecognized"
    return text, None


def _claude_reply(stdout: str) -> tuple[str | None, str | None]:
    """``result`` of ``claude -p --output-format json``, else a fixed code."""
    try:
        data = json.loads(stdout)
    except ValueError:
        return None, "reply_unrecognized"
    if not isinstance(data, dict):
        return None, "reply_unrecognized"
    if data.get("is_error") is True:
        return None, "cli_reported_error"
    if not isinstance(data.get("result"), str):
        return None, "reply_unrecognized"
    return data["result"], None


def _text(value) -> str:
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value or "")


class AiDelivery:
    """Deliver one approved request to the chosen host and return its reply text only.

    ``check`` runs immediately before each delivery (and for the preview) with the same resolved
    executable, environment and config the child gets: the shared subscription-only billing rule
    (``subscription.billing_findings``), the CLI's version, its own help for every isolation
    control, and its auth status (``subscription.login_status`` and the lounge parser).  Any
    unknown refuses the request before the prompt is sent.  The CLI runs in an empty temporary
    folder with no tools; BATON alone validates the proposal and writes the approved file.
    """

    def __init__(self, *, run=None, resolve=None, timeout: float = AI_TIMEOUT, env=None, user_home=None,
                 clock=time.time):
        self.run = run or _default_ai_run
        self.resolve = resolve or _default_ai_resolve
        self.timeout = timeout
        self.env = os.environ if env is None else env
        self.user_home = Path(user_home) if user_home else Path.home()
        self.clock = clock

    @staticmethod
    def argv(host: str, command: list[str]) -> list[str]:
        if host not in AI_ARGS:
            raise SetupError(AI_BLOCKED_HOSTS.get(host, "host_unsupported"), 409)
        return [*command, *AI_ARGS[host]]

    def env_remove(self) -> tuple[str, ...]:
        return child_env_remove(self.env)

    def check(self, host: str) -> dict:
        """Offline pre-delivery check; never sends a prompt or a quota ping.  Only names and fixed
        codes are kept (no output text, no environment or settings values)."""
        from .subscription import billing_findings, login_status
        result = {"host": host, "ok": False, "error": None, "findings": [], "executable": None, "launch": None,
                  "version": None, "verified_version": VERIFIED_VERSIONS.get(host), "version_matches": False,
                  "config_revision": None, "checked_at": self.clock(), "fingerprint": None}
        if host in AI_BLOCKED_HOSTS:
            return {**result, "error": AI_BLOCKED_HOSTS[host]}
        if host not in AI_ARGS:
            return {**result, "error": "host_unsupported"}
        try:
            command = self.resolve(host)
        except (OSError, ValueError):
            command = None
        if not command:
            return {**result, "error": "cli_not_found"}
        command = [str(part) for part in command]
        result.update(executable=command[-1], launch=command,
                      config_revision=_config_revision(host, self.env, self.user_home))
        findings = billing_findings(host, env=self.env, user_home=self.user_home)
        if findings:
            return {**result, "error": "billing_blocked", "findings": findings}
        remove = self.env_remove()
        try:
            with tempfile.TemporaryDirectory(prefix="baton-lounge-check-") as scratch:
                def run(args):
                    return self.run([*command, *args], Path(scratch), None, AI_CHECK_TIMEOUT, remove)
                code, out, err, stop = run(["--version"])
                found = _VERSION.search(" ".join(_lines(_text(out), _text(err)))) if code == 0 and not stop else None
                if not found:
                    return {**result, "error": "cli_version_unknown"}
                result.update(version=found.group(1), version_matches=found.group(1) == VERIFIED_VERSIONS[host])
                code, out, err, stop = run(list(AI_HELP_ARGS[host]))
                if stop or code != 0:
                    return {**result, "error": "cli_controls_unknown"}
                missing = [flag for flag in AI_REQUIRED_FLAGS[host] if not _flag_present(_text(out) + _text(err), flag)]
                if missing:
                    return {**result, "error": "cli_controls_unsupported", "findings": missing}
                code, out, err, stop = run(list(STATUS_ARGS[host]))
                blocking, _reason = login_status(host, command, lambda argv: (code, _text(out), _text(err), stop))
        except FileNotFoundError:
            return {**result, "error": "cli_not_found"}
        except (OSError, ValueError, subprocess.SubprocessError):
            return {**result, "error": "cli_check_failed"}
        state, _why = PARSERS[host](code, _text(out), _text(err)) if not stop else ("unknown", "timeout")
        if blocking == "billing" or (state == "logged_out" and _why == "non_subscription_auth"):
            return {**result, "error": "billing_blocked", "findings": ["auth_status"]}
        if blocking or state != "logged_in":
            return {**result, "error": "auth_not_confirmed"}
        result["ok"] = True
        result["fingerprint"] = _canonical({k: result[k] for k in ("host", "launch", "version", "config_revision")})
        return result

    @staticmethod
    def public(check: dict) -> dict:
        """What the page and the operation record show: no launch list, only names and codes."""
        return {k: check.get(k) for k in ("host", "ok", "error", "findings", "executable", "version",
                                         "verified_version", "version_matches", "checked_at")}

    def deliver(self, host: str, prompt: str, approved: str | None = None) -> dict:
        """Check, then (only if the check passes and matches the approved one) run the CLI once."""
        check = self.check(host)
        outcome = {"status": "failed", "error": None, "text": None, "delivered": False, "check": self.public(check)}
        if not check["ok"]:
            return {**outcome, "error": check["error"]}
        if approved is not None and check["fingerprint"] != approved:
            return {**outcome, "error": "host_changed"}
        with tempfile.TemporaryDirectory(prefix="baton-lounge-ai-") as scratch:
            try:
                outcome["delivered"] = True
                code, out, _err, stop = self.run(self.argv(host, check["launch"]), Path(scratch), prompt,
                                                 self.timeout, self.env_remove())
            except FileNotFoundError:
                return {**outcome, "delivered": False, "error": "cli_not_found"}
            except (OSError, ValueError, subprocess.SubprocessError):
                return {**outcome, "error": "cli_failed"}
        if stop:
            return {**outcome, "error": "timeout" if stop == "timeout" else "cli_stopped"}
        text, error = (_codex_reply if host == "codex" else _claude_reply)(_text(out))
        if code != 0:
            return {**outcome, "error": error if error == "cli_reported_error" else "cli_failed"}
        if text is None:
            return {**outcome, "error": error}
        return {**outcome, "status": "completed", "text": text[:AI_REPLY_LIMIT]}
