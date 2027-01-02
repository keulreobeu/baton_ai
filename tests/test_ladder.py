"""SELECT-001: the routing table for direct runs, moving up, questions and the report. Fake providers; no model is called."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date, datetime
import io
import json
import ntpath
from pathlib import Path
import unittest
from unittest.mock import patch

from baton import inbox, ladder, quota_wait
from baton.contracts import HarnessError
from baton.execution import ExecutionResult
from baton.isolation import git
from baton.managed import validate
from baton.managed_cli import main
from baton.orchestrator import Orchestrator
from baton.rd import Experiments
from baton.routing import profile_path
from tests import test_provider_chain as chain_tests
from tests.test_auto_review import CHANGES, PASS

STEPS = ("codex sol medium normal", "codex sol high normal", "claude opus high normal")
MODELS = (("codex", "sol", "sol-1"), ("claude", "opus", "opus-1"), ("claude", "fable", "fable-1"), ("antigravity", "carbon", "carbon-1"), ("codex", "astra", "astra-1"))
APPROVED = [f"{provider} {name} {effort} normal" for provider, _, name in MODELS for effort in ("medium", "high")]
LIMIT = ExecutionResult("error", "quota")


def failing(name, more=""): return f"import unittest\nclass N(unittest.TestCase):\n def test_{name}(self): self.fail()\n{more}"


GOOD = "import unittest\nclass N(unittest.TestCase):\n def test_n(self): pass\n"
SKIPPED = "import unittest\nclass N(unittest.TestCase):\n @unittest.skip('later')\n def test_n(self): pass\n"


def asks(text="Which one?", write=None): return write, ExecutionResult(summary="Done.\n```baton-report\n" + json.dumps({"question": text}) + "\n```")


class Scripted:
    """Each author run takes the next item: a test file to write, a result, or both."""
    def __init__(self, name, log, runs, reviews=()): self.name, self.log, self.runs, self.reviews = name, log, list(runs), list(reviews)
    def preflight(self, cwd, stop): return None, ""

    def execute(self, request, stop):
        self.log.append((self.name, request.model, request.effort, "review" if request.review else "author", request))
        if request.review: return ExecutionResult(summary=self.reviews.pop(0))
        item = self.runs.pop(0)
        text, result = item if isinstance(item, tuple) else (item, None) if isinstance(item, str) else (None, item)
        if text is not None: (Path(request.cwd) / "tests/test_new.py").write_text(text, encoding="utf-8")
        return result or ExecutionResult(summary="done", session_id=self.name + "-session")


class LadderTests(chain_tests.ProviderChainTests):
    """Reuses the chain fixture only; its own tests are removed below."""
    def setUp(self):
        super().setUp(); self.log = []
        self.source = profile_path(self.root).read_text(encoding="utf-8"); self.table(STEPS); self.support()

    def table(self, steps, extra=""):
        ladders = f'\n[ladders]\nimplement-local = {json.dumps(list(steps))}' if steps else ""
        (self.root / "baton-routing.md").write_text(self.source.replace("schema = 1", "schema = 1" + ladders + extra, 1), encoding="utf-8")

    def support(self, *, off=(), **host):
        today = date.today().isoformat(); lines = ["~~~toml", "schema = 1"]
        for name, plan in (("codex", "pro"), ("claude", "max"), ("antigravity", "ultra")):
            values = {"plan": plan, "confirmed": today, "expires": today, "subscription_only": True, "overages_disabled": True, "normal_speed": True,
                      "quota_available": True, **({"single_model": True} if name == "antigravity" else {}), **host}
            lines += [f"[hosts.{name}]", *(f"{key} = {json.dumps(value)}" for key, value in values.items())]
        for provider, family, name in MODELS:
            plan = {"codex": "pro", "claude": "max", "antigravity": "ultra"}[provider]
            values = {"provider": provider, "family": family, "id": name, "released": "2024-01-01", "plans": [plan], "efforts": ["medium", "high"],
                      "status": "withdrawn" if name in off else "available"}
            lines += ["[[models]]", *(f"{key} = {json.dumps(value)}" for key, value in values.items())]
        path = self.root / ".local_runtime/routing-support.md"; path.parent.mkdir(exist_ok=True)
        path.write_text("\n".join([*lines, "~~~", ""]), encoding="utf-8")

    def routed(self, *, routing=(), **execution):
        body = self.body(); del body["execution"]["providers"]
        body["execution"].update({"continue_partial": True, "routing": {"author": "implement-local", "approved": APPROVED, **dict(routing)}, **execution})
        return body

    def go(self, body, codex=(), claude=(), reviews=(), **others):
        self.ais = {"codex": codex if isinstance(codex, Scripted) else Scripted("codex", self.log, codex), "claude": claude if isinstance(claude, Scripted) else Scripted("claude", self.log, claude),
                    "antigravity": Scripted("antigravity", self.log, (), reviews), **others}
        return self.run_chain(body, self.ais)

    def again(self, task):
        report = Orchestrator(self.store, self.ais).run(task); return report["state"], report["result"]

    def steps(self): return [entry[:3] for entry in self.log if entry[3] == "author"]

    def refused(self, body, reason):
        with self.assertRaisesRegex(HarnessError, reason): self.store.create(body)

    # -- AC-01 to AC-03: registration

    def test_a_role_becomes_fixed_steps_providers_and_reviewers(self):
        body = self.routed(assurance="standard"); execution = self.store.create(deepcopy(body))["task"]["execution"]
        self.assertEqual(execution["ladder"], [{"provider": "codex", "model": "sol-1", "effort": "medium", "speed": "normal", "family": "sol"},
                                               {"provider": "codex", "model": "sol-1", "effort": "high", "speed": "normal", "family": "sol"},
                                               {"provider": "claude", "model": "opus-1", "effort": "high", "speed": "normal", "family": "opus"}])
        self.assertEqual(execution["providers"], [{"provider": "codex", "model": "sol-1", "effort": "medium"}, {"provider": "claude", "model": "opus-1", "effort": "high"}])
        self.assertEqual((execution["review_providers"], execution["max_attempts"]), ([{"provider": "antigravity", "model": "carbon-1", "effort": "high"}], 3))
        self.table(("claude fable high normal",)); self.assertEqual(self.store.create(body)["task"]["execution"], execution)  # the table changed, the Task did not
        self.support(off=("opus-1",)); self.assertEqual(validate(self.store.get(body["task_id"])["task"], self.root)["execution"], execution)
        self.assertEqual(self.log, [])

    def test_review_is_advised_before_the_start(self):
        path = self.root / ".local_runtime/advice.json"
        def ask(command, name, paths=("src/app.py",), **execution):
            body = self.routed(**execution); body["task_id"] = name; body["scope"]["allowed_paths"] = list(paths)
            path.write_text(json.dumps(body), encoding="utf-8")
            with redirect_stdout(io.StringIO()) as out:
                code = main(["--state-dir", str(self.store.directory), *command, "--request", str(path)], workspace=self.root)
            self.assertEqual(code, 0, out.getvalue()); return json.loads(out.getvalue()).get("assurance_advice")
        preview, create = ("routing", "preview"), ("new-task",)
        advised = {"level": "standard", "reasons": ["tests"], "possible": True}
        self.assertEqual(ask(preview, "A", ["src/app.py", "tests/test_new.py"], assurance="fast"), advised)
        self.assertEqual(self.store.tasks(), [])
        self.assertEqual(ask(create, "A", ["src/app.py", "tests/test_new.py"], assurance="fast"), {**advised, "next_step": "new_task"})
        self.assertEqual(self.store.get("A")["task"]["execution"]["assurance"], "fast")  # advice only
        with self.assertRaisesRegex(HarnessError, "registered_route_requires_new_task"): self.store.configure("A", assurance="standard")
        self.assertEqual(ask(preview, "B", ["a.py", "b.py", "src/login.py"], assurance="fast")["reasons"], ["many_files", "auth"])
        own = [entry for entry in APPROVED if not entry.startswith("antigravity")]
        self.assertIs(ask(preview, "B", ["tests/test_new.py"], assurance="fast", routing={"approved": own})["possible"], False)
        self.assertIsNone(ask(preview, "B", assurance="fast")); self.assertIsNone(ask(create, "B", assurance="fast"))
        for level in ({"assurance": "standard"}, {}): self.assertIsNone(ask(preview, "C", ["tests/test_new.py"], **level))
        self.assertEqual(self.log, [])

    def test_without_a_step_list_the_table_gives_one_step(self):
        self.table(()); execution = self.store.create(self.routed(continue_partial=False))["task"]["execution"]
        self.assertEqual(([step["model"] for step in execution["ladder"]], execution["routing_selection"]["author"]["source"]), (["sol-1"], "preset"))
        self.assertNotIn("review_providers", execution)
        execution = self.store.create(self.routed(assurance="fast"))["task"]["execution"]; self.assertNotIn("review_providers", execution)

    def test_registration_refuses_what_it_cannot_fix(self):
        for extra in ({"providers": [{"provider": "codex"}]}, {"ladder": []}, {"model": "x"}, {"review_providers": [{"provider": "claude"}]}, {"preferred_provider": "codex"},
                      {"fallback_provider": "gms"}, {"allow_fallback": True}, {"session_id": "older"}):
            with self.subTest(extra=extra): self.refused(self.routed(**extra), "routing_conflicts_with_explicit_execution")
        own = self.body(("codex",)); own["execution"]["ladder"] = [{"provider": "codex"}]; self.refused(own, "ladder_is_read_only")
        copy = self.store.create(self.routed())["task"]; copy["task_id"] = "COPY"; self.refused(copy, "routing_selection_is_read_only")
        self.refused(self.routed(routing={"author": "nobody"}), "invalid_routing_request")
        body = self.routed(); del body["execution"]["routing"]["author"]; self.refused(body, "invalid_routing_request")
        self.refused(self.routed(routing={"approved": APPROVED[:1]}), "routing_author_blocked:no_supported_approved_model")
        self.refused(self.routed(continue_partial=False), "routing_ladder_requires_continue_partial")
        self.refused(self.routed(routing={"preset": "economy"}), "routing_request_conflicts_with_ladder")
        self.refused(self.routed(routing={"provider": "claude"}), "routing_request_conflicts_with_ladder")
        self.refused(self.routed(assurance="fast", routing={"reviewer": "review-final"}), "fast_excludes_review_providers")
        self.refused(self.routed(routing={"review_provider": "claude"}), "review_requires_another_provider")
        self.refused(self.routed(assurance="standard", routing={"approved": [item for item in APPROVED if "carbon" not in item]}), "routing_reviewer_blocked:no_independent_reviewer")
        self.support(off=("carbon-1",)); self.refused(self.routed(assurance="strict"), "routing_reviewer_blocked:no_supported_approved_model")
        for steps, reason in ((("codex sol medium normal", "claude opus high normal", "codex sol high normal"), "invalid_routing_ladder"),
                              (("codex sol medium normal",) * 2, "invalid_routing_ladder"), (("codex sol medium normal", "codex sol medium normal sol-1"), "invalid_routing_ladder"),
                              (("codex sol medium fast",), "routing_ladder_speed_must_be_normal"), (("codex sol medium",), "invalid_routing_option")):
            with self.subTest(steps=steps): self.table(steps); self.refused(self.routed(), reason)

    def test_a_level_cannot_be_raised_without_a_registered_reviewer(self):
        task = self.store.create(self.routed(assurance="fast"))["id"]
        with self.assertRaisesRegex(HarnessError, "registered_route_requires_new_task"): self.store.configure(task, assurance="standard")
        with self.assertRaisesRegex(HarnessError, "registered_route_requires_new_task"): self.store.configure(task, provider="codex")

    def test_a_step_or_reviewer_that_lost_its_support_stops(self):
        body = self.routed(); self.store.create(body); self.support(off=("sol-1",))
        state, result, _ = self.go(body, codex=[GOOD])
        self.assertEqual((state, result["reason"], self.log), ("BLOCKED", "routing_dispatch_blocked:withdrawn", []))
        self.support(); body = self.routed(assurance="standard"); self.store.create(body); self.support(off=("carbon-1",))
        state, result, _ = self.go(body, codex=[GOOD], reviews=[PASS])
        self.assertEqual((state, result["auto_review"]["status"], result["auto_review"]["reason"], len(self.log)), ("REVIEW_REQUIRED", "stopped", "routing_dispatch_blocked:withdrawn", 1))

    def test_the_step_and_the_reviewer_that_run_are_the_ones_checked(self):
        body = self.routed(); self.store.create(body); self.support(off=("opus-1",))
        state, result, _ = self.go(body, codex=[failing("a"), failing("b")], claude=[GOOD])
        self.assertEqual((state, result["reason"], len(self.log)), ("BLOCKED", "routing_dispatch_blocked:withdrawn", 2))
        self.support(); self.table(STEPS[:1]); self.log.clear(); body = self.routed(assurance="standard")
        self.assertEqual([entry["provider"] for entry in self.store.create(body)["task"]["execution"]["review_providers"]], ["claude", "antigravity"])
        self.support(off=("carbon-1",)); ais = {"claude": Scripted("claude", self.log, ())}; ais["claude"].preflight = lambda cwd, stop: ("auth", "")
        _, result, _ = self.go(body, codex=[GOOD], reviews=[PASS], **ais)
        self.assertEqual((result["auto_review"]["reason"], len(self.log)), ("routing_dispatch_blocked:withdrawn", 1))

    def test_preview_works_for_a_direct_run(self):
        request = self.root / "request.json"; request.write_text(json.dumps(self.routed(assurance="standard")), encoding="utf-8"); output = io.StringIO()
        with redirect_stdout(output): code = main(["routing", "preview", "--request", str(request)], workspace=self.root)
        shown = json.loads(output.getvalue())
        self.assertEqual((code, len(shown["author"]["steps"]), shown["reviewer"]["steps"][0]["supported"]["model"]), (0, 3, "carbon-1"))

    # -- AC-04, AC-05, AC-07: moving up

    def test_a_failed_test_moves_up_and_the_same_failure_changes_the_model(self):
        state, result, _ = self.go(self.routed(), codex=[failing("a"), failing("b")], claude=[GOOD])
        self.assertEqual(self.steps(), [("codex", "sol-1", "medium"), ("codex", "sol-1", "high"), ("claude", "opus-1", "high")])
        self.assertEqual((state, result["ladder_index"], result["climbs"]), ("REVIEW_REQUIRED", 2, 2))
        self.assertEqual([(m["from"], m["to"], m["cause"], m["attempt"]) for m in result["ladder_history"]], [(0, 1, "tests", 2), (1, 2, "tests", 3)])
        self.assertIsNone(self.log[1][4].session_id); self.assertIn("Unfinished changes", self.log[2][4].context)
        self.table(("codex sol medium normal", "codex sol high normal", "codex astra high normal")); self.log.clear()
        state, result, _ = self.go(self.routed(max_attempts=2), codex=[failing("a"), failing("a")])
        self.assertEqual((state, result["reason"], result["validation"][0]["failures"], result["validation"][0]["failed_tests"]), ("FAILED", "validation_failed", 1, ["test_new.N.test_a"]))
        self.assertEqual(ladder.climb([{"provider": "a", "model": "1"}] * 2 + [{"provider": "a", "model": "2"}], 0, 1, result["last_failure"], result["ladder_due"]), (2, False))

    def test_where_a_failure_leads(self):
        steps = [{"provider": "a", "model": "1"}, {"provider": "a", "model": "1"}, {"provider": "a", "model": "2"}, {"provider": "b", "model": "1"}]
        same, other, nameless = {"kind": "tests", "names": ["t"]}, {"kind": "tests", "names": ["u"]}, {"kind": "tests", "names": []}
        review = {"kind": "review", "names": ["t"]}
        for index, climbs, last, due, expected in ((0, 0, None, same, (1, False)), (0, 0, other, same, (1, False)), (0, 1, same, same, (2, False)), (0, 1, nameless, nameless, (1, False)),
                                                   (0, 1, review, same, (1, False)), (2, 1, same, same, (3, False)), (3, 1, same, same, (None, True)), (0, 2, same, same, (None, True)),
                                                   (0, 2, other, same, (None, False)), (0, 2, review, review, (None, False)), (3, 0, None, same, (None, False))):
            with self.subTest(index=index, climbs=climbs, last=last, due=due): self.assertEqual(ladder.climb(steps, index, climbs, last, due), expected)
        self.assertEqual(ladder.climb(steps[:2], 0, 1, same, same), (1, False))  # no other model: the next effort

    def test_the_same_failure_at_the_top_stops_for_a_person(self):
        self.table(STEPS[:1])
        state, result, task = self.go(self.routed(), codex=[failing("a"), failing("a"), GOOD])
        self.assertEqual((state, result["reason"], len(self.log), result.get("climbs", 0)), ("FAILED", "ladder_exhausted", 2, 0))
        self.store.ready(task); state, result = self.again(task)
        self.assertEqual((state, len(self.log)), ("REVIEW_REQUIRED", 3))

    def test_findings_move_up_inside_the_same_attempt(self):
        state, result, task = self.go(self.routed(assurance="standard"), codex=[GOOD, GOOD + "# 2\n"], claude=[GOOD + "# 3\n"], reviews=[CHANGES, CHANGES, PASS])
        self.assertEqual(self.steps(), [("codex", "sol-1", "medium"), ("codex", "sol-1", "high"), ("claude", "opus-1", "high")])
        self.assertEqual((state, result["auto_review"]["status"], result["climbs"], result["auto_review"]["fixes"]), ("REVIEW_REQUIRED", "passed", 2, 2))
        self.assertEqual({m["cause"] for m in result["ladder_history"]}, {"review"}); self.assertEqual(self.store.get(task)["attempt"], 1)

    def test_a_limit_goes_to_the_next_ai_and_is_no_climb(self):
        state, result, _ = self.go(self.routed(), codex=[LIMIT], claude=[GOOD])
        self.assertEqual((state, self.steps()[-1], result.get("climbs", 0), result["ladder_index"]), ("REVIEW_REQUIRED", ("claude", "opus-1", "high"), 0, 2))
        self.assertEqual([(m["from"], m["to"], m["cause"]) for m in result["ladder_history"]], [(0, 2, "quota")])

    def test_a_search_starts_again_at_the_confirmed_step(self):
        body = self.routed(); state, result, task = self.go(body, codex=[LIMIT, GOOD], claude=[ExecutionResult("error", "timeout")])
        self.assertEqual((state, result["reason"], result.get("ladder_index", 0)), ("FAILED", "timeout", 0))
        self.store.ready(task); state, _ = self.again(task); self.assertEqual((state, self.steps()[-1]), ("REVIEW_REQUIRED", ("codex", "sol-1", "medium")))

    def test_a_quota_wait_looks_only_from_the_confirmed_step_on(self):
        clock = [datetime(2026, 12, 29, 12, 0).timestamp()]
        with patch.object(quota_wait, "now", lambda: clock[0]):
            state, result, task = self.go(self.routed(wait_for_quota=True, max_attempts=5), codex=[failing("a"), failing("b")], claude=[LIMIT, GOOD])
            self.assertEqual((state, result["reason"], result["quota_wait"]["provider_index"], result["ladder_index"]), ("WAITING_FOR_PROVIDER", "quota_wait", 2, 2))
            clock[0] += 6 * 3600; Orchestrator(self.store, self.ais).worker(once=True)
        row = self.store.get(task); self.assertEqual((row["state"], self.steps()[-1], len(self.steps())), ("REVIEW_REQUIRED", ("claude", "opus-1", "high"), 4))
        self.log.clear()
        with patch.object(quota_wait, "now", lambda: clock[0]):  # every AI stopped, but one of them not by a limit
            state, result, _ = self.go(self.routed(wait_for_quota=True), codex=[LIMIT], claude=[ExecutionResult("error", "auth")])
        self.assertEqual((state, result["quota_wait"]["reason"]), ("WAITING_FOR_PROVIDER", "not_only_quota"))

    def test_other_errors_never_move_up(self):
        for error in ("billing", "permission", "timeout", "uncertain", "unknown"):
            with self.subTest(error=error):
                self.log.clear(); state, result, _ = self.go(self.routed(), codex=[ExecutionResult("error", error)])
                self.assertEqual((len(self.log), result.get("ladder_index", 0), result.get("ladder_due")), (1, 0, None)); self.assertIn(state, {"BLOCKED", "FAILED"})
        self.log.clear(); state, result, _ = self.go(self.routed(), codex=[ExecutionResult("error", "network"), GOOD])
        self.assertEqual((state, [step[2] for step in self.steps()], result.get("climbs", 0)), ("REVIEW_REQUIRED", ["medium", "medium"], 0))

    def test_checks_that_say_nothing_about_the_model_go_to_a_person(self):
        for text, reason in ((SKIPPED, "validation_tests_skipped"), ("import unittest\nclass N(unittest.TestCase):\n @unittest.expectedFailure\n def test_n(self): self.fail()\n", "validation_tests_skipped")):
            with self.subTest(reason=reason):
                self.log.clear(); state, result, _ = self.go(self.routed(), codex=[text])
                self.assertEqual((state, result["reason"], len(self.log), result.get("ladder_due")), ("FAILED", reason, 1, None))
        body = self.routed(); body["validation"][0]["argv"] = ["python", "-m", "unittest", "discover", "-s", "tests", "-p", "none*.py"]
        self.log.clear(); state, result, _ = self.go(body, codex=[GOOD]); self.assertEqual((state, result["reason"], len(self.log)), ("FAILED", "validation_tests_not_run", 1))
        self.log.clear(); state, _, _ = self.go(self.body(("codex",)), codex=[SKIPPED, GOOD]); self.assertEqual((state, len(self.log)), ("REVIEW_REQUIRED", 2))  # as before without steps

    def test_what_the_checks_showed(self):
        test = {"argv": ["python", "-m", "unittest", "x"], "exit_code": 1, "test_count": 1}
        failed = {**test, "failures": 1, "failed_tests": ["a"]}; ast = {"argv": ["direct_file", "python_ast", "x.py"], "exit_code": 2, "failures": 1, "failed_tests": []}
        required = {"argv": ["required_tests_executed"], "exit_code": 2}
        nested = lambda *items: [{**test, "exit_code": 2, "planner": {"executed_checks": list(items)}}]
        for checks, expected in (([failed], ({"kind": "tests", "names": ["a"]}, None)), (nested(failed, required), ({"kind": "tests", "names": ["a"]}, None)), (nested(failed, ast), ({"kind": "tests", "names": []}, None)),
                                 ([failed, {**test, "skipped": 1}], ({"kind": "tests", "names": ["a"]}, None)), ([{**failed, "state_changed": True}], (None, "validation_state_changed")),
                                 (nested(failed, {**test, "record_unreadable": True}), (None, "validation_record_unreadable")), (nested(required), (None, "required_tests_not_executed")),
                                 ([{**test, "test_count": 0}], (None, "validation_tests_not_run")), ([test], (None, "validation_failure_unclear")), (None, (None, "validation_failure_unclear"))):
            with self.subTest(checks=checks): self.assertEqual(ladder.verdict(checks), expected)

    def test_failed_names_are_read_whole_or_not_at_all(self):
        out = "FAIL: test_a (tests.test_x.X.test_a)\nERROR: test_b (tests.test_x.X.test_b) (i=1)\nERROR: setUpClass (tests.test_x.Y)\n\nRan 3 tests in 0.1s\n\nFAILED (failures=1, errors=2, skipped=1)\n"
        unit, pyt = ["python", "-m", "unittest"], ["python", "-m", "pytest"]
        for argv, code, text, expected in ((unit, 1, out, (3, ["tests.test_x.X.test_a", "tests.test_x.X.test_b", "tests.test_x.Y.setUpClass"])),
                                           (unit, 1, "FAIL: printed by a test\n" + out, (3, [])), (unit, 0, "OK (skipped=1)", (0, [])), (unit, 5, "Ran 0 tests", (0, [])),
                                           (pyt, 1, "FAILED tests/x.py::test_a - boom\nERROR tests/y.py\n==== 1 failed, 2 passed, 1 error in 0.10s ====", (2, ["tests/x.py::test_a", "tests/y.py"])),
                                           (pyt, 1, "1 failed in 0.1s", (1, [])), (["python", "-m", "compileall", "x"], 1, "", (1, [])), (["git", "diff", "--check"], 2, "", (1, [])),
                                           (["git", "diff", "--check"], 128, "", (0, [])), (["python", "scripts/check_sdd.py"], 1, "", (0, []))):
            for shown in (text, text.replace("\n", "\r\n")):
                with self.subTest(argv=argv, text=shown[:20]): self.assertEqual(tuple(ladder.failed_checks(argv, code, shown).values()), expected)
        self.assertEqual(ladder.failed_checks(unit, 0, out + "OK (skipped=1)")["failures"], 0)  # printed by a test
        self.assertEqual(ladder.failed_checks(unit, 1, out + "FAILED (failures=1)"), {"failures": 1, "failed_tests": []})
        for name in ("password=short", "sk-abcdefghijklmnop", "a" * 4000):  # kept as a fingerprint, so a repeat is still seen
            text = f"FAILED tests/x.py::test_a[{name}] - boom\n== 1 failed in 0.1s =="; found = [ladder.failed_checks(pyt, 1, text)["failed_tests"] for _ in range(2)]
            self.assertEqual(found[0], found[1]); self.assertRegex(found[0][0], r"^1 tests [0-9a-f]{16}$")

    def test_a_printed_failure_of_a_passing_test_is_not_the_models_fault(self):
        printed = SKIPPED + " def test_p(self):\n  class I(unittest.TestCase):\n   def runTest(self): self.fail()\n  import sys; unittest.TextTestRunner(stream=sys.stdout).run(I())\n"
        state, result, _ = self.go(self.routed(), codex=[printed]); self.assertEqual((state, result["reason"], len(self.log)), ("FAILED", "validation_tests_skipped", 1))

    def test_a_task_without_steps_keeps_its_check_records(self):
        _, result, _ = self.go(self.body(("codex",), max_attempts=1), codex=[failing("a")]); self.assertFalse({"failures", "failed_tests"} & set(result["validation"][0]))

    def test_a_failure_found_by_validate_counts_for_the_next_run(self):
        state, result, task = self.go(self.routed(), codex=[SKIPPED, GOOD]); tree = Path(self.store.get(task)["worktree"])
        (tree / "tests/test_new.py").write_text(failing("a"), encoding="utf-8"); runner = Orchestrator(self.store, self.ais)
        self.assertEqual(runner.verify(task)["result"]["ladder_due"], {"kind": "tests", "names": ["test_new.N.test_a"]})
        self.store.ready(task); state, result = self.again(task)
        self.assertEqual((state, self.steps()[-1], result["climbs"]), ("REVIEW_REQUIRED", ("codex", "sol-1", "high"), 1))
        state, result, task = self.go(self.routed(), codex=[SKIPPED]); tree = Path(self.store.get(task)["worktree"])
        (tree / "tests/test_new.py").write_text(failing("a"), encoding="utf-8"); runner.verify(task)
        (tree / "tests/test_new.py").write_text(GOOD, encoding="utf-8"); result = runner.verify(task)["result"]
        self.assertEqual((result["ladder_due"], result["last_failure"]["names"]), (None, ["test_new.N.test_a"]))

    # -- AC-06: questions

    def test_validate_says_how_many_tests_it_left_out(self):
        """VERIFY-LITE-001 AC-06."""
        _, _, task = self.go(self.routed(), codex=[GOOD])
        checks = [{"argv": ["python"], "acs": ["AC1"], "exit_code": 0, "planner": {
            "actual_status": "passed", "effective_tier": "V1", "deferred": {"tests": 2, "modules": ["tests.test_rd"]}, "deferred_modules": ["tests.test_rd"]}}]
        with patch.object(Orchestrator, "validate", return_value=checks), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["--state-dir", ".local_runtime/harness-managed", "validate", "--task", task, "--stage", "in_progress"], workspace=self.root), 0)
        self.assertEqual(json.loads(out.getvalue())["not_run"], {"tests": 2, "next": "validate --stage checkpoint"})

    def ask(self, *more, chain=None, **execution):
        body = self.body(chain, author_report=True, **execution) if chain else self.routed(author_report=True, **execution)
        state, result, task = self.go(body, codex=[asks(write=failing("a")), *more]); self.assertEqual((state, result["reason"]), ("BLOCKED", "author_question"))
        self.assertNotIn("validation", result); return task

    def reply(self, task, text="The first.", choice="answer"):
        item, = (item for item in inbox.pending(self.store) if item["task"] == task)
        return inbox.respond(self.store, Experiments(self.store), task=task, choice=choice, token=item["token"], by="person", text=text)

    def test_a_question_waits_for_an_answer_that_every_later_run_sees(self):
        task = self.ask(failing("b"), GOOD, max_attempts=1); item, = inbox.pending(self.store)
        self.assertEqual((item["question"], sorted(item["answers"]), item["reason"]), ("Which one?", ["answer", "cancel"], "author_question"))
        self.assertEqual([entry["reason"] for entry in inbox.waiting(self.store)], ["author_question"]); runner = Orchestrator(self.store, self.ais)
        head = git(self.root, "rev-parse", "HEAD").strip()
        for refused in (lambda: self.store.ready(task), lambda: self.store.ready(task, recover=True), lambda: runner.verify(task), lambda: runner.verify(task, base_sha=head),
                        lambda: self.store.control(task, "pause"), lambda: self.store.configure(task, priority="high")):
            with self.assertRaisesRegex(HarnessError, "author_question"): refused()
        self.reply(task); row = self.store.get(task)
        self.assertEqual((row["state"], row["result"]["extra_attempts"], row["task"]["execution"]["max_attempts"]), ("READY", 1, 1))
        state, result = self.again(task)
        self.assertEqual((state, result["reason"], self.steps()), ("FAILED", "validation_failed", [("codex", "sol-1", "medium")] * 2))
        self.assertIn('"answer": "The first."', self.log[1][4].context)
        with self.assertRaisesRegex(HarnessError, "execution_budget_exhausted"): self.store.ready(task); self.store.claim(task)

    def test_the_extra_attempt_counts_everywhere(self):
        task = self.ask(failing("b"), GOOD, max_attempts=2); self.reply(task); self.assertEqual(self.again(task)[0], "REVIEW_REQUIRED")
        task = self.ask(ExecutionResult("error", "timeout"), max_attempts=2); self.reply(task); self.again(task)
        self.assertIn("retry", next(item for item in inbox.pending(self.store) if item["task"] == task)["answers"])
        clock = [datetime(2026, 12, 29, 12, 0).timestamp()]; self.table(STEPS[:1])
        with patch.object(quota_wait, "now", lambda: clock[0]):
            task = self.ask(LIMIT, GOOD, max_attempts=2, wait_for_quota=True); self.reply(task); self.assertEqual(self.again(task)[1]["quota_wait"]["status"], "waiting")
            clock[0] += 6 * 3600; Orchestrator(self.store, self.ais).worker(once=True)
        self.assertEqual(self.store.get(task)["state"], "REVIEW_REQUIRED")

    def test_a_person_may_choose_another_ai_after_the_answer(self):
        body = self.body(author_report=True); del body["execution"]["providers"]; asked = Scripted("mock", self.log, [asks(), GOOD])
        body["execution"]["preferred_provider"] = "mock"; _, _, task = self.go(body, codex=[GOOD], mock=asked); self.reply(task)
        self.store.configure(task, provider="codex"); self.again(task); self.assertEqual([step[0] for step in self.steps()], ["mock", "codex"])

    def test_a_question_leaves_room_for_its_answer(self):
        real = self.store.update
        def update(task, lease, state, **options):
            if state == "PLANNING" and options.get("worktree"): options["result"]["padding"] = "가" * 38_000
            return real(task, lease, state, **options)
        with patch.object(self.store, "update", update): state, result, _ = self.go(self.routed(author_report=True), codex=[asks()])
        self.assertEqual((state, result["reason"], result.get("author_question")), ("BLOCKED", "result_unrecordable", None))

    def test_an_answer_reaches_retries_and_fixes(self):
        task = self.ask(failing("b"), GOOD); self.reply(task); state, _ = self.again(task)
        self.assertEqual((state, self.steps()[-1]), ("REVIEW_REQUIRED", ("codex", "sol-1", "high")))
        for entry in self.log[1:]: self.assertIn("The first.", entry[4].context)

    def test_a_task_without_steps_goes_on_with_the_ai_that_asked(self):
        body = self.body(("claude", "codex"), author_report=True)
        _, _, task = self.go(body, claude=[LIMIT], codex=[asks(), GOOD]); self.reply(task); state, _ = self.again(task)
        self.assertEqual((state, [step[0] for step in self.steps()]), ("REVIEW_REQUIRED", ["claude", "codex", "codex"]))

    def test_an_answer_changes_everything_or_nothing(self):
        task = self.ask(); before = self.store.get(task); path = Path(before["worktree"]) / "tests/test_new.py"; kept = path.read_text(encoding="utf-8")
        for text, reason in ((None, "answer_text_required"), (" ", "answer_text_required"), ("a" * 2001, "answer_too_long"), ("password=hunter2secret", "answer_looks_sensitive"),
                             ("mail someone@example.invalid", "answer_looks_sensitive"), ("\ud800", "answer_not_text")):
            with self.subTest(text=str(text)[:9].encode("ascii", "replace")), self.assertRaisesRegex(HarnessError, reason): self.reply(task, text)
        with self.assertRaisesRegex(HarnessError, "answer_text_not_expected"): self.reply(task, "x", "cancel")
        path.write_text(GOOD, encoding="utf-8")
        with self.assertRaisesRegex(HarnessError, "question_workspace_changed"): self.reply(task)
        path.write_text(kept, encoding="utf-8"); real = self.store._decide
        def decide(*args): real(*args); path.write_text(GOOD, encoding="utf-8")  # changed after the answer was taken up
        with patch.object(self.store, "_decide", decide), self.assertRaisesRegex(HarnessError, "question_workspace_changed"): self.reply(task)
        self.assertEqual(self.store.get(task)["state"], "BLOCKED"); path.write_text(kept, encoding="utf-8")
        with self.store.tx() as c: c.execute("UPDATE managed_tasks SET elapsed=9999 WHERE id=?", (task,))
        self.assertEqual(inbox.pending(self.store)[0]["unavailable"], {"answer": "execution_budget_exhausted"})
        with self.assertRaisesRegex(HarnessError, "execution_budget_exhausted"): self.store.answer_question(task, "x", by="person")
        after = self.store.get(task); self.assertEqual((after["state"], after["result"]), (before["state"], before["result"]))
        self.reply(task, None, "cancel"); self.assertEqual((self.store.get(task)["state"], inbox.pending(self.store)), ("CANCELLED", []))

    def test_a_third_question_cannot_be_answered(self):
        task = self.ask(asks("Second?"), asks("Third?"), chain=("codex",))
        for _ in range(2): self.reply(task); self.again(task)
        item, = inbox.pending(self.store); self.assertEqual((list(item["answers"]), item["unavailable"], len(item["answered_questions"])), (["cancel"], {"answer": "question_limit_reached"}, 2))
        with self.assertRaisesRegex(HarnessError, "question_limit_reached"): self.store.answer_question(task, "x", by="person")

    def test_a_pause_at_the_same_moment_does_not_lose_the_question(self):
        body = self.routed(author_report=True); real = self.store.update
        def update(task, lease, state, **options):
            if (options.get("result") or {}).get("author_question"): self.store.control(task, "pause")
            return real(task, lease, state, **options)
        with patch.object(self.store, "update", update): state, _, task = self.go(body, codex=[asks(), GOOD])
        self.assertEqual((state, inbox.pending(self.store)[0]["question"]), ("PAUSED", "Which one?"))
        self.reply(task); self.assertEqual(self.again(task)[0], "REVIEW_REQUIRED")

    def pausing(self, name, *runs, reviews=(), on="author"):
        """A scripted AI that is asked to pause while it still runs, so the run itself ends well."""
        ai = Scripted(name, self.log, runs, reviews); real, store = ai.execute, self.store
        def execute(request, stop):
            result = real(request, stop)
            if ("review" if request.review else "author") == on and not store.get(self.task_now)["control"]: store.control(self.task_now, "pause")
            ai.execute = real; return result
        ai.execute = execute; return ai

    def test_a_pause_while_the_ai_runs_keeps_its_question(self):
        body = self.routed(author_report=True); self.task_now = body["task_id"]
        state, result, task = self.go(body, codex=self.pausing("codex", asks(), GOOD))
        self.assertEqual((state, result["author_question"]["text"], result["author_report"]["status"]), ("PAUSED", "Which one?", "received"))
        with self.assertRaisesRegex(HarnessError, "author_question"): self.store.ready(task)
        self.reply(task); self.assertEqual(self.again(task)[0], "REVIEW_REQUIRED")

    def test_a_pause_does_not_undo_the_step_a_search_reached(self):
        body = self.routed(); self.task_now = body["task_id"]
        state, result, task = self.go(body, codex=[LIMIT], claude=self.pausing("claude", GOOD, GOOD))
        self.assertEqual((state, result["ladder_index"], [(m["from"], m["to"], m["cause"]) for m in result["ladder_history"]], result["session_id"]), ("PAUSED", 2, [(0, 2, "quota")], "claude-session"))
        self.store.ready(task); state, result = self.again(task)
        self.assertEqual((state, [step[0] for step in self.steps()], len(result["ladder_history"])), ("REVIEW_REQUIRED", ["codex", "claude", "claude"], 1))

    def pause_when(self, found):
        """Ask for a pause just before the first stored change that `found` picks."""
        real, done = self.store.update, []
        def update(task, lease, state, **options):
            if not done and found(state, options.get("result") or {}): done.append(1); self.store.control(task, "pause")
            return real(task, lease, state, **options)
        return patch.object(self.store, "update", update)

    def test_a_pause_at_any_store_loses_no_decision(self):
        with self.pause_when(lambda state, result: state == "RUNNING" and "ladder_index" in result): state, result, _ = self.go(self.routed(), codex=[LIMIT], claude=[GOOD])
        self.assertEqual((state, result["ladder_index"], len(result["ladder_history"])), ("PAUSED", 2, 1))
        self.log.clear()
        with self.pause_when(lambda state, result: state == "RETRYING"): state, result, task = self.go(self.routed(), codex=[failing("a"), GOOD])
        self.assertEqual((state, result["ladder_due"]), ("PAUSED", {"kind": "tests", "names": ["test_new.N.test_a"]}))
        self.store.ready(task); state, result = self.again(task)
        self.assertEqual((state, self.steps()[-1], result["climbs"], result["ladder_due"]), ("REVIEW_REQUIRED", ("codex", "sol-1", "high"), 1, None))
        self.log.clear()
        with self.pause_when(lambda state, result: (result.get("auto_review") or {}).get("status") == "changes_requested"):
            state, result, task = self.go(self.routed(assurance="standard"), codex=[GOOD, GOOD + "# 2\n"], reviews=[CHANGES, PASS])
        self.assertEqual((state, result["ladder_due"]["kind"], result["auto_review"]["status"], result["validation_passed"]), ("PAUSED", "review", "changes_requested", False))
        self.store.ready(task); state, result = self.again(task)
        self.assertEqual((state, self.steps()[-1], result["climbs"], result["auto_review"]["status"], result["auto_review"]["fixes"]), ("REVIEW_REQUIRED", ("codex", "sol-1", "high"), 1, "passed", 1))

    def test_a_pause_after_the_checks_or_the_review_keeps_what_they_found(self):
        real = Orchestrator.validate
        def validate(runner, task, *args, **options):
            checks = real(runner, task, *args, **options); self.store.control(task["task_id"], "pause"); return checks
        with patch.object(Orchestrator, "validate", validate): state, result, task = self.go(self.routed(), codex=[failing("a")])
        self.assertEqual((state, result["ladder_due"], result["validation_passed"]), ("PAUSED", {"kind": "tests", "names": ["test_new.N.test_a"]}, False))
        state, _, task = self.go(self.routed(), codex=[SKIPPED]); (Path(self.store.get(task)["worktree"]) / "tests/test_new.py").write_text(failing("b"), encoding="utf-8")
        with patch.object(Orchestrator, "validate", validate): row = Orchestrator(self.store, self.ais).verify(task)
        self.assertEqual((row["state"], row["result"]["ladder_due"]["names"]), ("PAUSED", ["test_new.N.test_b"]))
        with patch.object(Orchestrator, "validate", validate): state, result, _ = self.go(self.routed(), codex=[GOOD])
        self.assertEqual((state, result.get("ladder_due")), ("PAUSED", None))
        body = self.routed(assurance="standard"); self.task_now = body["task_id"]
        state, result, _ = self.go(body, codex=[GOOD], antigravity=self.pausing("antigravity", reviews=[CHANGES], on="review"))
        self.assertEqual((state, result["ladder_due"]["kind"], result["auto_review"]["status"]), ("PAUSED", "review", "changes_requested"))

    def test_a_reviewer_withdrawn_during_the_preparation_does_not_run(self):
        reviewer = Scripted("antigravity", self.log, (), [PASS]); body = self.routed(assurance="standard"); self.store.create(body)
        def preflight(cwd, stop): self.support(off=("carbon-1",)); return None, ""
        reviewer.preflight = preflight; _, result, _ = self.go(body, codex=[GOOD], antigravity=reviewer)
        self.assertEqual((result["auto_review"]["status"], result["auto_review"]["reason"], len(self.log)), ("stopped", "routing_dispatch_blocked:withdrawn", 1))

    def test_unread_names_and_file_spellings(self):
        self.assertEqual((ladder.storable([], 0), len(ladder.storable(["a"], 0))), ([], 1))
        with patch("os.path.normcase", ntpath.normcase): found = [ladder.review_failure([{"file": name}]) for name in ("src/Foo.py", "src\\foo.py", "./src/foo.py")]
        self.assertEqual(found, [{"kind": "review", "names": ["src/foo.py"]}] * 3)

    def test_the_command_takes_the_text(self):
        task = self.ask(); item, = inbox.pending(self.store); base = ["--state-dir", ".local_runtime/harness-managed", "inbox", "--task", task, "--token", item["token"], "--by", "person"]
        with redirect_stdout(io.StringIO()): codes = [main([*base, "--answer", "answer"], workspace=self.root), main([*base, "--answer", "answer", "--text", "The second."], workspace=self.root)]
        self.assertEqual((codes, self.store.get(task)["result"]["answered_questions"][0]["answer"]), ([2, 0], "The second."))

    # -- AC-08, AC-09: the report

    def test_the_report_suggests_with_its_tasks_and_changes_nothing(self):
        table = (self.root / "baton-routing.md").read_bytes()
        easy = [self.go(self.routed(), codex=[GOOD])[2] for _ in range(4)]; found = ladder.report(self.store)["roles"]["implement-local"]
        self.assertIsNone(found["suggestion"]); easy.append(self.go(self.routed(), codex=[GOOD])[2])
        found = ladder.report(self.store)["roles"]["implement-local"]
        self.assertEqual((found["suggestion"]["change"], found["suggestion"]["tasks"], found["suggestion"]["to"]), ("start_lower", easy[::-1], None))
        self.assertEqual((found["runs"][0]["first_try"], found["runs"][0]["start"], found["runs"][0]["tokens"]), (True, "codex sol-1 medium", "unknown"))
        hard = [self.go(self.routed(), codex=[failing("a"), GOOD])[2] for _ in range(3)]
        output = io.StringIO()
        with redirect_stdout(output): main(["--state-dir", ".local_runtime/harness-managed", "routing", "report"], workspace=self.root)
        found = json.loads(output.getvalue())["roles"]["implement-local"]
        self.assertEqual((found["suggestion"]["change"], found["suggestion"]["tasks"], found["suggestion"]["to"]), ("start_higher", hard[::-1], "codex sol-1 high"))
        self.assertEqual((found["runs"][0]["first_try"], found["runs"][0]["end"], found["runs"][0]["moves"][0]["cause"]), (False, "codex sol-1 high", "tests"))
        self.assertEqual((self.root / "baton-routing.md").read_bytes(), table)

    def test_only_the_roles_latest_runs_count(self):
        def suggestion(): return ladder.report(self.store)["roles"]["implement-local"]["suggestion"]
        for _ in range(4): self.go(self.routed(), codex=[GOOD])
        self.table(STEPS[1:]); self.go(self.routed(), codex=[GOOD]); self.table(STEPS); self.go(self.routed(), codex=[GOOD]); self.assertIsNone(suggestion())
        for _ in range(4): self.go(self.routed(), codex=[GOOD])
        self.assertEqual(suggestion()["change"], "start_lower")

    def test_a_pass_after_a_question_or_a_failure_is_no_first_try(self):
        task = self.ask(GOOD); self.reply(task); self.again(task); self.assertFalse(ladder.report(self.store)["roles"]["implement-local"]["runs"][0]["first_try"])
        _, _, task = self.go(self.routed(), codex=[SKIPPED]); (Path(self.store.get(task)["worktree"]) / "tests/test_new.py").write_text(GOOD, encoding="utf-8")
        Orchestrator(self.store, self.ais).verify(task); self.assertFalse(ladder.report(self.store)["roles"]["implement-local"]["runs"][0]["first_try"])


for _name in [name for name in dir(chain_tests.ProviderChainTests) if name.startswith("test_")]:
    setattr(LadderTests, _name, None)

if __name__ == "__main__":
    unittest.main()
