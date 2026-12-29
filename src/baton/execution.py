"""Bounded execution adapters; no credentials or paid-provider bypasses live here."""
from __future__ import annotations

from dataclasses import dataclass, field
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable

MAX_OUTPUT = 128 * 1024
MAX_TIMEOUT = 3600
StopCheck = Callable[[], str | None]
# A used-up subscription window only; request-rate, token and spend limits are not one.
_PLAN_LIMIT = re.compile(r"\bhit your (?:(?:session|weekly|5-hour|opus|sonnet|haiku|fable) )?(?:usage )?limit\b(?! (?:of|for)\b)")
_AUTH_FAILURE = re.compile(r"\b401\b|(?<!proxy )authentication(?:[ _](?:required|error|failed|expired))")


def redact(value: str) -> str:
    """Remove credential-shaped values before retaining bounded diagnostic text."""
    value = re.sub(r"-----BEGIN [^-]*PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|$)",
                   "[REDACTED]", str(value), flags=re.S)
    value = re.sub(r"(?i)\bBearer\s+[^\s\"'<>]+", "Bearer [REDACTED]", value)
    value = re.sub(r"(?i)([\"']?(?:api[_-]?key|service[_-]?key|access[_-]?token|refresh[_-]?token|"
                   r"password|secret|authorization|csrf[_-]?token)[\"']?\s*[:=]\s*[\"']?)[^\s\"'&,;<>]+",
                   r"\1[REDACTED]", value)
    value = re.sub(r"\b(?:sk-[A-Za-z0-9_-]{8,}|hf_[A-Za-z0-9]{8,}|gh[pousr]_[A-Za-z0-9_]{8,}|"
                   r"github_pat_[A-Za-z0-9_]{8,}|AKIA[A-Z0-9]{16}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)",
                   "[REDACTED]", value)
    return value[:MAX_OUTPUT]


def classify_error(value: str) -> str:
    """A generic HTTP 429 is transient rate limiting, never quota exhaustion."""
    text = value.lower()
    if any(marker in text for marker in ("insufficient_quota", "quota_exceeded", "quota exhausted",
            "quota has been exceeded", "exceeded your current quota", "usage limit reached", "hit your usage limit",
            "usage_limit_reached", "credit balance is too low", "out of credits", "quota exceeded",
            "quota reached")) or _PLAN_LIMIT.search(text):
        return "quota"
    if _AUTH_FAILURE.search(text) or any(marker in text for marker in ("unauthorized", "not logged in",
            "login required", "invalid_api_key", "please log in")):
        return "auth"
    if any(marker in text for marker in ("permission denied", "access is denied", "sandbox denied",
            "operation not permitted", "403", "forbidden")):
        return "permission"
    if any(marker in text for marker in ("429", "rate limit", "rate_limit", "too many requests",
            "overloaded", "temporarily limiting requests", "resource_exhausted")):
        return "rate_limit"
    if any(marker in text for marker in ("connection refused", "connection reset", "network",
            "timed out", "dns", "failed to connect", "connection error")):
        return "network"
    return "unknown"


def classify_run(reported: str, stderr: str) -> str:
    """Error kind of a provider-chain run (PROVIDER-001 AC-07).

    `quota` and `auth` select another provider, so only the error the CLI itself reported may
    produce them. stderr also carries warnings of hooks and MCP servers. A paid-credit or
    spending limit is not a used-up subscription window and stops as unknown.
    """
    kind = classify_error(reported) if reported else "unknown"
    if kind == "quota" and re.search(r"credit balance|out of credits|spend(?:ing)? limit", reported.lower()):
        return "unknown"
    if kind == "unknown":
        kind = classify_error(stderr)
        return "unknown" if kind in {"quota", "auth"} else kind
    return kind


# Codex on Windows starts a sandbox helper that can hold the output open for minutes after the answer.
LINGER_SECONDS = 5


class _WindowsJob:
    """Kill-on-close kernel job also covers children whose original parent exits.

    Made before the program, which starts suspended and runs only after `start` put it in the job:
    a child it started earlier than that would stay outside and outlive it.
    """
    SUSPENDED = 0x4  # CREATE_SUSPENDED

    def __init__(self):
        self.handle = None
        if os.name != "nt":
            return
        import ctypes
        from ctypes import wintypes

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", ctypes.c_uint64 * 6),
                        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateJobObjectW.restype = wintypes.HANDLE
        self.kernel.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        self.kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        self.kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.resume = ctypes.WinDLL("ntdll").NtResumeProcess  # Popen keeps no thread handle for ResumeThread
        self.resume.argtypes, self.resume.restype = [wintypes.HANDLE], ctypes.c_long
        handle = self.kernel.CreateJobObjectW(None, None)
        if not handle:
            return
        limits = Extended()
        limits.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.kernel.SetInformationJobObject(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            self.kernel.CloseHandle(handle)
            return
        self.handle = handle

    def start(self, process):
        if os.name != "nt":
            return
        if self.handle and not self.kernel.AssignProcessToJobObject(self.handle, int(process._handle)):
            self.close()  # without a job, _kill_tree uses taskkill
        status = self.resume(int(process._handle))
        if status < 0:
            raise OSError("the program could not be started: NTSTATUS 0x%08X" % (status & 0xFFFFFFFF))

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def _kill_tree(process: subprocess.Popen, job=None) -> None:
    if os.name == "nt":
        if job and job.handle:
            job.close()
        else:
            try:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                               capture_output=True, timeout=2, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if process.poll() is None:
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def run_process(argv, cwd: Path, input_text: str | None, timeout: float,
                should_stop: StopCheck, *, env_overrides=None, env_remove=(), on_stdout_line=None,
                on_stream_error=None, linger=None) -> tuple[int, str, str, str | None]:
    """Drain capped streams concurrently and terminate the entire subprocess group.

    With `linger`, a helper that keeps the output open that many seconds after the program itself
    has ended is ended too, and the result counts. Without it the wait lasts until `timeout`.
    """
    timeout = min(MAX_TIMEOUT, max(0.05, float(timeout)))
    stop = should_stop()
    if stop:
        return -1, "", "", stop
    options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | _WindowsJob.SUSPENDED} if os.name == "nt" else {"start_new_session": True}
    environment = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", PYTEST_ADDOPTS="", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    environment.update(env_overrides or {})
    for name in env_remove:  # absent, not empty: an empty value can still select a billing path
        environment.pop(name, None)
    job, process = _WindowsJob(), None
    try:
        process = subprocess.Popen(list(argv), cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, shell=False, env=environment, **options)
        job.start(process)
    except BaseException:
        if process is not None: process.kill()  # never leave a suspended program behind
        job.close()
        raise
    captured = [bytearray(), bytearray()]
    pending, given_up = bytearray(), threading.Event()

    def problem(code):
        if on_stream_error:
            try: on_stream_error(code)
            except Exception: pass

    def emit(line):
        if on_stdout_line:
            try: on_stdout_line(line.decode("utf-8", "strict"))
            except UnicodeError: problem("malformed_json")
            except Exception: problem("collector_failed")

    def drain(stream, bucket, observe=False):
        dropping = False
        try:
            while True:
                chunk = stream.read1(8192)
                if not chunk:
                    break
                if given_up.is_set(): break  # the result was already taken
                if observe and on_stdout_line:
                    for part in chunk.splitlines(keepends=True):
                        # Split on LF only: JSON strings may contain escaped newlines,
                        # and a UTF-8 character may straddle two received chunks.
                        pending.extend(part if not dropping else b"")
                        if len(pending) > 1024 * 1024:
                            pending.clear(); dropping = True; problem("line_overflow")
                        if part.endswith(b"\n"):
                            if not dropping and pending.strip(): emit(bytes(pending))
                            pending.clear(); dropping = False
                if len(bucket) + len(chunk) <= MAX_OUTPUT:
                    bucket.extend(chunk)
                else:
                    # Preserve thread-start metadata and final completion/usage,
                    # even when intermediate command output is very large.
                    half = MAX_OUTPUT // 2
                    bucket[:] = bucket[:half] + (bucket[half:] + chunk)[-half:]
            if observe and pending and not dropping and not given_up.is_set():
                emit(bytes(pending))
        except (OSError, ValueError):
            if observe: problem("collector_failed")
        finally:
            stream.close()

    def feed():
        try:
            if input_text is not None:
                process.stdin.write(input_text.encode("utf-8"))
            process.stdin.close()
        except (BrokenPipeError, OSError, ValueError):
            pass

    readers = [threading.Thread(target=drain, args=(process.stdout, captured[0], True), daemon=True),
               threading.Thread(target=drain, args=(process.stderr, captured[1]), daemon=True)]
    writer = threading.Thread(target=feed, daemon=True)
    for thread in [*readers, writer]:
        thread.start()
    started = time.monotonic()
    reason = ended = None
    try:
        while process.poll() is None or any(thread.is_alive() for thread in readers):
            if linger is not None and process.poll() is not None:
                ended = ended or time.monotonic()
                if time.monotonic() - ended >= linger:
                    _kill_tree(process, job)
                    break
            reason = should_stop()
            if ended is not None and reason == "timeout": reason = None  # the answer came in time
            if not reason and ended is None and time.monotonic() - started >= timeout:
                reason = "timeout"
            if reason:
                _kill_tree(process, job)
                break
            time.sleep(0.03)
    finally:
        if process.poll() is None:
            _kill_tree(process, job)
        job.close()
        for thread in [*readers, writer]:
            thread.join(timeout=1)
        given_up.set()
        # A helper that survived still holds the output: the last line may lack its line end.
        if ended is not None and readers[0].is_alive() and pending.strip(): emit(bytes(pending))
    return process.returncode, captured[0].decode("utf-8", "replace"), captured[1].decode("utf-8", "replace"), reason


@dataclass
class ExecutionResult:
    status: str = "success"
    error: str | None = None
    session_id: str | None = None
    usage: dict | None = None
    summary: str = ""
    events: list[dict] = field(default_factory=list)
    usage_observations: list[dict] = field(default_factory=list)
    measurement: dict | None = None
    reset_at: float | None = None  # when the CLI said its subscription window opens again


@dataclass(frozen=True)
class RunRequest:
    """One model run, with every value an adapter may use under its own name (SWAP-001 AC-02)."""
    objective: str = ""
    context: str = ""
    cwd: Path = field(default_factory=Path.cwd)
    sandbox: str = "workspace-write"
    timeout_seconds: float = 600
    model: str | None = None
    effort: str | None = None
    review: bool = False  # read-only role: reviewer or R&D critic
    attempt: int = 1
    fallback: bool = False
    session_id: str | None = None
    objective_mode: str = "repeat"
    listed: bool = False  # the run comes from `providers`: Codex errors then need the CLI's own message
    usage_sink: Callable[[dict], object] | None = None
    mock_outcomes: object = ("success",)
    draft: dict = field(default_factory=dict)  # GMS only: what its bounded draft request may contain

    @classmethod
    def from_task(cls, task: dict, context: str, cwd: Path, **values) -> "RunRequest":
        """The Task's own settings; `values` are the decisions of this one run."""
        settings = task.get("execution", {})
        draft = {"task_id": task.get("id", task.get("task_id")), "context_files": task.get("context_files", []),
                 "acceptance_criteria": task.get("acceptance_criteria", task.get("acs", [])),
                 **{key: settings[key] for key in ("difficulty", "model", "max_output_tokens") if key in settings}}
        taken = {key: settings[key] for key in ("sandbox", "timeout_seconds", "objective_mode", "mock_outcomes", "session_id") if key in settings}
        return cls(**{"objective": task.get("objective", ""), "context": context, "cwd": cwd, **taken,
                      "listed": bool(settings.get("providers")), "draft": draft, **values})


def _usage(value) -> dict | None:
    if not isinstance(value, dict):
        return None
    safe = {key: count for key, count in value.items()
            if key in {"input_tokens", "output_tokens", "cached_input_tokens", "total_tokens", "reasoning_output_tokens",
                       "cache_read_input_tokens", "cache_creation_input_tokens", "cache_read_tokens", "thinking_tokens"}
            and type(count) is int and count >= 0}
    return safe or None


def codex_usage(raw):
    """Codex counts cached tokens inside its input."""
    total, cached, written = raw.get("input_tokens"), raw.get("cached_input_tokens"), raw.get("cache_write_input_tokens")
    return {"input_total": total, "cache_read": cached, "cache_write": written,
            "input_uncached": None if None in (total, cached) else total - cached - (written or 0)}


class CodexCLIProvider:
    title = "Codex"

    def __init__(self, binary: str = "codex", model: str | None = None):
        self.binary, self.model = binary, model

    def _command(self) -> list[str]:
        binary = shutil.which(self.binary) or self.binary
        if self.binary == "codex" and os.name == "nt":
            installed = Path(os.environ.get("APPDATA", "")) / "npm/codex.cmd"
            if installed.is_file():
                binary = str(installed)
        if Path(binary).suffix.lower() in {".cmd", ".bat"}:
            script = Path(binary).parent / "node_modules/@openai/codex/bin/codex.js"
            node = shutil.which("node")
            if not script.is_file() or not node:
                raise FileNotFoundError("Codex executable is unavailable")
            return [node, str(script)]
        return [str(binary)]

    def availability(self) -> dict:
        from .subscription import strip_env
        try:
            rc, _, _, stopped = run_process([*self._command(), "--help"], Path.cwd(), None, 10, lambda: None, env_remove=strip_env("codex"))
            return {"provider": "codex", "available": rc == 0 and not stopped,
                    "authentication": "unverified", "model": self.model}
        except OSError:
            return {"provider": "codex", "available": False, "reason": "not_installed"}

    def preflight(self, cwd: Path, should_stop: StopCheck):
        from .subscription import AUTH_STATUS_TIMEOUT_SECONDS, preflight, strip_env
        return preflight("codex", self._command,
                         lambda argv: run_process(argv, cwd, None, AUTH_STATUS_TIMEOUT_SECONDS, should_stop,
                                                  env_remove=strip_env("codex")), project=cwd)

    def execute(self, request: RunRequest, should_stop: StopCheck) -> ExecutionResult:
        cwd, sandbox = request.cwd, request.sandbox
        if sandbox not in {"read-only", "workspace-write"}:
            return ExecutionResult("error", "permission", summary="Unsupported sandbox policy.")
        try:
            command = self._command()
            from .observability import CodexUsageCollector
            from .subscription import strip_env
            model, effort = request.model or self.model, request.effort
            options = ["-c", f'model_reasoning_effort="{effort}"'] if effort else []
            version_code, version_text, _, version_stop = run_process([*command, "--version"], cwd, None, 10, should_stop, env_remove=strip_env("codex"))
            match = re.fullmatch(r"codex-cli ([0-9]+\.[0-9]+\.[0-9]+)\s*", version_text) if version_code == 0 and not version_stop else None
            collector = CodexUsageCollector(match[1] if match else None, request.usage_sink)
            session = request.session_id
            if session:
                if not isinstance(session, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", session):
                    return ExecutionResult("error", "permission", summary="Invalid resume session identifier.")
                code, help_text, _, _ = run_process([*command, "exec", "resume", "--help"], cwd, None, 10, should_stop, env_remove=strip_env("codex"))
                if code != 0 or "--json" not in help_text:
                    return ExecutionResult("error", "unknown", summary="Installed Codex does not support safe JSON resume.")
                # Resume lacks --sandbox/--cd in supported releases. Root config and cwd
                # preserve the requested sandbox without unsupported resume flags.
                if request.model:
                    options += ["-c", f'model="{model}"']
                argv = [*command, "-c", f'sandbox_mode="{sandbox}"', *options, "exec", "resume", "--json", session, "-"]
            else:
                argv = [*command, "exec", "--json", "--sandbox", sandbox, "--cd", str(cwd), "--color", "never", *options]
                if model:
                    argv.extend(["--model", model])
                argv.append("-")
            prompt = run_prompt(request.objective, request.context, request.objective_mode)
            rc, stdout, stderr, stop = run_process(argv, cwd, prompt, request.timeout_seconds, should_stop,
                                                  env_remove=strip_env("codex"), on_stdout_line=collector.line, on_stream_error=collector.problem,
                                                  linger=LINGER_SECONDS)
        except (OSError, ValueError, TypeError) as exc:
            missing = isinstance(exc, FileNotFoundError) and request.listed
            return ExecutionResult("error", "not_installed" if missing else "unknown", summary="Codex process could not be started.")
        result = ExecutionResult()
        failed = False
        completed = False
        error_parts = [stderr]
        for line in stdout.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            kind = event.get("type", "")
            if not isinstance(kind, str):
                continue
            if kind == "thread.started":
                identifier = event.get("thread_id")
                if isinstance(identifier, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", identifier):
                    result.session_id = identifier
            if kind == "turn.completed":
                completed = True
                result.usage = _usage(event.get("usage"))
            if kind in {"error", "turn.failed"}:
                failed = True
                error_parts.append(json.dumps(event))
            item = event.get("item", {})
            if kind == "item.completed" and isinstance(item, dict) and item.get("type") == "agent_message":
                result.summary = redact(str(item.get("text", "")))
            if len(result.events) < 100 and re.fullmatch(r"[A-Za-z_.]{1,60}", kind):
                result.events.append({"type": kind})
        if stop:
            result.status, result.error, result.summary = "error", stop, "Codex execution stopped: " + redact(stop)
        elif rc != 0 or failed:
            result.status, result.error = "error", (
                classify_run("\n".join(error_parts[1:]), stderr) if request.listed else
                classify_error("\n".join(error_parts)))
            result.summary = "Codex execution failed: " + result.error
            if result.error == "quota" and request.listed:
                from .quota_wait import parse_reset
                result.reset_at = parse_reset("\n".join(error_parts[1:]))
        elif not completed:
            result.status, result.error, result.summary = "error", "unknown", "Codex produced no completed turn."
        # The bounded diagnostic stream can lose middle lines; usage never comes
        # from reparsing that truncated buffer. Keep the compatibility last-usage field.
        result.session_id = collector.session_id or result.session_id
        result.usage_observations = collector.observations
        result.measurement = collector.measurement(bool(stop) or rc != 0)
        if collector.finished:
            result.usage = _usage(collector.observations[-1]["usage"]) if collector.observations else result.usage
            if not completed and rc == 0 and not stop and not collector.failed:
                result.status, result.error = "success", None
        if collector.failed and result.status == "success":
            result.status, result.error, result.summary = "error", "unknown", "Codex reported a failed turn."
        return result


def run_prompt(objective, context, mode="repeat") -> str:
    """Opt-in deduplication only for the exact trusted pack_context prefix."""
    if mode not in ("repeat", "once"):
        raise ValueError("invalid_objective_mode")
    objective = str(objective)
    packed_prefix = "Task specification (trusted local operator input):\n\n" + objective + "\n\nAcceptance criteria:"
    if mode == "once" and context.startswith(packed_prefix):
        return redact(context)
    return redact(objective + "\n\n" + context)


class MockProvider:
    external_calls = False  # the only providers that may lack a preflight say so themselves

    def availability(self) -> dict:
        return {"provider": "mock", "available": True, "external_calls": False}

    def execute(self, request: RunRequest, should_stop: StopCheck) -> ExecutionResult:
        if reason := should_stop():
            return ExecutionResult("error", reason, summary="Mock execution stopped.")
        outcomes = request.mock_outcomes
        if not isinstance(outcomes, (list, tuple)) or not outcomes:
            outcomes = ["success"]
        index = max(0, int(request.attempt) - 1)
        outcome = outcomes[min(index, len(outcomes) - 1)]
        if request.fallback:
            outcome = "success"
        if outcome == "success":
            return ExecutionResult(summary="Offline mock completed.", usage={"input_tokens": 0, "output_tokens": 0},
                                   events=[{"type": "mock.completed"}])
        error = outcome if outcome in {"quota", "rate_limit", "auth", "network", "permission"} else "unknown"
        return ExecutionResult("error", error, summary="Offline mock outcome: " + error)


def _load_gms():
    from .gms_work import LocalGMSWork, prepare_work
    from .gms_budget import GMSBudgetError
    return LocalGMSWork, prepare_work, GMSBudgetError


class GMSProvider:
    def __init__(self, port: int = 8786, scratch: Path | None = None):
        self.port, self.scratch = port, scratch

    def availability(self) -> dict:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            connection.request("GET", "/api/gms/state", headers={"Origin": f"http://127.0.0.1:{self.port}"})
            response = connection.getresponse()
            state = json.loads(response.read(MAX_OUTPUT))
            policy = state.get("policy", {})
            enabled = response.status == 200 and policy.get("enabled") is True
            result = {"provider": "gms", "available": enabled, "budget_mode": policy.get("budget_mode"),
                      "draft_only": True, "balance": "not_queried"}
            return result if enabled else {**result, "reason": "gms_disabled"}
        except (OSError, ValueError, AttributeError):
            return {"provider": "gms", "available": False, "reason": "local_server_unavailable"}
        finally:
            connection.close()

    def preflight(self, cwd: Path, should_stop: StopCheck):
        """The switch, the local server and the extra only: counting tokens may already cost money."""
        state = self.availability()
        if not state.get("available"):
            return "unavailable", str(state.get("reason", "gms_disabled"))
        try:
            _load_gms()
        except ImportError:
            return "unavailable", "gms_extra_required"
        return None, "local_switch_on"

    def execute(self, request: RunRequest, should_stop: StopCheck) -> ExecutionResult:
        cwd, task = request.cwd, request.draft
        if reason := should_stop():
            return ExecutionResult("error", reason, summary="GMS did not start.")
        # The switch applies to preferred and fallback use alike: nothing is sent while off.
        state = self.availability()
        if not state.get("available"):
            return ExecutionResult("error", "unavailable", summary="GMS is off or its local server is not running; nothing was sent.")
        # Worktrees retain the repository layout; standalone product roots are also supported.
        root = cwd / "outputs/budongi_mvp_temp"
        if not root.is_dir():
            root = cwd
        try:
            _, prepare_work, _ = _load_gms()
        except ImportError:
            return ExecutionResult("error", "unavailable", summary="The gms extra is not installed; nothing was sent.")
        try:
            files = []
            for name in task.get("context_files", []):
                if not isinstance(name, str) or Path(name).is_absolute():
                    raise ValueError("Invalid context path")
                target = (cwd / name).resolve()
                if not target.is_relative_to(root.resolve()):
                    raise ValueError("Context outside product")
                files.append(target.relative_to(root.resolve()).as_posix())
            values = {"task_id": task.get("task_id"), "objective": request.objective,
                      "acceptance_criteria": task.get("acceptance_criteria", []), "files": files}
            for key in ("difficulty", "model", "max_output_tokens"):
                if key in task:
                    values[key] = task[key]
            if self.scratch is not None:
                self.scratch.mkdir(parents=True, exist_ok=True)
            # Scratch belongs to the manager, never inside the execution worktree.
            with tempfile.TemporaryDirectory(prefix="gms-request-", dir=self.scratch) as temp:
                saved = Path(temp) / "request.json"
                saved.write_text(json.dumps(values, ensure_ascii=False), encoding="utf-8")
                prepared = prepare_work(saved, app_root=root)
            if reason := should_stop():
                return ExecutionResult("error", reason, summary="GMS did not start.")
            # Exactly one delegation. LocalGMSWork owns selected credentials, counting,
            # maximum reservation, the shared ledger, and the selected minimum-credit reserve.
            # A separate process makes the existing synchronous HTTP runner stoppable.
            # The server may still settle a request already accepted when this client
            # exits: never convert a stopped dispatch into a safe retry.
            from .subscription import strip_env
            bootstrap = ("import sys;sys.path.insert(0," + repr(str(Path(__file__).resolve().parents[1])) +
                         ");from baton.execution import _gms_delegate;"
                         "import json;print(json.dumps(_gms_delegate(json.loads(sys.stdin.buffer.read().decode('utf-8')),int(sys.argv[1]))))")
            rc, stdout, _, stop = run_process([sys.executable, "-c", bootstrap, str(self.port)], cwd,
                json.dumps(prepared, ensure_ascii=False), request.timeout_seconds, should_stop, env_remove=strip_env())
            if stop or rc != 0:
                return ExecutionResult("error", "uncertain", summary="GMS dispatch stopped or failed; reconcile the shared ledger before retrying.")
            result = json.loads(stdout)
            if result.get("status") == "blocked":
                return ExecutionResult("error", "budget", summary=redact(result.get("message", "GMS preflight blocked.")))
            if result.get("status") != "available" or not isinstance(result.get("text"), str) or not result["text"].strip():
                return ExecutionResult("error", "uncertain", usage=_usage(result.get("usage")),
                                       summary="GMS output or settlement is incomplete. Automatic retry is prohibited.")
            return ExecutionResult("draft", usage=_usage(result.get("usage")), summary=redact(result["text"]),
                                   events=[{"type": "gms.draft_requires_review"}])
        except Exception:
            # Even a local HTTP failure can follow an accepted paid request.
            return ExecutionResult("error", "uncertain", summary="GMS request could not be confirmed. Inspect the shared ledger; do not retry automatically.")


def _gms_delegate(prepared: dict, port: int) -> dict:
    """Child-process entry point: exactly one existing-budget-runner delegation."""
    LocalGMSWork, _, GMSBudgetError = _load_gms()
    try:
        answer = LocalGMSWork(port).work(prepared, execute=True)
        result = answer.get("result", {})
        return {"status": result.get("status", "uncertain"), "text": redact(result.get("text", "")),
                "usage": _usage(result.get("usage"))}
    except GMSBudgetError as exc:
        return {"status": "blocked", "message": redact(str(exc)), "text": "", "usage": None}
    except Exception:
        return {"status": "uncertain", "text": "", "usage": None}
