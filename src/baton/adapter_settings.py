"""Which adapters a project and a person use (SWAP-001 AC-10).

The project's file is read from the repository's original folder only, never from a Task's workspace:
an AI that edits it there changes nothing. Billing, permission, approval and validation rules are not settings.
"""
from __future__ import annotations

import json
from pathlib import Path

from .contracts import HarnessError

PROJECT_FILE = "tooling/baton-adapters.json"
PERSONAL_FILE = "settings.json"  # in BATON_HOME
CHOICES = {"knowledge_sources", "disabled_ais"}


def _read(path, allowed) -> dict:
    from .auto_review import _unique
    try:
        if not path.exists() and not path.is_symlink(): return {}
        if path.is_symlink() or path.stat().st_size > 16_000: raise ValueError
        value = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
        if not isinstance(value, dict) or set(value) - allowed: raise ValueError
        for key in CHOICES & set(value):
            names = value[key]
            if not isinstance(names, list) or any(not isinstance(name, str) for name in names) or len(set(names)) != len(names): raise ValueError
    except (OSError, ValueError, RecursionError):
        raise HarnessError("invalid_adapter_settings") from None
    from .knowledge import SOURCES
    from .providers import PROVIDERS, REMOVED_PROVIDERS
    # A misspelled name would silently leave the wrong thing on.
    if set(value.get("knowledge_sources", ())) - set(SOURCES) or set(value.get("disabled_ais", ())) - set(PROVIDERS) - REMOVED_PROVIDERS:
        raise HarnessError("unknown_adapter_name")
    return value


def project(root) -> dict:
    path = Path(root).resolve() / PROJECT_FILE
    try: moved = path.parent.resolve() != path.parent  # a link or junction could lead into a Task's workspace
    except (OSError, RuntimeError): moved = True
    if moved: raise HarnessError("invalid_adapter_settings")
    return _read(path, CHOICES | {"wiki_dir", "evidence_roots"})


def both(root, home=None) -> tuple[dict, dict]:
    """(project, personal) settings of the repository that `root` belongs to."""
    from .memory import baton_home
    from .wiki_home import original_folder
    try: folder = original_folder(root)[0]
    except HarnessError:
        # Without Git there is only this folder. Any other failure could hide that an AI is switched off.
        if any((folder / ".git").exists() for folder in (Path(root).resolve(), *Path(root).resolve().parents)): raise
        folder = Path(root)
    return project(folder), _read(Path(home or baton_home()) / PERSONAL_FILE, CHOICES)


def knowledge_sources(root, home=None) -> tuple[str, ...]:
    from .knowledge import SOURCES
    shared, own = both(root, home)
    return tuple(own.get("knowledge_sources", shared.get("knowledge_sources", SOURCES)))


def disabled_ais(root, home=None) -> set[str]:
    """Named by either file: neither can switch on what the other switched off."""
    return {name for settings in both(root, home) for name in settings.get("disabled_ais", ())}
