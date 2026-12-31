"""CHANGE-CHECK-001: what an AI changed, found without trusting Git, and a clean folder to test it in.

Git answers from its index and its settings, and both can be made to hide a change. So BATON notes
every file before the AI starts and compares the files themselves afterwards.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
import time
import uuid

from .contracts import HarnessError, canonical_path, digest, replace_file
from .isolation import check_scope, git, interpreter_cache, snapshot

WHOLE_FILE = 16 * 1024 * 1024  # a larger file is hashed in parts and has no line ending comparison
REFUSED = {"validation_state_changed", "git_settings_changed", "starting_files_changed", "changes_hidden_from_git", "file_record_unavailable",
           "workspace_scan_failed", "review_copy_unavailable", "ambiguous_file_name", "worker_busy", "git_operation_failed", "git_unavailable", "checks_confinement_unavailable", "checks_write_limit_changed"}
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


def _name(path):
    """A file name as text that can be stored: old repositories have names that are not UTF-8."""
    return os.fsencode(path).decode("utf-8", "backslashreplace").replace(os.sep, "/")


def _read(path):
    """The entry of one path, or None for a folder. Another program may hold a file for a moment."""
    for delay in (0.05, 0.2, 0.5, None):
        try:
            info = os.lstat(path)
            return None if stat.S_ISDIR(info.st_mode) and not _is_link(info) else _entry(path, info)
        except PermissionError:
            if delay is None: raise
            time.sleep(delay)


def _long(path):
    """Windows opens a path of more than 260 characters only in this spelling."""
    path = os.path.abspath(path)
    if os.name != "nt" or path.startswith("\\\\?\\"): return path
    return "\\\\?\\UNC" + path[1:] if path.startswith("\\\\") else "\\\\?\\" + path


def _at_once(work, items, few=32):
    """[work(item)] with some threads: Windows checks a new file for viruses when it is first opened, which is mostly waiting."""
    if len(items) <= few: return [work(item) for item in items]
    try:
        with ThreadPoolExecutor(8) as pool: return list(pool.map(work, items))
    except RuntimeError: return [work(item) for item in items]  # no thread can start


def scan(root):
    """{path: entry} of everything in a worktree except its own `.git` file. Links are never followed."""
    top = _long(root)
    found, folders = {}, [top]
    def read(path):
        try: return _read(path), True
        except FileNotFoundError: return None, False  # gone since it was listed
    try:
        while folders:
            paths = []
            for folder in folders:
                try:
                    with os.scandir(folder) as entries: paths += [entry.path for entry in entries]
                except FileNotFoundError:
                    if folder == top: raise
            names = {path: _name(path[len(top) + 1:]) for path in paths}
            paths = [path for path in paths if names[path].lower() != ".git"]  # `settings` compares it
            folders = []
            for path, (entry, there) in zip(paths, _at_once(read, paths)):
                if entry is not None: found[names[path]] = entry
                elif there: folders.append(path)
    except OSError:
        raise HarnessError("workspace_scan_failed") from None
    return found


def standing(folder):
    """`scan` without interpreter caches: equal before and after the checks when they left every file alone, whatever Git says."""
    return {name: entry for name, entry in scan(folder).items() if not interpreter_cache(name)}


def _hash(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _git_folders(tree):
    """(the folder of this worktree, the folder that all worktrees share), without asking Git."""
    own = Path(tree) / ".git"
    if own.is_file(): own = (Path(tree) / own.read_text(encoding="utf-8").removeprefix("gitdir:").strip())
    link = own / "commondir"
    return own, (own / link.read_text(encoding="utf-8").strip()).resolve() if link.is_file() else own


def settings(tree):
    """`_settings`, once more when a file could not be read for a moment."""
    try: return _settings(tree)
    except HarnessError: time.sleep(0.3); return _settings(tree)


def _replaced(common):
    """{object: its replacement}"""
    found, packed, loose = {}, common / "packed-refs", common / "refs/replace"
    if packed.is_file():
        for line in packed.read_text(encoding="utf-8", errors="replace").splitlines():
            if " refs/replace/" in line: found[line.split("/")[-1]] = line.split()[0]
    if loose.is_dir(): found.update({_name(path.name): path.read_text(encoding="utf-8", errors="replace").strip() for path in loose.rglob("*") if path.is_file()})
    return found


def _settings(tree):
    """{what: hash} of everything that decides how Git reads this worktree. Contents are hashed only: a setting can hold a password."""
    tree, found = Path(tree), {}
    try:
        own, common = _git_folders(tree)
        if (tree / ".git").is_file(): found[".git"] = _hash(tree / ".git")
        values = {}
        for item in git(tree, "config", "--list", "-z").split("\0"):
            key, line, value = item.partition("\n")
            if not line: value = None  # `key` alone means true, `key =` is empty
            # Not what a person's push, `gh` or an editor notes at any time; it hides nothing.
            if key and not key.startswith(("branch.", "safe.")) and not key.endswith(".gh-resolved"): values.setdefault(key, []).append(value)
        for key, value in values.items():
            label = "config " + key.split(".", 1)[0] + "." + key.rsplit(".", 1)[-1]  # the middle can be an address with a password
            found[label] = digest([found.get(label), key, value])
        home = Path(os.environ.get("HOME") or Path.home())  # Git looks at HOME first, also on Windows
        config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "git"
        def named(key, default):
            """The path a setting names, or None: no such file, or one in the worktree, which `check_files` compares."""
            if not values.get(key): return default
            value = values[key][-1]
            if not value: return None
            path = home / value[2:] if value.startswith(("~/", "~\\")) else tree / os.path.expanduser(value)
            return None if Path(os.path.abspath(path)).is_relative_to(os.path.abspath(tree)) else path
        files = {"attributes file": named("core.attributesfile", config / "attributes"), "ignore file": named("core.excludesfile", config / "ignore")}
        for place in {own, common}:
            for name in ("commondir", "gitdir", "shallow", "objects/info/alternates", "info/attributes", "info/exclude", "info/grafts", "info/sparse-checkout"):
                files[("" if place == common else "worktree ") + name] = place / name
        for folder in {common / "hooks", named("core.hookspath", common / "hooks")}:
            if folder and folder.is_dir(): files.update({"hooks/" + _name(path.name) + ("" if folder == common / "hooks" else " of core.hooksPath"): path for path in folder.iterdir()})
        found.update({name: _hash(path) for name, path in files.items() if path and path.is_file()})
        replaced = git(tree, "for-each-ref", "refs/replace/") if (common / "reftable").is_dir() else _replaced(common)
        if replaced: found["replaced objects"] = digest(replaced)
    except (OSError, ValueError):
        raise HarnessError("git_settings_unreadable") from None
    return found


def _settings_or_none(tree):
    try: return settings(tree)
    except Exception: return None  # whatever the reason: what cannot be read is not known to be the same


def _each_settings(trees):
    """[settings or None] of every tree. At the same time: starting Git is most of the time that this takes on Windows."""
    return _at_once(_settings_or_none, trees, few=1)


HELD = "git_settings_held"


def _held(c):
    row = c.execute("SELECT value FROM managed_settings WHERE key=?", (HELD,)).fetchone()
    return json.loads(row[0]) if row else {}


def held(store):
    """{folder: {"trusted", "changed"}}: settings that changed while an AI or a test ran, until a person looks."""
    with store.tx() as c: return _held(c)


def _edit(store, change):
    """Another run may add its own note at the same time, so read and write in one transaction."""
    with store.tx() as c:
        places = _held(c); change(places)
        if places: c.execute("INSERT OR REPLACE INTO managed_settings VALUES(?,?)", (HELD, json.dumps(places)))
        else: c.execute("DELETE FROM managed_settings WHERE key=?", (HELD,))


def accept_settings(store, accept=False):
    """For a person: what changed, by name only, and with `accept` the end of the refusal."""
    seen = {}
    def clear(places):
        seen.update(places); places.clear()
    if accept: _edit(store, clear)
    else: seen = held(store)
    names = sorted({name for place in seen.values() for name in place["changed"]})
    if accept:
        with store.tx() as c: store.event(c, "MANAGEMENT", "git_settings_accepted", {"changed": names[:50]})
    return {"changed": names, "accepted": bool(accept and names)}


def check_repository(store):
    """Refuse while the settings that an AI or a test changed are still there. Nobody else may work on them either."""
    places = held(store)
    if not places: return
    over = []
    for place, note in places.items():
        try: same = not Path(place).is_dir() or digest(settings(place)) == note["trusted"]
        except HarnessError: same = False
        if same: over.append(place)  # put back as they were
    def drop(now):
        for place in over:
            if now.get(place) == places[place]: del now[place]
    if over: _edit(store, drop)
    if len(over) < len(places): raise HarnessError("git_settings_changed")


@contextmanager
def guarded(store, *trees):
    """Nothing that runs in here may change how Git reads `trees` or the repository; the refusal lasts until a person answers it."""
    from .confine import is_on, still_on
    check_repository(store); limited = is_on(store)
    trees = list(dict.fromkeys(str(tree) for tree in (store.root, *trees)))  # also the main folder: it can have settings of its own
    before = dict(zip(trees, _each_settings(trees)))
    before = {tree: settings(tree) if found is None else found for tree, found in before.items()}  # raises the reason
    def check():
        changed = {tree: now or {} for tree, now in zip(trees, _each_settings(trees)) if now is None or now != before[tree]}
        if not changed: return still_on(store, limited)
        def add(places):
            for place, now in changed.items():
                old = before[place]; places.setdefault(place, {"trusted": digest(old), "changed": sorted(k for k in old.keys() | now.keys() if old.get(k) != now.get(k))[:50]})
        _edit(store, add)
        try: still_on(store, limited)
        except HarnessError: pass  # on again; the settings are the first thing to look at
        raise HarnessError("git_settings_changed")
    try: yield
    except Exception: check(); raise
    except BaseException:
        try: check()
        except HarnessError: pass
        raise
    check()


def _path(store, task_id): return store.directory / "file-records" / (digest(task_id)[:24] + ".json")


def starting_files(store, row, tree, base, *, new=False):
    """(files, what to store in the result): the files of `tree` as they were before any AI worked in it.

    A `new` worktree is noted now. An older one is compared with a new checkout of the same commit when it
    has no record for `base`: its base was replaced, or something else made the worktree.
    """
    from .auto_review import disposable
    known, path = row["result"].get("file_record"), _path(store, row["id"])
    if not new and isinstance(known, dict) and known.get("base") == base:
        try:
            files = json.loads(path.read_text(encoding="utf-8"))
            if digest(files) != known.get("hash"): raise HarnessError("file_record_changed")
            return files, known
        except FileNotFoundError: pass  # a new checkout is as good
        except HarnessError: raise
        except (OSError, ValueError): raise HarnessError("file_record_changed") from None
    if new: files = scan(tree)
    else:
        with disposable(store, row["id"], base) as copy: files = scan(copy)
    temporary = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(files, ensure_ascii=False), encoding="utf-8"); replace_file(temporary, path)
    except OSError:
        temporary.unlink(missing_ok=True); raise HarnessError("file_record_unavailable") from None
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
        plain = lambda found: {name: [*entry[:2], entry[3] or entry[2]] for name, entry in found.items() if not interpreter_cache(name)}
        if plain(scan(copy)) != plain(files): raise HarnessError("starting_files_changed")
        fill(copy, tree, base, manifest, stage=False)  # `git diff --check` must see the change, as in the author's workspace
        yield copy


def relocated(value, copy, tree):
    """Check results that name the author's workspace, not the removed folder with its random name."""
    if isinstance(value, dict): return {key: relocated(item, copy, tree) for key, item in value.items()}
    if isinstance(value, list): return [relocated(item, copy, tree) for item in value]
    if not isinstance(value, str): return value
    for write in (str, lambda path: json.dumps(str(path))[1:-1], Path.as_posix): value = value.replace(write(Path(copy)), write(Path(tree)))
    return value


def checks_left_alone(copy, base, manifest, before):
    """The checks ran on exactly these files to their end."""
    try: same = git(copy, "rev-parse", "HEAD").strip() == base and snapshot(copy, base=base) == manifest and standing(copy) == before
    except HarnessError: same = False  # for example a new file whose name no Task may use
    if not same: raise HarnessError("validation_state_changed")
