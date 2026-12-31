"""Every command of managed_cli is explained in --help. Temporary folders only; no model is called."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock

from baton.managed_cli import main

COMMANDS = {
    (): ("status", "tasks", "new-task", "create", "plan", "run", "report", "pause", "cancel", "resume", "retry",
         "approve", "provider", "priority", "validate", "providers", "runtime", "evidence", "autocommit", "worker"),
    ("group",): ("create", "list", "show", "plan", "pause", "resume", "cancel"),
    ("rd",): ("start", "list", "show", "run", "pause", "resume", "stop"),
    ("runtime",): ("doctor", "ingest", "review", "reconcile"),
    ("routing",): ("show", "preview", "report", "notes", "rate", "suggest"),
    ("evidence",): ("record",),
    ("knowledge",): ("search",),
}


class HelpTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def rows(self, *group):
        """The explained commands of one help page as {name: text}."""
        out = io.StringIO()
        # Wide enough that no text is wrapped, and without colours.
        with mock.patch.dict(os.environ, {"COLUMNS": "300", "PYTHON_COLORS": "0"}), redirect_stdout(out), \
                self.assertRaises(SystemExit) as caught:
            main([*group, "--help"], workspace=self.root)
        self.assertEqual(caught.exception.code, 0)
        self.assertEqual(list(self.root.iterdir()), [])
        # argparse leaves out the row of a command that was registered without a help text.
        return dict(re.findall(r"^ {4}([a-z][a-z-]*) +(\S.*)$", out.getvalue(), re.MULTILINE))

    def test_every_command_has_a_text(self):
        for group, names in COMMANDS.items():
            rows = self.rows(*group)
            for name in names:
                with self.subTest(command=" ".join((*group, name))):
                    self.assertIn(name, rows)

    def test_texts_name_the_important_effects(self):
        rows = self.rows()
        for name in ("run", "worker"):
            with self.subTest(command=name):
                self.assertRegex(rows.get(name, ""), r"(?i)\bstart(ing)? the AI\b")
        self.assertIn("never merges or pushes", rows.get("approve", ""))


if __name__ == "__main__":
    unittest.main()
