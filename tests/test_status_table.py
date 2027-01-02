"""`baton status --table` and `baton tasks --table`. Temporary folders only; no model is called."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest

from baton.managed import ManagedStore
from baton.managed_cli import main
from baton.observability import task_table


class StatusTable(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)

    def add(self, name, priority="normal", *, state="READY", attempt=0, elapsed=0):
        self.store.create({"task_id": name, "objective": "Test the table", "priority": priority,
                           "acceptance_criteria": ["AC1"], "scope": {"allowed_paths": ["src/a.py"]},
                           "validation": [{"argv": ["python", "-m", "unittest"], "acs": ["AC1"]}]})
        with self.store.tx() as c:
            c.execute("UPDATE managed_tasks SET state=?,attempt=?,elapsed=? WHERE id=?", (state, attempt, elapsed, name))

    def call(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out): code = main(list(argv), workspace=self.root)
        return code, out.getvalue()

    def add_several(self):
        self.add("A", "low")
        self.add("TASK-WITH-LONG-NAME", "high", state="REVIEW_REQUIRED", attempt=2, elapsed=930)
        self.add("TASK-2", attempt=1, elapsed=45)

    def test_no_task(self):
        self.assertEqual(task_table([]), "No Tasks.")
        for command in ("status", "tasks"):
            with self.subTest(command=command):
                self.assertEqual(self.call(command, "--table"), (0, "No Tasks.\n"))

    def test_looking_leaves_no_file(self):
        with tempfile.TemporaryDirectory() as place:
            for command, code in ((["tasks"], 0), (["status", "--table"], 0), (["inbox"], 0), (["group", "list"], 0), (["rd", "list"], 0), (["status", "--task", "NONE"], 2)):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()): self.assertEqual(main(command, workspace=Path(place)), code, command)
                self.assertEqual(list(Path(place).iterdir()), [], command)

    def test_several_tasks_are_aligned(self):
        self.add_several()
        expected = ("ID                   STATE            PRIORITY  TRIES  MINUTES\n"
                    "TASK-WITH-LONG-NAME  REVIEW_REQUIRED  high          2     15.5\n"
                    "TASK-2               READY            normal        1      0.8\n"
                    "A                    READY            low           0      0.0\n")
        for command in ("status", "tasks"):
            with self.subTest(command=command):
                self.assertEqual(self.call(command, "--table"), (0, expected))
        self.assertTrue(expected.isascii())

    def test_state_filter_applies_to_the_table(self):
        self.add_several()
        _, text = self.call("status", "--table", "--state", "REVIEW_REQUIRED")
        self.assertEqual([line.split()[0] for line in text.splitlines()], ["ID", "TASK-WITH-LONG-NAME"])

    def test_one_task(self):
        self.add_several()
        self.assertEqual(self.call("status", "--table", "--task", "TASK-2"),
                         (0, "ID      STATE  PRIORITY  TRIES  MINUTES\n"
                             "TASK-2  READY  normal        1      0.8\n"))

    def test_one_failed_task_keeps_the_exit_code(self):
        self.add("BAD", state="FAILED")
        code, text = self.call("status", "--table", "--task", "BAD")
        self.assertEqual((code, text.splitlines()[1].split()), (3, ["BAD", "FAILED", "normal", "0", "0.0"]))
        self.assertEqual(self.call("status", "--task", "BAD")[0], 3)

    def test_json_output_is_unchanged(self):
        for command in ("status", "tasks"):
            self.assertEqual(self.call(command), (0, "[]\n"))
        self.add("A", "low"); self.add("B", attempt=1, elapsed=45)
        expected = ('[{"attempt":1,"elapsed":45.0,"id":"B","pid":null,"priority":1,"state":"READY","worktree":null},'
                    '{"attempt":0,"elapsed":0.0,"id":"A","pid":null,"priority":2,"state":"READY","worktree":null}]\n')
        for command in ("status", "tasks"):
            with self.subTest(command=command):
                self.assertEqual(self.call(command), (0, expected))
        code, text = self.call("status", "--task", "A")
        self.assertEqual(code, 0)
        self.assertTrue(text.startswith('{"attempt":0,"control":null,"elapsed":0.0,"hash":"'), text)
        self.assertEqual(text.count("\n"), 1)

    def test_task_abbreviations_still_work(self):
        self.add("A"); self.add("B")
        for command in ("status", "tasks"):
            expected = self.call(command, "--task", "A")
            for option in ("--t", "--ta", "--tas"):
                with self.subTest(command=command, option=option):
                    self.assertEqual(self.call(command, option, "A"), expected)
                    self.assertEqual(self.call(command, option + "=A"), expected)


if __name__ == "__main__":
    unittest.main()
