"""docs/guides/first-task.md matches the real commands. Temporary folders only; no model is called."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
import shlex
import tempfile
import unittest

from baton.managed import validate
from baton.managed_cli import main

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs/guides/first-task.md"


def blocks(text, language):
    return re.findall(rf"^```{language}\n(.*?)^```$", text, re.M | re.S)


class FirstTaskGuide(unittest.TestCase):
    def setUp(self):
        self.guide = GUIDE.read_text(encoding="utf-8")
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def help(self, *argv):
        """(exit code, help text); --help ends the command before it does anything."""
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
            main([*argv, "--help"], workspace=self.root)
        return stopped.exception.code, out.getvalue()

    def test_guide_is_short(self):
        self.assertLessEqual(len(self.guide.splitlines()), 80)

    def test_json_example_is_a_valid_request(self):
        examples = blocks(self.guide, "json")
        self.assertEqual(len(examples), 1)
        task = validate(json.loads(examples[0]), self.root)
        execution = task["execution"]
        self.assertEqual(execution["providers"], [{"provider": "claude"}])
        self.assertEqual(execution["review_providers"], [{"provider": "codex"}])
        self.assertEqual(execution["assurance"], "standard")

    def test_readme_links_to_the_guide_under_its_run_heading(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split("\n## 실행\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("](docs/guides/first-task.md)", section)

    def test_every_baton_command_and_option_is_registered(self):
        lines = [shlex.split(line, comments=True) for block in blocks(self.guide, "powershell") for line in block.splitlines()]
        commands = [words[1:] for words in lines if words[:1] == ["baton"] and words[1:] != ["--help"]]
        self.assertLessEqual({"providers", "new-task", "run", "inbox", "status"}, {argv[0] for argv in commands})
        for argv in commands:
            with self.subTest(command=" ".join(argv)):
                code, text = self.help(*argv)
                self.assertEqual(code, 0)
                used = {word for word in argv if word.startswith("--")}
                self.assertLessEqual(used, set(re.findall(r"--[a-z][a-z-]*", text)))

    def test_an_unknown_command_would_be_noticed(self):
        self.assertEqual(self.help("no-such-command")[0], 2)


if __name__ == "__main__":
    unittest.main()
