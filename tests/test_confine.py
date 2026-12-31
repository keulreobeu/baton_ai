"""CHANGE-CHECK-001, third layer: nothing runs unless the restriction was seen to work. No Codex and no model is started."""
import os
from pathlib import Path
import sys
import json
import tempfile
import unittest
from unittest.mock import patch

from baton import confine
from baton.contracts import HarnessError
from baton.isolation import git
from baton.managed import ManagedStore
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
        place = confine.Confinement(self.work, scratch, "codex.exe"); place.argv = lambda argv: [sys.executable, str(fake), *confine.OPTIONS, *argv]; return place

    def test_a_restriction_that_works_is_accepted(self):
        self.assertIsNone(self.place(STRICT).verify()); self.assertEqual(sorted(p.name for p in self.top.iterdir()), ["fake.py", "scratch", "work"])

    def test_anything_else_is_refused(self):
        for name, code in {"no restriction": LOOSE, "a failure": "import sys; sys.exit(1)", "only its own words": "print('MXC_OK')", "nothing": ""}.items():
            with self.subTest(name), self.assertRaisesRegex(HarnessError, confine.UNAVAILABLE): self.place(code).verify()
        self.assertEqual(sorted(p.name for p in self.top.iterdir()), ["fake.py", "scratch", "work"])

    def test_a_missing_program_is_refused(self):
        with self.assertRaisesRegex(HarnessError, confine.UNAVAILABLE): confine.Confinement(self.work, self.top, str(self.top / "none.exe")).verify()
        with patch.object(confine.shutil, "which", return_value=None), patch.dict(os.environ, {"APPDATA": str(self.top)}):
            with self.assertRaisesRegex(HarnessError, confine.UNAVAILABLE), confine.confined(self.work): self.fail("started")

    def test_a_stop_is_not_a_refusal(self): self.assertEqual(self.place(STRICT).verify(lambda: "cancel"), "cancel")

    def test_the_command_and_its_temporary_folder(self):
        with patch.object(confine, "program", return_value="C:/x/codex.exe"), confine.confined(self.work) as place:
            self.assertEqual(place.argv(["python", "-V"]), ["C:/x/codex.exe", "-c", "windows.sandbox=mxc", "sandbox", "--include-managed-config", "--permission-profile", ":workspace", "--", "python", "-V"])
            env = place.env({"PYTHONPATH": "src"}); self.assertEqual((env["PYTHONPATH"], env["TEMP"], env["TMP"]), ("src", str(place.scratch), str(place.scratch)))
            self.assertTrue(place.scratch.is_dir()); self.assertNotEqual(place.scratch.parent, self.work)
        self.assertFalse(place.scratch.exists())

    def test_the_native_program_is_found_in_the_npm_folder(self):
        exe = self.top / "npm/node_modules/@openai/codex/node_modules/@openai/codex-win32-x64/vendor/x/codex/codex.exe"; exe.parent.mkdir(parents=True); exe.touch()
        with patch.object(confine.shutil, "which", return_value=None), patch.dict(os.environ, {"APPDATA": str(self.top)}): self.assertEqual(confine.program(), str(exe))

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
                       patch.object(confine.Confinement, "argv", lambda place, argv: [sys.executable, place.command, *confine.OPTIONS, *argv])):
            change.start(); self.addCleanup(change.stop)

    def test_every_check_of_a_task_runs_inside(self):
        self.through(MARKED); body = self.body(("claude",))
        source = "import os, unittest\nclass T(unittest.TestCase):\n def test_1(self): self.assertTrue(os.environ['INSIDE'])\n"
        body["validation"][0]["argv"] = ["python", "-m", "unittest", "tests.test_new"]; body["scope"]["allowed_paths"] = ["tests/"]
        state, result, _ = self.run_chain(body, self.author(test_untouched.write("tests/test_new.py", source)))
        self.assertEqual((state, result["validation_passed"]), ("REVIEW_REQUIRED", True), result)

    def test_a_pc_without_it_stops_before_an_ai_starts(self):
        self.through(LOOSE); started = []
        state, result, _ = self.go(started.append)
        self.assertEqual((state, result["reason"], started), ("BLOCKED", confine.UNAVAILABLE, []))


for _name in dir(test_untouched.CleanChecksTests):
    if _name.startswith("test_") and _name not in vars(ConfinedTaskTests): setattr(ConfinedTaskTests, _name, None)


if __name__ == "__main__":
    unittest.main()
