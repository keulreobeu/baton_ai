"""Lounge project registry and settings (ADR D4/D5).

Rows live in ``BATON_HOME/lounge/lounge.sqlite3`` and are keyed by a random permanent project
ID created at first registration; the path is never the key.  Each row records the
normalised real worktree root, the filesystem identity (volume + file id) and the absolute
``--git-dir``/``--git-common-dir``.  Settings, requests and history are keyed by project ID.
"""
from __future__ import annotations

import json
import os
import sqlite3
import stat
import subprocess
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

ACTIVE, RECONNECT, UNKNOWN, ARCHIVED = "active", "reconnect_required", "identity_unknown", "archived"
BROWSE_LIMIT = 500
NAME_LIMIT = 260
GIT_TIMEOUT = 15
SOURCE_MISSING = "원본 Task 저장소 없음"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  project_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  root TEXT NOT NULL,
  fs_identity TEXT,
  git_dir TEXT NOT NULL,
  git_common_dir TEXT NOT NULL,
  git_dir_id TEXT,
  git_common_id TEXT,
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
  source_identity TEXT,
  source_git_dir_id TEXT,
  source_git_common_id TEXT
);
"""


class ProjectError(Exception):
    """Fixed registry error code; never carries a path or raw exception."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _git_run(root: str, *args: str) -> list[str]:
    try:
        done = subprocess.run(["git", "-C", root, *args], capture_output=True, timeout=GIT_TIMEOUT,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        raise ProjectError("git_unavailable") from None
    if done.returncode != 0:
        raise ProjectError("not_git_worktree")
    return os.fsdecode(done.stdout).splitlines()


def normalise(path: Path | str) -> str:
    return os.path.normcase(str(Path(path).resolve(strict=True)))


def is_link(path: str) -> bool:
    try:
        info = os.lstat(path)
    except OSError:
        return False
    attributes = getattr(info, "st_file_attributes", 0)
    return stat.S_ISLNK(info.st_mode) or bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def has_link(path: Path) -> bool:
    """True when the path itself or any ancestor up to its anchor is a link or reparse point.

    Browse and the default folder use the path as given (ADR D5), so a junction anywhere in it
    would redirect the listing; registration resolves aliases through Git instead (P4).
    """
    current = Path(os.path.abspath(path))
    while True:
        if is_link(str(current)):
            return True
        parent = current.parent
        if parent == current:
            return False
        current = parent


def validate_input(value: object) -> Path:
    if not isinstance(value, str) or not value.strip() or "\0" in value or len(value) > 1024:
        raise ProjectError("path_invalid")
    path = Path(value.strip())
    if not path.is_absolute():
        raise ProjectError("path_invalid")
    try:
        if not path.exists():
            raise ProjectError("path_not_found")
        if not path.is_dir():
            raise ProjectError("path_not_directory")
    except OSError:
        raise ProjectError("path_invalid") from None
    return path


class Registry:
    def __init__(self, lounge_dir: Path, *, git=_git_run, stat_fn=os.stat, clock=time.time):
        self.path = Path(lounge_dir) / "lounge.sqlite3"
        self.git = git
        self.stat_fn = stat_fn
        self.clock = clock
        with self._connect() as db:
            db.executescript(_SCHEMA)
        # Do not retrospectively attribute old requests to today's repository.
        with self._write() as db:
            for table, fields in (("projects", ("git_dir_id", "git_common_id")),
                                  ("requests", ("source_identity", "source_git_dir_id", "source_git_common_id"))):
                existing = {col["name"] for col in db.execute(f"PRAGMA table_info({table})")}
                for field in fields:
                    if field not in existing:
                        db.execute(f"ALTER TABLE {table} ADD COLUMN {field} TEXT")

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def _write(self):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    # --- identity ----------------------------------------------------------------------
    def inspect(self, value: object) -> dict:
        """Validate a user path and return the worktree root and its identities."""
        path = validate_input(value)
        lines = self.git(str(path), "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-dir",
                         "--git-common-dir")
        if len(lines) != 3 or not all(lines):
            raise ProjectError("not_git_worktree")
        try:
            root = normalise(lines[0])
            git_dir = normalise(lines[1])
            common = normalise(lines[2])
        except OSError:
            raise ProjectError("not_git_worktree") from None
        return {"root": root, "name": Path(lines[0]).name or root, "fs_identity": self._fs_identity(root),
                "git_dir": git_dir, "git_common_dir": common, "git_dir_id": self._fs_identity(git_dir),
                "git_common_id": self._fs_identity(common)}

    def _fs_identity(self, root: str) -> str | None:
        try:
            info = self.stat_fn(root)
        except OSError:
            return None
        if not info.st_ino:
            return None
        return f"{info.st_dev}:{info.st_ino}"

    @staticmethod
    def _identity(row):
        # Physical directory IDs survive a verified rename, including .git within the root.
        return row["fs_identity"], row["git_dir_id"], row["git_common_id"]

    @classmethod
    def _same_identity(cls, row, found: dict) -> bool:
        identity = cls._identity(found)
        return all(identity) and cls._identity(row) == identity

    @classmethod
    def _possible_same_path(cls, row, found: dict) -> bool:
        if all(cls._identity(row)):
            return cls._same_identity(row, found)
        return (row["git_dir"] == found["git_dir"] and row["git_common_dir"] == found["git_common_dir"]
                and all(old is None or old == new for old, new in zip(cls._identity(row), cls._identity(found))))

    def _observed_state(self, row) -> str:
        """Current state of an active row from the worktree on disk (no cached decision)."""
        try:
            current = self.inspect(row["root"])
        except ProjectError:
            return RECONNECT
        if current["root"] != row["root"]:
            return RECONNECT
        if not all(self._identity(row)) or not all(self._identity(current)):
            return UNKNOWN
        return ACTIVE if self._same_identity(row, current) else RECONNECT

    def _observe(self, db, row, now: float) -> str:
        """Inside a write transaction: re-observe an active row and persist a changed state."""
        if row["state"] != ACTIVE:
            return row["state"]
        state = self._observed_state(row)
        if state != ACTIVE:
            db.execute("UPDATE projects SET state=?, revision=revision+1, observed_at=? WHERE project_id=? AND state=?",
                       (state, now, row["project_id"], ACTIVE))
        return state

    # --- registration ------------------------------------------------------------------
    def register(self, value: object) -> dict:
        now = self.clock()
        with self._write() as db:
            found = self.inspect(value)
            same_path = db.execute("SELECT * FROM projects WHERE root=? AND state!=?", (found["root"], ARCHIVED)).fetchall()
            if not all(self._identity(found)):
                if same_path:
                    db.execute("UPDATE projects SET state=?, revision=revision+1, observed_at=? "
                               "WHERE root=? AND state=?", (UNKNOWN, now, found["root"], ACTIVE))
                    return {"status": UNKNOWN, "project_id": None, "candidates": [r["project_id"] for r in same_path]}
                project_id = self._insert(db, found, UNKNOWN, now)
                return {"status": UNKNOWN, "project_id": project_id, "candidates": []}
            for row in same_path:
                if row["state"] == ACTIVE and self._same_identity(row, found):
                    db.execute("UPDATE projects SET observed_at=? WHERE project_id=?", (now, row["project_id"]))
                    return {"status": "existing", "project_id": row["project_id"]}
            candidates = []
            for row in same_path:
                if self._possible_same_path(row, found):
                    self._observe(db, row, now)
                    candidates.append(row)
                elif row["state"] != RECONNECT:
                    db.execute("UPDATE projects SET state=?, revision=revision+1, observed_at=? WHERE project_id=?",
                               (RECONNECT, now, row["project_id"]))
            if not candidates:
                # A pre-upgrade row has the worktree's physical ID but neither Git directory ID.
                # It can suggest a move. reconnect still requires confirmation for partial IDs.
                candidates = db.execute(
                    "SELECT * FROM projects WHERE root!=? AND fs_identity=? "
                    "AND (git_dir_id IS NULL OR git_dir_id=?) AND (git_common_id IS NULL OR git_common_id=?)",
                    (found["root"], *self._identity(found))).fetchall()
            if candidates:
                verified = [r for r in candidates if self._same_identity(r, found)]
                ids = [r["project_id"] for r in verified or candidates]
                if len(ids) == 1:
                    return {"status": "reconnect_suggested", "project_id": ids[0]}
                return {"status": UNKNOWN, "project_id": None, "candidates": ids}
            project_id = self._insert(db, found, ACTIVE, now)
            return {"status": "created", "project_id": project_id}

    @staticmethod
    def _insert(db, found: dict, state: str, now: float) -> str:
        project_id = str(uuid.uuid4())
        db.execute("INSERT INTO projects(project_id,name,root,fs_identity,git_dir,git_common_dir,git_dir_id,"
                   "git_common_id,state,revision,registered_at,observed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   (project_id, found["name"], found["root"], found["fs_identity"], found["git_dir"],
                    found["git_common_dir"], found["git_dir_id"], found["git_common_id"], state, 1, now, now))
        return project_id

    def reconnect(self, project_id: object, value: object, *, confirm: bool = False) -> dict:
        with self._write() as db:
            row = self._row(db, project_id)
            found = self.inspect(value)
            other = db.execute("SELECT project_id FROM projects WHERE root=? AND state=? AND project_id!=?",
                               (found["root"], ACTIVE, row["project_id"])).fetchone()
            if other is not None:
                raise ProjectError("path_in_use")
            if not all(self._identity(found)):
                if (row["state"] == UNKNOWN and row["root"] == found["root"]
                        and self._identity(row) == self._identity(found)
                        and row["git_dir"] == found["git_dir"] and row["git_common_dir"] == found["git_common_dir"]):
                    return {"status": UNKNOWN, "project_id": row["project_id"]}
                if not confirm:
                    raise ProjectError("identity_mismatch")
            elif not confirm and not self._same_identity(row, found):
                raise ProjectError("identity_mismatch")
            state = ACTIVE if all(self._identity(found)) else UNKNOWN
            db.execute("UPDATE projects SET root=?, name=?, fs_identity=?, git_dir=?, git_common_dir=?, git_dir_id=?, "
                       "git_common_id=?, state=?, revision=revision+1, observed_at=? WHERE project_id=?",
                       (found["root"], found["name"], found["fs_identity"], found["git_dir"], found["git_common_dir"],
                        found["git_dir_id"], found["git_common_id"], state, self.clock(), row["project_id"]))
        return {"status": "reconnected" if state == ACTIVE else UNKNOWN, "project_id": row["project_id"]}

    def archive(self, project_id: object) -> dict:
        with self._write() as db:
            row = self._row(db, project_id)
            if self._observe(db, row, self.clock()) == ACTIVE:
                raise ProjectError("project_active")
            db.execute("UPDATE projects SET state=?, revision=revision+1 WHERE project_id=?", (ARCHIVED, row["project_id"]))
        return {"status": ARCHIVED, "project_id": row["project_id"]}

    @staticmethod
    def _row(db, project_id: object):
        if not isinstance(project_id, str) or len(project_id) > 64:
            raise ProjectError("project_not_found")
        row = db.execute("SELECT * FROM projects WHERE project_id=?", (project_id,)).fetchone()
        if row is None:
            raise ProjectError("project_not_found")
        return row

    # --- listing and observation -------------------------------------------------------
    def list(self) -> list[dict]:
        """Observe each active row; an unreachable or replaced worktree becomes ``reconnect_required``."""
        now = self.clock()
        with self._write() as db:
            rows = db.execute("SELECT * FROM projects ORDER BY state=?, registered_at", (ARCHIVED,)).fetchall()
            for row in rows:
                self._observe(db, row, now)
            rows = db.execute("SELECT * FROM projects ORDER BY state=?, registered_at", (ARCHIVED,)).fetchall()
        return [self._public(row) for row in rows]

    @staticmethod
    def _public(row, state: str | None = None) -> dict:
        return {"project_id": row["project_id"], "name": row["name"], "path": row["root"],
                "state": state or row["state"], "revision": row["revision"]}

    def get(self, project_id: object) -> dict:
        with self._connect() as db:
            return self._public(self._row(db, project_id))

    def _active_write(self, project_id: object, action):
        """Run ``action(db, project)`` in one write transaction only if the row is still active.

        The state is re-observed from disk inside the same ``BEGIN IMMEDIATE`` transaction as
        the guarded write, so no other tab or replacement can slip between check and commit.  A
        row found replaced, missing or unidentifiable is persisted as such and the write refused.
        """
        refused, result = False, None
        with self._write() as db:
            row = self._row(db, project_id)
            if self._observe(db, row, self.clock()) != ACTIVE:
                refused = True
            else:
                result = action(db, row)
        if refused:
            raise ProjectError("project_not_active")
        return result

    def ensure_active(self, project_id: object) -> dict:
        """Execution, installation and settings writes are allowed only on active rows."""
        return self._active_write(project_id, lambda db, project: self._public(project))

    # --- settings ----------------------------------------------------------------------
    def lounge_settings(self) -> dict:
        with self._connect() as db:
            rows = {r["key"]: json.loads(r["value"]) for r in db.execute("SELECT key, value FROM lounge_settings")}
        return {"default_folder": rows.get("default_folder"), "last_selected": rows.get("last_selected")}

    def _set_lounge(self, key: str, value) -> None:
        with self._write() as db:
            db.execute("INSERT INTO lounge_settings(key,value,revision) VALUES(?,?,1) "
                       "ON CONFLICT(key) DO UPDATE SET value=excluded.value, revision=lounge_settings.revision+1",
                       (key, json.dumps(value, ensure_ascii=False)))

    # Lounge-level AI connection status (AC-05): normalised observations only, kept apart from
    # every project's author/reviewer model configuration.
    def provider_status(self) -> dict:
        with self._connect() as db:
            row = db.execute("SELECT value FROM lounge_settings WHERE key='provider_status'").fetchone()
        value = json.loads(row["value"]) if row else {}
        return value if isinstance(value, dict) else {}

    def record_provider_status(self, provider: str, observation: dict) -> None:
        with self._write() as db:
            row = db.execute("SELECT value FROM lounge_settings WHERE key='provider_status'").fetchone()
            value = json.loads(row["value"]) if row else {}
            value = value if isinstance(value, dict) else {}
            value[provider] = observation
            db.execute("INSERT INTO lounge_settings(key,value,revision) VALUES('provider_status',?,1) "
                       "ON CONFLICT(key) DO UPDATE SET value=excluded.value, revision=lounge_settings.revision+1",
                       (json.dumps(value, ensure_ascii=False),))

    def set_default_folder(self, value: object) -> dict:
        path = validate_input(value)
        if has_link(path):
            raise ProjectError("path_is_link")
        self._set_lounge("default_folder", normalise(path))
        return self.lounge_settings()

    # LOUNGE-WORK-001 AC-03: the name that `baton inbox --by` asks for, kept once for this lounge.
    def answer_name(self) -> str | None:
        with self._connect() as db:
            row = db.execute("SELECT value FROM lounge_settings WHERE key='answer_name'").fetchone()
        value = json.loads(row["value"]) if row else None
        return value if isinstance(value, str) else None

    def set_answer_name(self, value: str) -> None:
        self._set_lounge("answer_name", value)

    def select(self, project_id: object) -> dict:
        project = self.get(project_id)
        self._set_lounge("last_selected", project["project_id"])
        return project

    def project_settings(self, project_id: object) -> dict:
        with self._connect() as db:
            self._row(db, project_id)
            row = db.execute("SELECT value, revision FROM project_settings WHERE project_id=?", (project_id,)).fetchone()
        return {"value": json.loads(row["value"]) if row else {}, "revision": row["revision"] if row else 0}

    def save_project_settings(self, project_id: object, value: object) -> dict:
        if not isinstance(value, dict) or len(json.dumps(value)) > 8192:
            raise ProjectError("settings_invalid")
        encoded = json.dumps(value, ensure_ascii=False)
        self._active_write(project_id, lambda db, project: db.execute(
            "INSERT INTO project_settings(project_id,value,revision) VALUES(?,?,1) "
            "ON CONFLICT(project_id) DO UPDATE SET value=excluded.value, revision=project_settings.revision+1",
            (project["project_id"], encoded)))
        return self.project_settings(project_id)

    def update_project_setting(self, project_id: object, key: str, value) -> dict:
        """Set (``value`` not None) or clear one key of the lounge-side project settings in one
        active-row write transaction; the other keys stay as they are.  Nothing is written into
        the project folder (unit 2 keeps, e.g., the user-designated policy source here)."""
        def write(db, project):
            row = db.execute("SELECT value FROM project_settings WHERE project_id=?",
                             (project["project_id"],)).fetchone()
            current = json.loads(row["value"]) if row else {}
            current = current if isinstance(current, dict) else {}
            if value is None:
                current.pop(key, None)
            else:
                current[key] = value
            encoded = json.dumps(current, ensure_ascii=False)
            if len(encoded) > 8192:
                raise ProjectError("settings_invalid")
            db.execute("INSERT INTO project_settings(project_id,value,revision) VALUES(?,?,1) "
                       "ON CONFLICT(project_id) DO UPDATE SET value=excluded.value, revision=project_settings.revision+1",
                       (project["project_id"], encoded))
        self._active_write(project_id, write)
        return self.project_settings(project_id)

    # --- request history (ledger rows are written by unit 3; read-only here) ----------
    def record_request(self, project_id: str, request_id: str, task_id: str, kind: str, state: str) -> None:
        now = self.clock()
        self._active_write(project_id, lambda db, project: db.execute(
            "INSERT INTO requests(request_id,project_id,root,task_id,kind,state,created_at,source_identity,"
            "source_git_dir_id,source_git_common_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (request_id, project_id, project["root"], task_id, kind, state, now, *self._identity(project))))

    def _history_identity(self, root: str):
        try:
            found = self.inspect(root)
        except ProjectError:
            return None
        if found["root"] == root:
            return self._identity(found)
        return None

    def history(self, project_id: object, status_reader=None) -> dict:
        """Read-only history of exactly this project ID, whatever its state.

        The row is re-observed first (no prior list call needed).  A request whose recorded
        worktree is gone, unidentifiable or now holds another repository (path reuse) shows
        ``원본 Task 저장소 없음`` and its stored fields; it is never re-sent.
        """
        with self._write() as db:
            project = self._row(db, project_id)
            state = self._observe(db, project, self.clock())
            rows = db.execute("SELECT * FROM requests WHERE project_id=? ORDER BY created_at", (project_id,)).fetchall()
        identities = {}
        requests = []
        for row in rows:
            item = {"request_id": row["request_id"], "project_id": row["project_id"], "task_id": row["task_id"],
                    "kind": row["kind"], "state": row["state"], "last_observed": row["last_observed"],
                    "source": "observed"}
            expected = (row["source_identity"], row["source_git_dir_id"], row["source_git_common_id"])
            source_root = None
            if all(expected):
                roots = [row["root"]]
                if project["root"] != row["root"] and self._identity(project) == expected:
                    roots.append(project["root"])
                for root in roots:
                    if root not in identities:
                        identities[root] = self._history_identity(root)
                    if identities[root] == expected:
                        source_root = root
                        break
            observed = status_reader(source_root, row["task_id"]) if status_reader and source_root else None
            if source_root is None or observed == "repository_missing":
                item["source"] = "repository_missing"
                item["notice"] = SOURCE_MISSING
            elif observed is not None:
                item["last_observed"] = observed
            requests.append(item)
        return {"project": self._public(project, state), "read_only": state != ACTIVE, "requests": requests}


def browse(value: object) -> dict:
    """Read-only directory listing: names only, bounded, links shown but never followed."""
    path = validate_input(value)
    if has_link(path):
        raise ProjectError("path_is_link")
    entries, truncated = [], False
    try:
        with os.scandir(path) as iterator:
            for entry in iterator:
                try:
                    if not entry.is_dir(follow_symlinks=False) and not is_link(entry.path):
                        continue
                except OSError:
                    continue
                if len(entries) >= BROWSE_LIMIT:
                    truncated = True
                    break
                entries.append({"name": entry.name[:NAME_LIMIT], "link": is_link(entry.path)})
    except OSError:
        raise ProjectError("path_unreadable") from None
    entries.sort(key=lambda e: e["name"].lower())
    parent = str(path.parent) if path.parent != path else None
    return {"path": str(path), "parent": parent, "entries": entries, "truncated": truncated}
