"""SWAP-001 AC-09, AC-10, AC-11: the same tests for every registered adapter, with fake programs. No model is called."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from baton import author_report
from baton.adapter_settings import disabled_ais, knowledge_sources
from baton.auto_review import REVIEWERS, FORMAT, Material
from baton.contracts import HarnessError
from baton.execution import RunRequest
from baton.isolation import git
from baton.knowledge import KNOWLEDGE, search
from baton.managed import ManagedStore, validate
from baton.managed_cli import main
from baton.memory import authors
from baton.observability import normalize_usage
from baton.orchestrator import Orchestrator
from baton.providers import PROVIDERS, check_provider, create_providers, listed
from baton.subscription import strip_env
from tests.fourth_ai import FOURTH

# Reads its plan, answers the login question, and otherwise prints the planned lines as the model run.
FAKE = r'''import json, os, sys, time
from pathlib import Path
plan, argv = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), sys.argv[2:]
with open(sys.argv[1] + ".env", "a", encoding="utf-8") as log: log.write(json.dumps(sorted(os.environ)) + "\n")  # also of helper calls
if argv == ["--version"]: print("codex-cli 0.164.0"); sys.exit(0)
if argv == plan["status_args"]:
    code, out, err = plan["login"]; print(out); print(err, file=sys.stderr); sys.exit(code)
text = sys.stdin.buffer.read().decode("utf-8")
with open(sys.argv[1] + ".log", "a", encoding="utf-8") as log:
    log.write(json.dumps({"argv": argv, "stdin": text, "env": sorted(os.environ)}) + "\n")
if plan.get("write"): Path(plan["write"]).write_text("x", encoding="utf-8")
time.sleep(plan.get("sleep", 0))
for line in plan["lines"]: print(line if isinstance(line, str) else json.dumps(line), flush=True)
sys.exit(plan.get("code", 0))
'''


def codex(text, error):
    return [{"type": "thread.started", "thread_id": "t"}, {"type": "turn.started"},
            {"type": "turn.failed", "error": {"message": error}} if error else {"type": "item.completed", "item": {"type": "agent_message", "text": text}},
            *([] if error else [{"type": "turn.completed", "usage": {"input_tokens": 3, "output_tokens": 2}}])]


# What each program prints: (signed in, signed out, run lines, arguments that only a read-only run has).
# A new adapter needs a line here, or `test_every_adapter_has_its_samples` fails.
SAMPLES = {
    "codex": ((0, "Logged in using ChatGPT", ""), (1, "", "Not logged in"), codex, ["--sandbox", "read-only"]),
    "claude": ((0, '{"loggedIn": true, "authMethod": "claude.ai"}', ""), (1, '{"loggedIn": false}', ""),
               lambda text, error: [{"type": "result", "subtype": "success", "is_error": bool(error), "result": error or text,
                                     "usage": {"input_tokens": 3, "output_tokens": 2}}], ["--tools", "Read,Glob,Grep"]),
    "antigravity": ((0, "", ""), (1, "", ""), lambda text, error: [{"event": "result", "result": {
        "status": "ERROR" if error else "SUCCESS", "response": text, "usage": {"input_tokens": 3, "output_tokens": 2}, **({"error": error} if error else {})}}],
                    ["--mode", "plan"]),
    "fourth": ((0, "member", ""), (0, "guest", ""), lambda text, error: [{"answer": text, "error": error, "usage": {"input_tokens": 3, "output_tokens": 2}}],
               ["--access", "read"]),
}
LIMIT = "You've hit your usage limit. Try again at 3:05 PM."


class Base(unittest.TestCase):
    """All registered AIs plus the fourth, whose registration is the only thing added."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.temp = Path(temp.name).resolve()
        self.home, self.root = self.temp / "home", self.temp / "repo"
        (self.root / "tests").mkdir(parents=True); self.home.mkdir()
        listing = patch.dict(PROVIDERS, fourth=FOURTH); listing.start(); self.addCleanup(listing.stop)
        clean = {k: v for k, v in os.environ.items() if k not in strip_env(*PROVIDERS) and k not in {"CLAUDE_CONFIG_DIR", "CODEX_HOME"}}
        clean.update(HOME=str(self.home), USERPROFILE=str(self.home), BATON_HOME=str(self.home / "baton"))
        environment = patch.dict(os.environ, clean, clear=True); environment.start(); self.addCleanup(environment.stop)
        script = self.temp / "fake.py"; script.write_text(FAKE, encoding="utf-8")
        self.providers = {name: provider for name, provider in create_providers().items() if name in listed()}
        for name, provider in self.providers.items():
            fake = patch.object(provider, "_command", return_value=[sys.executable, str(script), str(self.temp / name)]); fake.start(); self.addCleanup(fake.stop)
            self.plan(name)

    def plan(self, name, text="done", error="", login=None, **more):
        signed_in, _, lines, _ = SAMPLES[name]
        (self.temp / name).write_text(json.dumps({"status_args": list(PROVIDERS[name].subscription.status_args), "login": login or signed_in,
                                                  "lines": lines(text, error), "code": 1 if error else 0, **more}), encoding="utf-8")

    def runs(self, name):
        log = Path(str(self.temp / name) + ".log")
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []

    def check(self, name, stop=lambda: None): return check_provider(name, self.providers[name], self.root, stop, self.root)

    def run_one(self, name, stop=lambda: None, **values):
        checked = self.check(name)
        self.assertIsNone(checked.refused, checked.detail)
        checked._stop = stop
        return checked.run(RunRequest("goal", "context", self.root, listed=True, **{"timeout_seconds": 30, **values}))


class RunContract(Base):
    def each(self):
        for name in self.providers:
            with self.subTest(name=name): yield name

    def test_every_adapter_has_its_samples(self):
        self.assertEqual(set(SAMPLES), set(self.providers)); self.assertEqual(set(self.providers), set(listed()))

    def test_billing_settings_stop_before_any_process(self):
        for name in self.each():
            variables = PROVIDERS[name].subscription.billing_env
            if variables: change = patch.dict(os.environ, {variables[0]: "x"})
            else:
                settings = self.home / ".gemini/antigravity-cli/settings.json"; settings.parent.mkdir(parents=True)
                settings.write_text('{"useG1Credits": true}', encoding="utf-8"); change = patch.dict(os.environ, {})
            with change, patch("baton.execution.run_process", side_effect=AssertionError("started")), \
                    patch("baton.cli_providers.run_process", side_effect=AssertionError("started")):
                self.assertEqual(self.check(name).refused, "billing")

    def test_signed_out_and_missing_programs_are_told_apart(self):
        for name in self.each():
            self.plan(name, login=SAMPLES[name][1]); self.assertEqual(self.check(name).refused, "auth")
            self.plan(name, login=(7, "?", "")); self.assertEqual(self.check(name).refused, "unverified")
            with patch.object(self.providers[name], "_command", side_effect=FileNotFoundError): self.assertEqual(self.check(name).refused, "not_installed")
            self.assertEqual(self.runs(name), [])

    def test_a_used_up_window_is_quota_with_its_reset_time(self):
        for name in self.each():
            self.plan(name, error=LIMIT); result = self.run_one(name)
            self.assertEqual((result.status, result.error, result.reset_at is not None), ("error", "quota", PROVIDERS[name].reports_reset))

    def test_unreadable_output_is_never_a_success(self):
        for name in self.each():
            for lines in ([], ["no json"], [{"type": "other"}]):
                self.plan(name, lines=lines); result = self.run_one(name)
                self.assertEqual((result.status, result.error), ("error", "unknown"))

    def test_cancel_ends_the_program(self):
        for name in self.each():
            self.plan(name, sleep=30); began = time.monotonic()
            result = self.run_one(name, stop=lambda: "cancel" if self.runs(name) else None)
            self.assertEqual((result.status, result.error), ("error", "cancel")); self.assertLess(time.monotonic() - began, 20)

    def test_read_only_reaches_the_program(self):
        for name in self.each():
            marks = SAMPLES[name][3]
            self.assertEqual(self.run_one(name, sandbox="read-only", review=True).status, "success"); self.run_one(name)
            read, write = (json.dumps(run["argv"]) for run in self.runs(name))
            self.assertIn(json.dumps(marks)[1:-1], read); self.assertNotIn(json.dumps(marks)[1:-1], write)
            self.assertEqual(self.run_one(name, sandbox="danger-full-access").error, "permission")

    def test_secrets_are_masked_and_billing_variables_removed(self):
        for name in self.each():
            self.plan(name, text="found password=hunter2secret here")
            others = {variable: "x" for other, spec in PROVIDERS.items() if other != name and spec.subscription for variable in spec.subscription.billing_env}
            with patch.dict(os.environ, others): result = self.run_one(name)
            self.assertEqual(result.status, "success"); self.assertNotIn("hunter2secret", result.summary); self.assertIn("found", result.summary)
            self.assertEqual({variable.upper() for variable in others} & {key for line in Path(str(self.temp / name) + ".env").read_text(encoding="utf-8").splitlines() for key in json.loads(line)}, set())

    def test_token_counts_are_read(self):
        for name in self.each():
            seen = []; self.run_one(name, usage_sink=seen.append)
            usage = normalize_usage(name, seen[0]["usage"])
            self.assertEqual((seen[0]["provider"], usage["normalized_usage"]["output_total"]), (name, 2)); self.assertNotIn("unsupported_provider", usage["validation_flags"])


class OtherContracts(Base):
    def test_every_knowledge_source_only_reads(self):
        git(self.root, "init", "-q"); before = sorted(self.temp.rglob("*"))
        for name, source in KNOWLEDGE.items():
            with self.subTest(name=name):
                one = source(self.root, home=self.home / "baton")
                self.assertEqual(one.search("word", 5), [])
                with self.assertRaisesRegex(HarnessError, "knowledge_not_found"): one.get("x")
        self.assertEqual(sorted(self.temp.rglob("*")), before)

    def test_every_reviewer_names_its_ais_and_judges_only_what_it_was_given(self):
        material = Material("goal", ("AC1",), ("tests",), ("tests/a.py",), "diff --git a/x b/x\n+one\n", "[]")
        for name, tool in REVIEWERS.items():
            with self.subTest(name=name):
                self.assertIn("codex", tool.uses({"provider": "codex"})); asked = []
                def ask(objective, context): asked.append(objective + context); return '{"verdict": "PASS", "findings": []}'
                self.assertEqual(tool.review(material, ask), ("PASS", []))
                for part in ("goal", "AC1", "+one", FORMAT): self.assertIn(part, asked[0])
                self.assertIsNone(tool.review(material, lambda *parts: None)); self.assertIsNone(tool.review(material, lambda *parts: "looks good"))


class Tasks(Base):
    def setUp(self):
        super().setUp()
        git(self.root, "init", "-q"); git(self.root, "config", "user.email", "offline@example.invalid"); git(self.root, "config", "user.name", "Offline test")
        (self.root / "tests/test_value.py").write_text("import unittest\nclass V(unittest.TestCase):\n def test_v(self): pass\n", encoding="utf-8")
        (self.root / ".gitignore").write_text(".local_runtime/\n__pycache__/\n", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-q", "-m", "fixture")
        self.store, self.count = ManagedStore(self.root / ".local_runtime/harness-managed", self.root), 0

    def body(self, *authors, reviewers=(), **execution):
        self.count += 1
        return {"task_id": f"T-{self.count}", "objective": "Offline", "acceptance_criteria": ["AC1"], "scope": {"allowed_paths": ["tests"], "forbidden_paths": []},
                "validation": [{"argv": ["python", "-m", "unittest", "discover", "-s", "tests"], "acs": ["AC1"]}],
                "execution": {"providers": [{"provider": name} for name in authors], "timeout_seconds": 60, "total_timeout_seconds": 240,
                              **({"review_providers": [{"provider": name} for name in reviewers]} if reviewers else {}), **execution}}

    def go(self, *authors, **execution):
        body = self.body(*authors, **execution); self.store.create(body)
        report = Orchestrator(self.store, self.providers).run(body["task_id"])
        return report["state"], report["result"]

    def personal(self, value, project=False):
        path = self.root / "tooling/baton-adapters.json" if project else self.home / "baton/settings.json"
        path.parent.mkdir(parents=True, exist_ok=True); path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")

    def test_the_fourth_ai_writes_takes_over_and_reviews(self):
        self.plan("claude", error=LIMIT); self.plan("fourth", write="tests/new.txt"); self.plan("codex", text='{"verdict": "PASS", "findings": []}')
        state, result = self.go("claude", "fourth", reviewers=("codex",))
        self.assertEqual((state, result["provider"], result["previous_provider"], result["auto_review"]["status"]), ("REVIEW_REQUIRED", "fourth", "claude", "passed"))
        self.plan("codex", write="tests/new.txt"); self.plan("fourth", text='{"verdict": "PASS", "findings": []}')
        state, result = self.go("codex", reviewers=("fourth",))
        self.assertEqual((state, result["auto_review"]["reviewer_provider"], result["auto_review"]["status"]), ("REVIEW_REQUIRED", "fourth", "passed"))

    def test_the_fourth_ai_is_known_everywhere_by_its_registration(self):
        body = self.body("codex"); del body["execution"]["providers"]; self.store.create(body)
        output = io.StringIO()
        with redirect_stdout(output): main(["provider", "--task", body["task_id"], "--name", "fourth"], workspace=self.root)
        self.assertIn("unsupported_provider", output.getvalue())  # a known name, only not one that runs without `providers`
        self.assertIn("fourth", authors())
        self.assertIn("FOURTH_API_KEY", strip_env()); self.assertIn("FOURTH_API_KEY", strip_env("claude"))
        from baton.execution import GMSProvider, RunRequest
        with patch.object(GMSProvider, "availability", return_value={"available": True}), patch("baton.execution._load_gms", return_value=(None, lambda *a, **k: {}, None)), \
                patch("baton.execution.run_process", return_value=(1, "", "", None)) as child:
            self.assertEqual(GMSProvider().execute(RunRequest("o", cwd=self.root, draft={"task_id": "T"}), lambda: None).error, "uncertain")
        self.assertIn("FOURTH_API_KEY", child.call_args.kwargs["env_remove"])
        with patch.dict(PROVIDERS):
            del PROVIDERS["fourth"]
            with self.assertRaisesRegex(HarnessError, "unsupported_provider"): validate(self.body("fourth"), self.root)

    # -- AC-09

    def test_an_author_report_is_kept_only_when_the_task_asks_for_it(self):
        block = lambda text: "Done.\n```baton-report\n" + text + "\n```"
        good = {"question": "Which one?", "notes": ["a", "b"]}
        self.plan("claude", text="x" * 13_000 + "\n" + block(json.dumps(good)), write="tests/new.txt")
        state, result = self.go("claude", author_report=True)
        self.assertEqual((state, result["author_report"]), ("REVIEW_REQUIRED", {"status": "received", **good, "provider": "claude"}))
        self.assertIn(author_report.GUIDE, self.runs("claude")[0]["stdin"])
        for text, status in ((block(json.dumps({"notes": ["mail someone@example.invalid"]})), "sensitive"), (block('{"notes": "someone@example.invalid"}'), "invalid")):
            with self.subTest(status=status):
                self.plan("claude", text=text, write="tests/new.txt"); _, result = self.go("claude", author_report=True)
                self.assertEqual((result["author_report"]["status"], result["summary"]), (status, f"Done.\n[baton-report dropped: {status}]"))
                self.assertNotIn("someone@", json.dumps(self.store.events()))
        self.plan("claude", text="Done.", write="tests/new.txt"); before = len(self.runs("claude"))
        state, result = self.go("claude")
        self.assertNotIn("author_report", result); self.assertNotIn("baton-report", self.runs("claude")[before]["stdin"])
        with self.assertRaisesRegex(HarnessError, "invalid_author_report"): validate(self.body("claude", author_report="yes"), self.root)
        for text, status in (("no block", "none"), (block("{}"), "invalid"), (block('{"approved": true}'), "invalid"), (block('{"notes": "a"}'), "invalid"),
                             (block('{"question": ""}'), "invalid"), (block('{"question": "a", "question": "b"}'), "invalid"), (block("[" * 9000), "invalid"),
                             (block(json.dumps({"notes": ["a"] * 6})), "invalid"), (block(json.dumps({"notes": ["a" * 501]})), "invalid"),
                             (block(json.dumps(good)) * 2, "invalid"), ("```baton-report\n{", "invalid"), (block('{"notes": ["\\ud800"]}'), "invalid"),
                             (block('{"notes": ["ok", "password=hunter2secret"]}'), "sensitive"), (block('{"notes": ["token=abcdef1234567890"]}'), "sensitive"), (block('{"notes": ["ok", "token [REDACTED]"]}'), "sensitive"),
                             (block('{"notes": ["ok"]}').replace("\n", "\r\n"), "received")):
            with self.subTest(text=text[:60]):
                found = author_report.read(text); self.assertEqual(found["status"], status)
                self.assertEqual(set(found), {"status", "question", "notes"} if status == "received" else {"status"})

    # -- AC-10

    def test_either_settings_file_switches_an_ai_off(self):
        self.personal({"disabled_ais": ["claude"]}); self.personal({"disabled_ais": ["codex"]}, project=True)
        self.assertEqual(disabled_ais(self.root), {"claude", "codex"})
        state, result = self.go("claude", "antigravity")
        self.assertEqual((state, result["reason"], result["blocked_provider"]), ("BLOCKED", "provider_disabled_by_settings", "claude"))
        self.plan("antigravity", write="tests/new.txt")
        review = self.go("antigravity", reviewers=("codex", "fourth"))[1]["auto_review"]
        self.assertEqual((review["status"], review["reason"].split(":")[0]), ("stopped", "provider_disabled_by_settings"))
        self.assertEqual((self.runs("claude"), self.runs("codex"), self.runs("fourth")), ([], [], []))

    def test_wrong_settings_stop_instead_of_choosing_something_else(self):
        for value, expected in (({"disabled_ais": ["cluade"]}, "unknown_adapter_name"), ({"knowledge_sources": ["wikis"]}, "unknown_adapter_name"),
                                ({"disabled_ais": "claude"}, "invalid_adapter_settings"), ({"wiki_dir": "x"}, "invalid_adapter_settings"),
                                ({"allow_api_keys": True}, "invalid_adapter_settings"), ("{", "invalid_adapter_settings"), ("[" * 15_000, "invalid_adapter_settings"),
                                ('{"disabled_ais": ["claude"], "disabled_ais": []}', "invalid_adapter_settings")):
            with self.subTest(value=value):
                self.personal(value); checked = self.check("claude")
                self.assertEqual((checked.refused, checked.detail), ("disabled", expected))
                with self.assertRaisesRegex(HarnessError, expected): search(self.root, "word")
        self.assertEqual(self.runs("claude"), [])

    def test_a_person_chooses_the_knowledge_sources(self):
        self.assertEqual(knowledge_sources(self.root), ("memory", "wiki", "rd", "docs"))
        self.personal({"knowledge_sources": ["wiki"]}, project=True); self.assertEqual(knowledge_sources(self.root), ("wiki",))
        self.personal({"knowledge_sources": ["rd", "memory"]}); self.assertEqual(knowledge_sources(self.root), ("rd", "memory"))
        with patch.dict(KNOWLEDGE, wiki=lambda *a, **k: self.fail("asked")): self.assertEqual(search(self.root, "word")["status"], "ok")

    def test_a_linked_settings_folder_is_refused(self):
        other = self.home / "elsewhere"; other.mkdir(parents=True); (other / "baton-adapters.json").write_text("{}", encoding="utf-8")
        link = self.root / "tooling"
        if os.name == "nt":  # a junction needs no special right
            import _winapi
            _winapi.CreateJunction(str(other), str(link))
        else: link.symlink_to(other, target_is_directory=True)
        with self.assertRaisesRegex(HarnessError, "invalid_adapter_settings"): disabled_ais(self.root)

    def test_settings_in_a_task_workspace_change_nothing(self):
        self.personal({"disabled_ais": ["claude"]}, project=True); git(self.root, "add", "."); git(self.root, "commit", "-q", "-m", "settings")
        other = self.temp / "other"; git(self.root, "worktree", "add", "-q", "--detach", str(other))
        (other / "tooling/baton-adapters.json").write_text("{}", encoding="utf-8")
        self.assertEqual(disabled_ais(other), {"claude"})
        with patch("baton.wiki_home._git_bytes", side_effect=HarnessError("memory_git_timeout")), self.assertRaisesRegex(HarnessError, "memory_git_timeout"):
            disabled_ais(other)  # not knowing the original folder is not the same as nothing being switched off
        self.assertEqual(disabled_ais(self.temp / "home"), set())


if __name__ == "__main__":
    unittest.main()
