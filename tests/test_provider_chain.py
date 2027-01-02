"""PROVIDER-001: Claude, Codex and Antigravity as local providers. Fake CLIs only; no model is called."""
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout

from baton.cli_providers import AntigravityCLIProvider, ClaudeCLIProvider
from baton.contracts import HarnessError
from baton.execution import CodexCLIProvider, ExecutionResult, RunRequest, classify_error
from baton.isolation import git
from baton.managed import ManagedStore, validate
from baton.managed_cli import main
from baton.observability import normalize_usage
from baton.orchestrator import Orchestrator
from baton.subscription import CLAUDE, CODEX, billing_findings, login_status, policy_findings, preflight, strip_env
from tests.repository import commit_fixture

FAKE = r'''import json, os, sys
from pathlib import Path
name, plan = sys.argv[1], json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))[sys.argv[1]]
argv = sys.argv[3:]
with open(sys.argv[2] + ".log", "a", encoding="utf-8") as log:
    text = "" if argv[:1] == ["--version"] or {"status", "--status", "--help"} & set(argv) else sys.stdin.buffer.read().decode("utf-8")
    log.write(json.dumps({"name": name, "argv": argv, "stdin": text, "secrets": sorted(
        k for k in os.environ if "API_KEY" in k or "BASE_URL" in k)}) + "\n")
if argv[:1] == ["--version"] or "--help" in argv:
    print("codex-cli 0.164.0" if argv[:1] == ["--version"] else "--json"); sys.exit(0)
if "status" in argv or "--status" in argv:
    login = plan.get("login", True)
    if name == "claude":
        print(json.dumps({"loggedIn": login, "authMethod": "claude.ai" if login else "none"}))
    elif name == "codex":
        print("Logged in using ChatGPT" if login else "Not logged in", file=sys.stderr)
    sys.exit(0 if login else 1)
if plan.get("stderr"): print(plan["stderr"], file=sys.stderr)
if plan.get("write"):
    Path(plan["write"]).write_text(name, encoding="utf-8")
if "raw" in plan:
    print(plan["raw"]); sys.exit(plan.get("rc", 0))
error = plan.get("error")
if name == "claude":
    print(json.dumps({"type": "result", "subtype": "success", "is_error": bool(error), "result": error or "done",
                      "session_id": "claude-1", "usage": {"input_tokens": 3, "cache_read_input_tokens": 1,
                      "cache_creation_input_tokens": 1, "output_tokens": 2, "service_tier": "x"}}))
elif name == "codex":
    print(json.dumps({"type": "thread.started", "thread_id": "codex-1"}))
    print(json.dumps({"type": "turn.started"}))
    if error: print(json.dumps({"type": "turn.failed", "error": {"message": error}}))
    else: print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 3, "output_tokens": 2}}))
else:
    print(json.dumps({"event": "init", "cwd": "."}))
    print(json.dumps({"event": "result", "result": {"conversation_id": "agy-1",
          "status": plan.get("status", "ERROR" if error else "SUCCESS"), "response": "" if error else "done",
          "usage": {"input_tokens": 10, "output_tokens": 4, "thinking_tokens": 3, "cache_read_tokens": 6,
          "total_tokens": 14}, **({"error": error} if error else {})}}))
sys.exit(1 if error else 0)
'''
CLAUDE_LIMIT = "You've hit your session limit · resets 3pm"
PROVIDERS = {"claude": ClaudeCLIProvider, "codex": CodexCLIProvider, "antigravity": AntigravityCLIProvider}


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()
        self.home = self.temp / "home"; self.home.mkdir()
        self.root = self.temp / "repo"; self.root.mkdir()
        clean = {k: v for k, v in os.environ.items() if k not in strip_env("antigravity")
                 and k not in {"CLAUDE_CONFIG_DIR", "CODEX_HOME"}}
        clean.update(HOME=str(self.home), USERPROFILE=str(self.home))
        patcher = patch.dict(os.environ, clean, clear=True); patcher.start(); self.addCleanup(patcher.stop)
        self.script = self.temp / "fake.py"; self.script.write_text(FAKE, encoding="utf-8")
        self.plan_file = self.temp / "plan.json"
        self.providers = {}
        for name, factory in PROVIDERS.items():
            self.providers[name] = provider = factory()
            fake = patch.object(provider, "_command", return_value=[sys.executable, str(self.script), name, str(self.plan_file)])
            fake.start(); self.addCleanup(fake.stop)
        self.plan()

    def plan(self, **plans):
        self.plan_file.write_text(json.dumps({name: plans.get(name, {}) for name in PROVIDERS}), encoding="utf-8")

    def calls(self, name=None, *, runs=True):
        log = Path(str(self.plan_file) + ".log")
        entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
        status = lambda e: "status" in e["argv"] or {"--status", "--version", "--help"} & set(e["argv"])
        return [e for e in entries if (name is None or e["name"] == name) and not (runs and status(e))]

    def settings(self, provider, value):
        path = self.home / {"claude": ".claude/settings.json", "codex": ".codex/config.toml",
                            "antigravity": ".gemini/antigravity-cli/settings.json"}[provider]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")


class CLIProviderTests(Base):
    def run_one(self, name, task=None):
        task = {"objective": "bounded task", **(task or {})}
        return self.providers[name].execute(RunRequest.from_task(task, "context", self.root, **{key[1:]: task[key] for key in task if key[0] == "_"}), lambda: None)

    def test_claude_gets_file_tools_only_and_its_own_login(self):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x", "OPENAI_BASE_URL": "x"}):
            result = self.run_one("claude", {"_model": "sonnet", "_effort": "high"})
        self.assertEqual((result.status, result.summary, result.session_id), ("success", "done", "claude-1"))
        call, = self.calls("claude")
        argv = call["argv"]
        self.assertEqual(argv[argv.index("--tools") + 1], "Read,Edit,Write,Glob,Grep")
        self.assertEqual(argv[argv.index("--disallowedTools") + 1], "mcp__*")
        self.assertEqual(argv[argv.index("--setting-sources") + 1], "user")
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "acceptEdits")
        self.assertEqual(argv[argv.index("--model") + 1], "sonnet")
        self.assertEqual(argv[argv.index("--effort") + 1], "high")
        self.assertIn("--strict-mcp-config", argv)
        for forbidden in ("--bare", "--fallback-model", "--dangerously-skip-permissions", "bypassPermissions"):
            self.assertNotIn(forbidden, argv)
        self.assertTrue(call["stdin"].startswith("bounded task"))
        self.assertNotIn("bounded task", " ".join(argv))
        self.assertEqual(call["secrets"], [])

    def test_antigravity_is_sandboxed_and_reads_the_prompt_from_stdin(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "x", "GOOGLE_API_KEY": "x"}):
            result = self.run_one("antigravity", {"objective": "한글 작업\n둘째 줄", "_model": "gemini-3-pro", "_effort": "low"})
        self.assertEqual((result.status, result.summary, result.session_id), ("success", "done", "agy-1"))
        call, = self.calls("antigravity")
        argv = call["argv"]
        self.assertIn("--sandbox", argv)
        self.assertEqual(argv[argv.index("--mode") + 1], "accept-edits")
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-3-pro")
        self.assertNotIn("--dangerously-skip-permissions", argv)
        self.assertNotIn("-p", argv)
        self.assertEqual(len(call["stdin"].splitlines()), 1)
        self.assertTrue(json.loads(call["stdin"])["message"]["content"].startswith("한글 작업\n둘째 줄"))
        self.assertEqual(call["secrets"], [])

    def test_read_only_tasks_cannot_edit(self):
        task = {"execution": {"sandbox": "read-only"}}
        self.run_one("claude", task); self.run_one("antigravity", task)
        claude, agy = self.calls()
        self.assertIn("Read,Glob,Grep", claude["argv"]); self.assertIn("dontAsk", claude["argv"])
        self.assertIn("plan", agy["argv"])
        for name in ("claude", "antigravity"):
            self.assertEqual(self.run_one(name, {"execution": {"sandbox": "danger-full-access"}}).error, "permission")

    def test_codex_uses_the_listed_model_and_strips_api_keys(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "x", "CODEX_API_KEY": "x"}):
            self.assertEqual(self.run_one("codex", {"_model": "gpt-6", "_effort": "high"}).status, "success")
        call, = self.calls("codex")
        self.assertEqual(call["argv"][call["argv"].index("--model") + 1], "gpt-6")
        self.assertIn('model_reasoning_effort="high"', call["argv"])
        self.assertEqual(call["secrets"], [])

    def test_only_an_explicit_finished_result_is_success(self):
        cases = [("claude", {"raw": "plain text"}), ("claude", {"raw": '{"type":"result","subtype":"success","result":"x"}'}),
                 ("claude", {"raw": '{"type":"result","subtype":"error_max_turns","is_error":false}'}),
                 ("claude", {"raw": '{"type":"result","subtype":"success","is_error":false,"result":"x"}', "rc": 3}),
                 ("antigravity", {"raw": '{"event":"init"}'}), ("antigravity", {"status": "WAITING"}),
                 ("antigravity", {"status": "CANCELED"}), ("antigravity", {"status": "RUNNING"}),
                 ("claude", {"raw": "[]"}), ("antigravity", {"raw": '{"event":"result","result":[]}'})]
        for name, plan in cases:
            with self.subTest(name=name, plan=plan):
                self.plan(**{name: plan})
                result = self.run_one(name)
                self.assertEqual((result.status, result.error), ("error", "unknown"))
        self.plan(claude={"raw": '[{"type":"system"},{"type":"result","subtype":"success","is_error":false,"result":"ok"}]'})
        self.assertEqual(self.run_one("claude").summary, "ok")

    def test_errors_are_classified_and_redacted(self):
        for name, text, expected in (("claude", CLAUDE_LIMIT, "quota"), ("claude", "Not logged in · Please run /login", "auth"),
                                     ("antigravity", "Individual quota reached", "quota"),
                                     ("antigravity", "RESOURCE_EXHAUSTED (code 429)", "rate_limit"),
                                     ("antigravity", "authentication required", "auth"),
                                     ("claude", "secret sk-abcdefghijklmnop", "unknown")):
            with self.subTest(text=text):
                self.plan(**{name: {"error": text}})
                result = self.run_one(name)
                self.assertEqual((result.status, result.error), ("error", expected))
                self.assertNotIn("abcdefghijklmnop", result.summary)
        stopped = self.providers["claude"].execute(RunRequest.from_task({"objective": "x"}, "", self.root), lambda: "cancel")
        self.assertEqual((stopped.status, stopped.error), ("error", "cancel"))

    def test_subscription_limit_messages_are_quota_not_unknown(self):
        for text in (CLAUDE_LIMIT, "You've hit your weekly limit", "You’ve hit your Opus limit", "hit your Sonnet limit",
                     "You've hit your usage limit.", "You've hit your limit · resets 3pm", "Individual quota reached"):
            self.assertEqual(classify_error(text), "quota", text)
        for text in ("You've hit your rate limit", "Repeated 529 Overloaded errors", "Request rejected (429)",
                     "Server is temporarily limiting requests"):
            self.assertEqual(classify_error(text), "rate_limit", text)
        for text in ("line 14012 failed", "hit your output token limit", "hit your context window limit",
                     "You've hit your monthly spend limit", "I added the authentication module",
                     "You've hit your limit of 5 widgets", "Proxy authentication required"):
            self.assertEqual(classify_error(text), "unknown", text)
        self.assertEqual(classify_error("You've hit your API rate limit"), "rate_limit")

    def test_npm_shims_start_their_own_target(self):
        shim = self.temp / "claude.cmd"; shim.write_text("", encoding="utf-8")
        with patch("baton.cli_providers.shutil.which", side_effect=lambda n: str(shim) if n == "claude" else "node-bin"):
            with self.assertRaises(FileNotFoundError): ClaudeCLIProvider()._command()
            script = self.temp / "node_modules/@anthropic-ai/claude-code/cli.js"
            script.parent.mkdir(parents=True); script.write_text("", encoding="utf-8")
            self.assertEqual(ClaudeCLIProvider()._command(), ["node-bin", str(script)])
        with patch("baton.cli_providers.shutil.which", return_value=None):
            for provider in (ClaudeCLIProvider(), AntigravityCLIProvider()):
                self.assertEqual(provider.availability()["reason"], "not_installed")
                self.assertEqual(provider.preflight(self.root, lambda: None)[0], "not_installed")

    def test_a_helper_that_keeps_the_output_open_does_not_delay_the_result(self):
        import sys, time
        def let_go():
            # Windows shows an ended program's exit code shortly before it lets go of its folder.
            for left in range(400, -1, -1):
                try: self.root.rmdir(); break
                except PermissionError:
                    if not left: raise
                    time.sleep(.05)
            self.root.mkdir()
        self.addCleanup(let_go)  # after every program below, and before the folder is removed
        from baton.execution import run_process
        code = ("import subprocess,sys; p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']); "
                "print('answer '+str(p.pid),flush=True)")
        began = time.monotonic(); rc, out, _, stop = run_process([sys.executable, "-c", code], self.root, None, 30, lambda: None, linger=.5)
        self.assertEqual((rc, out.split()[0], stop), (0, "answer", None)); self.assertLess(time.monotonic() - began, 15)
        from baton.isolation import process_alive
        for _ in range(100):
            if not process_alive(int(out.split()[1])): break
            time.sleep(.05)
        self.assertFalse(process_alive(int(out.split()[1])))
        # Windows: however late it joins its group, the program runs only after that.
        if os.name == "nt":
            from baton.execution import _WindowsJob
            start, mark, early = _WindowsJob.start, self.temp / "ran.txt", []
            def late(job, process):
                time.sleep(1); early.append(mark.exists()); start(job, process)
            with patch.object(_WindowsJob, "start", late):
                _, out, _, _ = run_process([sys.executable, "-c", "open(%r,'w').close();" % str(mark) + code], self.root, None, 30, lambda: None, linger=.5)
            self.assertEqual((early, mark.exists()), ([False], True))
            for _ in range(100):
                if not process_alive(int(out.split()[1])): break
                time.sleep(.05)
            self.assertFalse(process_alive(int(out.split()[1])))
        # A program that cannot be started is ended, not left waiting.
        import baton.execution as execution
        made, popen = [], subprocess.Popen
        with patch.object(execution._WindowsJob, "start", side_effect=OSError("refused")), \
             patch.object(execution.subprocess, "Popen", side_effect=lambda *a, **k: made.append(popen(*a, **k)) or made[-1]), self.assertRaisesRegex(OSError, "refused"):
            run_process([sys.executable, "-c", "import time; time.sleep(60)"], self.root, None, 30, lambda: None)
        self.assertNotEqual(made[0].wait(timeout=10), 0)
        for stream in (made[0].stdin, made[0].stdout, made[0].stderr): stream.close()
        # The same in a fresh interpreter: the first call must not lose a child that starts at once.
        fresh = ("import sys; from pathlib import Path; from baton.execution import run_process; "
                 "print(run_process([sys.executable,'-c',sys.argv[1]],Path('.'),None,30,lambda:None,linger=.5)[1])")
        src = str(Path(__file__).resolve().parents[1] / "src")
        inner = subprocess.run([sys.executable, "-c", fresh, code], cwd=self.root, env=dict(os.environ, PYTHONPATH=src), capture_output=True, text=True, timeout=60)
        self.assertEqual(inner.returncode, 0, inner.stderr); out = inner.stdout
        for _ in range(100):
            if not process_alive(int(out.split()[1])): break
            time.sleep(.05)
        self.assertFalse(process_alive(int(out.split()[1])))
        self.assertEqual(run_process([sys.executable, "-c", code], self.root, None, 1, lambda: None)[3], "timeout")  # tests keep the full wait
        self.assertEqual(run_process([sys.executable, "-c", code], self.root, None, 30, lambda: None, limit=1)[3], "timeout")
        # The time limit passes while the helper is waited for: the finished answer still counts.
        self.assertEqual(run_process([sys.executable, "-c", code], self.root, None, 1, lambda: None, linger=2)[3], None)
        began = time.monotonic()
        self.assertEqual(run_process([sys.executable, "-c", code], self.root, None, 30, lambda: "timeout" if time.monotonic() - began > 1 else None, linger=2)[3], None)
        # A helper outside the group survives: the last line counts although its line end never came.
        lines = []; away = code.replace("sleep(60)'", "sleep(8)'").replace("])", "],start_new_session=True)").replace(",flush=True", ",end='',flush=True")
        _, out, _, _ = run_process([sys.executable, "-c", away], self.root, None, 30, lambda: None, linger=.5, on_stdout_line=lines.append)
        self.assertEqual(lines, [out])
        seen = []
        with patch("baton.cli_providers.run_process", side_effect=lambda *a, **k: seen.append(k.get("linger")) or (0, "", "", None)):
            for provider in (ClaudeCLIProvider(), AntigravityCLIProvider()):
                with patch.object(provider, "_command", return_value=["x"]): provider.execute(RunRequest.from_task({"objective": "o"}, "", self.root), lambda: None)
        with patch("baton.execution.run_process", side_effect=lambda *a, **k: seen.append(k.get("linger")) or (0, "codex-cli 1.2.3", "", None)):
            CodexCLIProvider("x").execute(RunRequest.from_task({"objective": "o"}, "", self.root), lambda: None)
        self.assertEqual(seen, [5, 5, None, 5])

    def test_usage_is_normalized_without_claiming_completeness(self):
        seen = []
        result = self.run_one("antigravity", {"_usage_sink": seen.append})
        self.assertEqual(result.measurement["coverage_state"], "partial")
        normalized = normalize_usage("antigravity", seen[0]["usage"])
        self.assertEqual(normalized["validation_flags"], [])
        self.assertEqual({k: normalized["normalized_usage"][k] for k in ("input_uncached", "cache_read", "reasoning_output", "processed_total")},
                         {"input_uncached": 10, "cache_read": 6, "reasoning_output": 3, "processed_total": 20})
        # The first real run (agy 1.6.4): cache reads are not part of input_tokens.
        real = normalize_usage("antigravity", {"input_tokens": 23201, "output_tokens": 1215, "thinking_tokens": 881, "cache_read_tokens": 41357, "total_tokens": 24416})
        self.assertEqual((real["coverage_state"], real["validation_flags"], real["normalized_usage"]["input_total"]), ("observed", [], 64558))
        result = self.run_one("claude", {"_usage_sink": seen.append})
        self.assertEqual(normalize_usage("claude", seen[1]["usage"])["normalized_usage"]["input_total"], 5)
        self.assertNotIn("service_tier", result.usage)


class SubscriptionTests(Base):
    def kind(self, provider): return self.providers[provider].preflight(self.root, lambda: None)

    def test_clean_logins_pass_without_a_model_run(self):
        for name in PROVIDERS:
            self.assertIsNone(self.kind(name)[0], name)
        self.assertEqual(self.calls(), [])
        self.assertEqual(len(self.calls(runs=False)), 3)

    def test_api_keys_and_base_urls_block_before_any_process(self):
        for provider, checks in (("claude", CLAUDE), ("codex", CODEX)):
            for name in checks.billing_env:
                with self.subTest(name=name), patch.dict(os.environ, {name: ""}):
                    self.assertEqual(self.kind(provider), ("billing", name))
        for provider, value in (("claude", {"apiKeyHelper": "x"}), ("claude", {"env": {"ANTHROPIC_BASE_URL": "x"}}),
                                ("claude", "{broken"), ("claude", "[]"), ("codex", 'model_provider = "other"'),
                                ("codex", 'openai_base_url = "https://example.invalid"'), ("codex", "= broken"),
                                ("codex", 'profile = "p"\n[profiles.p]\nmodel_provider = "other"'),
                                ("antigravity", {"useG1Credits": True}), ("antigravity", {"modelProvider": "gemini"}),
                                ("antigravity", {"gcp": {"project": "x"}}), ("antigravity", {"customModelsConfig": {"a": 1}}),
                                ("antigravity", "{broken")):
            with self.subTest(provider=provider, value=value):
                self.settings(provider, value)
                kind, reason = self.kind(provider)
                self.assertEqual(kind, "billing")
                self.assertNotIn("example.invalid", reason)
        self.assertEqual(self.calls(runs=False), [])

    def test_only_claudes_own_address_from_the_app_is_let_through(self):
        own = "https://api.anthropic.com"
        with patch.dict(os.environ, {"ANTHROPIC_BASE_URL": own}):
            self.assertIsNone(self.kind("claude")[0])
        self.assertTrue(self.calls(runs=False)); self.assertIn("ANTHROPIC_BASE_URL", strip_env())
        self.assertEqual([call["secrets"] for call in self.calls(runs=False)], [[]])  # the program never gets the address
        found = lambda env: billing_findings("claude", env=env, user_home=self.home)
        for other in ("", own + "/", own + "/v1", own + ":443", own + ".example.invalid", own + "@example.invalid", own.replace("https", "http"), " " + own, own + "\n"):
            with self.subTest(other=other): self.assertEqual(found({"ANTHROPIC_BASE_URL": other}), ["ANTHROPIC_BASE_URL"])
        for name in CLAUDE.billing_env:
            if name != "ANTHROPIC_BASE_URL":
                with self.subTest(name=name): self.assertEqual([found({"ANTHROPIC_BASE_URL": own, name: value}) for value in (own, None)], [[name], [name]])
        self.settings("claude", {"env": {"ANTHROPIC_BASE_URL": own}})
        self.assertEqual(found({}), ["settings.env.ANTHROPIC_BASE_URL"])

    def test_codex_project_config_is_checked_too(self):
        (self.root / ".codex").mkdir()
        (self.root / ".codex/config.toml").write_text('model_provider = "other"', encoding="utf-8")
        self.assertEqual(self.kind("codex"), ("billing", "project.config.model_provider"))
        self.settings("codex", '[profiles.x]\nmodel_provider = "oss"')
        self.assertIsNone(preflight("codex", lambda: ["x"], lambda argv: (0, "Logged in using ChatGPT", "", None), user_home=self.home)[0])
        (self.root / ".codex/config.toml").write_text('profile = "x"', encoding="utf-8")
        self.assertEqual(self.kind("codex"), ("billing", "project.config.profiles.model_provider"))
        (self.root / ".codex/config.toml").write_text('profile = "x"\n[profiles.x]\nmodel = "m"', encoding="utf-8")
        self.assertEqual(self.kind("codex"), ("billing", "project.config.profiles.model_provider"))

    def test_settings_that_widen_permissions_or_models_block(self):
        for provider, value in (("claude", {"fallbackModel": ["haiku"]}), ("antigravity", {"toolPermission": "always-proceed"}),
                                ("antigravity", {"permissions": {"allow": ["command(*)"]}}),
                                ("antigravity", {"permissions": {"allow": ["unsandboxed(git)"]}}),
                                ("antigravity", {"permissions": {"allow": "command(*)"}}),
                                ("antigravity", {"permissions": {"allow": ["command(regex:^.*$)"]}}),
                                ("antigravity", {"permissions": {"allow": ["command(**)"]}}),
                                ("antigravity", {"permissions": {"allow": ["command(regex:^\\w+$)"]}}),
                                ("antigravity", {"permissions": {"allow": ["write_file(//)"]}}),
                                ("antigravity", {"allowNonWorkspaceAccess": True}),
                                ("claude", {"permissions": {"allow": ["Edit"]}}), ("claude", {"permissions": {"allow": ["Edit(**)"]}}),
                                ("claude", {"permissions": {"allow": ["Write(C:/x/**)"]}}),
                                ("claude", {"permissions": {"allow": ["Edit(src/../../x)"]}}),
                                ("claude", {"permissions": {"allow": ["Write(~/**)"]}}),
                                ("claude", {"permissions": {"additionalDirectories": ["/"]}})):
            with self.subTest(value=value):
                self.settings(provider, value)
                self.assertEqual(self.kind(provider)[0], "policy")
        self.settings("antigravity", {"permissions": {"allow": ["command(git status)", "write_file(src)",
                                                                   "command(regex:git (status|diff))"], "deny": ["command(*)"]}})
        self.assertIsNone(self.kind("antigravity")[0])
        self.settings("claude", {"permissions": {"allow": ["Bash(git status)", "Read", "Edit(src/**)", "Write(./docs/**)"], "defaultMode": "plan"}})
        self.assertIsNone(self.kind("claude")[0])
        plugin = self.root / ".agents/plugins/x"; plugin.mkdir(parents=True)
        (plugin / "hooks.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.kind("antigravity"), ("policy", "project.agents/hooks.json"))

    def test_only_a_definite_answer_means_signed_out(self):
        answer = lambda *values: (lambda argv: values)
        cases = [("claude", (1, '{"loggedIn": false, "authMethod": "none"}', "", None), "auth"),
                 ("claude", (0, '{"loggedIn": true, "authMethod": "api_key"}', "", None), "billing"),
                 ("claude", (0, '{"loggedIn": true, "authMethod": "new_method"}', "", None), "unverified"),
                 ("claude", (0, "not json", "", None), "unverified"), ("claude", (-1, "", "", "timeout"), "unverified"),
                 ("codex", (1, "", "Not logged in", None), "auth"), ("codex", (1, "", "config error", None), "unverified"),
                 ("codex", (0, "Logged in using an API key", "", None), "billing"),
                 ("antigravity", (1, "", "", None), "auth"), ("antigravity", (2, "", "", None), "unverified")]
        for provider, output, expected in cases:
            with self.subTest(provider=provider, output=output):
                self.assertEqual(login_status(provider, ["cli"], answer(*output))[0], expected)

    def test_findings_hold_names_never_values(self):
        env = {"ANTHROPIC_API_KEY": "value-one"}
        self.settings("claude", {"env": {"ANTHROPIC_AUTH_TOKEN": "value-two"}, "apiKeyHelper": "value-three"})
        found = billing_findings("claude", env=env, user_home=self.home)
        self.assertEqual(found, ["ANTHROPIC_API_KEY", "settings.env.ANTHROPIC_AUTH_TOKEN", "settings.apiKeyHelper"])
        self.assertEqual(policy_findings("codex", env=env, user_home=self.home), [])
        self.assertTrue(set(strip_env()) < set(strip_env("antigravity")))
        self.assertEqual(preflight("claude", lambda: self.fail("must not start"), None, env=env, user_home=self.home)[0], "billing")


class ProviderChainTests(Base):
    def setUp(self):
        super().setUp()
        (self.root / "tests").mkdir()
        (self.root / "tests/test_value.py").write_text("import unittest\nclass V(unittest.TestCase):\n def test_v(self): pass\n", encoding="utf-8")
        (self.root / ".gitignore").write_text(".local_runtime/\n__pycache__/\n", encoding="utf-8")
        commit_fixture(self.root, ("user.email", "offline@example.invalid"), ("user.name", "Offline test"))
        self.store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)
        self.count = 0

    def body(self, chain=("claude", "codex", "antigravity"), **execution):
        self.count += 1
        return {"task_id": f"TASK-CHAIN-{self.count}", "objective": "Offline chain", "acceptance_criteria": ["AC1"],
                "scope": {"allowed_paths": ["tests"], "forbidden_paths": []},
                "validation": [{"argv": ["python", "-m", "unittest", "discover", "-s", "tests"], "acs": ["AC1"]}],
                "execution": {"providers": [{"provider": name} for name in chain], "timeout_seconds": 30,
                              "total_timeout_seconds": 120, **execution}}

    def run_chain(self, body=None, providers=None):
        body = body or self.body()
        self.store.create(body)
        report = Orchestrator(self.store, providers or self.providers).run(body["task_id"])
        return report["state"], report["result"], body["task_id"]

    def names(self): return [c["name"] for c in self.calls()]

    def test_first_provider_success_stops_at_review_without_switching(self):
        self.plan(claude={"write": "tests/new.txt"})
        state, result, task = self.run_chain()
        self.assertEqual((state, result["provider"], result["author_providers"]), ("REVIEW_REQUIRED", "claude", ["claude"]))
        self.assertTrue(result["validation_passed"])
        self.assertEqual(self.names(), ["claude"])
        with self.assertRaises(HarnessError): self.store.approve(task, "operator")
        self.assertEqual(git(self.root, "status", "--porcelain").strip(), "")

    def test_quota_moves_through_the_list_in_order_and_once_each(self):
        self.plan(claude={"error": CLAUDE_LIMIT}, codex={"error": "You've hit your usage limit."})
        state, result, _ = self.run_chain()
        self.assertEqual((state, result["provider"], result["previous_provider"]), ("REVIEW_REQUIRED", "antigravity", "codex"))
        self.assertEqual(self.names(), ["claude", "codex", "antigravity"])
        self.assertEqual([(a["provider"], a["outcome"]) for a in result["provider_attempts"]], [("claude", "quota"), ("codex", "quota")])
        self.assertEqual(result["author_providers"], ["claude", "codex", "antigravity"])
        self.plan(antigravity={"error": "Individual quota reached"}, claude={"error": CLAUDE_LIMIT})
        state, result, _ = self.run_chain(self.body(("antigravity", "claude")))
        self.assertEqual((state, result["reason"]), ("WAITING_FOR_PROVIDER", "provider_chain_exhausted"))
        self.assertEqual(self.names()[3:], ["antigravity", "claude"])

    def test_missing_cli_or_signed_out_provider_is_skipped_and_is_no_author(self):
        self.plan(codex={"login": False})
        with patch.object(self.providers["claude"], "_command", side_effect=FileNotFoundError()):
            state, result, _ = self.run_chain()
        self.assertEqual((state, result["provider"], result["author_providers"]), ("REVIEW_REQUIRED", "antigravity", ["antigravity"]))
        self.assertEqual([(a["provider"], a["outcome"]) for a in result["provider_attempts"]], [("claude", "not_installed"), ("codex", "auth")])
        self.assertEqual(self.names(), ["antigravity"])
        # The program can also vanish between the login check and the run.
        self.plan()
        for name, missing in (("claude", self.providers["claude"]), ("codex", self.providers["codex"])):
            with patch.object(missing, "preflight", return_value=(None, "")), \
                    patch.object(missing, "_command", side_effect=FileNotFoundError()):
                state, result, _ = self.run_chain(self.body((name, "antigravity")))
            self.assertEqual((state, result["author_providers"], result["provider_attempts"][0]["outcome"]),
                             ("REVIEW_REQUIRED", ["antigravity"], "not_installed"))

    def test_login_that_expires_during_the_run_switches(self):
        self.plan(claude={"error": "Authentication required · Sign in again to continue"})
        state, result, _ = self.run_chain()
        self.assertEqual((state, result["provider"], result["switch_reason"]), ("REVIEW_REQUIRED", "codex", "auth_no_new_changes"))

    def test_billing_policy_and_uncertain_results_stop_the_whole_chain(self):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x"}):
            state, result, _ = self.run_chain()
        self.assertEqual((state, result["reason"], result["provider_check"]), ("BLOCKED", "billing_path_blocked", "ANTHROPIC_API_KEY"))
        self.assertEqual((result["blocked_provider"], result.get("provider"), result["author_providers"] if "author_providers" in result else []), ("claude", None, []))
        self.settings("claude", {"fallbackModel": "haiku"})
        self.assertEqual(self.run_chain()[1]["reason"], "provider_policy_blocked")
        self.settings("claude", {})
        with patch.object(self.providers["claude"], "preflight", return_value=("unverified", "auth_status_timeout")):
            self.assertEqual(self.run_chain()[1]["reason"], "login_status_unverified")
        self.assertEqual(self.names(), [])
        for plan, reason in (({"raw": "?"}, "unknown"), ({"error": "permission denied"}, "permission")):
            self.plan(claude=plan)
            state, result, _ = self.run_chain()
            self.assertEqual((state, result["reason"]), ("BLOCKED", reason))
        self.assertEqual(set(self.names()), {"claude"})

    def test_only_an_error_the_cli_reported_can_switch(self):
        """Independent review P1-1: stderr noise and model text must never select another provider."""
        result = lambda **fields: json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "x", **fields})
        cases = [("antigravity", {"status": "WAITING", "stderr": "authentication required"}),
                 ("antigravity", {"status": "CANCELED", "stderr": "docs server: 401 Unauthorized"}),
                 ("antigravity", {"error": "internal failure", "stderr": "quota exceeded"}),
                 ("claude", {"raw": "?", "rc": 1, "stderr": "hook: unauthorized"}),
                 ("claude", {"raw": result(subtype="error_max_turns", result="Not logged in was fixed"), "rc": 1}),
                 ("claude", {"error": "Credit balance is too low"}), ("claude", {"error": "You've hit your monthly spend limit"}),
                 ("codex", {"error": "stream ended", "stderr": "docs server: 401 Unauthorized"})]
        for name, plan in cases:
            with self.subTest(name=name, plan=plan):
                self.plan(**{name: plan})
                other = "codex" if name != "codex" else "claude"
                state, outcome, _ = self.run_chain(self.body((name, other)))
                self.assertEqual((state, outcome["reason"], outcome["author_providers"]), ("BLOCKED", "unknown", [name]))
        self.plan(codex={"error": "connection reset", "stderr": "docs server: 401 Unauthorized"})
        self.assertEqual(self.run_chain(self.body(("codex", "claude"), max_attempts=1))[1]["reason"], "network")

    def test_a_session_is_never_resumed_by_another_provider(self):
        """Independent review P2-2: Claude's session, then a blocked Codex, then a Codex resume."""
        self.plan(codex={"error": "usage limit reached"}, claude={"error": "internal failure"})
        _, _, task = self.run_chain(self.body(("codex", "claude"), max_attempts=5))
        self.store.ready(task)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "x"}):
            report = Orchestrator(self.store, self.providers).run(task)
        self.assertEqual((report["result"]["provider"], report["result"]["blocked_provider"]), ("claude", "codex"))
        self.plan(); self.store.ready(task)
        report = Orchestrator(self.store, self.providers).run(task)
        self.assertEqual((report["state"], report["result"]["provider"], report["result"]["blocked_provider"]), ("REVIEW_REQUIRED", "codex", None))
        self.assertNotIn("claude-1", self.calls("codex")[-1]["argv"])

    def test_the_handover_note_survives_an_automatic_retry(self):
        self.plan(claude={"error": CLAUDE_LIMIT, "write": "tests/partial.txt"}, codex={"error": "connection reset"})
        self.run_chain(self.body(continue_partial=True))
        runs = self.calls("codex")
        self.assertEqual(len(runs), 2)
        for run in runs: self.assertIn("Unfinished changes from an earlier attempt", run["stdin"])

    def test_partial_changes_stop_by_default_and_continue_only_when_enabled(self):
        self.plan(claude={"error": CLAUDE_LIMIT, "write": "tests/partial.txt"})
        state, result, task = self.run_chain()
        self.assertEqual((state, result["reason"]), ("WAITING_FOR_PROVIDER", "partial_changes_require_review"))
        self.assertEqual(self.names(), ["claude"])
        self.assertEqual(list(result["changed_files"]), ["tests/partial.txt"])
        state, result, _ = self.run_chain(self.body(continue_partial=True))
        self.assertEqual((state, result["provider"], result["switch_reason"]), ("REVIEW_REQUIRED", "codex", "quota_partial_changes"))
        self.assertEqual(result["author_providers"], ["claude", "codex"])
        self.assertIn("tests/partial.txt", self.calls("codex")[0]["stdin"])
        self.assertEqual(list(result["changed_files"]), ["tests/partial.txt"])

    def test_partial_changes_outside_the_scope_are_never_handed_over(self):
        self.plan(claude={"error": CLAUDE_LIMIT, "write": "outside.txt"})
        state, result, _ = self.run_chain(self.body(continue_partial=True))
        self.assertEqual((state, result["reason"]), ("BLOCKED", "changed_files_outside_scope"))
        self.assertEqual(self.names(), ["claude"])

    def test_resume_keeps_an_unfinished_workspace_with_its_own_provider(self):
        """Codex left changes after Claude's quota: a resume must not hand them to Claude."""
        self.plan(claude={"error": CLAUDE_LIMIT}, codex={"error": "usage limit reached", "write": "tests/partial.txt"})
        state, result, task = self.run_chain()
        self.assertEqual((state, result["reason"]), ("WAITING_FOR_PROVIDER", "partial_changes_require_review"))
        self.plan()
        self.store.ready(task)
        report = Orchestrator(self.store, self.providers).run(task)
        self.assertEqual((report["state"], report["result"]["provider"]), ("REVIEW_REQUIRED", "codex"))
        self.assertEqual(self.names(), ["claude", "codex", "codex"])

    def test_automatic_retry_stays_on_the_reached_provider(self):
        self.plan(claude={"error": CLAUDE_LIMIT}, codex={"error": "connection reset"})
        state, result, _ = self.run_chain()
        self.assertEqual((state, result["reason"]), ("FAILED", "network"))
        self.assertEqual(self.names(), ["claude", "codex", "codex"])

    def test_changes_from_an_earlier_attempt_also_need_the_opt_in(self):
        """A failed validation leaves files; the retry's quota must not hand them over silently."""
        for enabled, expected in ((False, "WAITING_FOR_PROVIDER"), (True, "REVIEW_REQUIRED")):
            calls = []
            def claude(request, stop):
                calls.append("claude")
                if len(calls) == 1:
                    (request.cwd / "tests/test_bad.py").write_text("import unittest\nclass B(unittest.TestCase):\n def test_b(self): self.fail()\n", encoding="utf-8")
                    return ExecutionResult()
                return ExecutionResult("error", "quota")
            def codex(request, stop):
                (request.cwd / "tests/test_bad.py").unlink(); return ExecutionResult()
            fake = lambda call: type("Fake", (), {"execute": staticmethod(call), "external_calls": False})()
            state, _, _ = self.run_chain(self.body(("claude", "codex"), continue_partial=enabled),
                                         {"claude": fake(claude), "codex": fake(codex)})
            self.assertEqual(state, expected)

    def test_a_provider_outside_the_list_is_never_used(self):
        self.plan(claude={"error": CLAUDE_LIMIT})
        state, result, _ = self.run_chain(self.body(("claude",)))
        self.assertEqual((state, result["reason"]), ("WAITING_FOR_PROVIDER", "provider_chain_exhausted"))
        self.assertEqual({c["name"] for c in self.calls(runs=False)}, {"claude"})

    def test_listed_model_and_effort_reach_their_provider_only(self):
        body = self.body(("claude", "codex"))
        body["execution"]["providers"] = [{"provider": "claude", "model": "opus"}, {"provider": "codex", "effort": "low"}]
        self.plan(claude={"error": CLAUDE_LIMIT})
        self.assertEqual(self.run_chain(body)[0], "REVIEW_REQUIRED")
        claude, codex = self.calls()
        self.assertIn("opus", claude["argv"]); self.assertNotIn("--effort", claude["argv"])
        self.assertIn('model_reasoning_effort="low"', codex["argv"]); self.assertNotIn("--model", codex["argv"])

    def test_cancel_during_the_login_check_starts_no_model(self):
        body = self.body()
        def cancel(cwd, stop):
            self.store.control(body["task_id"], "cancel"); return "auth", "x"
        with patch.object(self.providers["claude"], "preflight", side_effect=cancel):
            self.assertEqual(self.run_chain(body)[0], "CANCELLED")
        self.assertEqual(self.names(), [])

    def test_single_codex_tasks_are_checked_too(self):
        body = self.body(); body["execution"] = {"preferred_provider": "codex", "timeout_seconds": 30, "total_timeout_seconds": 120}
        with patch.dict(os.environ, {"OPENAI_API_KEY": "x"}):
            state, result, _ = self.run_chain(body)
        self.assertEqual((state, result["reason"]), ("BLOCKED", "billing_path_blocked"))
        body = {**deepcopy(body), "task_id": "TASK-SINGLE"}
        state, result, _ = self.run_chain(body)
        self.assertEqual((state, result["author_providers"]), ("REVIEW_REQUIRED", ["codex"]))
        self.assertNotIn("provider_index", result)

    def test_chain_registration_rejects_anything_implicit(self):
        good = validate(self.body(), self.root)
        self.assertEqual((good["execution"]["preferred_provider"], good["execution"]["continue_partial"]), ("claude", False))
        self.assertEqual(validate(good, self.root), good)
        cases = [({"providers": []}, "invalid_provider_chain"), ({"providers": ["claude"]}, "invalid_provider_chain"),
                 ({"providers": [{"provider": "claude"}, {"provider": "claude"}]}, "invalid_provider_chain"),
                 ({"providers": [{"provider": "claude", "base_url": "x"}]}, "invalid_provider_chain"),
                 ({"providers": [{"provider": "gms"}]}, "unsupported_provider"), ({"providers": [{"provider": "mock"}]}, "unsupported_provider"),
                 ({"providers": [{"provider": "claude", "model": "--bare"}]}, "invalid_orca_model"),
                 ({"providers": [{"provider": "claude", "effort": "huge"}]}, "invalid_orca_effort"),
                 ({"fallback_provider": "gms"}, "provider_chain_conflicts_with_execution"),
                 ({"allow_fallback": True}, "provider_chain_conflicts_with_execution"),
                 ({"preferred_provider": "codex"}, "provider_chain_conflicts_with_execution"),
                 ({"model": "opus"}, "provider_chain_conflicts_with_execution"),
                 ({"continue_partial": "yes"}, "invalid_continue_partial"),
                 ({"runtime": "orca"}, "provider_chain_requires_local_runtime"), ({"routing": {}}, "routing_conflicts_with_explicit_execution")]
        for change, error in cases:
            with self.subTest(change=change), self.assertRaisesRegex(HarnessError, error):
                validate(self.body(**change), self.root)
        body = self.body(); del body["execution"]["providers"]; body["execution"]["continue_partial"] = True
        with self.assertRaisesRegex(HarnessError, "continue_partial_requires_providers"): validate(body, self.root)
        body["execution"] = {}
        self.assertNotIn("providers", validate(body, self.root)["execution"])
        body = self.body(); self.store.create(body)
        with self.assertRaisesRegex(HarnessError, "provider_chain_requires_new_task"):
            self.store.configure(body["task_id"], provider="codex")

    def test_cli_lists_the_three_providers(self):
        available = lambda provider: {"provider": getattr(provider, "name", "codex"), "available": False}
        with patch("baton.cli_providers._CLIProvider.availability", available), \
                patch("baton.execution.CodexCLIProvider.availability", available), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["providers"], workspace=self.root), 0)
        self.assertEqual(set(json.loads(out.getvalue())), {"claude", "codex", "antigravity", "mock"})


if __name__ == "__main__":
    unittest.main()
