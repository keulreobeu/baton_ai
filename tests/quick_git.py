"""VERIFY-LITE-001 AC-07: in a V1 only, answer eight read-only Git questions from the files instead of starting Git.

A process start is most of what these questions cost, and the fixtures ask them thousands of times. Whatever is not
plain here (links, nested repositories, filters, staged conflicts, line endings that Git may convert, ...) goes to
the real Git, as does every other command. V2, V3 and the CI never use this, and tests/test_quick_git.py compares the
answers with the real Git there. All that the product does is set the flag for the tests of a V1.
"""
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

FLAG = "BATON_V1_QUICK_GIT"
LIMIT = 400  # files; beyond that Git's own record of the files is the faster way
DIFF = ("-c", "diff.autoRefreshIndex=false", "diff", "--numstat", "--no-renames", "--no-ext-diff", "--no-textconv", "-z")
COMMIT = re.compile(r"[0-9a-f]{40}")
FILES = (0o100644, 0o100755)
# Any of these, or a setting in GIT_CONFIG_*, may change an answer.
ELSEWHERE = re.compile(r"GIT_(DIR|WORK_TREE|INDEX_FILE|COMMON_DIR|OBJECT_DIRECTORY|ALTERNATE_OBJECT_DIRECTORIES|CONFIG.*|ATTR.*|NAMESPACE)", re.I)
real_run = subprocess.run
_trees = {}


class AskGit(Exception):
    """Only the real Git knows."""


def _read(path):
    try: return path.read_bytes()
    except FileNotFoundError: return b""


def _places(root):
    """(this worktree's Git folder, the repository's common one). `root` must be the top folder itself."""
    entry = root / ".git"
    if entry.is_dir(): own = common = entry
    else:
        text = entry.read_text(encoding="utf-8")
        if not text.startswith("gitdir:"): raise AskGit("git file")
        own = Path(root, text[7:].strip()).resolve()
        common = Path(own, (own / "commondir").read_text(encoding="utf-8").strip()).resolve()
    if not (own / "HEAD").is_file() or not (common / "objects").is_dir(): raise AskGit("no repository")
    settings = _read(common / "config").lower() + _read(own / "config.worktree").lower()
    if re.search(rb"include|extensions|attributesfile|fsmonitor|worktree\s*=", settings): raise AskGit("settings")
    said = {}
    if not re.search(rb"(?m)^\s*repositoryformatversion = 0\r?$", settings): raise AskGit("settings")
    for name in (b"bare", b"filemode"):  # as `git init` writes them, once; anything else needs Git's own reading
        lines = re.findall(rb"(?m)^\s*" + name + rb" = (true|false)$", settings.replace(b"\r", b""))
        if len(lines) != 1 or settings.count(name) != 1: raise AskGit("settings")
        said[name] = lines[0] == b"true"
    if said[b"bare"]: raise AskGit("bare")
    return own, common, said[b"filemode"]


def _head(own):
    commit = _read(own / "HEAD").decode("ascii", "replace").strip()
    if commit.startswith("ref: refs/heads/") and own.name == ".git":
        commit = _read(own / commit[5:]).decode("ascii", "replace").strip()  # empty when packed: ask Git
    if not COMMIT.fullmatch(commit): raise AskGit("head")
    return commit


def _index(own):
    """{name: (blob, mode, times and size)} and when it was written."""
    data = (own / "index").read_bytes()
    if data[:8] != b"DIRC\0\0\0\2" or hashlib.sha1(data[:-20]).digest() != data[-20:]: raise AskGit("index")
    count, at, found = struct.unpack(">I", data[8:12])[0], 12, {}
    if count > LIMIT: raise AskGit("many files")
    for _ in range(count):
        changed, changed_ns, written, written_ns, _, _, mode, _, _, size = struct.unpack(">10I", data[at:at + 40])
        if struct.unpack(">H", data[at + 60:at + 62])[0] & 0xF000: raise AskGit("index flag")  # assumed unchanged, skipped, or a conflict
        if mode not in FILES: raise AskGit("link or submodule")
        end = data.index(b"\0", at + 62)
        found[data[at + 62:end].decode("utf-8")] = data[at + 40:at + 60].hex(), mode, (written, written_ns, size, changed, changed_ns)
        at += (end - at + 8) // 8 * 8
    while at < len(data) - 20:
        if data[at:at + 4] not in (b"TREE", b"EOIE", b"IEOT"): raise AskGit("index extension")
        at += 8 + struct.unpack(">I", data[at + 4:at + 8])[0]
    return found, (own / "index").stat().st_mtime_ns


def _disk(root):
    files, left = {}, [(str(root), "")]
    while left:
        folder, prefix = left.pop()
        with os.scandir(folder) as items:
            for item in items:
                name = prefix + item.name
                if name == ".git": continue
                info = item.stat(follow_symlinks=False)
                if item.name.lower() == ".git" or item.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400: raise AskGit("link or nested repository")
                if item.is_dir(follow_symlinks=False): left.append((item.path, name + "/"))
                elif item.is_file(follow_symlinks=False): files[name] = Path(item.path)
                else: raise AskGit("special file")
                if len(files) > 2 * LIMIT: raise AskGit("many files")
    return files


def _tree(root, common, commit):
    """{name: (blob, mode)}. A commit never changes, so Git is asked once for each."""
    key = str(common), commit
    if key not in _trees:
        ran = real_run(["git", "-C", str(root), "ls-tree", "-r", "-z", commit], capture_output=True, timeout=60)
        if ran.returncode: raise AskGit("commit")
        tree = {}
        for row in filter(None, ran.stdout.decode("utf-8").split("\0")):
            about, name = row.split("\t", 1); mode, _, blob = about.split(); tree[name] = blob, int(mode, 8)
        if any(mode not in FILES for _, mode in tree.values()): raise AskGit("link or submodule")
        _trees[key] = tree
    return _trees[key]


def _one_spelling(*names):
    """On Windows one file can have two names that differ in case only."""
    every = set().union(*names)
    if len({name.casefold() for name in every}) != len(every): raise AskGit("case")


def _blob(data): return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _changed(root, places, commit, *, status=False):
    """The tracked names that `git diff <commit>` reports."""
    own, common, modes = places
    index, listed_at = _index(own); disk = _disk(root); tree = _tree(root, common, commit)
    _one_spelling(disk, index, tree)
    rules = b"\n".join([_read(disk[name]) for name in disk if name.rsplit("/", 1)[-1].lower() == ".gitattributes"] + [_read(common / "info/attributes")])
    if re.search(rb"filter|ident|encoding|\[attr\]", rules) or any(name.rsplit("/", 1)[-1].lower() == ".gitattributes" for name in index.keys() - disk.keys()):
        raise AskGit("attributes")
    modes = modes and os.name != "nt"
    names = set()
    for name in index.keys() | tree.keys():
        if name not in index or name not in disk:
            if name in tree: names.add(name)  # removed, perhaps only from the index
            continue
        if name not in tree: names.add(name); continue
        with open(disk[name], "rb") as stream: data = stream.read(); info = os.fstat(stream.fileno())
        (blob, mode), (listed, listed_mode, seen) = tree[name], index[name]
        if (bool(info.st_mode & 0o100) if modes else listed_mode == 0o100755) != (mode == 0o100755): names.add(name); continue
        now = (info.st_mtime_ns // 10**9 & 0xFFFFFFFF, info.st_mtime_ns % 10**9, info.st_size & 0xFFFFFFFF, info.st_ctime_ns // 10**9 & 0xFFFFFFFF, info.st_ctime_ns % 10**9)
        if status and seen[2] != now[2]: raise AskGit("size")  # `git status` stops at the size, whatever the content
        returns = b"\r\n" in data
        if _blob(data) == blob:
            # `git diff` lists a binary file whose times alone are new.
            if seen != now and (b"\0" in data or re.search(rb"binary|diff", rules)): raise AskGit("binary")
            if not returns: continue
        elif not returns or _blob(data.replace(b"\r\n", b"\n")) != blob: names.add(name); continue
        # Only line endings can differ, and settings outside the repository take part in that. Git's own record settles it.
        if re.search(rb"text|eol|crlf|binary", rules): raise AskGit("line ending rules")
        if listed != blob or seen != now or info.st_mtime_ns >= listed_at: raise AskGit("line endings")
    return names, index, disk, tree


def answer(root, words):
    """What Git would print, as bytes, or AskGit."""
    root = Path(root)
    if any(ELSEWHERE.fullmatch(name) for name in os.environ): raise AskGit("environment")
    places = own, common, _ = _places(root)
    if words == ("rev-parse", "HEAD"): return _head(own).encode() + b"\n"
    if words == ("rev-parse", "--is-inside-work-tree"): return b"true\n"
    if words[:1] == ("rev-parse",):
        kinds = {"--git-dir": own, "--git-common-dir": common, "--show-toplevel": root}
        asked = words[2:] if words[1:2] == ("--path-format=absolute",) else words[1:] if words == ("rev-parse", "--git-common-dir") else ()
        if not asked or not set(asked) <= kinds.keys(): raise AskGit("command")
        return b"".join(os.fsencode(kinds[one].resolve().as_posix()) + b"\n" for one in asked)
    if words == ("ls-files", "--others", "-z"):
        index, _ = _index(own); disk = _disk(root); _one_spelling(disk, index)
        return b"".join(name.encode() + b"\0" for name in sorted(disk.keys() - index.keys()))
    if words[:-1] == DIFF and (words[-1] == "HEAD" or COMMIT.fullmatch(words[-1])):
        names = _changed(root, places, _head(own) if words[-1] == "HEAD" else words[-1])[0]
        return b"".join(b"0\t0\t" + name.encode() + b"\0" for name in sorted(names))
    if words == ("status", "--porcelain"):
        names, index, disk, tree = _changed(root, places, _head(own), status=True)
        if names or disk.keys() - index.keys() or {name: one[:2] for name, one in index.items()} != tree: raise AskGit("not clean")
        return b""
    raise AskGit("command")


def run(*popenargs, **options):
    args = popenargs[0] if len(popenargs) == 1 else None
    if isinstance(args, list) and args[:2] == ["git", "-C"] and options.keys() <= {"capture_output", "timeout", "check"} and options.get("capture_output"):
        try: out = answer(args[2], tuple(args[3:]))
        except (AskGit, OSError, ValueError, IndexError, struct.error): pass
        else:
            sys.audit("subprocess.Popen", "git", args, None, None)  # tests/git_sites.py counts the question as before
            return subprocess.CompletedProcess(args, 0, out, b"")
    return real_run(*popenargs, **options)


def install():
    if os.environ.get(FLAG) == "1": subprocess.run = run
