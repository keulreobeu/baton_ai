"""CHANGE-CHECK-001, third layer: nothing runs unless the restriction was seen to work. No Codex and no model is started."""
import os
from pathlib import Path
import sys
import json
import tempfile
import time
import unittest
from unittest.mock import patch

from baton import confine, inbox
from baton.contracts import HarnessError
from baton.isolation import git
from baton.managed import ManagedStore
from baton.orchestrator import Orchestrator
from scripts import ci_plan
from tests import test_untouched, write_limit_is_on

STRICT = """import builtins, os, runpy, sys
argv = sys.argv[sys.argv.index("--") + 1:]; real = builtins.open
allowed = [os.path.realpath(p) for p in (os.getcwd(), os.environ["TEMP"])]
def guarded(file, mode="r", *more, **named):
    if set(mode) & set("wax+") and not any(os.path.realpath(file).startswith(a + os.sep) for a in allowed): raise PermissionError(13, "blocked")
    return real(file, mode, *more, **named)
builtins.open = guarded
at = argv.index("-c"); sys.argv = ["-c", *argv[at + 2:]]
exec(compile(argv[at + 1], "check", "exec"), {"__name__": "__main__"})
"""
LOOSE = STRICT.replace("builtins.open = guarded\n", "")
# The same for the first look, and a mark for every other program that starts through it.
MARKED = STRICT.replace("builtins.open = guarded\n", "if '-I' not in argv: import subprocess; sys.exit(subprocess.call(argv, env={**os.environ, 'INSIDE': os.environ['TEMP']}))\nbuiltins.open = guarded\n")


class ConfineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve(); self.work = self.top / "work"; self.work.mkdir()

    def place(self, code):
        """A `Confinement` whose Codex is the small program `code`."""
        fake = self.top / "fake.py"; fake.write_text(code, encoding="utf-8"); scratch = self.top / "scratch"; scratch.mkdir(exist_ok=True)
        place = confine.Confinement(self.work, scratch, "codex.exe"); place.argv = lambda argv: [sys.executable, str(fake), "--", *argv]; return place

    def test_a_restriction_that_works_is_accepted(self):
        self.assertIsNone(self.place(STRICT).verify()); self.assertEqual(sorted(p.name for p in self.top.iterdir()), ["fake.py", "scratch", "work"])

    def test_anything_else_is_refused(self):
        for name, code in {"no restriction": LOOSE, "one folder too many": STRICT.replace('os.environ["TEMP"])]', 'os.environ["TEMP"], sys.argv[-1] + "/..")]'), "a failure": "import sys; sys.exit(1)", "only its own words": "print('MXC_OK')", "nothing": ""}.items():
            with self.subTest(name), self.assertRaisesRegex(HarnessError, confine.UNAVAILABLE): self.place(code).verify()
        self.assertEqual(sorted(p.name for p in self.top.iterdir()), ["fake.py", "scratch", "work"])

    def test_a_missing_program_is_refused(self):
        with self.assertRaisesRegex(HarnessError, confine.UNAVAILABLE): confine.Confinement(self.work, self.top, str(self.top / "none.exe")).verify()
        with patch.dict(os.environ, {"APPDATA": str(self.top), "PATH": ""}):
            with self.assertRaisesRegex(HarnessError, confine.UNAVAILABLE), confine.confined(self.work): self.fail("started")

    def test_a_stop_is_not_a_refusal(self):
        for reason in ("cancel", "timeout"): self.assertEqual(self.place(STRICT).verify(lambda: reason), reason)

    def test_a_folder_that_baton_cannot_write_either_shows_nothing(self):
        """The folder next to the checks can be closed for everyone, for example directly under C:."""
        real = Path.touch
        def touch(path, *more, **named):
            if path.parent == self.top: raise PermissionError(13, "closed")
            return real(path, *more, **named)
        with patch.object(Path, "touch", touch):
            self.assertIsNone(self.place(STRICT).verify())
            with self.assertRaisesRegex(HarnessError, confine.UNAVAILABLE): self.place(LOOSE).verify()

    def test_the_command_and_its_temporary_folder(self):
        with patch.object(confine, "program", return_value="C:/x/codex.exe"), confine.confined(self.work) as place:
            self.assertEqual(place.argv(["python", "-V"]), ["C:/x/codex.exe", "-c", "windows.sandbox=mxc", *(part for name in ("TEMP", "TMP") for part in ("-c", f"shell_environment_policy.set.{name}={json.dumps(str(place.scratch))}")), "sandbox", "--include-managed-config", "--permission-profile", ":workspace", "--", "python", "-V"])
            env = place.env({"PYTHONPATH": "src"}); self.assertEqual((env["PYTHONPATH"], env["TEMP"], env["TMP"]), ("src", str(place.scratch), str(place.scratch)))
            self.assertTrue(place.scratch.is_dir()); self.assertNotEqual(place.notes.parent, self.work); (place.scratch / "x").touch(); (place.scratch / "x").chmod(0o400)
        self.assertFalse(place.notes.exists())

    def test_the_native_program_is_found_in_the_npm_folder(self):
        exe = self.top / "npm/node_modules/@openai/codex/node_modules/@openai/codex-win32-x64/vendor/x/codex/codex.exe"; exe.parent.mkdir(parents=True); exe.touch()
        ours, other = self.work / "codex.exe", self.top / "bin/codex.exe"; other.parent.mkdir(); ours.touch(); other.touch(); old = os.getcwd(); os.chdir(self.work); self.addCleanup(os.chdir, old)
        with patch.dict(os.environ, {"APPDATA": str(self.top), "PATH": os.pathsep.join([".", str(self.work), str(other.parent)])}):
            self.assertEqual(confine.program(), str(exe)); exe.unlink(); self.assertEqual(confine.program(), str(other))  # never the project's own

    def test_a_project_cannot_name_another_writable_folder(self):
        place = self.place(STRICT); place.verify(); mine = self.work / ".codex/config.toml"; mine.parent.mkdir()
        for text, refused in (("[shell_environment_policy]\nset = { Temp = 'C:/x' }\n", True), ("shell_environment_policy = 1", True), ("not toml", True), ("model = 'x'\n[shell_environment_policy]\nset = { A = '1' }\n", False)):
            mine.write_text(text, encoding="utf-8")
            with self.subTest(text):
                if refused:
                    with self.assertRaisesRegex(HarnessError, confine.UNAVAILABLE): place.verify()
                else: self.assertIsNone(place.verify())

    def test_removing_the_folder_never_touches_what_a_link_leads_to(self):
        if os.name == "nt": return self.assertTrue(hasattr(os.lstat(self.top), "st_reparse_tag"))  # links need a right there; `_remove` reads this
        kept = self.top / "kept"; kept.touch(); kept.chmod(0o400); left = self.top / "left"; (left / "closed").mkdir(parents=True); (left / "closed/link").symlink_to(kept); (left / "none").mkdir()
        (left / "closed").chmod(0o500); (left / "none").chmod(0); confine._remove(left)
        self.assertEqual(kept.stat().st_mode & 0o777, 0o400); confine._remove(self.top / "missing")

    def test_what_a_killed_run_left_is_removed_later(self):
        with patch.object(confine.tempfile, "tempdir", str(self.top)):
            for name, age in (("old", 3), ("new", 0)): (self.top / (confine.PREFIX + name)).mkdir(); os.utime(self.top / (confine.PREFIX + name), (time.time() - age * 86400,) * 2)
            with confine.confined(self.work, False): pass
        self.assertEqual(sorted(p.name for p in self.top.iterdir()), [confine.PREFIX + "new", "work"])

    def test_it_is_on_until_a_person_turns_it_off(self):
        store = ManagedStore(self.top / "state", self.work)
        with patch.object(confine, "is_on", write_limit_is_on):
            self.assertEqual(confine.switch(store), {"write_limit": "on"})
            with patch.object(confine, "program", side_effect=HarnessError(confine.UNAVAILABLE)):
                with self.assertRaisesRegex(HarnessError, confine.UNAVAILABLE), confine.checks(store, self.work): self.fail("started")
                self.assertEqual(confine.switch(store, False), {"write_limit": "off"}); confine.switch(store, False)
                with confine.checks(store, self.work) as place:
                    self.assertEqual((place.argv(["python"]), place.env({"A": "1"}), place.run([sys.executable, "-c", "print(1)"], 30, lambda: None)[1].strip()), (["python"], {"A": "1"}, "1"))
            self.assertEqual(confine.switch(store, True), {"write_limit": "on"})
        with store.tx() as c: seen = [json.loads(row[0]) for row in c.execute("SELECT body FROM managed_events WHERE kind='checks_write_limit' ORDER BY id")]
        self.assertEqual([item["on"] for item in seen], [False, True])

    def test_nothing_runs_after_a_stop_during_the_first_look(self):
        place = self.place(STRICT); place.stopped = "cancel"
        with patch.object(confine.execution, "run_process", side_effect=AssertionError("started")): self.assertEqual(place.run(["python"], 1, lambda: None), (-1, "", "", "cancel"))

    def test_the_list_comes_from_the_commit_the_task_started_from(self):
        git(self.work, "init", "-q"); git(self.work, "config", "user.name", "t"); git(self.work, "config", "user.email", "t@example.invalid"); (self.work / "tests").mkdir()
        def commit(text):
            (self.work / confine.LIST).write_text(text, encoding="utf-8"); git(self.work, "add", "."); git(self.work, "commit", "-qm", "x"); return git(self.work, "rev-parse", "HEAD").strip()
        (self.work / "a").touch(); git(self.work, "add", "."); git(self.work, "commit", "-qm", "x"); first = git(self.work, "rev-parse", "HEAD").strip()
        second = commit("# why\ntests.test_a.A.test_1\n\n"); commit("tests.test_a.A.test_1\ntests.test_a.A.test_2\n")
        self.assertEqual((confine.left_to_ci(self.work, first), confine.left_to_ci(self.work, second)), (frozenset(), {"tests.test_a.A.test_1"}))

    def test_the_list_of_this_repository_names_real_tests(self):
        root = Path(__file__).resolve().parents[1]
        names = [line for line in (root / confine.LIST).read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")]
        self.assertEqual((sorted(set(names)), set(names) - set(ci_plan.inventory(root)["tests"])), (names, set()))


class ConfinedTaskTests(test_untouched.CleanChecksTests):
    """Reuses the fixture only; its own tests are removed below."""
    def through(self, code):
        """BATON with a Codex that is the small program `code`."""
        fake = self.root.parent / "fake-codex.py"; fake.write_text(code, encoding="utf-8")
        for change in (patch.object(confine, "is_on", write_limit_is_on), patch.object(confine, "program", return_value=str(fake)),
                       patch.object(confine.Confinement, "argv", lambda place, argv: [sys.executable, place.command, "--", *argv] if place.command else list(argv))):
            change.start(); self.addCleanup(change.stop)

    def test_every_check_of_a_task_runs_inside(self):
        self.through(MARKED); body = self.body(("claude",))
        source = "import os, unittest\nclass T(unittest.TestCase):\n def test_1(self): self.assertTrue(os.environ['INSIDE'])\n"
        body["validation"][0]["argv"] = ["python", "-m", "unittest", "tests.test_new"]; body["scope"]["allowed_paths"] = ["tests/"]
        state, result, _ = self.run_chain(body, self.author(test_untouched.write("tests/test_new.py", source)))
        self.assertEqual((state, result["validation_passed"]), ("REVIEW_REQUIRED", True), result); self.assertNotIn("write_limit", result["validation"][0])

    def go_directly(self, act, name="TASK-CHAIN-1"):
        body = {**self.body(("claude",)), "task_id": name}; self.store.create(body); task = body["task_id"]; runner = Orchestrator(self.store, self.author(act)); return runner, task

    def test_a_pc_without_it_stops_before_an_ai_starts_or_a_try_is_used(self):
        self.through(LOOSE); started = []; runner, task = self.go_directly(started.append)
        for begin in (lambda: runner.run(task), lambda: runner.worker(once=True)):
            with self.assertRaisesRegex(HarnessError, confine.UNAVAILABLE): begin()
        self.through(MARKED); test_untouched.write(".codex/config.toml", "[shell_environment_policy]\nset = { TMP = 'C:/x' }\n")(self.root)
        with self.assertRaisesRegex(HarnessError, confine.UNAVAILABLE): runner.run(task)
        row = self.store.get(task); self.assertEqual((row["state"], row["attempt"], started), ("READY", 0, []))

    def test_an_ai_cannot_turn_it_off_for_its_own_checks(self):
        self.through(MARKED)
        state, result, task = self.go(test_untouched.steps(test_untouched.write("tests/new.txt", "x"), lambda tree: confine.switch(self.store, False)))
        self.assertEqual((state, result["reason"], confine.switch(self.store)), ("BLOCKED", confine.CHANGED, {"write_limit": "on"}))
        # Also an AI that ends with an error, so that no check runs in this try.
        def fail(tree): confine.switch(self.store, False); raise RuntimeError("anything")
        runner, second = self.go_directly(fail, "TASK-CHAIN-2"); runner.run(second)
        self.assertEqual((self.store.get(second)["result"]["reason"], confine.switch(self.store)), (confine.CHANGED, {"write_limit": "on"}))
        confine.switch(self.store, False); done = Orchestrator(self.store, {}).verify(task)["result"]
        self.assertEqual((done["validation_passed"], done["validation"][0]["write_limit"]), (True, "off")); self.assertEqual([item["write_limit_off"] for item in inbox.pending(self.store) if item["task"] == task], [True])


for _name in dir(test_untouched.CleanChecksTests):
    if _name.startswith("test_") and _name not in vars(ConfinedTaskTests): setattr(ConfinedTaskTests, _name, None)


if __name__ == "__main__":
    unittest.main()
