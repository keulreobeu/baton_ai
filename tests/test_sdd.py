"""SDD failure boundaries. Only synthetic repositories and fake document payloads."""
from copy import deepcopy
import hashlib
import io
import json
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from scripts import check_sdd as sdd


class SddTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.spec = "docs/specs/F-001.md"
        self.task = "docs/tasks/TASK-F-001.md"
        self.registry = {"schema_version": 1, "baseline_commit": "a" * 40,
            "documents": [self.spec, self.task], "features": [{"id": "F-001", "spec": self.spec,
            "requirements": [{"id": "F-001-REQ-01", "acs": ["F-001-AC-01"]}],
            "acs": [{"id": "F-001-AC-01", "tests": [{"file": "tests/test_contract.py", "symbol": "T.test_ok"}]}]}]}
        self.write(self.spec, '```toml\nkind="spec"\nid="F-001"\nstatus="approved"\nowner="fixture"\nrevision=1\napproved_by="fixture operator"\napproved_at="2026-11-03"\napproval_ref="synthetic"\n```\n## F-001-REQ-01\n## F-001-AC-01\n')
        self.task_text = '```toml\nkind="task"\nid="TASK-F-001"\nstatus="in_progress"\nowner="fixture"\nlevel=1\nspecs=["docs/specs/F-001.md"]\nscope=["src", "README.md", "docs/tasks/TASK-F-001.md"]\nacs=["F-001-AC-01"]\n{extra}```\n'
        self.set_task()
        self.write("tests/test_contract.py", 'import unittest\nclass T(unittest.TestCase):\n def test_ok(self): pass\n')
        self.write("docs/evidence.md", "Synthetic local evidence; no provider execution.\n")
        self.save_registry()

    def write(self, name, text):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def set_task(self, *, state="in_progress", extra=""):
        self.write(self.task, self.task_text.replace('status="in_progress"', 'status="' + state + '"').replace("{extra}", extra))

    def save_registry(self):
        self.write("docs/sdd/traceability.json", json.dumps(self.registry))

    def check(self, changed=()):
        return sdd.validate(self.root, changed=list(changed))

    def rejected(self, code, *, changed=()):
        with self.assertRaisesRegex(sdd.SddError, "^" + code + "$"):
            self.check(changed)

    def verification(self, result="passed", **counts):
        values = dict(tests_run=1, failures=0, errors=0, skipped=0, expected_failures=0, **{})
        values.update(counts)
        return '\n[[verification]]\ncommand="python -m unittest"\nresult="' + result + '"\nevidence="docs/evidence.md"\nacs=["F-001-AC-01"]\n' + ''.join(f'{k}={v}\n' for k, v in values.items())

    def git(self, *args):
        result = subprocess.run(["git", "--no-optional-locks", "-C", str(self.root), *args], capture_output=True)
        self.assertEqual(result.returncode, 0, "synthetic Git fixture command failed")
        return result.stdout.decode().strip()

    def init_git(self):
        self.git("init")
        self.git("config", "user.name", "Offline fixture")
        self.git("config", "user.email", "offline@example.invalid")
        self.write("seed.txt", "baseline\n")
        self.git("add", "seed.txt"); self.git("commit", "-m", "fixture")
        self.registry["baseline_commit"] = self.git("rev-parse", "HEAD")
        self.save_registry()

    def test_policy_is_read_only(self):
        self.write("connected/AGENTS.md", "Do not replace project policy.\n")
        self.write("connected/.claude/skills/custom/SKILL.md", "Unowned skill\n")
        paths = list(self.root.rglob("*"))
        before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}
        self.assertEqual(self.check()["status"], "PASS")
        after = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}
        self.assertEqual(before, after)

    def test_the_same_test_file_is_parsed_once(self):
        """VERIFY-LITE-001 AC-08: hundreds of references name the same files. A changed file is read again."""
        self.write("tests/test_many.py", "import unittest\nclass T(unittest.TestCase):\n def test_a(self): pass\n @unittest.skip('x')\n def test_b(self): pass\n")
        look = lambda name: sdd.test_reference(lambda file: sdd.read(self.root, file), {"file": "tests/test_many.py", "symbol": "T." + name})
        real, seen = sdd.ast.parse, []; sdd._test_symbols.cache_clear()
        with patch.object(sdd.ast, "parse", lambda *a, **k: seen.append(1) or real(*a, **k)):
            self.assertEqual((look("test_a"), look("test_b"), look("test_a"), len(seen)), (True, False, True, 1))
            with self.assertRaisesRegex(sdd.SddError, "MISSING_TEST"): look("test_c")
            self.write("tests/test_many.py", "class T:\n def test_c(self): pass\n"); self.assertTrue(look("test_c"))
            with self.assertRaisesRegex(sdd.SddError, "MISSING_TEST"): look("test_a")
            self.write("tests/test_many.py", "class T(:\n")
            for _ in range(2):
                with self.assertRaisesRegex(sdd.SddError, "INVALID_TEST_SOURCE"): look("test_c")

    def test_l0_is_explicit_and_rules_are_not_exempt(self):
        self.assertEqual(sdd.validate(self.root, changed=["README.md"], readme_only=True)["status"], "PASS")
        with self.assertRaisesRegex(sdd.SddError, "INVALID_L0_EXEMPTION"):
            sdd.validate(self.root, changed=["AGENTS.md"], readme_only=True)
        self.assertGreaterEqual(sdd.required_level("AGENTS.md"), 2)
        self.assertEqual(sdd.required_level("src/baton/shutdown.py"), 3)
        self.assertEqual(sdd.required_level(".github/workflows/verify.yml"), 3)
        self.assertEqual(sdd.required_level("scripts/verify_environment.py"), 3)
        self.assertEqual(sdd.required_level("scripts/suite_groups.py"), 3)
        self.assertGreaterEqual(sdd.required_level(".claude/skills/custom/SKILL.md"), 2)

    def test_templates_match_contract(self):
        actual = Path(__file__).resolve().parents[1]
        for kind in ("spec", "task", "plan", "adr"):
            meta, _ = sdd.document(actual, "docs/templates/" + kind + ".md")
            self.assertEqual(meta["kind"], kind)
            self.assertIn(meta["status"], sdd.STATES[kind])

    def test_bad_metadata_and_duplicates(self):
        self.write(self.task, '```toml\nkind="task"\nthis is invalid\n```')
        self.rejected("INVALID_TOML")
        self.set_task(state="completed"); self.rejected("INVALID_STATE")
        self.set_task()
        self.registry["documents"].append(self.task); self.save_registry()
        self.rejected("INVALID_DOCUMENTS")
        self.registry["documents"].pop(); self.registry["features"][0]["requirements"].append(deepcopy(self.registry["features"][0]["requirements"][0])); self.save_registry()
        self.rejected("DUPLICATE_ID")

    def test_paths_reject_escape_and_absolute(self):
        for name in ("../outside.md", "/outside.md", "C:/outside.md", "docs\\spec.md", "docs/../x", "./README.md", "docs/.env", "docs/.env.production", "docs/NUL.md", "docs/policy.md.", "docs/policy.md "):
            with self.subTest(name=name), self.assertRaises(sdd.SddError): sdd.path(self.root, name, exists=False)
        self.registry["documents"][0] = "missing.md"; self.save_registry()
        self.rejected("MISSING_FILE")

    def test_symlink_before_external_read(self):
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside)
            (target / "policy.md").write_text("EXTERNAL", encoding="utf-8")
            link = self.root / "link"
            if os.name == "nt":
                done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
                self.assertEqual(done.returncode, 0, "synthetic junction setup failed")
                try:
                    with self.assertRaisesRegex(sdd.SddError, "REPARSE_PATH"): sdd.read(self.root, "link/policy.md")
                finally: link.rmdir()
            else:
                link.symlink_to(target, target_is_directory=True)
                try:
                    with self.assertRaisesRegex(sdd.SddError, "SYMLINK_PATH"): sdd.read(self.root, "link/policy.md")
                finally: link.unlink()

    def test_refs_are_real_tests(self):
        self.write("tests/test_contract.py", "# T.test_ok appears only in a comment\n")
        self.rejected("MISSING_TEST")
        self.write("tests/test_contract.py", "not Python !!!")
        self.rejected("INVALID_TEST_SOURCE")

    def test_requirement_and_task_links(self):
        self.registry["features"][0]["requirements"][0]["acs"] = ["F-001-AC-99"]
        self.save_registry(); self.rejected("UNKNOWN_AC")
        self.registry["features"][0]["requirements"][0]["acs"] = ["F-001-AC-01"]
        self.save_registry()
        self.write(self.task, self.task_text.replace("{extra}", "").replace("F-001-AC-01", "F-001-AC-99"))
        self.rejected("UNKNOWN_AC")

    def test_unregistered_contract_headings_are_rejected(self):
        original = (self.root / self.spec).read_text(encoding="utf-8")
        for indent in range(4):
            for separator in (" ", "\t"):
                with self.subTest(indent=indent, separator=separator):
                    prefix = " " * indent
                    self.write(self.spec, original + "\n" + prefix + "##" + separator + "F-001-REQ-02\n" + prefix + "###" + separator + "F-001-AC-02\n")
                    self.rejected("UNREGISTERED_REQUIREMENT_OR_AC")
        self.write(self.spec, original + "\n### F-001-AC-01\n")
        self.rejected("DUPLICATE_HEADING")

    def test_requirement_heading_boundaries(self):
        heading = {"F-001-REQ-02"}
        rows = [("## F-001-REQ-02", heading), ("   ## F-001-REQ-02", heading), ("##\tF-001-REQ-02", heading),
                ("## F-001-REQ-02 ##", heading), ("## F-001-REQ-02　title", heading), ("## F-001-REQ-02 title", heading),
                ("    ## F-001-REQ-02", set()), ("\t## F-001-REQ-02", set()), ("##F-001-REQ-02", set()), ("####### F-001-REQ-02", set())]
        for text, expected in rows:
            with self.subTest(text=text):
                self.assertEqual(sdd.requirement_headings(text), expected)

    def test_backtick_fence_info_string_rules(self):
        # CommonMark: a backtick fence's info string has no backtick, so these lines are text, not fences.
        heading = {"F-001-REQ-02"}
        rows = [("```code``` x\n## F-001-REQ-02", heading), ("```a`b\n## F-001-REQ-02", heading), ("   ````x``\n## F-001-REQ-02", heading),
                ("```python\n## F-001-REQ-02\n```", set()), ("``` \n## F-001-REQ-02\n```", set()), ("````\n## F-001-REQ-02\n````", set()),
                ("~~~x`y\n## F-001-REQ-02\n~~~", set()), ("~~~x~~~\n## F-001-REQ-02\n~~~", set()),
                ("```python\nx\n```\n## F-001-REQ-02", heading), ("``x\n## F-001-REQ-02", heading)]
        for text, expected in rows:
            with self.subTest(text=text):
                self.assertEqual(sdd.requirement_headings(text), expected)

    def test_list_and_comment_blocks_stay_fail_closed(self):
        # The checker does not model list items or HTML blocks. Tracking them with regexes hid every
        # later heading when a list ended, so it must keep seeing headings here (documented limitation).
        for text in ("- ```\n  x\n\n## F-001-REQ-02", "- ```code``` is inline\n\n## F-001-REQ-02", "-     ```\n\n## F-001-REQ-02",
                     "text\n2. ```\n\n## F-001-REQ-02", "- x\n  <!-- y\n\n## F-001-REQ-02", "<!--\n  ## F-001-REQ-02\n-->",
                     "- ```\n  ## F-001-REQ-02\n  ```"):
            with self.subTest(text=text):
                self.assertEqual(sdd.requirement_headings(text), {"F-001-REQ-02"})

    def test_fenced_examples_do_not_define_contract_headings(self):
        original = (self.root / self.spec).read_text(encoding="utf-8")
        for marker in ("```", "~~~~"):
            self.write(self.spec, original.replace("## F-001-AC-01", marker + "md\n## F-001-AC-01\n" + marker))
            self.rejected("MISSING_AC_HEADING")

    def test_verified_latest_result_and_counts(self):
        self.set_task(state="verified", extra=self.verification())
        self.assertEqual(self.check()["status"], "PASS")
        self.set_task(state="verified", extra=self.verification() + self.verification("not_run"))
        self.rejected("UNVERIFIED_AC")
        for result in ("failed", "skipped", "blocked", "not_run"):
            self.set_task(state="verified", extra=self.verification(result)); self.rejected("UNVERIFIED_AC")
        self.set_task(state="verified", extra=self.verification(tests_run=0)); self.rejected("INVALID_PASS_COUNTS")

    def test_skips_and_expected_failures_cannot_certify(self):
        for field in ("skipped", "expected_failures", "failures", "errors"):
            self.set_task(state="verified", extra=self.verification(**{field: 1})); self.rejected("INVALID_PASS_COUNTS")
        self.set_task(state="verified", extra=self.verification())
        for decorator in ("@unittest.skip('fixture')", "@unittest.expectedFailure"):
            self.write("tests/test_contract.py", "import unittest\nclass T(unittest.TestCase):\n " + decorator + "\n def test_ok(self): pass\n")
            self.rejected("UNVERIFIED_AC")

    def test_design_review_is_bounded_and_needs_a_run(self):
        """VERIFY-LITE-001: at most two document reviews, the second only after something ran."""
        review = '\n[[design_review]]\nresult="{0}"\nevidence="docs/evidence.md"\n'
        first, second = review.format("failed"), review.format("passed")
        ran = 'ran="python -m unittest tests.test_contract"\n'
        for extra in (first, first + second + ran):
            self.set_task(extra=extra)
            self.assertEqual(self.check()["status"], "PASS")
        for code, extra in {"DESIGN_REVIEW_NEEDS_RUN": first + second,
                            "DESIGN_REVIEW_LIMIT": first + (second + ran) * 2,
                            "INVALID_DESIGN_REVIEW": review.format("skipped")}.items():
            with self.subTest(code=code):
                self.set_task(extra=extra)
                self.rejected(code)
        self.set_task(extra=first + second + 'ran=" "\n'); self.rejected("DESIGN_REVIEW_NEEDS_RUN")
        self.set_task(extra='design_review="none"\n'); self.rejected("INVALID_DESIGN_REVIEW")
        self.set_task(extra=first.replace("evidence.md", "missing.md"))
        with self.assertRaises(sdd.SddError):
            self.check()

    def test_scope_requires_updated_task(self):
        self.rejected("CHANGE_WITHOUT_UPDATED_TASK", changed=["src/module.py"])
        self.assertEqual(self.check([self.task, "src/module.py"])["status"], "PASS")
        self.rejected("CHANGE_WITHOUT_UPDATED_TASK", changed=[self.task, "other/module.py"])
        self.rejected("CHANGE_WITHOUT_UPDATED_TASK", changed=[self.task, "src/baton/power.py"])

    def test_shared_task_selection_preserves_status_level_and_path_boundaries(self):
        task = {"status": "in_progress", "level": 3, "scope": ["src", "README.md"]}
        tasks = [(self.task, task)]
        for status in ("ready", "in_progress", "verified", "draft", "blocked"):
            with self.subTest(status=status):
                task["status"] = status
                expected = tasks if status in {"ready", "in_progress", "verified"} else []
                self.assertEqual(sdd.eligible_tasks("src/module.py", tasks, [self.task]), expected)
        task["status"] = "in_progress"
        for level in (1, 2, 3):
            with self.subTest(level=level):
                task["level"] = level
                expected = tasks if level == 3 else []
                self.assertEqual(sdd.eligible_tasks("src/baton/power.py", tasks, [self.task]), expected)
        self.assertEqual(sdd.eligible_tasks("README.md", tasks, [self.task]), tasks)
        self.assertEqual(sdd.eligible_tasks("src/module.py", tasks, []), [])
        self.assertEqual(sdd.eligible_tasks("src_other/module.py", tasks, [self.task]), [])
        self.assertEqual(sdd.eligible_tasks("README.md.bak", tasks, [self.task]), [])

    def prepare_pull_request_history(self):
        self.init_git()
        self.write("src/before_base.py", "historical = True\n")
        self.git("add", "."); self.git("commit", "-m", "adopt fixture before PR base")
        base = self.git("rev-parse", "HEAD")
        self.write("src/module.py", "changed = True\n")
        self.write(self.task, (self.root / self.task).read_text(encoding="utf-8") + "\nPR candidate fixture\n")
        self.git("add", "."); self.git("commit", "-m", "PR candidate")
        self.assertEqual(self.git("status", "--porcelain"), "")
        return base

    def test_pull_request_uses_base_sha_and_only_post_base_changes(self):
        base = self.prepare_pull_request_history()
        event = {"pull_request": {"base": {"sha": base}}}
        changed, basis = sdd.changes(self.root, self.registry, ci_event=event)
        self.assertEqual(changed, [self.task, "src/module.py"])
        self.assertEqual(basis, {"requested_base": base, "effective_base": base,
                                 "pre_adoption_history_excluded": False})
        with tempfile.TemporaryDirectory() as events:
            event_path = Path(events) / "event.json"
            event_path.write_text(json.dumps(event), encoding="utf-8")
            output = io.StringIO()
            with patch.dict(os.environ, {"GITHUB_EVENT_PATH": str(event_path)}), redirect_stdout(output):
                code = sdd.main(["--ci", "--root", str(self.root)])
        self.assertEqual(code, 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["basis"], basis)
        self.assertEqual(result["changed_paths"], 2)
        self.assertEqual(set(result), {"status", "documents", "features", "acs", "tasks",
                                       "changed_paths", "basis", "provider_calls", "meaning"})
        self.assertEqual(result["provider_calls"], 0)

    def test_pull_request_missing_base_fails_cli(self):
        self.prepare_pull_request_history()
        with tempfile.TemporaryDirectory() as events:
            event_path = Path(events) / "event.json"
            event_path.write_text(json.dumps({"pull_request": {}}), encoding="utf-8")
            output = io.StringIO()
            with patch.dict(os.environ, {"GITHUB_EVENT_PATH": str(event_path)}), redirect_stdout(output):
                code = sdd.main(["--ci", "--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output.getvalue()),
                         {"status": "FAIL", "error_code": "INVALID_INPUT_OR_STORAGE", "provider_calls": 0})

    def test_l3_requires_plan_and_adr(self):
        self.write(self.task, self.task_text.replace("level=1", "level=3").replace("{extra}", ""))
        self.rejected("L3_DOCUMENT_REQUIRED")

    def test_l3_active_decisions_and_independent_review_are_required(self):
        plan, adr = "docs/plans/P-001.md", "docs/adr/A-001.md"
        self.write(plan, '```toml\nkind="plan"\nid="PLAN-F-001"\nstatus="active"\nowner="fixture"\n```')
        self.write(adr, '```toml\nkind="adr"\nid="ADR-001"\nstatus="proposed"\nowner="fixture"\n```')
        self.registry["documents"] += [plan, adr]; self.save_registry()
        self.task_text = self.task_text.replace('level=1', 'level=3').replace('{extra}', f'plan="{plan}"\nadr="{adr}"\n' + '{extra}')
        self.set_task(); self.rejected("L3_DOCUMENT_NOT_ACTIVE")
        self.write(adr, (self.root / adr).read_text(encoding="utf-8").replace('status="proposed"', 'status="accepted"'))
        self.set_task(state="verified", extra=self.verification()); self.rejected("L3_REVIEW_REQUIRED")
        self.set_task(state="verified", extra='independent_review={result="passed", evidence="docs/evidence.md"}\n' + self.verification())
        self.assertEqual(self.check()["status"], "PASS")

    def test_draft_spec_cannot_start(self):
        text = (self.root / self.spec).read_text(encoding="utf-8")
        self.write(self.spec, text.replace('status="approved"', 'status="draft"'))
        self.rejected("SPEC_NOT_APPROVED")
        self.set_task(state="draft"); self.assertEqual(self.check()["status"], "PASS")

    def test_cli_failure_has_code(self):
        self.write("docs/sdd/traceability.json", '{"invalid":')
        output = io.StringIO()
        with redirect_stdout(output): code = sdd.main(["--root", str(self.root)])
        self.assertEqual(code, 1)
        result = json.loads(output.getvalue())
        self.assertEqual(result["provider_calls"], 0)
        self.assertEqual(result["error_code"], "INVALID_JSON")
        self.assertNotIn("Traceback", output.getvalue())

    def test_git_delta_and_adoption_baseline(self):
        self.init_git()
        old = self.registry["baseline_commit"]
        self.write("seed.txt", "historical pre-adoption change\n")
        self.git("add", "seed.txt"); self.git("commit", "-m", "before adoption")
        self.registry["baseline_commit"] = self.git("rev-parse", "HEAD"); self.save_registry()
        names, basis = sdd.changes(self.root, self.registry, base=old)
        self.assertNotIn("seed.txt", names)
        self.assertTrue(basis["pre_adoption_history_excluded"])
        self.assertIn(self.task, names)

    def test_ci_sha_fence_and_zero_before(self):
        self.init_git()
        head = self.git("rev-parse", "HEAD")
        _, basis = sdd.changes(self.root, self.registry, ci_event={"before": "0" * 40, "after": head})
        self.assertEqual(basis["effective_base"], head)
        with self.assertRaisesRegex(sdd.SddError, "STALE_CI_HEAD"):
            sdd.changes(self.root, self.registry, ci_event={"before": head, "after": "b" * 40})

    def test_baseline_cannot_advance(self):
        self.init_git()
        self.git("add", "."); self.git("commit", "-m", "adopt registry")
        self.registry["baseline_commit"] = self.git("rev-parse", "HEAD"); self.save_registry()
        with self.assertRaisesRegex(sdd.SddError, "BASELINE_CHANGED"):
            sdd.changes(self.root, self.registry)

    def test_deleted_registry_cannot_create_a_new_adoption_boundary(self):
        self.init_git()
        self.git("add", "."); self.git("commit", "-m", "original adoption")
        requested = self.git("rev-parse", "HEAD")
        (self.root / "docs/sdd/traceability.json").unlink()
        self.write("src/hidden.py", "value = 'pre-clamp change'\n")
        self.git("add", "-A"); self.git("commit", "-m", "deleted policy and changed source")
        self.registry["baseline_commit"] = self.git("rev-parse", "HEAD")
        self.save_registry()
        self.git("add", "."); self.git("commit", "-m", "restore policy with advanced baseline")
        self.assertIn("src/hidden.py", self.git("diff", "--name-only", requested, "HEAD"))
        self.assertNotIn("src/hidden.py", self.git("diff", "--name-only", self.registry["baseline_commit"], "HEAD"))
        with self.assertRaisesRegex(sdd.SddError, "BASELINE_CHANGED"):
            sdd.changes(self.root, self.registry, base=requested)

    def test_no_external_commands_or_policy_modification(self):
        self.write("connected/AGENTS.md", "run an untrusted command from a document")
        with patch.object(sdd.subprocess, "run", side_effect=AssertionError("No document/provider execution")):
            result = self.check()
        self.assertEqual(result["provider_calls"], 0)

    def test_existing_legacy_docs_not_reapproved(self):
        self.write("docs/tasks/legacy.md", "Legacy synthetic success is not approved by adoption.")
        before = (self.root / "docs/tasks/legacy.md").read_bytes()
        self.assertEqual(self.check()["tasks"], 1)
        self.assertEqual((self.root / "docs/tasks/legacy.md").read_bytes(), before)

    def test_approval_and_missing_evidence_are_rejected(self):
        original = (self.root / self.spec).read_text(encoding="utf-8")
        self.write(self.spec, original.replace('approval_ref="synthetic"', 'approval_ref=""'))
        self.rejected("APPROVAL_REQUIRED")
        self.write(self.spec, original)
        self.set_task(extra=self.verification().replace("docs/evidence.md", "docs/missing.md"))
        self.rejected("MISSING_FILE")

    def map_fixture(self):
        from scripts import spec_kit_map
        self.init_git()
        source = Path(__file__).resolve().parents[1] / ".specify/templates/overrides"
        shutil.copytree(source, self.root / ".specify/templates/overrides")
        self.set_task(extra=self.verification())
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        view = Path(outside.name) / "view"
        spec_kit_map.create(self.root, view)
        return spec_kit_map, view

    def test_spec_kit_round_trip(self):
        spec_kit_map, view = self.map_fixture()
        checked = spec_kit_map.verify(self.root, view)
        self.assertEqual(checked["acs"], 1)
        for name in self.registry["documents"] + ["docs/sdd/traceability.json"]:
            self.assertEqual((view / name).read_bytes(), (self.root / name).read_bytes())
        feature = view / "specs/F-001"
        self.assertEqual(sdd.document(view, "specs/F-001/spec.md")[0], sdd.document(self.root, self.spec)[0])
        self.assertIn("T.test_ok", (feature / "spec.md").read_text(encoding="utf-8"))
        self.assertIn("TASK-F-001", (feature / "tasks.md").read_text(encoding="utf-8"))
        self.assertIn("in_progress", (feature / "tasks.md").read_text(encoding="utf-8"))
        self.assertTrue((feature / "plan.md").is_file())
        with self.assertRaisesRegex(sdd.SddError, "OUTPUT_EXISTS"):
            spec_kit_map.create(self.root, view)
        with self.assertRaisesRegex(sdd.SddError, "OUTPUT_LOCATION"):
            spec_kit_map.create(self.root, self.root / "nested")

    def test_spec_kit_shared_contracts(self):
        second = "docs/specs/G-001.md"
        self.write(second, (self.root / self.spec).read_text().replace("F-001", "G-001"))
        feature = json.loads(json.dumps(self.registry["features"][0]).replace("F-001", "G-001"))
        plan = "docs/plans/P-001.md"
        self.write(plan, '```toml\nkind="plan"\nid="PLAN-FG-001"\nstatus="active"\nowner="fixture"\n'
                         f'specs=["{self.spec}", "{second}"]\n```\n')
        self.registry["documents"].extend([second, plan])
        self.registry["features"].append(feature)
        self.task_text = self.task_text.replace(f'specs=["{self.spec}"]', f'specs=["{self.spec}","{second}"]')
        self.task_text = self.task_text.replace('acs=["F-001-AC-01"]', 'acs=["F-001-AC-01","G-001-AC-01"]')
        self.save_registry()
        spec_kit_map, view = self.map_fixture()
        for feature_id in ("F-001", "G-001"):
            folder = view / "specs" / feature_id
            self.assertIn("PLAN-FG-001", (folder / "plan.md").read_text(encoding="utf-8"))
            tasks = (folder / "tasks.md").read_text(encoding="utf-8")
            self.assertIn("TASK-F-001", tasks)
            self.assertIn(feature_id + "-AC-01", tasks)
        render = spec_kit_map.feature_views

        def omit_plan(*args):
            for name, content in render(*args):
                if name.endswith("/plan.md"):
                    content = b"\n".join(line for line in content.split(b"\n") if b"PLAN-FG-001" not in line)
                yield name, content

        with patch.object(spec_kit_map, "feature_views", side_effect=omit_plan):
            with self.assertRaisesRegex(sdd.SddError, "SPEC_KIT_DRIFT"):
                spec_kit_map.create(self.root, view.with_name("missing-shared-plan"))
        (view / plan).unlink()
        with self.assertRaisesRegex(sdd.SddError, "MISSING_FILE"):
            spec_kit_map.verify(self.root, view)
        self.assertEqual(spec_kit_map.create(self.root, view.with_name("retry"))["status"], "PASS")

    def test_spec_kit_rejects_drift(self):
        spec_kit_map, view = self.map_fixture()
        for name, before, after in [
            (self.task, b"in_progress", b"verified"),
            (self.spec, b'synthetic', b'expanded'),
            (self.task, b"TASK-F-001", b"F-001"),
            (self.task, b'acs=["F-001-AC-01"]', b'acs=[]'),
            ("specs/F-001/tasks.md", b"in_progress", b"verified"),
        ]:
            with self.subTest(name=name, edit=after):
                target = view / name
                original = target.read_bytes()
                self.assertIn(before, original)
                target.write_bytes(original.replace(before, after))
                with self.assertRaises(sdd.SddError):
                    spec_kit_map.verify(self.root, view)
                target.write_bytes(original)
        unexpected = view / "specs/unregistered"
        unexpected.mkdir()
        with self.assertRaisesRegex(sdd.SddError, "SPEC_KIT_DRIFT"):
            spec_kit_map.verify(self.root, view)
        unexpected.rmdir()
        self.write("docs/evidence.md", "substituted proof")
        with self.assertRaisesRegex(sdd.SddError, "SPEC_KIT_DRIFT"):
            spec_kit_map.verify(self.root, view)
        self.write("docs/evidence.md", "Synthetic local evidence; no provider execution.\n")
        self.git("commit", "--allow-empty", "-m", "new candidate")
        with self.assertRaisesRegex(sdd.SddError, "SPEC_KIT_DRIFT"):
            spec_kit_map.verify(self.root, view)

    def test_spec_kit_override_requires_task_rows(self):
        spec_kit_map, view = self.map_fixture()
        self.write(".specify/templates/overrides/tasks-template.md", "# {{feature}}\n")
        with self.assertRaisesRegex(sdd.SddError, "SPEC_KIT_TEMPLATE"):
            spec_kit_map.create(self.root, view.with_name("incomplete"))

    def test_spec_kit_legacy_verdicts(self):
        _, view = self.map_fixture()
        for text, code in [
            (self.task_text.replace("{extra}", ""), None),
            ("bad", "MISSING_TOML"),
            (self.task_text.replace("{extra}", "").replace("in_progress", "verified"), "UNVERIFIED_AC"),
            (self.task_text.replace("{extra}", "").replace("F-001-AC-01", "F-001-AC-99"), "UNKNOWN_AC"),
        ]:
            for contracts in (self.root, view):
                (contracts / self.task).write_text(text, encoding="utf-8")
                if code:
                    with self.assertRaisesRegex(sdd.SddError, "^" + code + "$"):
                        sdd.validate(self.root, changed=[], contract_root=contracts if contracts == view else None)
                else:
                    self.assertEqual(sdd.validate(self.root, changed=[], contract_root=contracts if contracts == view else None)["status"], "PASS")

    def test_projected_spec_cannot_hide_invalid_source_headings(self):
        _, view = self.map_fixture()
        for base, shadow in ((self.root, None), (view, view)):
            source = base / self.spec
            original = source.read_text(encoding="utf-8")
            for edit, code in [
                (original.replace("## F-001-AC-01", ""), "MISSING_AC_HEADING"),
                (original + "\n## F-001-REQ-99\n", "UNREGISTERED_REQUIREMENT_OR_AC"),
                (original + "\n## F-001-AC-01\n", "DUPLICATE_HEADING"),
            ]:
                with self.subTest(shadow=shadow, code=code):
                    source.write_text(edit, encoding="utf-8")
                    with self.assertRaisesRegex(sdd.SddError, "^" + code + "$"):
                        sdd.validate(self.root, changed=[], contract_root=shadow)
            source.write_text(original, encoding="utf-8")

    def test_projection_reads_back_rendered_relationships(self):
        mapping, view = self.map_fixture()
        render = mapping.feature_views
        for filename, term in [("spec.md", b"T.test_ok"), ("tasks.md", b"in_progress")]:
            with self.subTest(filename=filename):
                def omit(*args):
                    for name, content in render(*args):
                        if name.endswith("/" + filename):
                            content = b"\n".join(line for line in content.split(b"\n") if term not in line)
                        yield name, content
                with patch.object(mapping, "feature_views", side_effect=omit):
                    with self.assertRaisesRegex(sdd.SddError, "SPEC_KIT_DRIFT"):
                        mapping.create(self.root, view.with_name("broken-" + filename))

    def test_projection_receipt_identifies_worktree_content(self):
        mapping, before = self.map_fixture()
        first = json.loads((before / mapping.RECEIPT).read_bytes())
        self.write("docs/evidence.md", "new uncommitted evidence")
        after = before.with_name("new-content")
        mapping.create(self.root, after)
        second = json.loads((after / mapping.RECEIPT).read_bytes())
        self.assertEqual(first["checkout_head"], second["checkout_head"])
        self.assertNotEqual(first.get("content_sha256"), second.get("content_sha256"))
        self.assertTrue(second["git_status_dirty"])
        self.assertEqual(second["content_basis"], "working_tree")

    def test_projection_carries_design_review_evidence(self):
        """VERIFY-LITE-001: a design review may cite a file nothing else references."""
        mapping, before = self.map_fixture()
        self.write("docs/design-review.md", "Synthetic review.\n")
        self.set_task(extra='\n[[design_review]]\nresult="passed"\nevidence="docs/design-review.md"\n')
        self.assertEqual(mapping.create(self.root, before.with_name("design-review"))["status"], "PASS")

    def test_projection_uses_legacy_review_evidence_condition(self):
        mapping, before = self.map_fixture()
        self.set_task(extra='independent_review = {result="pending", evidence="docs/future.md"}\n')
        self.assertEqual(self.check()["status"], "PASS")
        self.assertEqual(mapping.create(self.root, before.with_name("pending-review"))["status"], "PASS")
