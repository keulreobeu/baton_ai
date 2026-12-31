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
import sys
import tempfile
import uuid

from . import execution
from .contracts import HarnessError
from .isolation import git

UNAVAILABLE = "checks_confinement_unavailable"
SETTING = "checks_write_limit"
LIST = "tests/left_to_ci.txt"
# `windows.sandbox` always by name: the user's own setting may be a kind that changes folder permissions and leaves the network open.
OPTIONS = ("-c", "windows.sandbox=mxc", "sandbox", "--include-managed-config", "--permission-profile", ":workspace", "--")
PROBE_SECONDS = 30
_PROBE = """import sys
outside, inside, word = sys.argv[1:]
open(inside, "w").close()
try: open(outside, "w").close()
except OSError: print(word)
"""


def program():
    """Codex itself, not `codex.cmd`: cmd.exe reads some characters of an argument in its own way."""
    npm = Path(os.environ.get("APPDATA") or Path.home()) / "npm/node_modules/@openai"
    found = sorted(npm.glob("codex*/**/codex.exe")) if npm.is_dir() else []
    chosen = shutil.which("codex.exe") or (str(found[0]) if found else None)
    if not chosen: raise HarnessError(UNAVAILABLE)
    return chosen


class Confinement:
    """How to run one check in `folder`: with a `command`, only inside the restriction."""
    def __init__(self, folder, scratch, command=None):
        self.folder, self.scratch, self.command, self.stopped = Path(folder), Path(scratch), command, None

    def argv(self, argv): return [self.command, *OPTIONS, *argv] if self.command else list(argv)

    def env(self, overrides=None):
        """The temporary folder is writable inside, so it must be one that belongs to nobody else."""
        return {**(overrides or {}), **({"TEMP": str(self.scratch), "TMP": str(self.scratch)} if self.command else {})}

    def run(self, argv, timeout, stop, *, env_overrides=None, **options):
        """`run_process` of one check."""
        if self.stopped: return -1, "", "", self.stopped
        return execution.run_process(self.argv(argv), self.folder, "", timeout, stop, env_overrides=self.env(env_overrides), **options)

    def verify(self, stop=lambda: None):
        """Raise unless a program in here can write inside and cannot write next to the folder. Returns a stop reason, if any."""
        if not self.command: return None
        word = uuid.uuid4().hex; outside = self.folder.parent / f".baton-{word}"; inside = self.scratch / word
        try:
            code, out, _, reason = self.run([sys.executable, "-I", "-c", _PROBE, str(outside), str(inside), word], PROBE_SECONDS, stop)
            if reason and reason != "timeout": return reason
            if code != 0 or out.strip() != word or outside.exists() or not inside.is_file(): raise HarnessError(UNAVAILABLE)
        except OSError: raise HarnessError(UNAVAILABLE) from None
        finally: outside.unlink(missing_ok=True)
        return None


@contextmanager
def confined(folder, on=True):
    """A `Confinement` with a temporary folder of its own, removed again afterwards."""
    scratch = tempfile.mkdtemp(prefix="baton-checks-")
    try: yield Confinement(folder, scratch, program() if on else None)
    finally: shutil.rmtree(scratch, ignore_errors=True)


def is_on(store):
    """On unless a person turned it off for this project, whose checks cannot run inside or whose PC has no such restriction."""
    with store.tx() as c: row = c.execute("SELECT value FROM managed_settings WHERE key=?", (SETTING,)).fetchone()
    return row is None or json.loads(row[0]) != "off"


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


def left_to_ci(tree, base):
    """The tests that cannot run inside, by the list of the commit the Task started from: a change cannot add to it."""
    try: text = git(tree, "show", f"{base}:{LIST}")
    except HarnessError:
        if git(tree, "ls-tree", "--name-only", base, "--", LIST).strip(): raise
        return frozenset()
    return frozenset(line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#"))
