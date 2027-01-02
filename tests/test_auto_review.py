"""REVIEW-001: automatic read-only cross-provider review. Fake CLIs and providers; no model is called."""
from copy import deepcopy
import json
import os
from pathlib import Path
from unittest.mock import patch

from baton import auto_review
from baton.auto_review import CLIReview, REVIEWERS, eligible, parse_verdict, prompt_problem, review_material, reviewers
from baton.autocommit import scan_content
from baton.contracts import HarnessError, safe
from baton.execution import ExecutionResult
from baton.isolation import git
from baton.managed import validate
from baton.orchestrator import Orchestrator
from tests import git_sites, test_provider_chain as chain_tests

PASS = json.dumps({"verdict": "PASS", "findings": []})
FINDING = {"file": "tests/new.txt", "line": 1, "problem": "empty input is not handled"}
CHANGES = json.dumps({"verdict": "CHANGES_REQUESTED", "findings": [FINDING]})


def review_prompt(task, manifest, diff, checks):
    """(objective, context, None) as the default reviewer asks it, or the reason why it is not asked."""
    material, missing = review_material(task, manifest, diff, checks); asked = []
    if missing: return None, None, missing
    CLIReview().review(material, lambda *parts: asked.append(parts))
    return (*asked[0], None) if not prompt_problem(*asked[0]) else (None, None, prompt_problem(*asked[0]))


class Scripted:
    """A provider that writes when it is an author and answers from a list when it reviews."""
    def __init__(self, name, log, answers=(), write=True, check=None, on_review=None):
        self.name, self.log, self.answers, self.write = name, log, list(answers), write
        self.check, self.on_review, self.writes = check, on_review, 0

    def preflight(self, cwd, stop): return self.check or (None, "")

    def execute(self, request, stop):
        role = "review" if request.review else "author"
        self.log.append({"name": self.name, "role": role, "context": request.context, "cwd": Path(request.cwd), "task": request,
                         "files": sorted(p.name for p in (Path(request.cwd) / "tests").iterdir())})
        if role == "review":
            if self.on_review: self.on_review(Path(request.cwd))
            answer = self.answers.pop(0)
            return answer if isinstance(answer, ExecutionResult) else ExecutionResult(summary=answer)
        if self.write:
            self.writes += 1
            (Path(request.cwd) / "tests/new.txt").write_text(f"{self.name} {self.writes}", encoding="utf-8")
        return ExecutionResult(summary="author secret conversation")


setUpModule, tearDownModule = git_sites.watch()


class AutoReviewTests(chain_tests.ProviderChainTests):
    """Reuses the chain fixture only; its own tests are removed below."""
    def setUp(self):
        super().setUp(); self.log = []

    def review_body(self, reviewers=("codex",), authors=("claude",), **execution):
        return self.body(authors, review_providers=[{"provider": name} for name in reviewers], **execution)

    def go(self, body=None, **providers):
        return self.run_chain(body or self.review_body(), providers)

    def scripted(self, name, *answers, **options): return Scripted(name, self.log, answers, **options)

    def roles(self): return [(e["name"], e["role"]) for e in self.log]

    def leftovers(self):
        folder = self.store.directory / "reviews"
        return list(folder.iterdir()) if folder.is_dir() else []

    def test_the_core_keeps_its_rules_whatever_a_reviewer_returns(self):
        """SWAP-001 AC-05, AC-06: a reviewer sees only the material and the `ask` function."""
        class Tool:
            external_calls = False
            def __init__(self, names, act): self.names, self.act, self.seen = names, act, []
            def uses(self, entry): return self.names or ()
            def review(self, material, ask): self.seen.append(material); return self.act(ask)
        def asked(ask):
            shown = []; CLIReview().review(tool.seen[-1], lambda *parts: shown.append(parts)); return ask(*shown[0])
        limit = ExecutionResult("error", "quota")
        cases = [(("codex",), lambda ask: (asked(ask), ("PASS", []))[1], PASS, "passed", None, "PASS"),
                 (("codex",), lambda ask: (ask("o", "c"), ("PASS", []))[1], PASS, "stopped", "review_material_not_shown", "review_material_not_shown"),
                 (("codex",), lambda ask: (asked(ask), ("CHANGES_REQUESTED", []))[1], PASS, "stopped", "unreadable_verdict", "unreadable_verdict"),
                 (("codex",), lambda ask: "PASS", PASS, "stopped", "unreadable_verdict", "unreadable_verdict"),
                 (("codex",), lambda ask: ("PASS", []), PASS, "stopped", "unreadable_verdict", "unreadable_verdict"),  # no AI ran
                 (("codex",), lambda ask: (asked(ask), ("PASS", []))[1], ExecutionResult("error", "timeout"), "stopped", "review_failed:timeout", "timeout"),
                 (("codex",), lambda ask: (asked(ask), asked(ask), ("PASS", []))[2], limit, "stopped", "no_independent_reviewer", "quota"),
                 ((), lambda ask: self.fail("ran"), PASS, "stopped", "no_independent_reviewer", "reviewer_not_independent"),
                 (("codex", "claude"), lambda ask: self.fail("ran"), PASS, "stopped", "no_independent_reviewer", "reviewer_not_independent")]
        for n, (names, act, answer, status, reason, outcome) in enumerate(cases):
            tool = Tool(names, act); body = self.review_body(); body["task_id"] = f"T-TOOL-{n}"
            with self.subTest(n=n), patch.dict(REVIEWERS, cli=tool):
                review = self.go(body, claude=self.scripted("claude"), codex=self.scripted("codex", answer))[1]["auto_review"]
                self.assertEqual((review["status"], review["reason"], review["history"][-1]["outcome"]), (status, reason, outcome))
                for material in tool.seen: self.assertNotIn("claude", repr(material).replace("claude 1", ""))
        self.assertEqual(self.leftovers(), [])

    def test_a_change_that_a_second_run_puts_back_is_still_seen(self):
        class Tool:
            external_calls = False
            def uses(self, entry): return ("codex",)
            def review(self, material, ask):
                shown = []; CLIReview().review(material, lambda *parts: shown.append(parts))
                for _ in range(2): ask(*shown[0])
                return "PASS", []
        def flip(folder):
            path = folder / "tests/new.txt"; path.write_text("changed" if path.read_text(encoding="utf-8") == "claude 1" else "claude 1", encoding="utf-8")
        with patch.dict(REVIEWERS, cli=Tool()):
            review = self.go(claude=self.scripted("claude"), codex=self.scripted("codex", PASS, PASS, on_review=flip))[1]["auto_review"]
        self.assertEqual((review["status"], review["reason"], self.roles().count(("codex", "review"))), ("stopped", "reviewer_changed_files", 1))

    def test_a_reviewer_that_calls_out_by_itself_is_not_listed(self):
        with self.assertRaisesRegex(HarnessError, "reviewer_external_calls_forbidden"): reviewers(other=object())

    def test_pass_is_recorded_and_still_waits_for_a_person(self):
        state, result, task = self.go(claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        review = result["auto_review"]
        self.assertEqual((state, review["status"], review["reviewer_provider"], review["fixes"]), ("REVIEW_REQUIRED", "passed", "codex", 0))
        self.assertEqual((review["author_providers"], result["author_providers"]), (["claude"], ["claude"]))
        self.assertTrue(result["validation_passed"])
        self.assertNotIn("review_evidence", result)
        with self.assertRaises(HarnessError): self.store.approve(task, "operator")
        self.assertEqual(git(self.root, "status", "--porcelain").strip(), "")
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(len(git(self.root, "worktree", "list", "--porcelain").split("worktree ")) - 1, 2)

    def test_reviewer_gets_a_copy_and_only_the_needed_material(self):
        self.go(claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        author, review = self.log
        self.assertNotEqual(author["cwd"], review["cwd"])
        self.assertIn("new.txt", review["files"])
        self.assertEqual(review["task"].sandbox, "read-only")
        self.assertIn("+claude 1", review["context"])
        shown = review["task"].objective + review["context"]
        for text in ("Offline chain", "AC1", '"exit_code": 0', "tests/new.txt"): self.assertIn(text, shown)
        for text in ("author secret conversation", "antigravity", "codex", str(author["cwd"])): self.assertNotIn(text, shown)

    def test_without_the_list_nothing_changes(self):
        state, result, _ = self.go(self.body(("claude",)), claude=self.scripted("claude"), codex=self.scripted("codex"))
        self.assertEqual((state, self.roles()), ("REVIEW_REQUIRED", [("claude", "author")]))
        self.assertNotIn("auto_review", result)

    def test_every_author_is_excluded(self):
        self.assertEqual([e["provider"] for e in eligible([{"provider": n} for n in ("codex", "claude", "antigravity")], ["claude", "codex"])], ["antigravity"])
        quota = self.scripted("claude"); quota.execute = lambda *a: ExecutionResult("error", "quota")
        body = self.review_body(("claude", "codex", "antigravity"), ("claude", "codex"))
        _, result, _ = self.go(body, claude=quota, codex=self.scripted("codex"), antigravity=self.scripted("antigravity", PASS))
        self.assertEqual((result["author_providers"], result["auto_review"]["reviewer_provider"]), (["claude", "codex"], "antigravity"))
        body = self.review_body(("claude", "codex"), ("claude", "codex"))
        state, result, _ = self.go(body, claude=quota, codex=self.scripted("codex"))
        self.assertEqual((state, result["auto_review"]["status"], result["auto_review"]["reason"]), ("REVIEW_REQUIRED", "stopped", "no_independent_reviewer"))

    def test_findings_are_fixed_tested_and_reviewed_again(self):
        state, result, _ = self.go(claude=self.scripted("claude"), codex=self.scripted("codex", CHANGES, PASS))
        self.assertEqual(self.roles(), [("claude", "author"), ("codex", "review")] * 2)
        self.assertIn("empty input is not handled", self.log[2]["context"])
        self.assertNotIn("empty input is not handled", self.log[3]["context"])
        self.assertEqual((state, result["auto_review"]["status"], result["auto_review"]["fixes"]), ("REVIEW_REQUIRED", "passed", 1))
        self.assertEqual([h["outcome"] for h in result["auto_review"]["history"]], ["CHANGES_REQUESTED", "PASS"])

    def test_two_fix_rounds_then_a_person(self):
        state, result, _ = self.go(claude=self.scripted("claude"), codex=self.scripted("codex", *[CHANGES] * 5))
        self.assertEqual(len(self.log), 6)
        review = result["auto_review"]
        self.assertEqual((state, review["status"], review["reason"], review["fixes"]), ("REVIEW_REQUIRED", "unresolved", "fix_limit_reached", 2))
        self.assertEqual(review["findings"], [FINDING])

    def test_a_fix_that_fails_its_tests_is_not_reviewed(self):
        class Breaks(Scripted):
            def execute(self, request, stop):
                result = super().execute(request, stop)
                if not request.review and self.writes == 2:
                    (Path(request.cwd) / "tests/test_bad.py").write_text("raise SystemExit(1)\n", encoding="utf-8")
                return result
        state, result, _ = self.go(self.review_body(max_attempts=1), claude=Breaks("claude", self.log), codex=self.scripted("codex", CHANGES, PASS))
        self.assertEqual((state, result["validation_passed"]), ("FAILED", False))
        self.assertEqual(self.roles(), [("claude", "author"), ("codex", "review"), ("claude", "author")])

    def test_the_fix_count_survives_an_automatic_retry(self):
        class BreaksOnce(Scripted):
            def execute(self, request, stop):
                result = super().execute(request, stop)
                bad = Path(request.cwd) / "tests/test_bad.py"
                if not request.review and self.writes == 2: bad.write_text("raise SystemExit(1)\n", encoding="utf-8")
                elif not request.review: bad.unlink(missing_ok=True)
                return result
        # With a level: this sample test (tests/git_sites.py) also reaches what a retry with a level asks Git.
        _, result, _ = self.go(self.body(("claude", "codex"), assurance="standard"), claude=BreaksOnce("claude", self.log), codex=self.scripted("codex", *[CHANGES] * 5))
        self.assertIn("empty input is not handled", self.log[3]["context"])
        self.assertEqual((result["auto_review"]["status"], result["auto_review"]["fixes"]), ("unresolved", 2))
        self.assertEqual(sum(role == "review" for _, role in self.roles()), 3)

    def test_tests_left_out_before_a_fix_or_a_stop_are_still_owed(self):
        """VERIFY-LITE-001 AC-06: the pass that left them out stores no result when its review asks for changes or it is stopped."""
        def planned(**plan):
            return [{"argv": ["python"], "acs": ["AC1"], "exit_code": 0, "planner": {"actual_status": "passed", "effective_tier": "V1", **plan}}]
        left = planned(deferred_modules=["tests.test_rd"])
        with patch.object(Orchestrator, "validate", side_effect=[left, planned()]):
            state, result, _ = self.go(claude=self.scripted("claude"), codex=self.scripted("codex", CHANGES, PASS))
        self.assertEqual((state, result["auto_review"]["status"], result["deferred_modules"]), ("REVIEW_REQUIRED", "passed", ["tests.test_rd"]))
        for control, ended in ((None, "INTERRUPTED"), ("pause", "PAUSED"), ("cancel", "CANCELLED")):
            def stopped(runner, task, *args, **options):
                if control: self.store.control(task["task_id"], control)
                return [{**left[0], "stop_reason": control or "timeout"}]
            with self.subTest(control=control), patch.object(Orchestrator, "validate", stopped):
                state, result, _ = self.go(claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
                self.assertEqual((state, result["reason"], result["deferred_modules"]), (ended, control or "timeout", ["tests.test_rd"]))

    def test_an_author_that_changes_nothing_ends_the_loop(self):
        class Once(Scripted):
            def execute(self, request, stop):
                self.write = self.writes == 0
                return super().execute(request, stop)
        _, result, _ = self.go(claude=Once("claude", self.log), codex=self.scripted("codex", CHANGES))
        self.assertEqual((result["auto_review"]["status"], result["auto_review"]["reason"]), ("stopped", "no_changes_after_findings"))
        self.assertEqual(result["auto_review"]["findings"], [FINDING])

    def test_unreadable_or_contradicting_answers_never_pass(self):
        good = {"verdict": "CHANGES_REQUESTED", "findings": [FINDING]}
        for text in ("", "PASS", "[]", "{}", "null", '{"verdict": "PASS"}', '{"verdict": "pass", "findings": []}', PASS + PASS,
                     json.dumps({"verdict": "PASS", "findings": [FINDING]}), json.dumps({"verdict": "CHANGES_REQUESTED", "findings": []}),
                     json.dumps({**good, "note": "x"}), json.dumps({"verdict": ["PASS"], "findings": []}),
                     json.dumps({**good, "findings": [{**FINDING, "file": "/etc/passwd"}]}),
                     json.dumps({**good, "findings": [{**FINDING, "file": "../x"}]}),
                     json.dumps({**good, "findings": [{**FINDING, "line": True}]}), json.dumps({**good, "findings": [FINDING] * 21}),
                     f"```json\n{PASS}\n```\n```json\n{CHANGES}\n```"):
            with self.subTest(text=text[:60]): self.assertIsNone(parse_verdict(text))
        self.assertIsNone(parse_verdict(f"I cannot approve. A pass would look like this:\n```json\n{PASS}\n```\nbut do not use it."))
        self.assertIsNone(parse_verdict(f"```json\n{PASS}\n```\nActually this is broken, do not approve:\n```python\nx()\n```"))
        self.assertIsNone(parse_verdict(CHANGES[:-1] + ', "verdict": "PASS", "findings": []}'))
        self.assertEqual(parse_verdict(PASS), ("PASS", [])); self.assertEqual(parse_verdict(f"```json\n{PASS}\n```"), ("PASS", []))
        self.assertEqual(parse_verdict(f"Here it is.\n```json\n{CHANGES}\n```\n"), ("CHANGES_REQUESTED", [FINDING]))
        state, result, _ = self.go(claude=self.scripted("claude"), codex=self.scripted("codex", "Looks good, PASS"))
        self.assertEqual((state, result["auto_review"]["status"], result["auto_review"]["reason"]), ("REVIEW_REQUIRED", "stopped", "unreadable_verdict"))

    def test_a_reviewer_that_changes_files_is_void(self):
        def edits(cwd): (cwd / "tests/new.txt").write_text("reviewer", encoding="utf-8")
        def commits(cwd): git(cwd, "-c", "user.name=x", "-c", "user.email=x@example.invalid", "commit", "-qm", "x")
        for action in (edits, commits):
            with self.subTest(action=action.__name__):
                state, result, task = self.go(claude=self.scripted("claude"), codex=self.scripted("codex", PASS, on_review=action))
                self.assertEqual((state, result["auto_review"]["reason"]), ("REVIEW_REQUIRED", "reviewer_changed_files"))
                source = Path(self.store.get(task)["worktree"])
                self.assertEqual((source / "tests/new.txt").read_text(encoding="utf-8"), "claude 1")
        self.assertEqual(self.leftovers(), [])

    def test_reviewer_switching_follows_the_first_stage_rules(self):
        body = lambda: self.review_body(("codex", "antigravity"))
        for blocked in ({"check": ("not_installed", "x")}, {"check": ("auth", "x")}):
            _, result, _ = self.go(body(), claude=self.scripted("claude"), codex=self.scripted("codex", **blocked), antigravity=self.scripted("antigravity", PASS))
            self.assertEqual(result["auto_review"]["reviewer_provider"], "antigravity")
        _, result, _ = self.go(body(), claude=self.scripted("claude"), codex=self.scripted("codex", ExecutionResult("error", "quota")),
                               antigravity=self.scripted("antigravity", PASS))
        self.assertEqual([h["outcome"] for h in result["auto_review"]["history"]], ["quota", "PASS"])
        for blocked, reason in (({"check": ("billing", "OPENAI_API_KEY")}, "billing_path_blocked:OPENAI_API_KEY"),
                                ({"check": ("unverified", "x")}, "login_status_unverified:x")):
            self.log.clear()
            state, result, _ = self.go(body(), claude=self.scripted("claude"), codex=self.scripted("codex", **blocked), antigravity=self.scripted("antigravity", PASS))
            self.assertEqual((state, result["auto_review"]["reason"], len(self.log)), ("REVIEW_REQUIRED", reason, 1))
        _, result, _ = self.go(body(), claude=self.scripted("claude"), codex=self.scripted("codex", ExecutionResult("error", "timeout")),
                               antigravity=self.scripted("antigravity", PASS))
        self.assertEqual(result["auto_review"]["reason"], "review_failed:timeout")

    def test_cancel_during_the_review_wins(self):
        body = self.review_body()
        cancel = lambda cwd: self.store.control(body["task_id"], "cancel")
        state, result, _ = self.go(body, claude=self.scripted("claude"), codex=self.scripted("codex", PASS, on_review=cancel))
        self.assertEqual((state, result["validation_passed"]), ("CANCELLED", False))
        self.assertNotIn("auto_review", result)

    def test_material_that_does_not_fit_goes_to_a_person(self):
        task = {"objective": "o", "acceptance_criteria": ["AC1"], "scope": {"allowed_paths": ["tests"]}}
        reason = lambda diff, count=1: review_prompt(task, dict.fromkeys(range(count), "h"), diff, [])[2]
        head = "diff --git a/x b/x\n"
        self.assertIsNone(reason(head + "+" * (80_000 - len(head))))
        self.assertEqual(reason(head + "+" * 80_000), "review_material_too_large")
        self.assertEqual(reason(head + "+\0"), "review_material_not_text")
        self.assertEqual(reason(head, 2), "review_material_incomplete")
        self.assertEqual(reason(head + "+-----BEGIN RSA PRIVATE KEY-----\n+more"), "review_material_redacted")
        for masked in ('+password = "abc"\n', "+password:\n+BACKDOOR()\n", "+secret=__import__('os').system\n",
                       '+password=b["password"] or "hunter2"\n', '+password = os.environ.get("PW", "hunter2")\n', '+password = "test-hunter2"\n', '+password = "test" + "hunter2"\n',
                       '+password = make("hunter2")\n', "+PASSWORD=real.looking.value\n", '+x = {"API_KEY": "sk-test-key-example"}\n', '+password = "test-key\n+hunter2"\n',
                       '+password=cfg["password"]\n+    or "hunter2",\n', '+password: process.env["PW"]\n+\n+  || "hunter2"\n', '+password="test"\n+  "hunter2"\n', '+password = form.get("x")\n+  .concat("hunter2")\n',
                       '+key = (b["x"], password=b["x"]\n+ if c else "hunter2")\n', '+API_KEY = os.getenv("AIzaSyD4f8Kq2mXw7Lp0Rt5Vb9Nc3Hj6Gs1Ze")\n', '+password=cfg["password"]\n+if prod\n+else "hunter2",\n', '+password=cfg["password"]\n+  # local default\n+  or "hunter2",\n', '+password="test"\n+ f"hunter2"\n',
                       '+f(password=b["p"]) or "hunter2"\n',
                       '+(password = env["X"]) || "hunter2"\n', '+password = "test", "hunter2"\n', '+password = None or "hunter2"\n', "+password = 123456\n", "+password: 12-abc\n", "+PASSWORD=42}x7Kq\n", "+PASSWORD=null;Tr0ub4\n", "+PASSWORD=12))k9\n", '+secret = "private-line-marker"\n', '+password = b["password"],  # hunter2\n'):
            self.assertEqual(reason(head + masked), "review_material_redacted", masked)
            with self.assertRaises(HarnessError, msg=masked): safe(masked)
        for plain in ('+user = authenticate(request, password=b["password"])\n', '+x = {"PASSWORD": os.environ["PGPASSWORD"], "API_KEY": os.getenv(\'K\')}\n',
                      '+row = {"SECRET": true, "password": 3}\n', "+text = '{\"SECRET\": true}\\n'\n", "+secret = None\n",
                      '+user = login(password=b["password"])\n+if user is None:\n', '+{"API_KEY": "test-key",\n+ "HOST": "db"}\n', '+secret = b["secret"]\n\\ No newline at end of file\n', '+secret = b["secret"]\n\n+# next\n+x = 1\n',
                      '+@patch.dict(os.environ, {"BIZINFO_API_KEY": "test-key"})\n', "+secret = 'fixture-only-credential'\n"):
            self.assertIsNone(reason(head + plain), plain); safe(plain)
        scan_content(b'x = {"API_KEY": "test-key"}', "a.py")
        self.assertIsNone(reason(head + '+if line.endswith("PRIVATE KEY-----"): pass  # \ufffd\n'))
        self.assertEqual(review_prompt({**task, "objective": "-----BEGIN RSA PRIVATE KEY-----"}, {"x": "h"}, head, [])[2], "review_material_redacted")
        self.assertEqual(review_prompt({**task, "objective": "csrf_token: must_be_checked before save"}, {"x": "h"}, head, [])[2], "review_material_redacted")
        with patch.object(auto_review, "MAX_DIFF_BYTES", 5):
            _, result, _ = self.go(claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        self.assertEqual((result["auto_review"]["reason"], self.roles()), ("review_material_too_large", [("claude", "author")]))

    def author(self, action):
        """A Claude author whose edit is `action(cwd)`."""
        provider = self.scripted("claude", write=False); original = provider.execute
        def execute(request, stop):
            action(Path(request.cwd)); return original(request, stop)
        provider.execute = execute
        return provider

    def test_hidden_or_masked_content_is_never_passed(self):
        """Independent review P1-1 and P2-1: a part the reviewer cannot see must not be approved."""
        def key(cwd):
            (cwd / "tests/a.py").write_text('M="-----BEGIN RSA PRIVATE KEY-----"\n', encoding="utf-8")
            (cwd / "tests/z.py").write_text("BACKDOOR=1\n", encoding="utf-8")
        def binary(cwd): (cwd / "tests/z.bin").write_bytes(b"\0\xff\1")
        for action, reason in ((key, "review_material_redacted"), (binary, "review_material_not_text"), (lambda cwd: None, "no_changes_to_review")):
            _, result, _ = self.go(claude=self.author(action), codex=self.scripted("codex", PASS))
            self.assertEqual((result["auto_review"]["status"], result["auto_review"]["reason"]), ("stopped", reason))
        def legacy(cwd): (cwd / "tests/z.txt").write_bytes("한글".encode("cp949"))
        def ident(cwd):
            (cwd / "tests/.gitattributes").write_text("*.py ident\n", encoding="utf-8")
            (cwd / "tests/z.py").write_text("x = '$Id: BACKDOOR $'\n", encoding="utf-8")
        for action, reason in ((legacy, "review_material_not_text"), (ident, "review_material_incomplete")):
            _, result, _ = self.go(claude=self.author(action), codex=self.scripted("codex", PASS))
            self.assertEqual((result["auto_review"]["status"], result["auto_review"]["reason"]), ("stopped", reason))
        def attributes(cwd):
            (cwd / "tests/.gitattributes").write_text("*.py -diff\n", encoding="utf-8")
            (cwd / "tests/z.py").write_text("BACKDOOR=1\n", encoding="utf-8")
        for name, value in (("color.ui", "always"), ("diff.noprefix", "true")): git(self.root, "config", name, value)
        _, result, _ = self.go(claude=self.author(attributes), codex=self.scripted("codex", PASS))
        self.assertEqual(result["auto_review"]["status"], "passed")
        self.assertIn("+BACKDOOR=1", self.log[-1]["context"])
        self.assertIn("diff --git a/tests/z.py b/tests/z.py", self.log[-1]["context"]); self.assertNotIn("\x1b", self.log[-1]["context"])

    def test_a_masked_finding_goes_to_a_person(self):
        masked = json.dumps({"verdict": "CHANGES_REQUESTED", "findings": [{**FINDING, "problem": "the password: field is stored unhashed in save()"}]})
        _, result, _ = self.go(claude=self.scripted("claude"), codex=self.scripted("codex", masked))
        self.assertEqual((result["auto_review"]["reason"], len(self.log)), ("findings_redacted", 2))

    def test_a_directory_replaced_by_a_file_can_be_reviewed(self):
        (self.root / "tests/old").mkdir(); (self.root / "tests/old/a.txt").write_text("a", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-qm", "old")
        def replace(cwd):
            (cwd / "tests/old/a.txt").unlink(); (cwd / "tests/old").rmdir(); (cwd / "tests/old").write_text("file", encoding="utf-8")
        _, result, _ = self.go(claude=self.author(replace), codex=self.scripted("codex", PASS))
        self.assertEqual(result["auto_review"]["status"], "passed")

    def test_a_copy_left_by_a_killed_run_is_removed(self):
        body = self.review_body(); left = []
        original = auto_review._remove
        with patch.object(auto_review, "_remove", side_effect=lambda store, target: left.append(target)):
            self.go(body, claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        self.assertEqual(sorted(self.leftovers()), sorted(set(left)))  # the next copy tries again to remove an earlier one
        manifest = self.store.get(body["task_id"])["result"]["changed_files"]
        source = self.store.get(body["task_id"])["worktree"]
        with auto_review.review_copy(self.store, body["task_id"], source, git(self.root, "rev-parse", "HEAD").strip(), manifest) as (copy, _):
            self.assertEqual(self.leftovers(), [copy])
        self.assertEqual(self.leftovers(), [])

    def test_a_pass_never_survives_a_change(self):
        """Independent review P2-2: also when the later run or validation fails."""
        providers = {"claude": self.scripted("claude"), "codex": self.scripted("codex", PASS)}
        body = self.review_body(); self.store.create(body); runner = Orchestrator(self.store, providers); runner.run(body["task_id"])
        tree = Path(self.store.get(body["task_id"])["worktree"])
        (tree / "tests/test_bad.py").write_text("raise SystemExit(1)\n", encoding="utf-8")
        runner.verify(body["task_id"])
        row = self.store.get(body["task_id"])
        self.assertEqual((row["state"], row["result"]["auto_review"]["status"]), ("FAILED", "stale"))
        # A verification that stops on scope before it checks anything.
        body = self.review_body(); self.store.create(body)
        runner = Orchestrator(self.store, {"claude": self.scripted("claude"), "codex": self.scripted("codex", PASS)}); runner.run(body["task_id"])
        (Path(self.store.get(body["task_id"])["worktree"]) / "outside.txt").write_text("x", encoding="utf-8")
        runner.verify(body["task_id"])
        row = self.store.get(body["task_id"])
        self.assertEqual((row["state"], row["result"]["auto_review"]["status"]), ("BLOCKED", "stale"))
        # A pause right after the PASS was stored, then an author run that fails.
        body = self.review_body(max_attempts=3); self.store.create(body)
        real = self.store.update
        def update(task, lease, state, **values):
            row = real(task, lease, state, **values)
            if (values.get("result") or {}).get("auto_review", {}).get("status") == "passed": self.store.control(task, "pause")
            return row
        runner = Orchestrator(self.store, {"claude": self.scripted("claude"), "codex": self.scripted("codex", PASS)})
        with patch.object(self.store, "update", side_effect=update): runner.run(body["task_id"])
        self.assertEqual(self.store.get(body["task_id"])["state"], "PAUSED")
        self.store.ready(body["task_id"])
        broken = self.scripted("claude"); broken.execute = lambda *a: ExecutionResult("error", "unknown")
        Orchestrator(self.store, {"claude": broken}).run(body["task_id"])
        row = self.store.get(body["task_id"])
        self.assertEqual((row["state"], row["result"]["auto_review"]["status"]), ("BLOCKED", "stale"))
        record = {"status": "passed", "manifest_hash": auto_review.manifest_hash({"a": "h"}, "base1")}
        self.assertIsNone(auto_review.outdated(record, {"a": "h"}, "base1"))
        self.assertEqual(auto_review.outdated(record, {"a": "h"}, "base2")["status"], "stale")
        open_fix = auto_review.outdated({**record, "status": "changes_requested", "fixes": 1}, {"a": "h"}, "base2")
        self.assertEqual((open_fix["status"], open_fix["fixes"]), ("stale", 2))

    def test_a_failed_verify_keeps_open_findings(self):
        body = self.review_body(); self.store.create(body)
        claude = self.scripted("claude"); write = claude.execute; calls = []
        def execute(*args):
            calls.append(1); return write(*args) if len(calls) == 1 else ExecutionResult("error", "unknown")
        claude.execute = execute
        runner = Orchestrator(self.store, {"claude": claude, "codex": self.scripted("codex", CHANGES)}); runner.run(body["task_id"])
        before = self.store.get(body["task_id"])["result"]["auto_review"]
        self.assertEqual(before["status"], "changes_requested")
        (Path(self.store.get(body["task_id"])["worktree"]) / "tests/test_bad.py").write_text("raise SystemExit(1)\n", encoding="utf-8")
        runner.verify(body["task_id"])
        row = self.store.get(body["task_id"])
        self.assertEqual((row["state"], row["result"]["auto_review"]), ("FAILED", before))

    def test_a_later_validation_of_other_files_makes_the_review_stale(self):
        runner = Orchestrator(self.store, {"claude": self.scripted("claude"), "codex": self.scripted("codex", PASS)})
        body = self.review_body(); self.store.create(body); runner.run(body["task_id"])
        row = self.store.get(body["task_id"])
        runner.verify(body["task_id"])
        self.assertEqual(self.store.get(body["task_id"])["result"]["auto_review"]["status"], "passed")
        (Path(row["worktree"]) / "tests/new.txt").write_text("edited by a person", encoding="utf-8")
        runner.verify(body["task_id"])
        self.assertEqual(self.store.get(body["task_id"])["result"]["auto_review"]["status"], "stale")

    def test_real_adapters_review_read_only(self):
        for name in ("codex", "antigravity"):
            self.plan(claude={"write": "tests/new.txt"})
            state, result, _ = self.run_chain(self.review_body((name,)))
            # The fake CLI answers "done", which is no verdict.
            self.assertEqual((state, result["auto_review"]["status"], result["auto_review"]["reviewer_provider"]), ("REVIEW_REQUIRED", "stopped", name))
            call = self.calls(name)[-1]
            self.assertIn("read-only" if name == "codex" else "plan", call["argv"])
            self.assertNotIn("Edit files with your file tools", call["stdin"])
        self.plan(codex={"write": "tests/new.txt"})
        self.run_chain(self.review_body(("claude",), ("codex",)))
        self.assertIn("Read,Glob,Grep", self.calls("claude")[-1]["argv"])
        self.assertIn("This is a read-only review", self.calls("claude")[-1]["stdin"])

    def test_registration_rejects_a_reviewer_that_is_the_only_author(self):
        for reviewers, error in ((["claude"], "review_requires_another_provider"), (["codex", "codex"], "invalid_review_providers"),
                                 ([], "invalid_review_providers"), (["gms"], "unsupported_provider")):
            with self.subTest(reviewers=reviewers), self.assertRaisesRegex(HarnessError, error):
                validate(self.review_body(reviewers), self.root)
        body = self.review_body(); del body["execution"]["providers"]
        with self.assertRaisesRegex(HarnessError, "review_providers_requires_providers"): validate(body, self.root)
        good = validate(self.review_body(), self.root)
        self.assertEqual(validate(deepcopy(good), self.root), good)


for _name in dir(chain_tests.ProviderChainTests):
    if _name.startswith("test_") and _name not in vars(AutoReviewTests):
        setattr(AutoReviewTests, _name, None)
