"""A Task can be named alone or with --task. Temporary folders only; no model is called."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from baton.managed import ManagedStore
from baton.managed_cli import main


class TaskNameTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def create(self):
        store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)
        for name in ("TASK-1", "TASK-2"):
            store.create({"task_id": name, "objective": "Example", "acceptance_criteria": ["AC1"],
                          "scope": {"allowed_paths": ["src/value.py"]},
                          "validation": [{"argv": ["python", "-m", "unittest"], "acs": ["AC1"]}]})
        return store

    def call(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out): code = main(list(argv), workspace=self.root)
        self.assertEqual(code, 0, out.getvalue())
        return json.loads(out.getvalue())

    def refused(self, *argv):
        """The usage message of a wrong call, which must end before a store exists."""
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), self.assertRaises(SystemExit) as caught:
            main(list(argv), workspace=self.root)
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("usage:", err.getvalue())
        self.assertFalse((self.root / ".local_runtime").exists())
        return err.getvalue()

    def test_both_forms_name_the_same_task(self):
        store = self.create()
        for argv in (["TASK-1"], ["--task", "TASK-1"], ["--task=TASK-1"]):
            with self.subTest(argv=argv):
                self.assertEqual(self.call("report", *argv)["id"], "TASK-1")
        self.assertEqual(self.call("pause", "TASK-1")["state"], "PAUSED")
        self.assertEqual(store.get("TASK-2")["state"], "READY")
        self.assertEqual(self.call("pause", "--task", "TASK-2")["state"], "PAUSED")

    def test_same_name_twice_is_accepted(self):
        self.create()
        for argv in (["TASK-1", "--task", "TASK-1"], ["--task", "TASK-1", "TASK-1"]):
            with self.subTest(argv=argv):
                self.assertEqual(self.call("report", *argv)["id"], "TASK-1")

    def test_repeated_option_alone_still_uses_the_last_name(self):
        self.create()
        self.assertEqual(self.call("report", "--task", "TASK-2", "--task", "TASK-1")["id"], "TASK-1")

    def test_option_before_and_after_the_name(self):
        store = self.create()
        for argv, value in ((["--value", "high", "TASK-1"], "high"), (["TASK-1", "--value", "low"], "low")):
            with self.subTest(argv=argv):
                row = self.call("priority", *argv)
                self.assertEqual((row["id"], row["task"]["priority"]), ("TASK-1", value))
        self.assertEqual(store.get("TASK-2")["task"]["priority"], "normal")

    def test_no_name_is_a_usage_error(self):
        for argv in (["report"], ["pause"], ["priority", "--value", "low"]):
            with self.subTest(argv=argv):
                self.assertIn("a Task name is required", self.refused(*argv))

    def test_two_different_names_are_a_usage_error(self):
        for argv in (["report", "TASK-1", "--task", "TASK-2"], ["pause", "--task", "TASK-2", "TASK-1"],
                     ["priority", "TASK-1", "--value", "low", "--task", "TASK-2"],
                     ["pause", "TASK-1", "--task", "TASK-2", "--task", "TASK-1"],
                     ["pause", "--task", "TASK-2", "--task", "TASK-1", "TASK-1"]):
            with self.subTest(argv=argv):
                self.assertIn("two different Tasks", self.refused(*argv))


if __name__ == "__main__":
    unittest.main()
