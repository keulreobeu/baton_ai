"""docs/tasks/current.md and docs/tasks/history.md stay split and linked."""

import re
import unittest
from pathlib import Path

TASKS = Path(__file__).resolve().parents[1] / "docs" / "tasks"
CURRENT = TASKS / "current.md"
HISTORY = TASKS / "history.md"
LINK = re.compile(r"\]\(([^)#:]+)\)")


def headings(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    return {line for line in lines if line.startswith("## ")}


class CurrentTasksTests(unittest.TestCase):
    def test_both_files_exist(self):
        self.assertTrue(CURRENT.is_file())
        self.assertTrue(HISTORY.is_file())

    def test_current_links_to_history(self):
        self.assertIn("(history.md)", CURRENT.read_text(encoding="utf-8"))

    def test_no_section_is_in_both_files(self):
        self.assertEqual(headings(CURRENT) & headings(HISTORY), set())

    def test_link_targets_exist(self):
        for path in (CURRENT, HISTORY):
            for target in LINK.findall(path.read_text(encoding="utf-8")):
                with self.subTest(file=path.name, target=target):
                    self.assertTrue((TASKS / target).exists())


if __name__ == "__main__":
    unittest.main()
