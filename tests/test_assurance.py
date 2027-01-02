"""POLICY-001: the level of a Task and the local page. Fake providers; no model is called."""
import contextlib
import http.client
import io
import json
from pathlib import Path
import threading
from unittest.mock import patch

from baton import assurance, dashboard, inbox, managed_cli, rd
from baton.contracts import HarnessError
from baton.execution import ExecutionResult
from baton.group_run import advance
from baton.isolation import git
from baton.managed import validate
from baton.managed_cli import main
from baton.observability import count_usage
from baton.orchestrator import Orchestrator
from tests import git_sites
from tests.test_auto_review import CHANGES, PASS, AutoReviewTests, Scripted


setUpModule, tearDownModule = git_sites.watch()


class AssuranceTests(AutoReviewTests):
    """Reuses the review fixture only; its own tests are removed below."""
    def level(self, name, authors=("claude", "codex"), **execution): return self.body(authors, assurance=name, **execution)

    def again(self, task, **providers):
        runner = Orchestrator(self.store, providers); runner.verify(task)
        row = self.store.get(task); return row["state"], row["result"]

    def item(self, task): return next(i for i in inbox.pending(self.store) if i["task"] == task)

    def evidence(self, task):
        """Evidence that only looks complete, so that nothing but the level can refuse an approval."""
        with self.store.tx() as c:
            row = json.loads(self.store.row(c, task)["result"]); row.update(review_evidence={"x": 1}, integration_evidence={"members": {}})
            c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (json.dumps(row), task))

    def approve(self, task):
        with patch("baton.evidence.approval_proof", return_value={}), patch("baton.evidence.validate_member_records"):
            return self.store.approve(task, "operator")["state"]

    def test_the_level_is_checked_at_registration(self):
        none = validate(self.body(("claude",)), self.root)["execution"]
        self.assertNotIn("assurance", none); self.assertNotIn("review_providers", none)
        self.assertNotIn("review_providers", validate(self.level("fast"), self.root)["execution"])
        for name in ("standard", "strict"):
            body = validate(self.level(name), self.root)
            self.assertEqual([e["provider"] for e in body["execution"]["review_providers"]], ["claude", "codex"])
            self.assertEqual(validate(body, self.root), body)
        listed = self.level("standard", ("claude",), review_providers=[{"provider": "antigravity"}])
        self.assertEqual(validate(listed, self.root)["execution"]["review_providers"], [{"provider": "antigravity"}])
        single = self.body(("claude",)); single["execution"] = {"assurance": "strict"}
        orca = self.body(("claude",)); orca["execution"] = {"assurance": "fast", "runtime": "orca"}
        for body, error in ((self.level("other"), "invalid_assurance"), (self.level("standard", ("claude",)), "review_requires_another_provider"),
                            (self.level("fast", review_providers=[{"provider": "codex"}]), "fast_excludes_review_providers"),
                            (single, "assurance_requires_providers"), (orca, "assurance_requires_local_runtime")):
            with self.assertRaisesRegex(HarnessError, error): validate(body, self.root)

    def test_fast_stops_after_the_tests(self):
        state, result, task = self.go(self.level("fast"), claude=self.scripted("claude"), codex=self.scripted("codex"))
        self.assertEqual((state, self.roles()), ("REVIEW_REQUIRED", [("claude", "author")]))
        self.assertNotIn("auto_review", result); self.assertNotIn("clean_check", result)
        self.evidence(task); self.assertEqual(self.approve(task), "COMPLETED")

    def answered(self, task, choice="approve"):
        return inbox.respond(self.store, rd.Experiments(self.store), task=task, choice=choice, token=self.item(task)["token"], by="operator")

    def test_a_worker_repeats_only_the_review_a_person_asked_for(self):
        _, result, task = self.go(self.level("standard"), claude=self.scripted("claude"), codex=self.scripted("codex", "no verdict"))
        self.assertEqual(result["auto_review"]["status"], "stopped"); self.assertIn("review", self.item(task)["answers"])
        self.answered(task, "review"); self.assertEqual(inbox.pending(self.store), []); self.log.clear()
        # A worker that is stopped in the middle leaves the request in place, and no author is started for it.
        with patch.object(Orchestrator, "validate_clean", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            Orchestrator(self.store, {"codex": self.scripted("codex", PASS)}).worker(once=True)
        self.assertEqual((self.store.get(task)["state"], inbox.pending(self.store)), ("INTERRUPTED", []))
        Orchestrator(self.store, {"claude": self.scripted("claude"), "codex": self.scripted("codex", PASS)}).worker(once=True)
        row = self.store.get(task)
        self.assertEqual((row["state"], row["attempt"], self.roles(), row["result"]["auto_review"]["status"]), ("REVIEW_REQUIRED", 1, [("codex", "review")], "passed"))
        self.assertNotIn("review_due", row["result"]); self.assertEqual(sorted(self.item(task)["answers"]), ["approve", "cancel"])
        self.log.clear(); Orchestrator(self.store, {}).worker(once=True); self.assertEqual(self.log, [])

    def queued(self, level="standard"):
        _, _, task = self.go(self.level(level), claude=self.scripted("claude"), codex=self.scripted("codex", "no verdict"))
        self.answered(task, "review"); self.log.clear(); return task

    def test_a_pause_holds_a_queued_review_and_a_resume_starts_no_author(self):
        task = self.queued(); runner = lambda: Orchestrator(self.store, {"claude": self.scripted("claude"), "codex": self.scripted("codex", PASS)})
        with patch.object(self.store, "queued_reviews", return_value=[task]):  # read before the pause came
            self.store.control(task, "pause"); advance(runner())
        self.assertEqual((self.store.get(task)["state"], self.log), ("PAUSED", []))
        self.store.ready(task); runner().worker(once=True)
        self.assertEqual((self.roles(), self.store.get(task)["attempt"], self.store.get(task)["result"]["auto_review"]["status"]), ([("codex", "review")], 1, "passed"))
        task = self.queued(); reviewer = self.scripted("codex", PASS, PASS); execute = reviewer.execute
        def paused(request, stop): reviewer.execute = execute; self.store.control(task, "pause"); return execute(request, stop)
        reviewer.execute = paused; ais = {"claude": self.scripted("claude"), "codex": reviewer}; Orchestrator(self.store, ais).worker(once=True)
        self.assertEqual(self.store.get(task)["state"], "PAUSED"); self.store.ready(task); Orchestrator(self.store, ais).worker(once=True)
        self.assertEqual((self.store.get(task)["state"], self.roles().count(("claude", "author")), self.store.get(task)["attempt"]), ("REVIEW_REQUIRED", 0, 1))

    def test_a_parallel_worker_stopped_in_the_review_keeps_the_request(self):
        for level in ("standard", "strict"):
            with self.subTest(level=level):
                task = self.queued(level); halted = []
                runner = Orchestrator(self.store, {"codex": self.scripted("codex", PASS)}); real = runner.control
                runner.control = lambda name, lease: "worker_stopped" if halted else real(name, lease)
                name = "_auto_review" if level == "standard" else "_clean_check"; step = getattr(runner, name)
                def stops(*args): halted.append(1); return step(*args)
                with patch.object(runner, name, stops): advance(runner, lambda: "cancel" if halted else None)
                self.assertEqual((self.store.get(task)["state"], self.store.queued_reviews()), ("INTERRUPTED", [task]))
                Orchestrator(self.store, {"codex": self.scripted("codex", PASS)}).worker(once=True)
                row = self.store.get(task); self.assertEqual((row["state"], assurance.gap(row["task"], row["result"]), row["attempt"]), ("REVIEW_REQUIRED", None, 1))

    def test_a_new_request_outlives_the_end_of_an_old_one(self):
        task = self.queued(); new = self.store.get(task)["result"]["review_due"]
        self.store.review_ended(task, "older"); self.assertEqual(self.store.queued_reviews(), [task])
        self.store.review_ended(task, new); self.assertEqual(self.store.queued_reviews(), [])

    def test_findings_stand_when_the_files_come_back(self):
        _, _, task = self.go(self.level("standard"), claude=self.scripted("claude"), codex=self.scripted("codex", "no verdict"))
        self.assertEqual(self.again(task, codex=self.scripted("codex", CHANGES))[1]["auto_review"]["status"], "changes_requested")
        file = Path(self.store.get(task)["worktree"]) / "tests/new.txt"; judged = file.read_bytes()
        with self.store.tx() as c:  # as after the last fix
            values = json.loads(self.store.row(c, task)["result"]); values["auto_review"]["status"] = "unresolved"
            c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (json.dumps(values), task))
        file.write_text("by hand", encoding="utf-8"); Orchestrator(self.store, {}).verify(task, stage="checkpoint")
        self.assertEqual(self.store.get(task)["result"]["auto_review"]["status"], "stale"); file.write_bytes(judged); self.log.clear()
        self.answered(task, "review"); Orchestrator(self.store, {"codex": self.scripted("codex", PASS)}).worker(once=True)
        self.assertEqual((self.log, self.store.get(task)["result"]["auto_review"]["status"]), ([], "unresolved")); self.assertNotIn("review", self.item(task)["answers"])

    def test_a_rejection_that_cannot_be_read_is_not_asked_again(self):
        _, result, task = self.go(self.level("standard"), claude=self.scripted("claude"), codex=self.scripted("codex", '{"verdict": "CHANGES_REQUESTED", "findings": []}'))
        self.assertEqual((result["auto_review"]["status"], result["auto_review"]["reason"]), ("stopped", "unreadable_findings")); self.assertNotIn("review", self.item(task)["answers"])

    def test_a_judged_or_unfinished_result_offers_no_second_review(self):
        _, _, task = self.go(self.level("standard"), claude=self.scripted("claude"), codex=self.scripted("codex", "no verdict"))
        row = self.store.get(task)
        def asked(review=None, **changes):
            record = {**row["result"]["auto_review"], **(review or {})}
            return assurance.review_again({**row, **changes, "result": {**row["result"], "auto_review": record, **changes.get("result", {})}})
        self.assertEqual(asked(), (True, None))
        for status in ("passed", "unresolved", "changes_requested"): self.assertEqual(asked({"status": status}), (False, None), status)
        for reason in ("findings_redacted", "no_changes_after_findings"): self.assertEqual(asked({"reason": reason}), (False, None), reason)
        self.assertEqual(asked(result={"validation_passed": False}), (False, None)); self.assertEqual(asked(result={"author_providers": ["claude", "codex"]}), (False, None))
        self.assertEqual(asked(state="FAILED"), (False, None)); self.assertEqual(asked(elapsed=10 ** 6), (False, "execution_budget_exhausted"))
        (Path(row["worktree"]) / "tests/new.txt").write_text("changed by hand\n", encoding="utf-8")
        token = self.item(task)["token"]; (Path(row["worktree"]) / "tests/new.txt").write_text("changed again\n", encoding="utf-8")
        with self.assertRaisesRegex(HarnessError, "state_changed_since_shown"): inbox.answer(self.store, task, "review", token, "operator")

    def test_one_approval_completes_and_commits_to_a_branch(self):
        head = git(self.root, "rev-parse", "HEAD"); branch = git(self.root, "rev-parse", "--abbrev-ref", "HEAD")
        for level in ("fast", "standard", "strict"):
            _, _, task = self.go(self.level(level), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
            self.assertEqual(self.item(task)["answers"]["approve"], inbox.DIRECT)
            done = self.answered(task); name = "codex/harness-" + task.lower()
            self.assertEqual((done["state"], done["commit"]), ("COMPLETED", {"status": "committed", "branch": name, "error": None}))
            self.assertEqual(git(self.root, "diff", "--name-only", "HEAD", name).split(), ["tests/new.txt"])
            event, = [e["body"] for e in self.store.events(task) if e["kind"] == "COMPLETED"]
            self.assertEqual(event["reviewer"], "operator")
        self.assertEqual((git(self.root, "rev-parse", "HEAD"), git(self.root, "rev-parse", "--abbrev-ref", "HEAD")), (head, branch))
        with self.store._metrics.tx() as c: profiles = [json.loads(r["profile"])["project_id"] for r in c.execute("SELECT profile FROM runs")]
        self.assertEqual((len(profiles), len(set(profiles))), (3, 1))
        self.assertFalse(self.store.auto_commit_setting()["enabled"])

    def test_upper_case_names_are_reviewed_and_committed_as_git_spells_them(self):
        """Windows manifests are lower case; Git's names are not."""
        from baton.auto_review import review_copy
        for name in ("README.md", "Old.md"): (self.root / "tests" / name).write_text("one\n", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-m", "upper case names")
        class Mixed(Scripted):
            def execute(self, request, stop):
                tests = Path(request.cwd) / "tests"; (tests / "README.md").write_text("two\n", encoding="utf-8"); (tests / "Old.md").unlink()
                (tests / "Docs").mkdir(); (tests / "Docs/NewFile.md").write_text("new\n", encoding="utf-8")
                return super().execute(request, stop)
        state, result, task = self.go(self.level("strict"), claude=Mixed("claude", self.log), codex=self.scripted("codex", PASS))
        self.assertEqual((state, result["auto_review"]["status"], result["clean_check"]["status"]), ("REVIEW_REQUIRED", "passed", "passed"), result)
        names = ["tests/Docs/NewFile.md", "tests/Old.md", "tests/README.md", "tests/new.txt"]; tree = self.store.get(task)["worktree"]
        with review_copy(self.store, task, tree, result["base_commit"], result["changed_files"]) as (copy, diff):
            self.assertEqual(sorted(git(copy, "diff", "--cached", "--name-only", "HEAD").split()), names)
        for name in names: self.assertIn(f"diff --git a/{name} b/{name}", diff)
        with patch.object(self.store, "_approve", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.answered(task)
        self.assertEqual(self.again(task, codex=self.scripted("codex", PASS))[0], "REVIEW_REQUIRED")
        branch = self.answered(task)["commit"]["branch"]
        self.assertEqual(sorted(git(self.root, "diff", "--name-only", "--no-renames", "HEAD", branch).split()), names)
        self.assertEqual(git(tree, "status", "--porcelain"), "")

    def test_a_file_that_becomes_a_folder_and_a_name_that_is_not_clear(self):
        (self.root / "tests/old.md").write_text("one\n", encoding="utf-8"); git(self.root, "add", "."); git(self.root, "commit", "-m", "old file")
        class Folder(Scripted):
            def execute(self, request, stop):
                old = Path(request.cwd) / "tests/old.md"; old.unlink(); old.mkdir(); (old / "in.md").write_text("two\n", encoding="utf-8")
                return super().execute(request, stop)
        _, _, task = self.go(self.level("fast"), claude=Folder("claude", self.log), codex=self.scripted("codex")); tree = self.store.get(task)["worktree"]
        with patch.object(self.store, "_approve", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.answered(task)
        self.assertEqual(self.again(task)[0], "REVIEW_REQUIRED"); self.assertEqual(self.answered(task)["state"], "COMPLETED")
        self.assertEqual((git(tree, "status", "--porcelain"), git(tree, "ls-files", "tests/old.md").split()), ("", ["tests/old.md/in.md"]))
        # Two names of one file: nothing is left out silently.
        _, _, task = self.go(self.level("standard"), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        from baton import isolation
        names = isolation._changed_names
        with patch.object(isolation, "_changed_names", lambda *a: [*names(*a), "tests/../tests/new.txt"]), patch.object(isolation, "canonical_path", lambda root, name: name.replace("tests/../", "")):
            with self.assertRaisesRegex(HarnessError, "ambiguous_file_name"): self.answered(task)
            self.assertEqual(self.store.get(task)["state"], "REVIEW_REQUIRED")
            result = self.store.get(task)["result"]
            from baton.auto_review import COPY_ERRORS, review_copy
            with self.assertRaises(HarnessError) as caught:
                with review_copy(self.store, task, self.store.get(task)["worktree"], result["base_commit"], result["changed_files"]): pass
            self.assertIn(str(caught.exception), COPY_ERRORS)

    def test_direct_approval_needs_the_validated_files_and_a_level(self):
        _, _, task = self.go(self.level("fast"), claude=self.scripted("claude"), codex=self.scripted("codex"))
        file = Path(self.store.get(task)["worktree"]) / "tests/new.txt"; file.write_text("by hand", encoding="utf-8")
        with self.assertRaisesRegex(HarnessError, "changes_since_validation"): self.answered(task)
        with self.assertRaisesRegex(HarnessError, "changes_since_validation"): self.store.approve(task, "operator")
        self.assertEqual(self.store.get(task)["state"], "REVIEW_REQUIRED")
        _, _, plain = self.go(self.body(("claude",)), claude=self.scripted("claude"))
        self.assertEqual(self.item(plain)["unavailable"], {"approve": "independent_review_required"})
        with self.assertRaisesRegex(HarnessError, "independent_review_required"): self.store.approve(plain, "operator")
        # In BATON's own repository `fast` keeps the evidence rules, and so does everything in one that may be it.
        _, _, task = self.go(self.level("fast"), claude=self.scripted("claude"), codex=self.scripted("codex"))
        for known in (True, None):
            with patch("baton.orchestrator.baton_development_root", return_value=known):
                self.assertEqual(self.item(task)["unavailable"], {"approve": "independent_review_required"})
                with self.assertRaisesRegex(HarnessError, "independent_review_required"): self.store.approve(task, "operator")

    def own(self, known=True): return patch("baton.orchestrator.baton_development_root", return_value=known)

    def planned(self, task, **values):
        """The planner record of the stored checks, as `Orchestrator.validate` leaves it in BATON's repository."""
        with self.store.tx() as c:
            row = json.loads(self.store.row(c, task)["result"])
            row["validation"][0]["planner"] = {"effective_tier": "V3", "actual_status": "passed", "execution_complete": True, **values}
            c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (json.dumps(row), task))

    def owed(self, task, modules):
        with self.store.tx() as c:
            row = json.loads(self.store.row(c, task)["result"]); row["deferred_modules"] = modules
            c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (json.dumps(row), task))

    def test_a_small_change_to_baton_itself_is_completed_by_one_approval(self):
        (self.root / "pyproject.toml").write_text('[project]\nname = "baton-ai"\n', encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-m", "baton")
        listed = patch.object(assurance, "_SMALL_FOLDERS", ("tests/new.txt",)); listed.start(); self.addCleanup(listed.stop)  # the file the fixture writes
        for level in ("standard", "strict"):
            _, _, task = self.go(self.level(level), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
            for known in (False, None):  # the checkout and the commit it started from must agree
                with self.own(known): self.assertEqual(self.item(task)["unavailable"], {"approve": "independent_review_required"})
            with self.own(), patch("baton.orchestrator.validation_planner", return_value=None):
                self.assertEqual(self.item(task)["unavailable"], {"approve": "independent_review_required"})
            with self.own():
                # A run ends with V1: only a complete, passing V2 or V3 of the same files can be approved.
                for plan in (None, {"effective_tier": "V1"}, {"effective_tier": "V2", "execution_complete": False}, {"effective_tier": "V2", "actual_status": "not_run"},
                             {"effective_tier": "V3", "execution_complete": False}, {"effective_tier": "V3", "actual_status": "failed"}):
                    if plan: self.planned(task, **plan)
                    item = self.item(task); self.assertEqual((item["unavailable"], item["next_step"]), ({"approve": "related_tests_required"}, "checkpoint"))
                    with self.assertRaisesRegex(HarnessError, "related_tests_required"): self.store.approve(task, "operator")
                self.planned(task, effective_tier="V2" if level == "standard" else "V3")
                self.owed(task, ["tests.test_rd"])  # a V1 left tests out and no later check ran them
                with self.assertRaisesRegex(HarnessError, "related_tests_required"): self.store.approve(task, "operator")
                self.owed(task, [])
                self.assertEqual(self.item(task)["answers"]["approve"], inbox.DIRECT)
                self.assertEqual(self.answered(task)["commit"]["status"], "committed")
        # Repeating only the related tests keeps the review and the clean check, and asks no model.
        for level in ("standard", "strict"):
            reviewer = self.scripted("codex", PASS); _, _, task = self.go(self.level(level), claude=self.scripted("claude"), codex=reviewer); asked = len(self.log)
            Orchestrator(self.store, {}).verify(task, stage="checkpoint"); self.planned(task, effective_tier="V2")
            self.assertEqual(len(self.log), asked)
            with self.own(): self.assertEqual(self.answered(task)["commit"]["status"], "committed")
        _, _, task = self.go(self.level("standard"), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        with patch.object(Orchestrator, "validate", lambda *a, **k: [{"argv": ["x"], "acs": [], "exit_code": -1, "stop_reason": "timeout"}]): self.again(task)
        with self.own(): self.assertEqual(self.item(task)["next_step"], "checkpoint")
        # Open findings, or files changed after the review, need the evidence rules.
        _, _, task = self.go(self.level("standard"), claude=self.scripted("claude"), codex=self.scripted("codex", CHANGES, CHANGES, CHANGES))
        with self.own(), self.assertRaisesRegex(HarnessError, "independent_review_required"): self.store.approve(task, "operator")
        _, _, task = self.go(self.level("standard"), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        (Path(self.store.get(task)["worktree"]) / "tests/new.txt").write_text("by hand", encoding="utf-8")
        self.planned(task)
        with self.own(), self.assertRaisesRegex(HarnessError, "changes_since_validation"): self.store.approve(task, "operator")

    def test_contracts_and_the_approval_code_of_baton_are_never_a_small_change(self):
        from baton.auto_review import manifest_hash
        def small(*names, level="standard", status="passed"):
            files = {name: "0" for name in names}
            review = {"status": status, "manifest_hash": manifest_hash(files, "b")}
            return assurance._small({"task": {"execution": {"assurance": level}}, "result": {"changed_files": files, "base_commit": "b", "auto_review": review}})
        self.assertTrue(small("src/baton/managed_cli.py", "tests/test_cli.py", "README.md", "docs/tasks/current.md"))
        for name in ("AGENTS.md", "docs/sdd.md", "docs/sdd/traceability.json", "docs/specs/X.md", "docs/adr/X.md", ".github/workflows/verify.yml", "scripts/ci_plan.py",
                     "pyproject.toml", "skills/baton-flow/SKILL.md", "src/baton/assurance.py", "src/baton/evidence.py", "src/baton/orchestrator.py", "src/baton/managed.py",
                     "src/baton/credential_vault.py", "src/baton/gms_budget.py", "src/baton/quota_window.py", "SRC/Baton/Evidence.py", "src/baton/managed/__init__.py", "src/baton/__init__.py",
                     "src/baton/new.py", "src/baton/http_helpers.py", "src/baton/static/dashboard.js", "src/baton/wiki.py", "tests/test_assurance.py", "tests/test_sdd.py", "tests/test_gms_budget.py",
                     "tests/__init__.py", ".claude/settings.json", "sitecustomize.py", "src/subprocess.py"):
            with self.subTest(name): self.assertFalse(small("README.md", name))
        self.assertFalse(small()); self.assertFalse(small("README.md", level="fast"))
        for status in ("unresolved", "stopped", "changes_requested"): self.assertFalse(small("README.md", status=status))

    def test_the_tests_of_every_file_of_a_small_change_are_part_of_its_v2(self):
        from baton.orchestrator import validation_planner
        planner = validation_planner(); inventory = planner.inventory(Path(__file__).resolve().parents[1])
        listed = [name for name in assurance._SMALL_FILES if name.endswith(".py")]
        for name in listed:
            with self.subTest(name):  # beside another file, and without the impact graph
                plan = planner.choose("checkpoint", ["README.md", name], inventory, {"complete": False, "selected": []})
                named = planner.risk_regression(name, inventory["modules"], table_only=True)
                self.assertTrue(named); self.assertEqual(plan["effective_tier"], "V2"); self.assertLessEqual(named, set(plan["required_modules"]))

    def test_a_refused_or_lost_validation_never_runs_the_author(self):
        import time
        author = self.scripted("claude"); _, _, task = self.go(self.level("fast"), claude=author, codex=self.scripted("codex"))
        def put(**values):
            with self.store.tx() as c:
                for name, value in values.items(): c.execute(f"UPDATE managed_tasks SET {name}=? WHERE id=?", (value, task))
        spent = self.store.get(task)["elapsed"]; put(elapsed=99999)
        with self.assertRaisesRegex(HarnessError, "execution_budget_exhausted"): self.again(task)
        self.assertEqual(self.store.get(task)["state"], "REVIEW_REQUIRED"); put(elapsed=spent)
        # The process of a validation is gone, for example after a restart of the PC.
        self.store.claim(task, validation_only=True)
        self.assertIsNone(self.item(task)["next_step"] if any(i["task"] == task for i in inbox.pending(self.store)) else None)
        with self.assertRaisesRegex(HarnessError, "worker_busy"): self.again(task)  # still alive
        put(pid=999999999, started=time.time() - 50)
        self.assertEqual((self.item(task)["reason"], self.item(task)["next_step"]), ("worker_stopped", "validate"))
        self.assertEqual(self.again(task)[0], "REVIEW_REQUIRED"); self.assertGreaterEqual(self.store.get(task)["elapsed"], 50)
        self.store.claim(task, validation_only=True); put(pid=999999999); self.answered(task, "recover")  # no author has started since
        self.assertEqual(self.again(task)[0], "REVIEW_REQUIRED")
        with patch.object(Orchestrator, "validate", lambda *a, **k: [{"argv": ["x"], "acs": [], "exit_code": -1, "stop_reason": "pause"}]):
            self.assertEqual(self.again(task)[0], "PAUSED")
        self.assertEqual((self.again(task)[0], author.writes), ("REVIEW_REQUIRED", 1))
        # The process of an author is gone: its files may be half written.
        put(state="READY"); self.store.claim(task); put(pid=999999999)
        self.assertIsNone(self.item(task)["next_step"])
        with self.assertRaisesRegex(HarnessError, "worker_busy"): self.again(task)
        # Queued again, the author still has to run: nothing may check the half-written files instead.
        self.answered(task, "recover"); head = git(self.root, "rev-parse", "HEAD").strip()
        for start in (lambda: self.again(task), lambda: Orchestrator(self.store, {}).verify(task, base_sha=head)):
            with self.assertRaisesRegex(HarnessError, "validation_not_ready"): start()
            self.assertEqual(self.store.get(task)["state"], "READY")

    def test_an_interrupted_validation_is_repeated_without_the_author(self):
        author = self.scripted("claude"); _, _, task = self.go(self.level("fast"), claude=author, codex=self.scripted("codex"))
        stopped = lambda *a, **k: [{"argv": ["x"], "acs": [], "exit_code": -1, "stop_reason": "timeout"}]
        with patch.object(Orchestrator, "validate", stopped): self.assertEqual(self.again(task)[0], "INTERRUPTED")
        self.assertEqual((self.item(task)["reason"], self.item(task)["next_step"]), ("timeout", "validate"))
        self.assertEqual(self.again(task)[0], "REVIEW_REQUIRED"); self.assertEqual(author.writes, 1)
        with patch.object(Orchestrator, "validate", stopped): self.again(task)
        with self.store.tx() as c: c.execute("UPDATE managed_tasks SET elapsed=99999 WHERE id=?", (task,))
        self.assertIsNone(self.item(task)["next_step"])
        with self.assertRaisesRegex(HarnessError, "execution_budget_exhausted"): self.again(task)
        self.assertEqual(self.store.get(task)["state"], "INTERRUPTED")
        # A run that was stopped may have left half a change: only a new run may go on.
        with patch.object(Orchestrator, "validate", stopped): state, _, task = self.go(self.level("fast"), claude=self.scripted("claude"), codex=self.scripted("codex"))
        self.assertEqual((state, self.item(task)["next_step"]), ("INTERRUPTED", None))
        with self.assertRaisesRegex(HarnessError, "validation_not_ready"): self.again(task)
        with self.assertRaisesRegex(HarnessError, "validation_not_ready"): Orchestrator(self.store, {}).verify(task, base_sha=git(self.root, "rev-parse", "HEAD").strip())
        self.answered(task, "retry")
        with self.assertRaisesRegex(HarnessError, "validation_not_ready"): self.again(task)
        self.assertEqual(self.store.get(task)["state"], "READY")

    def fast(self, name="tests/new.txt", data=b"x\n", **body):
        class Writes(Scripted):
            def execute(self, request, stop):
                self.log.append(1); (Path(request.cwd) / name).parent.mkdir(exist_ok=True); (Path(request.cwd) / name).write_bytes(data); return ExecutionResult(summary="ok")
        return self.go({**self.level("fast"), **body}, claude=Writes("claude", self.log), codex=self.scripted("codex"))[2]

    def test_a_change_that_cannot_be_committed_is_not_approved(self):
        for name, data, error in (("tests/new.txt", b"-----BEGIN " + b"PRIVATE KEY-----\n", "secret_in_commit"), ("tests/data/a.txt", b"x", "sensitive_commit_path")):
            (self.root / "tests/data").mkdir(exist_ok=True); task = self.fast(name, data)
            with self.assertRaisesRegex(HarnessError, error): self.answered(task)
            self.assertEqual((self.store.get(task)["state"], set(self.item(task)["answers"])), ("REVIEW_REQUIRED", {"approve", "cancel"}))
        task = self.fast()
        import subprocess
        run = subprocess.run
        for failure in (subprocess.TimeoutExpired("git", 60), OSError()):
            def fails(argv, *args, **kwargs):
                if "read-tree" in argv: raise failure
                return run(argv, *args, **kwargs)
            with patch("subprocess.run", fails), self.assertRaisesRegex(HarnessError, "autocommit_git_failed"): self.answered(task)
        with patch.object(self.store, "_approve", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.answered(task)
        self.assertEqual(self.answered(task)["commit"]["status"], "committed")  # finds the commit it made before the interruption

    def test_style_ignored_files_and_old_branches_do_not_refuse_a_commit(self):
        (self.root / ".gitignore").write_text((self.root / ".gitignore").read_text(encoding="utf-8") + "\n*.out\n", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-m", "ignore")
        for name, data in (("tests/a.md", b"two spaces  \n"), ("tests/a.out", b"x\n"), ("tests/crlf.txt", b"a\r\n")):
            done = self.answered(self.fast(name, data)); self.assertEqual(done["commit"]["status"], "committed", name)
            self.assertEqual(git(self.root, "diff", "--name-only", "HEAD", done["commit"]["branch"]).split(), [name])
        body = self.level("fast"); git(self.root, "branch", "codex/harness-" + body["task_id"].lower())
        branch = self.answered(self.fast(task_id=body["task_id"]))["commit"]["branch"]
        self.assertRegex(branch, "^codex/harness-" + body["task_id"].lower() + "-[0-9a-f]{8}$")

    def test_a_dependent_task_waits_until_the_change_is_merged(self):
        for take in ("merge", "cherry-pick"):
            first = self.fast("tests/" + take + ".txt"); branch = self.answered(first)["commit"]["branch"]
            second = {**self.level("fast"), "depends_on": [first]}; self.store.create(second); name = second["task_id"]
            with self.assertRaisesRegex(HarnessError, "dependency_not_merged"): self.store.claim(name)
            self.assertEqual(Orchestrator(self.store, {}).worker(once=True) and self.item(name)["reason"], "dependency_not_merged")
            (self.root / (take + ".md")).write_text("x", encoding="utf-8"); git(self.root, "add", "."); git(self.root, "commit", "-m", "other")
            git(self.root, take, branch); self.assertEqual(self.store.claim(name)["state"], "PLANNING")

    def test_a_merged_change_is_recognised_and_an_unreadable_one_stops_nobody_else(self):
        def pair(name):
            first = self.fast("tests/" + name); done = self.answered(first)["commit"]["branch"]
            second = {**self.level("fast"), "depends_on": [first]}; self.store.create(second); return first, done, second["task_id"]
        _, branch, waiting = pair("squash.txt")
        git(self.root, "merge", "--squash", branch); (self.root / "more.md").write_text("x", encoding="utf-8"); git(self.root, "add", "."); git(self.root, "commit", "-m", "both")
        self.assertEqual(self.store.unmerged(self.store.get(waiting)), [])
        first, branch, waiting = pair("amended.txt")
        (self.root / "more.md").write_text("amended", encoding="utf-8"); git(self.root, "commit", "-a", "--amend", "-m", "other base"); (self.root / "more.md").write_text("y", encoding="utf-8"); git(self.root, "commit", "-am", "more")
        git(self.root, "cherry-pick", branch); (self.root / "tests/amended.txt").write_text("later", encoding="utf-8"); git(self.root, "commit", "-am", "later")
        self.assertEqual(self.store.unmerged(self.store.get(waiting)), [])
        other = self.fast()
        with self.store.tx() as c:
            row = json.loads(self.store.row(c, first)["result"]); row["commit_sha"] = "0" * 40
            c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (json.dumps(row), first))
        Orchestrator(self.store, {}).worker(once=True)
        self.assertEqual({i["task"]: i["reason"] for i in inbox.pending(self.store) if i["task"] in {waiting, other}}, {waiting: "dependency_not_merged", other: "review_required"})

    def test_an_approval_that_stops_after_its_commit_can_be_checked_again(self):
        from baton import evidence
        real = evidence.direct_commit
        for action, error in (("pause", "changes_since_validation"), (None, "changes_since_validation")):
            task = self.fast()
            def late(store, row):
                done = real(store, row)
                if action: store.control(task, action)
                else:
                    with store.tx() as c: c.execute("UPDATE managed_tasks SET result=json_set(result,'$.later',1) WHERE id=?", (task,))
                return done
            with patch("baton.evidence.direct_commit", late), self.assertRaisesRegex(HarnessError, error + "|approval_requires"): self.store.approve(task, "operator")
            self.assertNotEqual(self.store.get(task)["state"], "COMPLETED")
        (Path(self.store.get(task)["worktree"]) / "tests/new.txt").write_text("by hand\n", encoding="utf-8")
        self.assertEqual(self.again(task)[0], "REVIEW_REQUIRED")
        done = self.answered(task); self.assertEqual(git(self.root, "show", done["commit"]["branch"] + ":tests/new.txt"), "by hand\n")
        # However often it stops, the same files stay on one branch and can be approved.
        task = self.fast(); tree = self.store.get(task)["worktree"]
        for _ in range(3):
            with patch.object(self.store, "_approve", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.answered(task)
            self.assertEqual(self.again(task)[0], "REVIEW_REQUIRED"); self.assertEqual(git(tree, "diff", "--cached", "--name-only"), "")
        self.assertEqual(self.answered(task)["commit"]["branch"], "codex/harness-" + task.lower()); self.assertEqual(git(tree, "status", "--porcelain"), "")
        self.assertEqual(len(git(self.root, "for-each-ref", "refs/heads/codex/harness-" + task.lower() + "*").splitlines()), 1)
        # Somebody else's commit is never undone.
        task = self.fast(); tree = self.store.get(task)["worktree"]; git(tree, "add", "."); git(tree, "commit", "-m", "mine", "-m", "Harness-Receipt: other")
        head = git(tree, "rev-parse", "HEAD"); self.assertEqual(self.again(task)[1]["reason"], "worktree_head_changed"); self.assertEqual(git(tree, "rev-parse", "HEAD"), head)
        # A pause that is requested but not yet carried out also stops the approval, before any commit.
        task = self.fast()
        with self.store.tx() as c: c.execute("UPDATE managed_tasks SET control='pause' WHERE id=?", (task,))
        with patch("baton.evidence.direct_commit") as commit, self.assertRaisesRegex(HarnessError, "changes_since_validation"): self.store.approve(task, "operator")
        commit.assert_not_called()

    def test_direct_approval_keeps_the_other_conditions(self):
        task = self.fast()
        def stored(**values):
            with self.store.tx() as c:
                row = json.loads(self.store.row(c, task)["result"]); row.update(values)
                c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (json.dumps(row), task))
        stored(official_v3_unresolved=True)
        with self.assertRaisesRegex(HarnessError, "official_v3_unresolved"): self.store.approve(task, "operator")
        stored(official_v3_unresolved=False, wiki={"blocking": True, "event_id": "e"})
        with patch("baton.wiki.Wiki.decision", return_value={"blocking": True}), self.assertRaisesRegex(HarnessError, "wiki_review_required"): self.store.approve(task, "operator")
        self.assertEqual(self.store.get(task)["state"], "REVIEW_REQUIRED")
        # A BATON checkout whose marker files are missing is still BATON by the commit the Task started from.
        (self.root / "pyproject.toml").write_text('[project]\nname = "baton-ai"\n', encoding="utf-8"); git(self.root, "add", "."); git(self.root, "commit", "-m", "baton")
        (self.root / "pyproject.toml").unlink(); task = self.fast()
        self.assertEqual(self.item(task)["unavailable"], {"approve": "independent_review_required"})
        with self.assertRaisesRegex(HarnessError, "independent_review_required"): self.store.approve(task, "operator")

    def test_standard_adds_one_review_by_another_provider(self):
        state, result, task = self.go(self.level("standard"), claude=self.scripted("claude"), codex=self.scripted("codex", CHANGES, CHANGES, CHANGES))
        self.assertEqual((state, result["auto_review"]["status"], result["auto_review"]["reviewer_provider"]), ("REVIEW_REQUIRED", "unresolved", "codex"))
        self.assertNotIn("clean_check", result)
        self.evidence(task); self.assertEqual(self.approve(task), "COMPLETED")  # the review is advice; a person decides

    def test_strict_repeats_the_checks_in_a_new_folder(self):
        seen = []; run = Orchestrator.validate
        def note(runner, task, tree, *args, **kwargs):
            seen.append((Path(tree), sorted(p.name for p in (Path(tree) / "tests").iterdir()), git(tree, "diff", "--cached", "--name-only")))
            return run(runner, task, tree, *args, **kwargs)
        with patch.object(Orchestrator, "validate", note):
            state, result, task = self.go(self.level("strict"), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        self.assertEqual((state, result["auto_review"]["status"], result["clean_check"]["status"]), ("REVIEW_REQUIRED", "passed", "passed"))
        self.assertEqual(len(seen), 2); self.assertNotEqual(seen[0][0], seen[1][0])
        self.assertIn("new.txt", seen[1][1]); self.assertEqual(seen[1][2], "")
        self.assertEqual(self.leftovers(), [])
        self.assertTrue(result["clean_check"]["checks"])
        self.evidence(task); self.assertIn("approve", self.item(task)["answers"]); self.assertEqual(self.approve(task), "COMPLETED")

    def test_checks_that_pass_only_in_the_author_workspace_fail(self):
        """CHANGE-CHECK-001: at every level, before anybody reviews."""
        class Leaves(Scripted):
            """The test passes through a compiled module that no manifest lists."""
            def execute(self, request, stop):
                result = super().execute(request, stop)
                if not request.review:
                    import importlib.util, py_compile
                    source = Path(request.cwd).parent / "helper.py"; source.write_text("OK = True\n", encoding="utf-8")
                    helper = Path(request.cwd) / "tests/helper.py"; helper.write_text("OK = False\n", encoding="utf-8")
                    py_compile.compile(str(source), importlib.util.cache_from_source(str(helper)), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                    (Path(request.cwd) / "tests/test_help.py").write_text("import unittest\nfrom tests import helper\nclass T(unittest.TestCase):\n"
                                                                 "    def test_ok(self): self.assertTrue(helper.OK)\n", encoding="utf-8")
                return result
        (self.root / ".gitignore").write_text((self.root / ".gitignore").read_text(encoding="utf-8") + "\n__pycache__/\n", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-m", "ignore caches")
        state, result, task = self.go(self.level("strict"), claude=Leaves("claude", self.log), codex=self.scripted("codex", PASS))
        self.assertEqual((state, result["reason"], result["validation_passed"], set(self.roles())), ("FAILED", "validation_failed", False, {("claude", "author")}))
        self.assertNotIn("clean_check", result)

    def test_strict_fails_when_the_second_run_of_the_checks_fails(self):
        real, runs = Orchestrator.validate, []
        def second_fails(runner, *args, **options):
            checks = real(runner, *args, **options); runs.append(1)
            return [{**check, "exit_code": 1} for check in checks] if len(runs) == 2 else checks
        with patch.object(Orchestrator, "validate", second_fails):
            state, result, task = self.go(self.level("strict"), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        self.assertEqual((state, result["reason"], result["clean_check"]["status"], result["validation_passed"]), ("FAILED", "clean_check_failed", "failed", False))
        self.assertEqual(set(self.item(task)["answers"]), {"retry", "cancel"})
        with self.assertRaises(HarnessError): self.approve(task)

    def test_strict_cannot_be_approved_without_both(self):
        body = self.level("strict")
        state, result, task = self.go(body, claude=self.scripted("claude"), codex=self.scripted("codex", ExecutionResult("error", "network")))
        self.assertEqual((state, result["auto_review"]["status"]), ("REVIEW_REQUIRED", "stopped")); self.assertNotIn("clean_check", result)
        self.evidence(task)
        self.assertEqual((set(self.item(task)["answers"]), self.item(task)["unavailable"]), ({"review", "cancel"}, {"approve": "auto_review_not_passed"}))
        with self.assertRaisesRegex(HarnessError, "auto_review_not_passed"): self.approve(task)
        # A person asks again: the review and the clean check that are missing run, nothing is written.
        with patch("baton.auto_review.review_copy", side_effect=HarnessError("review_copy_unavailable")):
            self.assertEqual(self.again(task, claude=self.scripted("claude"), codex=self.scripted("codex", PASS))[1]["auto_review"]["reason"], "review_copy_unavailable")
        real = Orchestrator._clean_check
        def no_copy(*args):
            with patch("baton.auto_review.review_copy", side_effect=HarnessError("review_copy_unavailable")): return real(*args)
        with patch.object(Orchestrator, "_clean_check", no_copy):
            state, result = self.again(task, claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        self.assertEqual((state, result["auto_review"]["status"], result["clean_check"]["reason"]), ("REVIEW_REQUIRED", "passed", "clean_copy_unavailable"))
        self.evidence(task)
        with self.assertRaisesRegex(HarnessError, "clean_check_not_passed"): self.approve(task)
        self.log.clear()
        state, result = self.again(task, claude=self.scripted("claude"), codex=self.scripted("codex"))
        self.assertEqual((state, result["clean_check"]["status"], self.log), ("REVIEW_REQUIRED", "passed", []))  # the passed review still counts
        # Other files make both stale, and a quick validation runs neither again.
        (Path(self.store.get(task)["worktree"]) / "tests/new.txt").write_text("by hand", encoding="utf-8")
        for stage in ("in_progress", "checkpoint"):
            Orchestrator(self.store, {"codex": self.scripted("codex", PASS)}).verify(task, stage=stage); self.assertEqual(self.log, [])
        self.assertEqual([i["clean_check"]["status"] for i in inbox.pending(self.store)], ["stale"])
        self.evidence(task)
        with self.assertRaisesRegex(HarnessError, "auto_review_not_passed"): self.approve(task)
        with self.store.tx() as c:
            row = json.loads(self.store.row(c, task)["result"])
            row["auto_review"].update(status="passed", manifest_hash=assurance.manifest_hash(row["changed_files"], row["base_commit"]))
            c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (json.dumps(row), task))
        with self.assertRaisesRegex(HarnessError, "clean_check_not_passed"): self.approve(task)

    def test_a_checkpoint_asks_for_the_missing_review_only_when_told_to(self):
        for level in ("standard", "strict"):
            _, _, task = self.go(self.level(level), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
            (Path(self.store.get(task)["worktree"]) / "tests/new.txt").write_text("by hand", encoding="utf-8"); self.log.clear()
            with patch("baton.providers.create_providers", return_value={"claude": self.scripted("claude"), "codex": self.scripted("codex", PASS)}):
                def call(*options):
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out): code = managed_cli.main(["validate", task, "--stage", *options], workspace=self.root)
                    return code, json.loads(out.getvalue())
                code, shown = call("checkpoint")
                self.assertEqual((code, self.log, shown["result"]["auto_review"]["status"], shown["review_missing"]), (0, [], "stale", {"next": "validate --stage checkpoint --review"}))
                self.assertEqual(call("in_progress", "--review"), (2, {"status": "error", "error": "invalid_validation_stage"}))
                code, shown = call("checkpoint", "--review")
                self.assertEqual((code, self.roles(), shown["state"], shown["result"]["auto_review"]["status"]), (0, [("codex", "review")], "REVIEW_REQUIRED", "passed"))
                self.assertNotIn("review_missing", shown)
                call("checkpoint", "--review"); self.assertEqual(len(self.log), 1)  # the passed review still counts
            if level == "strict": self.assertEqual(assurance.standing(shown["result"]["clean_check"], shown["result"]), "passed")
            self.assertEqual(self.answered(task)["state"], "COMPLETED")
        # Tests that fail ask no AI, and a Task without a review has none to repeat.
        _, _, task = self.go(self.level("standard"), claude=self.scripted("claude"), codex=self.scripted("codex", PASS)); self.log.clear()
        (Path(self.store.get(task)["worktree"]) / "tests/new.txt").write_text("by hand", encoding="utf-8")
        with patch.object(Orchestrator, "validate", lambda *a, **k: [{"argv": ["x"], "acs": [], "exit_code": 1}]):
            Orchestrator(self.store, {"codex": self.scripted("codex", PASS)}).verify(task, stage="checkpoint", review=True)
        self.assertEqual((self.log, self.store.get(task)["state"]), ([], "FAILED"))
        _, _, task = self.go(self.level("fast"), claude=self.scripted("claude"), codex=self.scripted("codex"))
        with self.assertRaisesRegex(HarnessError, "review_requires_assurance"): Orchestrator(self.store, {}).verify(task, stage="checkpoint", review=True)
        self.assertEqual(self.store.get(task)["state"], "REVIEW_REQUIRED")

    def test_a_clean_check_proves_nothing_without_real_checks(self):
        run = Orchestrator.validate
        def writes(copy, checks): (copy / "tests/extra.txt").write_text("x", encoding="utf-8"); return checks
        for name, second, reason in (("files", writes, "checks_changed_files"), ("none", lambda copy, checks: [], "validation_not_run"),
                                     ("not_run", lambda copy, checks: [{**checks[0], "planner": {"actual_status": "not_run"}}], "validation_not_run")):
            trees = []
            def fake(runner, task, tree, *args, **kwargs):
                trees.append(tree); checks = run(runner, task, tree, *args, **kwargs)
                return second(Path(tree), checks) if len(trees) == 2 else checks
            with self.subTest(name), patch.object(Orchestrator, "validate", fake):
                _, result, task = self.go(self.level("strict"), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
                self.assertEqual((result["clean_check"]["status"], result["clean_check"]["reason"]), ("stopped", reason))
                self.evidence(task); self.assertEqual((self.item(task)["unavailable"]["approve"], self.item(task)["next_step"]), ("clean_check_not_passed", "validate"))

    def test_files_that_return_to_the_reviewed_ones_are_reviewed_again(self):
        _, _, task = self.go(self.level("strict"), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        file = Path(self.store.get(task)["worktree"]) / "tests/new.txt"; old = file.read_bytes(); file.write_text("other", encoding="utf-8")
        runner = Orchestrator(self.store, {}); runner.verify(task, stage="in_progress")
        file.write_bytes(old); runner.verify(task, stage="in_progress"); self.evidence(task)
        with self.assertRaisesRegex(HarnessError, "auto_review_not_passed"): self.approve(task)
        self.log.clear(); before = self.store.get(task)["result"]["metrics_run_id"]
        _, result = self.again(task, codex=self.scripted("codex", PASS))
        self.assertEqual((self.roles(), result["auto_review"]["status"]), ([("codex", "review")], "passed"))
        self.assertEqual(self.store.export(task)["measurement"]["provider_invocations"], 3); self.assertEqual(result["metrics_run_id"], before)

    def test_the_next_step_is_shown_when_nothing_else_helps(self):
        quota = self.scripted("claude"); quota.execute = lambda *a: ExecutionResult("error", "quota")
        _, _, task = self.go(self.level("strict"), claude=quota, codex=self.scripted("codex"))
        self.assertEqual((self.item(task)["auto_review"]["reason"], self.item(task)["next_step"]), ("no_independent_reviewer", "new_task"))
        _, _, task = self.go(self.level("strict"), claude=self.scripted("claude"), codex=self.scripted("codex", CHANGES, CHANGES, CHANGES))
        self.assertEqual(self.item(task)["next_step"], "edit")
        # Files that no reviewer can be shown stay that way, while a reviewer without quota may come back.
        class Binary(Scripted):
            def execute(self, request, stop):
                result = super().execute(request, stop); (Path(request.cwd) / "tests/new.bin").write_bytes(b"\0\xff"); return result
        _, _, task = self.go(self.level("strict"), claude=Binary("claude", self.log), codex=self.scripted("codex"))
        self.assertEqual((self.item(task)["auto_review"]["reason"], self.item(task)["next_step"]), ("review_material_not_text", "edit"))
        _, _, task = self.go(self.level("strict"), claude=self.scripted("claude"), codex=self.scripted("codex", ExecutionResult("error", "quota")))
        self.assertEqual((self.item(task)["auto_review"]["reason"], self.item(task)["next_step"]), ("no_independent_reviewer", "validate"))
        # Nobody is left for a higher level when every listed provider wrote.
        _, _, task = self.go(self.level("standard"), claude=quota, codex=self.scripted("codex"))
        self.assertEqual((self.item(task)["advice"]["level"], self.item(task)["advice"]["possible"]), ("strict", False))

    def test_raising_to_strict_before_any_review_keeps_the_inbox_readable(self):
        _, _, task = self.go(self.level("fast"), claude=self.scripted("claude"), codex=self.scripted("codex"))
        self.store.configure(task, assurance="strict"); self.evidence(task)
        self.assertEqual((self.item(task)["unavailable"], self.item(task)["next_step"]), ({"approve": "auto_review_not_passed"}, "validate"))
        self.assertEqual(self.call(self.page(), "/api/state")[0], 200)

    def test_a_review_of_older_files_does_not_count_for_standard(self):
        _, _, task = self.go(self.level("standard"), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        (Path(self.store.get(task)["worktree"]) / "tests/new.txt").write_text("by hand", encoding="utf-8")
        Orchestrator(self.store, {}).verify(task, stage="in_progress"); self.evidence(task)
        with self.assertRaisesRegex(HarnessError, "auto_review_missing"): self.approve(task)

    def test_a_clean_check_that_just_failed_is_shown_as_failed(self):
        _, _, task = self.go(self.level("strict"), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        (Path(self.store.get(task)["worktree"]) / "tests/new.txt").write_text("by hand", encoding="utf-8")
        run, trees = Orchestrator.validate, []
        def fails(runner, *args, **kwargs):
            trees.append(1); checks = run(runner, *args, **kwargs)
            return [{**checks[0], "exit_code": 1}] if len(trees) == 2 else checks
        with patch.object(Orchestrator, "validate", fails): state, _ = self.again(task, codex=self.scripted("codex", PASS))
        item = self.item(task); self.assertEqual((state, item["reason"], item["clean_check"]["status"]), ("FAILED", "clean_check_failed", "failed"))

    def test_findings_on_the_same_files_are_not_asked_again(self):
        _, _, task = self.go(self.level("strict"), claude=self.scripted("claude"), codex=self.scripted("codex", CHANGES, CHANGES, CHANGES))
        self.log.clear()
        _, result = self.again(task, claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        self.assertEqual((result["auto_review"]["status"], self.log), ("unresolved", []))
        (Path(self.store.get(task)["worktree"]) / "tests/new.txt").write_text("fixed by hand", encoding="utf-8")
        _, result = self.again(task, claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        self.assertEqual((result["auto_review"]["status"], result["clean_check"]["status"], self.roles()), ("passed", "passed", [("codex", "review")]))

    def test_findings_the_author_ignored_stay_open(self):
        class Once(Scripted):
            def execute(self, request, stop):
                self.write = self.writes == 0; return super().execute(request, stop)
        _, result, task = self.go(self.level("strict"), claude=Once("claude", self.log), codex=self.scripted("codex", CHANGES))
        self.assertEqual((result["auto_review"]["reason"], self.item(task)["next_step"]), ("no_changes_after_findings", "edit"))
        self.log.clear(); _, result = self.again(task, codex=self.scripted("codex", PASS))
        self.assertEqual((result["auto_review"]["reason"], self.log, "clean_check" in result), ("no_changes_after_findings", [], False))
        file = Path(self.store.get(task)["worktree"]) / "tests/new.txt"; old = file.read_bytes()
        for data in (b"other", old):  # an edit that is undone brings the findings back, not a new review
            file.write_bytes(data); Orchestrator(self.store, {}).verify(task, stage="in_progress")
        _, result = self.again(task, codex=self.scripted("codex", PASS)); self.assertEqual((result["auto_review"]["status"], self.log, "clean_check" in result), ("unresolved", [], False))
        (Path(self.store.get(task)["worktree"]) / "tests/new.txt").write_text("fixed by hand", encoding="utf-8")
        _, result = self.again(task, codex=self.scripted("codex", PASS)); self.assertEqual(result["clean_check"]["status"], "passed")

    def test_cancel_during_the_clean_check_wins(self):
        real = Orchestrator._clean_check
        def cancelled(runner, task, *args):
            self.store.control(task, "cancel"); return real(runner, task, *args)
        with patch.object(Orchestrator, "_clean_check", cancelled):
            state, result, _ = self.go(self.level("strict"), claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        self.assertEqual((state, result["validation_passed"]), ("CANCELLED", False)); self.assertEqual(self.leftovers(), [])

    def test_the_level_only_goes_up_and_only_by_a_person(self):
        _, _, task = self.go(self.level("fast"), claude=self.scripted("claude"), codex=self.scripted("codex"))
        item = self.item(task)  # tests/new.txt belongs to the tests
        self.assertEqual((item["assurance"], item["advice"]["level"], item["advice"]["reasons"]), ("fast", "standard", ["tests"]))
        self.assertEqual(self.store.get(task)["task"]["execution"]["assurance"], "fast")
        self.assertEqual(self.store.configure(task, assurance="standard")["task"]["execution"]["review_providers"], [{"provider": "claude"}, {"provider": "codex"}])
        self.evidence(task)
        self.assertEqual((self.item(task)["unavailable"], self.item(task)["next_step"]), ({"approve": "auto_review_missing"}, "validate"))
        with self.assertRaisesRegex(HarnessError, "auto_review_missing"): self.approve(task)
        for level in ("standard", "fast"):
            with self.assertRaisesRegex(HarnessError, "assurance_can_only_be_raised"): self.store.configure(task, assurance=level)
        _, result = self.again(task, claude=self.scripted("claude"), codex=self.scripted("codex", PASS))
        self.assertEqual((result["auto_review"]["status"], "clean_check" in result), ("passed", False))
        self.store.configure(task, assurance="strict")
        _, result = self.again(task, claude=self.scripted("claude"), codex=self.scripted("codex"))
        self.assertEqual(result["clean_check"]["status"], "passed"); self.assertIsNone(self.item(task)["advice"])
        _, _, plain = self.go({**self.body(("claude",)), "task_id": "PLAIN"}, claude=self.scripted("claude"))
        self.assertIsNone(self.item(plain)["advice"])
        with self.assertRaisesRegex(HarnessError, "review_requires_another_provider"): self.store.configure(plain, assurance="standard")
        _, _, alone = self.go(self.level("fast", ("claude",)), claude=self.scripted("claude"))
        self.assertEqual([self.item(alone)["advice"][key] for key in ("level", "possible", "validate")], ["standard", False, False])
        _, _, task = self.go(self.level("fast"), claude=self.scripted("claude"), codex=self.scripted("codex"))
        self.assertEqual([self.item(task)["advice"][key] for key in ("possible", "validate")], [True, True])
        with self.store.tx() as c: c.execute("UPDATE managed_tasks SET state='INTERRUPTED' WHERE id=?", (task,))
        self.assertEqual([self.item(task)["advice"][key] for key in ("possible", "validate")], [True, False])

    def test_what_counts_as_large_or_sensitive(self):
        for name, areas in (("src/app.py", []), ("src/author.py", []), ("src/latest.py", []), ("tests/new.txt", ["tests"]), ("web/app.spec.ts", ["tests"]),
                            ("src/userLogin.ts", ["auth"]), ("app/auth/views.py", ["auth"]), ("db/0001_add.py", ["database"]), ("a/schema.sql", ["database"]),
                            (".github/workflows/x.yml", ["ci"]), (".gitlab-ci.yml", ["ci"])):
            self.assertEqual(assurance.touched(name), areas, name)
        base = git(self.root, "rev-parse", "HEAD").strip()
        row = {"task": {"execution": {"assurance": "fast"}}, "worktree": str(self.root), "result": {"base_commit": base}, "state": "FAILED", "lease": None}
        def ask(files, key=str):
            for name, text in files.items(): (self.root / name).write_text(text, encoding="utf-8")
            result = assurance.advice(row, self.root, dict.fromkeys(map(key, files), "x"))
            for name in files: (self.root / name).unlink()
            return result and (result["reasons"], result["lines"])
        self.assertIsNone(ask({"a.py": "x\n" * 79})); self.assertEqual(ask({"a.py": "x\n" * 80}), (["many_lines"], 80))
        self.assertIsNone(ask({"a.py": "", "b.py": ""})); self.assertEqual(ask({"a.py": "", "b.py": "", "c.py": ""}), (["many_files"], 0))
        # Tracked files count by their diff alone, also when the snapshot lowered their names as on Windows.
        (self.root / "Guide.md").write_text("x\n" * 200, encoding="utf-8"); (self.root / "userLogin.md").write_text("a", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-m", "long"); row["result"]["base_commit"] = git(self.root, "rev-parse", "HEAD").strip()
        with patch.object(assurance, "canonical_path", lambda root, name: name.lower()):
            (self.root / "Guide.md").write_text("x\n" * 199 + "y\n", encoding="utf-8")
            self.assertEqual(assurance.measured(self.root, row["result"]["base_commit"], {"guide.md": "x"}), (["Guide.md"], 2))
            self.assertIsNone(assurance.advice(row, self.root, {"guide.md": "x"}))
            self.assertEqual(ask({"userLogin.md": "b"}, str.lower)[0], ["auth"])

    # -- the page

    def page(self):
        server = dashboard.create_server(self.store, "operator")
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        def close(): server.shutdown(); server.server_close(); thread.join()
        self.addCleanup(close); return server

    def call(self, server, path, body=None, *, inside=True, **headers):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20)
        send = {"Host": f"127.0.0.1:{server.server_port}"}
        if body is not None: send.update({"Content-Type": "application/json", "Origin": server.origin, "X-Baton-CSRF": server.csrf_token})
        send.update({key.replace("_", "-"): value for key, value in headers.items()})
        c.request("GET" if body is None else "POST", ("/" + server.secret if inside else "") + path, None if body is None else json.dumps(body), send)
        r = c.getresponse(); data = r.read(); c.close()
        return r.status, json.loads(data) if r.headers["Content-Type"].startswith("application/json") else data.decode("utf-8")

    def test_the_page_answers_like_the_command(self):
        _, _, task = self.go(self.level("fast"), claude=self.scripted("claude"), codex=self.scripted("codex"))
        server = self.page(); status, shown = self.call(server, "/api/state")
        self.assertEqual((status, shown["by"], [i["task"] for i in shown["pending"]]), (200, "operator", [task]))
        row, = shown["tasks"]
        self.assertEqual((row["assurance"], row["state"], row["running"], row["usage"]), ("fast", "REVIEW_REQUIRED", False, {"claude": {"calls": 1, "unclear": 1, "input": 0, "output": 0}}))
        answer = {"task": task, "answer": "cancel", "token": shown["pending"][0]["token"]}
        self.assertEqual(self.call(server, "/api/answer", {**answer, "token": "0" * 16}), (409, {"error": "state_changed_since_shown"}))
        self.assertEqual(self.call(server, "/api/answer", {**answer, "answer": "retry"}), (409, {"error": "answer_not_available"}))
        self.assertEqual(self.call(server, "/api/answer", answer), (200, {"task": task, "answer": "cancel", "state": "CANCELLED"}))
        self.assertEqual(self.call(server, "/api/answer", answer)[0], 409)
        decision, = [e["body"] for e in self.store.events(task) if e["kind"] == "decision"]
        self.assertEqual((decision["answer"], decision["by"]), ("cancel", "operator"))
        _, _, task = self.go(self.level("fast"), claude=self.scripted("claude"), codex=self.scripted("codex"))
        done = self.call(server, "/api/answer", {"task": task, "answer": "approve", "token": self.item(task)["token"]})
        self.assertEqual((done[0], done[1]["state"], done[1]["commit"]["status"]), (200, "COMPLETED", "committed"))

    def test_the_page_takes_an_answer_to_a_question(self):
        from baton.execution import ExecutionResult
        ask = self.scripted("claude"); ask.execute = lambda request, stop: ExecutionResult(summary='```baton-report\n{"question": "Which one?"}\n```')
        body = self.level("fast"); body["execution"]["author_report"] = True; _, _, task = self.go(body, claude=ask, codex=self.scripted("codex"))
        server = self.page(); item = self.call(server, "/api/state")[1]["pending"][0]; answer = {"task": task, "answer": "answer", "token": item["token"]}
        self.assertEqual((item["question"], self.call(server, "/api/answer", answer)), ("Which one?", (409, {"error": "answer_text_required"})))
        self.assertEqual(self.call(server, "/api/answer", {**answer, "text": 1})[0], 400)
        self.assertEqual(self.call(server, "/api/answer", {**answer, "answer": "cancel", "text": "x"}), (409, {"error": "answer_text_not_expected"}))
        self.assertEqual(self.call(server, "/api/answer", {**answer, "text": "첫 번째"}), (200, {"task": task, "answer": "answer", "state": "READY"}))

    def test_the_page_is_local_and_needs_its_address(self):
        self.go(self.level("fast"), claude=self.scripted("claude"), codex=self.scripted("codex"))
        server = self.page(); good = {"task": "x", "answer": "cancel", "token": "t"}
        self.assertEqual(server.server_address[0], "127.0.0.1")
        status, page = self.call(server, "/"); self.assertEqual(status, 200); self.assertIn(server.csrf_token, page)
        for path in ("/static/dashboard.js", "/static/dashboard.css", "/static/common.js", "/static/credentials.css"): self.assertEqual(self.call(server, path)[0], 200)
        for path in ("/", "/api/state", "/static/dashboard.js", "/" + "x" * len(server.secret) + "/", "/" + server.secret + "x/"):
            self.assertEqual(self.call(server, path, inside=False)[0], 404, path)
        self.assertEqual(self.call(server, "/static/gms.js")[0], 404); self.assertEqual(self.call(server, "/../rd.py")[0], 404)
        self.assertEqual(self.call(server, "/api/state", Host="evil.example")[0], 421)
        self.assertEqual(self.call(server, "/api/answer", good, Host="evil.example")[0], 421)
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20)
        c.request("POST", f"/{server.secret}/api/answer", "[" * 16000, {"Content-Type": "application/json", "Origin": server.origin, "X-Baton-CSRF": server.csrf_token})
        self.assertEqual(c.getresponse().status, 400); c.close()
        self.assertEqual(self.call(server, "/api/answer", good, Origin="http://evil.example")[0], 403)
        self.assertEqual(self.call(server, "/api/answer", good, X_Baton_CSRF="wrong")[0], 403)
        self.assertEqual(self.call(server, "/api/answer", good, inside=False)[0], 404)
        for body in ({**good, "by": "someone"}, {**good, "experiment": "x"}, {"answer": "cancel", "token": "t"}, {**good, "answer": 1}, [good]):
            self.assertEqual(self.call(server, "/api/answer", body)[0], 400)
        for path in ("/api/run", "/api/tasks"): self.assertEqual(self.call(server, path, good)[0], 404)
        with self.assertRaises(HarnessError): dashboard.create_server(self.store, "not a name")

    def test_the_page_shows_experiments_and_their_tokens(self):
        experiments = rd.Experiments(self.store)
        (self.root / "bench").mkdir(); (self.root / "bench/e.py").write_text("import json\nprint(json.dumps({'s': len(open('tests/new.txt').read()) if __import__('os').path.exists('tests/new.txt') else 0}))\n", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-m", "bench")
        class Both:
            def __init__(self, usage, flags=()): self.usage, self.flags = usage, list(flags)
            external_calls = False
            def execute(self, request, stop):
                if self.usage: request.usage_sink({"usage": self.usage})
                if request.review: return ExecutionResult(summary=json.dumps({"cause": "measurement", "reason": "r"}))
                (Path(request.cwd) / "tests/new.txt").write_text("longer", encoding="utf-8")
                return ExecutionResult(summary=json.dumps({"hypothesis": "h", "change": "c"}), measurement={"flags": self.flags})
        experiments.create({"experiment_id": "EXP-1", "objective": "o", "metric": {"name": "s", "direction": "max", "noise": 0}, "scope": {"allowed_paths": ["tests"]},
                            "evaluation": {"argv": ["python", "bench/e.py"]}, "proposer": {"provider": "codex"}, "critic": {"provider": "claude"}})
        rd.run(experiments, {"codex": Both({"input_tokens": 10, "output_tokens": 2}, ["incomplete_turn"]), "claude": Both(None)}, "EXP-1")
        server = self.page(); _, shown = self.call(server, "/api/state")
        item, = shown["experiments"]; waiting, = shown["pending_experiments"]
        self.assertEqual((item["baseline"], item["best"]["score"], [n["score"] for n in item["nodes"]], waiting["reason"]), (0, 6, [6], "measurement_suspected"))
        self.assertEqual(item["usage"], {"codex": {"calls": 1, "unclear": 1, "input": 10, "output": 2}, "claude": {"calls": 2, "unclear": 2, "input": 0, "output": 0}})
        status, done = self.call(server, "/api/answer", {"experiment": "EXP-1", "answer": "promote", "token": waiting["token"]})
        self.assertEqual((status, done["state"], Path(done["draft"]["task"]).is_file()), (200, "closed", True))

    def test_token_counts_never_guess(self):
        claude = {"usage": {"input_tokens": 5, "cache_read_input_tokens": 90, "cache_creation_input_tokens": 5, "output_tokens": 7}}
        total = count_usage({}, "claude", [claude])
        self.assertEqual(total, {"claude": {"calls": 1, "unclear": 0, "input": 100, "output": 7}})
        total = count_usage(total, "claude", []); total = count_usage(total, "claude", [{"usage": {"output_tokens": 3}}]); total = count_usage(total, "claude", [claude], False)
        self.assertEqual(total, {"claude": {"calls": 4, "unclear": 3, "input": 200, "output": 14}})
        class Prints(Scripted):
            def execute(self, request, stop):
                request.usage_sink({"provider": "claude", "request_local_id": "turn-1", **claude}); return super().execute(request, stop)
        _, _, task = self.go(self.level("fast"), claude=Prints("claude", self.log), codex=self.scripted("codex"))
        self.assertEqual(dashboard.token_counts(self.store.directory)[task], {"claude": {"calls": 1, "unclear": 0, "input": 100, "output": 7}})
        from baton.observability import MetricsStore
        metrics = MetricsStore(self.store.directory)
        def record(name, flags, *observations):
            ids = metrics.begin({"id": name, "attempt": 1, "task": self.store.get(task)["task"], "result": {}}, self.root); call = metrics.invocation(ids, "claude")
            last = None
            for tokens in observations:
                last = metrics.usage(ids, call, {"provider": "claude", "request_local_id": "turn-1", "usage": {**claude["usage"], "output_tokens": tokens},
                                                 **({"supersedes_event_id": last} if last else {})})
            metrics.end_invocation(ids, call, ExecutionResult(measurement={"flags": flags}), 1)
            return dashboard.token_counts(self.store.directory)[name]["claude"]
        self.assertEqual(record("REVISED", [], 5, 8), {"calls": 1, "unclear": 0, "input": 100, "output": 8})
        self.assertEqual(record("CUT", ["incomplete_turn"], 5), {"calls": 1, "unclear": 1, "input": 100, "output": 5})
        self.store.observe(task, "no_such_action"); self.assertEqual(dashboard.unrecorded(self.store), {task})
        self.assertEqual([row["usage_incomplete"] for row in dashboard.state(self.store, rd.Experiments(self.store), "operator")["tasks"] if row["task"] == task], [True])
        (self.store.directory / "metrics.sqlite3").write_bytes(b"broken" * 100)
        self.assertIsNone(dashboard.token_counts(self.store.directory))

    def test_commands(self):
        import io
        from contextlib import redirect_stdout
        body = self.level("fast"); path = self.root / ".local_runtime/r.json"; path.parent.mkdir(exist_ok=True); path.write_text(json.dumps(body), encoding="utf-8")
        def cli(*arguments):
            out = io.StringIO()
            with redirect_stdout(out): code = main(["--state-dir", str(self.store.directory), *arguments], workspace=self.root)
            return code, out.getvalue()
        code, out = cli("create", "--request", str(path)); self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["assurance_advice"], {"level": "standard", "reasons": ["tests"], "possible": True, "next_step": "assurance"})
        code, out = cli("assurance", "--task", body["task_id"], "--value", "strict")
        self.assertEqual((code, json.loads(out)["task"]["execution"]["assurance"]), (0, "strict"))
        with patch.object(dashboard._Server, "serve_forever", side_effect=KeyboardInterrupt), patch.object(dashboard.webbrowser, "open") as opened:
            code, out = cli("dashboard", "--by", "operator")
        self.assertEqual(code, 0); self.assertIn(opened.call_args.args[0], out)


for name in [n for n in dir(AutoReviewTests) if n.startswith("test_")]:
    if name not in vars(AssuranceTests): setattr(AssuranceTests, name, None)
del AutoReviewTests
