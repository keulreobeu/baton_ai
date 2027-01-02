"""UPGRADE-001: going on with what an earlier version left. No model is called."""
import contextlib
import io
import json
import shutil
import sqlite3
from pathlib import Path
from unittest.mock import patch

from baton import skills
from baton.__main__ import main
from baton.contracts import digest, encode
from baton.isolation import git
from baton.managed import ManagedStore
from tests.repository import commit_fixture
from tests.test_flow_skill import SOURCE, installer
from tests.test_skills import SkillCase


class UpgradeTests(SkillCase):
    def setUp(self):
        super().setUp()
        places = patch.object(skills, "user_places", return_value=[]); places.start(); self.addCleanup(places.stop)  # never this computer's own skills

    def earlier(self, host=".claude"):
        """baton-flow as the installer of an earlier version left it."""
        target = self.root / host / "skills/baton-flow"; shutil.copytree(SOURCE, target)
        (target / "SKILL.md").write_text("the text of an earlier version", encoding="utf-8")
        (target / "gone.md").write_text("a file that the new version lacks", encoding="utf-8")
        files = installer._inventory(target)
        (target / installer.MARKER).write_text(json.dumps({"schema_version": 1, "owner": "baton-flow", "files": files}), encoding="utf-8")
        return target

    def test_old_tasks(self):
        directory = self.root / ".local_runtime/harness-managed"; directory.mkdir(parents=True)
        body = {"task_id": "OLD", "objective": "old", "acceptance_criteria": ["AC1"], "context_files": [], "depends_on": [], "priority": "normal",
                "scope": {"allowed_paths": ["src/old.py"], "forbidden_paths": []}, "validation": [{"acs": ["AC1"], "argv": ["python", "-m", "unittest"]}],
                "safety": {"allow_destructive_operations": False, "require_approval": True},
                "execution": {"allow_fallback": False, "fallback_provider": "gms", "max_attempts": 2, "preferred_provider": "mock", "runtime": "local",
                              "sandbox": "workspace-write", "timeout_seconds": 1800, "total_timeout_seconds": 3600}}
        with contextlib.closing(sqlite3.connect(directory / "state.sqlite3")) as db, db:  # its tables, without those added later
            db.execute("CREATE TABLE managed_tasks(id TEXT PRIMARY KEY, body TEXT NOT NULL, hash TEXT NOT NULL, state TEXT NOT NULL, priority INTEGER NOT NULL, lease TEXT, pid INTEGER, started REAL, attempt INTEGER NOT NULL DEFAULT 0, elapsed REAL NOT NULL DEFAULT 0, control TEXT, worktree TEXT, result TEXT NOT NULL DEFAULT '{}')")
            db.execute("CREATE TABLE managed_events(id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL, at REAL NOT NULL)")
            db.execute("CREATE TABLE managed_settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
            db.execute("INSERT INTO managed_settings VALUES('auto_commit','true')")
            for name, state in (("DONE", "COMPLETED"), ("OLD", "PAUSED")):
                item = {**body, "task_id": name}
                db.execute("INSERT INTO managed_tasks(id,body,hash,state,priority,attempt) VALUES(?,?,?,?,1,1)", (name, encode(item), digest(item), state))
        store = ManagedStore(directory, self.root)
        self.assertEqual({row["id"]: row["state"] for row in store.tasks()}, {"DONE": "COMPLETED", "OLD": "PAUSED"})
        self.assertTrue(store.auto_commit_setting()["enabled"])
        self.assertEqual(store.ready("OLD")["state"], "READY")
        self.assertEqual(store.get("DONE")["task"], {**body, "task_id": "DONE"})

    def test_old_skill(self):
        targets = [self.earlier(), self.earlier(".agents")]
        self.assertEqual(skills.unapproved(self.root), ["baton-flow"])
        self.assertEqual({row["status"] for row in skills.update_own(self.root)["skills"]}, {"updated"})
        self.assertEqual(skills.unapproved(self.root), [])
        for target in targets:
            self.assertFalse((target / "gone.md").exists())
            self.assertEqual([path.name for path in target.parent.iterdir()], ["baton-flow"])
        self.assertEqual({row["status"] for row in skills.update_own(self.root)["skills"]}, {"unchanged"})

    def test_a_changed_or_foreign_skill_stays(self):
        target = self.earlier(); (target / "SKILL.md").write_text("my own words", encoding="utf-8")
        foreign = self.root / ".agents/skills/baton-flow"; foreign.mkdir(parents=True); (foreign / "SKILL.md").write_text("another skill", encoding="utf-8")
        before = installer._inventory(self.root)
        self.assertEqual([row["status"] for row in skills.update_own(self.root)["skills"]], ["skill_conflict"] * 2)
        self.assertEqual(installer._inventory(self.root), before)

    def test_a_failed_replacement_keeps_the_earlier_skill(self):
        target = self.earlier(); before = installer._inventory(self.root); publish = installer._publish_stage

        def refuse(stage, place):
            if place == target and stage.name != "baton-flow": raise OSError("fixture")
            publish(stage, place)
        with patch.object(installer, "_publish_stage", side_effect=refuse), self.assertRaises(OSError):
            installer.install(SOURCE, self.root, "claude")
        self.assertEqual(installer._inventory(self.root), before)
        with patch.object(installer, "_publish_stage", side_effect=OSError("fixture")), patch("runpy.run_path", return_value={"install": installer.install}):
            self.assertEqual([row["status"] for row in skills.update_own(self.root)["skills"]], ["skill_update_failed"])
        self.assertEqual(installer._inventory(self.root), before)

        def taken(stage, place):  # another program puts a folder there in between
            if place == target:
                target.mkdir(exist_ok=True); (target / "other.md").write_text("another program", encoding="utf-8"); raise OSError("fixture")
            publish(stage, place)
        with patch.object(installer, "_publish_stage", side_effect=taken), self.assertRaisesRegex(ValueError, "earlier_skill_kept_at:") as caught:
            installer.install(SOURCE, self.root, "claude")
        kept = Path(str(caught.exception).split(":", 1)[1])
        self.assertEqual((kept / "SKILL.md").read_text(encoding="utf-8"), "the text of an earlier version")
        self.assertEqual([path.name for path in target.iterdir()], ["other.md"])

    def test_an_old_copy_that_stays_stops_nothing(self):
        self.earlier(); remove = shutil.rmtree
        with patch.object(installer.shutil, "rmtree", side_effect=lambda path, *a, **k: None if "-old-" in str(path) else remove(path, *a, **k)):
            self.assertEqual(installer.install(SOURCE, self.root, "claude")["status"], "updated")
        self.assertEqual(skills.unapproved(self.root), [])

    def test_git_copy(self):
        (self.root / "base.txt").write_text("a\n", encoding="utf-8")
        commit_fixture(self.root, ("user.name", "Offline test"), ("user.email", "offline@example.invalid"), ("core.autocrlf", "true"))
        installer.install(SOURCE, self.root, "claude")
        self.skill("other", place=".agents/skills"); skills.keep_line_endings(self.root)
        git(self.root, "add", "."); git(self.root, "commit", "-m", "skills")
        copy = self.base / "copy"; git(self.root, "worktree", "add", "--detach", str(copy))
        for place in (".claude/skills", ".agents/skills"): self.assertEqual(installer._inventory(copy / place), installer._inventory(self.root / place))
        self.assertEqual(skills.unapproved(copy), ["other"])

    def test_output(self):
        value = {"objective": "한글 – é ✅ 🎉"}
        for page in ("cp949", "cp1252", "utf-8"):
            out = io.TextIOWrapper(io.BytesIO(), encoding=page)
            with contextlib.redirect_stdout(out), patch("baton.managed_cli.main", side_effect=lambda argv: print(json.dumps(value, ensure_ascii=False))):
                main(["status"])
            out.flush()
            self.assertEqual(json.loads(out.buffer.getvalue().decode(page)), value, page)


if __name__ == "__main__":
    import unittest
    unittest.main()
