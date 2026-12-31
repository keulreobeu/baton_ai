"""CHANGE-CHECK-001: what an AI changed, found without trusting Git, and a clean folder to test it in.

Git answers from its index and its settings, and both can be made to hide a change. So BATON notes
every file before the AI starts and compares the files themselves afterwards.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
import uuid

from .contracts import HarnessError, canonical_path, digest, replace_file
from .isolation import check_scope, git, interpreter_cache, snapshot

WHOLE_FILE = 16 * 1024 * 1024  # a larger file is hashed in parts and has no line ending comparison
REFUSED = {"validation_state_changed", "git_settings_changed", "starting_files_changed", "changes_hidden_from_git"}
LINK_TAGS = {0xA000000C, 0xA0000003}  # Windows: a symbolic link, a junction


def _is_link(info):
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) in LINK_TAGS


def _entry(path, info):
    """[kind, executable, hash, hash with LF line endings]"""
    if _is_link(info): return ["link", False, digest(os.readlink(path)), None]
    if not stat.S_ISREG(info.st_mode): return ["other", False, None, None]
    runs = os.name != "nt" and bool(info.st_mode & 0o111)
    with open(path, "rb") as stream:
        if info.st_size > WHOLE_FILE: return ["file", runs, hashlib.file_digest(stream, "sha256").hexdigest(), None]
        data = stream.read()
    exact = hashlib.sha256(data).hexdigest()
    return ["file", runs, exact, hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() if b"\r\n" in data else exact]


def scan(root):
    """{path: entry} of everything in a worktree except its own `.git` file. Links are never followed."""
    root, found, folders = str(root), {}, [""]
    try:
        while folders:
            folder = folders.pop()
            with os.scandir(os.path.join(root, folder)) as entries:
                for entry in entries:
                    name = folder + entry.name
                    if name.lower() == ".git": continue  # `settings` compares it
                    info = os.lstat(entry.path)
                    if stat.S_ISDIR(info.st_mode) and not _is_link(info): folders.append(name + "/")
                    else: found[name] = _entry(entry.path, info)
    except OSError:
        raise HarnessError("workspace_scan_failed") from None
    return found


def settings(tree):
    """A digest of what decides how Git reads this worktree. Contents are hashed only: a setting can hold a password."""
    tree = Path(tree)
    try:
        link = (tree / ".git").read_bytes()
        # Not `branch.*` and `safe.*`: a person's push or editor writes them at any time, and they hide nothing.
        listed = sorted(item for item in git(tree, "config", "--list", "-z").split("\0")
                        if not item.lower().startswith(("branch.", "safe.")))
        places = git(tree, "rev-parse", "--path-format=absolute", "--git-common-dir", "--git-dir").splitlines()
        files = {}
        for number, place in enumerate(map(Path, places)):
            names = ["commondir", "gitdir", "shallow", "objects/info/alternates",
                     *("info/" + name for name in ("attributes", "exclude", "grafts", "sparse-checkout"))]
            hooks = place / "hooks"
            if hooks.is_dir(): names += ["hooks/" + name for name in sorted(os.listdir(hooks))]
            for name in names:
                file = place / name
                if file.is_file(): files[f"{number}/{name}"] = hashlib.sha256(file.read_bytes()).hexdigest()
        return digest([hashlib.sha256(link).hexdigest(), listed, places, files, git(tree, "for-each-ref", "refs/replace/")])
    except OSError:
        raise HarnessError("git_settings_unreadable") from None


def check_settings(tree, before):
    """Call this before any other Git command after an AI or a test ran: a changed setting may start a program."""
    try: same = settings(tree) == before
    except HarnessError: same = False
    if not same: raise HarnessError("git_settings_changed")


def _path(store, task_id): return store.directory / "file-records" / (digest(task_id)[:24] + ".json")


def starting_files(store, row, tree, base, *, new=False):
    """(files, what to store in the result): the files of `tree` as they were before any AI worked in it.

    A `new` worktree is noted now. An older one is compared with a new checkout of the same commit when it
    has no record for `base`: its base was replaced, or something else made the worktree.
    """
    from .auto_review import disposable
    known, path = row["result"].get("file_record"), _path(store, row["id"])
    if not new and isinstance(known, dict) and known.get("base") == base:
        try: files = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError): files = None
        if files is None or digest(files) != known.get("hash"): raise HarnessError("file_record_changed")
        return files, known
    if new: files = scan(tree)
    else:
        with disposable(store, row["id"], base) as copy: files = scan(copy)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    temporary.write_text(json.dumps(files, ensure_ascii=False), encoding="utf-8"); replace_file(temporary, path)
    return files, {"base": base, "hash": digest(files)}


def check_files(task, tree, files, changes):
    """Refuse a change that `changes`, the answer of Git, does not name."""
    now = scan(tree)
    for name in sorted(files.keys() | now.keys()):
        old, new = files.get(name), now.get(name)
        if old == new or old is None and interpreter_cache(name): continue  # a cache is never tested or committed
        key = canonical_path(tree, name)
        if key in changes: continue  # Git names it, so the scope check has seen it
        check_scope(task, {key: "hidden"})
        # Git may take other line endings for no change. Then they are not in the result either.
        if not (old and new and old[:2] == new[:2] and old[3] and old[3] == new[3]):
            raise HarnessError("changes_hidden_from_git")


@contextmanager
def clean_folder(store, task_id, tree, base, manifest, files):
    """A new folder with the starting files and exactly the changes of `manifest`."""
    from .auto_review import disposable, fill
    with disposable(store, task_id, base) as copy:
        plain = lambda found: {name: [*entry[:2], entry[3] or entry[2]] for name, entry in found.items()}
        if plain(scan(copy)) != plain(files): raise HarnessError("starting_files_changed")
        fill(copy, tree, base, manifest)
        git(copy, "reset", "--quiet")  # `git diff --check` must see the change, as in the author's workspace
        yield copy


def relocated(value, copy, tree):
    """Check results that name the author's workspace, not the removed folder with its random name."""
    if isinstance(value, dict): return {key: relocated(item, copy, tree) for key, item in value.items()}
    if isinstance(value, list): return [relocated(item, copy, tree) for item in value]
    if not isinstance(value, str): return value
    for write in (str, lambda path: json.dumps(str(path))[1:-1], Path.as_posix): value = value.replace(write(Path(copy)), write(Path(tree)))
    return value


def checks_left_alone(copy, base, manifest):
    """The checks ran on exactly these files to their end."""
    try: same = git(copy, "rev-parse", "HEAD").strip() == base and snapshot(copy, base=base) == manifest
    except HarnessError: same = False  # for example a new file whose name no Task may use
    if not same: raise HarnessError("validation_state_changed")
