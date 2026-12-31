"""RELEASE-001: what a release leaves out, and that the rest works without it. No model is called."""
import ast
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/baton"


def is_lounge(path):
    return path.name.startswith("lounge")


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def build(self, editable):
        """Run setup.py's build step over a finished build folder, without needing setuptools."""
        package = self.root / f"build-{editable}/baton"
        shutil.copytree(SOURCE, package, ignore=shutil.ignore_patterns("__pycache__"))
        (package / "lounge_left_behind.py").write_text("")
        base = type("build_py", (), {"run": lambda self: None})
        names = {"setuptools": {"setup": None}, "setuptools.command": {}, "setuptools.command.build_py": {"build_py": base}}
        modules = {}
        for name, values in names.items():
            modules[name] = types.ModuleType(name); modules[name].__dict__.update(values)
        with mock.patch.dict(sys.modules, modules):
            command = runpy.run_path(str(ROOT / "setup.py"))["ReleaseBuild"]()
        command.build_lib = str(package.parent); command.editable_mode = editable
        command.run()
        return {path.relative_to(package).as_posix() for path in package.rglob("*") if path.is_file()}

    def test_a_release_holds_everything_but_the_lounge(self):
        files = [path for path in SOURCE.rglob("*") if path.is_file() and "__pycache__" not in path.parts]
        self.assertTrue([path for path in files if is_lounge(path)])
        self.assertEqual(self.build(False), {path.relative_to(SOURCE).as_posix() for path in files if not is_lounge(path)})

    def test_an_editable_install_keeps_the_lounge(self):
        self.assertIn("lounge_launcher.py", self.build(True))

    def test_no_released_module_imports_the_lounge(self):
        found = []
        for path in sorted(SOURCE.glob("*.py")):
            if is_lounge(path) or path.name == "__main__.py": continue  # __main__ looks first whether there is a lounge
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = [node.module or "", *(alias.name for alias in node.names)] if isinstance(node, ast.ImportFrom) else \
                    [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
                if any(part.startswith("lounge") for name in names for part in name.split(".")): found.append(f"{path.name}:{node.lineno}")
        self.assertEqual(found, [])

    def test_the_rest_works_without_the_lounge(self):
        shutil.copytree(SOURCE, self.root / "baton", ignore=shutil.ignore_patterns("__pycache__", "lounge*"))
        env = {**os.environ, "PYTHONPATH": str(self.root), "BATON_HOME": str(self.root / "home"), "PYTHONIOENCODING": "utf-8"}

        def run(*arguments):
            return subprocess.run([sys.executable, "-B", *arguments], cwd=self.root, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
        names = [f"baton.{path.stem}" for path in sorted((self.root / "baton").glob("*.py")) if not path.stem.startswith("__")]
        loaded = run("-c", f"""import importlib
for name in {names!r}:
    try: importlib.import_module(name)
    except ModuleNotFoundError as error:
        if error.name.split(".")[0] != "cryptography": raise  # the optional credentials extra""")
        self.assertEqual(loaded.returncode, 0, loaded.stderr)
        shown = run("-m", "baton", "--help")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertNotIn("lounge", shown.stdout)
        refused = run("-m", "baton", "lounge")
        self.assertEqual((refused.returncode, json.loads(refused.stdout)["error"]), (2, "lounge_not_included"))
        self.assertIn("pip install -e", json.loads(refused.stdout)["message"])

    def test_the_guide_shipped_with_a_release_says_where_the_lounge_is(self):
        section = (ROOT / "SETUP.md").read_text(encoding="utf-8").split("\n## 라운지 준비\n", 1)[1]
        self.assertIn("배포본에 들어 있지 않다", section)
        self.assertNotIn("baton lounge", section)
        self.assertIn("-m baton lounge shortcut", (ROOT / "docs/lounge-setup.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
