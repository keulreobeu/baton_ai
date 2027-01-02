"""FIRST-SETUP-001: the guided first setup and the install script. Fake AIs and temporary folders only; no model is called."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from baton import routing, setup, skills
from baton.contracts import HarnessError
from baton.managed_cli import main
from tests import write_limit_is_on

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/install-baton.ps1"
SHELL = shutil.which("powershell") or shutil.which("pwsh")
CONFIRMED = ["1", "예"]


class FakeAI:
    """Answers of its own check, one after the other; the last one stays."""
    def __init__(self, *kinds): self.kinds = list(kinds)
    def preflight(self, cwd, stop): return (self.kinds.pop(0) if len(self.kinds) > 1 else self.kinds[0]), "SOME_SETTING"


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        top = Path(temp.name).resolve(); self.root = top / "project"; self.root.mkdir(); home = top / "user"; home.mkdir()
        changed = patch.dict(os.environ, {"BATON_HOME": str(top / "home"), "HOME": str(home), "USERPROFILE": str(home), "GIT_CONFIG_GLOBAL": str(top / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1"})
        changed.start(); self.addCleanup(changed.stop)
        for name, value in (("user.name", "Tester"), ("user.email", "tester@example.invalid")): self.git("config", "--global", name, value)
        self.git("init", "-q"); self.git("commit", "-q", "--allow-empty", "-m", "first")
        self.ais = {"claude": FakeAI(None), "codex": FakeAI("not_installed"), "antigravity": FakeAI("not_installed")}
        self.real_limit = setup._write_limit_item
        limit = patch.object(setup, "_write_limit_item", return_value=setup._item("write_limit", "ok", "")); limit.start(); self.addCleanup(limit.stop)
        self.support, self.directory = self.root / routing.SUPPORT, self.root / ".local_runtime/harness-managed"

    def git(self, *args): return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout

    def check(self):
        result = setup.check(self.root, self.directory, self.ais)
        return result["ready"], {item["id"]: item["state"] for item in result["items"]}

    def guide(self, *answers):
        """Run it with these answers; every question is kept, and a missing answer is an error."""
        self.asked, left = [], list(answers)
        def ask(question): self.asked.append(question); return left.pop(0)
        with redirect_stderr(io.StringIO()) as said: code = setup.guide(self.root, self.directory, ask, self.ais)
        self.assertEqual(left, []); self.said = said.getvalue()
        return code


class CheckTests(Base):
    def test_check_only(self):
        before = sorted(self.root.rglob("*"))
        ready, states = self.check()
        self.assertTrue(ready)
        self.assertEqual(states, {"git": "ok", "project": "ok", "ai.claude": "ok", "ai.codex": "optional", "ai.antigravity": "optional", "skills": "ok",
                                  "write_limit": "ok", "plan.claude": "optional", "models": "optional"})
        self.assertEqual(sorted(self.root.rglob("*")), before)

    def test_what_stops_a_first_task_is_not_ready(self):
        self.ais["claude"] = FakeAI("auth")
        ready, states = self.check()
        self.assertEqual((ready, states["ai.claude"], states["ai.codex"]), (False, "todo", "todo"))
        self.assertNotIn("plan.claude", states)
        self.ais["claude"] = FakeAI(None)
        (self.root / "sub").mkdir(); self.root = self.root / "sub"
        self.assertEqual([self.check()[0], self.check()[1]["project"]], [False, "todo"])

    def test_the_write_limit_is_asked_as_a_run_asks_and_nothing_is_created(self):
        from baton import confine
        from baton.managed import ManagedStore
        self.directory.mkdir(parents=True)
        with patch.object(confine, "program", return_value="codex"), patch.object(confine.Confinement, "verify"), patch.object(confine, "is_on", write_limit_is_on):
            self.assertEqual(self.real_limit(self.root, self.directory)["state"], "ok")
            self.assertEqual(list(self.directory.iterdir()), [])
            (self.root / ".codex").mkdir(); (self.root / ".codex/config.toml").write_text('[shell_environment_policy.set]\nTMP = "x"\n', encoding="utf-8")
            self.assertEqual(self.real_limit(self.root, self.directory)["reason"], confine.UNAVAILABLE)
            confine.switch(ManagedStore(self.directory, self.root), False)
            self.assertEqual(self.real_limit(self.root, self.directory)["state"], "ok")

    def test_the_command_prints_json_and_needs_a_window_to_ask(self):
        for argv, code in ((["setup", "--check"], 3), (["setup"], 2)):
            with self.subTest(argv=argv), redirect_stdout(io.StringIO()) as out, patch("baton.providers.create_providers", return_value={**self.ais, "claude": FakeAI("billing")}), \
                    patch("sys.stdin", io.StringIO("예\n" * 20)):
                self.assertEqual(main(argv, workspace=self.root), code)
            shown = json.loads(out.getvalue())
            self.assertEqual(shown.get("error"), None if code == 3 else "setup_needs_window")


class GuideTests(Base):
    def test_answers_make_the_project_ready_and_are_not_asked_again(self):
        self.ais["codex"] = FakeAI("auth", None)
        self.assertEqual(self.guide("", *CONFIRMED, "1", "예", "아니요"), 0)
        hosts, models, _ = routing._support(self.root)
        self.assertEqual(({name: host["plan"] for name, host in hosts.items()}, models), ({"claude": "pro", "codex": "plus"}, []))
        self.assertEqual(hosts["claude"]["expires"], (date.today() + timedelta(days=30)).isoformat())
        self.assertNotIn("plus_astra_ack", hosts["codex"])
        self.assertIsNone(routing._host_reason("claude", "opus", "normal", hosts["claude"], date.today()))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.guide(), 0)

    def test_nothing_is_written_without_a_yes(self):
        self.assertEqual(self.guide(""), 0)
        self.assertEqual(self.guide("2", "아니요"), 0)
        self.assertFalse(self.support.exists())

    def test_an_ai_can_be_left_out_and_stopping_keeps_what_was_done(self):
        self.ais["codex"] = FakeAI("auth")
        def stop(question):
            if "번호" in question: raise KeyboardInterrupt
            return setup.SKIP
        with redirect_stderr(io.StringIO()): self.assertEqual(setup.guide(self.root, self.directory, stop, self.ais), 130)
        self.assertEqual(self.guide(setup.SKIP, *CONFIRMED), 0)

    def test_skill_answers(self):
        skill = self.root / ".claude/skills/helper"; skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: helper\ndescription: helps\n---\nHelp.\n", encoding="utf-8")
        self.assertEqual(self.guide("", ""), 3)
        self.assertEqual(self.guide("me", "2", ""), 3)
        self.assertEqual(skills.unapproved(self.root), ["helper"])
        self.assertEqual(self.guide("me", "1", ""), 0)
        self.assertEqual(skills.unapproved(self.root), [])


class PlanFileTests(Base):
    def test_one_table(self):
        self.support.parent.mkdir()
        old = (ROOT / "skills/baton-flow/references/model-routing.md").read_text(encoding="utf-8").split("```toml\n")[-1].split("```")[0]
        text = "# mine\n\n```toml\n" + old.replace("\n[[models]]", '\n# the other one\n[hosts.claude]\nplan = "max"\nconfirmed = "2026-12-01"\nexpires = "2026-12-02"\n\n[[models]]') + "```\n\nafter\n"
        self.support.write_text(text, encoding="utf-8")
        models = routing._support(self.root)[1]
        setup.save_plan(self.root, "codex", "plus", today=date(2027, 1, 2), astra=True)
        hosts, now, _ = routing._support(self.root)
        self.assertEqual((hosts["codex"]["plan"], hosts["codex"]["plus_astra_ack"], hosts["codex"]["expires"], hosts["claude"]["plan"]), ("plus", True, "2027-02-01", "max"))
        self.assertEqual(now, models)
        written = self.support.read_text(encoding="utf-8")
        self.assertEqual(written.split("# the other one")[1], text.split("# the other one")[1])
        setup.save_plan(self.root, "antigravity", "pro")
        self.assertTrue(routing._support(self.root)[0]["antigravity"]["single_model"])

    def test_a_file_it_cannot_read_is_left_alone(self):
        self.support.parent.mkdir(); self.support.write_text("~~~toml\nschema = 2\n~~~\n", encoding="utf-8")
        before = self.support.read_bytes()
        with self.assertRaises(HarnessError): setup.save_plan(self.root, "claude", "pro")
        self.assertEqual((self.support.read_bytes(), self.guide()), (before, 3))

    def test_every_plan_of_the_routing_table_can_be_chosen(self):
        self.assertEqual({name: set(plans) for name, plans in setup.PLANS.items()}, routing.PLANS)


@unittest.skipUnless(SHELL, "needs PowerShell")
class InstallScriptTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(temp.cleanup)
        self.top = Path(temp.name).resolve(); self.release = self.top / "release"; self.release.mkdir(); self.target = self.top / "설치 폴더"
        self.env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}

    def publish(self, version, sha=None):
        """A tiny wheel with BATON's name, and its SHA256SUMS."""
        name, info = f"baton_ai-{version}-py3-none-any.whl", f"baton_ai-{version}.dist-info"
        files = {"baton/__init__.py": "", "baton/__main__.py": f"import sys\ndef main(): print('{version}', *sys.argv[1:])\nif __name__ == '__main__': main()\n",
                 f"{info}/METADATA": f"Metadata-Version: 2.1\nName: baton-ai\nVersion: {version}\n", f"{info}/WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
                 f"{info}/entry_points.txt": "[console_scripts]\nbaton = baton.__main__:main\n"}
        with zipfile.ZipFile(self.release / name, "w") as wheel:
            for path, text in files.items(): wheel.writestr(path, text)
            wheel.writestr(f"{info}/RECORD", "".join(f"{path},,\n" for path in [*files, f"{info}/RECORD"]))
        sha = sha or hashlib.sha256((self.release / name).read_bytes()).hexdigest()
        (self.release / "SHA256SUMS").write_text(f"{sha}  {name}\n", encoding="ascii")

    def install(self):
        return subprocess.run([SHELL, "-NoProfile", *(["-ExecutionPolicy", "Bypass"] if os.name == "nt" else []), "-File", str(SCRIPT), "-From", str(self.release), "-Destination", str(self.target), "-Path", "No"],
                              env=self.env, capture_output=True, timeout=300)

    def test_install_and_update(self):
        for version in ("9.0.0", "9.0.1"):
            self.publish(version); done = self.install()
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            program = self.target / "command" / ("baton.exe" if os.name == "nt" else "baton")
            self.assertEqual(subprocess.run([program, "hello"], env=self.env, capture_output=True, text=True, timeout=60).stdout.split(), [version, "hello"])

    def test_an_environment_of_someone_else_is_not_touched(self):
        self.publish("9.0.0")
        own = self.target / ("Scripts/python.exe" if os.name == "nt" else "bin/python"); own.parent.mkdir(parents=True); own.write_text("mine")
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual([path for path in self.target.rglob("*") if path.is_file()], [own])

    def test_another_file_than_the_released_one_is_not_installed(self):
        self.publish("9.0.0", sha="0" * 64)
        self.assertNotEqual(self.install().returncode, 0)
        self.assertFalse(self.target.exists())


if __name__ == "__main__":
    unittest.main()
