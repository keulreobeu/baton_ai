"""A refused Task request names the field that is wrong, never its value (TASK-REALWORK-001)."""
from __future__ import annotations

import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest

from baton.contracts import HarnessError
from baton.isolation import git
from baton.managed import ManagedStore, validate
from baton.managed_cli import main
from baton.planning import request_field
from baton.routing import profile_path

VALID = {"task_id": "TASK-ONE", "objective": "Offline fixture", "acceptance_criteria": ["AC1"],
         "scope": {"allowed_paths": ["src"], "forbidden_paths": []},
         "validation": [{"argv": ["python", "-m", "unittest"], "acs": ["AC1"]}]}


def changed(**values):
    return {**copy.deepcopy(VALID), **values}


def without(key):
    body = copy.deepcopy(VALID)
    del body[key]
    return body


class RequestFieldTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def refused(self, body, **options):
        with self.assertRaises(HarnessError) as caught:
            validate(body, self.root, **options)
        return str(caught.exception)

    def check(self, cases, **options):
        for body, code, field in cases:
            with self.subTest(code=code, field=field):
                self.assertEqual(self.refused(body, **options), code)
                self.assertEqual(request_field(code, body), field)

    def test_the_fixture_itself_is_accepted(self):
        self.assertEqual(validate(changed(), self.root)["task_id"], "TASK-ONE")

    def test_codes_of_real_refusals_name_their_field(self):
        check = VALID["validation"][0]
        self.check([
            (changed(objective=" "), "invalid_objective", "objective"),
            (changed(acceptance_criteria=[]), "invalid_criteria", "acceptance_criteria"),
            (changed(scope={"allowed_paths": []}), "empty_scope", "scope.allowed_paths"),
            (changed(scope={"allowed_paths": ["src"], "forbidden_paths": ["src/a.py"]}), "conflicting_scope", "scope"),
            (changed(priority="urgent"), "invalid_priority", "priority"),
            (changed(execution={"runtime": "cloud"}), "unsupported_runtime", "execution.runtime"),
            (changed(execution={"providers": []}), "invalid_provider_chain", "execution.providers"),
            (changed(execution={"assurance": "extreme"}), "invalid_assurance", "execution.assurance"),
            (changed(execution={"continue_partial": True}), "continue_partial_requires_providers", "execution.continue_partial"),
            (changed(execution={"objective_mode": "twice"}), "invalid_objective_mode", "execution.objective_mode"),
            (changed(execution={"knowledge": "all"}), "invalid_knowledge", "execution.knowledge"),
            (changed(safety={"allow_destructive_operations": True}), "unsafe_safety_policy", "safety"),
            (changed(depends_on=["TASK-ONE"]), "invalid_dependencies", "depends_on"),
            (changed(context_files="src/a.py"), "invalid_context", "context_files"),
            (changed(context_files=["other/a.py"]), "context_not_code", "context_files"),
            (changed(validation="none"), "invalid_validation", "validation"),
            (changed(validation=[{**check, "argv": ["whoami"]}]), "validation_command_not_allowed", "validation"),
            (changed(validation=[]), "all_criteria_require_validation", "validation"),
        ])

    def test_a_missing_key_is_named_in_order(self):
        self.check([(without(key), "invalid_task", key) for key in ("task_id", "objective", "acceptance_criteria", "scope")])
        self.check([
            ({}, "invalid_task", "task_id"),
            (changed(scope={}), "invalid_task", "scope.allowed_paths"),
            (changed(scope="src"), "invalid_task", "scope"),
        ])

    def test_context_that_every_run_would_refuse_is_refused_at_registration(self):
        store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)
        (self.root / "src/data").mkdir(parents=True); (self.root / "docs").mkdir()
        (self.root / "src/small.py").write_text("x = 1\n", encoding="utf-8")
        for name in ("one", "two", *"abcdef"): (self.root / f"src/{name}.py").write_text("#" * 20_000, encoding="utf-8")
        (self.root / "src/big.py").write_text("#" * 24_001, encoding="utf-8")
        for number, (values, code, field) in enumerate((
            ({"context_files": ["docs/a.md"]}, "context_outside_scope", "context_files"),
            ({"context_files": ["src/data/a.py"]}, "sensitive_context_path", "context_files"),
            ({"context_files": ["src/a.exe"]}, "context_not_code", "context_files"),
            ({"context_files": ["src/big.py"]}, "context_too_large", "context_files"),
            ({"context_files": ["src/missing.py", "src/one.py", "src/two.py"]}, "context_too_large", "context_files"),
            ({"context_files": [f"src/{name}.py" for name in ("one", "two", *"abcdef")]}, "context_too_large", "context_files"),
            ({"objective": "x" * 32_001}, "context_too_large", None))):
            body = changed(task_id=f"TASK-{number}", **values)
            with self.subTest(code=code, number=number):
                with self.assertRaises(HarnessError) as caught: store.create(body)
                self.assertEqual((str(caught.exception), request_field(code, body)), (code, field))
                request = self.root / "plan.json"; request.write_text(json.dumps({"objective": "plan", "tasks": [body]}), encoding="utf-8")
                out = io.StringIO()
                with contextlib.redirect_stdout(out): self.assertEqual(main(["plan", "--request", str(request)], workspace=self.root), 2)
                self.assertEqual(json.loads(out.getvalue())["error"], code)
        self.assertEqual(store.tasks(), [])
        # A file that is not there yet, and sizes that an earlier Task may still change, are left to the run.
        store.create(changed(context_files=["src/small.py", "src/missing.py"]))
        store.create(changed(task_id="TASK-LATER", depends_on=["TASK-ONE"], context_files=["src/big.py"]))
        # The same request again is no new registration, whatever the file has become.
        (self.root / "src/small.py").write_text("#" * 24_001, encoding="utf-8")
        store.create(changed(context_files=["src/small.py", "src/missing.py"]))

    def test_the_size_counts_only_for_the_files_a_task_starts_from(self):
        git(self.root, "init", "-b", "main"); git(self.root, "config", "user.name", "Offline fixture"); git(self.root, "config", "user.email", "fixture@example.invalid")
        (self.root / ".gitignore").write_text(".local_runtime/\n", encoding="utf-8"); (self.root / "src").mkdir()
        file = self.root / "src/a.py"; file.write_text("x = 1\n", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-m", "fixture")
        store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)
        file.write_text("#" * 24_001, encoding="utf-8")
        store.create(changed(context_files=["src/a.py"]))  # it starts from the small, committed file
        git(self.root, "commit", "-am", "large")
        with self.assertRaisesRegex(HarnessError, "context_too_large"): store.create(changed(task_id="TASK-TWO", context_files=["src/a.py"]))

    def test_the_limit_outside_its_range_is_named(self):
        for key, cap in (("max_attempts", 5), ("timeout_seconds", 7200), ("total_timeout_seconds", 14400)):
            self.check([(changed(execution={key: value}), "invalid_execution_limit", "execution." + key)
                        for value in (0, cap + 1, True, "1", None, 1.5)])
            for value in (1, cap):
                self.assertIsNone(request_field("invalid_execution_limit", changed(execution={key: value})))
        self.check([(changed(execution={"max_attempts": 2, "timeout_seconds": 0, "total_timeout_seconds": 0}),
                     "invalid_execution_limit", "execution.timeout_seconds"),
                    # validate also accepts the settings as a list of pairs.
                    (changed(execution=[["max_attempts", 0]]), "invalid_execution_limit", "execution.max_attempts")])

    def test_a_refused_routing_request_is_named(self):
        support = self.root / ".local_runtime" / "routing-support.md"
        support.parent.mkdir()
        support.write_text("~~~toml\nschema = 1\nmodels = []\n[hosts]\n~~~\n", encoding="utf-8")

        def routed(routing=(), **execution):
            return changed(execution={"routing": {"provider": "codex", "author": "implement-local",
                                                  "approved": ["codex any-model medium normal"], **dict(routing)}, **execution})
        self.check([
            (changed(execution={"routing": "text"}), "invalid_routing_request", "execution.routing"),
            (routed({"author": "nobody"}), "invalid_routing_request", "execution.routing"),
            (routed({"approved": []}), "routing_task_approval_required", "execution.routing.approved"),
            (routed({"approved": ["nobody any-model medium normal"]}), "invalid_routing_approval", "execution.routing.approved"),
            (routed({"reviewer": "review-final"}, assurance="fast"), "fast_excludes_review_providers", "execution.routing.reviewer"),
            (routed({"review_provider": "claude"}, assurance="fast"), "fast_excludes_review_providers", "execution.routing.review_provider"),
            (routed({"review_provider": "codex"}), "review_requires_another_provider", "execution.routing.review_provider"),
        ], for_registration=True)

    def test_a_request_that_contradicts_the_routing_table_is_named(self):
        lines = ["~~~toml", "schema = 1"]
        for name, plan in (("codex", "pro"), ("claude", "max")):
            lines += [f"[hosts.{name}]", f'plan = "{plan}"', 'confirmed = "2000-01-01"', 'expires = "2999-12-31"',
                      *(f"{flag} = true" for flag in ("subscription_only", "overages_disabled", "normal_speed", "quota_available"))]
        for provider, family, plan in (("codex", "sol", "pro"), ("claude", "opus", "max")):
            lines += ["[[models]]", f'provider = "{provider}"', f'family = "{family}"', f'id = "{family}-1"',
                      'released = "2024-01-01"', f'plans = ["{plan}"]', 'efforts = ["medium", "high"]', 'status = "available"']
        support = self.root / ".local_runtime" / "routing-support.md"
        support.parent.mkdir()
        support.write_text("\n".join([*lines, "~~~", ""]), encoding="utf-8")
        source = profile_path(self.root).read_text(encoding="utf-8")

        def table(extra):
            (self.root / "baton-routing.md").write_text(source.replace("schema = 1", "schema = 1\n" + extra, 1), encoding="utf-8")

        def routed(**routing):
            return changed(execution={"routing": {"author": "implement-local", "approved": [
                "codex sol-1 medium normal", "claude opus-1 high normal"], **routing}})
        table('[ladders]\nimplement-local = ["codex sol medium normal", "claude opus high normal"]')
        self.check([
            (routed(approved=["claude opus high normal"]), "routing_floating_model_alias", "execution.routing.approved"),
            (routed(), "routing_ladder_requires_continue_partial", "execution.continue_partial"),
            (routed(preset="economy"), "routing_request_conflicts_with_ladder", "execution.routing"),
            (routed(provider="claude"), "routing_request_conflicts_with_ladder", "execution.routing"),
        ], for_registration=True)
        table('[roles]\nreview-final = "codex sol high normal"')
        self.check([(routed(provider="codex", review_provider="claude"), "routing_reviewer_provider_conflicts_with_override",
                     "execution.routing.review_provider")], for_registration=True)

    def test_a_refused_reviewer_names_a_setting_that_the_request_has(self):
        claude = [{"provider": "claude"}]
        self.check([
            (changed(execution={"providers": claude, "review_providers": claude}),
             "review_requires_another_provider", "execution.review_providers"),
            (changed(execution={"providers": claude, "review_providers": claude, "assurance": "fast"}),
             "fast_excludes_review_providers", "execution.review_providers"),
            (changed(execution={"providers": claude, "assurance": "standard"}),
             "review_requires_another_provider", "execution.providers"),
        ])

    def test_none_when_the_code_cannot_say_it(self):
        self.check([
            (changed(task_id="a b"), "invalid_identifier", None),
            (changed(depends_on=["a b"]), "invalid_identifier", None),
            (changed(scope={"allowed_paths": ["../x"]}), "invalid_path", None),
            (changed(execution={"fallback_provider": "unknown"}), "unsupported_provider", None),
            (changed(priority=["high"]), "invalid_task", None),  # every required key is there
            ([], "invalid_task", None),
        ])
        self.assertIsNone(request_field("no_such_code", VALID))

    def test_wrong_types_never_raise(self):
        odd = (None, True, 1, 1.5, "text", [], [1], {}, {"x": 1})
        bodies = [*odd, *({**VALID, key: value} for key in ("scope", "execution") for value in odd),
                  *({**VALID, "execution": {"routing": value}} for value in odd), {**VALID, "execution": [[[], 1]]}]
        for body in bodies:
            for code in ("invalid_task", "invalid_execution_limit", "invalid_priority", "fast_excludes_review_providers",
                         "review_requires_another_provider", *odd):
                with self.subTest(code=code, body=body):
                    field = request_field(code, body)
                    self.assertTrue(field is None or isinstance(field, str))

    def run_cli(self, command, body):
        path = self.root / "request.json"
        path.write_text(json.dumps(body), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main([command, "--request", str(path)], workspace=self.root)
        return code, out.getvalue()

    def test_the_command_prints_the_field_and_no_value(self):
        for command in ("create", "new-task"):
            code, out = self.run_cli(command, changed(priority="value-of-the-request"))
            self.assertEqual((code, json.loads(out)), (2, {"status": "error", "error": "invalid_priority", "field": "priority"}))
            self.assertNotIn("value-of-the-request", out)
            code, out = self.run_cli(command, changed(task_id="a b"))
            self.assertEqual((code, json.loads(out)), (2, {"status": "error", "error": "invalid_identifier"}))
            code, out = self.run_cli(command, changed(execution={"routing": {"author": "value-of-the-request"}}))
            self.assertEqual((code, json.loads(out)), (2, {"status": "error", "error": "invalid_routing_request", "field": "execution.routing"}))

    def test_other_commands_print_the_same_error_as_before(self):
        code, out = self.run_cli("plan", {"objective": "Plan", "tasks": [changed(priority="urgent")]})
        self.assertEqual((code, json.loads(out)), (2, {"status": "error", "error": "invalid_priority"}))


if __name__ == "__main__":
    unittest.main()
