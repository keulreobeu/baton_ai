"""Local, scope-bound commits after validation. Never push, merge or change user index."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .contracts import HarnessError, SECRET, SENSITIVE_FIELDS, canonical_path, digest, identifier, safe
from .isolation import check_scope, git, git_names, snapshot


# Python is judged by the AST below: URL text in code is usually a template or fixture.
# Template values such as {token}, ${TOKEN}, <token> and %s are placeholders, not secrets.
# Other percent values stay scanned: %61bc is an encoded credential.
URL_SECRET = re.compile(r"(?:[?&]|&amp;|%3f|%26)(?:(?:(?:access|refresh|id)[_-]?)?token|api[_-]?key|password|authorization|secret)(?:=|%3d)(?![{$<]|%\(|%[sd](?![0-9A-Za-z]))[^&#\s\"']+", re.I)


def eligible_paths(paths):
    forbidden = {".git", ".aws", ".ssh", ".local_runtime", "data", "raw", "logs", "credentials", "keys", "secrets", "vault", "node_modules", ".venv", "__pycache__"}
    extensions = {".sqlite", ".sqlite3", ".db", ".zip", ".xlsx", ".xls", ".pem", ".key", ".log", ".pyc"}
    for name in paths:
        p = Path(name)
        if p.is_absolute() or ".." in p.parts or any(part.lower() in forbidden or part.lower().startswith(".env") for part in p.parts) or p.suffix.lower() in extensions:
            raise HarnessError("sensitive_commit_path")
    return sorted(paths)


def scan_content(content, name=""):
    if len(content) > 5_000_000: raise HarnessError("commit_file_too_large")
    text = content.decode("utf-8", errors="replace")
    if Path(name).suffix.lower() == ".py":
        import ast
        try: tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):  # not readable as Python, or nested too deeply
            if SECRET.search(text): raise HarnessError("secret_in_commit")
        else:
            for node in ast.walk(tree):
                pairs = []
                if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    for target in targets:
                        field = (target.id if isinstance(target, ast.Name) else target.attr if isinstance(target, ast.Attribute)
                                 else target.slice.value if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant) else None)
                        pairs.append((field, node.value))
                elif isinstance(node, ast.keyword): pairs = [(node.arg, node.value)]
                elif isinstance(node, ast.Dict): pairs = [(getattr(k, "value", None), v) for k, v in zip(node.keys, node.values)]
                if any(isinstance(k, str) and k.casefold() in SENSITIVE_FIELDS and isinstance(v, ast.Constant) and isinstance(v.value, str) and v.value for k, v in pairs):
                    raise HarnessError("secret_in_commit")
    else:
        # File scanning has its own 5MB limit above. LLM safe(payload)'s 128KB
        # serialized-request cap must not reject ordinary large registry files.
        if SECRET.search(text) or URL_SECRET.search(text): raise HarnessError("secret_in_commit")
    if re.search(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", text):
        raise HarnessError("secret_in_commit")
    tokens = re.findall(r"\b(?:sk-[A-Za-z0-9_-]{24,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16})", text)
    if tokens:
        raise HarnessError("secret_in_commit")


def _sync_entries(root):
    """The index becomes the new HEAD; every caller has checked that it holds nothing else."""
    git(root, "reset", "--quiet")  # keeps a sparse checkout, which read-tree would not


def _command(root, args, env=None):
    try: result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=60, env=env)
    except (OSError, subprocess.SubprocessError): raise HarnessError("autocommit_git_failed") from None
    if result.returncode: raise HarnessError("autocommit_git_failed")
    return result.stdout.decode("utf-8", errors="replace").strip()


def _receipt(task_id, base, files): return digest({"task": task_id, "base": base, "files": files})


def own_commit(root, name, task_id, base, files):
    """Whether `name` is a commit of exactly these files of this Task on `base`.

    A test could have written the message, so the content decides: the changed names and the bytes of each file.
    """
    from .auto_review import _raw
    if ("Harness-Receipt: " + _receipt(task_id, base, files) not in git(root, "show", "-s", "--format=%B", name).splitlines()
            or git(root, "rev-parse", name + "^@").split() != [base]): return False
    raw = _raw(root, "diff-tree", "-r", "-z", "--no-renames", base, name).split(b"\0")
    found = {}
    for head, path in zip(raw[::2], raw[1::2]):
        _, mode, _, blob, _ = head.decode("ascii").split()
        try: found[canonical_path(Path(root), path.decode("utf-8"))] = (mode, blob)
        except (HarnessError, UnicodeDecodeError): return False
    if set(found) != set(files): return False
    for key, (mode, blob) in found.items():
        if files[key] == "deleted" or mode == "000000":
            if files[key] != "deleted" or mode != "000000": return False
            continue
        if mode not in {"100644", "100755"}: return False
        data = _raw(root, "cat-file", "blob", blob); lines = data.replace(b"\r\n", b"\n")
        if files[key] in {hashlib.sha256(text).hexdigest() for text in (data, lines.replace(b"\n", b"\r\n"))}: continue
        disk = Path(root) / key  # mixed line endings
        there = disk.read_bytes() if disk.is_file() else b""
        if hashlib.sha256(there).hexdigest() != files[key] or there.replace(b"\r\n", b"\n") != lines: return False
    return True


def staged_as_validated(root, files, env):
    """CHANGE-CHECK-001: a Git filter may stage something else than the file that was tested and shown."""
    from .auto_review import check_staged
    try: check_staged(root, files, env)
    except HarnessError as exc: raise HarnessError("commit_content_differs" if str(exc) == "review_material_incomplete" else str(exc)) from None


def commit_verified(root, task_id, task, result, *, scratch, direct=False):
    """Commit an exact validated manifest on a codex branch with a clean user index.

    `direct` belongs to POLICY-001 AC-09: the person approves exactly these files, so whitespace
    style and .gitignore do not refuse them, and an earlier branch of the same name is kept.
    """
    root = Path(root).resolve(); scratch = Path(scratch).resolve(); identifier(task_id)
    expected, base = result.get("changed_files"), result.get("base_commit")
    if result.get("validation_passed") is not True or not isinstance(expected, dict) or not isinstance(base, str):
        raise HarnessError("autocommit_requires_validation")
    if snapshot(root, base=base) != expected: raise HarnessError("changes_since_validation")
    check_scope(task, expected); keys = eligible_paths(expected)
    spelled = git_names(root, base); names = [spelled.get(key, key) for key in keys]  # Git compares the case of names
    receipt = _receipt(task_id, base, expected)
    trailer = "Harness-Receipt: " + receipt
    head = git(root, "rev-parse", "HEAD").strip()
    if head != base:
        if own_commit(root, "HEAD", task_id, base, expected):
            if git(root, "diff", "--cached", "--name-only").strip():
                if git(root, "diff", "--cached", "--name-only", base).strip():
                    raise HarnessError("autocommit_index_recovery_required")
                _sync_entries(root)
            return {"commit_sha": head, "commit_receipt": receipt, "branch": git(root, "rev-parse", "--abbrev-ref", "HEAD").strip(), "reused": True}
        raise HarnessError("worktree_head_changed")
    if not names: return {"commit_sha": None, "commit_receipt": receipt, "reason": "no_changes"}
    if len(names) > 200: raise HarnessError("commit_too_many_files")
    # A nonempty user index is never repurposed or reset.
    if git(root, "diff", "--cached", "--name-only").strip(): raise HarnessError("user_index_not_empty")
    index_path = Path(git(root, "rev-parse", "--git-path", "index").strip())
    if not index_path.is_absolute(): index_path = root / index_path
    initial_index = hashlib.sha256(index_path.read_bytes()).hexdigest() if index_path.exists() else None
    for name in names:
        target = (root / name).resolve()
        if not target.is_relative_to(root) or (root / name).is_symlink(): raise HarnessError("unsafe_commit_path")
        if target.is_file():
            if target.stat().st_size > 5_000_000: raise HarnessError("commit_file_too_large")
            scan_content(target.read_bytes(), name)
    try: branch = git(root, "symbolic-ref", "--short", "HEAD").strip()
    except HarnessError:
        if direct:
            try: git(root, "var", "GIT_COMMITTER_IDENT"); git(root, "var", "GIT_AUTHOR_IDENT")
            except HarnessError: raise HarnessError("git_identity_missing") from None
        branch = "codex/harness-" + task_id.lower()
        first, number = branch, 1
        while direct and git(root, "for-each-ref", "refs/heads/" + branch).strip():
            if own_commit(root, branch, task_id, base, expected):  # an approval that stopped after its commit
                sha = git(root, "rev-parse", branch).strip()
                git(root, "symbolic-ref", "HEAD", "refs/heads/" + branch); _sync_entries(root)
                if snapshot(root): raise HarnessError("changes_since_validation")  # its content, not only its message
                return {"commit_sha": sha, "commit_receipt": receipt, "branch": branch, "reused": True}
            branch = first + "-" + receipt[:8] + ("-" + str(number) if number > 1 else ""); number += 1
        git(root, "switch", "-c", branch)
    if not branch.startswith("codex/"): raise HarnessError("autocommit_requires_codex_branch")
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="commit-", dir=scratch) as directory:
        index = Path(directory) / "index"
        paths = Path(directory) / "paths"
        paths.write_bytes(b"\0".join(n.encode("utf-8") for n in names) + b"\0")
        env = dict(os.environ, GIT_INDEX_FILE=str(index))
        _command(root, ["read-tree", "HEAD"], env)
        _command(root, ["add", *(["--force"] if direct else []), "--pathspec-from-file=" + str(paths), "--pathspec-file-nul"], env)
        staged = _command(root, ["diff", "--cached", "--name-only", "--no-renames", "-z"], env).split("\0")
        if {canonical_path(root, name) for name in staged if name} != set(keys): raise HarnessError("autocommit_manifest_mismatch")
        staged_as_validated(root, expected, env)
        # Recheck after staging to detect edits during Git add/hook preparation.
        if snapshot(root, base=base) != expected: raise HarnessError("changes_since_validation")
        if not direct: _command(root, ["diff", "--cached", "--check"], env)
        _command(root, ["-c", "core.hooksPath=", "-c", "commit.gpgsign=false", "commit", "-m", "harness: " + task_id, "-m", trailer], env)
    sha = git(root, "rev-parse", "HEAD").strip()
    # Refresh committed entries only if nobody staged changes in the meantime.
    current_index = hashlib.sha256(index_path.read_bytes()).hexdigest() if index_path.exists() else None
    synced = current_index == initial_index
    if synced:
        _sync_entries(root)
    return {"commit_sha": sha, "commit_receipt": receipt, "branch": branch, "reused": False, "index_synced": synced}


def auto_commit_task(store, task_id, *, force=False):
    from .isolation import repository_lock
    if not force and not store.auto_commit_setting()["enabled"]: return store.export(task_id)
    row = store.get(task_id)
    if row["state"] != "COMPLETED" or row["lease"]: raise HarnessError("autocommit_requires_completed")
    if row["result"].get("commit_status") == "committed": return store.export(task_id)
    from .untouched import check_repository
    try:
        check_repository(store)
        result = commit_verified(Path(row["worktree"]), task_id, row["task"], row["result"], scratch=store.directory / "commits")
        return store.record_commit(task_id, {"commit_status": "committed" if result.get("commit_sha") else "no_changes", "commit_error": None, **result})
    except HarnessError as exc:
        return store.record_commit(task_id, {"commit_status": "blocked", "commit_error": str(exc)})
