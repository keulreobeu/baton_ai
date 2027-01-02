"""SKILL-GUARD-001: a skill reaches an AI only with the exact content that a person approved.

An approval belongs to the hash of all files of a skill, not to its name or place. So a copy of the
same skill needs no second one, and any change needs a new one. Nothing here runs, imports or asks
an AI about a skill; `skill_rules` reads the files as text.
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sysconfig
import tempfile
import time

from . import skill_rules
from .contracts import HarnessError, digest, person
from .untouched import scan

NOT_APPROVED = "skills_not_approved"
MARKER = ".baton-flow-install.json"  # written next to BATON's own skill by its installer
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SOURCE = re.compile(r"(?:https://github\.com/)?([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?")
COMMIT = re.compile(r"[0-9a-f]{40}")
HOSTS = {"claude": ".claude/skills", "codex": ".agents/skills", "antigravity": ".agents/skills"}
HOST_FOLDERS = {".claude": {"skills", "commands"}, ".agents": {"skills", "workflows"}, ".agent": {"skills", "workflows"}, ".codex": {"skills", "prompts"}}
NOT_SEARCHED = {".git", "node_modules", ".venv", ".local_runtime"}
MAX_FILES, MAX_BYTES, GIT_SECONDS = 2000, 20_000_000, 180
_DEVICES = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|com[0-9\u00b9\u00b2\u00b3]|lpt[0-9\u00b9\u00b2\u00b3])(?:\..*)?", re.I)
_DESKTOP = {".ds_store", "desktop.ini", "thumbs.db"}  # written by the system next to the skills
_EMPTY = hashlib.sha256(b"").hexdigest()
_GIT_DATA = {"index", "index.lock", "head", "orig_head", "fetch_head", "commit_editmsg", "packed-refs", "shallow", "logs", "refs", "objects"}


# --- where the AIs look -------------------------------------------------------------------
def _link(path) -> bool:
    """A symbolic link or a junction. A folder that OneDrive manages is neither."""
    from .untouched import _is_link
    try: return _is_link(os.lstat(path))
    except OSError: return False


def _listed(folder) -> list[str]:
    try:
        with os.scandir(folder) as found: return sorted(entry.path for entry in found)
    except (FileNotFoundError, NotADirectoryError): return []
    except OSError: raise _unreadable(folder) from None


def _unreadable(path):
    error = HarnessError("skills_unreadable"); error.where = [str(path)]
    return error


def _entries(folder):
    """Everything in a folder of skills, also through a link, and loose files too: some AIs read those as well."""
    return [Path(path) for path in _listed(folder) if os.path.basename(path).casefold() not in _DESKTOP]


def _deep(folder, levels):
    found = [Path(folder)]
    for _ in range(levels): found = [path for top in found for path in _entries(top)]
    return found


def _host(folder, kind) -> list[Path]:
    """The skills in one `.claude`, `.agents`, `.agent` or `.codex` folder."""
    found = []
    for path in _listed(folder):
        name = os.path.basename(path).casefold()
        if name in HOST_FOLDERS[kind]: found += _entries(path)
        elif name == "skills.json": found.append(Path(path))  # names other folders to load skills from
    return found


def _between_versions(path) -> bool:
    """Whether this is the folder where Claude Code puts new and old versions while it copies skills from the account.
    It loads a SKILL.md lying directly in there, but nothing from the folders inside, so only folders may be left out."""
    try: return path.name == ".staging" and path.parents[1].name == "synced" and path.parents[2].name == "skills" and not _link(path) and path.is_dir() and all(inside.is_dir() and not _link(inside) for inside in _entries(path))
    except (OSError, HarnessError): return False


def _synced(folder) -> list[Path]:
    """The skills that Claude Code copies from the account: one folder for each account, with the skills in it."""
    found = []
    for path in _entries(folder):
        inside = _entries(path) if path.is_dir() and not (path / "SKILL.md").exists() else None
        found += [path] if inside is None else [item for item in inside if not (item.name == ".last-complete-round" and _matches(item, rb"[0-9a-f-]{36}( [\w-]{1,24}(,[\w-]{1,24}){0,7})?\s?")) and not _between_versions(item)]
    return found


def _plugin_caches() -> list[Path]:
    """The folders where Claude Code and Codex keep plugins, as MARKET/PLUGIN/VERSION."""
    home, env = Path.home(), os.environ
    return [*(Path(env.get("CLAUDE_CODE_PLUGIN_CACHE_DIR") or claude / "plugins") / "cache" for claude in (Path(env.get("CLAUDE_CONFIG_DIR") or home / ".claude"), home / ".claude")),
            *(codex / "plugins/cache" for codex in (Path(env.get("CODEX_HOME") or home / ".codex"), home / ".codex"))]


def label(path) -> str:
    """What a person calls it. The folder of a plugin is only its version, so its name goes first."""
    path = Path(path)
    return f"{path.parent.name} {path.name}" if len(path.parents) > 2 and path.parents[2] in _plugin_caches() else path.name


def user_places() -> list[Path]:
    """Every skill, command and plugin of this user that Claude Code, Codex or Antigravity loads from its documented folders."""
    home, env, found = Path.home(), os.environ, []
    # The folders in the home count even when a setting moves them: an AI that works below the home climbs to them.
    for claude in {Path(env.get("CLAUDE_CONFIG_DIR") or home / ".claude"), home / ".claude"}:
        found += [path for path in _host(claude, ".claude") if path != claude / "skills/synced"] + _synced(claude / "skills/synced") + _synced(claude / "plugins/synced")
    for codex in {Path(env.get("CODEX_HOME") or home / ".codex"), home / ".codex"}:
        found += [path for path in _host(codex, ".codex") if path != codex / "skills/.system"]  # `.system` is Codex's own, written again at each update
    for cache in dict.fromkeys(_plugin_caches()): found += _deep(cache, 3)
    found += _host(home / ".agents", ".agents") + _host(home / ".agent", ".agent")
    gemini = home / ".gemini"
    for name in ("config", "antigravity-cli", "antigravity", ""):
        for kind in ("skills", "plugins", "workflows", "global_workflows", "global_skills"): found += _entries(gemini / name / kind)
        found += [path for path in (gemini / name / "skills.json",) if path.exists()]
    return found


def project_places(root) -> list[Path]:
    """The skills in a project's folder and below it: Claude Code also loads those of a folder it works in."""
    root = Path(os.path.abspath(root))
    found, folders = [], [root]
    for above in root.parents:  # the AIs also climb; the user's own folder is in `user_places`
        if above == Path.home(): continue
        for kind in HOST_FOLDERS: found += _host(above / kind, kind)
    if root.name.casefold() in HOST_FOLDERS: found += _host(root, root.name.casefold())
    while folders:
        folder = folders.pop()
        try:
            with os.scandir(folder) as entries: inside = [(entry.name.casefold(), Path(entry.path), _link(entry.path)) for entry in entries if _link(entry.path) or entry.is_dir()]
        except FileNotFoundError: continue
        except OSError: raise _unreadable(folder) from None
        for name, path, link in inside:
            if name in HOST_FOLDERS: found += _host(path, name)  # also through a link, but no deeper
            if not link and name not in NOT_SEARCHED and (folder.name.casefold(), name) != (".claude", "worktrees"): folders.append(path)
    return sorted(set(found))


# --- the content of one skill ---------------------------------------------------------------
def contents(path, _above=()) -> dict:
    """{file: [kind, hash]} of a skill's folder, or of a single file. The hash of a link covers what it leads to."""
    path = Path(path)
    folder = path.is_dir()
    above = (*_above, Path(os.path.realpath(path))) if folder else _above
    found = scan(path) if folder else scan_one(path)
    if path.name == "manifest.json" and not folder and path.parent.parent.name == "synced" and found[path.name][0] == "file":
        found[path.name] = ["file", False, _without_time(path, found[path.name][2]), None]
    if path.name == ".marketplaces.json" and not folder and path.parent.parent.name == "synced" and path.parents[2].name == "plugins" and found[path.name][0] == "file":
        found[path.name] = ["file", False, _without_stamps(path, found[path.name][2]), None]
    if folder:
        for name in map(os.path.basename, _listed(path)):
            if name.casefold() == ".git": found[name] = ["repository", False, _repository(path / name), None]  # `scan` leaves it out
        if ".orphaned_at" in found and found[".orphaned_at"][0] == "file" and _matches(path / ".orphaned_at", rb"[0-9TZ:.+\-]{0,40}\s?"): del found[".orphaned_at"]  # Claude Code marks an old plugin version with it
    def linked(name, own):
        target = Path(os.path.realpath(path / name if folder else path))
        if not target.exists(): return own
        if any(top.is_relative_to(target) for top in above): raise HarnessError("skills_unreadable")  # it leads back to itself
        return digest([own, fingerprint(contents(target, above))])
    return {name: [entry[0], linked(name, entry[2]) if entry[0] == "link" else entry[2]] for name, entry in found.items()}


def _matches(path, pattern) -> bool:
    try: return not _link(path) and path.stat().st_size <= 300 and bool(re.fullmatch(pattern, path.read_bytes()))
    except OSError: return False


def _object(path):
    """The JSON of a file, or None when it cannot be read or names something twice."""
    def once(pairs):
        if len({name for name, _ in pairs}) != len(pairs): raise ValueError
        return dict(pairs)
    try: return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=once)
    except (OSError, ValueError, RecursionError): return None


def _without_time(path, own):
    """The list of synced skills, whose descriptions an AI reads, without the time that changes at every sync."""
    body = _object(path)
    if not isinstance(body, dict) or not isinstance(body.pop("lastUpdated", None), int): return own
    return _digest_or(body, own)


def _without_stamps(path, own):
    """The list of synced plugin markets without the mark of the server's answer and the times. Names and sources still count."""
    body = _object(path)
    if not isinstance(body, dict) or not isinstance(body.get("rows"), list) or not all(isinstance(row, dict) for row in body["rows"]): return own
    def stamp(pattern, value): return isinstance(value, str) and re.fullmatch(pattern, value)
    if not stamp(r'(?:W/)?"?[A-Za-z0-9+/=_-]{1,100}"?', body.pop("etag", None)): return own
    if not all(stamp(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]{5,20}(?:Z|[+-][0-9]{2}:[0-9]{2})?", row.pop("updated_at", None)) for row in body["rows"]): return own
    return _digest_or(body, own)


def _digest_or(body, own):
    """JSON can hold what a hash cannot take, as NaN or half a character. Then the whole file counts."""
    try: return digest(body)
    except (ValueError, RecursionError): return own


def _repository(path):
    """The hash of what can make Git run something. Its own data changes with every look and is no text for an AI."""
    if _link(path): raise HarnessError("skills_unreadable")
    if not path.is_dir(): return digest(sorted((name, *entry[:3]) for name, entry in scan_one(path).items()))
    found = {name: entry for name, entry in scan(path).items() if name.split("/")[0].casefold() not in _GIT_DATA}
    if any(entry[0] == "link" for entry in found.values()): raise HarnessError("skills_unreadable")
    return digest(sorted((name, *entry[:3]) for name, entry in found.items()))


def _caches(found) -> list[str]:
    """What Python writes next to a script that ran. It can hold other code than the script, so it is never just ignored."""
    def ours(name):
        folder, _, last = name.rpartition("/")
        return folder.split("/")[-1] == "__pycache__" and last.endswith(".pyc") and found[name][0] == "file" and f"{folder[:-len('__pycache__')]}{last.split('.')[0]}.py" in found
    return [name for name in found if ours(name)]


def _without_caches(path, found, known):
    """The content after removing Python's caches, if that leaves an approved skill. Python writes them again when needed."""
    caches = _caches(found)
    if not caches: return found
    clean = {name: entry for name, entry in found.items() if name not in caches}
    if fingerprint(clean) not in known and not _own(path, clean): return found
    try:
        for name in caches: (Path(path) / name).unlink(missing_ok=True)
        return contents(path)
    except (OSError, HarnessError): return found


def scan_one(path):
    from .untouched import _read
    try: return {Path(path).name: _read(path)}
    except OSError: raise HarnessError("workspace_scan_failed") from None


def fingerprint(found) -> str:
    return digest(sorted((name, *entry) for name, entry in found.items()))


_shipped_now = _shipped_from = None


def _shipped() -> dict:
    """The files of the skill that comes with this BATON."""
    global _shipped_now, _shipped_from
    if _shipped_now is None:
        # A checkout, `pip install --target`, and a normal install.
        source = next((path for path in (Path(__file__).parents[2] / "skills/baton-flow", Path(__file__).parents[1] / "share/baton/skills/baton-flow",
                                         Path(sysconfig.get_path("data")) / "share/baton/skills/baton-flow") if (path / "SKILL.md").is_file()), None)
        _shipped_now, _shipped_from = contents(source) if source else {}, source
    return _shipped_now


def _own(path, found) -> bool:
    if MARKER not in found or not _shipped(): return False
    try: marker = json.loads((Path(path) / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError): return False
    files = {name: entry for name, entry in found.items() if name != MARKER}
    return files == _shipped() and marker == {"schema_version": 1, "owner": "baton-flow", "files": {name: entry[1] for name, entry in files.items()}}


def keep_line_endings(root):
    """Git for Windows rewrites line endings by default, and a skill whose bytes changed is no longer the approved one."""
    for kind in dict.fromkeys(place.split("/")[0] for place in HOSTS.values()):
        attributes = Path(root) / kind / ".gitattributes"
        if (Path(root) / ".git").exists() and (Path(root) / kind / "skills").is_dir() and not _link(attributes.parent) and not os.path.lexists(attributes):
            attributes.write_bytes(b"skills/** -text\n")


def update_own(root) -> dict:
    """Put the baton-flow of this BATON where an untouched one of an earlier version is. Changed ones stay as they are."""
    import runpy
    _shipped()
    source = _shipped_from
    if source is None: raise HarnessError("skill_not_found")
    install = runpy.run_path(str(source.parents[1] / "scripts/install_flow_skill.py"))["install"]
    rows = []
    for path in dict.fromkeys(project_places(root) + user_places()):
        host = {".claude": "claude", ".agents": "codex"}.get(path.parent.parent.name)
        if path.name != "baton-flow" or path.parent.name != "skills" or host is None: continue
        try: status = install(source, path.parents[2], host)["status"]
        except ValueError as error: status = str(error)  # the installer's own codes
        except OSError: status = "skill_update_failed"  # the earlier one is still there
        rows.append({"place": str(path), "status": status})
    keep_line_endings(root)
    return {"skills": rows}


# --- the record of this user ------------------------------------------------------------------
def home() -> Path:
    from .memory import baton_home
    return Path(os.path.abspath(baton_home())) / "skills"


_TABLES = """CREATE TABLE IF NOT EXISTS approved(fingerprint TEXT PRIMARY KEY, name TEXT, source TEXT, version TEXT, by TEXT, at REAL, exceptions TEXT);
CREATE TABLE IF NOT EXISTS places(path TEXT PRIMARY KEY, fingerprint TEXT);
CREATE TABLE IF NOT EXISTS waiting(id TEXT PRIMARY KEY, name TEXT, source TEXT, version TEXT, fingerprint TEXT, root TEXT, at REAL);"""


def _open(write=False):
    """The record, or None when there is none yet. One that cannot be read is an error, never an empty one."""
    path = home() / "skills.sqlite3"
    if not write and not path.exists(): return None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(path, timeout=10); c.row_factory = sqlite3.Row
        c.executescript(_TABLES)
        return c
    except (OSError, sqlite3.Error): raise HarnessError("skills_record_unreadable") from None


def _rows(query, *values):
    c = _open()
    if c is None: return []
    try:
        with closing(c): return [dict(row) for row in c.execute(query, values)]
    except sqlite3.Error: raise HarnessError("skills_record_unreadable") from None


def _change(*steps):
    """All of these or none."""
    c = _open(write=True)
    try:
        with closing(c), c:
            c.execute("BEGIN IMMEDIATE")
            for query, values in steps: c.execute(query, values)
    except sqlite3.Error: raise HarnessError("skills_record_unreadable") from None


# --- before an AI starts ------------------------------------------------------------------------
def _places(folders):
    """[(path, content or None)] of everything an AI could load in these folders and from the user's own."""
    found = []
    for path in dict.fromkeys([place for folder in folders for place in project_places(folder)] + user_places()):
        try: found.append((path, contents(path)))
        except HarnessError: found.append((path, None))
    return [(path, inside) for path, inside in found if inside != {} and not (inside is not None and all(entry == ["file", _EMPTY] for entry in inside.values()))]  # empty folders and files say nothing to an AI


def unapproved(*folders) -> list[str]:
    """The names of skills that nobody approved as they are now. [] means an AI may start here."""
    places = _places(folders)
    if not places: return []
    known = {row["fingerprint"] for row in _rows("SELECT fingerprint FROM approved")}
    places = [(path, None if found is None else _without_caches(path, found, known)) for path, found in places]
    return sorted({label(path) for path, found in places if found is None or fingerprint(found) not in known and not _own(path, found)})


def require(*folders) -> None:
    names = unapproved(*folders)
    if names:
        error = HarnessError(NOT_APPROVED); error.where = names[:50]
        raise error


# --- what a person sees and approves --------------------------------------------------------------
def _token(*parts): return digest(list(parts))[:16]


_seen = {}  # fingerprint: findings, for as long as this program runs


def _findings(path, found):
    """The rules' answer, kept while the content stays the same: the lounge asks again at each look and each approval."""
    key, exact = fingerprint(found), set()
    items = _seen.get(key)
    if items is None:
        items = skill_rules.findings(path, found, exact)
        if exact != set(found): return items  # not kept: a link, a file that could not be read, or other bytes than were hashed
        if len(_seen) >= 1000: _seen.clear()
        _seen[key] = items
    return list(items)


def listing(*folders) -> list[dict]:
    """Every skill with its state. Copies with the same content are one line with several places."""
    known = {row["fingerprint"]: row for row in _rows("SELECT * FROM approved")}
    before = {row["path"] for row in _rows("SELECT path FROM places")}
    rows = {}
    for path, found in _places(folders):
        if found is None:
            rows[str(path)] = {"id": None, "name": label(path), "places": [str(path)], "state": "unreadable", "findings": [], "token": None}
            continue
        found = _without_caches(path, found, known)
        key = fingerprint(found)
        if key in rows:
            rows[key]["places"].append(str(path))
            if rows[key]["state"] == "unknown" and str(path) in before: rows[key]["state"] = "changed"
            continue
        state = "baton" if _own(path, found) else "approved" if key in known else "changed" if str(path) in before else "unknown"
        findings = _findings(path, found) if state in {"unknown", "changed"} else []
        if _link(path) and state in {"unknown", "changed"}: findings.append(skill_rules.note("linked_place", path.name, os.path.realpath(path)))
        rows[key] = {"id": key, "name": label(path), "places": [str(path)], "state": state, "findings": findings,
                     "files": len(found), "approval": known.get(key) and {name: known[key][name] for name in ("source", "version", "by", "at")}}
    for row in rows.values():
        if row["id"]: row["token"] = _token(row["id"], [item["id"] for item in row["findings"]])
    return sorted(rows.values(), key=lambda row: (row["state"] in {"approved", "baton"}, row["name"]))


def _allowed(findings, exceptions):
    """Each refused finding has to be named by the person, and nothing else can be."""
    refused = {item["id"]: item for item in findings if item["refused"]}
    if set(exceptions) != set(refused): raise HarnessError("skill_exceptions_required" if set(refused) - set(exceptions) else "skill_exception_unknown")
    return json.dumps([[item["rule"], item["path"]] for item in refused.values()], ensure_ascii=False)


def _approve(key, name, source, version, by, exceptions):
    return ("INSERT OR REPLACE INTO approved VALUES(?,?,?,?,?,?,?)", (key, name, source, version, by, time.time(), exceptions))


def register(folders, choices, by) -> dict:
    """Approve skills that are already there: [{id, token, exceptions}] as `listing` showed them. All or none."""
    by = person(by)
    rows, steps = {row["id"]: row for row in listing(*folders) if row["id"]}, []
    if not choices: raise HarnessError("skill_choice_required")
    for choice in choices:
        row = rows.get(choice["id"])
        if row is None or row["token"] != choice["token"] or row["state"] not in {"unknown", "changed"}: raise HarnessError("skill_changed_since_shown")
        steps.append(_approve(row["id"], row["name"], "already installed", None, by, _allowed(row["findings"], choice.get("exceptions", []))))
        steps += [("INSERT OR REPLACE INTO places VALUES(?,?)", (place, row["id"])) for place in row["places"]]
    _change(*steps)
    return {"approved": [rows[choice["id"]]["name"] for choice in choices]}


def revoke(key) -> dict:
    row = next(iter(_rows("SELECT name FROM approved WHERE fingerprint=?", key)), None)
    if row is None: raise HarnessError("skill_unknown")
    _change(("DELETE FROM approved WHERE fingerprint=?", (key,)))
    return {"revoked": row["name"]}


# --- fetching without running anything ----------------------------------------------------------------
def _git(folder, *args, limit=None):
    """Git with only plain https, no stored login, no hook and no filter. Its answer as bytes."""
    env = {**{name: value for name, value in os.environ.items() if not name.upper().startswith("GIT_")}, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "GIT_LFS_SKIP_SMUDGE": "1",
           "GIT_CONFIG_GLOBAL": str(Path(folder) / "no-settings"), "HOME": str(folder), "USERPROFILE": str(folder), "XDG_CONFIG_HOME": str(folder)}  # no address rewriting, token or login of the user
    command = ["git", "-c", "protocol.allow=never", "-c", "protocol.https.allow=always", "-c", "credential.helper=", "-c", "core.askPass=", "-c", "core.hooksPath=" + os.devnull,
               "-c", "core.fsmonitor=false", "-c", "fetch.recurseSubmodules=false", "-c", "maintenance.auto=false", "-C", str(folder), *args]
    try: done = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL, timeout=GIT_SECONDS, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired): raise HarnessError("skill_fetch_failed") from None
    if done.returncode: raise HarnessError("skill_fetch_failed")
    return done.stdout


def _safe_name(name):
    parts = name.split("/")
    return not any(part in {"", ".", ".."} or part.casefold() == ".git" or part != part.rstrip(". ") or _DEVICES.fullmatch(part) or not part.isprintable() or re.search(r'[\\:*?"<>|]', part) for part in parts) and len(name) <= 200


def _checked(files):
    """Refuse what could land outside the folder, or as another file than the one that was checked."""
    if not files: raise HarnessError("skill_not_found")
    if len(files) > MAX_FILES or sum(map(len, files.values())) > MAX_BYTES: raise HarnessError("skill_too_large")
    folded = [name.casefold() for name in files]
    folders = {"/".join(name.split("/")[:n]) for name in folded for n in range(1, name.count("/") + 1)}
    if len(set(folded)) != len(folded) or folders & set(folded) or not all(map(_safe_name, files)): raise HarnessError("skill_file_name_unsafe")
    if "SKILL.md" not in files: raise HarnessError("skill_not_found")
    return files


def _from_github(source, path, commit):
    """(files, commit, address) of one folder of one commit. The files are read out of Git; there is no checkout."""
    match = SOURCE.fullmatch(source)
    if not match or commit and not COMMIT.fullmatch(commit): raise HarnessError("skill_source_invalid")
    address = f"https://github.com/{match[1]}/{match[2]}"
    with tempfile.TemporaryDirectory(prefix="baton-skill-", ignore_cleanup_errors=True) as folder:
        _git(folder, "init", "-q", "--bare", "--template=")
        _git(folder, "fetch", "-q", "--depth=1", "--no-tags", address, commit or "HEAD")
        got = _git(folder, "rev-parse", "FETCH_HEAD^{commit}").decode().strip()
        if commit and got != commit: raise HarnessError("skill_fetch_failed")
        return _tree(folder, got, path), got, address


def _tree(folder, commit, path):
    items = []
    for line in _git(folder, "ls-tree", "-r", "-l", "-z", commit).split(b"\0"):
        if not line: continue
        head, _, raw = line.partition(b"\t")
        mode, _, sha, size = head.decode().split()
        try: items.append((mode, sha, size, raw.decode("utf-8")))
        except UnicodeError: raise HarnessError("skill_file_name_unsafe") from None
    tops = sorted({name.rpartition("/")[0] for _, _, _, name in items if name.rpartition("/")[2] == "SKILL.md"})
    if path is None:
        if len(tops) != 1:
            error = HarnessError("skill_path_required" if tops else "skill_not_found"); error.where = tops[:100]
            raise error
        path = tops[0]
    path = path.strip("/")
    inside = [(mode, sha, size, name[len(path) + 1 if path else 0:]) for mode, sha, size, name in items if not path or name.startswith(path + "/")]
    if any(mode not in {"100644", "100755"} for mode, *_ in inside): raise HarnessError("skill_has_links")
    if len(inside) > MAX_FILES or sum(int(size) for _, _, size, _ in inside) > MAX_BYTES: raise HarnessError("skill_too_large")
    return {name: _git(folder, "cat-file", "blob", sha) for _, sha, _, name in inside}


def _from_folder(folder):
    """A folder that the person already has on this computer."""
    folder, files, size = Path(folder), {}, 0
    if not folder.is_dir(): raise HarnessError("skill_not_found")
    try:
        for name, entry in scan(folder).items():
            if entry[0] != "file": raise HarnessError("skill_has_links")
            size += (folder / name).stat().st_size
            if size > MAX_BYTES or len(files) >= MAX_FILES: raise HarnessError("skill_too_large")
            files[name] = (folder / name).read_bytes()
    except OSError: raise HarnessError("skill_fetch_failed") from None
    return files


def fetch(root, source=None, *, folder=None, path=None, commit=None) -> dict:
    """Put a skill in the waiting folder, which no AI loads from. It stays there until a person answers."""
    if (source is None) == (folder is None): raise HarnessError("skill_source_invalid")
    if folder is not None: files, version, origin = _from_folder(folder), None, str(Path(folder).resolve())
    else: files, version, origin = _from_github(source, path, commit)
    name = Path(folder).resolve().name if folder is not None else (path or "").strip("/").split("/")[-1] or skill_rules.title(files) or origin.split("/")[-1]
    if not NAME.fullmatch(name) or _DEVICES.fullmatch(name): raise HarnessError("skill_name_invalid")
    _checked(files)
    if source is not None and path: origin += "/" + path.strip("/")
    key = _token(name, origin, version, str(Path(root).resolve()), time.time_ns())
    target = home() / "waiting" / key / name
    try:
        for file, data in files.items():
            (target / file).parent.mkdir(parents=True, exist_ok=True); (target / file).write_bytes(data)
        _change(("INSERT INTO waiting VALUES(?,?,?,?,?,?,?)", (key, name, origin, version, fingerprint(contents(target)), str(Path(root).resolve()), time.time())))
    except BaseException as exc:
        shutil.rmtree(target.parent, ignore_errors=True)
        if isinstance(exc, OSError): raise HarnessError("skill_store_failed") from None
        raise
    return _shown(_waiting(key))


def _waiting(key):
    row = next(iter(_rows("SELECT * FROM waiting WHERE id=?", key)), None)
    if row is None: raise HarnessError("skill_unknown")
    return row


def _shown(row):
    path = home() / "waiting" / row["id"] / row["name"]
    try: found = contents(path)
    except HarnessError: found = {}
    if not found or fingerprint(found) != row["fingerprint"]: return {**row, "state": "damaged", "findings": [], "files": [], "token": None}  # an antivirus may have taken a file
    findings = skill_rules.findings(path, found)
    for other in _rows("SELECT source FROM approved WHERE name=? AND fingerprint<>? AND source<>?", row["name"], row["fingerprint"], row["source"]):
        findings.append(skill_rules.note("same_name", row["name"], other["source"]))  # fakes take the name of a skill people know
    return {**row, "state": "waiting", "findings": findings, "files": sorted(found), "folder": str(path), "token": _token(row["fingerprint"], row["source"], row["version"], [item["id"] for item in findings])}


def waiting(root=None) -> list[dict]:
    """The fetched skills that wait for an answer, of one project or of all."""
    rows = _rows("SELECT * FROM waiting ORDER BY at") if root is None else _rows("SELECT * FROM waiting WHERE root=? ORDER BY at", str(Path(root).resolve()))
    return [_shown(row) for row in rows]


def count(root) -> int:
    """How many wait, without reading them."""
    return len(_rows("SELECT id FROM waiting WHERE root=?", str(Path(root).resolve())))


def discard(key) -> dict:
    row = _waiting(key)
    _change(("DELETE FROM waiting WHERE id=?", (key,)))
    shutil.rmtree(home() / "waiting" / key, ignore_errors=True)
    return {"discarded": row["name"]}


def approve(key, token, hosts, by, exceptions=()) -> dict:
    """Approve exactly what was shown and put it where the chosen AIs look."""
    by = person(by)
    shown = _shown(_waiting(key))
    if shown["token"] is None or shown["token"] != token: raise HarnessError("skill_changed_since_shown")
    if not hosts or set(hosts) - set(HOSTS): raise HarnessError("skill_host_invalid")
    allowed = _allowed(shown["findings"], exceptions)
    root = Path(shown["root"])
    targets = [root / folder / shown["name"] for folder in sorted({HOSTS[host] for host in hosts})]
    for target in targets: _free(root, target, shown["fingerprint"])
    source = Path(shown["folder"])
    data = {name: (source / name).read_bytes() for name in shown["files"]}  # what is installed is what was hashed below
    for target in targets: _install(root, target, data, shown["fingerprint"])
    _change(_approve(shown["fingerprint"], shown["name"], shown["source"], shown["version"], by, allowed), *[("INSERT OR REPLACE INTO places VALUES(?,?)", (str(target), shown["fingerprint"])) for target in targets])
    discard(key)
    return {"approved": shown["name"], "places": [str(target) for target in targets]}


def _free(root, target, key):
    """Refuse a link on the way, and a skill of the same name that nobody approved."""
    part = root
    for name in target.relative_to(root).parts:
        part = part / name
        if _link(part): raise HarnessError("skill_place_is_link")
    if target.exists():
        if any(os.path.basename(path).casefold() == ".git" for path in _listed(target)): raise HarnessError("skill_conflict")  # its history would be lost
        known = {row["fingerprint"] for row in _rows("SELECT fingerprint FROM approved")}
        now = fingerprint(_without_caches(target, contents(target), known))
        if now != key and now not in known: raise HarnessError("skill_conflict")


def _install(root, target, data, key):
    if target.exists() and fingerprint(contents(target)) == key: return
    runtime = root / ".local_runtime"
    if _link(runtime): raise HarnessError("skill_place_is_link")
    runtime.mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="skill-", dir=runtime))  # on the same disk, and where no AI looks
    try:
        new, old = stage / "new", stage / "old"
        for name, raw in data.items():
            (new / name).parent.mkdir(parents=True, exist_ok=True); (new / name).write_bytes(raw)
        if fingerprint(contents(new)) != key: raise HarnessError("skill_changed_since_shown")
        target.parent.mkdir(parents=True, exist_ok=True)
        keep_line_endings(root)
        _free(root, target, key)
        if target.exists(): _rename(target, old)
        try: _rename(new, target)
        except OSError:
            if old.exists(): _rename(old, target)
            raise
    except OSError: raise HarnessError("skill_store_failed") from None
    finally: shutil.rmtree(stage, ignore_errors=True)


def _rename(source, target):
    for delay in (0.05, 0.2, 0.5, 1.0, None):  # an antivirus may still read files that were just written
        try: source.rename(target); return
        except PermissionError:
            if delay is None: raise
            time.sleep(delay)
