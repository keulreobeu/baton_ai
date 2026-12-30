"""Lounge unit 2: subscription status, project policy/routing settings and baton-flow install.

Spec LOUNGE-WEB-001 AC-05–07 (revision 9 contract and the G2 user decision: Codex *and* Claude,
one policy source and ``baton-routing.md`` per selected project, per-host approved skill installs;
implementation choices are listed separately in the Spec as author choices).

* Subscription status (AC-05) runs only the two fixed read-only commands of the G2 dispatch
  (``codex login status``, ``claude auth status --json``).  Output is parsed in memory into a
  normalised state; the raw text, e-mail, tokens and key fragments are never stored, logged or
  returned.  Only a first-party subscription login counts as ``logged_in``.
* Project settings (AC-06) read the policy source SETUP section 5 designates (an existing project
  Markdown linked from the common instructions, ``.baton/project.md``, a ``baton-policy`` block,
  or one path the user authorised in the lounge) and ``baton-routing.md``.  Several or unreadable
  sources are explicit states; writes are bound to the read content hash, change only the edited
  value spans and are atomic.  Instruction files (AGENTS/CLAUDE) are never written.
* Installation (AC-07) runs only the trusted ``install_flow_skill.py`` with fixed
  ``--host codex|claude --destination <project root>``.  Each host is previewed and approved
  separately; the approval is bound to project, host, destination, plan revision and operation.
* An approved AI setup request (AC-07) is delivered only to a host whose isolation is enforced
  by its own documented controls (Claude Code: no tools or MCP, user customisations disabled,
  managed policy and managed plugin hooks may apply), after an offline check (shared quota-window billing rule,
  version, controls in the CLI's help, live subscription auth) with the billing and secret
  environment removed.  Codex AI requests are refused before launch until a read-isolation
  control is established (status and installs stay).  BATON validates the structured proposal
  and writes only the approved file at the approved revision, then reads the state back.
* Task documents and tracked task history are never a policy source and are never written.

Every external effect goes through an injected adapter so that tests use offline fakes.
"""
from __future__ import annotations

import codecs
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import threading
import time
import tomllib
import types
from collections import OrderedDict
from pathlib import Path

from . import routing
from .contracts import HarnessError
from .lounge_projects import is_link

PROVIDERS = ("codex", "claude")
# LOUNGE-WORK-001: Antigravity's login is shown and it can hold a session; it gets no skill install or setup request.
CONNECTIONS = (*PROVIDERS, "antigravity")
PROVIDER_LABELS = {"codex": "Codex", "claude": "Claude Code", "antigravity": "Antigravity"}
VERIFIED_VERSIONS = {"codex": "0.174.0", "claude": "2.1.332", "antigravity": None}
STATUS_ARGS = {"codex": ("login", "status"), "claude": ("auth", "status", "--json"), "antigravity": ("login", "--status")}
STATUS_COMMANDS = {"codex": "codex login status", "claude": "claude auth status --json", "antigravity": "agy login --status"}
STATES = ("not_installed", "logged_in", "logged_out", "unknown")
STATUS_TIMEOUT = 10.0
INSTALL_TIMEOUT = 120.0
AI_PURPOSES = ("policy", "routing")
POLICY_KEYS = ("Roadmap", "SDD", "Review", "Validation", "Checker")
POLICY_VALUES = {"Roadmap": ("Auto", "Basic", "Managed", "Full"),
                 "SDD": ("Free", "Lite", "Managed", "Full"),
                 "Review": ("Auto", "Self", "Independent", "Cross", "Full"),
                 "Validation": ("Auto", "Merge", "Task", "Full"),
                 "Checker": ("Auto", "Required", "Full")}
POLICY_START = "<!-- baton-policy:start -->"
POLICY_END = "<!-- baton-policy:end -->"
POLICY_DIRS = ("", ".baton", "docs")
POLICY_SCAN_LIMIT = 400
POLICY_FILE_LIMIT = 512 * 1024
ROUTING_FILE = "baton-routing.md"
ROUTING_PROVIDERS = ("codex", "claude")
OPERATION_LIMIT = 64
_VERSION = re.compile(r"(?<![0-9.])(\d{1,4}\.\d{1,4}\.\d{1,6})(?![0-9])")
_CODE = re.compile(r"[a-z][a-z0-9_:]{0,79}")
_INSTALLER_ERRORS = {"symlink_path", "source_unavailable", "invalid_skill_source", "invalid_source_lock",
                     "source_integrity_failed", "unsupported_host", "source_destination_overlap",
                     "installation_busy", "skill_conflict", "source_changed_during_install",
                     "unsafe_stage_cleanup", "installation_io_error"}
_replace = os.replace
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class SetupError(Exception):
    """Fixed error code, HTTP status and safe extra fields (never raw output or exceptions)."""

    def __init__(self, code: str, status: int = 400, **extra):
        super().__init__(code)
        self.code = code
        self.status = status
        self.extra = extra


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(value) -> str:
    return _sha(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _safe_code(value: object, fallback: str) -> str:
    return value if isinstance(value, str) and _CODE.fullmatch(value) else fallback


# --- AC-05 subscription status ------------------------------------------------------------
def run_command(argv, timeout):
    """Default runner: fixed argv, no shell, no console window, stdin closed."""
    done = subprocess.run(list(argv), capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL,
                          creationflags=_CREATE_NO_WINDOW)
    return done.returncode, done.stdout, done.stderr


def _lines(*streams: bytes) -> list[str]:
    result = []
    for stream in streams:
        if isinstance(stream, bytes):
            text = stream.decode("utf-8", errors="replace")
        elif isinstance(stream, str):
            text = stream
        else:
            continue
        result.extend(line.strip() for line in text.splitlines() if line.strip())
    return result


def parse_codex_status(returncode: int, stdout: bytes, stderr: bytes) -> tuple[str, str]:
    """Codex CLI 0.174.0 ``codex login status`` (message on stderr): ChatGPT login only."""
    kinds = set()
    for line in _lines(stdout, stderr):
        if line == "Logged in using ChatGPT":
            kinds.add("subscription")
        elif line.startswith("Logged in using an API key"):
            kinds.add("api_key")
        elif line == "Not logged in":
            kinds.add("none")
    if len(kinds) != 1:
        return "unknown", "unrecognized_output"
    kind = kinds.pop()
    if kind == "subscription" and returncode == 0:
        return "logged_in", "subscription"
    if kind == "api_key" and returncode == 0:
        return "logged_out", "non_subscription_auth"
    if kind == "none" and returncode != 0:
        return "logged_out", "not_logged_in"
    return "unknown", "unrecognized_output"


def parse_claude_status(returncode: int, stdout: bytes, stderr: bytes) -> tuple[str, str]:
    """Claude Code 2.1.332 ``claude auth status --json``: first-party claude.ai login only."""
    try:
        data = json.loads(stdout.decode("utf-8") if isinstance(stdout, bytes) else stdout)
    except (UnicodeDecodeError, ValueError, TypeError, AttributeError, RecursionError):
        return "unknown", "unrecognized_output"
    if not isinstance(data, dict) or type(data.get("loggedIn")) is not bool:
        return "unknown", "unrecognized_output"
    if data["loggedIn"] is False:
        return "logged_out", "not_logged_in"
    method, provider = data.get("authMethod"), data.get("apiProvider")
    if not isinstance(method, str):
        return "unknown", "auth_not_confirmed"
    if provider in ("bedrock", "vertex", "foundry") or method in ("api_key", "apiKey", "console"):
        return "logged_out", "non_subscription_auth"
    if method == "claude.ai" and provider == "firstParty" and returncode == 0:
        return "logged_in", "subscription"
    return "unknown", "unrecognized_output"


def parse_antigravity_status(returncode: int, stdout: bytes, stderr: bytes) -> tuple[str, str]:
    """``agy login --status`` answers with its exit code only and does not name the plan."""
    return {0: ("logged_in", "cached_login"), 1: ("logged_out", "not_logged_in")}.get(returncode, ("unknown", "command_failed"))


PARSERS = {"codex": parse_codex_status, "claude": parse_claude_status, "antigravity": parse_antigravity_status}


def observe_provider(provider: str, *, locate=shutil.which, run=run_command, clock=time.time, resolve=None) -> dict:
    """One normalised observation.  Nothing derived from the output is kept except a version
    number matching ``N.N.N``, the fixed state/reason codes and the launched executable path.

    ``resolve`` (the AI delivery's own resolution, e.g. Codex as node + ``codex.js``) makes the
    shown executable and version those of the program an AI request actually launches."""
    if provider not in CONNECTIONS:
        raise SetupError("provider_unknown", 404)
    record = {"provider": provider, "label": PROVIDER_LABELS[provider], "command": STATUS_COMMANDS[provider],
              "verified_version": VERIFIED_VERSIONS[provider], "version": None, "version_matches": False,
              "model_source": "cli_default", "observed_at": clock(), "subscription": False, "executable": None}
    try:
        if resolve is not None:
            command = [str(part) for part in (resolve(provider) or [])]
        else:
            found = locate("agy" if provider == "antigravity" else provider)
            command = [found] if found else []
    except (OSError, ValueError):
        command = []
    if not command:
        return {**record, "state": "not_installed", "reason": "executable_not_found"}
    record["executable"] = command[-1]
    try:
        code, out, err = run([*command, "--version"], STATUS_TIMEOUT)
        found = _VERSION.search(" ".join(_lines(out, err))) if code == 0 else None
        if found:
            record["version"] = found.group(1)
            record["version_matches"] = found.group(1) == VERIFIED_VERSIONS[provider]
    except FileNotFoundError:
        return {**record, "state": "not_installed", "reason": "executable_not_found"}
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    try:
        code, out, err = run([*command, *STATUS_ARGS[provider]], STATUS_TIMEOUT)
    except FileNotFoundError:
        return {**record, "state": "not_installed", "reason": "executable_not_found"}
    except subprocess.TimeoutExpired:
        return {**record, "state": "unknown", "reason": "timeout"}
    except (OSError, subprocess.SubprocessError, ValueError):
        return {**record, "state": "unknown", "reason": "command_failed"}
    state, reason = PARSERS[provider](code, out, err)
    return {**record, "state": state, "reason": reason, "subscription": reason == "subscription"}


# --- AC-06 policy source (SETUP section 5) ------------------------------------------------
# SETUP section 5 lets a project keep the five values in any existing project Markdown and link
# it from the project's common instructions.  The lounge therefore resolves the source from
# those links, the conventional `.baton/project.md`, an optional `baton-policy` block, or one
# path the user designated in the lounge.  It never guesses between several sources and never
# writes an instruction file.
INSTRUCTION_FILES = ("AGENTS.md", "AGENTS.override.md", "CLAUDE.md", ".claude/CLAUDE.md", "GEMINI.md")
CONVENTIONAL_SOURCE = ".baton/project.md"
POINTER_LIMIT = 32
CANDIDATE_LIMIT = 8
MENTION_THRESHOLD = 3
_KEY_ALT = "|".join(POLICY_KEYS)
_LIST_ENTRY = re.compile(r"^(?P<head>[ \t]{0,3}(?:[-*+][ \t]+|\d{1,3}[.)][ \t]+)?(?:\*\*|__)?)(?P<key>" + _KEY_ALT
                         + r")(?P<sep>(?:\*\*|__)?[ \t]*[:=][ \t]*(?:\*\*|__)?)(?P<rest>.*)$", re.I)
_TABLE_ENTRY = re.compile(r"^(?P<head>[ \t]{0,3}\|[ \t]*(?:\*\*|__)?)(?P<key>" + _KEY_ALT
                          + r")(?P<sep>(?:\*\*|__)?[ \t]*\|)(?P<rest>[^|]*)(?P<after>\|.*)?$", re.I)
_FENCE = re.compile(r"^[ \t]{0,3}(?P<mark>`{3,}|~{3,})")
_MENTION = re.compile(r"(?<![A-Za-z])(" + _KEY_ALT + r")(?![A-Za-z])", re.I)
_BLOCK_START = re.compile(r"^[ \t]{0,3}(?:#{1,6}(?:\s|$)|>|[-*+][ \t]+|\d{1,9}[.)][ \t]+|"
                          r"<!--|(?:-{3,}|\*{3,}|_{3,}|=+)[ \t]*$)")
_TABLE_DELIMITER = re.compile(r"^[ \t]{0,3}\|?(?:[ \t]*:?-+:?[ \t]*\|)*[ \t]*:?-+:?[ \t]*\|?[ \t]*$")
_PARAGRAPH_MARKER = re.compile(r"^[ \t]{0,3}(?:>|[-*+][ \t]+|\d{1,9}[.)][ \t]+)")
_POINTERS = (re.compile(r"\]\(\s*<?(?P<path>[^)>\s]+?\.md)(?:#[^)>\s]*)?>?(?:\s+\"[^\"]*\")?\s*\)", re.I),
             re.compile(r"`(?P<path>[^`\s]+?\.md)`", re.I),
             re.compile(r"(?:^|\s)@(?P<path>[^\s`]+?\.md)(?![\w.])", re.I))
_CANONICAL_KEYS = {key.lower(): key for key in POLICY_KEYS}


def _selection_list(item: str, separator: str = ",") -> str:
    token = rf"(?:{item}|`(?:{item})`)"
    return rf"{token}(?:[ \t]*{separator}[ \t]*{token})*"


# SETUP sections 2, 3 and 5 describe metadata alongside the five writable values.
# Match the entire field and its structured value; arbitrary labels and sentences remain prose.
_SWITCH = r"(?:enabled|disabled|on|off|true|false|yes|no|사용|미사용|활성|비활성)"
# Retain single-token identifiers. Accept spaces in documented display names only.
_FEATURE_LABELS = ("Claude Agent Teams", "Agent Teams", "Codex 네이티브 멀티 에이전트", "스킬 등록", "세션 재개", "Subagent/팀")
_FEATURE_ALIASES = "|".join(re.escape(label).replace(r"\ ", r"[ \t]+") for label in _FEATURE_LABELS)
_FEATURE_NAME = rf"(?:{_FEATURE_ALIASES}|[\w-]+)"
_FEATURE_STATE = rf"[ \t]*[:=][ \t]*(?:{_SWITCH}|[01])"
_FEATURE_INTENT = rf"(?:{_FEATURE_NAME}(?:{_FEATURE_STATE})?|`{_FEATURE_NAME}`{_FEATURE_STATE})"
_SETUP_METADATA = tuple(
    re.compile(rf"[ \t]{{0,3}}(?:{label})[ \t]*[:=][ \t]*(?:{value})[ \t]*", re.I)
    for label, value in (
        (r"Providers?|공급자", _selection_list(r"Codex|Claude(?:[ \t]+Code)?|Antigravity", "[,/]")),
        (r"Orca", rf"{_SWITCH}|optional|recommended|required|선택|권장|필수"),
        (r"Skills?|스킬", _selection_list(r"Spec[ \t]+Kit|[\w.-]+")),
        (r"Features?|Feature intents?|기능(?: 의도)?", _selection_list(_FEATURE_INTENT)),
        (r"(?:Pinned )?Revision|고정 revision", r"[\w][\w./+-]*|`[\w][\w./+-]*`"),
        (r"Canonical paths?|정본 경로", _selection_list(r"(?:[\w.-]+[/\\])*[\w.-]+\.\w+")),
    )
)


def _relative(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _fenced(lines: list[str]) -> list[bool]:
    """Which lines are inside fenced code (```/~~~); fenced examples are never policy."""
    mask, opener = [], None
    for line in lines:
        match = _FENCE.match(line)
        if opener is None:
            mask.append(bool(match))
            if match:
                opener = match["mark"]
        else:
            mask.append(True)
            if match and match["mark"][0] == opener[0] and len(match["mark"]) >= len(opener) \
                    and not line[match.end():].strip():
                opener = None
    return mask


_ASSIGNED = re.compile(r"(?P<open>\*\*|__|`)?(?P<token>[A-Za-z][A-Za-z0-9_-]*)(?P<close>\*\*|__|`)?"
                       r"[ \t]*[.;,]?[ \t]*(?:\([^()]*\)[ \t]*[.;,]?[ \t]*)?(?:<!--(?:(?!-->).)*-->[ \t]*)?$")


def _value_span(rest: str, key: str) -> tuple[int, int, int, str | None, str | None, bool]:
    """(start, end, close_end, written value, canonical allowed value or None, editable).

    Only an unambiguous assignment is a value: one token (optionally wrapped in ``**``, ``__`` or
    a backtick; the closing mark of a bold key may follow it) and then at most one punctuation
    mark, one parenthesised note and an HTML comment, or nothing at all.  Any other text after the
    key (a sentence, a list of choices, an example) is prose: shown as written, never rewritten."""
    allowed = POLICY_VALUES[key]
    start = len(rest) - len(rest.lstrip())
    body = rest[start:]
    if not body.strip():
        end = len(rest.rstrip())
        return end, end, end, None, None, True
    match = _ASSIGNED.match(body)
    if match and (not match["open"] or match["open"] == match["close"]):
        token = match["token"]
        value_start, value_end = start + match.start("token"), start + match.end("token")
        close = start + match.end("close") if match["close"] else value_end
        canonical = next((v for v in allowed if v.lower() == token.lower()), None)
        return value_start, value_end, close, token, canonical, True
    end = len(rest.rstrip())
    return start, end, end, rest[start:end][:80], None, False


def _policy_blocks(bodies: list[str], fenced: list[bool], region: range):
    """Group the supported Markdown blocks before looking for any policy keys."""
    def table_header(i: int) -> bool:
        if i + 1 >= region.stop or fenced[i + 1] or "|" not in bodies[i] or _BLOCK_START.match(bodies[i]):
            return False
        header, delimiter = bodies[i].strip(), bodies[i + 1].strip()
        return bool(_TABLE_DELIMITER.fullmatch(delimiter)
                    and header.strip("|").count("|") == delimiter.strip("|").count("|"))

    i = region.start
    item_indent = None
    while i < region.stop:
        line = bodies[i]
        if not fenced[i] and line.strip() and item_indent is not None:
            indent = len(line[:len(line) - len(line.lstrip(" \t"))].expandtabs(4))
            if indent < item_indent:
                item_indent = None
        if fenced[i] or not bodies[i].strip():
            i += 1
        elif table_header(i):
            i += 2  # The header and delimiter contain no policy values.
            start = i
            while i < region.stop and not fenced[i] and "|" in bodies[i] and not _BLOCK_START.match(bodies[i]):
                i += 1
            yield "table", range(start, i)
        elif _BLOCK_START.match(bodies[i]) and not _PARAGRAPH_MARKER.match(bodies[i]):
            i += 1
        else:
            start = i
            marker = _PARAGRAPH_MARKER.match(line)
            if marker:
                kind = "item"
                item_indent = len(marker.group().expandtabs(4))
            else:
                # After a blank line an indented paragraph can still belong to the same item.
                kind = "continuation" if item_indent is not None else "paragraph"
            i += 1
            while (i < region.stop and not fenced[i] and bodies[i].strip()
                   and not _BLOCK_START.match(bodies[i]) and not table_header(i)):
                i += 1
            yield kind, range(start, i)


def _scan_policy(raw: bytes) -> dict:
    """Entries, block and mentions of one document; raises SetupError for unreadable layouts."""
    encoding = "utf-8-sig" if raw.startswith(codecs.BOM_UTF8) else "utf-8"
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError:
        raise SetupError("policy_not_utf8", 422) from None
    lines = text.splitlines(keepends=True)
    bodies = [line.rstrip("\r\n") for line in lines]
    fenced = _fenced(bodies)
    starts = [i for i, body in enumerate(bodies) if not fenced[i] and POLICY_START in body]
    ends = [i for i, body in enumerate(bodies) if not fenced[i] and POLICY_END in body]
    block = None
    if starts or ends:
        if len(starts) > 1 or len(ends) > 1:
            raise SetupError("policy_source_ambiguous", 422)
        if len(starts) != 1 or len(ends) != 1 or ends[0] <= starts[0]:
            raise SetupError("policy_block_invalid", 422)
        block = (starts[0], ends[0])
    region = range(block[0] + 1, block[1]) if block else range(len(lines))
    mentions = {m.lower() for i, body in enumerate(bodies) if not fenced[i] for m in _MENTION.findall(body)}
    entries = []
    for kind, rows in _policy_blocks(bodies, fenced, region):
        matches = [_TABLE_ENTRY.match(bodies[i]) or (kind != "table" and _LIST_ENTRY.match(bodies[i])) for i in rows]
        # A non-policy row in a flat block can be metadata or a legacy table cell.
        unassigned = (bodies[i] for i, match in zip(rows, matches) if not match)
        paragraph_prose = kind == "paragraph" and any(
            not re.match(r"^[ \t]{0,3}\|[^|]*\|", line) and not any(field.fullmatch(line) for field in _SETUP_METADATA)
            for line in unassigned)
        for i, match in zip(rows, matches):
            if not match:
                continue
            key = _CANONICAL_KEYS[match["key"].lower()]
            rest_at = match.start("rest")
            start, end, close, written, canonical, editable = _value_span(match["rest"], key)
            example = kind == "continuation" or (kind == "item" and i != rows.start) or paragraph_prose
            if example or (kind == "item" and len(rows) > 1):
                canonical, editable = None, False
                if i == rows.start and len(rows) > 1:
                    written = "\n".join((match["rest"], bodies[i + 1])).strip()[:80]
            entries.append({"line": i, "key": key, "key_span": (match.start("key"), match.end("key")),
                            "span": (rest_at + start, rest_at + end), "close": rest_at + close,
                            "table": match.re is _TABLE_ENTRY, "after": match.groupdict().get("after") or "",
                            "written": written, "canonical": canonical, "editable": editable, "example": example})
    # Two assignments of one key are ambiguous.  A prose line next to an assignment (or a second
    # prose line) of the same key makes that key read-only: shown, never rewritten.
    grouped: dict[str, list[dict]] = {}
    for entry in entries:
        grouped.setdefault(entry["key"], []).append(entry)
    entries = []
    for group in grouped.values():
        # An illustrative row can explain a read-only key, but never shadows a real declaration.
        group = [entry for entry in group if not entry["example"]] or group
        assigned = [entry for entry in group if entry["editable"]]
        if len(assigned) > 1:
            raise SetupError("policy_duplicate_key", 422)
        chosen = assigned[0] if assigned else group[0]
        entries.append({**chosen, "editable": chosen["editable"] and len(group) == 1})
    entries.sort(key=lambda entry: entry["line"])
    return {"encoding": encoding, "text": text, "lines": lines, "entries": entries, "block": block, "mentions": mentions,
            "recognized": any(entry["canonical"] for entry in entries)}


def _parse_policy(raw: bytes) -> dict:
    """The five values of one source: canonical allowed value, or the written text kept as is."""
    scanned = _scan_policy(raw)
    values = {key: {"value": None, "recognized": False, "editable": True} for key in POLICY_KEYS}
    for entry in scanned["entries"]:
        values[entry["key"]] = {"value": entry["canonical"] or entry["written"], "recognized": bool(entry["canonical"]),
                                "editable": entry["editable"]}
    return values


# AC-06: an existing Task body stays byte-identical, so Task documents and tracked task history
# are never a policy source: not discovered, not designated, not approved and never written.
# They are recognised from the project's own SDD metadata (a leading ```toml block with
# ``kind = "task"``), the conventional ``tasks`` folder, and the BATON resume card marker.
TASK_FOLDER = "tasks"
TASK_HISTORY_MARKERS = (b"BATON_RESUME_START",)
# Match the decoded document and fence grammar used by scripts/check_sdd.py.
_TOML_META = re.compile(r"^```toml\s*\n(.*?)^```\s*$", re.M | re.S)


def protected_reason(relative: str, raw: bytes | None) -> str | None:
    """Why one project document may never be used or written as the policy source, or None."""
    folders = [part.lower() for part in Path(relative).parts[:-1]]
    if TASK_FOLDER in folders:
        return "task_history_path"
    if raw is None:
        return None
    if any(marker in raw for marker in TASK_HISTORY_MARKERS):
        return "task_history_document"
    try:
        match = _TOML_META.search(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return None  # _scan_policy rejects non-UTF-8 sources
    if match:
        try:
            meta = tomllib.loads(match.group(1))
        except (tomllib.TOMLDecodeError, RecursionError):
            meta = None
        if isinstance(meta, dict) and meta.get("kind") == "task":
            return "task_document"
    return None


def _read_candidate(root: Path, relative: str) -> bytes:
    target = _inside(root, relative)
    try:
        if not target.is_file():
            raise SetupError("policy_file_missing", 404)
        if target.stat().st_size > POLICY_FILE_LIMIT:
            raise SetupError("policy_file_too_large", 422)
        return target.read_bytes()
    except OSError:
        raise SetupError("policy_file_unreadable", 422) from None


def _normal_relative(root: Path, base: str, value: str) -> str | None:
    """A pointer resolved against the instruction file's folder, kept only inside the project."""
    if "://" in value or value.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", value):
        return None
    joined = os.path.normpath(os.path.join(os.path.dirname(base), value.replace("\\", "/")))
    relative = Path(joined).as_posix()
    if relative.startswith("../") or relative == ".." or Path(relative).is_absolute():
        return None
    return relative


def _pointers(root: Path, instruction: str, raw: bytes) -> list[str]:
    try:
        bodies = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return []
    fenced, found = _fenced(bodies), []
    for index, body in enumerate(bodies):
        if fenced[index]:
            continue
        for pattern in _POINTERS:
            for match in pattern.finditer(body):
                relative = _normal_relative(root, instruction, match["path"])
                if relative and relative not in found and relative not in INSTRUCTION_FILES:
                    found.append(relative)
    return found[:POINTER_LIMIT]


def _block_files(root: Path) -> list[str]:
    """Top-level Markdown of the project root, ``.baton/`` and ``docs/`` carrying the block marker."""
    found, seen = [], 0
    for sub in POLICY_DIRS:
        folder = root / sub if sub else root
        if sub and (is_link(str(folder)) or not folder.is_dir()):
            continue
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError:
            continue
        for entry in entries:
            if not entry.name.lower().endswith(".md"):
                continue
            try:
                if is_link(entry.path) or not entry.is_file(follow_symlinks=False):
                    continue
                seen += 1
                if seen > POLICY_SCAN_LIMIT:
                    raise SetupError("policy_scan_limit", 422)
                if entry.stat(follow_symlinks=False).st_size > POLICY_FILE_LIMIT:
                    continue
                raw = Path(entry.path).read_bytes()
            except OSError:
                continue
            if POLICY_START.encode() in raw:
                found.append(_relative(root, Path(entry.path)))
    return found


def _candidate_state(root: Path, relative: str, origins: list[str]) -> dict:
    """One document classified as values / block / unsupported / error / missing."""
    item = {"path": relative, "origins": origins, "kind": None, "error": None, "raw": None, "scan": None}
    try:
        raw = _read_candidate(root, relative)
    except SetupError as error:
        return {**item, "kind": "missing" if error.code == "policy_file_missing" else "error", "error": error.code}
    item["raw"] = raw
    reason = protected_reason(relative, raw)
    if reason:
        return {**item, "kind": "protected", "error": "policy_source_protected", "protected": reason}
    try:
        scanned = _scan_policy(raw)
    except SetupError as error:
        item.update(kind="error", error=error.code)
        if POLICY_START.encode() in raw or error.code == "policy_duplicate_key":
            item["kind"] = "conflict"
        return item
    item["scan"] = scanned
    if scanned["block"] is not None or scanned["recognized"]:
        item["kind"] = "values"
    elif len(scanned["mentions"]) >= MENTION_THRESHOLD or "conventional" in origins or "designated" in origins:
        item["kind"] = "unsupported"
    else:
        item["kind"] = "none"
    return item


def _instruction_only(origins: list[str]) -> bool:
    return set(origins) == {"instructions"}


def _view(state: str, item: dict | None, *, candidates=(), error=None, designated=None, protected=()) -> dict:
    view = {"state": state, "path": item["path"] if item else None, "revision": None, "values": None,
            "candidates": [c["path"] for c in candidates][:CANDIDATE_LIMIT],
            "candidate_count": len(candidates), "allowed": POLICY_VALUES, "error": error,
            "designated": designated, "origins": item["origins"] if item else [], "format": None,
            "writable": False, "editable_keys": [], "protected": [p["path"] for p in protected][:CANDIDATE_LIMIT]}
    if item and item.get("raw") is not None:
        view["revision"] = _sha(item["raw"])
    if state == "identified":
        view["values"] = _parse_policy(item["raw"])
        view["format"] = "block" if item["scan"]["block"] is not None else "document"
        view["writable"] = item["path"] not in INSTRUCTION_FILES and not protected_reason(item["path"], item["raw"])
        view["editable_keys"] = [k for k in POLICY_KEYS if view["values"][k]["editable"]] if view["writable"] else []
    return view


def read_policy(root: Path, designated: str | None = None) -> dict:
    """Resolve the SETUP section 5 policy source of one project.

    ``identified`` only when exactly one document holds the values (or the user designated one
    path); several holders are ``ambiguous``; a source found in free text that names the policies
    but has no readable value line is ``unsupported``; no source at all is ``missing``.
    """
    root = Path(root)
    if designated:
        item = _candidate_state(root, designated, ["designated"])
        if item["kind"] == "missing":
            return _view("missing", item, error="policy_file_missing", designated=designated)
        if item["kind"] == "protected":
            return _view("invalid", item, error="policy_source_protected", designated=designated, protected=[item])
        if item["kind"] in ("error", "conflict"):
            state = "ambiguous" if item["error"] in ("policy_source_ambiguous", "policy_duplicate_key") else "invalid"
            return _view(state, item, candidates=[item], error=item["error"], designated=designated)
        if item["kind"] == "values":
            return _view("identified", item, candidates=[item], designated=designated)
        return _view("unsupported", item, candidates=[item], error="policy_values_unreadable", designated=designated)
    origins: dict[str, list[str]] = {}
    try:
        for name in INSTRUCTION_FILES:
            try:
                raw = _read_candidate(root, name)
            except SetupError:
                continue
            origins.setdefault(name, []).append("instructions")
            for pointer in _pointers(root, name, raw):
                origins.setdefault(pointer, []).append("pointed:" + name)
        for name in _block_files(root):
            origins.setdefault(name, []).append("block")
        if (root / CONVENTIONAL_SOURCE).is_file():
            origins.setdefault(CONVENTIONAL_SOURCE, []).append("conventional")
    except SetupError as error:
        return _view("invalid", None, error=error.code)
    items = [_candidate_state(root, path, found) for path, found in origins.items()]
    protected = [i for i in items if i["kind"] == "protected"]
    holders = [i for i in items if i["kind"] in ("values", "conflict")]
    if len(holders) > 1:
        return _view("ambiguous", None, candidates=holders, error="policy_source_ambiguous", protected=protected)
    if len(holders) == 1:
        item = holders[0]
        if item["kind"] == "conflict":
            state = "ambiguous" if item["error"] in ("policy_source_ambiguous", "policy_duplicate_key") else "invalid"
            return _view(state, item, candidates=holders, error=item["error"], protected=protected)
        return _view("identified", item, candidates=holders, protected=protected)
    unsupported = [i for i in items if i["kind"] == "unsupported" and not _instruction_only(i["origins"])]
    if unsupported:
        return _view("unsupported", unsupported[0] if len(unsupported) == 1 else None, candidates=unsupported,
                     error="policy_values_unreadable", protected=protected)
    return _view("missing", None, error="policy_source_not_found", protected=protected)


def designate_check(root: Path, value: object) -> str | None:
    """Validate one user-designated source path (relative Markdown inside the project)."""
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > 260:
        raise SetupError("policy_path_invalid", 400)
    relative = Path(value.strip().replace("\\", "/")).as_posix().removeprefix("./")
    if not relative.lower().endswith(".md"):
        raise SetupError("policy_path_invalid", 400)
    if relative in INSTRUCTION_FILES or relative.lower() in {n.lower() for n in INSTRUCTION_FILES}:
        raise SetupError("policy_source_instruction_file", 400)
    if protected_reason(relative, _read_candidate(root, relative)):
        raise SetupError("policy_source_protected", 400)
    return relative


def _edit_policy(raw: bytes, changes: dict) -> bytes:
    """Replace only the edited value spans; a missing key is added in the style of the last entry."""
    scanned = _scan_policy(raw)
    lines = list(scanned["lines"])
    newline = "\r\n" if "\r\n" in scanned["text"] else "\n"
    by_key = {entry["key"]: entry for entry in scanned["entries"]}
    for key, value in changes.items():
        entry = by_key.get(key)
        if entry is None:
            continue
        if not entry["editable"]:
            raise SetupError("policy_value_not_editable", 409)
        if (entry["canonical"] or entry["written"]) == value:
            continue
        line = lines[entry["line"]]
        ending = line[len(line.rstrip("\r\n")):]
        body = line[:len(line) - len(ending)]
        start, end = entry["span"]
        if start == end and not body[:start].endswith((" ", "\t", "|")):
            value = " " + value
        lines[entry["line"]] = body[:start] + value + body[end:] + ending
    missing = [key for key in POLICY_KEYS if key in changes and key not in by_key]
    if missing:
        assignments = [entry for entry in scanned["entries"] if entry["editable"]]
        if assignments:
            last = assignments[-1]
            body = scanned["lines"][last["line"]].rstrip("\r\n")
            head, between = body[:last["key_span"][0]], body[last["key_span"][1]:last["span"][0]]
            close = body[last["span"][1]:last["close"]]
            tail = ("|" + " |" * max(0, last["after"].count("|") - 1)) if last["table"] and last["after"] else ""
            if last["table"] and tail and not close.endswith(" "):
                close += " "
            added = [head + key + between + changes[key] + close + tail + newline for key in missing]
            at = last["line"] + 1
            if at > 0 and not lines[at - 1].endswith(("\n", "\r")):
                lines[at - 1] += newline
        elif scanned["block"] is not None:
            added = [f"- {key}: {changes[key]}{newline}" for key in missing]
            at = scanned["block"][1]
        elif scanned["entries"]:
            # All entries are prose. Add a separate paragraph after the complete document.
            at = len(lines)
            separator = newline if lines[-1].endswith(("\r", "\n")) else newline * 2
            added = [separator, *(f"- {key}: {changes[key]}{newline}" for key in missing)]
        else:
            raise SetupError("policy_source_changed", 409)
        lines[at:at] = added
    return "".join(lines).encode(scanned["encoding"])


# --- AC-06 routing profile ----------------------------------------------------------------
def _routing_error(error: HarnessError) -> str:
    return _safe_code(str(error), "routing_error")


def _role_rows(shown: dict) -> list[dict]:
    rows = []
    for role, item in shown["roles"].items():
        choice = item["choice"]
        rows.append({"role": role, "group": item["group"], "label": item["label"], "source": item["source"],
                     "choice": " ".join(str(choice[k]) for k in ("provider", "family", "effort", "speed")
                                        + (("pin",) if choice.get("pin") else ()))})
    return rows


def read_routing(root: Path, provider: str | None = None, preset: str | None = None) -> dict:
    root = Path(root)
    local = root / ROUTING_FILE
    if is_link(str(local)):
        return {"state": "invalid", "error": "routing_profile_link", "source": "project", "revision": None}
    try:
        shown = routing.show(root, provider, preset, None)
    except HarnessError as error:
        try:
            if local.is_file():
                source, revision, path = "project", _sha(local.read_bytes()), ROUTING_FILE
            elif (root / routing.REFERENCE).is_file():
                source, revision, path = "project_reference", "absent", routing.REFERENCE.as_posix()
            else:
                source, revision, path = "packaged_default", "absent", None
        except OSError:
            return {"state": "invalid", "error": "routing_unreadable", "source": "project", "revision": None}
        return {"state": "invalid", "error": _routing_error(error), "source": source, "path": path,
                "revision": revision}
    selected_path = Path(shown["path"])
    if selected_path == local:
        source, path, revision = "project", ROUTING_FILE, shown["sha256"]
    elif selected_path == root / routing.REFERENCE:
        source, path = "project_reference", routing.REFERENCE.as_posix()
        revision = "reference:" + shown["sha256"]
    else:
        source, path, revision = "packaged_default", None, "absent"
    return {"state": "ok", "source": source, "path": path, "revision": revision, "profile_sha256": shown["sha256"],
            "active": shown["active"], "provider": shown["provider"], "preset": shown["preset"],
            "roles": _role_rows(shown), "providers": ROUTING_PROVIDERS, "presets": routing.PRESETS}


def _set_active(text: str, provider: str, preset: str) -> str:
    crlf = "\r\n" in text
    plain = text.replace("\r\n", "\n")
    if crlf and "\n" in text.replace("\r\n", ""):
        raise SetupError("routing_newline_mixed", 422)
    match = routing.FENCE.search(plain)
    if match is None:
        raise SetupError("routing_edit_unsupported", 422)
    body = match.group(2)
    lines = body.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    header = next((i for i, line in enumerate(lines) if re.match(r"^\s*\[active\]\s*(#.*)?$", line)), None)
    wanted = {"provider": f'provider = "{provider}"', "preset": f'preset = "{preset}"'}
    if header is None:
        lines.extend(["[active]", wanted["provider"], wanted["preset"]])
    else:
        stop = next((i for i in range(header + 1, len(lines)) if re.match(r"^\s*\[", lines[i])), len(lines))
        found = set()
        for index in range(header + 1, stop):
            key = re.match(r"^\s*(provider|preset)\s*=", lines[index])
            if key:
                if key.group(1) in found:
                    raise SetupError("routing_edit_unsupported", 422)
                found.add(key.group(1))
                lines[index] = wanted[key.group(1)]
        lines[header + 1:header + 1] = [wanted[name] for name in ("provider", "preset") if name not in found]
    new_body = "\n".join(lines) + "\n"
    result = plain[:match.start(2)] + new_body + plain[match.end(2):]
    return result.replace("\n", "\r\n") if crlf else result


# --- shared file writes -------------------------------------------------------------------
def _atomic_write(target: Path, data: bytes) -> None:
    """Write beside the target and replace it in one step; on any failure the original stays."""
    try:
        descriptor, temporary = tempfile.mkstemp(prefix="." + target.name + ".", suffix=".baton-tmp",
                                                 dir=target.parent)
    except OSError:
        raise SetupError("write_failed", 500) from None
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        _replace(temporary, target)
    except BaseException as error:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        if isinstance(error, OSError):
            raise SetupError("write_failed", 500) from None
        raise


def _inside(root: Path, relative: str) -> Path:
    """A path below the project root with no link or reparse point between root and target."""
    parts = Path(relative).parts
    if not parts or Path(relative).is_absolute() or Path(relative).drive or ".." in parts:
        raise SetupError("path_outside_project", 400)
    current = Path(root)
    for part in parts:
        current = current / part
        if is_link(str(current)):
            raise SetupError("path_is_link", 409)
    return current


# --- AC-07 baton-flow installer -----------------------------------------------------------
class Installer:
    """The existing trusted ``install_flow_skill.py`` and the skill source next to it."""

    def __init__(self, script: Path, python: str | None = None, *, run=None):
        self.script = Path(script)
        self.source = self.script.resolve().parents[1] / "skills" / "baton-flow"
        self.python = python or child_python()
        self.run = run or (lambda argv, timeout: run_command(argv, timeout))
        self._module = None
        self._module_key = None

    def module(self):
        """The installer's own verification functions, compiled from the hashed bytes.

        ``compile``/``exec`` of the bytes just read writes no ``__pycache__`` next to the trusted
        installer (an import loader would), and the hash names exactly the code that ran.
        """
        raw = self.script.read_bytes()
        key = _sha(raw)
        if self._module is None or self._module_key != key:
            module = types.ModuleType("baton_lounge_install_flow_skill")
            module.__file__ = str(self.script)
            exec(compile(raw, str(self.script), "exec", dont_inherit=True), module.__dict__)  # noqa: S102
            self._module, self._module_key = module, key
        return self._module, key

    def argv(self, host: str, destination: str) -> list[str]:
        return [self.python, str(self.script), "--host", host, "--destination", destination]


def child_python() -> str:
    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe" and executable.with_name("python.exe").is_file():
        return str(executable.with_name("python.exe"))
    return str(executable)


def locate_installer() -> Installer | None:
    module = Path(__file__).resolve()
    for path in (module.parent.parent.parent / "scripts" / "install_flow_skill.py",
                 module.parent.parent / "share" / "baton" / "scripts" / "install_flow_skill.py",
                 Path(sysconfig.get_path("data")) / "share" / "baton" / "scripts" / "install_flow_skill.py"):
        if path.is_file() and (path.resolve().parents[1] / "skills" / "baton-flow" / "SKILL.md").is_file():
            return Installer(path)
    return None


HOST_TARGETS = {"codex": ".agents/skills/baton-flow", "claude": ".claude/skills/baton-flow"}


def install_plan(installer: Installer | None, root: str, host: str) -> dict:
    """Read-only preview: exact target, files and the change for one host."""
    if host not in HOST_TARGETS:
        raise SetupError("host_unsupported", 400)
    target_rel = HOST_TARGETS[host]
    plan = {"host": host, "label": PROVIDER_LABELS[host], "destination": root, "target": target_rel,
            "files": [], "file_count": 0, "state": None, "error": None,
            "command": f"python install_flow_skill.py --host {host} --destination <프로젝트 루트>"}
    if installer is None:
        return {**plan, "state": "installer_unavailable", "revision": _canonical({**plan, "state": "unavailable"})}
    try:
        module, installer_sha = installer.module()
        files = module.verify_source(installer.source)
    except Exception as error:  # the installer raises its own fixed codes; anything else is generic
        code = str(error) if str(error) in _INSTALLER_ERRORS else "source_unavailable"
        return {**plan, "state": "source_unavailable", "error": code,
                "revision": _canonical({**plan, "state": "source_unavailable", "error": code})}
    target = Path(root).joinpath(*target_rel.split("/"))
    existing = None
    try:
        module._reject_links(target)
        lock = target.parent / ".baton-flow.install.lock"
        if lock.exists():
            state = "busy"
        elif not target.exists():
            state = "install"
        elif not target.is_dir():
            state = "conflict"
        else:
            existing = module._inventory(target)
            try:
                marker = json.loads((target / module.MARKER).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                marker = None
            body = {k: v for k, v in existing.items() if k != module.MARKER}
            same = marker == {"schema_version": 1, "owner": "baton-flow", "files": files} and body == files
            state = "unchanged" if same else "conflict"
    except module.SkillInstallError as error:
        state, plan["error"] = "blocked", _safe_code(str(error), "symlink_path")
    except OSError:
        state, plan["error"] = "blocked", "target_unreadable"
    names = sorted(files) + ([module.MARKER] if state == "install" else [])
    plan.update(state=state, files=names, file_count=len(names))
    plan["revision"] = _canonical({"plan": plan, "installer": installer_sha, "source": files, "existing": existing})
    return plan


def _parse_installer_output(code: int, stdout: bytes) -> tuple[str, str | None]:
    lines = _lines(stdout)
    try:
        data = json.loads(lines[-1]) if lines else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return "failed", "installer_output_unrecognized"
    status = data.get("status")
    if code == 0 and status in ("installed", "unchanged"):
        return status, None
    error = data.get("error") if data.get("error") in _INSTALLER_ERRORS else "installer_failed"
    return ("conflict" if error == "skill_conflict" else "failed"), error


# --- AC-07 AI-assisted setup: delivery to the selected subscription CLI ---------------------
AI_TIMEOUT = 300.0
AI_CHECK_TIMEOUT = 30.0
AI_REPLY_LIMIT = 64 * 1024
AI_PREVIEW_LIMIT = 64
# The only host whose isolation is established from its own offline help (Claude Code 2.1.332):
# no built-in tools, no MCP server, user customisations off (managed policy/hooks still apply), user /
# project / local settings files ignored, nobody answers a permission prompt, nothing persisted.
# Subscription login is kept (help: "Auth ... work normally"; OAuth is not a settings file).
AI_ARGS = {"claude": ("-p", "--output-format", "json", "--tools", "", "--strict-mcp-config",
                      "--no-session-persistence", "--safe-mode", "--restricted", "--disable-slash-commands",
                      "--permission-prompts", "none")}
# Each control must appear in the installed CLI's own help before anything is sent.
AI_HELP_ARGS = {"claude": ("--help",)}
AI_REQUIRED_FLAGS = {"claude": ("--print", "--output-format", "--tools", "--strict-mcp-config",
                                "--no-session-persistence", "--safe-mode", "--restricted",
                                "--disable-slash-commands", "--permission-prompts")}
# Codex 0.174.0 has no documented control that keeps the model from reading local files (the
# read-only sandbox limits writes only). Until the separate isolation assessment verifies a control,
# a Codex AI request is refused before any process starts.  Codex status and installs stay.
AI_BLOCKED_HOSTS = {"codex": "host_isolation_unsupported"}
AI_PERMISSIONS = {
    "codex": {"cli": None, "tools": "blocked", "blocked": "host_isolation_unsupported"},
    "claude": {"cli": "claude " + " ".join('""' if a == "" else a for a in AI_ARGS["claude"]), "tools": "none",
               "mcp_servers": "none", "hooks_plugins_skills": "user_disabled", "user_settings_files": "ignored",
               "permission_prompts": "denied", "managed_policy": "applies_if_present"},
}
_SECRET_ENV = re.compile(r"KEY|TOKEN|SECRET|PASSW|CREDENTIAL|COOKIE|AUTH|SESSION", re.I)


def _flag_present(text: str, flag: str) -> bool:
    return re.search(r"(?<![\w-])" + re.escape(flag) + r"(?![\w-])", text) is not None


def child_env_remove(env) -> tuple[str, ...]:
    """Variables the CLI child (and every pre-delivery check) does not inherit: both hosts'
    billing variables (``subscription.strip_env``) and any secret-looking name.  The CLI's own
    subscription channel (``CODEX_HOME``/``CLAUDE_CONFIG_DIR`` and its stored login) is kept."""
    from .subscription import strip_env
    return tuple(sorted(set(strip_env()) | {name for name in env if _SECRET_ENV.search(name)}))


def _config_revision(host: str, env, user_home) -> str:
    """Hash of the host's own billing-relevant config file, so a change after the preview is seen."""
    if host == "claude":
        path = Path(env.get("CLAUDE_CONFIG_DIR") or Path(user_home) / ".claude") / "settings.json"
    else:
        path = Path(env.get("CODEX_HOME") or Path(user_home) / ".codex") / "config.toml"
    try:
        return _sha(path.read_bytes()) if path.is_file() else "absent"
    except OSError:
        return "unreadable"


def _default_ai_run(argv, cwd, input_text, timeout, env_remove):
    """The existing trusted process runner (capped streams, timeout, whole process tree ended)."""
    from .execution import run_process
    return run_process(argv, cwd, input_text, timeout, lambda: None, env_remove=env_remove)


def _default_ai_resolve(host):
    """The existing quota-window resolution of each subscription CLI (Codex via node + codex.js)."""
    if host == "antigravity":
        from .cli_providers import AntigravityCLIProvider
        try:
            return AntigravityCLIProvider()._command()
        except FileNotFoundError:
            return None
    from .quota_window import _resolve
    return _resolve(host, shutil.which)


def _codex_reply(stdout: str) -> tuple[str | None, str | None]:
    """Last agent message of a completed ``codex exec --json`` turn, else a fixed code."""
    text, completed, failed = None, False, False
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "turn.completed":
            completed = True
        elif kind in ("error", "turn.failed"):
            failed = True
        item = event.get("item")
        if kind == "item.completed" and isinstance(item, dict) and item.get("type") == "agent_message" \
                and isinstance(item.get("text"), str):
            text = item["text"]
    if failed:
        return None, "cli_reported_error"
    if not completed or text is None:
        return None, "reply_unrecognized"
    return text, None


def _claude_reply(stdout: str) -> tuple[str | None, str | None]:
    """``result`` of ``claude -p --output-format json``, else a fixed code."""
    try:
        data = json.loads(stdout)
    except ValueError:
        return None, "reply_unrecognized"
    if not isinstance(data, dict):
        return None, "reply_unrecognized"
    if data.get("is_error") is True:
        return None, "cli_reported_error"
    if not isinstance(data.get("result"), str):
        return None, "reply_unrecognized"
    return data["result"], None


def _text(value) -> str:
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value or "")


class AiDelivery:
    """Deliver one approved request to the chosen host and return its reply text only.

    ``check`` runs immediately before each delivery (and for the preview) with the same resolved
    executable, environment and config the child gets: the shared subscription-only billing rule
    (``subscription.billing_findings``), the CLI's version, its own help for every isolation
    control, and its auth status (``subscription.login_status`` and the lounge parser).  Any
    unknown refuses the request before the prompt is sent.  The CLI runs in an empty temporary
    folder with no tools; BATON alone validates the proposal and writes the approved file.
    """

    def __init__(self, *, run=None, resolve=None, timeout: float = AI_TIMEOUT, env=None, user_home=None,
                 clock=time.time):
        self.run = run or _default_ai_run
        self.resolve = resolve or _default_ai_resolve
        self.timeout = timeout
        self.env = os.environ if env is None else env
        self.user_home = Path(user_home) if user_home else Path.home()
        self.clock = clock

    @staticmethod
    def argv(host: str, command: list[str]) -> list[str]:
        if host not in AI_ARGS:
            raise SetupError(AI_BLOCKED_HOSTS.get(host, "host_unsupported"), 409)
        return [*command, *AI_ARGS[host]]

    def env_remove(self) -> tuple[str, ...]:
        return child_env_remove(self.env)

    def check(self, host: str) -> dict:
        """Offline pre-delivery check; never sends a prompt or a quota ping.  Only names and fixed
        codes are kept (no output text, no environment or settings values)."""
        from .subscription import billing_findings, login_status
        result = {"host": host, "ok": False, "error": None, "findings": [], "executable": None, "launch": None,
                  "version": None, "verified_version": VERIFIED_VERSIONS.get(host), "version_matches": False,
                  "config_revision": None, "checked_at": self.clock(), "fingerprint": None}
        if host in AI_BLOCKED_HOSTS:
            return {**result, "error": AI_BLOCKED_HOSTS[host]}
        if host not in AI_ARGS:
            return {**result, "error": "host_unsupported"}
        try:
            command = self.resolve(host)
        except (OSError, ValueError):
            command = None
        if not command:
            return {**result, "error": "cli_not_found"}
        command = [str(part) for part in command]
        result.update(executable=command[-1], launch=command,
                      config_revision=_config_revision(host, self.env, self.user_home))
        findings = billing_findings(host, env=self.env, user_home=self.user_home)
        if findings:
            return {**result, "error": "billing_blocked", "findings": findings}
        remove = self.env_remove()
        try:
            with tempfile.TemporaryDirectory(prefix="baton-lounge-check-") as scratch:
                def run(args):
                    return self.run([*command, *args], Path(scratch), None, AI_CHECK_TIMEOUT, remove)
                code, out, err, stop = run(["--version"])
                found = _VERSION.search(" ".join(_lines(_text(out), _text(err)))) if code == 0 and not stop else None
                if not found:
                    return {**result, "error": "cli_version_unknown"}
                result.update(version=found.group(1), version_matches=found.group(1) == VERIFIED_VERSIONS[host])
                code, out, err, stop = run(list(AI_HELP_ARGS[host]))
                if stop or code != 0:
                    return {**result, "error": "cli_controls_unknown"}
                missing = [flag for flag in AI_REQUIRED_FLAGS[host] if not _flag_present(_text(out) + _text(err), flag)]
                if missing:
                    return {**result, "error": "cli_controls_unsupported", "findings": missing}
                code, out, err, stop = run(list(STATUS_ARGS[host]))
                blocking, _reason = login_status(host, command, lambda argv: (code, _text(out), _text(err), stop))
        except FileNotFoundError:
            return {**result, "error": "cli_not_found"}
        except (OSError, ValueError, subprocess.SubprocessError):
            return {**result, "error": "cli_check_failed"}
        state, _why = PARSERS[host](code, _text(out), _text(err)) if not stop else ("unknown", "timeout")
        if blocking == "billing" or (state == "logged_out" and _why == "non_subscription_auth"):
            return {**result, "error": "billing_blocked", "findings": ["auth_status"]}
        if blocking or state != "logged_in":
            return {**result, "error": "auth_not_confirmed"}
        result["ok"] = True
        result["fingerprint"] = _canonical({k: result[k] for k in ("host", "launch", "version", "config_revision")})
        return result

    @staticmethod
    def public(check: dict) -> dict:
        """What the page and the operation record show: no launch list, only names and codes."""
        return {k: check.get(k) for k in ("host", "ok", "error", "findings", "executable", "version",
                                         "verified_version", "version_matches", "checked_at")}

    def deliver(self, host: str, prompt: str, approved: str | None = None) -> dict:
        """Check, then (only if the check passes and matches the approved one) run the CLI once."""
        check = self.check(host)
        outcome = {"status": "failed", "error": None, "text": None, "delivered": False, "check": self.public(check)}
        if not check["ok"]:
            return {**outcome, "error": check["error"]}
        if approved is not None and check["fingerprint"] != approved:
            return {**outcome, "error": "host_changed"}
        with tempfile.TemporaryDirectory(prefix="baton-lounge-ai-") as scratch:
            try:
                outcome["delivered"] = True
                code, out, _err, stop = self.run(self.argv(host, check["launch"]), Path(scratch), prompt,
                                                 self.timeout, self.env_remove())
            except FileNotFoundError:
                return {**outcome, "delivered": False, "error": "cli_not_found"}
            except (OSError, ValueError, subprocess.SubprocessError):
                return {**outcome, "error": "cli_failed"}
        if stop:
            return {**outcome, "error": "timeout" if stop == "timeout" else "cli_stopped"}
        text, error = (_codex_reply if host == "codex" else _claude_reply)(_text(out))
        if code != 0:
            return {**outcome, "error": error if error == "cli_reported_error" else "cli_failed"}
        if text is None:
            return {**outcome, "error": error}
        return {**outcome, "status": "completed", "text": text[:AI_REPLY_LIMIT]}


def _proposal(text: str) -> dict:
    """The one JSON object of a reply (an optional ```json fence is allowed)."""
    body = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*\n(.*)\n```", body, re.S)
    if fenced:
        body = fenced.group(1).strip()
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end < start:
        raise SetupError("proposal_invalid", 422)
    try:
        value = json.loads(body[start:end + 1])
    except ValueError:
        raise SetupError("proposal_invalid", 422) from None
    if not isinstance(value, dict):
        raise SetupError("proposal_invalid", 422)
    return value


def _policy_proposal(value: dict) -> dict:
    values = value.get("values")
    if not isinstance(values, dict) or set(value) - {"values", "reason"}:
        raise SetupError("proposal_invalid", 422)
    changes = {}
    for key, chosen in values.items():
        canonical = _CANONICAL_KEYS.get(key.lower()) if isinstance(key, str) else None
        if canonical is None or not isinstance(chosen, str):
            raise SetupError("proposal_invalid", 422)
        allowed = next((v for v in POLICY_VALUES[canonical] if v.lower() == chosen.strip().lower()), None)
        if allowed is None:
            raise SetupError("proposal_invalid", 422)
        changes[canonical] = allowed
    return changes


def _routing_proposal(value: dict) -> tuple[str, str]:
    active = value.get("active")
    if not isinstance(active, dict) or set(value) - {"active", "reason"} or set(active) != {"provider", "preset"} \
            or active["provider"] not in ROUTING_PROVIDERS or active["preset"] not in routing.PRESETS:
        raise SetupError("proposal_invalid", 422)
    return active["provider"], active["preset"]


# --- orchestration --------------------------------------------------------------------------
class LoungeSetup:
    """Unit 2 operations for one server instance.  Adapters are injected for offline tests."""

    def __init__(self, registry, *, locate=None, run=run_command, clock=time.time,
                 installer: Installer | None | str = "auto", delivery: AiDelivery | None | str = "auto",
                 resolve=None):
        self.registry = registry
        self.locate = locate or shutil.which
        # Status shows the program an AI request launches: the delivery's resolution unless a
        # test injects ``locate``/``resolve`` explicitly.
        self.run = run
        self.clock = clock
        self.installer = locate_installer() if installer == "auto" else installer
        # The shipped server delivers approved AI requests through the real CLIs (AiDelivery);
        # tests replace only its subprocess and resolution boundary.
        self.delivery = AiDelivery() if delivery == "auto" else delivery
        if resolve is None and locate is None:
            resolve = self.delivery.resolve if isinstance(self.delivery, AiDelivery) else _default_ai_resolve
        self.resolve = resolve
        self._locks: dict[tuple, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self._operations: OrderedDict[str, dict] = OrderedDict()
        self._operations_guard = threading.Lock()
        self._ai_running: set[tuple] = set()
        self._previews: OrderedDict[str, str] = OrderedDict()
        self._threads: list[threading.Thread] = []
        # action -> (project, body) -> target, or None when the body names nothing that can be approved
        self.targets: dict[str, object] = {}

    def _lock(self, *key) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(key, threading.Lock())

    # --- AC-05 ------------------------------------------------------------------------
    def providers(self) -> dict:
        stored = self.registry.provider_status()
        items = []
        for provider in CONNECTIONS:
            value = stored.get(provider)
            if not isinstance(value, dict):
                value = {"provider": provider, "label": PROVIDER_LABELS[provider], "state": None,
                         "reason": "not_observed", "command": STATUS_COMMANDS[provider],
                         "verified_version": VERIFIED_VERSIONS[provider], "version": None, "version_matches": False,
                         "model_source": "cli_default", "observed_at": None, "subscription": False,
                         "executable": None}
            items.append(value)
        return {"providers": items, "login_scope": "provider_cli"}

    def refresh_provider(self, provider: object) -> dict:
        if provider not in CONNECTIONS:
            raise SetupError("provider_unknown", 404)
        lock = self._lock("provider", provider)
        if not lock.acquire(blocking=False):
            raise SetupError("provider_refresh_in_progress", 409)
        try:
            observation = observe_provider(provider, locate=self.locate, run=self.run, clock=self.clock,
                                           resolve=self.resolve)
            self.registry.record_provider_status(provider, observation)
            return observation
        finally:
            lock.release()

    # --- AC-06 ------------------------------------------------------------------------
    def _project(self, project_id) -> tuple[dict, Path]:
        project = self.registry.ensure_active(project_id)
        return project, Path(project["path"])

    def _designated(self, project_id) -> str | None:
        value = self.registry.project_settings(project_id)["value"].get("policy_source")
        return value if isinstance(value, str) else None

    def policy(self, project_id, root: Path) -> dict:
        return read_policy(root, self._designated(project_id))

    def setup_view(self, project_id) -> dict:
        project, root = self._project(project_id)
        installs = [install_plan(self.installer, str(root), host) for host in PROVIDERS]
        for plan in installs:
            plan.pop("revision", None)
        return {"project": project, "policy": self.policy(project["project_id"], root), "routing": read_routing(root),
                "installs": installs, "providers": self.providers()["providers"],
                "ai": {"delivery": "available" if self.delivery is not None else "not_configured",
                       "purposes": list(AI_PURPOSES)}}

    def designate_policy(self, project_id, body: dict) -> dict:
        """Record (or clear) the one source the user authorises for this project in the lounge
        registry; the project itself gets no new file."""
        project, root = self._project(project_id)
        relative = designate_check(root, body.get("path"))
        self.registry.update_project_setting(project["project_id"], "policy_source", relative)
        return {"project_id": project["project_id"], "policy": read_policy(root, relative)}

    def _apply_policy(self, project_id, root: Path, path: str, revision: str, changes: dict, base_values=None) -> dict:
        with self._lock("file", str(root), "policy"):
            current = self.policy(project_id, root)
            if current["state"] != "identified" or current["path"] != path:
                raise SetupError("policy_source_changed", 409, current=current)
            if not current["writable"]:
                raise SetupError("policy_source_read_only", 409, current=current)
            target = _inside(root, path)
            try:
                raw = target.read_bytes()
            except OSError:
                raise SetupError("policy_source_changed", 409, current=current) from None
            if _sha(raw) != revision:
                raise SetupError("revision_conflict", 409, current=current,
                                 differences=_differences(base_values, current["values"]))
            if protected_reason(path, raw):  # final apply: the exact bytes about to be replaced
                raise SetupError("policy_source_protected", 409, current=current)
            data = _edit_policy(raw, changes)
            if data == raw:
                return {"status": "unchanged", "policy": current}
            _atomic_write(target, data)
        after = self.policy(project_id, root)
        return {"status": "saved" if after["revision"] == _sha(data) else "changed_after_write", "policy": after}

    def save_policy(self, project_id, body: dict) -> dict:
        project, root = self._project(project_id)
        revision, path, changes = body.get("revision"), body.get("path"), body.get("values")
        if (not isinstance(revision, str) or not isinstance(path, str) or not isinstance(changes, dict)
                or not changes or set(changes) - set(POLICY_KEYS)
                or any(changes[k] not in POLICY_VALUES[k] for k in changes)):
            raise SetupError("policy_invalid", 400)
        result = self._apply_policy(project["project_id"], root, path, revision, changes, body.get("base_values"))
        return {**result, "project_id": project["project_id"]}

    def _apply_routing(self, root: Path, revision: str, provider: str, preset: str, base_active=None,
                       *, approved_profile=None) -> dict:
        with self._lock("file", str(root), "routing"):
            current = read_routing(root)
            target = _inside(root, ROUTING_FILE)
            if (current.get("revision") != revision
                    or (approved_profile is not None and current.get("profile_sha256") != approved_profile)):
                raise _routing_conflict(current, base_active)
            if current["state"] != "ok":
                raise SetupError(current.get("error") or "routing_invalid", 409, current=_routing_summary(current))
            if current["active"] == {"provider": provider, "preset": preset} and current["source"] == "project":
                return {"status": "unchanged", "routing": current, "next_task": _next_task(current)}
            try:
                source = target if current["source"] == "project" else routing.profile_path(root)
                raw = source.read_bytes()
                if _sha(raw) != current["profile_sha256"]:
                    raise _routing_conflict(read_routing(root), base_active)
                text = raw.decode("utf-8")
            except (OSError, UnicodeDecodeError, HarnessError):
                raise SetupError("routing_unreadable", 409) from None
            data = _set_active(text, provider, preset).encode("utf-8")
            with tempfile.TemporaryDirectory(prefix="baton-routing-check-") as scratch:
                (Path(scratch) / ROUTING_FILE).write_bytes(data)
                try:
                    checked = routing.show(Path(scratch), None, None, None)
                except HarnessError as error:
                    raise SetupError("routing_edit_invalid", 422, detail=_routing_error(error)) from None
            if checked["active"] != {"provider": provider, "preset": preset}:
                raise SetupError("routing_edit_unsupported", 422)
            if protected_reason(ROUTING_FILE, text.encode("utf-8")):
                raise SetupError("policy_source_protected", 409)
            latest = read_routing(root)
            if (latest.get("source") != current["source"]
                    or latest.get("profile_sha256") != current["profile_sha256"]):
                raise _routing_conflict(latest, base_active)
            _atomic_write(target, data)
        after = read_routing(root)
        status = "saved" if after.get("revision") == _sha(data) else "changed_after_write"
        return {"status": status, "routing": after, "next_task": _next_task(after)}

    def save_routing(self, project_id, body: dict) -> dict:
        project, root = self._project(project_id)
        revision, provider, preset = body.get("revision"), body.get("provider"), body.get("preset")
        profile = body.get("profile_sha256")
        if (not isinstance(revision, str) or provider not in ROUTING_PROVIDERS or preset not in routing.PRESETS):
            raise SetupError("routing_invalid", 400)
        if "profile_sha256" in body and (not isinstance(profile, str) or not re.fullmatch(r"[0-9a-f]{64}", profile)):
            raise SetupError("routing_invalid", 400)
        result = self._apply_routing(root, revision, provider, preset, body.get("base_active"), approved_profile=profile)
        return {**result, "project_id": project["project_id"]}

    def routing_preview(self, project_id, body: dict) -> dict:
        project, root = self._project(project_id)
        provider, preset = body.get("provider"), body.get("preset")
        if provider is not None and provider not in ROUTING_PROVIDERS:
            raise SetupError("routing_invalid", 400)
        if preset is not None and preset not in routing.PRESETS:
            raise SetupError("routing_invalid", 400)
        shown = read_routing(root, provider, preset)
        result = {"project_id": project["project_id"], "show": shown, "resolve": None}
        author, approved = body.get("author"), body.get("approved")
        if author is None:
            return result
        intent = {"author": author}
        for key, value in (("provider", provider), ("preset", preset), ("reviewer", body.get("reviewer"))):
            if value is not None:
                intent[key] = value
        if not isinstance(approved, list) or not all(isinstance(v, str) and len(v) <= 300 for v in approved):
            raise SetupError("routing_invalid", 400)
        intent["approved"] = approved
        try:
            result["resolve"] = routing.resolve(root, intent)
        except HarnessError as error:
            result["resolve"] = {"error": _routing_error(error)}
        return result

    # --- AC-07 install ------------------------------------------------------------------
    def install_preview(self, project_id, body: dict, issue) -> dict:
        project, root = self._project(project_id)
        host = body.get("host")
        if host not in HOST_TARGETS:
            raise SetupError("host_unsupported", 400)
        plan = install_plan(self.installer, str(root), host)
        if plan["state"] == "install":
            plan["confirmation"] = issue("install", _target(project["project_id"], host, str(root)), plan["revision"])
        return {"project_id": project["project_id"], "plan": plan}

    def install(self, project_id, body: dict, session_id: str, confirmation=None) -> dict:
        project, root = self._project(project_id)
        host, revision = body.get("host"), body.get("revision")
        with self._lock("install", project["project_id"], host):
            plan = install_plan(self.installer, str(root), host)
            if plan["revision"] != revision:
                return {"status": 409, "body": {"error": "install_plan_changed", "host": host, "plan": plan}}
            if plan["state"] != "install":
                return {"status": 200, "body": {"host": host, "outcome": plan["state"], "error": plan["error"],
                                                "readback": plan, "ran": False}}
            argv = self.installer.argv(host, str(root))
            try:
                code, out, _ = self.installer.run(argv, INSTALL_TIMEOUT)
                outcome, error = _parse_installer_output(code, out)
            except subprocess.TimeoutExpired:
                outcome, error = "failed", "installer_timeout"
            except (OSError, subprocess.SubprocessError, ValueError):
                outcome, error = "failed", "installer_failed"
            readback = install_plan(self.installer, str(root), host)
            if outcome in ("installed", "unchanged") and readback["state"] != "unchanged":
                outcome, error = "failed", "readback_mismatch"
            return {"status": 200, "body": {"host": host, "outcome": outcome, "error": error, "readback": readback,
                                            "ran": True}}

    # --- AC-07 AI-assisted setup request ------------------------------------------------
    def _ai_request(self, project: dict, root: Path, host: str, purpose: str) -> dict:
        """The exact request BATON delivers: target, purpose, enforced permissions and prompt."""
        if purpose == "policy":
            policy = self.policy(project["project_id"], root)
            if policy["state"] != "identified":
                raise SetupError("policy_source_" + policy["state"], 409, policy=policy)
            if not policy["writable"]:
                raise SetupError("policy_source_read_only", 409, policy=policy)
            target = {"path": policy["path"], "revision": policy["revision"], "keys": list(policy["editable_keys"])}
            current = {k: v["value"] if v["recognized"] else None for k, v in policy["values"].items()}
            allowed = "\n".join(f"- {k}: {' | '.join(POLICY_VALUES[k])}" for k in target["keys"])
            goal = ("이 프로젝트의 다섯 운영 정책(Roadmap·SDD·Review·Validation·Checker) 값을 정본 문서에 적힌 "
                    "기존 규칙과 맞게 제안한다. 이미 맞는 값은 그대로 둔다.")
            reply = '{"values": {"<정책 이름>": "<허용 값>", ...}}  (바꿀 키만, 없으면 {"values": {}})'
            context = [f"현재 인식된 값 (미확인 값은 null): {json.dumps(current, ensure_ascii=False)}",
                       "수정 가능한 정책과 허용 값:", allowed]
        else:
            view = read_routing(root)
            if view["state"] != "ok":
                raise SetupError(view.get("error") or "routing_invalid", 409)
            target = {"path": ROUTING_FILE, "revision": view["revision"], "keys": ["active.provider", "active.preset"],
                      "source": view["source"], "profile_sha256": view["profile_sha256"]}
            goal = "다음 신규 Task의 작성·검토 모델 라우팅에 쓸 활성 provider와 preset을 이 프로젝트에 맞게 제안한다."
            reply = '{"active": {"provider": "codex|claude", "preset": "economy|standard|accelerated"}}'
            # Choice has four validated words followed by an optional free-form model pin.
            roles = "\n".join(f"- {r['role']}: {' '.join(r['choice'].split()[:4])}" for r in view["roles"])
            context = [f"현재 활성: {json.dumps(view['active'], ensure_ascii=False)}",
                       f"허용 provider: {', '.join(ROUTING_PROVIDERS)} · 허용 preset: {', '.join(routing.PRESETS)}",
                       "현재 역할별 선택:", roles]
        permissions = {**AI_PERMISSIONS[host], "working_folder": "empty_temporary_folder", "model_reads": "prompt_only",
                       "model_writes": False, "apply": "baton_validates_then_writes", "write_paths": [target["path"]],
                       "write_keys": target["keys"], "bound_revision": target["revision"], "network_installs": False,
                       "credentials": False, "git": False, "model_login": "subscription_only",
                       "environment": "billing_and_secret_variables_removed",
                       "pre_delivery_check": "billing_version_controls_auth",
                       "timeout_seconds": int(self.delivery.timeout) if self.delivery is not None else None}
        prompt = "\n".join([
            "BATON 라운지의 설정 요청이다. 도구를 쓰지 말고, 명령을 실행하거나 파일을 읽고 쓰지 마라.",
            "답은 아래 형식의 JSON 객체 하나만 쓴다. 설명 문장은 쓰지 않는다.",
            f"대상 프로젝트 ID: {project['project_id']}",
            f"목적: {goal}",
            "권한(BATON이 강제): 모델은 아무것도 쓰지 않는다. BATON이 답을 검사한 뒤 승인한 설정 파일의 "
            f"{', '.join(target['keys'])}만 바꾼다. "
            "인증 값, 네트워크 설치, 다른 프로젝트, 기존 Task, Git은 다루지 않는다.",
            *context,
            f"답 형식: {reply}",
        ])
        return {"host": host, "purpose": purpose, "project_id": project["project_id"], "destination": str(root),
                "target": target, "permissions": permissions, "prompt": prompt}

    def ai_preview(self, project_id, body: dict, issue) -> dict:
        project, root = self._project(project_id)
        host, purpose = body.get("host"), body.get("purpose")
        if host not in PROVIDERS or purpose not in AI_PURPOSES:
            raise SetupError("ai_request_invalid", 400)
        if self.delivery is None:
            raise SetupError("ai_delivery_not_configured", 503)
        request = self._ai_request(project, root, host, purpose)
        # A live offline check of the same executable/config/auth the child will use; the stored
        # status observation (of any age) is shown but never trusted for the approval.
        check = self.delivery.check(host)
        revision = _canonical({"request": request, "host_check": check["fingerprint"]})
        state = self.registry.provider_status().get(host, {}).get("state")
        preview = {"request": request, "revision": revision, "host_state": state,
                   "host_check": AiDelivery.public(check)}
        if check["ok"]:
            with self._operations_guard:
                self._previews[revision] = check["fingerprint"]
                while len(self._previews) > AI_PREVIEW_LIMIT:
                    self._previews.popitem(last=False)
            preview["confirmation"] = issue("ai_request", _target(project["project_id"], host, str(root), purpose),
                                            revision)
        return {"project_id": project["project_id"], "preview": preview}

    def ai_request(self, project_id, body: dict, session_id: str, confirmation=None) -> dict:
        """Start the approved delivery; the outcome is tracked as an operation (202 + polling)."""
        project, root = self._project(project_id)
        host, purpose, revision = body.get("host"), body.get("purpose"), body.get("revision")
        if host not in PROVIDERS or purpose not in AI_PURPOSES:
            return {"status": 400, "body": {"error": "ai_request_invalid"}}
        if self.delivery is None:
            return {"status": 503, "body": {"error": "ai_delivery_not_configured"}}
        if host in AI_BLOCKED_HOSTS:
            return {"status": 409, "body": {"error": AI_BLOCKED_HOSTS[host], "host": host}}
        try:
            request = self._ai_request(project, root, host, purpose)
        except SetupError as error:
            return {"status": 409, "body": {"error": "ai_request_changed", "detail": error.code}}
        with self._operations_guard:
            approved = self._previews.get(revision) if isinstance(revision, str) else None
        if approved is None or _canonical({"request": request, "host_check": approved}) != revision:
            return {"status": 409, "body": {"error": "ai_request_changed", "request": request}}
        busy = (project["project_id"], purpose)
        with self._operations_guard:
            if busy in self._ai_running:
                return {"status": 409, "body": {"error": "ai_request_busy", "purpose": purpose}}
            self._ai_running.add(busy)
            self._previews.pop(revision, None)
        operation = secrets.token_hex(12)
        self._attach(confirmation, operation, project["project_id"])
        thread = threading.Thread(target=self._ai_run,
                                  args=(project["project_id"], root, request, confirmation, busy, approved),
                                  name="baton-lounge-ai", daemon=True)
        self._threads.append(thread)
        thread.start()
        return {"status": 202, "deferred": True,
                "body": {"state": "running", "operation": operation, "host": host, "purpose": purpose}}

    def _ai_run(self, project_id: str, root: Path, request: dict, confirmation, busy: tuple,
                approved: str | None = None) -> None:
        host, purpose, target = request["host"], request["purpose"], request["target"]
        outcome, error, applied, delivered, check, findings = "failed", None, None, False, None, []
        try:
            # The check runs again here, immediately before the prompt would be sent, and must
            # match the approved executable/version/config; any refusal sends nothing.
            sent = self.delivery.deliver(host, request["prompt"], approved=approved)
            error, delivered, check = sent["error"], sent["delivered"], sent["check"]
            findings = list((check or {}).get("findings") or []) if sent["error"] in (
                "billing_blocked", "cli_controls_unsupported") else []
            if sent["status"] == "completed":
                try:
                    proposal = _proposal(sent["text"])
                    if purpose == "policy":
                        changes = _policy_proposal(proposal)
                        if set(changes) - set(target["keys"]):
                            raise SetupError("proposal_invalid", 422)
                        if changes:
                            result = self._apply_policy(project_id, root, target["path"], target["revision"], changes)
                            outcome = "applied" if result["status"] == "saved" else result["status"]
                        else:
                            outcome = "unchanged"
                        applied = {"values": changes}
                    else:
                        provider, preset = _routing_proposal(proposal)
                        result = self._apply_routing(root, target["revision"], provider, preset,
                                                     approved_profile=target["profile_sha256"])
                        outcome = "applied" if result["status"] == "saved" else result["status"]
                        applied = {"active": {"provider": provider, "preset": preset}}
                except SetupError as problem:
                    outcome = "conflict" if problem.status == 409 else "failed"
                    error = problem.code
        except Exception:  # never leave an approval "running" forever
            outcome, error = "failed", "internal_error"
        finally:
            # The project state is read back only now, after the operation has finished.
            try:
                readback = {"policy": self.policy(project_id, root), "routing": _routing_summary(read_routing(root))}
            except Exception:
                readback = None
            result = {"status": 200, "body": {"host": host, "purpose": purpose, "outcome": outcome, "error": error,
                                              "proposal": applied, "target": target, "readback": readback,
                                              "delivered": delivered, "findings": findings, "host_check": check}}
            with self._operations_guard:
                self._ai_running.discard(busy)
            if confirmation is not None:
                self.finish(confirmation, result)

    def operation(self, project_id, operation: str, session_id: str) -> dict:
        with self._operations_guard:
            entry = next((e for e in self._operations.values() if e.get("operation") == operation), None)
            if entry is None or entry["session"] != session_id or entry.get("project_id") != project_id:
                raise SetupError("operation_not_found", 404)
            if entry["state"] == "running":
                return {"operation": operation, "state": "running"}
            return {"operation": operation, "state": "done", "status": entry["result"]["status"],
                    "result": entry["result"]["body"]}

    # --- approvals: one execution per confirmation ------------------------------------
    def confirmation_tuple(self, action: str, project_id, body: dict):
        """(token, action, target, revision) for the privileged decision, or None."""
        token, revision = body.get("confirmation"), body.get("revision")
        if not isinstance(token, str) or not isinstance(revision, str):
            return None
        try:
            project = self.registry.get(project_id)
        except Exception:
            return None
        if action == "install":
            if body.get("host") not in HOST_TARGETS:
                return None
            target = _target(project["project_id"], body["host"], project["path"])
        elif action == "ai_request":
            if body.get("host") not in PROVIDERS or body.get("purpose") not in AI_PURPOSES:
                return None
            target = _target(project["project_id"], body["host"], project["path"], body["purpose"])
        elif action in self.targets:
            target = self.targets[action](project, body)
            if target is None:
                return None
        else:
            return None
        return token, action, target, revision

    def begin(self, confirmation: tuple, session_id: str) -> None:
        """Record the approval as running.  Called by the session store while it consumes the
        token, so a duplicate submission always finds this record (409 or replay, never 403)."""
        token, action, target, revision = confirmation
        with self._operations_guard:
            self._operations[_sha(token.encode("utf-8"))] = {"session": session_id, "action": action,
                                                             "target": target, "revision": revision,
                                                             "state": "running", "result": None}
            done = [k for k, e in self._operations.items() if e["state"] != "running"]
            while len(self._operations) > OPERATION_LIMIT and done:
                self._operations.pop(done.pop(0))

    def _attach(self, confirmation, operation: str, project_id: str) -> None:
        if confirmation is None:
            return
        with self._operations_guard:
            entry = self._operations.get(_sha(confirmation[0].encode("utf-8")))
            if entry is not None:
                entry.update(operation=operation, project_id=project_id)

    def finish(self, confirmation: tuple, result: dict) -> None:
        with self._operations_guard:
            entry = self._operations.get(_sha(confirmation[0].encode("utf-8")))
            if entry is not None:
                entry.update(state="done", result=result)

    def replay(self, confirmation: tuple | None, session_id: str) -> dict | None:
        """The recorded outcome of an already used approval (same session, operation and binding)."""
        if confirmation is None:
            return None
        token, action, target, revision = confirmation
        with self._operations_guard:
            entry = self._operations.get(_sha(token.encode("utf-8")))
            if entry is None or (entry["session"], entry["action"], entry["target"], entry["revision"]) != (
                    session_id, action, target, revision):
                return None
            if entry["state"] == "running":
                return {"status": 409, "body": {"error": "operation_in_progress", "replayed": True,
                                                "operation": entry.get("operation")}}
            return {"status": entry["result"]["status"], "body": {**entry["result"]["body"], "replayed": True}}


def _target(project_id: str, host: str, root: str, *extra: str) -> str:
    return "|".join((project_id, host, root, *extra))


def _routing_summary(view: dict) -> dict:
    return {key: view.get(key) for key in ("state", "error", "source", "path", "revision", "active")}


def _routing_conflict(view: dict, base_active) -> SetupError:
    current = _routing_summary(view)
    current["role_choices"] = {row["role"]: row["choice"] for row in view.get("roles", [])}
    comparable = {k: v for k, v in (view.get("active") or {}).items()
                  if isinstance(base_active, dict) and isinstance(base_active.get(k), str)}
    return SetupError("revision_conflict", 409, current=current, differences=_differences(base_active, comparable))


def _next_task(view: dict) -> dict:
    if view.get("state") != "ok":
        return {"state": view.get("state"), "error": view.get("error")}
    return {"provider": view["active"]["provider"], "preset": view["active"]["preset"],
            "profile_sha256": view["profile_sha256"], "source": view["source"]}


def _differences(base, current) -> list[dict]:
    """Field-level differences between what the page read and what is on disk now."""
    if not isinstance(current, dict):
        return []
    base = base if isinstance(base, dict) else {}
    result = []
    for key in current:
        now = current[key]["value"] if isinstance(current[key], dict) else current[key]
        before = base.get(key)
        if isinstance(before, dict):
            before = before.get("value")
        if before != now:
            result.append({"field": key, "read": before if isinstance(before, (str, type(None))) else None,
                           "current": now})
    return result
