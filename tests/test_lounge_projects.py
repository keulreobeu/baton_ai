"""Offline project registry cases P1–P12 (ADR D4/D5, Spec AC-03).

Every repository, worktree, junction and clone is created inside a temporary folder; the only
subprocess is local Git.  Model, installation and network calls: 0.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from baton import lounge_projects as lp

GIT_ENV = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}


# FIX-002 schema at 89e5f869, before Git directory IDs were persisted.
PREVIOUS_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  project_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  root TEXT NOT NULL,
  fs_identity TEXT,
  git_dir TEXT NOT NULL,
  git_common_dir TEXT NOT NULL,
  state TEXT NOT NULL,
  revision INTEGER NOT NULL DEFAULT 1,
  registered_at REAL NOT NULL,
  observed_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS project_settings (
  project_id TEXT PRIMARY KEY REFERENCES projects(project_id),
  value TEXT NOT NULL,
  revision INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS lounge_settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  revision INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS requests (
  request_id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL REFERENCES projects(project_id),
  root TEXT NOT NULL,
  task_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  state TEXT NOT NULL,
  last_observed TEXT,
  created_at REAL NOT NULL,
  source_identity TEXT
);
"""


def git(*args, cwd=None):
    subprocess.run(["git", "-c", "user.name=lounge-test", "-c", "user.email=lounge@example.invalid",
                    "-c", "init.defaultBranch=main", *args], cwd=cwd, check=True, capture_output=True,
                   env=GIT_ENV, timeout=60)


def make_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    git("init", "-q", str(path))
    git("commit", "-q", "--allow-empty", "-m", "init", cwd=path)
    return path


def query(registry: lp.Registry, sql: str) -> list[tuple]:
    db = sqlite3.connect(registry.path)
    try:
        return db.execute(sql).fetchall()
    finally:
        db.close()


def rows(registry: lp.Registry) -> list[tuple]:
    return query(registry, "SELECT project_id, root, state, fs_identity, git_dir FROM projects ORDER BY project_id")


class ProjectRegistryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="lounge-projects-")
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)
        self.lounge = self.tmp / "BATON 홈" / "lounge"
        self.lounge.mkdir(parents=True)
        self.registry = lp.Registry(self.lounge)

    def test_registration_of_moved_previous_schema_project_requires_confirmation(self):
        for count in (1, 2):
            with self.subTest(candidates=count):
                directory = self.tmp / f"previous-{count}"
                directory.mkdir()
                repo = make_repo(directory / "original")
                known = self.registry.inspect(str(repo))
                old_ids = [f"project-{i}" for i in range(count)]
                with closing(sqlite3.connect(directory / "lounge.sqlite3")) as db:
                    db.executescript(PREVIOUS_SCHEMA)
                    for index, project in enumerate(old_ids):
                        old = repo if index == 0 else directory / "earlier name"
                        db.execute("INSERT INTO projects VALUES (?,?,?,?,?,?,?,?,?,?)", (
                            project, old.name, os.path.normcase(str(old)), known["fs_identity"],
                            os.path.normcase(str(old / ".git")), os.path.normcase(str(old / ".git")),
                            lp.ACTIVE if index == 0 else lp.RECONNECT, 1, 0, 0))
                    db.execute("INSERT INTO project_settings VALUES (?, ?, 1)", (old_ids[0], '{"old":true}'))
                    db.execute("INSERT INTO requests VALUES (?,?,?,?,?,?,?,?,?)", (
                        "old", old_ids[0], known["root"], "T", "query", "done", "retained", 0, known["fs_identity"]))
                    db.commit()
                moved = repo.rename(directory / "new name")
                upgraded = lp.Registry(directory)
                result = upgraded.register(str(moved))
                if count == 1:
                    self.assertEqual(result, {"status": "reconnect_suggested", "project_id": old_ids[0]})
                else:
                    self.assertEqual(result["status"], lp.UNKNOWN)
                    self.assertIsNone(result["project_id"])
                    self.assertCountEqual(result["candidates"], old_ids)
                self.assertEqual(len(rows(upgraded)), count)
                separate = make_repo(repo)
                self.assertEqual(upgraded.register(str(separate))["status"], "created")
                with self.assertRaisesRegex(lp.ProjectError, "identity_mismatch"):
                    upgraded.reconnect(old_ids[0], str(moved))
                upgraded.reconnect(old_ids[0], str(moved), confirm=True)
                self.assertEqual(upgraded.register(str(moved)), {"status": "existing", "project_id": old_ids[0]})
                self.assertEqual(upgraded.project_settings(old_ids[0])["value"], {"old": True})
                [history] = upgraded.history(old_ids[0])["requests"]
                self.assertEqual((history["project_id"], history["source"], history["last_observed"]),
                                 (old_ids[0], "repository_missing", "retained"))
                self.assertEqual(len(rows(upgraded)), count + 1)

    def test_register_only_identity_outage_requires_reconnection_after_recovery(self):
        repo = make_repo(self.tmp / "intermittent")
        project = self.registry.register(str(repo))["project_id"]
        with mock.patch.object(self.registry, "_fs_identity", return_value=None):
            result = self.registry.register(str(repo))
        self.assertEqual(result, {"status": lp.UNKNOWN, "project_id": None, "candidates": [project]})
        reopened = lp.Registry(self.lounge)
        self.assertEqual(query(reopened, "SELECT project_id, state FROM projects"), [(project, lp.UNKNOWN)])
        self.assertEqual(reopened.register(str(repo)), {"status": "reconnect_suggested", "project_id": project})
        with self.assertRaisesRegex(lp.ProjectError, "project_not_active"):
            reopened.save_project_settings(project, {"invalid": True})
        self.assertEqual([r[0] for r in rows(reopened)], [project])
        self.assertEqual(reopened.project_settings(project)["value"], {})
        reopened.reconnect(project, str(repo), confirm=True)
        reopened.save_project_settings(project, {"recovered": True})
        self.assertEqual(reopened.project_settings(project)["value"], {"recovered": True})

    def test_same_path_registration_defers_to_original_row_when_identity_recovers(self):
        for cause in ("unreachable", "unreadable", "initially unknown", "upgraded row"):
            with self.subTest(cause=cause):
                repo = make_repo(self.tmp / cause)
                if cause == "initially unknown":
                    with mock.patch.object(self.registry, "_fs_identity", return_value=None):
                        original = self.registry.register(str(repo))["project_id"]
                else:
                    original = self.registry.register(str(repo))["project_id"]
                    if cause == "upgraded row":
                        with self.registry._write() as db:
                            db.execute("ALTER TABLE projects DROP COLUMN git_dir_id")
                            db.execute("ALTER TABLE projects DROP COLUMN git_common_id")
                        self.registry = lp.Registry(self.lounge)
                    elif cause == "unreachable":
                        hidden = repo.rename(self.tmp / "temporarily moved")
                        self.registry.list()
                        hidden.rename(repo)
                    else:
                        with mock.patch.object(self.registry, "_fs_identity", return_value=None):
                            self.registry.list()
                result = self.registry.register(str(repo))
                self.assertEqual(result, {"status": "reconnect_suggested", "project_id": original})
                self.assertEqual([p["project_id"] for p in self.registry.list() if p["path"] == lp.normalise(repo)], [original])
                with self.assertRaisesRegex(lp.ProjectError, "project_not_active"):
                    self.registry.save_project_settings(original, {})
                if cause in ("initially unknown", "upgraded row"):
                    with self.assertRaisesRegex(lp.ProjectError, "identity_mismatch"):
                        self.registry.reconnect(original, str(repo))
                self.registry.reconnect(original, str(repo), confirm=True)
                self.assertEqual(self.registry.register(str(repo)), {"status": "existing", "project_id": original})

    def test_returned_original_can_reconnect_after_replacement_leaves_its_path(self):
        path = make_repo(self.tmp / "reused")
        original = self.registry.register(str(path))["project_id"]
        away = path.rename(self.tmp / "original")
        make_repo(path)
        replacement = self.registry.register(str(path))["project_id"]
        self.assertNotEqual(original, replacement)
        path.rename(self.tmp / "replacement")
        away.rename(path)
        self.assertEqual(self.registry.register(str(path)), {"status": "reconnect_suggested", "project_id": original})
        self.assertEqual(self.registry.get(replacement)["state"], lp.RECONNECT)
        self.registry.reconnect(original, str(path))
        self.assertEqual(self.registry.get(original)["state"], lp.ACTIVE)

    def test_unresolved_reconnect_and_archive_without_refresh(self):
        repo = make_repo(self.tmp / "unknown")
        with mock.patch.object(self.registry, "_fs_identity", return_value=None):
            project = self.registry.register(str(repo))["project_id"]
            self.registry.reconnect(project, str(repo))
            self.assertEqual(self.registry.get(project)["state"], lp.UNKNOWN)
            with self.assertRaisesRegex(lp.ProjectError, "project_not_active"):
                self.registry.save_project_settings(project, {"test": True})
        with self.assertRaisesRegex(lp.ProjectError, "identity_mismatch"):
            self.registry.reconnect(project, str(repo))
        self.registry.reconnect(project, str(repo), confirm=True)
        self.assertEqual(self.registry.get(project)["state"], lp.ACTIVE)

        active_repo = make_repo(self.tmp / "active")
        active = self.registry.register(str(active_repo))["project_id"]
        active_repo.rename(self.tmp / "moved")
        inspect = self.registry.inspect
        def verify_write_lock(value):
            with closing(sqlite3.connect(self.registry.path, timeout=0)) as competing:
                with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                    competing.execute("BEGIN IMMEDIATE")
            return inspect(value)
        with mock.patch.object(self.registry, "inspect", side_effect=verify_write_lock) as observe:
            self.assertEqual(self.registry.archive(active)["status"], lp.ARCHIVED)
            observe.assert_called_once()

    def test_p1_new_home_lists_nothing_without_subprocesses(self):
        empty = self.tmp / "빈 홈"
        empty.mkdir()
        registry = lp.Registry(empty)
        with mock.patch("subprocess.run") as run, mock.patch("subprocess.Popen") as popen:
            self.assertEqual(registry.list(), [])
            self.assertEqual(registry.lounge_settings(), {"default_folder": None, "last_selected": None})
        self.assertEqual((run.call_count, popen.call_count), (0, 0))

    def test_p2_korean_and_space_path_round_trip(self):
        repo = make_repo(self.tmp / "작업 폴더" / "내 프로젝트")
        created = self.registry.register(str(repo))
        self.assertEqual(created["status"], "created")
        [project] = self.registry.list()
        self.assertEqual(project["path"], os.path.normcase(str(repo.resolve())))
        self.assertEqual(project["name"], "내 프로젝트")
        self.assertEqual(self.registry.get(created["project_id"]), project)

    def test_p3_same_name_in_different_parents(self):
        first = make_repo(self.tmp / "a" / "app")
        second = make_repo(self.tmp / "b" / "app")
        ids = {self.registry.register(str(first))["project_id"], self.registry.register(str(second))["project_id"]}
        self.assertEqual(len(ids), 2)
        self.assertEqual({p["path"] for p in self.registry.list()},
                         {os.path.normcase(str(first.resolve())), os.path.normcase(str(second.resolve()))})

    def test_p4_aliases_of_the_same_worktree_share_one_id(self):
        repo = make_repo(self.tmp / "Alias Repo")
        (repo / "하위 폴더").mkdir()
        project_id = self.registry.register(str(repo))["project_id"]
        alias = self.tmp / "junction alias"
        import _winapi
        _winapi.CreateJunction(str(repo), str(alias))
        for variant in (str(repo).upper(), str(repo) + "\\", str(repo / "하위 폴더"), str(alias)):
            with self.subTest(variant=variant):
                result = self.registry.register(variant)
                self.assertEqual((result["status"], result["project_id"]), ("existing", project_id))
        self.assertEqual(len(rows(self.registry)), 1)

    def test_p5_two_worktrees_of_one_repository_are_distinct(self):
        repo = make_repo(self.tmp / "main repo")
        second = self.tmp / "second worktree"
        git("worktree", "add", "-q", "-b", "other", str(second), cwd=repo)
        first_id = self.registry.register(str(repo))["project_id"]
        second_id = self.registry.register(str(second))["project_id"]
        self.assertNotEqual(first_id, second_id)

    def test_p6_settings_and_selection_survive_a_new_server(self):
        repo = make_repo(self.tmp / "keep")
        folder = self.tmp / "기본 작업"
        folder.mkdir()
        project_id = self.registry.register(str(repo))["project_id"]
        self.registry.set_default_folder(str(folder))
        self.registry.select(project_id)
        before = rows(self.registry)
        restarted = lp.Registry(self.lounge)
        self.assertEqual(restarted.lounge_settings(),
                         {"default_folder": os.path.normcase(str(folder.resolve())), "last_selected": project_id})
        self.assertEqual(rows(restarted), before)

    def test_p7_moved_project_keeps_its_row_until_confirmed_reconnect(self):
        repo = make_repo(self.tmp / "before move")
        other = make_repo(self.tmp / "other active")
        project_id = self.registry.register(str(repo))["project_id"]
        other_id = self.registry.register(str(other))["project_id"]
        moved = self.tmp / "after move"
        repo.rename(moved)
        states = {p["project_id"]: p["state"] for p in self.registry.list()}
        self.assertEqual(states[project_id], lp.RECONNECT)
        suggestion = self.registry.register(str(moved))
        self.assertEqual(suggestion, {"status": "reconnect_suggested", "project_id": project_id})
        with self.assertRaises(lp.ProjectError) as raised:
            self.registry.reconnect(project_id, str(other))
        self.assertEqual(raised.exception.code, "path_in_use")
        self.assertEqual(self.registry.reconnect(project_id, str(moved))["project_id"], project_id)
        project = self.registry.get(project_id)
        self.assertEqual((project["state"], project["path"]), (lp.ACTIVE, os.path.normcase(str(moved.resolve()))))
        self.assertEqual(self.registry.get(other_id)["state"], lp.ACTIVE)

    def test_p8_rejected_inputs_leave_the_registry_unchanged(self):
        plain = self.tmp / "plain folder"
        plain.mkdir()
        file = self.tmp / "file.txt"
        file.write_text("x", encoding="utf-8")
        cases = {str(plain): "not_git_worktree", str(file): "path_not_directory",
                 str(self.tmp / "missing"): "path_not_found", str(plain) + "\0x": "path_invalid",
                 "relative\\path": "path_invalid", "": "path_invalid", None: "path_invalid"}
        before = rows(self.registry)
        for value, code in cases.items():
            with self.subTest(value=value):
                with self.assertRaises(lp.ProjectError) as raised:
                    self.registry.register(value)
                self.assertEqual(raised.exception.code, code)
        self.assertEqual(rows(self.registry), before)

    def test_p9_path_reuse_keeps_ids_and_settings_apart(self):
        x, y = self.tmp / "X", self.tmp / "Y"
        a = make_repo(x)
        a_id = self.registry.register(str(a))["project_id"]
        self.registry.save_project_settings(a_id, {"preset": "A"})
        x.rename(y)
        b = make_repo(x)
        b_id = self.registry.register(str(b))["project_id"]
        self.assertNotEqual(a_id, b_id)
        self.assertEqual(self.registry.get(a_id)["state"], lp.RECONNECT)
        self.assertEqual(self.registry.project_settings(b_id)["value"], {})
        with self.assertRaises(lp.ProjectError):
            self.registry.save_project_settings(a_id, {"preset": "changed"})
        self.registry.reconnect(a_id, str(y))
        self.assertEqual(self.registry.get(a_id)["state"], lp.ACTIVE)
        self.assertEqual(self.registry.project_settings(a_id)["value"], {"preset": "A"})
        self.registry.save_project_settings(b_id, {"preset": "B"})
        self.assertEqual(self.registry.project_settings(a_id)["value"], {"preset": "A"})

    def test_p10_unreadable_identity_is_never_merged(self):
        repo = make_repo(self.tmp / "identity")
        project_id = self.registry.register(str(repo))["project_id"]

        def no_inode(path):
            real = os.stat(path)
            return os.stat_result((real.st_mode, 0, real.st_dev, real.st_nlink, real.st_uid, real.st_gid,
                                   real.st_size, int(real.st_atime), int(real.st_mtime), int(real.st_ctime)))
        blind = lp.Registry(self.lounge, stat_fn=no_inode)
        before = rows(blind)
        result = blind.register(str(repo))
        self.assertEqual(result["status"], lp.UNKNOWN)
        self.assertIsNone(result["project_id"])
        self.assertEqual(result["candidates"], [project_id])
        [(pid, root, _, identity, git_dir)] = before
        self.assertEqual(rows(blind), [(pid, root, lp.UNKNOWN, identity, git_dir)])
        elsewhere = make_repo(self.tmp / "identity elsewhere")
        created = blind.register(str(elsewhere))
        self.assertEqual(created["status"], lp.UNKNOWN)
        self.assertEqual(blind.get(created["project_id"])["state"], lp.UNKNOWN)

    def test_p11_reclone_at_the_same_path_gets_a_new_id_and_history_stays(self):
        source = make_repo(self.tmp / "source")
        x = self.tmp / "clone X"
        git("clone", "-q", str(source), str(x))
        a_id = self.registry.register(str(x))["project_id"]
        self.registry.record_request(a_id, "req-a", "LOUNGE-req-a", "query", "submitted")
        shutil.rmtree(x, onerror=lambda f, p, e: (os.chmod(p, 0o700), f(p)))
        git("clone", "-q", str(source), str(x))
        b_id = self.registry.register(str(x))["project_id"]
        self.assertNotEqual(a_id, b_id)
        self.assertEqual(self.registry.get(a_id)["state"], lp.RECONNECT)
        self.registry.record_request(b_id, "req-b", "LOUNGE-req-b", "query", "submitted")
        self.assertEqual([r["request_id"] for r in self.registry.history(a_id)["requests"]], ["req-a"])
        self.assertEqual([r["request_id"] for r in self.registry.history(b_id)["requests"]], ["req-b"])
        for action in (lambda: self.registry.record_request(a_id, "req-c", "LOUNGE-req-c", "run", "submitting"),
                       lambda: self.registry.save_project_settings(a_id, {"x": 1}),
                       lambda: self.registry.ensure_active(a_id)):
            with self.assertRaises(lp.ProjectError) as raised:
                action()
            self.assertEqual(raised.exception.code, "project_not_active")
        self.assertEqual([r["request_id"] for r in self.registry.history(a_id)["requests"]], ["req-a"])

    def test_p12_missing_source_repository_is_shown_not_resent(self):
        repo = make_repo(self.tmp / "gone")
        project_id = self.registry.register(str(repo))["project_id"]
        self.registry.record_request(project_id, "req-1", "LOUNGE-req-1", "query", "submitted")
        calls = []

        def status(root, task_id):
            calls.append(task_id)
            return "repository_missing"
        [item] = self.registry.history(project_id, status)["requests"]
        self.assertEqual(item["notice"], "원본 Task 저장소 없음")
        self.assertEqual((item["task_id"], item["kind"], item["state"]), ("LOUNGE-req-1", "query", "submitted"))
        self.assertEqual(calls, ["LOUNGE-req-1"])
        shutil.rmtree(repo, onerror=lambda f, p, e: (os.chmod(p, 0o700), f(p)))
        [offline] = self.registry.history(project_id)["requests"]
        self.assertEqual(offline["source"], "repository_missing")
        self.assertEqual(query(self.registry, "SELECT COUNT(*) FROM requests"), [(1,)])

    # --- corrective findings 2 and 10 (TASK-LOUNGE-WEB-UNIT1-FIX-001) ----------------------
    def test_p13_write_entry_points_observe_replacement_missing_and_unknown_without_list(self):
        """Settings and request writes re-observe the worktree themselves: no list() first."""
        for case in ("replaced", "missing", "unknown"):
            with self.subTest(case=case):
                registry = lp.Registry(self.lounge)
                x = self.tmp / f"{case} X"
                a = make_repo(x)
                a_id = registry.register(str(a))["project_id"]
                registry.save_project_settings(a_id, {"preset": "A"})
                registry.record_request(a_id, f"req-{case}", f"LOUNGE-{case}", "query", "submitted")
                expected = lp.RECONNECT
                if case == "replaced":
                    x.rename(self.tmp / f"{case} Y")
                    make_repo(x)
                elif case == "missing":
                    shutil.rmtree(x, onerror=lambda f, p, e: (os.chmod(p, 0o700), f(p)))
                else:
                    real = os.stat

                    def no_inode(path):
                        found = real(path)
                        if os.path.normcase(str(path)) != os.path.normcase(str(x.resolve())):
                            return found
                        return os.stat_result((found.st_mode, 0, found.st_dev, found.st_nlink, found.st_uid,
                                               found.st_gid, found.st_size, int(found.st_atime), int(found.st_mtime),
                                               int(found.st_ctime)))
                    registry = lp.Registry(self.lounge, stat_fn=no_inode)
                    expected = lp.UNKNOWN
                for action in (lambda: registry.save_project_settings(a_id, {"preset": "changed"}),
                               lambda: registry.record_request(a_id, f"req-{case}-2", "LOUNGE-2", "run", "submitting")):
                    with self.assertRaises(lp.ProjectError) as raised:
                        action()
                    self.assertEqual(raised.exception.code, "project_not_active")
                self.assertEqual(registry.get(a_id)["state"], expected)
                self.assertEqual(registry.project_settings(a_id)["value"], {"preset": "A"})
                history = registry.history(a_id)
                self.assertTrue(history["read_only"])
                self.assertEqual([(r["request_id"], r["source"]) for r in history["requests"]],
                                 [(f"req-{case}", "repository_missing")])

    def test_p14_state_check_and_write_share_one_transaction(self):
        """While the guarded write re-observes the worktree, no other connection can change the row."""
        repo = make_repo(self.tmp / "tx")
        project_id = self.registry.register(str(repo))["project_id"]
        attempts = []

        def git_during_check(root, *args):
            other = sqlite3.connect(self.registry.path, timeout=0)
            try:
                other.execute("UPDATE projects SET state='reconnect_required' WHERE project_id=?", (project_id,))
                attempts.append("written")
            except sqlite3.OperationalError:
                attempts.append("locked")
            finally:
                other.close()
            return lp._git_run(root, *args)
        self.registry.git = git_during_check
        result = self.registry.save_project_settings(project_id, {"preset": "kept"})
        self.assertEqual(attempts, ["locked"])
        self.assertEqual(result["value"], {"preset": "kept"})
        self.assertEqual(self.registry.get(project_id)["state"], lp.ACTIVE)

    def test_p15_history_after_path_reuse_shows_missing_source_for_the_old_id(self):
        """B occupies A's old path: A's request is not "observed" through B (no status reader)."""
        x = self.tmp / "reuse X"
        a = make_repo(x)
        a_id = self.registry.register(str(a))["project_id"]
        self.registry.record_request(a_id, "req-a", "LOUNGE-a", "query", "done")
        x.rename(self.tmp / "reuse Y")
        make_repo(x)
        b_id = self.registry.register(str(x))["project_id"]
        self.registry.record_request(b_id, "req-b", "LOUNGE-b", "query", "done")
        read = []
        a_history = self.registry.history(a_id, lambda root, task: read.append(task) or "seen")
        self.assertEqual(a_history["project"]["project_id"], a_id)
        self.assertEqual([(r["request_id"], r["source"], r.get("notice")) for r in a_history["requests"]],
                         [("req-a", "repository_missing", lp.SOURCE_MISSING)])
        b_history = self.registry.history(b_id, lambda root, task: read.append(task) or "seen")
        self.assertEqual([(r["request_id"], r["source"], r["last_observed"]) for r in b_history["requests"]],
                         [("req-b", "observed", "seen")])
        self.assertEqual(read, ["LOUNGE-b"])
        self.assertFalse(b_history["read_only"])

    def test_browse_and_default_folder_refuse_any_reparse_ancestor(self):
        import _winapi
        real = self.tmp / "실제 폴더"
        (real / "아래" / "더 아래").mkdir(parents=True)
        junction = self.tmp / "연결 폴더"
        _winapi.CreateJunction(str(real), str(junction))
        for target in (junction / "아래", junction / "아래" / "더 아래"):
            with self.subTest(target=target.name):
                for action in (lambda: lp.browse(str(target)), lambda: self.registry.set_default_folder(str(target))):
                    with self.assertRaises(lp.ProjectError) as raised:
                        action()
                    self.assertEqual(raised.exception.code, "path_is_link")
        self.assertIsNone(self.registry.lounge_settings()["default_folder"])
        self.assertEqual([e["name"] for e in lp.browse(str(real / "아래"))["entries"]], ["더 아래"])
        self.registry.set_default_folder(str(real / "아래"))
        # A valid junction alias still registers as the same project (P4 is unchanged).
        repo = make_repo(real / "저장소")
        first = self.registry.register(str(repo))
        alias = self.registry.register(str(junction / "저장소"))
        self.assertEqual((alias["status"], alias["project_id"]), ("existing", first["project_id"]))

    def test_browse_lists_names_only_and_never_follows_links(self):
        root = self.tmp / "찾아보기"
        (root / "b 폴더").mkdir(parents=True)
        (root / "a").mkdir()
        (root / "file.txt").write_text("x", encoding="utf-8")
        import _winapi
        _winapi.CreateJunction(str(root / "a"), str(root / "link"))
        listing = lp.browse(str(root))
        self.assertEqual([(e["name"], e["link"]) for e in listing["entries"]], [("a", False), ("b 폴더", False),
                                                                                ("link", True)])
        with self.assertRaises(lp.ProjectError) as raised:
            lp.browse(str(root / "link"))
        self.assertEqual(raised.exception.code, "path_is_link")


if __name__ == "__main__":
    unittest.main()
