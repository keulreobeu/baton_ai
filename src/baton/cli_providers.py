"""Claude Code and Antigravity adapters: the official, unmodified CLIs with the user's own login.

Both get a narrow permission set (PROVIDER-001 REQ-03): file edits inside the Task worktree, no
shell or MCP for Claude, sandboxed and never blanket-approved for Antigravity. BATON runs the
tests. Neither adapter reads tokens or asks for the remaining quota.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import uuid

from .auto_review import READ_ONLY
from .execution import (LINGER_SECONDS, ExecutionResult, RunRequest, StopCheck, _usage, classify_run, redact, run_process, run_prompt)
from .quota_wait import parse_reset
from .subscription import AUTH_STATUS_TIMEOUT_SECONDS, preflight, strip_env

FILE_ONLY = ("Edit files with your file tools only. Do not run shell commands, tests or git; "
             "the harness runs the declared validation after you finish.")


class _CLIProvider:
    name = binary = title = ""
    shim: tuple[str, ...] = ()  # native program or Node script behind an npm .cmd shim

    def _command(self) -> list[str]:
        found = shutil.which(self.binary)
        if not found:
            raise FileNotFoundError(self.binary)
        if Path(found).suffix.lower() not in {".cmd", ".bat"}:
            return [found]
        # cmd.exe would reinterpret the arguments, so the shim's own target is started instead.
        for relative in self.shim:
            target = Path(found).parent / relative
            if target.is_file():
                if target.suffix != ".js":
                    return [str(target)]
                node = shutil.which("node")
                if node:
                    return [node, str(target)]
        raise FileNotFoundError(self.binary)

    def availability(self) -> dict:
        try:
            rc, _, _, stopped = run_process([*self._command(), "--version"], Path.cwd(), None, 10, lambda: None,
                                            env_remove=strip_env(self.name))
            return {"provider": self.name, "available": rc == 0 and not stopped, "authentication": "unverified"}
        except OSError:
            return {"provider": self.name, "available": False, "reason": "not_installed"}

    def preflight(self, cwd: Path, should_stop: StopCheck):
        return preflight(self.name, self._command,
                         lambda argv: run_process(argv, cwd, None, AUTH_STATUS_TIMEOUT_SECONDS, should_stop,
                                                  env_remove=strip_env(self.name)), project=cwd)

    def _argv(self, request, sandbox):
        raise NotImplementedError

    def _input(self, prompt):
        return prompt

    def _final(self, record):
        """The final payload held by one parsed stdout line, or None."""
        raise NotImplementedError

    def _outcome(self, payload) -> tuple[bool, str, str]:
        """(succeeded, text, the error the CLI itself reported) of the final payload, which is empty without one."""
        raise NotImplementedError

    def execute(self, request: RunRequest, should_stop: StopCheck) -> ExecutionResult:
        sandbox = request.sandbox
        if sandbox not in {"read-only", "workspace-write"}:
            return ExecutionResult("error", "permission", summary="Unsupported sandbox policy.")
        finals, problems = [], []

        def line(text):
            try:
                record = json.loads(text)
            except ValueError:
                return  # a notice before the result is not the result
            final = self._final(record)
            if final is not None:
                finals.append(final)
        try:
            prompt = run_prompt(request.objective, request.context, request.objective_mode) + "\n\n" + (READ_ONLY if request.review else FILE_ONLY)
            rc, _, stderr, stop = run_process([*self._command(), *self._argv(request, sandbox)], request.cwd, self._input(prompt),
                                              request.timeout_seconds, should_stop,
                                              env_remove=strip_env(self.name), on_stdout_line=line,
                                              on_stream_error=problems.append, linger=LINGER_SECONDS)
        except (OSError, ValueError, TypeError) as exc:
            missing = isinstance(exc, FileNotFoundError)
            return ExecutionResult("error", "not_installed" if missing else "unknown", summary=f"{self.title} process could not be started.")
        payload = finals[-1] if finals else {}
        result = ExecutionResult(events=[{"type": self.name + ".result"} for _ in finals[:1]])
        session = payload.get("session_id") or payload.get("conversation_id")
        if isinstance(session, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", session):
            result.session_id = session
        result.usage = _usage(payload.get("usage"))
        succeeded, text, diagnostic = self._outcome(payload)
        if stop:
            result.status, result.error = "error", stop
            result.summary = f"{self.title} execution stopped: " + redact(stop)
        elif succeeded and rc == 0 and len(finals) == 1 and not problems:
            result.summary = redact(text)
        else:
            # A final result without an error of its own is uncertain, whatever stderr says.
            kind = classify_run(diagnostic, stderr) if diagnostic or not payload else "unknown"
            result.status, result.error = "error", kind
            result.summary = f"{self.title} execution failed: " + kind
            if kind == "quota":
                result.reset_at = parse_reset(diagnostic)
        observed = bool(result.usage)
        if observed and request.usage_sink:
            try:
                request.usage_sink({"event_id": uuid.uuid4().hex, "provider": self.name,
                                 "accounting_semantics": "unknown", "request_local_id": "turn-1",
                                 "provider_session_id": result.session_id, "usage": result.usage})
            except Exception:
                observed = False
        # Usage of these CLIs is recorded but never claimed as complete accounting.
        result.measurement = {"coverage_state": "partial" if observed else "unavailable", "flags": [],
                              "source_version": None}
        return result


class ClaudeCLIProvider(_CLIProvider):
    name = binary = "claude"
    title = "Claude"
    shim = ("node_modules/@anthropic-ai/claude-code/bin/claude.exe", "node_modules/@anthropic-ai/claude-code/cli.js")

    def _argv(self, request, sandbox):
        # Never --bare (API key only), --fallback-model or a permission bypass. Project settings
        # are not loaded: a worktree must not bring its own hooks, MCP servers or base URL.
        write = sandbox == "workspace-write"
        argv = ["-p", "--output-format", "json", "--tools", "Read,Edit,Write,Glob,Grep" if write else "Read,Glob,Grep",
                "--disallowedTools", "mcp__*", "--strict-mcp-config", "--setting-sources", "user",
                "--permission-mode", "acceptEdits" if write else "dontAsk", "--no-session-persistence"]
        if request.model: argv += ["--model", request.model]
        if request.effort: argv += ["--effort", request.effort]
        return argv

    def _final(self, record):
        if isinstance(record, list):  # a user's verbose setting returns every message
            record = next((r for r in reversed(record) if isinstance(r, dict) and r.get("type") == "result"), None)
        return record if isinstance(record, dict) and record.get("type") == "result" else None

    def _outcome(self, payload):
        text = payload.get("result") if isinstance(payload.get("result"), str) else ""
        # subtype can say "success" on an API error, so is_error must be explicitly false.
        succeeded = payload.get("is_error") is False and payload.get("subtype") == "success"
        return succeeded, text, text if payload.get("is_error") is True else ""


class AntigravityCLIProvider(_CLIProvider):
    name = "antigravity"
    binary = "agy"
    title = "Antigravity"

    def _argv(self, request, sandbox):
        # The prompt goes through stdin: Windows limits a command line to 32K characters.
        argv = ["--input-format", "stream-json", "--output-format", "stream-json", "--sandbox",
                "--mode", "accept-edits" if sandbox == "workspace-write" else "plan"]
        if request.model: argv += ["--model", request.model]
        if request.effort: argv += ["--effort", request.effort]
        return argv

    def _input(self, prompt):
        return json.dumps({"event": "user", "message": {"content": prompt}}, ensure_ascii=False) + "\n"

    def _final(self, record):
        if isinstance(record, dict) and record.get("event") == "result" and isinstance(record.get("result"), dict):
            return record["result"]
        return None

    def _outcome(self, payload):
        text = payload.get("response") if isinstance(payload.get("response"), str) else ""
        error = payload.get("error") if isinstance(payload.get("error"), str) else ""
        # Exit 0 also covers cancelled and waiting turns; only SUCCESS is a finished one.
        succeeded = payload.get("status") == "SUCCESS" and not error
        return succeeded, text, error if payload.get("status") == "ERROR" else ""


# How each CLI's token counts read (SWAP-001 AC-01). The totals and their checks are observability's.
def claude_usage(raw):
    read = {"input_uncached": raw.get("input_tokens"), "cache_read": raw.get("cache_read_input_tokens"),
            "cache_write": raw.get("cache_creation_input_tokens")}
    return {**read, "input_total": None if None in read.values() else sum(read.values())}


def antigravity_usage(raw):
    # agy 1.6.4 reported more cache reads than input in a real run: they are counted beside the
    # input, and its total_tokens leaves them out. Thinking is part of output.
    fresh, cached = raw.get("input_tokens"), raw.get("cache_read_tokens")
    return {"input_uncached": fresh, "cache_read": cached, "reasoning_output": raw.get("thinking_tokens"),
            "input_total": None if None in (fresh, cached) else fresh + cached}
