"""Small data contracts shared by native hosts and the manual CLI adapter."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import time
import unicodedata


class HarnessError(ValueError):
    """Public errors contain stable codes, never reflected input/provider errors."""


HOSTS = {"codex", "claude", "antigravity", "cli"}
ROUTES = {
    "direct": ["master", "evaluator"],
    "bug": ["engineer", "evaluator"],
    "feature": ["planner", "engineer", "reviewer", "evaluator"],
    "audit": ["reviewer", "evaluator"],
}
STATES = {"master": "implementing", "planner": "planning", "engineer": "implementing",
          "reviewer": "reviewing", "evaluator": "evaluating"}
# What may follow `password=` in code without being a secret: a value read from a name (`b["password"]`, `os.environ["X"]`,
# `form.get("x")`), a quoted value that says itself that it is made up, or `None`, `true` and a number of one or two digits. Nothing else may belong to the expression, also not
# on the next line of it. A name with a digit does not count, because real keys have them. Possessive, so that long text stays fast.
_WORD = r"(?:api|key|token|secret|password|credential|only|not|a|real)"
MADE_UP = rf"(?:{_WORD}[-_ ])*(?:test|fixture|fake|dummy|example|sample|mock|placeholder)(?:[-_ ](?:{_WORD}|test|fixture|fake|dummy|example|sample|mock|placeholder))*"
_KEY = r"[A-Za-z]{1,20}(?:[_-][A-Za-z]{1,20}){0,5}"
_NEXT_LINE = r"""\r?\n(?:[+\- ]?+[ \t]*+(?:(?:\#|//)[^\n]*+)?+\r?\n)*+[+\- ]?+[ \t]*+(?!(?:or|and|in|is|not)\b|if\b(?!(?:(?!\belse\b)[^\n])*[:{;][ \t]*(?:\r?\n|\Z))|[rbfu]{1,2}["']|[|&?+.%*"'`:(\[]|/(?!/)|\\(?! No newline))"""
_COMMA = r""",(?![ \t]*+(?:\#|//)|\s*+[+\-]?+\s*+(?:[rbfu]{1,2}(?=["']))?+(?:"[^"\n]*+"|'[^'\n]*+')[ \t]*+(?!:))"""
_END = rf"(?:\Z|{_NEXT_LINE}|{_COMMA})"
NO_SECRET = (rf"""[ \t]*+(?:[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*(?:\[(?P<q1>["']){_KEY}(?P=q1)\]|\.(?:get|getenv)\((?P<q2>["']){_KEY}(?P=q2)\))"""
             rf"""|(?P<q3>["']){MADE_UP}(?P=q3)|(?:true|false|null|none|undefined|[0-9]{{1,2}})(?=[ \t]*+(?:[,;)\]}}]++(?:[\s"']|\\[nr]|\Z)|\r?\n|\Z)))[ \t]*+(?:{_END}|(?:[)\]}};][ \t]*+)++(?:{_END}|(?!(?:or|and|if|else)\b|[|&?+%*/"'`#\r\n,]).))""")
SECRET = re.compile(r"(?:(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{8,}|Bearer\s+\S+|(?:api[_-]?key|password|secret|access[_-]?token|authorization)[\"'\s]*[=:](?!" + NO_SECRET + r")[\"'\s]*\S+)", re.I)
SENSITIVE_FIELDS = {"api_key", "apikey", "api-key", "password", "secret", "access_token", "access-token", "authorization"}

_BLANK = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u3164\ufe00-\ufe0f\uffa0\U00013441\U00013442\U00016fe4\U000e0100-\U000e01ef]")  # letters and marks that show nothing


def encode(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def replace_file(source, target) -> None:
    """Atomic replace. Windows can briefly refuse it for a file that was just written."""
    for delay in (0.05, 0.2, 0.5, 1.0, None):
        try:
            Path(source).replace(target)
            return
        except PermissionError:
            if delay is None:
                raise
            time.sleep(delay)


def digest(value) -> str:
    return hashlib.sha256(encode(value).encode("utf-8")).hexdigest()


def safe(value, *, secrets=(), limit=128_000) -> None:
    text = encode(value)
    if len(text.encode()) > limit or any(s and s in text for s in secrets):
        raise HarnessError("unsafe_payload")
    def inspect(item):
        if isinstance(item, dict):
            for key, nested in item.items():
                if str(key).casefold() in SENSITIVE_FIELDS:
                    raise HarnessError("unsafe_payload")
                inspect(nested)
        elif isinstance(item, (list, tuple)):
            for nested in item:
                inspect(nested)
        elif isinstance(item, str):
            if SECRET.search(item) or any(s and s in item for s in secrets):
                raise HarnessError("unsafe_payload")
    inspect(value)


def identifier(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", value):
        raise HarnessError("invalid_identifier")
    return value


def person(value: str) -> str:
    """The name a person gives for the record: an identifier whose letters may be of any language, never a file name."""
    name = unicodedata.normalize("NFC", value) if isinstance(value, str) and len(value) <= 400 else ""
    kinds = [unicodedata.category(char) for char in name]
    plain = all(char.isalnum() or char in "-_" or kind in {"Mn", "Mc"} for char, kind in zip(name, kinds))
    if not 1 <= len(name) <= 100 or not plain or kinds[0] in {"Mn", "Mc"} or _BLANK.search(name):
        raise HarnessError("invalid_identifier")
    return name


def relative_path(value: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        raise HarnessError("invalid_path")
    p = PurePosixPath(value)
    allowed_dot = value.startswith((".local_runtime/", ".codex/agents/", ".agents/skills/jipdam-harness/", ".github/workflows/"))
    if (p.is_absolute() or ".." in p.parts or value.startswith(".") and not allowed_dot
            or any(part.endswith((".", " ")) for part in p.parts)
            or any(part.casefold() in {".git", ".aws", ".env"} or part.casefold().startswith(".env.") for part in p.parts)):
        raise HarnessError("invalid_path")
    return p.as_posix().rstrip("/")


def overlaps(a: str, b: str) -> bool:
    a, b = os.path.normcase(a).replace("\\", "/").rstrip("/"), os.path.normcase(b).replace("\\", "/").rstrip("/")
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def spelled_path(root: Path, name: str) -> str:
    """The path inside `root` with its letters as on disk, or as written when it does not exist yet.

    For what an AI reads: on Windows it would otherwise create README.md as readme.md. Compare with `overlaps`.
    """
    relative_path(name)
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise HarnessError("scope_escape")
    return path.relative_to(root.resolve()).as_posix()


def canonical_path(root: Path, name: str) -> str:
    """The key for comparing paths: lower case on Windows."""
    return os.path.normcase(spelled_path(root, name)).replace("\\", "/")


def file_hash(root: Path, name: str) -> str:
    name = relative_path(name)
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise HarnessError("artifact_unavailable")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_task(body: dict) -> dict:
    safe(body)
    if not isinstance(body, dict) or set(body) != {"task_id", "kind", "objective", "scope_paths", "acceptance_criteria"}:
        raise HarnessError("invalid_task")
    identifier(body["task_id"])
    if not isinstance(body["kind"], str) or body["kind"] not in ROUTES or not isinstance(body["objective"], str) or not body["objective"].strip():
        raise HarnessError("invalid_task")
    for key in ("scope_paths", "acceptance_criteria"):
        items = body[key]
        if not isinstance(items, list) or not items or len(items) > 100 or any(not isinstance(x, str) or not x for x in items):
            raise HarnessError("invalid_task")
        if len(items) != len(set(items)):
            raise HarnessError("invalid_task")
    body = dict(body, scope_paths=[relative_path(path) for path in body["scope_paths"]])
    for ac in body["acceptance_criteria"]:
        identifier(ac)
    return body
