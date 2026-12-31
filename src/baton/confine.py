"""CHANGE-CHECK-001: run a Task's checks where they can write only in their own folder and reach no other computer.

Codex brings the restriction (`codex sandbox`, no model and no quota). A setting it does not know, a Windows without
it or a missing program is a refusal here, never a run without the restriction: `Confinement` tries to write outside
first and starts nothing when that works.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import time
import tomllib
import uuid

from . import execution
from .contracts import HarnessError
from .isolation import git

UNAVAILABLE = "checks_confinement_unavailable"
CHANGED = "checks_write_limit_changed"
SETTING = "checks_write_limit"
LIST = "tests/left_to_ci.txt"
PREFIX = "baton-checks-"
PROBE_SECONDS = 30
LEFT_BEHIND_SECONDS = 2 * 24 * 3600  # longer than any validation
_PROBE = """import os, sys
inside, word, *outside = sys.argv[1:]
open(os.path.join(inside, word), "w").close()
free = []
for path in outside:
    try: open(path, "w").close()
    except OSError: continue
    free.append(path)
if not free: print(word)
"""


def program():
    """Codex itself, not `codex.cmd`: cmd.exe reads some characters of an argument in its own way.

    Only from where programs are installed. `shutil.which` would also look in the current folder, which can be the project."""
    npm = Path(os.environ.get("APPDATA") or Path.home()) / "npm/node_modules/@openai"
    found = [str(path) for path in sorted(npm.glob("codex*/**/codex.exe"))] if npm.is_dir() else []
    here = Path.cwd()
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        path = Path(folder.strip('"')) / "codex.exe"
        if path.is_absolute() and not path.is_relative_to(here) and path.is_file(): found.append(str(path))
    if not found: raise HarnessError(UNAVAILABLE)
    return found[0]


class Confinement:
    """How to run one check in `folder`: with a `command`, only inside the restriction.

    `notes` holds what BATON itself keeps for the checks: they can read it, not write it. `scratch` is their temporary folder."""
    def __init__(self, folder, notes, command=None):
        self.folder, self.notes, self.scratch, self.command, self.stopped = Path(folder), Path(notes), Path(notes) / "temp", command, None
        self.scratch.mkdir(exist_ok=True)

    def argv(self, argv):
        if not self.command: return list(argv)
        # Every setting by name: a file of the user or the project may ask for a kind that changes folder permissions and leaves the
        # network open, or name another folder as the temporary one, which is writable inside.
        temporary = [part for name in ("TEMP", "TMP") for part in ("-c", f"shell_environment_policy.set.{name}={json.dumps(str(self.scratch), ensure_ascii=False)}")]
        return [self.command, "-c", "windows.sandbox=mxc", *temporary, "sandbox", "--include-managed-config", "--permission-profile", ":workspace", "--", *argv]

    def env(self, overrides=None):
        """The temporary folder is writable inside, so it must be one that belongs to nobody else."""
        return {**(overrides or {}), **({"TEMP": str(self.scratch), "TMP": str(self.scratch)} if self.command else {})}

    @property
    def mark(self):
        """What a result says about the restriction: nothing, unless a person turned it off."""
        return {} if self.command else {"write_limit": "off"}

    def _refuse_other_folder(self):
        """A trusted project can name a writable folder in its own Codex file, also as `Temp`, which may win over ours."""
        path = self.folder / ".codex/config.toml"
        try: found = tomllib.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
        except (OSError, ValueError): raise HarnessError(UNAVAILABLE) from None
        policy = found.get("shell_environment_policy")
        if policy is not None and (not isinstance(policy, dict) or not isinstance(policy.get("set", {}), dict) or {name.upper() for name in policy.get("set", {})} & {"TEMP", "TMP"}): raise HarnessError(UNAVAILABLE)

    def run(self, argv, timeout, stop, *, env_overrides=None, **options):
        """`run_process` of one check. Codex shows the program a temporary folder of its own; ours stays writable as well."""
        if self.stopped: return -1, "", "", self.stopped
        if self.command: self._refuse_other_folder()
        return execution.run_process(self.argv(argv), self.folder, "", timeout, stop, env_overrides=self.env(env_overrides), **options)

    def verify(self, stop=lambda: None):
        """Raise unless a program in here can write inside and nowhere else that BATON can. Returns a stop reason, if any."""
        if not self.command: return None
        word = uuid.uuid4().hex; outside = []
        try:
            for path in (self.notes / word, self.folder.parent / f".baton-{word}"):
                try: path.touch(); path.unlink(); outside.append(path)
                except OSError: pass  # where BATON itself cannot write, a refusal would show nothing
            if not outside or outside[0].parent != self.notes: raise HarnessError(UNAVAILABLE)
            code, out, _, reason = self.run([sys.executable, "-I", "-c", _PROBE, str(self.scratch), word, *map(str, outside)], PROBE_SECONDS, stop)
            reason = stop() or (reason if reason != "timeout" else None)  # the Task's own time may be over too
            if reason: return reason
            if code != 0 or out.strip() != word or any(path.exists() for path in outside) or not (self.scratch / word).is_file(): raise HarnessError(UNAVAILABLE)
        except OSError: raise HarnessError(UNAVAILABLE) from None
        finally:
            for path in outside: path.unlink(missing_ok=True)
        return None


def _remove(folder):
    """Also read-only files, as Git writes them on Windows, where that keeps them from being deleted."""
    def again(call, path, _):
        try:
            info = os.lstat(path)
            if call not in (os.unlink, os.rmdir) or not (stat.S_ISREG(info.st_mode) and info.st_nlink == 1 or stat.S_ISDIR(info.st_mode)) or getattr(info, "st_reparse_tag", 0): return  # never what a link leads to
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD); call(path)
        except Exception: pass  # what stays is only a leftover
    shutil.rmtree(folder, **{"onexc" if sys.version_info >= (3, 12) else "onerror": again})


def _sweep(top):
    """What a killed BATON left behind."""
    for path in Path(top).glob(PREFIX + "*"):
        try: old = time.time() - path.stat().st_mtime > LEFT_BEHIND_SECONDS and path.is_dir() and not path.is_symlink()
        except OSError: continue
        if old: _remove(path)


@contextmanager
def confined(folder, on=True):
    """A `Confinement` with a temporary folder of its own, removed again afterwards."""
    command = program() if on else None
    notes = Path(tempfile.mkdtemp(prefix=PREFIX)); _sweep(notes.parent)
    try: yield Confinement(folder, notes, command)
    finally: _remove(notes)


def is_on(store):
    """On unless a person turned it off for this project, whose checks cannot run inside or whose PC has no such restriction."""
    with store.tx() as c: row = c.execute("SELECT value FROM managed_settings WHERE key=?", (SETTING,)).fetchone()
    return row is None or json.loads(row[0]) != "off"


def still_on(store, before):
    """An AI can start a command of BATON too. Turn the restriction on again when it went off meanwhile, and say so."""
    if before and not is_on(store):
        switch(store, True); raise HarnessError(CHANGED)


def switch(store, on=None):
    """For a person: whether the checks of this project run inside the restriction, and the change of it."""
    if on is not None and on != is_on(store):
        with store.tx() as c:
            c.execute("INSERT OR REPLACE INTO managed_settings VALUES(?,?)", (SETTING, json.dumps("on" if on else "off")))
            store.event(c, "MANAGEMENT", "checks_write_limit", {"on": on})
    return {"write_limit": "on" if is_on(store) else "off"}


@contextmanager
def checks(store, folder, stop=lambda: None):
    """Where the checks of a Task run in `folder`: seen to be restricted, or turned off by a person. Anything else raises."""
    with confined(folder, is_on(store)) as place:
        place.stopped = place.verify(stop)
        yield place


def available(store):
    """Raise when no check could run, before an AI starts. True when the restriction is on, so that a run can notice a change of it."""
    if not is_on(store): return False
    with tempfile.TemporaryDirectory(prefix=PREFIX, ignore_cleanup_errors=True) as folder:
        work = Path(folder) / "work"; work.mkdir()
        with checks(store, work) as place:
            place.folder = Path(store.root); place._refuse_other_folder()
    return True


def left_to_ci(tree, base):
    """The tests that cannot run inside, by the list of the commit the Task started from: a change cannot add to it."""
    try: text = git(tree, "show", f"{base}:{LIST}")
    except HarnessError:
        if git(tree, "ls-tree", "--name-only", base, "--", LIST).strip(): raise
        return frozenset()
    return frozenset(line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#"))
