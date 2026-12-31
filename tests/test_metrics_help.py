"""Metrics subcommands have descriptive help; no model is called."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock

from baton.managed_cli import main


class MetricsHelpTests(unittest.TestCase):
    def test_every_subcommand_has_help(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"COLUMNS": "300", "PYTHON_COLORS": "0"}), redirect_stdout(out), \
                    self.assertRaises(SystemExit) as caught:
                main(["metrics", "--help"], workspace=root)
            self.assertEqual(caught.exception.code, 0)
            self.assertEqual(list(root.iterdir()), [])

        rows = dict(re.findall(r"^ {4}([a-z][a-z-]*) +(\S.*)$", out.getvalue(), re.MULTILINE))
        for name in ("runs", "report", "suite", "outcome", "suite-report", "review", "quota-block"):
            with self.subTest(command=name):
                self.assertIn(name, rows)


if __name__ == "__main__":
    unittest.main()
