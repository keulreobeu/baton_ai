"""Git isolation and narrow explicit context packing, independent of App sessions."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath
import subprocess
import time
from contextlib import contextmanager

from .contracts import HarnessError, canonical_path, overlaps, safe


WORKTREE_SECONDS = 60  # several runs may add or remove a worktree at once, each taking seconds on Windows


@contextmanager
def repository_lock(root, *, wait_seconds=0):
    """OS-owned repository mutex shared even by distinct state directory settings."""
    from .runtime import repository_key
    path = repository_key(root).parent / ".local_runtime/harness-managed/repository.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = path.open("a+b")
    acquired = False
    try:
        if path.stat().st_size == 0: stream.write(b"0"); stream.flush()
        stream.seek(0)
        deadline = time.monotonic() + wait_seconds
        while not acquired:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except OSError:
                if time.monotonic() >= deadline: raise HarnessError("worker_busy") from None
                time.sleep(0.02)
        yield
    finally:
        if acquired:
            stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_UN)
        stream.close()


def process_alive(pid):
    if not pid: return False
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            # Access denied is ambiguous; conservatively consider it alive.
            return ctypes.windll.kernel32.GetLastError() == 5
        code = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return not ok or code.value == 259
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def git(root, *args):
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        raise HarnessError("git_unavailable") from None
    if r.returncode:
        raise HarnessError("git_operation_failed")
    return r.stdout.decode("utf-8", errors="replace")


def prepare_worktree(store, task):
    if task["worktree"]:
        target = Path(task["worktree"]).resolve()
        if task.get("task", {}).get("execution", {}).get("runtime") == "orca":
            from .runtime import register_workspace
            binding = task["result"]["runtime"]
            return register_workspace(store, binding, task["result"]["base_commit"], finished=binding.get("settled") is True)
        if not target.is_relative_to(store.directory / "worktrees") or not target.is_dir():
            raise HarnessError("worktree_unavailable")
        git(target, "rev-parse", "--is-inside-work-tree")
        base = task["result"].get("base_commit")
        if base and task["task"]["execution"].get("assurance") and git(target, "rev-parse", "HEAD").strip() != base:
            # An approval that was interrupted or refused after its commit (POLICY-001 AC-09): the files
            # and the branch stay, only this worktree goes back to its base, so that it can be checked again.
            from .autocommit import own_commit
            if own_commit(target, "HEAD", task["id"], base, task["result"].get("changed_files")):
                git(target, "read-tree", base); git(target, "update-ref", "--no-deref", "HEAD", base)  # repeatable when stopped between the two
        return target
    target = store.directory / "worktrees" / task["id"]
    target.parent.mkdir(exist_ok=True)
    if target.exists():
        raise HarnessError("unclaimed_worktree_requires_review")
    # Detached HEAD avoids changing any user's branch; review then explicitly cherry-pick/merge later.
    with repository_lock(store.root, wait_seconds=WORKTREE_SECONDS):
        from .group import start_point
        git(store.root, "worktree", "add", "--detach", str(target), start_point(store, task["task"]))
    return target


def interpreter_cache(name):
    """A git-ignored compiled module under a __pycache__ directory; nothing else."""
    path = PurePosixPath(name)
    return "__pycache__" in path.parts[:-1] and path.suffix in {".pyc", ".pyo"}


def _changed_names(root, base, git_runner):
    # numstat compares content even when only the stat cache changed. Its
    # two counts precede the literal pathname, which may itself contain tabs.
    stats = git_runner(root, "-c", "diff.autoRefreshIndex=false", "diff", "--numstat",
                "--no-renames", "--no-ext-diff", "--no-textconv", "-z", base)
    names = {record.split("\t", 2)[2] for record in stats.split("\0") if record}
    # Include ignored files: an ignored data/raw write must still block fallback/scope checks.
    untracked = set(git_runner(root, "ls-files", "--others", "-z").split("\0"))
    # Only an ignored interpreter cache is not a worker change; every other ignored file still counts.
    # The exclusion applies to the untracked contribution only: every path the tracked diff reports
    # (modify, delete, staged removal, add) stays in the snapshot. Without a cache there is nothing to ask.
    if any(interpreter_cache(name) for name in untracked):
        ignored = git_runner(root, "ls-files", "--others", "--ignored", "--exclude-standard", "-z").split("\0")
        untracked.difference_update(name for name in ignored if interpreter_cache(name))
    names.update(untracked)
    return sorted(names - {""})


def git_names(root, base="HEAD"):
    """{key in `snapshot`: the name as Git spells it}. Windows keys are lower case, Git's names are not."""
    names = {}
    for name in _changed_names(root, base, git):
        if names.setdefault(canonical_path(Path(root), name), name) != name:  # a link, or two spellings of one file
            raise HarnessError("ambiguous_file_name")
    return names


def snapshot(root, base="HEAD", *, git_runner=git):
    result = {}
    for name in _changed_names(root, base, git_runner):
        name = canonical_path(root, name)
        p = root / name
        if p.is_file():
            h = hashlib.sha256()
            with p.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""): h.update(chunk)
            result[name] = h.hexdigest()
        else: result[name] = "deleted"
    return result


def check_scope(task, changes):
    scope = task["scope"]
    for path in changes:
        if not any(overlaps(path, p) for p in scope["allowed_paths"]) or any(overlaps(path, p) for p in scope["forbidden_paths"]):
            raise HarnessError("changed_files_outside_scope")


def _context_path(task, root, name):
    """The file behind one context name, once its path alone allows it to be shown."""
    check_scope(task, {name: "context"})
    p = (root / name).resolve()
    if not p.is_relative_to(root.resolve()) or p.suffix.lower() not in {".py", ".js", ".css", ".html", ".md", ".json", ".toml"}:
        raise HarnessError("context_not_code")
    if any(part.lower() in {"data", "raw", "logs", "credentials", ".local_runtime"} for part in p.relative_to(root).parts):
        raise HarnessError("sensitive_context_path")
    return p


def check_context(task, root):
    """Refuse at registration a path or a size that `pack_context` would refuse when the Task starts.

    The Task starts from the commit, so a size counts only while the files are the committed ones, and
    not for a Task that waits for others: they may still change them. A missing or unreadable file is
    left to the run.
    """
    root = Path(root).resolve()
    for name in task["context_files"]:
        try: _context_path(task, root, name)
        except HarnessError as exc:
            raise HarnessError("context_outside_scope" if str(exc) == "changed_files_outside_scope" else str(exc)) from None
    if task["depends_on"]: return
    present = [name for name in task["context_files"] if (root / name).is_file()]
    try: pack_context({**task, "context_files": present}, root)
    except ValueError as exc:  # also a HarnessError, or text that is not UTF-8
        if str(exc) != "context_too_large": return
        try: uncommitted = bool(present) and bool(git(root, "status", "--porcelain", "--", *(":(literal)" + name for name in present)).strip())
        except HarnessError: uncommitted = False
        if not uncommitted: raise


def pack_context(task, root, previous=None, *, keys=False):
    """`keys` tells an author which API keys are registered, by name only (VAULT-001 REQ-03)."""
    sections = ["Task specification (trusted local operator input):", task["objective"],
                "Acceptance criteria: " + str(task["acceptance_criteria"]),
                "Allowed paths: " + str(task["scope"]["allowed_paths"]),
                "Forbidden paths: " + str(task["scope"]["forbidden_paths"]),
                "Do not collect data, access credentials, run remote git, deploy, merge or destroy files.",
                "Keep changes inside scope. Use deterministic tests. Do not change harness policy.",
                "Name made-up credentials in tests and examples so that they show it, such as 'test-key' or 'fake-secret'; anything else that looks like one stops the review.",
                "Set PYTHONDONTWRITEBYTECODE=1 before running Python so interpreter caches are not written into the workspace."]
    if previous:
        # Keep only bounded previous diagnostics. Never forward raw provider logs.
        sections.append("Prior validation/failure: " + str(previous)[:4000])
    for name in task["context_files"]:
        p = _context_path(task, root, name)
        try:
            if p.stat().st_size > 24000: raise HarnessError("context_too_large")
            text = p.read_text(encoding="utf-8-sig")
        except OSError:
            raise HarnessError("context_unavailable") from None
        safe(text)
        sections.append("File: " + name + "\n" + text)
    context = "\n\n".join(sections)
    fits = lambda text: len(text.encode("utf-8")) <= 32000
    if not fits(context): raise HarnessError("context_too_large")  # before `safe`, which has another name for a very long text
    safe(context)
    if keys:
        from .credential_registry import with_keys
        return with_keys(context, fits)
    return context
