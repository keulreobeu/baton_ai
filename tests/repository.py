"""A fixture repository made once for each test process and copied after that, instead of six Git processes for each test."""
import atexit
import hashlib
from pathlib import Path
import shutil
import tempfile

from baton.isolation import git
from tests.quick_git import restat

_made = {}


def commit_fixture(root, *config, branch=None, message="fixture"):
    """Make `root`, whose files are already written, a repository with one commit of them.

    The same files, settings, branch and message give a copy of the first repository made from them. A copy has
    everything the first one had, except for the sample hooks, which Git never runs."""
    root = Path(root)
    files = [(str(path.relative_to(root)), path.stat().st_mode, path.read_bytes()) for path in sorted(root.rglob("*")) if path.is_file()]
    key = hashlib.sha256(repr((files, config, branch, message)).encode()).hexdigest()
    if key not in _made:
        git(root, "init", *(("-b", branch) if branch else ()))
        with open(root / ".git/config", "a", encoding="utf-8", newline="\n") as file:  # as `git config` would, without a process for each
            for name, value in config: file.write("[{}]\n\t{} = {}\n".format(*name.split("."), value))
        git(root, "add", "."); git(root, "commit", "-m", message)
        if not _made:
            _made["folder"] = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); atexit.register(_made["folder"].cleanup)
        kept = Path(_made["folder"].name, key)
        shutil.copytree(root / ".git", kept, ignore=shutil.ignore_patterns("*.sample")); _made[key] = kept
    else:
        shutil.copytree(_made[key], root / ".git")
        index = root / ".git/index"; index.write_bytes(restat(root, index.read_bytes()))  # Git's record of the files is about the first repository's
