"""PARALLEL-001 AC-01 to AC-03 and AC-06 to AC-13: groups of Tasks. Fake providers in one process; no model is called."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

from baton import group, group_run, inbox, notify, parallel, quota_wait
from baton.autocommit import scan_content
from baton.contracts import HarnessError
from baton.execution import ExecutionResult
from baton.isolation import git, prepare_worktree
from baton.managed_cli import main
from baton.orchestrator import Orchestrator
from tests import test_ladder
from tests.test_auto_review import CHANGES, PASS

CHECK = ["python", "-m", "unittest", "discover", "-s", "tests"]
STEPS_ONE = ("codex sol medium normal",)
LIMIT = ExecutionResult("error", "quota")


def check(name, *acs): return {"argv": ["python", "-m", "unittest", f"tests.test_{name}"], "acs": list(acs)}


def item(name, *acs, after=(), **changes):
    return {"name": name, "objective": f"write {name}", "acceptance_criteria": list(acs) or ["AC1"], "role": "implement-local",
            "allowed_paths": [f"src/{name}.py", f"tests/test_{name}.py"], "depends_on": list(after), "validation": [check(name, *(acs or ["AC1"]))], **changes}


class Fake:
    """Writes src/NAME.py and a test for it when it is an author; answers from a list as the reviewer or the lead."""
    def __init__(self, name, log): self.name, self.log, self.writes, self.reviews, self.before = name, log, {}, [], None

    def preflight(self, cwd, stop): return None, ""

    def execute(self, request, stop):
        role = "lead" if request.objective.startswith("Split this goal") else "review" if request.review else "author"
        self.log.append((self.name, role, request))
        if self.before: self.before(role, request)
        if role != "author":
            answer = self.reviews.pop(0) if self.reviews else PASS
            return answer if isinstance(answer, ExecutionResult) else ExecutionResult(summary=answer)
        name = request.objective.split()[1]; files = self.writes.get(name)
        if isinstance(files, list): files = files.pop(0)
        if isinstance(files, ExecutionResult): return files
        for path, text in (files or good(name)).items(): (Path(request.cwd) / path).write_text(text, encoding="utf-8")
        return ExecutionResult(summary="done", session_id="s")


def good(name, more="", value=1):
    return {f"src/{name}.py": f"value = {value}\n", f"tests/test_{name}.py": f"import unittest\nfrom {name} import value\n{more}\nclass T(unittest.TestCase):\n def test_{name}(self): self.assertEqual(value, {value})\n"}


class GroupTests(test_ladder.LadderTests):
    """Reuses the fixture with the routing table only; its own tests are removed below."""
    def setUp(self):
        super().setUp()
        (self.root / "src").mkdir(); (self.root / "src/base.py").write_text("value = 0\n", encoding="utf-8")
        git(self.root, "add", "src"); git(self.root, "commit", "-m", "src"); self.head = git(self.root, "rev-parse", "HEAD").strip()
        self.ais = {name: Fake(name, self.log) for name in ("codex", "claude", "antigravity")}
        self.runner = Orchestrator(self.store, self.ais)

    def request(self, *tasks, **changes):
        body = {"group_id": "G", "objective": "make both", "acceptance_criteria": ["AC1"], "scope": {"allowed_paths": ["src", "tests"], "forbidden_paths": ["docs"]},
                "validation": [{"argv": CHECK, "acs": ["AC1"]}], "routing": {"approved": test_ladder.APPROVED}, "assurance": "fast",
                "limits": {"timeout_seconds": 60, "total_timeout_seconds": 600}, **changes}
        return {**body, **({"tasks": list(tasks)} if tasks else {})}

    def create(self, *tasks, **changes): return group.create(self.store, self.request(*tasks, **changes))

    def show(self): return group.describe(self.store, "G")

    def say(self, choice, token=None): return group.answer(self.store, "G", choice, token or self.show()["token"], "김하나")

    def started(self, *tasks, **changes): self.create(*tasks, **changes); return self.say("accept_plan")

    def work(self, times=1):
        for _ in range(times): self.runner.worker(once=True)
        return self.show()

    def states(self): return {line["task"].removeprefix("G-"): line["state"] for line in self.show()["tasks"]}

    def tip(self): return git(self.root, "rev-parse", "codex/group-G").strip()

    def files(self, commit="codex/group-G"): return set(git(self.root, "ls-tree", "-r", "--name-only", commit).split())

    def roles(self): return [(name, role) for name, role, _ in self.log]

    def tell(self, task, choice): return inbox.answer(self.store, task, choice, self.pending(task)["token"], "김하나")

    def pending(self, task): return next(entry for entry in inbox.pending(self.store) if entry["task"] == task)

    def refused(self, code, *tasks, **changes):
        with self.assertRaises(HarnessError) as caught: self.create(*tasks, **changes)
        self.assertEqual(str(caught.exception).split(":")[0], code); self.assertEqual(group.names(self.store), []); return caught.exception

    # -- AC-02, AC-03: the plan

    def test_a_list_is_checked_before_anyone_sees_it(self):
        a, b = item("a"), item("b")
        cases = [("plan_task_count", [a]), ("plan_task_count", [item(f"t{n}") for n in range(9)]), ("plan_not_a_list", ["a", "b"]),
                 ("plan_field_not_allowed", [a, {**b, "execution": {"providers": []}}]), ("plan_field_not_allowed", [a, {**b, "max_attempts": 5}]),
                 ("plan_field_not_allowed", [a, {**b, "validation": [{**check("b", "AC1"), "official": True}]}]), ("plan_not_a_list", [a, {**b, "allowed_paths": ["src/b\0.py"]}]),
                 ("plan_not_a_list", [a, {**b, "objective": "\ud800"}]), ("plan_field_not_allowed", [a, {**b, "\ud800": 1}]),
                 ("plan_field_missing", [a, {key: value for key, value in b.items() if key != "role"}]), ("plan_name_repeated", [a, item("A")]),
                 ("plan_role_not_allowed", [a, {**b, "role": "review-final"}]), ("plan_role_not_allowed", [a, {**b, "role": "split"}]),
                 ("plan_unknown_dependency", [a, item("b", after=["c"])]), ("plan_cycle", [item("a", after=["b"]), item("b", after=["a"])]),
                 ("plan_path_outside_group", [a, {**b, "allowed_paths": ["other/b.py"]}]), ("invalid_path", [a, {**b, "allowed_paths": ["../b.py"]}]),
                 ("conflicting_scope", [a, {**b, "allowed_paths": ["docs/x.md"]}]), ("plan_paths_overlap", [a, {**b, "allowed_paths": ["src"]}]),
                 ("plan_test_required", [a, {**b, "validation": [{"argv": ["git", "diff", "--check"], "acs": ["AC1"]}]}]),
                 ("validation_command_not_allowed", [a, {**b, "validation": [{"argv": ["rm", "x"], "acs": ["AC1"]}]}]),
                 ("context_outside_scope", [a, {**b, "context_files": ["src/base.py"]}])]
        for code, tasks in cases:
            with self.subTest(code=code): self.refused(code, *tasks)
        self.assertEqual(self.refused("plan_field_not_allowed", a, {**b, "model": "x"}).where, "b: model")
        (self.root / "src/base.py").write_text("x = 1\n" * 5000, encoding="utf-8"); git(self.root, "commit", "-am", "large")
        self.refused("context_too_large", a, item("b", allowed_paths=["src/base.py", "tests/test_b.py"], context_files=["src/base.py"]))
        self.refused("plan_criterion_without_task", a, b, acceptance_criteria=["AC1", "AC2"], validation=[{"argv": CHECK, "acs": ["AC1", "AC2"]}])
        self.refused("group_test_required", a, b, validation=[{"argv": ["git", "diff", "--check"], "acs": ["AC1"]}])
        for changes in ({"limits": {"max_runs": 1}}, {"limits": {"runs": 9}}, {"assurance": "none"}, {"routing": {"author": "implement-local"}}, {"model": "x"}):
            with self.subTest(changes=changes), self.assertRaises(HarnessError): self.create(a, b, **changes)
        for changes in ({"objective": "\ud800"}, {"validation": [{"argv": CHECK, "acs": ["AC1"], "official": True}]}):
            with self.subTest(changes=changes): self.assertRaises(HarnessError, self.create, a, b, **changes)
        # Paths that overlap are fine once one Task waits for the other, also through a third one.
        self.assertEqual(self.create(a, item("b", after=["a"]), item("c", after=["b"], allowed_paths=["src"]))["status"], "planned")

    def test_only_a_group_can_put_a_task_into_a_group(self):
        body = self.routed(group="G")
        with self.assertRaisesRegex(HarnessError, "group_is_read_only"): self.store.create(body)
        with patch("baton.orchestrator.baton_development_root", return_value=True), self.assertRaisesRegex(HarnessError, "group_not_for_baton"): self.create(item("a"), item("b"))

    def test_the_shown_plan_is_registered_whole_or_not_at_all(self):
        self.create(item("a"), item("b", after=["a"]))
        shown = self.show()
        self.assertEqual((shown["reason"], sorted(shown["answers"])), ("group_plan_ready", ["accept_plan", "cancel"]))
        line = shown["plan"][1]
        self.assertEqual((line["task"], line["depends_on"], line["allowed_paths"], line["checks"]), ("G-b", ["G-a"], ["src/b.py", "tests/test_b.py"], [check("b")["argv"]]))
        self.assertEqual(line["ai"][0], "codex sol-1 medium")
        self.assertEqual(self.store.tasks(), []); self.assertIsNone(group.branch_sha(self.root, "G"))
        group.propose(self.store, "G", [item("a"), item("c")])
        with self.assertRaisesRegex(HarnessError, "state_changed_since_shown"): self.say("accept_plan", shown["token"])
        # Someone registers a Task of that name after the plan was shown.
        token = self.show()["token"]; body = self.routed(); body["task_id"] = "G-c"; self.store.create(body)
        with self.assertRaisesRegex(HarnessError, "task_id_conflict"): self.say("accept_plan", token)
        self.assertEqual([task["id"] for task in self.store.tasks()], ["G-c"]); self.assertIsNone(group.branch_sha(self.root, "G"))
        self.assertEqual(self.show()["status"], "planned")
        # A failure while the second Task is written leaves the first one out as well.
        group.propose(self.store, "G", [item("d"), item("e")]); real = self.store.event
        def breaks(c, task, *rest):
            if task == "G-e": raise OSError("disk")
            return real(c, task, *rest)
        with patch.object(self.store, "event", breaks), self.assertRaises(OSError): self.say("accept_plan")
        self.assertEqual([task["id"] for task in self.store.tasks()], ["G-c"]); self.assertIsNone(group.branch_sha(self.root, "G"))

    def test_an_approved_plan_starts_from_the_present_commit(self):
        self.create(item("a"), item("b"))
        (self.root / "src/base.py").write_text("value = 5\n", encoding="utf-8"); git(self.root, "commit", "-am", "later")
        head = git(self.root, "rev-parse", "HEAD").strip()
        self.say("accept_plan")
        self.assertEqual((self.tip(), group.get(self.store, "G")["result"]["base"]), (head, head))
        task = self.store.get("G-a")["task"]
        self.assertEqual((task["execution"]["group"], task["scope"]["forbidden_paths"], task["execution"]["assurance"]), ("G", ["docs"], "fast"))
        self.assertEqual(group.get(self.store, "G")["result"]["cap"], 10)

    def test_a_branch_of_that_name_is_left_alone(self):
        git(self.root, "branch", "codex/group-g"); self.create(item("a"), item("b"))
        with self.assertRaisesRegex(HarnessError, "group_branch_exists"): self.say("accept_plan")
        self.assertEqual(self.store.tasks(), [])

    def test_the_command_shows_and_answers(self):
        path = self.temp / "g.json"; path.write_text(json.dumps(self.request(item("a"), item("b"))), encoding="utf-8")
        def run(*argv):
            with redirect_stdout(io.StringIO()) as out: code = main([*argv], workspace=self.root)
            return code, json.loads(out.getvalue())
        self.assertEqual(run("group", "create", "--request", str(path))[1]["reason"], "group_plan_ready")
        code, shown = run("inbox"); self.assertEqual((code, len(shown["groups"]), shown["pending"]), (0, 1, []))
        code, done = run("inbox", "--group", "G", "--answer", "accept_plan", "--token", shown["groups"][0]["token"], "--by", "김하나")
        self.assertEqual((code, done["branch"]), (0, "codex/group-G"))
        self.assertEqual(len(run("group", "show", "--group", "G")[1]["tasks"]), 2)
        self.assertEqual(run("group", "pause", "--group", "G")[1]["paused"], True); self.assertEqual(run("group", "resume", "--group", "G")[1]["paused"], False)
        path.write_text(json.dumps(self.request(item("a"), {**item("b"), "model": "x"}, group_id="H")), encoding="utf-8")
        code, refused = run("group", "create", "--request", str(path)); self.assertEqual((code, refused["error"], refused["where"]), (2, "plan_field_not_allowed", "b: model"))
        self.assertEqual(run("group", "cancel", "--group", "G")[1]["status"], "cancelled"); self.assertEqual(len(run("group", "list")[1]), 1)

    # -- AC-07 to AC-09: putting together

    def test_finished_tasks_come_together_and_one_answer_completes_them(self):
        (self.root / "src/base.py").write_text("value = 9\n", encoding="utf-8"); (self.root / "notes.txt").write_text("mine", encoding="utf-8"); git(self.root, "add", "notes.txt")
        self.started(item("a"), item("b"), item("c", after=["a"], allowed_paths=["src/c.py", "tests/test_c.py", "src/a.py"]))
        self.ais["codex"].writes["c"] = {**good("c"), "src/a.py": "value = 1  # seen\n"}
        self.work(); self.assertEqual(self.states(), {"a": "COLLECTED", "b": "COLLECTED", "c": "READY"})
        shown = self.work()
        self.assertEqual((shown["reason"], shown["final"]["status"], shown["final"]["checks_status"], shown["changed_file_count"]), ("group_review_required", "passed", "passed", 6))
        self.assertEqual(shown["changed_tests"], ["tests/test_a.py", "tests/test_b.py", "tests/test_c.py"])
        self.assertEqual(len(git(self.root, "rev-list", f"{self.head}..codex/group-G").split()), 3)
        self.assertEqual(git(self.root, "show", "codex/group-G:src/a.py"), "value = 1  # seen\n")
        prompt = next(request.context for _, _, request in self.log if request.objective == "write c")
        self.assertIn("G-a: src/a.py, tests/test_a.py", prompt); self.assertNotIn("G-b", prompt); self.assertNotIn(str(self.store.directory), prompt)
        # Nothing of the person moved, and no Task is complete by itself.
        self.assertEqual((git(self.root, "rev-parse", "HEAD").strip(), git(self.root, "diff", "--cached", "--name-only").strip(), (self.root / "src/base.py").read_text()), (self.head, "notes.txt", "value = 9\n"))
        self.assertEqual([self.store.get(task)["state"] for task in ("G-a", "G-b", "G-c")], ["REVIEW_REQUIRED"] * 3)
        with self.assertRaisesRegex(HarnessError, "group_task_approved_with_group"): self.store.approve("G-a", "김하나")
        for action in (lambda: self.store.control("G-a", "cancel"), lambda: self.runner.verify("G-a")):
            with self.assertRaisesRegex(HarnessError, "group_task_collected"): action()
        self.assertEqual(inbox.pending(self.store), [])
        body = self.routed(assurance="fast"); body["depends_on"] = ["G-a"]; self.store.create(body)
        self.assertFalse(self.store.startable(body["task_id"]))
        self.assertEqual(self.say("approve")["status"], "completed")
        rows = [self.store.get(task) for task in ("G-a", "G-b", "G-c")]
        self.assertEqual([(row["state"], row["result"]["direct_approval"], row["result"]["branch"]) for row in rows], [("COMPLETED", True, "codex/group-G")] * 3)
        self.assertEqual({row["result"]["commit_sha"] for row in rows}, set(git(self.root, "rev-list", f"{self.head}..codex/group-G").split()))
        self.assertEqual(self.store.unmerged(self.store.get(body["task_id"])), ["G-a"])  # a Task outside waits for the merge
        self.assertEqual(git(self.root, "worktree", "list").count("reviews"), 0)

    def test_a_change_that_breaks_the_others_goes_back_once(self):
        def breaks(value): return {"src/b.py": "value = 1\n", "tests/test_b.py": good("b")["tests/test_b.py"], "src/shared.py": f"value = {value}\n"}
        self.ais["codex"].writes.update({"a": {**good("a"), "tests/test_a.py": "import os, unittest\nclass T(unittest.TestCase):\n def test_a(self):\n  if os.path.exists('src/shared.py'): self.assertIn('2', open('src/shared.py').read())\n"},
                                         "b": [breaks(1), breaks(2)]})
        self.started(item("a"), item("b", allowed_paths=["src/b.py", "tests/test_b.py", "src/shared.py"]))
        self.work(); row = self.store.get("G-b")
        self.assertEqual((self.states()["b"], row["result"]["reason"], row["result"]["base_commit"]), ("READY", "group_checks_failed", self.tip()))
        self.assertTrue((Path(row["worktree"]) / "src/shared.py").is_file()); self.assertFalse((self.store.directory / "worktrees/G-b").exists())
        shown = self.work()
        self.assertIn("test_a", self.log[-1][2].context)  # the failed test of the other Task
        self.assertEqual((shown["reason"], self.store.get("G-b")["attempt"], git(self.root, "show", "codex/group-G:src/shared.py")), ("group_review_required", 2, "value = 2\n"))

    def test_a_second_break_goes_to_a_person_who_can_start_the_task_over(self):
        broken = {**good("b"), "src/shared.py": "1\n"}
        self.ais["codex"].writes.update({"a": {**good("a"), "tests/test_a.py": "import os, unittest\nclass T(unittest.TestCase):\n def test_a(self): self.assertFalse(os.path.exists('src/shared.py'))\n"}})
        for name in ("codex", "claude"): self.ais[name].writes["b"] = broken
        self.started(item("a"), item("b", allowed_paths=["src/b.py", "tests/test_b.py", "src/shared.py"]), limits={"max_attempts": 4, "max_runs": 20})
        self.work(2); tip = self.tip()
        shown = self.pending("G-b"); self.assertEqual((shown["reason"], shown["attempt"], sorted(shown["answers"])), ("group_checks_failed", 2, ["cancel", "restart", "retry"]))
        self.assertEqual(self.show()["reason"], "group_task_stopped"); self.assertEqual(notify.waiting(self.store).keys(), {"task:G-b"})
        self.tell("G-b", "retry"); self.work(); self.assertEqual(self.pending("G-b")["reason"], "group_checks_failed")
        self.ais["codex"].writes["b"] = self.ais["claude"].writes["b"] = good("b"); climbs = self.store.get("G-b")["result"]["climbs"]
        self.tell("G-b", "restart"); row = self.store.get("G-b")
        self.assertEqual((row["state"], row["worktree"], row["attempt"], row["result"]["climbs"], row["result"].get("changed_files")), ("READY", None, 2, climbs, None))
        self.assertEqual(self.work()["reason"], "group_review_required"); self.assertNotIn("src/shared.py", self.files())
        self.assertEqual(git(self.root, "rev-parse", "codex/group-G^").strip(), tip)

    def test_unclear_checks_changed_files_and_secrets_stop_one_task(self):
        self.ais["codex"].writes.update({"a": good("a", more="import pathlib\npathlib.Path('src/left.txt').write_text('x') if pathlib.Path('src/b.py').exists() else None\n"), "b": good("b")})
        self.started(item("a", allowed_paths=["src/a.py", "tests/test_a.py", "src/left.txt"]), item("b"), item("c"))
        self.ais["codex"].writes["c"] = {**good("c"), "src/c.py": "value = 1\napi_key = 'abcdefgh'\n"}
        self.work()
        self.assertEqual(self.states(), {"a": "COLLECTED", "b": "REVIEW_REQUIRED", "c": "REVIEW_REQUIRED"})
        self.assertEqual({entry["task"]: entry["reason"] for entry in inbox.pending(self.store)}, {"G-b": "checks_changed_files", "G-c": "secret_in_commit"})

    def test_edits_after_the_checks_are_not_taken(self):
        self.started(item("a"), item("b")); real = Orchestrator.validate
        def edits(runner, task, tree, stop, **options):
            done = real(runner, task, tree, stop, **options)
            if task["task_id"] == "G-a" and not options: (Path(self.store.get("G-a")["worktree"]) / "src/a.py").write_text("value = 3\n", encoding="utf-8")
            return done
        with patch.object(Orchestrator, "validate", edits): self.work()
        self.assertEqual(self.pending("G-a")["reason"], "changes_since_validation"); self.assertNotIn("src/a.py", self.files())

    def test_a_task_raised_to_strict_is_not_taken_on_its_old_evidence(self):
        self.started(item("a"), item("b"), assurance="standard"); real = Orchestrator.validate
        def raises(runner, task, tree, stop, **options):
            done = real(runner, task, tree, stop, **options)
            if task["task_id"] == "G-b" and not options: self.store.configure("G-b", assurance="strict")
            return done
        with patch.object(Orchestrator, "validate", raises): self.work()
        self.assertEqual((self.states(), self.pending("G-b")["reason"]), ({"a": "COLLECTED", "b": "REVIEW_REQUIRED"}, "clean_check_not_passed"))
        with self.assertRaisesRegex(HarnessError, "group_task_collected"): self.store.configure("G-a", assurance="strict")

    def test_a_pause_or_cancel_during_the_checks_moves_nothing(self):
        self.started(item("a"), item("b")); real = Orchestrator.validate
        for action, state in (("pause", "running"), ("cancel", "cancelled")):
            def stops(runner, task, tree, stop, **options):
                done = real(runner, task, tree, stop, **options)
                if not options: group.control(self.store, "G", action)
                return done
            with self.subTest(action=action), patch.object(Orchestrator, "validate", stops): self.work()
            self.assertEqual((self.tip(), self.show()["status"]), (self.head, state))
            if action == "pause": group.control(self.store, "G", "resume")

    def test_a_crash_around_the_move_is_finished_or_undone(self):
        self.started(item("a"), item("b")); real = group_run._moved
        with patch.object(group_run, "_moved", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.work()
        moving = group.get(self.store, "G")["result"]["moving"]
        self.assertEqual((moving["task"], self.tip()), ("G-a", moving["commit"]))  # the branch moved, the record did not
        with patch.object(group_run, "collect", return_value=False): group_run.advance(self.runner)
        self.assertEqual([entry["commit"] for entry in group.get(self.store, "G")["result"]["collected"]], [moving["commit"]])
        with group.edit(self.store, "G") as (_, row): row["result"]["moving"] = {**moving, "task": "G-b", "commit": "0" * 40, "onto": moving["commit"]}
        with patch.object(group_run, "collect", return_value=False): group_run.advance(self.runner)
        result = group.get(self.store, "G")["result"]; self.assertEqual((result["moving"], len(result["collected"])), (None, 1))
        self.assertEqual(self.work()["reason"], "group_review_required"); self.assertIs(group_run._moved, real)

    def test_an_open_or_moved_branch_waits_for_a_person(self):
        self.started(item("a"), item("b")); git(self.root, "worktree", "add", str(self.temp / "open"), "codex/group-G")
        shown = self.work(); self.assertEqual((shown["reason"], self.tip(), inbox.pending(self.store)), ("group_branch_checked_out", self.head, []))
        git(self.root, "worktree", "remove", str(self.temp / "open"))
        self.assertEqual(self.work()["reason"], "group_review_required")
        git(self.root, "branch", "-f", "codex/group-G", self.head)
        with self.assertRaisesRegex(HarnessError, "group_branch_moved"): self.say("approve")
        self.assertEqual([self.store.get(task)["state"] for task in ("G-a", "G-b")], ["REVIEW_REQUIRED"] * 2)

    def test_a_combined_tree_keeps_deletions_and_refuses_two_changes_of_one_file(self):
        (self.root / "src/old.py").write_text("x = 1\n", encoding="utf-8"); git(self.root, "add", "."); git(self.root, "commit", "-m", "old")
        base = git(self.root, "rev-parse", "HEAD").strip(); (self.root / "src/other.py").write_text("y = 1\n", encoding="utf-8"); git(self.root, "add", "."); git(self.root, "commit", "-m", "other")
        onto = git(self.root, "rev-parse", "HEAD").strip(); tree = self.temp / "work"; git(self.root, "worktree", "add", "--detach", str(tree), base)
        (tree / "src/old.py").unlink(); (tree / "src/old.py").mkdir(); (tree / "src/old.py/in.txt").write_text("in\n", encoding="utf-8")
        from baton.isolation import snapshot
        done = group_run.combined_tree(self.store, tree, base, snapshot(tree), onto)
        self.assertEqual({name for name in self.files(done) if name.startswith("src")}, {"src/base.py", "src/other.py", "src/old.py/in.txt"})
        (tree / "src/other.py").write_text("y = 2\n", encoding="utf-8")
        with self.assertRaisesRegex(HarnessError, "group_merge_conflict"): group_run.combined_tree(self.store, tree, base, snapshot(tree), onto)

    # -- levels

    def test_standard_asks_about_findings_and_reviews_the_whole(self):
        self.ais["claude"].reviews = []; self.ais["antigravity"].reviews = [ExecutionResult(summary="no verdict"), PASS, CHANGES]
        self.started(item("a"), item("b"), assurance="standard"); self.work()
        shown = self.pending("G-a"); self.assertEqual((shown["reason"], sorted(shown["answers"])), ("auto_review_not_passed", ["cancel", "collect", "restart", "review"]))
        self.tell("G-a", "collect"); shown = self.work()
        self.assertEqual((shown["reason"], shown["final"]["review"]["status"], shown["final"]["review"]["reviewer_provider"]), ("group_review_findings", "unresolved", "antigravity"))
        self.assertEqual((shown["final"]["status"], shown["final"]["checks_status"]), ("unresolved", "passed")); self.assertIn("지적이 남은 채로", shown["answers"]["approve"]); self.assertNotIn("retry", shown["answers"])
        self.assertEqual([event["body"]["status"] for event in self.store.events() if event["kind"] == "CHECKED"], ["unresolved"])
        self.assertIn("approve", shown["answers"]); self.assertIn("src/a.py", self.log[-1][2].context); self.assertIn("src/b.py", self.log[-1][2].context)
        self.assertEqual(self.say("approve")["status"], "completed")

    def test_only_a_missing_review_is_repeated_and_never_its_author(self):
        for level in ("standard", "strict"):
            with self.subTest(level=level):
                self.setUp(); self.ais["antigravity"].reviews = [ExecutionResult(summary="no verdict"), PASS, CHANGES]
                self.started(item("a"), item("b"), assurance=level, limits={"max_attempts": 1}); self.work()
                shown = self.pending("G-a"); self.assertIn("review", shown["answers"]); self.assertEqual(shown["unavailable"]["restart"], "execution_budget_exhausted")
                self.tell("G-a", "review"); self.assertEqual(inbox.pending(self.store), [])  # queued, and asked once
                self.work(); self.assertEqual(self.roles().count(("codex", "author")), 2)
                # The repeated review found something: that is an answer, and the same files get no other one.
                shown = self.pending("G-a"); self.assertEqual(shown["auto_review"]["status"], "changes_requested"); self.assertNotIn("review", shown["answers"]); self.assertEqual(self.states()["a"], "REVIEW_REQUIRED")
                self.assertEqual(shown["reason"], "auto_review_not_passed")
        self.setUp(); self.ais["antigravity"].reviews = [ExecutionResult(summary="no verdict"), PASS, PASS, PASS]
        self.started(item("a"), item("b"), assurance="standard"); self.work(); self.tell("G-a", "review"); shown = self.work()
        self.assertEqual((shown["reason"], shown["final"]["status"], self.states()["a"]), ("group_review_required", "passed", "COLLECTED"))

    def test_a_pause_holds_a_repeated_review(self):
        self.ais["antigravity"].reviews = [ExecutionResult(summary="no verdict")]
        self.started(item("a"), item("b"), assurance="standard"); self.work(); self.tell("G-a", "review")
        self.store.control("G-a", "pause"); self.work(); self.assertEqual((self.store.get("G-a")["state"], self.states()["b"]), ("PAUSED", "COLLECTED"))
        self.store.ready("G-a"); self.assertEqual(self.work()["reason"], "group_review_required"); self.assertEqual(self.roles().count(("codex", "author")), 2)
        # The same for a pause of the Task or the whole group while the review runs.
        for stop, go_on in ((lambda: self.store.control("G-a", "pause"), lambda: self.store.ready("G-a")),
                            (lambda: group.control(self.store, "G", "pause"), lambda: group.control(self.store, "G", "resume"))):
            self.setUp(); self.ais["antigravity"].reviews = [ExecutionResult(summary="no verdict")]
            self.started(item("a"), item("b"), assurance="standard"); self.work(); self.tell("G-a", "review")
            def pause(role, request): self.ais["antigravity"].before = None; stop()
            self.ais["antigravity"].before = pause; self.work(); self.assertEqual(self.store.get("G-a")["state"], "PAUSED")
            go_on(); self.assertEqual(self.work()["reason"], "group_review_required"); self.assertEqual(self.roles().count(("codex", "author")), 2)

    def test_strict_needs_an_ai_that_writes_nothing_and_its_pass(self):
        # Each Task has a reviewer, but every AI writes something.
        self.table(STEPS_ONE, f"\nfix-function = {json.dumps(['claude opus high normal'])}")
        two = [entry for entry in test_ladder.APPROVED if not entry.startswith("antigravity")]
        self.refused("group_reviewer_required", item("a"), item("b", role="fix-function"), assurance="strict", routing={"approved": two})
        self.table(test_ladder.STEPS)
        self.ais["antigravity"].reviews = [PASS, PASS, CHANGES]
        self.create(item("a"), item("b"), assurance="strict"); self.assertEqual(self.show()["whole_reviewers"], ["antigravity"]); self.say("accept_plan")
        shown = self.work()
        self.assertEqual(shown["final"]["status"], "unresolved")
        self.assertEqual((shown["reason"], shown["unavailable"]["approve"]), ("group_review_not_passed", "auto_review_not_passed")); self.assertNotIn("approve", shown["answers"])
        self.create(item("d"), item("e"), assurance="strict", group_id="H"); group.answer(self.store, "H", "accept_plan", group.describe(self.store, "H")["token"], "김하나"); self.work()
        shown = group.describe(self.store, "H"); self.assertEqual((shown["reason"], shown["final"]["review"]["reviewer_provider"]), ("group_review_required", "antigravity"))

    def test_standard_without_another_ai_says_that_nobody_reviewed_the_whole(self):
        self.table(STEPS_ONE, f"\nfix-function = {json.dumps(['claude opus high normal'])}")
        self.started(item("a"), item("b", role="fix-function"), assurance="standard", routing={"approved": [entry for entry in test_ladder.APPROVED if not entry.startswith("antigravity")]})
        shown = self.work(); self.assertEqual((shown["reason"], shown["final"]["status"], shown["final"]["review"]["reason"]), ("group_review_missing", "not_reviewed", "no_independent_reviewer"))

    def test_a_whole_that_cannot_be_reviewed(self):
        for level, name in (("standard", "S"), ("strict", "T")):
            with self.subTest(level=level), patch.object(group_run, "MAX_DIFF_BYTES", 10):
                self.setUp(); self.started(item("a"), item("b"), item("c", after=["a", "b"]), assurance=level); shown = self.work(2)
                if level == "strict": self.assertEqual((shown["reason"], sorted(shown["answers"]), self.states()["c"]), ("group_review_too_large", ["cancel"], "READY"))
                else: self.assertEqual((shown["whole_review_impossible"], shown["reason"]), ("review_material_too_large", "group_review_required"))

    def test_a_parallel_worker_finishes_a_group_by_itself(self):
        import threading
        self.started(item("a"), item("b"), item("c", after=["a", "b"]))
        class Run(threading.Thread):  # stands in for the process of one run
            def poll(self): return None if self.is_alive() else 0
        def start(kind, name):
            run = Run(target=Orchestrator(self.store, self.ais, queue_checks=True).run, args=(name,)); run.start(); return run
        parallel.work(self.runner, 2, once=True, poll_seconds=0.1, start=start)
        self.assertEqual((self.show()["reason"], self.states()["c"]), ("group_review_required", "COLLECTED"))

    def test_the_page_shows_a_group_and_takes_its_answer(self):
        import http.client
        import threading
        from baton import dashboard
        self.create(item("a"), item("b")); server = dashboard.create_server(self.store, "김하나")
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start(); self.addCleanup(thread.join, 5); self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        def call(path, body=None):
            c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20); self.addCleanup(c.close)
            c.request("POST" if body else "GET", f"/{server.secret}{path}", json.dumps(body) if body else None, {"Content-Type": "application/json", "Origin": server.origin, "X-Baton-CSRF": server.csrf_token})
            answer = c.getresponse(); return answer.status, json.loads(answer.read())
        shown, = call("/api/state")[1]["groups"]; self.assertEqual((shown["reason"], len(shown["plan"])), ("group_plan_ready", 2))
        answer = {"group": "G", "answer": "accept_plan", "token": shown["token"]}
        self.assertEqual(call("/api/answer", {**answer, "task": "G-a"})[0], 400)
        self.assertEqual(call("/api/answer", answer), (200, {"group": "G", "answer": "accept_plan", "state": "running", "branch": "codex/group-G"}))
        self.assertEqual(call("/api/answer", answer)[0], 409)

    # -- found by the independent review

    def crash_after_the_move(self):
        with patch.object(group_run, "_moved", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.work()

    def die(self, task):
        gone = subprocess.Popen([sys.executable, "-c", ""]); gone.wait()
        with self.store.tx() as c: c.execute("UPDATE managed_tasks SET pid=? WHERE id=?", (gone.pid, task))

    def test_the_folder_of_a_fix_belongs_to_no_other_task(self):
        shared = lambda value: {**good("b"), "src/shared.py": f"value = {value}\n"}
        self.ais["codex"].writes.update({"a": {**good("a"), "tests/test_a.py": "import os, unittest\nclass T(unittest.TestCase):\n def test_a_sees_two(self):\n  if os.path.exists('src/shared.py'): self.assertIn('2', open('src/shared.py').read())\n"},
                                         "b": [{**shared(1), **good("b", more="import sys\nsys.stderr.write('a long line of output\\n' * 250)\n")}, shared(2)], "b-fix": good("f")})
        fix = {**item("f"), "name": "b-fix", "objective": "write b-fix"}
        self.started(item("a"), item("b", allowed_paths=["src/b.py", "tests/test_b.py", "src/shared.py"]), fix); self.work()
        self.assertEqual(self.states(), {"a": "COLLECTED", "b": "READY", "b-fix": "COLLECTED"}); self.assertNotEqual(self.store.get("G-b")["worktree"], self.store.get("G-b-fix")["worktree"])
        self.assertEqual(self.work()["reason"], "group_review_required")
        self.assertIn("test_a_sees_two", self.log[-1][2].context)  # in spite of its own long output

    def test_a_dead_run_is_settled_by_the_worker_or_a_resume(self):
        self.started(item("a"), item("b")); self.store.claim("G-b"); group.control(self.store, "G", "pause"); self.die("G-b")
        group.control(self.store, "G", "resume"); self.assertEqual(self.states()["b"], "READY")
        self.store.claim("G-b"); group.propose(self.store, "G", [item("c"), item("d")]); self.say("accept_plan"); self.die("G-b")
        self.work(2); self.assertEqual((self.store.get("G-b")["state"], self.states()), ("CANCELLED", {"c": "COLLECTED", "d": "COLLECTED"}))

    def test_an_unexpected_error_stops_one_step_and_not_the_worker(self):
        with patch("ast.parse", side_effect=RecursionError):  # a generated file can be nested too deeply for Python itself
            scan_content(b"value = 1\n", "a.py")
            with self.assertRaisesRegex(HarnessError, "secret_in_commit"): scan_content(b"api_key = 'abcdefgh'\n", "a.py")
        self.started(item("a"), item("b")); real = group_run.combined_tree
        def breaks(store, tree, *rest):
            if tree.name == "G-b": raise OSError("locked")
            return real(store, tree, *rest)
        with patch.object(group_run, "combined_tree", breaks): self.work()
        reasons = {entry["task"]: entry["reason"] for entry in inbox.pending(self.store)}
        self.assertEqual(reasons.get("G-b"), "group_step_failed"); self.tell("G-b", "retry"); self.work(); self.assertEqual(self.states()["b"], "COLLECTED")
        self.ais["codex"].reviews = ["[" * 200_000, json.dumps({"tasks": [item("a"), {**item("b"), "allowed_paths": ["src/\0"]}]})]
        self.create(group_id="H"); self.work(); self.assertEqual(group.describe(self.store, "H")["reason"], "plan_not_a_list")

    def test_a_question_during_a_pause_is_still_asked(self):
        question = ExecutionResult(summary="Done.\n```baton-report\n" + json.dumps({"question": "Which?"}) + "\n```")
        self.ais["codex"].writes["a"] = [question, None]; self.started(item("a"), item("b", after=["a"]), item("c"), author_report=True)
        self.ais["codex"].before = lambda role, request: group.control(self.store, "G", "pause") if request.objective == "write a" else None
        self.work(); self.ais["codex"].before = None; group.control(self.store, "G", "resume"); self.work()
        self.assertEqual((self.states(), self.pending("G-a")["reason"]), ({"a": "PAUSED", "b": "READY", "c": "COLLECTED"}, "author_question"))
        inbox.answer(self.store, "G-a", "answer", self.pending("G-a")["token"], "김하나", "This one."); self.assertEqual(self.work(2)["reason"], "group_review_required")

    def test_a_move_that_nobody_noted_comes_before_a_new_plan_or_a_cancel(self):
        self.started(item("a"), item("b"), assurance="standard"); self.crash_after_the_move()
        with self.assertRaisesRegex(HarnessError, "group_task_collected"): self.store.control("G-a", "cancel")
        group.propose(self.store, "G", [item("c")]); self.say("accept_plan")
        self.assertEqual(self.states(), {"a": "COLLECTED", "c": "READY"}); self.assertEqual(self.store.get("G-a")["state"], "REVIEW_REQUIRED")

    def test_a_raised_limit_goes_on_where_the_limit_came(self):
        self.started(item("a"), item("b"), assurance="standard", limits={"max_runs": 4, "max_attempts": 1})
        shown = self.work(); self.assertEqual((shown["reason"], len(self.log), self.store.get("G-b")["result"]["auto_review"]["reason"]), ("group_run_limit", 3, "group_run_limit"))
        self.say("raise_limit"); self.assertEqual(inbox.pending(self.store), []); shown = self.work()
        self.assertEqual((shown["reason"], shown["runs"], len(self.log), self.roles().count(("codex", "author"))), ("group_review_required", 5, 5, 2))

    def test_a_run_refused_by_the_limit_is_no_try(self):
        self.started(item("a"), item("b"), item("c"), limits={"max_runs": 2, "max_attempts": 1})
        with patch.object(self.store, "startable", return_value=True), patch.object(group, "out_of_runs", return_value=False), patch("baton.orchestrator.spend", side_effect=[True, True, False]): self.work()
        with group.edit(self.store, "G") as (_, row): row["result"]["runs"] = 2
        self.assertEqual((self.store.get("G-c")["attempt"], self.show()["reason"]), (1, "group_run_limit"))
        self.say("raise_limit"); self.assertEqual(self.work()["reason"], "group_review_required")

    def test_a_branch_changed_after_the_checks_is_not_offered_for_approval(self):
        self.started(item("a"), item("b")); self.work(); tip = self.tip(); git(self.root, "update-ref", "refs/heads/codex/group-G", self.head)
        shown = self.show(); self.assertEqual((shown["reason"], list(shown["answers"])), ("group_branch_moved", ["cancel"]))
        git(self.root, "update-ref", "refs/heads/codex/group-G", tip); self.assertEqual(self.say("approve")["status"], "completed")

    def test_a_folder_deleted_by_hand_does_not_block_a_restart(self):
        self.started(item("a"), item("b"))
        with patch.object(group_run, "advance", return_value=False): self.work()
        folder = Path(self.store.get("G-a")["worktree"]); shutil.rmtree(folder, onerror=lambda remove, path, _: (Path(path).chmod(0o600), remove(path))); self.work()
        self.tell("G-a", "restart"); self.assertEqual(self.work()["reason"], "group_review_required")

    # -- AC-06, AC-10: limits and stops

    def test_one_stopped_task_stops_only_what_waits_for_it(self):
        self.ais["codex"].writes["a"] = self.ais["claude"].writes["a"] = {"src/a.py": "x = 1\n"}
        self.started(item("a"), item("b"), item("c", after=["a"]), item("d", after=["b"])); self.work(2)
        self.assertEqual(self.states(), {"a": "FAILED", "b": "COLLECTED", "c": "READY", "d": "COLLECTED"})
        self.assertEqual([entry["task"] for entry in inbox.pending(self.store)], ["G-a"])
        self.lead([item("e")]); self.say("replan"); self.work(); self.assertIn("failed_tests", self.log[-1][2].context)
        self.say("discard"); self.tell("G-a", "cancel"); self.tell("G-c", "cancel"); self.work()  # what is left can be approved without them
        self.assertEqual((self.say("approve")["status"], self.store.get("G-b")["state"], self.store.get("G-a")["state"]), ("completed", "COMPLETED", "CANCELLED"))

    def test_a_pause_keeps_what_is_finished_and_a_cancel_ends_the_rest(self):
        self.started(item("a"), item("b"), item("c", after=["b"]))
        def pause(role, request):
            if request.objective == "write b": group.control(self.store, "G", "pause")
        self.ais["codex"].before = pause; self.work(); self.ais["codex"].before = None
        self.assertEqual(self.states(), {"a": "REVIEW_REQUIRED", "b": "PAUSED", "c": "READY"}); self.assertEqual(self.tip(), self.head)
        self.assertEqual((group.pending(self.store), inbox.pending(self.store)), ([], []))
        group.control(self.store, "G", "resume"); self.work()
        self.assertEqual([request.objective for _, _, request in self.log], ["write a", "write b", "write b"])
        self.assertEqual(self.states(), {"a": "COLLECTED", "b": "COLLECTED", "c": "READY"}); tip = self.tip()
        group.control(self.store, "G", "cancel")
        self.assertEqual({self.store.get(task)["state"] for task in ("G-a", "G-b", "G-c")}, {"CANCELLED"}); self.assertEqual(self.tip(), tip)

    def test_only_a_person_raises_the_number_of_runs(self):
        self.started(item("a"), item("b"), item("c"), limits={"max_runs": 3}, assurance="standard")  # one stays for the whole review
        shown = self.work()
        self.assertEqual((shown["reason"], shown["runs"], shown["run_limit"], len(self.log)), ("group_run_limit", 2, 3, 2))
        self.work(); self.assertEqual(len(self.log), 2)
        self.say("raise_limit"); shown = self.work(3)
        self.assertEqual((shown["reason"], shown["runs"]), ("group_review_required", len(self.log)))

    def test_a_task_waits_when_others_met_every_limit(self):
        current = 1_800_000_000
        with patch.object(quota_wait, "now", lambda: current):
            for name in ("codex", "claude"): self.ais[name].writes["a"] = ExecutionResult("error", "quota", reset_at=current + 7200)
            self.started(item("a"), item("b"), wait_for_quota=True); shown = self.work()
            row = self.store.get("G-b"); self.assertEqual((row["state"], row["attempt"], row["result"]["postponed"]["until"], len(self.log)), ("READY", 0, current + 7260, 2))
            self.work(); self.assertEqual(len(self.log), 2)
        with patch.object(quota_wait, "now", lambda: current + 7300):
            for name in ("codex", "claude"): self.ais[name].writes["a"] = None
            self.work(2); self.assertEqual(self.states(), {"a": "COLLECTED", "b": "COLLECTED"}); self.assertNotIn("postponed", self.store.get("G-b")["result"])

    def test_a_reset_too_far_away_is_a_persons_matter(self):
        current = 1_800_000_000
        with patch.object(quota_wait, "now", lambda: current):
            for name in ("codex", "claude"): self.ais[name].writes["a"] = ExecutionResult("error", "quota", reset_at=current + 90_000)
            self.started(item("a"), item("b"), item("c", after=["a"]), wait_for_quota=True); self.work()
            self.assertEqual(self.states()["c"], "READY")  # it waits for another Task first
            self.assertEqual(self.pending("G-b")["reason"], "quota_reset_after_limit"); self.tell("G-b", "retry"); self.work()
            self.assertEqual(self.states()["b"], "COLLECTED")

    # -- AC-11 to AC-13: the whole, and planning again

    def lead(self, *answers): self.ais["codex"].reviews = [json.dumps({"tasks": tasks}) if isinstance(tasks, list) else tasks for tasks in answers]

    def test_the_lead_writes_a_list_and_nothing_else(self):
        self.lead([item("a"), {**item("b"), "model": "x"}], [item("a"), item("b")])
        self.create(); self.assertIsNone(self.show()["reason"]); shown = self.work()
        self.assertEqual((shown["reason"], shown["plan_by"], shown["runs"], [line["task"] for line in shown["plan"]]), ("group_plan_ready", "codex", 2, ["G-a", "G-b"]))
        first, second = (request for _, _, request in self.log)
        self.assertEqual((first.sandbox, first.review), ("read-only", True)); self.assertIn("plan_field_not_allowed (b: model)", second.context); self.assertEqual(self.store.tasks(), [])
        self.say("accept_plan"); self.assertEqual(self.work()["reason"], "group_review_required")

    def test_the_lead_hears_the_weak_points_of_the_ai_a_role_gets(self):
        from baton import model_notes
        card = {"provider": "codex", "model": "sol-1", "effort": "medium", "role": "implement-local", "version": "Sol 1", "researched": date.today().isoformat(), "strengths": [],
                "weaknesses": ["leaves tests out"], "counter": "none found",
                "sources": [{"url": "https://example.com/a", "origin": "a", "kind": "opinion", "version": "Sol 1", "says": "for", "note": "x"}]}
        model_notes._save(self.root, {"ratings": [], "cards": [card]})
        self.lead([item("a"), item("b")]); self.create()
        self.assertEqual(self.work()["reason"], "group_plan_ready"); self.assertIn('{"implement-local": ["leaves tests out"]}', self.log[0][2].context)

    def test_weak_points_that_do_not_fit_are_left_out(self):
        from baton import group_split
        with patch.object(group_split, "weak_points", lambda *_: {"implement-local": ["x" * 120_000]}):
            self.lead([item("a"), item("b")]); self.create(); self.assertEqual(self.work()["reason"], "group_plan_ready")
        self.assertNotIn("Weak points", self.log[0][2].context)

    def test_a_list_refused_twice_or_a_lead_that_writes_goes_to_a_person(self):
        self.lead([item("a")], "Here you are."); self.create(); shown = self.work()
        self.assertEqual((shown["status"], shown["reason"], sorted(shown["answers"])), ("stopped", "plan_not_a_list", ["cancel", "retry"])); self.work(); self.assertEqual(len(self.log), 2)
        self.ais["codex"].before = lambda role, request: (Path(request.cwd) / "src/x.py").write_text("x", encoding="utf-8")
        self.say("retry"); self.assertEqual(self.work()["reason"], "lead_changed_files")
        self.ais["codex"].before = None; group.propose(self.store, "G", [item("a"), item("b")]); self.assertEqual(self.show()["plan_by"], "person")

    def test_a_lead_at_its_limit_hands_over_to_the_next_ai(self):
        self.ais["codex"].reviews = [LIMIT]; self.ais["claude"].reviews = [json.dumps({"tasks": [item("a"), item("b")]})]
        self.table(test_ladder.STEPS, f"\nsplit = {json.dumps(list(test_ladder.STEPS))}"); self.create()
        self.assertEqual(self.work()["plan_by"], "claude"); self.assertEqual(self.roles(), [("codex", "lead"), ("claude", "lead")])

    def test_a_failed_whole_is_planned_again_around_what_is_done(self):
        final = [{"argv": ["python", "-m", "unittest", "tests.test_whole"], "acs": ["AC1"]}]
        (self.root / "tests/test_whole.py").write_text("import os, unittest\nclass W(unittest.TestCase):\n def test_w(self): self.assertTrue(os.path.exists('src/c.py'))\n", encoding="utf-8")
        git(self.root, "add", "tests"); git(self.root, "commit", "-m", "whole"); self.started(item("a"), item("b"), validation=final); shown = self.work()
        self.assertEqual((shown["reason"], sorted(shown["answers"])), ("group_checks_failed", ["cancel", "replan"])); tip = self.tip()
        self.lead([item("b")], [item("c", after=["a"])]); self.say("replan"); shown = self.work()
        self.assertIn("test_w", self.log[-1][2].context); self.assertIn("plan_name_taken (b)", self.log[-1][2].context)
        self.assertEqual((shown["reason"], shown["replans"], sorted(shown["answers"])), ("group_plan_ready", 1, ["accept_plan", "cancel", "discard"]))
        self.say("accept_plan"); self.assertEqual(self.tip(), tip); shown = self.work()
        self.assertEqual((shown["reason"], shown["runs"], len(shown["tasks"])), ("group_review_required", 5, 3)); self.assertEqual(self.say("approve")["status"], "completed")

    def test_a_new_plan_waits_until_the_old_tasks_have_stopped(self):
        self.started(item("a"), item("b")); self.store.claim("G-b")  # at work in this process
        with patch.object(self.store, "tasks", return_value=[]): group_run.advance(self.runner)
        group.propose(self.store, "G", [item("c"), item("d")]); self.say("accept_plan")
        self.assertEqual((self.store.get("G-a")["state"], self.store.get("G-b")["control"]), ("CANCELLED", "cancel")); self.assertFalse(self.store.startable("G-c"))
        with patch.object(group, "process_alive", return_value=False): group_run.advance(self.runner)
        self.assertEqual(self.store.get("G-b")["state"], "CANCELLED"); self.assertTrue(self.store.startable("G-c"))
        group.propose(self.store, "G", [item("e"), item("f")]); self.assertEqual(self.say("discard")["status"], "running")
        with group.edit(self.store, "G") as (_, row): row["result"]["collected"] = [{"task": f"x{n}"} for n in range(8)]; self.assertEqual(group._no_replan({**row, "result": {**row["result"], "replans": 0}}), "group_is_full"); row["result"]["collected"] = []
        with self.assertRaisesRegex(HarnessError, "replan_limit_reached"): group.propose(self.store, "G", [item("g"), item("h")])

    def test_approval_is_for_everything_or_nothing(self):
        self.started(item("a"), item("b")); shown = self.work()
        with self.store.tx() as c: c.execute("UPDATE managed_tasks SET state='FAILED' WHERE id='G-b'")
        with self.assertRaisesRegex(HarnessError, "state_changed_since_shown"): self.say("approve", shown["token"])
        with self.assertRaisesRegex(HarnessError, "group_task_not_collected"): self.say("approve")
        self.assertEqual(self.store.get("G-a")["state"], "REVIEW_REQUIRED"); self.assertEqual(self.show()["status"], "running")


for _name in [name for name in dir(test_ladder.LadderTests) if name.startswith("test_")]:
    setattr(GroupTests, _name, None)

if __name__ == "__main__":
    unittest.main()
