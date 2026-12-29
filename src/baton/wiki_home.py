"""Where the one BATON wiki of a repository lives and what may serve as its evidence (WIKIMEM-001 REQ-02)."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .contracts import HarnessError, canonical_path
from .memory import _git_bytes
from .wiki_contracts import EVIDENCE_ROOTS, WIKI_DIR

SETTINGS = "tooling/baton-adapters.json"
DEFAULT_DIR = "docs/wiki"
PRIVATE_PARTS = {"data", "raw", "logs", "runtime", "credentials", ".local_runtime", ".git"}


def original_folder(root) -> tuple[Path, bool]:
    """(the repository's original folder, whether `root` is another worktree of it)."""
    lines = os.fsdecode(_git_bytes(root, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir")).splitlines()
    if len(lines) == 2 and Path(lines[0]).resolve() == Path(lines[1]).resolve():
        try: top = os.fsdecode(_git_bytes(root, "rev-parse", "--show-toplevel")).strip()
        except HarnessError: raise HarnessError("wiki_home_unavailable") from None  # bare
        return Path(top).resolve(), False
    first = _git_bytes(root, "worktree", "list", "--porcelain", "-z").split(b"\0\0", 1)[0].split(b"\0")
    home = Path(os.fsdecode(first[0].removeprefix(b"worktree ")))
    if not first[0].startswith(b"worktree ") or b"bare" in first or not home.is_dir(): raise HarnessError("wiki_home_unavailable")
    return home.resolve(), True


def _settings(root) -> dict:
    path = Path(root) / SETTINGS
    if not path.exists() and not path.is_symlink(): return {}
    try:
        if path.is_symlink() or path.stat().st_size > 16_000: raise ValueError
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(value, dict) or set(value) - {"wiki_dir", "evidence_roots"}: raise ValueError
    except (OSError, ValueError):
        raise HarnessError("invalid_adapter_settings") from None
    return value


def _folder(root, name) -> str:
    if not isinstance(name, str): raise HarnessError("invalid_adapter_settings")
    name = canonical_path(Path(root), name)
    if name == "." or any(part.lower() in PRIVATE_PARTS for part in Path(name).parts): raise HarnessError("invalid_adapter_settings")
    return name


def wiki_folder(root) -> tuple[str, tuple[str, ...]]:
    """(wiki folder, names that may hold evidence), read from the original folder only."""
    from .runtime import project_paths
    root, settings = Path(root), _settings(root)
    written = lambda name: any((root / name).rglob("*.md")) if (root / name).is_dir() else False
    folder = settings.get("wiki_dir")
    if folder is None:
        if written(WIKI_DIR) and written(DEFAULT_DIR): raise HarnessError("wiki_folder_choice_required")
        # Earlier versions left the old folder behind empty, which is no use of it.
        used = any(path.is_file() for path in (root / WIKI_DIR).rglob("*")) if (root / WIKI_DIR).is_dir() else False
        folder = WIKI_DIR if used and not written(DEFAULT_DIR) else DEFAULT_DIR
    else: folder = _folder(root, folder)
    roots = settings.get("evidence_roots")
    if roots is None: return folder, EVIDENCE_ROOTS if folder == WIKI_DIR else tuple(project_paths(root)["context_roots"])
    if not isinstance(roots, list) or not 1 <= len(roots) <= 20: raise HarnessError("invalid_adapter_settings")
    return folder, tuple(_folder(root, name) for name in roots)
