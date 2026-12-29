"""SWAP-001 S1: what each provider starts is fixed here, literally, before and after the move to one contract."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from baton.cli_providers import AntigravityCLIProvider, ClaudeCLIProvider
from baton.contracts import HarnessError
from baton.execution import CodexCLIProvider, ExecutionResult, GMSProvider, RunRequest
from baton.providers import PROVIDERS, ProviderSpec, check_provider, create_providers, registry
from baton.subscription import CLAUDE

BASE_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_UNIX_SOCKET", "CLAUDE_CODE_API_BASE_URL",
            "CLAUDE_CODE_API_KEY_FILE_DESCRIPTOR", "CLAUDE_CODE_USE_ANTHROPIC_AWS", "CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD",
            "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_FOUNDRY", "CLAUDE_CODE_USE_GATEWAY", "CLAUDE_CODE_USE_MANTLE",
            "CLAUDE_CODE_USE_VERTEX", "CODEX_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL")
GOOGLE_ENV = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_CLOUD_PROJECT",
              "GOOGLE_GEMINI_BASE_URL", "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_VERTEX_BASE_URL")
FILE_ONLY = ("\n\nEdit files with your file tools only. Do not run shell commands, tests or git; "
             "the harness runs the declared validation after you finish.")
CLAUDE = ["-p", "--output-format", "json", "--tools", "{tools}", "--disallowedTools", "mcp__*", "--strict-mcp-config",
          "--setting-sources", "user", "--permission-mode", "{mode}", "--no-session-persistence"]
AGY = ["--input-format", "stream-json", "--output-format", "stream-json", "--sandbox", "--mode", "{mode}"]
DONE = {"claude": {"type": "result", "subtype": "success", "is_error": False, "result": "done"},
        "codex": {"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 1}},
        "antigravity": {"event": "result", "result": {"status": "SUCCESS", "response": "done"}}}
CLASSES = {"claude": ClaudeCLIProvider, "codex": CodexCLIProvider, "antigravity": AntigravityCLIProvider}


def launch(provider, task, context, cwd):
    return provider.execute(RunRequest.from_task(task, context, cwd, **{key[1:]: task[key] for key in task if key[0] == "_"}), lambda: None)


class Launches(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.root = Path(temp.name).resolve()

    def run_one(self, name, task, *, output=None, stderr="", code=0):
        """(result, the model launch) with no process at all."""
        seen, provider = [], CLASSES[name]()

        def process(argv, cwd, text, timeout, stop, **options):
            if "--version" in argv: return 0, "codex-cli 0.180.0\n", "", None
            if "--help" in argv: return 0, "--json", "", None
            line = json.dumps(DONE[name] if output is None else output)
            seen.append({"argv": argv[1:], "cwd": cwd, "input": text, "timeout": timeout, "removed": tuple(sorted(options["env_remove"])),
                         "linger": options["linger"], "options": sorted(options)})
            options["on_stdout_line"](line)
            return code, line + "\n", stderr, None
        where = "baton.execution.run_process" if name == "codex" else "baton.cli_providers.run_process"
        with patch(where, process), patch.object(provider, "_command", return_value=[name]):
            result = launch(provider, {"objective": "Goal", **task}, "Context", self.root)
        one, = seen
        return result, one

    def test_arguments(self):
        pinned = {"_model": "m-1", "_effort": "high"}
        read = {"_review": True, "execution": {"sandbox": "read-only"}}
        root = str(self.root)
        def claude(tools, mode): return [{"{tools}": tools, "{mode}": mode}.get(part, part) for part in CLAUDE]
        def agy(mode): return [mode if part == "{mode}" else part for part in AGY]
        cases = [
            ("claude", {}, claude("Read,Edit,Write,Glob,Grep", "acceptEdits")),
            ("claude", pinned, [*claude("Read,Edit,Write,Glob,Grep", "acceptEdits"), "--model", "m-1", "--effort", "high"]),
            ("claude", read, claude("Read,Glob,Grep", "dontAsk")),
            ("antigravity", {}, agy("accept-edits")),
            ("antigravity", {**pinned, **read}, [*agy("plan"), "--model", "m-1", "--effort", "high"]),
            ("codex", {}, ["exec", "--json", "--sandbox", "workspace-write", "--cd", root, "--color", "never", "-"]),
            ("codex", {**pinned, **read}, ["exec", "--json", "--sandbox", "read-only", "--cd", root, "--color", "never",
                                           "-c", 'model_reasoning_effort="high"', "--model", "m-1", "-"]),
            ("codex", {"execution": {"session_id": "s-1"}}, ["-c", 'sandbox_mode="workspace-write"', "exec", "resume", "--json", "s-1", "-"]),
            ("codex", {**pinned, "execution": {"session_id": "s-1"}},
             ["-c", 'sandbox_mode="workspace-write"', "-c", 'model_reasoning_effort="high"', "-c", 'model="m-1"', "exec", "resume", "--json", "s-1", "-"]),
        ]
        for name, task, expected in cases:
            with self.subTest(name=name, task=task):
                result, seen = self.run_one(name, task)
                self.assertEqual((result.status, seen["argv"]), ("success", expected))

    def test_prompt_environment_time_and_linger(self):
        from baton.auto_review import READ_ONLY
        for name, review in ((n, r) for n in CLASSES for r in (False, True)):
            with self.subTest(name=name, review=review):
                _, seen = self.run_one(name, {"_review": True} if review else {})
                prompt = "Goal\n\nContext" + ("" if name == "codex" else "\n\n" + READ_ONLY if review else FILE_ONLY)
                if name == "antigravity": prompt = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
                self.assertEqual(seen["input"], prompt)
                self.assertEqual(seen["removed"], tuple(sorted(BASE_ENV + (GOOGLE_ENV if name == "antigravity" else ()))))
                self.assertEqual((seen["cwd"], seen["timeout"], seen["linger"]), (self.root, 600, 5))
                self.assertEqual(seen["options"], ["env_remove", "linger", "on_stdout_line", "on_stream_error"])
        self.assertEqual(self.run_one("claude", {"execution": {"timeout_seconds": 7}})[1]["timeout"], 7)

    def test_objective_mode_removes_only_the_repeated_objective(self):
        packed = "Task specification (trusted local operator input):\n\nGoal\n\nAcceptance criteria: x"
        for mode, expected in (("once", packed), ("repeat", "Goal\n\n" + packed)):
            seen = []
            def process(argv, cwd, text, *args, **options): seen.append(text); return 1, "", "", None
            with patch("baton.cli_providers.run_process", process), patch.object(ClaudeCLIProvider, "_command", return_value=["claude"]):
                launch(ClaudeCLIProvider(), {"objective": "Goal", "execution": {"objective_mode": mode}}, packed, self.root)
            self.assertEqual(seen, [expected + FILE_ONLY])

    def test_codex_error_rules_depend_on_the_listed_providers(self):
        """Without `providers` the whole text is read; with it, a failure needs the CLI's own error."""
        listed = {"execution": {"providers": [{"provider": "codex"}]}}
        failed = lambda text: {"type": "turn.failed", "error": {"message": text}}
        limit = "You've hit your usage limit. Try again at 3:05 PM."
        for task, output, stderr, expected in (({}, failed(limit), "", "quota"), (listed, failed(limit), "", "quota"),
                                               ({}, failed("stream error"), "429 insufficient_quota", "quota"),
                                               (listed, failed("stream error"), "429 insufficient_quota", "unknown")):
            with self.subTest(task=task, stderr=stderr):
                result, _ = self.run_one("codex", task, output=output, stderr=stderr, code=1)
                self.assertEqual((result.status, result.error), ("error", expected))
                self.assertEqual(result.reset_at is not None, bool(task) and expected == "quota")
        for task, expected in (({}, "unknown"), (listed, "not_installed")):
            with patch.object(CodexCLIProvider, "_command", side_effect=FileNotFoundError):
                self.assertEqual(launch(CodexCLIProvider(), {"objective": "Goal", **task}, "", self.root).error, expected)

    def test_cli_usage_is_recorded_as_partial(self):
        for name, usage, expected in (("claude", {"input_tokens": 3, "output_tokens": 2, "service_tier": "x"}, {"input_tokens": 3, "output_tokens": 2}),
                                      ("antigravity", {"input_tokens": 3, "thinking_tokens": 1}, {"input_tokens": 3, "thinking_tokens": 1})):
            seen = []; output = json.loads(json.dumps(DONE[name])); (output if name == "claude" else output["result"])["usage"] = usage
            result, _ = self.run_one(name, {"_usage_sink": seen.append}, output=output)
            self.assertEqual((result.usage, seen[0]["usage"], seen[0]["provider"], result.measurement["coverage_state"]), (expected, expected, name, "partial"))


class Adapter:
    """A provider with a check, for the core's own rules."""
    def __init__(self, answer=(None, "ok"), outcome=None): self.answer, self.outcome, self.ran = answer, outcome or ExecutionResult(), []
    def preflight(self, cwd, stop): return self.answer
    def execute(self, request, stop): self.ran.append(request); return self.outcome


class CheckedRuns(unittest.TestCase):
    def test_a_provider_without_its_own_check_is_neither_listed_nor_run(self):
        class Bare:
            def execute(self, request, stop): raise AssertionError("ran")
        with self.assertRaisesRegex(HarnessError, "provider_preflight_required"): registry(ProviderSpec("bare", Bare))
        with self.assertRaisesRegex(HarnessError, "provider_preflight_required"): check_provider("bare", Bare(), Path("."), lambda: None, Path("."))
        with self.assertRaisesRegex(HarnessError, "duplicate_provider"): registry(ProviderSpec("a", Adapter, subscription=CLAUDE), ProviderSpec("a", Adapter, subscription=CLAUDE))
        with self.assertRaisesRegex(HarnessError, "provider_preflight_required"): registry(ProviderSpec("no login check", Adapter))
        with self.assertRaisesRegex(HarnessError, "provider_preflight_required"): registry(ProviderSpec("switch only", Adapter, opt_in="enable_gms"))
        self.assertEqual([name for name, spec in PROVIDERS.items() if getattr(spec.adapter, "external_calls", True) is False], ["mock"])

    def test_a_run_needs_one_passed_check_of_the_same_folder(self):
        here, other = Path("a"), Path("b")
        for kind, shown in (("billing", "billing"), ("policy", "policy"), ("auth", "auth"), ("something new", "unverified")):
            provider = Adapter((kind, "x")); checked = check_provider("x", provider, here, lambda: None, Path("."))
            self.assertEqual(checked.refused, shown)
            with self.assertRaisesRegex(HarnessError, "provider_check_required"): checked.run(RunRequest(cwd=here))
            self.assertEqual(provider.ran, [])
        provider = Adapter(); checked = check_provider("x", provider, here, lambda: None, Path("."))
        with self.assertRaisesRegex(HarnessError, "provider_check_required"): checked.run(RunRequest(cwd=other))
        checked.run(RunRequest(cwd=here))
        with self.assertRaisesRegex(HarnessError, "provider_check_required"): checked.run(RunRequest(cwd=here))
        self.assertEqual(len(provider.ran), 1)

    def test_an_error_outside_the_list_becomes_unknown(self):
        for error, shown in (("quota", "quota"), ("uncertain", "uncertain"), ("pause", "pause"), ("quota_maybe", "unknown"), (None, None)):
            checked = check_provider("x", Adapter(outcome=ExecutionResult("error", error)), Path("."), lambda: None, Path("."))
            self.assertEqual(checked.run(RunRequest(cwd=Path("."))).error, shown)

    def test_the_same_providers_as_before_and_gms_only_with_its_flag(self):
        self.assertEqual(list(create_providers()), ["codex", "claude", "antigravity", "mock"])
        given = create_providers(codex_bin="other", enable_gms=True, gms_port=9, scratch=Path("s"))
        self.assertEqual((list(given)[3], given["gms"].port, given["gms"].scratch, given["codex"].binary), ("gms", 9, Path("s"), "other"))
        self.assertEqual(create_providers(codex_bin=None)["codex"].binary, "codex")

    def test_the_gms_check_reads_only_the_local_switch(self):
        on, off = {"available": True}, {"available": False, "reason": "gms_disabled"}
        for state, extra, expected in ((off, None, ("unavailable", "gms_disabled")), (on, ImportError, ("unavailable", "gms_extra_required")),
                                       (on, None, (None, "local_switch_on"))):
            with patch.object(GMSProvider, "availability", return_value=state), patch("baton.execution._load_gms", side_effect=extra), \
                    patch("baton.execution.run_process") as process:
                self.assertEqual(GMSProvider().preflight(Path("."), lambda: None), expected)
            process.assert_not_called()


if __name__ == "__main__":
    unittest.main()
