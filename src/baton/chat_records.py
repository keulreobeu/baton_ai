"""LOUNGE-CHATS-001 AC-01, AC-02: read the AI chats that are already on this computer.

Ported from the owner's earlier collector (chat-analysis/tools/collect_chats.py): the same message ids, so
an older collection can be imported without counting a chat twice. Sources are opened read-only and never
changed. Secrets and contact details are replaced before a text leaves this module.
"""
from __future__ import annotations

from collections import defaultdict
from contextlib import closing
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3

HOST = "main-pc"
PERSON = ("direct", "likely")  # typed by the owner: confirmed by Orca, or by the CLI's own record
LINE_LIMIT = 32 * 1024 * 1024


# --- text ---------------------------------------------------------------------------------------
# Korean particles follow a word without a space, so the edges are named: `\b` does not see them.
_EDGE, _VALUE = r"(?<![A-Za-z0-9_])", r"[^\s;)\]}\"'\[가-힣]{6,}"
SECRETS = (
    ("개인키", re.compile(r"-----BEGIN [\w ]*PRIVATE KEY-----.*?(?:-----END [\w ]*PRIVATE KEY-----|\Z)", re.S)),
    ("토큰", re.compile(
        _EDGE + r"(?:[srp]k[-_][A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9]{8,}|github_pat_[A-Za-z0-9_]{8,}|glpat-[A-Za-z0-9_-]{8,}|AKIA[A-Z0-9]{12,}"
        r"|AIza[A-Za-z0-9_-]{20,}|ya29\.[A-Za-z0-9_-]{10,}|xox[abprs]-[A-Za-z0-9-]{8,}|hf_[A-Za-z0-9]{10,}"
        r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]*)")),
    ("토큰", re.compile(_EDGE + r"(?:bearer|basic)\s+(?-i:(?=[A-Za-z0-9.~+/=_-]*[0-9A-Z=]))[A-Za-z0-9.~+/=_-]{12,}", re.I)),
    ("비밀값", re.compile(
        r"((?:api[ _-]?key|access[ _-]?token|refresh[ _-]?token|client[ _-]?secret|secret|password|passwd|비밀번호|패스워드|암호|인증키)"
        r"[\"']?\s*[:=]\s*[\"']?)" + _VALUE, re.I)),
    ("비밀값", re.compile(r"((?:password|passwd|비밀번호|패스워드|암호|인증키)(?:는|은|가|이|를|을| is)?\s+)(?=[^\s가-힣]*\d)" + _VALUE, re.I)),
    ("비밀값", re.compile(r"((?:token|key|secret)[\"']?\s*[:=]\s*[\"']?)[A-Za-z0-9+/_-]{32,}", re.I)),
    ("비밀값", re.compile(r"(://[^/\s:@]{1,64}:)[^/\s:@*\[]{3,}(?=@)")),
    ("주민번호", re.compile(r"(?<!\d)\d{6}-[1-4]\d{6}(?!\d)")),
    ("전화번호", re.compile(r"(?<!\d)(?:01[016789]|\+82[ -]?\(?0?\)?1[016789])[ .-]?\d{3,4}[ .-]?\d{4}(?!\d)")),
    ("이메일", re.compile(r"[A-Za-z0-9_.+-]{1,64}@[A-Za-z0-9_-]{1,63}(?:\.[A-Za-z0-9_-]{2,}){1,4}")),
)


def mask(text: str) -> str:
    for name, pattern in SECRETS:
        text = pattern.sub(lambda m, k=name: (m.group(1) if m.lastindex else "") + f"[{k}]", text)
    return text


def folder(path) -> str:
    """The folder without the Windows account name."""
    value = str(path or "").split("::")[-1].replace("\\", "/").removeprefix("//?/")
    value = re.sub(r"^file:/+", "", value).replace("%3A", ":").replace("%3a", ":").rstrip("/")
    return re.sub(r"^(?:[a-z]:/users|/home)/[^/]+", "~", value, flags=re.I)  # connected projects are kept in lower case


def project(label: str) -> str:
    """The folder below a workspace root names the project; its worktrees belong to it."""
    found = (re.search(r"(?:^[a-z]:/workspaces|/(?:orca/workspaces|orca/projects|desktop|projects|documents|temp|repos|dev|github|code))/([^/]+)", label, re.I)
             or re.match(r"(?:~|[a-z]:)/(?:orca/)?([^/]+)", label, re.I))
    return found.group(1) if found else "기타"


def _ms(value) -> int | None:
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)
    except (ValueError, AttributeError, OverflowError, OSError):
        return None


BAD_ROW = (ValueError, TypeError, KeyError, AttributeError, IndexError)  # one malformed record, not a failed source


def _each(rows, take) -> None:
    for row in rows:
        try:
            take(row)
        except BAD_ROW:
            pass


def _blocks(content) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text") or "" for b in content or [] if isinstance(b, dict)
                     and b.get("type") in ("text", "Text", "input_text", "output_text"))


# --- who wrote it: fixed patterns and recorded senders only, never a guess from the prose ----------------
_WORKER = re.compile(r"You are (?:a worker started by Orca|working inside Orca)")
_WORKER_TASK = re.compile(r"task ID is:|worker started by Orca|You are working inside Orca|then follow it")
_NOTICE = re.compile(r"\s*(?:<task-notification>|\[Agent mail|──── From:|\[[^\]\n]{1,30}자동 알림\])")
_ORCHESTRATION = re.compile(r"orchestration message.{0,160}orca orchestration check", re.S)
_SYSTEM = re.compile(
    r"\s*(?:<command-|<local-command-|<system-reminder>|<environment_context>|<user_instructions>|# AGENTS\.md"
    r"|<turn_aborted>|<subagent_notification>|<send_user_message_question_reply>|\[Request interrupted"
    r"|This session is being continued from a previous|Base directory for this skill|<skill>)")


def _marker(text: str) -> str | None:
    if _WORKER.search(text[:400]) or ("orca orchestration" in text and _WORKER_TASK.search(text)):
        return "agent"
    if _NOTICE.match(text) or _ORCHESTRATION.search(text[:2000]):
        return "agent"
    return "system" if _SYSTEM.match(text) else None


def _claude_origin(row, text) -> str:
    turn = row.get("turnOrigin")
    kind, source = turn.get("kind") if isinstance(turn, dict) else turn, row.get("promptSource")
    if found := _marker(text):
        return found
    if source == "system" or kind in ("task_notification", "auto_continuation", "scheduled"):
        return "system"
    return "likely" if kind == "human" and source in ("typed", "queued", "suggestion_accepted") else "unknown"


def _orca_origin(row, payload, body, caller, created) -> str:
    """A typed entry is the owner's only when the recorded device and the calling client agree."""
    actor, typed = body.get("from") or {}, body.get("typedBy") or {}
    if actor.get("kind") == "agent" and payload.get("origin") == "host":
        return "agent"
    if (caller.startswith("agent-send:") or body.get("command")
            or caller in ("trusted-local:usage-limit-continue", "trusted-local:restart-continuation")):
        return "system"
    if created and row["ordinal"] == 0 and not typed:
        return "system"
    if (not row["admitted_personal"] or row["recovered"] or actor
            or (payload.get("source") or {}).get("kind") not in (None, "user")):
        return "unknown"
    if typed.get("by") == "host" and caller == "desktop-renderer":
        return "direct"
    if typed.get("by") == "device" and caller and typed.get("deviceId") == caller:
        return "direct"
    return "unknown"


# --- one source at a time --------------------------------------------------------------------------
class Chats:
    """What one source holds. A session is (host, store, native id); a message id never changes."""

    def __init__(self):
        self.sessions: dict[tuple, dict] = {}
        self.messages: list[tuple] = []  # (mid, sid, at in ms, role, origin, text, uid)
        self.links: dict[str, str] = {}  # native id -> the Orca chat that already holds it

    def session(self, store, native, provider, *, host=HOST, cwd=None, model=None):
        found = self.sessions.setdefault((host, store, native), {"provider": provider, "cwd": "", "model": ""})
        found["cwd"], found["model"] = found["cwd"] or cwd or "", model or found["model"]
        return (host, store, native)

    def message(self, key, uid, at, role, origin, text):
        text = mask(text.replace("\0", "").encode("utf-8", "replace").decode().strip())  # a cut emoji cannot be stored
        if text and type(at) is int and 0 < at < 4_000_000_000_000:
            # `uid` is without the session: a resumed chat copies its earlier messages into a new one
            self.messages.append((message_id(key, uid), session_id(key), at, role, origin, text, message_id(key[:2], uid)))


def message_id(key, uid) -> str:
    return hashlib.sha256("|".join((*key, str(uid))).encode()).hexdigest()[:24]


def session_id(key) -> str:
    return ":".join(key)


def _lines(path):
    with open(path, "rb") as source:
        while raw := source.readline(LINE_LIMIT):
            yield raw


def read_claude(path) -> Chats:
    """One transcript of Claude Code. A helper agent's own chat is not a conversation of the owner."""
    out, answers = Chats(), {}
    def take(row):
        raw = row
        if b'"type":"user"' not in raw and b'"type":"assistant"' not in raw:
            return
        try:
            row = json.loads(raw)
        except ValueError:
            return
        if not isinstance(row, dict) or row.get("type") not in ("user", "assistant") or not row.get("sessionId") or row.get("isSidechain"):
            return
        message, at = row.get("message") or {}, _ms(row.get("timestamp"))
        if row["type"] == "assistant":
            if message.get("model") == "<synthetic>":
                return
            key = out.session("claude", row["sessionId"], "claude", cwd=row.get("cwd"), model=message.get("model"))
            text = _blocks(message.get("content"))
            if text.strip():
                answers.setdefault((key, message.get("id") or row.get("uuid")), (at, []))[1].append(text)
            return
        key = out.session("claude", row["sessionId"], "claude", cwd=row.get("cwd"))
        if row.get("isMeta") or row.get("isCompactSummary"):
            return
        text = re.sub(r"<system-reminder>.*?</system-reminder>", "", _blocks(message.get("content")), flags=re.S)
        if text.strip():
            out.message(key, row.get("uuid"), at, "user", _claude_origin(row, text), text)

    _each(_lines(path), take)
    for (key, uid), (at, parts) in answers.items():
        out.message(key, uid, at, "assistant", "", "\n".join(parts))
    return out


def read_only(path) -> sqlite3.Connection:
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=20)
    db.row_factory = sqlite3.Row
    return db


def read_codex(history, state) -> Chats:
    out, threads = Chats(), {}
    with closing(read_only(state)) as db:
        for row in db.execute("SELECT id,cwd,model,source,thread_source,originator FROM threads"):
            threads[row["id"]] = row
    with closing(read_only(history)) as db:
        for tid, uid, kind, at, body in db.execute(
                "SELECT thread_id,item_id,item_type,created_at_ms,item_json FROM thread_items "
                "WHERE item_type IN ('userMessage','agentMessage') ORDER BY thread_id,rollout_ordinal"):
            row = threads.get(tid)
            helper = row and ("subagent" in (row["source"] or "") or row["thread_source"] in ("subagent", "guardian_review"))
            if helper:
                continue
            try:
                doc = json.loads(body)
                said = doc.get("text") or "" if kind == "agentMessage" else _blocks(doc.get("content"))
                said.strip()
            except BAD_ROW:
                continue
            key = out.session("codex", tid, "codex", cwd=row and row["cwd"], model=row and row["model"])
            if kind == "agentMessage":
                out.message(key, uid, at, "assistant", "", said)
                continue
            typed = "likely" if row and row["originator"] == "Codex Desktop" else "unknown"
            out.message(key, uid, at, "user", _marker(said) or typed, said)
    return out


def read_antigravity(path, folders) -> Chats:
    out, native = Chats(), Path(path).parents[2].name
    key = out.session("antigravity", native, "antigravity", cwd=folders.get(native))
    def take(row):
        raw = row
        try:
            row = json.loads(raw)
        except ValueError:
            return
        text, uid, at = row.get("content") or "", f"{native}:{row.get('step_index')}", _ms(row.get("created_at"))
        if row.get("type") == "USER_INPUT":
            asked = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", text, re.S)
            text = asked.group(1) if asked else text
            out.message(key, uid, at, "user", _marker(text) or "unknown", text)
        elif row.get("type") == "PLANNER_RESPONSE":
            out.session("antigravity", native, "antigravity", model=row.get("model"))
            out.message(key, uid, at, "assistant", "", text)

    _each(_lines(path), take)
    return out


def antigravity_folders(path) -> dict[str, str]:
    with closing(read_only(path)) as db:
        found = {}
        for native, uris in db.execute("SELECT conversation_id,workspace_uris FROM conversation_summaries"):
            uri = re.search(r"file:/+[^\"\]\s,]+", str(uris or ""))
            found[native] = uri.group(0) if uri else str(uris or "")
        return found


def _envelope(body):
    mail = ((body.get("from") or {}).get("orchestration") or {}).get("messages") or []
    pair = (mail[0].get("runId"), mail[0].get("messageId")) if len(mail) == 1 else (None, None)
    return pair if all(pair) else None


def read_orca(path) -> Chats:
    """Chats held in Orca. Only Orca records which device typed a message, so its copy is the one kept."""
    out, providers = Chats(), {}
    with closing(read_only(path)) as db:
        def record(row):
            sid, body = row
            row = json.loads(body)
            providers[sid] = row.get("provider") or "unknown"
            out.session("orca", sid, providers[sid], cwd=(row.get("location") or {}).get("workspaceId"),
                        model=(row.get("options") or {}).get("model"))
            for ref in row.get("providerHandleChain") or []:
                handle = ref["handle"]
                native = handle.get("threadId") or handle.get("sessionId") or handle.get("nativeId")
                if native:
                    out.links[native] = sid

        _each(db.execute("SELECT session_id,record_json FROM agent_session_records"), record)
        for sid, cwd in db.execute("SELECT session_id,workspace_id FROM journal_chat_state"):
            if sid in providers:
                out.session("orca", sid, providers[sid], cwd=cwd)
        callers, starts, commands = {}, {}, defaultdict(list)
        def receipt(row):
            if row["method"] == "agentSession.create" and row["caller_key"] == "trusted-local:runtime":
                starts[row["session_id"]] = row["accepted_at"]
            elif row["method"] == "agentSession.conversationCommand":
                commands[row["session_id"]].append(row["accepted_at"])
            elif row["method"] == "agentSession.send":
                sent = json.loads(row["result_json"] or "{}").get("messageId") or row["operation_id"]
                callers.setdefault((row["session_id"], sent), row["caller_key"])

        _each(db.execute("SELECT session_id,method,caller_key,operation_id,result_json,accepted_at "
                              "FROM agent_session_command_receipts WHERE status='accepted'"), receipt)
        seen, admitted, mails, turns = set(), set(), set(), set()
        def submission(row):
            sid, uid = row["session_id"], (row["session_id"], row["epoch"], row["message_id"])
            if uid in seen or sid not in providers:
                return
            seen.add(uid)
            admitted.add((sid, row["item_id"]))
            payload, body = json.loads(row["payload_json"]), json.loads(row["admission_body_json"] or "{}")
            caller = callers.get((sid, payload.get("queuedMessageId") or row["message_id"]), "") or ""
            created = sid in starts and 0 <= row["submitted_at"] - starts[sid] < 1000
            origin, text = _orca_origin(row, payload, body, caller, created), _blocks(body.get("blocks"))
            if origin == "unknown":
                if text.strip() == "/compact" and any(abs(row["submitted_at"] - at) < 1000 for at in commands[sid]):
                    origin = "system"
                else:
                    origin = _marker(text) or ("likely" if row["admitted_personal"] else "unknown")
            if pair := _envelope(body):
                mails.add(pair)
            if row["codex_turn_id"] and text:
                turns.add((row["codex_turn_id"], text))
            out.message((HOST, "orca", sid), "|".join(map(str, uid)), row["submitted_at"], "user", origin, text)

        _each(db.execute("SELECT * FROM journal_submission_attempts WHERE current=1 AND dispatch_state='accepted' ORDER BY submitted_at"), submission)
        def entry(row):
            sid = row["session_id"]
            if sid not in providers:
                return
            payload = json.loads(row["payload_json"])
            body = payload.get("body") or {}
            key, uid, text = (HOST, "orca", sid), f"{sid}|{row['epoch']}|{row['item_id']}", _blocks(body.get("blocks"))
            if row["message_role"] == "assistant":
                out.message(key, uid, payload.get("observedAt"), "assistant", "", text)
            elif (sid, row["item_id"]) not in admitted:
                pair = _envelope(body)
                if not ((pair and pair in mails) or (row["codex_turn_id"], text) in turns):
                    origin = "system" if body.get("sentAs") == "goal" else _marker(text) or "unknown"
                    out.message(key, uid, payload.get("observedAt"), "user", origin, text)

        _each(db.execute("SELECT session_id,epoch,item_id,message_role,codex_turn_id,payload_json FROM journal_items "
                              "WHERE message_role IN ('user','assistant') AND hidden=0 AND subagent_row=0"), entry)
    return out


# --- where the chats are ------------------------------------------------------------------------------
def _newest(folder_, pattern):
    """The database a CLI uses now: its number grows when the format changes."""
    found = [(int(m.group(1)), p) for p in Path(folder_).glob(pattern.replace("#", "*"))
             if (m := re.fullmatch(re.escape(pattern).replace(r"\#", r"(\d+)"), p.name)) and p.is_file()]
    return max(found)[1] if found else None


def sources(env=None, user_home=None) -> list[dict]:
    """Every place to look: {name, kind, files}. `files` is empty when that AI has no chats here."""
    env, home = os.environ if env is None else env, Path(user_home) if user_home else Path.home()
    claude = Path(env.get("CLAUDE_CONFIG_DIR") or home / ".claude") / "projects"
    codex, gemini = Path(env.get("CODEX_HOME") or home / ".codex"), home / ".gemini"
    orca = Path(env.get("APPDATA") or home) / "orca/agent-session-domain.db"
    pair = [_newest(codex, "thread_history_#.sqlite"), _newest(codex, "state_#.sqlite")]
    transcripts = [p for name in ("antigravity-cli", "antigravity")
                   for p in sorted((gemini / name / "brain").glob("*/.system_generated/logs/transcript_full.jsonl"))]
    return [{"name": "Orca", "kind": "orca", "files": [orca] if orca.is_file() else []},
            {"name": "Claude Code", "kind": "claude", "files": sorted(p for p in claude.glob("*/*.jsonl") if p.is_file())},
            {"name": "Codex", "kind": "codex", "files": pair if all(pair) else []},
            {"name": "Antigravity", "kind": "antigravity", "files": transcripts,
             "folders": gemini / "antigravity-cli/conversation_summaries.db"}]
