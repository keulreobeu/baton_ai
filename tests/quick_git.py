"""VERIFY-LITE-001 AC-07: in a V1 only, answer some read-only Git questions from the files instead of starting Git, and copy a worktree that Git made before.

A process start is most of what these questions cost, and the fixtures ask them thousands of times. Whatever is not
plain here (links, nested repositories, filters, staged conflicts, line endings that Git may convert, ...) goes to
the real Git, as does every other command. V2, V3 and the CI never use this, and tests/test_quick_git.py compares the
answers with the real Git there. All that the product does is set the flag for the tests of a V1.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

FLAG = "BATON_V1_QUICK_GIT"
OUTSIDE = FLAG + "_OUTSIDE"  # what the first process of a V1 learned about the settings outside, for those that it starts
BINARY = re.compile(rb"[^\t\n\x20-\x7e\x80-\xff]")  # Git counts such characters; one is enough here
LIMIT = 400  # files; beyond that Git's own record of the files is the faster way
DIFF = ("-c", "diff.autoRefreshIndex=false", "diff", "--numstat", "--no-renames", "--no-ext-diff", "--no-textconv", "-z")
COMMIT = re.compile(r"[0-9a-f]{40}")
FILES = (0o100644, 0o100755)
# Any of these, or a setting in GIT_CONFIG_*, may change an answer.
ELSEWHERE = re.compile(r"GIT_(DIR|WORK_TREE|INDEX_FILE|COMMON_DIR|OBJECT_DIRECTORY|ALTERNATE_OBJECT_DIRECTORIES|CONFIG.*|ATTR.*|NAMESPACE)", re.I)
PLAIN = re.compile(r"[A-Za-z0-9_./-]+")  # names that Git prints without quotes
NO_REPOSITORY = b"fatal: not a git repository (or any of the parent directories): .git\n"
real_run = subprocess.run
_trees, _outside, _checkouts, _lists = {}, {}, {}, {}


class AskGit(Exception):
    """Only the real Git knows."""


class NoRepository(Exception):
    """Git finds no repository here."""


def _nowhere(root):
    """Whether Git would find neither a repository nor a bare one, from `root` up."""
    here = root.resolve(strict=True)
    if not here.is_dir(): raise AskGit("no folder")
    return not any(os.path.lexists(folder / name) for folder in (here, *here.parents, *root.absolute().parents) for name in (".git", "HEAD", "objects", "refs"))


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
    if (common / "refs/replace").exists() or b" refs/replace/" in _read(common / "packed-refs"): raise AskGit("replaced objects")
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


def restat(root, index):
    """Give `index`, of the same files as those in `root`, the times and sizes of these files, as `git update-index --refresh` does."""
    data = bytearray(index); count, at = struct.unpack(">I", data[8:12])[0], 12
    if data[:8] != b"DIRC\0\0\0\2": raise AskGit("index")
    for _ in range(count):
        end = data.index(b"\0", at + 62); info = os.stat(root / data[at + 62:end].decode("utf-8")); few = lambda number: number & 0xFFFFFFFF
        times = few(info.st_ctime_ns // 10**9), info.st_ctime_ns % 10**9, few(info.st_mtime_ns // 10**9), info.st_mtime_ns % 10**9
        data[at:at + 24] = struct.pack(">6I", *times, *((0, 0) if os.name == "nt" else (few(info.st_dev), few(info.st_ino))))
        data[at + 28:at + 40] = struct.pack(">3I", *((0, 0) if os.name == "nt" else (few(info.st_uid), few(info.st_gid))), few(info.st_size))
        at += (end - at + 8) // 8 * 8
    return bytes(data[:-20]) + hashlib.sha1(data[:-20]).digest()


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
    """{name: (blob, mode)}. A commit is the same in every repository that has it, so Git is asked once for each."""
    key = commit
    if key not in _trees or not (common / "objects" / commit[:2] / commit[2:]).is_file():
        ran = real_run(["git", "-C", str(root), "--no-replace-objects", "ls-tree", "-r", "-z", commit], capture_output=True, timeout=60)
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


def _user_files():
    """What the user's own settings say, as a key. The place of the files does not matter: `_outside_values` refuses settings that name others."""
    home = Path(os.environ.get("HOME") or os.environ.get("USERPROFILE") or "/"); xdg = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "git"
    return hashlib.sha256(repr([_read(one) for one in (home / ".gitconfig", xdg / "config", xdg / "attributes")]).encode()).hexdigest()


def _outside_values():
    """core.autocrlf as set outside the repository, asked once for the same user files. Asks Git where more is set than that."""
    key = _user_files()
    if key not in _outside:
        ask = lambda *words: real_run(["git", "-C", tempfile.gettempdir(), *words], capture_output=True, timeout=60)  # not in a repository, whose own settings would count
        said = [row.split(None, 2) for row in ask("config", "--show-scope", "--get-regexp", r"^(core\.(autocrlf|safecrlf|attributesfile|hookspath)|include.*|worktree\..*)").stdout.decode("utf-8").lower().splitlines()]
        said = [row[1:] for row in said if row[0] in ("system", "global")]
        rules = [ask("var", name) for name in ("GIT_ATTR_SYSTEM", "GIT_ATTR_GLOBAL")]
        # Git for Windows comes with rules of the form `*.doc diff=astextplain`, which are only about how a change is shown.
        plain = all(one.returncode == 0 and not re.search(rb"text|eol|crlf|binary|filter|ident|encoding|\[attr\]", re.sub(rb"(?m)^#.*$|\sdiff=\w+", b"", _read(Path(os.fsdecode(one.stdout).strip())))) for one in rules)
        _outside[key] = [row[1] for row in said] if plain and all(len(row) == 2 and row[0] == "core.autocrlf" for row in said) else None
    if _outside[key] is None: raise AskGit("settings outside")
    return _outside[key]


def _settings_list(root, common):
    """All settings as Git lists them, asked once for the same files. `_places` and `_outside_values` refuse settings that name other files."""
    _outside_values(); key = _read(common / "config"), _user_files()
    if key not in _lists:
        done = real_run(["git", "-C", str(root), "config", "--list", "-z"], capture_output=True, timeout=60)
        if done.returncode or key != (_read(common / "config"), _user_files()): raise AskGit("settings")  # or changed meanwhile
        _lists[key] = done.stdout
    return _lists[key]


def _converts(common):
    """Whether Git stores the lines of a text file with LF, where no attribute says anything about it."""
    settings = _read(common / "config").lower().replace(b"\r", b"")
    here = re.findall(rb"(?m)^\s*autocrlf = (\w+)$", settings)
    if len(here) != settings.count(b"crlf") or len(here) > 1: raise AskGit("line ending settings")
    value = ([*_outside_values(), *(one.decode() for one in here)] or ["false"])[-1]
    if value not in ("true", "false", "input"): raise AskGit("line ending settings")
    return value != "false"


def _blob(data): return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _changed(root, places, commit, *, status=False):
    """The tracked names that `git diff <commit>` reports."""
    own, common, modes = places
    index, _ = _index(own); disk = _disk(root); tree = _tree(root, common, commit)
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
        lines = data.replace(b"\r\n", b"\n")
        same = _blob(data) == blob
        if not same and (lines == data or _blob(lines) != blob): names.add(name); continue
        if status and seen[2] != now[2]: raise AskGit("size")  # `git status` stops at the size, whatever the content
        # `git diff` lists a binary file whose times alone are new.
        if seen != now and (re.search(BINARY, lines) or re.search(rb"binary|diff", rules)): raise AskGit("binary")
        if lines == data: continue
        # Only line endings can differ. Git leaves them alone in a file that has them in the index too.
        if re.search(rb"text|eol|crlf|binary", rules): raise AskGit("line ending rules")
        if listed != blob: raise AskGit("line endings")
        if same or _converts(common): continue
        if seen[:3] == now[:3]: raise AskGit("line endings")  # Git does not look into the file
        names.add(name)
    return names, index, disk, tree


def _is_link(path): return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)  # a junction too


def _empty(folder):
    """Remove what is in `folder`, its `.git` last: until then Git still knows it."""
    for item in sorted(folder.iterdir(), key=lambda item: item.name == ".git"):
        if _is_link(item): raise AskGit("link")  # it came after the look at the files; never follow it
        if item.is_dir(): _empty(item); item.rmdir(); continue
        try: item.unlink()
        except PermissionError: item.chmod(0o600); item.unlink()  # read-only, on Windows


def _add_worktree(root, target, base):
    """The first worktree of a commit is made by Git. The next ones, with the same settings, get the same files."""
    own, common, _ = _places(root); commit = _head(own) if base == "HEAD" else base
    if own != common or not COMMIT.fullmatch(commit) or not target.is_absolute() or os.path.lexists(target): raise AskGit("worktree")
    if not (common / "objects" / commit[:2] / commit[2:]).is_file(): raise AskGit("commit")
    if any(item.suffix != ".sample" for item in (common / "hooks").glob("*")) or b"hookspath" in _read(common / "config").lower(): raise AskGit("hooks")
    key = commit, _read(common / "config"), _read(common / "info/attributes"), _user_files()
    admin = common / "worktrees" / target.name
    if os.path.lexists(admin): raise AskGit("name in use")
    lines = lambda: {"gitdir": (target.resolve() / ".git").as_posix() + "\n", "pointer": "gitdir: " + admin.resolve().as_posix() + "\n"}
    if key not in _checkouts:
        done = real_run(["git", "-C", str(root), "worktree", "add", "--detach", str(target), base], capture_output=True, timeout=60)
        try:
            if done.returncode: raise AskGit("refused")
            files = {name: (path.read_bytes(), path.stat().st_mode) for name, path in _disk(target).items()}
            kept = {name: path.read_bytes() for name, path in _disk(admin).items()}
            if kept.pop("gitdir", b"").decode() == lines()["gitdir"] and (target / ".git").read_text(encoding="utf-8") == lines()["pointer"] and kept.keys() == {"HEAD", "ORIG_HEAD", "commondir", "index", "logs/HEAD"}:
                _index(admin); _checkouts[key] = files, kept, sorted(path.relative_to(admin) for path in admin.rglob("*") if path.is_dir()), done.stdout
        except (AskGit, OSError, ValueError, IndexError, struct.error): pass  # not one to copy; Git's answer stands
        return done
    if any(_read(one / "gitdir").decode("utf-8") == lines()["gitdir"] for one in (common / "worktrees").glob("*")): raise AskGit("registered")
    _outside_values(); files, kept, folders, out = _checkouts[key]; mine = []
    try:
        for folder in (admin, target): folder.parent.mkdir(parents=True, exist_ok=True); folder.mkdir(); mine.append(folder)  # fails for the second of two callers
        for folder in folders: (admin / folder).mkdir()  # `logs`, and an empty `refs` from newer versions of Git
        (admin / "locked").write_bytes(b"initializing")
        (admin / "gitdir").write_bytes(lines()["gitdir"].encode()); (target / ".git").write_bytes(lines()["pointer"].encode())
        for name, (data, mode) in files.items():
            (target / name).parent.mkdir(parents=True, exist_ok=True); (target / name).write_bytes(data)
            if os.name != "nt": (target / name).chmod(mode)
        for name, data in kept.items(): (admin / name).write_bytes(restat(target, data) if name == "index" else data)
        (admin / "locked").unlink()
    except BaseException:
        for folder in mine: shutil.rmtree(folder, ignore_errors=True)
        raise
    return subprocess.CompletedProcess(None, 0, out, b"")


def _remove_worktree(root, target):
    if _is_link(target): raise AskGit("link")
    own, common, _ = _places(root); there, shared, _ = _places(target)
    if own != common or shared.resolve() != common.resolve() or there.parent != common.resolve() / "worktrees": raise AskGit("worktree")
    if (there / "gitdir").read_text(encoding="utf-8").strip() != (target.resolve() / ".git").as_posix(): raise AskGit("moved")
    _disk(target)  # no links, no nested repositories
    _empty(target)
    try: target.rmdir(); code = 0
    except OSError: code = 255  # in use, on Windows: Git too reports it and forgets the worktree
    shutil.rmtree(there)
    try: there.parent.rmdir()
    except OSError: pass  # others are left
    return subprocess.CompletedProcess(None, code, b"", b"error: failed to delete" if code else b"")


def write(root, words):
    """The two commands that change something: a disposable worktree comes and goes for each Task and each review."""
    if any(ELSEWHERE.fullmatch(name) for name in os.environ): raise AskGit("environment")
    if words[:3] == ("worktree", "add", "--detach") and len(words) == 5: return _add_worktree(Path(root), Path(words[3]), words[4])
    if words[:4] == ("worktree", "remove", "--force", "--force") and len(words) == 5: return _remove_worktree(Path(root), Path(words[4]))
    raise AskGit("command")


def answer(root, words):
    """What Git would print, as bytes, or AskGit."""
    root = Path(root)
    if any(ELSEWHERE.fullmatch(name) for name in os.environ): raise AskGit("environment")
    if words[:2] == ("rev-parse", "--path-format=absolute") and _nowhere(root): raise NoRepository
    places = own, common, _ = _places(root)
    if words == ("config", "--list", "-z"): return _settings_list(root, common)
    if words == ("rev-parse", "HEAD"): return _head(own).encode() + b"\n"
    if words == ("rev-parse", "--verify", "HEAD^{commit}"):
        commit = _head(own)
        if not (common / "objects" / commit[:2] / commit[2:]).is_file(): raise AskGit("commit")
        return commit.encode() + b"\n"
    if words == ("rev-parse", "--is-inside-work-tree"): return b"true\n"
    if words == ("rev-parse", "--git-path", "index") and own == root / ".git": return b".git/index\n"
    if words[:1] == ("rev-parse",):
        kinds = {"--git-dir": own, "--git-common-dir": common, "--show-toplevel": root}
        asked = words[2:] if words[1:2] == ("--path-format=absolute",) else words[1:] if words == ("rev-parse", "--git-common-dir") else ()
        if not asked or not set(asked) <= kinds.keys(): raise AskGit("command")
        return b"".join(os.fsencode(kinds[one].resolve().as_posix()) + b"\n" for one in asked)
    if words == ("ls-files", "-z"): return b"".join(name.encode() + b"\0" for name in _index(own)[0])
    if words == ("ls-files", "--stage", "-z"): return b"".join(b"%o %s 0\t%s\0" % (mode, blob.encode(), name.encode()) for name, (blob, mode, _) in _index(own)[0].items())
    if words in (("ls-files", "--others", "-z"), ("ls-files", "--others", "--exclude-standard", "-z"), ("ls-files", "-co", "--exclude-standard", "-z")):
        index, _ = _index(own); disk = _disk(root); _one_spelling(disk, index); new = disk.keys() - index.keys()
        if new and "--exclude-standard" in words: raise AskGit("ignored or not")
        return b"".join(name.encode() + b"\0" for name in (index if "-co" in words else sorted(new)))
    if words == ("ls-tree", "-r", "HEAD") or words[:2] == ("ls-tree", "--name-only") and words[3:] == ("--", "pyproject.toml") and COMMIT.fullmatch(words[2]):
        tree = _tree(root, common, _head(own) if words[1] == "-r" else words[2])
        if not all(map(PLAIN.fullmatch, tree)): raise AskGit("names")
        if words[1] == "-r": return b"".join(b"%o blob %s\t%s\n" % (mode, blob.encode(), name.encode()) for name, (blob, mode) in tree.items())
        if any(name.startswith("pyproject.toml/") for name in tree): raise AskGit("folder")
        return b"pyproject.toml\n" if "pyproject.toml" in tree else b""
    if words[:-1] == DIFF and (words[-1] == "HEAD" or COMMIT.fullmatch(words[-1])):
        names = _changed(root, places, _head(own) if words[-1] == "HEAD" else words[-1])[0]
        return b"".join(b"0\t0\t" + name.encode() + b"\0" for name in sorted(names))
    if words == ("status", "--porcelain"):
        names, index, disk, tree = _changed(root, places, _head(own), status=True)
        if disk.keys() - index.keys() or {name: one[:2] for name, one in index.items()} != tree or not all(map(PLAIN.fullmatch, names)): raise AskGit("new or staged")
        return b"".join(b" %s %s\n" % (b"M" if name in disk else b"D", name.encode()) for name in sorted(names))
    raise AskGit("command")


def _question(args, options):
    """(folder, the words after it), or None for a call that is no plain question."""
    if not isinstance(args, list) or not options.get("capture_output") or not options.keys() <= {"capture_output", "timeout", "check", "env"}: return None
    if options.get("env") is not None and {**options["env"], "GIT_TERMINAL_PROMPT": ""} != {**os.environ, "GIT_TERMINAL_PROMPT": ""}: return None
    args = [args[0], *args[2:]] if args[1:2] == ["--no-optional-locks"] else args
    return (args[2], tuple(args[3:])) if args[:2] == ["git", "-C"] else None


def run(*popenargs, **options):
    args = popenargs[0] if len(popenargs) == 1 else None
    if (asked := _question(args, options)):
        try:
            if asked[1][:1] == ("worktree",): done = write(*asked); done.args = args
            else: done = subprocess.CompletedProcess(args, 0, answer(*asked), b"")
        except NoRepository: done = subprocess.CompletedProcess(args, 128, b"", NO_REPOSITORY)
        except (AskGit, OSError, ValueError, IndexError, struct.error): done = None
        if done and not (done.returncode and options.get("check")):
            sys.audit("subprocess.Popen", "git", args, None, None)  # tests/git_sites.py counts the question as before
            return done
    return real_run(*popenargs, **options)


def install():
    if os.environ.get(FLAG) != "1": return
    subprocess.run = run
    try:
        if OUTSIDE in os.environ: _outside.update(json.loads(os.environ[OUTSIDE]))
        elif not any(ELSEWHERE.fullmatch(name) for name in os.environ): _outside_values()
    except (AskGit, OSError, TypeError, ValueError, subprocess.SubprocessError): pass
    os.environ[OUTSIDE] = json.dumps(_outside)
