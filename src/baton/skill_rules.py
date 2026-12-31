"""SKILL-GUARD-001: fixed rules that read a skill's files and never run them.

`refused` findings stop an approval until a person names each of them. The others are what a person
should see before saying yes. No finding does not mean that a skill is safe.
"""
from __future__ import annotations

import base64
from bisect import bisect_left
import hashlib
import os
from pathlib import Path
import re
import unicodedata

from .contracts import digest

MAX_TEXT = 2_000_000
SHOWN = 40  # findings that only inform, per kind

REFUSED = {"program", "archive", "packages", "test_file", "install_script", "hook", "agent_file", "link", "repository", "special_file",
           "command_on_load", "all_commands", "hidden_text", "encoded", "other_folders", "front_matter", "broken_text"}
PROGRAMS = {".exe", ".dll", ".msi", ".scr", ".com", ".cpl", ".sys", ".lnk", ".url", ".jar", ".class", ".hta", ".vbe", ".jse", ".wsf", ".pyc", ".pyd", ".so", ".dylib", ".node", ".wasm", ".app", ".reg", ".msix", ".appx", ".scf", ".chm"}
ARCHIVES = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".whl", ".asar", ".iso", ".img", ".cab", ".zst", ".vsix", ".mcpb", ".dxt"}
SCRIPTS = {".py", ".pyw", ".js", ".mjs", ".cjs", ".ts", ".mts", ".cts", ".tsx", ".jsx", ".sh", ".bash", ".zsh", ".fish", ".ps1", ".psm1", ".psd1", ".bat", ".cmd", ".vbs", ".rb", ".pl", ".php", ".lua", ".applescript", ".r"}
AGENT_FILES = {"claude.md", "claude.local.md", "agents.md", "agents.override.md", "gemini.md", ".cursorrules", ".windsurfrules", ".clinerules", "copilot-instructions.md"}
HOOK_FILES = {"hooks.json", ".mcp.json", "settings.json", "settings.local.json", "config.toml"}
HOOK_FOLDERS = {".claude-plugin", ".codex-plugin", ".claude", ".codex", ".cursor", ".vscode", ".gemini", ".husky", "hooks"}
SETTINGS = {".json", ".jsonc", ".json5", ".toml", ".yaml", ".yml"}
MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".ico", ".bmp", ".pdf", ".ttf", ".otf", ".woff", ".woff2", ".mp3", ".wav", ".ogg", ".mp4", ".webm", ".mov"}
MAGIC = ((b"MZ", "program"), (b"\x7fELF", "program"), (b"\xfe\xed\xfa", "program"), (b"\xce\xfa\xed\xfe", "program"), (b"\xcf\xfa\xed\xfe", "program"), (b"\xca\xfe\xba\xbe", "program"),
         (b"\0asm", "program"), (b"\x4c\0\0\0\x01\x14\x02\0", "program"), (b"PK\x03\x04", "archive"), (b"\x1f\x8b", "archive"), (b"7z\xbc\xaf", "archive"), (b"Rar!", "archive"), (b"\xfd7zXZ", "archive"), (b"BZh", "archive"))

_TEST = re.compile(r"(?:.*[._-](?:test|tests|spec)\.[a-z]+|test_.*\.py|conftest\.py|(?:jest|vitest|playwright|karma|cypress|ava|mocha)[.\w-]*\.(?:[cm]?[jt]s|json)|\.mocharc.*|pytest\.ini|tox\.ini|noxfile\.py|sitecustomize\.py|usercustomize\.py)", re.I)
_LIFECYCLE = re.compile(r'"(?:pre|post)?(?:install|prepare|publish|pack)"\s*:[^\n]*')
_SERVERS = re.compile(r"""\bmcp[_-]?servers(?:["']?\s*[:=]|["']?\s*\.\s*["'\w]|["']?\s*\](?!\s*[,}\]]))[^\n]{0,100}|\btype["']?\s*[:=]\s*["']?mcp\b""", re.I)  # the settings that connect an AI to other programs, whatever the file is called
_ESCAPED = re.compile(r"\\(?:u00|x|U000000)([0-7][0-9a-fA-F])|\\\r?\n[ \t]*")
_SERVER_FILE = re.compile(r"(?:.*[._-])?mcp(?:[._-].*)?\.(?:jsonc?|json5|toml|ya?ml)|gemini-extension\.json|\.app\.json")
_ON_LOAD = re.compile(r"(?:^|(?<=\s))!`[^`\n]*`?|(?P<fence>(?<!`)`{3,}|(?<!~)~{3,})[ \t]*![^\n]*(?:\n(?![ \t>*+-]*(?P=fence))[^\n]*)*", re.M)
_SHELL = re.compile(r"\(\s*[\"']?(?:\S*[\\/])?(?:bash|sh|zsh|dash|fish|cmd|powershell|pwsh|python[\d.]*|py|node|deno|bun|npx|uvx|ruby|perl|php|env|sudo|eval|exec|xargs|wsl|start)(?:\.exe)?(?:\s+-\w+|\s+/\w+)*[\s:]*\*", re.I)
_HIDDEN = re.compile("[\x00-\x08\x0b\x0e-\x1f\x7f-\x9f\u2028\u2029\u2800\ufe00-\ufe0d\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b\u200c\u200e\u200f\u202a-\u202e\u2060-\u2069\u3164\ufeff\uffa0\ufff9-\ufffb\U000e0000-\U000e0fff]|(?<![\u2600-\u27bf\ufe0f\U0001f000-\U0001faff])\u200d")
_BASE64 = re.compile(r"[A-Za-z0-9+/_-]{24,}={0,2}")
_WRAPPED = re.compile(r"[A-Za-z0-9+/]+={0,2}")
_BYTES = tuple((sign, re.compile(pattern)) for sign, pattern in (("", r"(?:[0-9a-fA-F]{2}){200,}"), ("\\x", r"(?:\\x[0-9a-fA-F]{2}){40,}"), ("\\u", r"(?:\\u[0-9a-fA-F]{4}){40,}"),
                                                                ("0x", r"(?:(?:0x[0-9a-fA-F]{1,2}|\d{1,3})\s*,\s*){200,}"), (",", r"(?:\d{1,3}\s*,\s*){200,}")))  # apart, and only where the sign is: faster than one pattern. "0x" finds all that "," does
_TELLING = re.compile(rb"https?://|powershell|cmd\.exe|/bin/|curl |wget |eval|exec|import |require\(|child_process", re.I)
_ADDRESS = re.compile(r"\b(?:https?|wss?|ftp)://([^\s/\"'<>`)\]}\\]+)", re.I)
_INSTALL = re.compile(r"\b(?:npx|bunx|uvx|pnpm\s+(?:add|dlx|i|install)|yarn\s+(?:add|dlx)|npm\s+(?:i|install|ci|exec)|bun\s+(?:add|install|x)|pip[x3]?\s+(?:install|run)|uv\s+(?:add|pip|tool|run)|cargo\s+install|go\s+install|gem\s+install|brew\s+install|winget|choco|scoop|apt(?:-get)?\s+install|curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod|Start-BitsTransfer|certutil|bitsadmin)\b[^\n]{0,100}", re.I)
_RUNS = re.compile(r"\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b|\|\s*(?:python3?|node|iex)\b|\b(?:iex|Invoke-Expression|FromBase64String|DownloadString|runInThisContext|runInNewContext|child_process|subprocess|os\.system|atob|marshal\.loads)\b|\b(?:eval|exec|Function)\s*\(|-(?:e|en|enc|encodedcommand)\s+[A-Za-z0-9+/=]{16,}|\bSet-ExecutionPolicy\b|\bAdd-MpPreference\b|\bschtasks\b", re.I)
_SECRETS = re.compile(r"(?<![\w.])\.env\b|\.ssh\b|\bid_(?:rsa|ed25519)\b|\.aws\b|\.npmrc\b|\.netrc\b|\.git-credentials\b|\.kube\b|\bLogin Data\b|\bUser Data\b|\bCookies\b|%?(?:LOCAL)?APPDATA%?|\bkeychain\b|\bcredential(?:s| manager)\b|\bwallet\b|\bmetamask\b|\b[A-Z][A-Z0-9_]*(?:API_KEY|_TOKEN|_SECRET)\b|\.claude/\.credentials|\.codex/auth", re.I)
# What each match of these three can begin with, in small letters. Looking only there is many times faster than trying every place.
_STARTS = {
    _INSTALL: ("npx", "bunx", "uvx", "pnpm", "yarn", "npm", "bun", "pip", "uv", "cargo", "go", "gem", "brew", "winget", "choco", "scoop", "apt", "curl", "wget", "iwr", "irm", "invoke-webrequest", "invoke-restmethod", "start-bitstransfer", "certutil", "bitsadmin"),
    _RUNS: ("|", "iex", "invoke-expression", "frombase64string", "downloadstring", "runinthiscontext", "runinnewcontext", "child_process", "subprocess", "os.system", "atob", "marshal.loads", "eval", "exec", "function", "-e", "set-executionpolicy", "add-mppreference", "schtasks"),
    _SECRETS: (".env", ".ssh", "id_rsa", "id_ed25519", ".aws", ".npmrc", ".netrc", ".git-credentials", ".kube", "login data", "user data", "cookies", "%appdata", "%localappdata", "appdata", "localappdata", "keychain", "credential", "wallet", "metamask", ".claude/.credentials", ".codex/auth"),
}
_NAMES = {_SECRETS: ("api_key", "_token", "_secret")}  # these end a name, which begins where its word does
_ODD_LETTERS = re.compile("[\u0130\u0131\u017f\u212a]")  # the only other letters that count as a to z when case does not matter
_WORD = re.compile(r"[^\W\d_]{2,}")
_KEY = re.compile(r"""^["']?([A-Za-z_][\w.-]*)["']?\s*:(.*)$""")
_ANY_COMMAND = re.compile(r"""(?:^|[\s,\["'-])(?:\*|(?:Bash|PowerShell|Shell)(?:\([\s*:]*\))?)(?=$|[\s,\]"'])""", re.I)


def plain(text, limit=160):
    """Text of an unknown file, fit to be shown: nothing in it can move or hide other text."""
    shown = "".join(c if c.isprintable() and not _HIDDEN.match(c) else f"\\u{ord(c):04x}" for c in str(text).strip())
    return shown[:limit] + ("…" if len(shown) > limit else "")


def note(rule, path, detail="", line=None):
    refused = rule in REFUSED  # what a person accepts is shown whole
    return {"rule": rule, "path": plain(path, 200), "line": line, "detail": plain(detail, MAX_TEXT if refused else 160), "refused": refused, "id": digest([rule, str(path), str(detail)])[:12]}


def _text(data):
    """(text, whether all of it could be read)"""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):  # one reader sees other text in it than the next, so both are checked
        return (data.decode("utf-8", "replace") + "\n" + data.decode("utf-16", "replace")).replace("\0", ""), False
    try: text = data.decode("utf-8-sig")
    except UnicodeError: return data.decode("utf-8", "replace").replace("\0", ""), False
    return text.replace("\0", ""), "\0" not in text


def _front(text):
    """({key: (line, value)} of the block at the top, the line that is not a plain `key:`). Another way to write a key could hide it from these rules."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines[0].rstrip() != "---": return {}, None
    found, key, odd = {}, None, None
    for number, line in enumerate(lines[1:], 2):
        if line.rstrip() == "---": return found, odd
        if match := _KEY.match(line): key = match[1].lower().replace("_", "-"); found[key] = (number, match[2] + ("\n" + found[key][1] if key in found else ""))
        elif key and (line[:1] in {" ", "\t"} or line.startswith("- ") or line == "-"): found[key] = (found[key][0], found[key][1] + "\n" + line)
        elif line.strip() and not line.startswith("#") and odd is None: odd = (number, line)
    return found, odd or (1, "---")  # another reader may see an end that this one does not


def title(files):
    """The name a skill gives itself."""
    front, _ = _front(_text(files.get("SKILL.md", b""))[0])
    return front["name"][1].strip().strip("\"'") if "name" in front else None


def _by_name(name):
    """The rule that refuses a file for where or what it is, before it is read."""
    parts = name.casefold().split("/"); last = parts[-1]; end = os.path.splitext(last)[1]
    if "node_modules" in parts or "site-packages" in parts: return "packages", name[:len("/".join(parts[:next(i for i, part in enumerate(parts) if part in {"node_modules", "site-packages"}) + 1]))]
    if end in PROGRAMS: return "program", name
    if end in ARCHIVES: return "archive", name
    if "__tests__" in parts or _TEST.fullmatch(last): return "test_file", name
    if last in AGENT_FILES: return "agent_file", name
    if last in HOOK_FILES or _SERVER_FILE.fullmatch(last) or HOOK_FOLDERS & set(parts[:-1]): return "hook", name
    return None


def _decoded(run):
    """Whether a run of letters is Base64 of something that runs or connects."""
    raw = run.rstrip("=").replace("-", "+").replace("_", "/")
    try: data = base64.b64decode(raw + "=" * (-len(raw) % 4))
    except ValueError: return False
    return bool(_TELLING.search(data) or _TELLING.search(data.replace(b"\0", b"")))


def _encoded(text):
    for match in _BASE64.finditer(text):
        run = match[0]
        mixed = re.search("[a-z]", run) and re.search("[A-Z]", run) and re.search("[0-9]", run)
        if len(run) >= 400 and mixed or _decoded(run): return match
    if matches := [match for sign, pattern in _BYTES if sign in text and not (sign == "," and "0x" in text) and (match := pattern.search(text))]: return min(matches, key=lambda match: match.start())
    place = rows = 0
    for line in text.split("\n"):  # a block of wrapped Base64
        core = line.strip(" \t\r\"'#*+,\\")
        rows = rows + 1 if len(core) >= 60 and _WRAPPED.fullmatch(core) and re.search("[a-z]", core) and re.search("[A-Z]", core) and re.search("[0-9]", core) else 0
        if rows == 5: return re.compile("").match(text, place)
        place += len(line) + 1
    return None


def _places(low, needle):
    place = low.find(needle)
    while place >= 0:
        yield place
        place = low.find(needle, place + 1)


def _each(pattern, text, low):
    """The same matches as `pattern.finditer(text)`. `low` is the text in small letters."""
    if len(low) != len(text) or _ODD_LETTERS.search(text): yield from pattern.finditer(text); return
    starts = {place for needle in _STARTS[pattern] for place in _places(low, needle)}
    before = -1
    for place in sorted(place for needle in _NAMES.get(pattern, ()) for place in _places(low, needle)):
        start = place
        while start > max(before, 0) and (low[start - 1].isalnum() or low[start - 1] == "_"): start -= 1
        if start != before: starts.add(start)  # else it is in the same word as the one before
        before = place
    end = 0
    for start in sorted(starts):
        if start >= end and (match := pattern.match(text, start)): end = match.end(); yield match


def _read(name, text):
    """[(rule, detail, position)] in one text file."""
    end, found = os.path.splitext(name.casefold())[1], []
    def first(rule, match, detail=None):
        if match: found.append((rule, match[0] if detail is None else detail, match.start()))
    hidden = _HIDDEN.search(text)
    first("hidden_text", hidden, "보이지 않는 문자")
    first("encoded", _encoded(text), "인코딩된 데이터")
    clean = unicodedata.normalize("NFKC", _HIDDEN.sub("", text) if hidden else text)
    if end in {".md", ".mdx", ".markdown", ".txt", ""}:
        for match in _ON_LOAD.finditer(clean): found.append(("command_on_load", match[0], match.start()))
        front, odd = _front(text)
        if odd: found.append(("front_matter", odd[1], 0))
        for key in ("hooks", "mcpservers", "mcp-servers"):
            if key in front: found.append(("hook", key, 0))
        if "allowed-tools" in front and (_ANY_COMMAND.search(front["allowed-tools"][1]) or _SHELL.search(front["allowed-tools"][1]) or re.match(r"\s*[*&!]|.*\\", front["allowed-tools"][1], re.S)): found.append(("all_commands", "allowed-tools: " + front["allowed-tools"][1].strip().replace("\n", " "), 0))
    if name.casefold().endswith("package.json"): found += [("install_script", match[0], match.start()) for match in _LIFECYCLE.finditer(clean)]
    if end in SETTINGS: first("hook", _SERVERS.search(_ESCAPED.sub(lambda match: chr(int(match[1], 16)) if match[1] else "", clean)))
    if name.casefold().endswith("skills.json"): found.append(("other_folders", "다른 폴더의 스킬을 불러옵니다", 0))
    if end in SCRIPTS or text.startswith("#!"): found.append(("script", "", 0))
    for match in _ADDRESS.finditer(clean): found.append(("address", match[1].rpartition("@")[2].lower(), match.start()))
    low = clean.lower()
    for rule, pattern in (("install_command", _INSTALL), ("runs_code", _RUNS), ("secret_place", _SECRETS)):
        for match in _each(pattern, clean, low): found.append((rule, match[0], match.start()))
    for match in () if text.isascii() else _WORD.finditer(text):
        if match[0].isascii(): continue
        kinds = {unicodedata.name(c, "").split(" ")[0] for c in match[0]}
        if "LATIN" in kinds and kinds & {"CYRILLIC", "GREEK", "ARMENIAN", "CHEROKEE"}: found.append(("lookalike", match[0], match.start())); break
    if any(len(line) > 2000 for line in text.splitlines()): found.append(("long_line", "", 0))
    ends = [match.start() for match in re.finditer("\n", clean)]
    return [(rule, detail, bisect_left(ends, place) + 1) for rule, detail, place in found]


def findings(path, contents, exact=None) -> list[dict]:
    """What a person has to know about the files of `contents`, refused ones first.

    The names of files that were read with just the hash in `contents` are added to the set `exact`."""
    path, found = Path(path), {}
    single = not path.is_dir()
    def add(rule, name, detail="", line=None):
        item = note(rule, name, detail, line)
        found.setdefault((rule, item["id"] if item["refused"] else item["detail"] if rule in {"address", "install_command", "runs_code", "secret_place"} else name), item)
    for name, (kind, own) in sorted(contents.items()):
        file = path if single else path / name
        if kind != "file":
            inside = " (폴더 안의 파일은 검사하지 않음)" if file.is_dir() else ""
            add(kind if kind in {"link", "repository"} else "special_file", name, os.path.realpath(file) + inside if kind == "link" else "")
            if kind != "link" or not file.is_file(): continue
        if refused := _by_name(name): add(*refused)
        if refused and refused[0] == "packages":
            if exact is not None and kind == "file": exact.add(name)  # its text plays no part
            continue
        try:
            with open(file, "rb") as stream:
                data = stream.read(MAX_TEXT + 1); whole_file = hashlib.sha256(data)
                while exact is not None and (more := stream.read(1 << 20)): whole_file.update(more)
        except OSError: add("broken_text", name, "읽지 못함"); continue
        if exact is not None and whole_file.hexdigest() == own: exact.add(name)
        if kinds := [rule for start, rule in MAGIC if data.startswith(start)]: add(kinds[0], name); continue
        text, whole = _text(data[:MAX_TEXT])
        if len(data) > MAX_TEXT or not whole:
            if os.path.splitext(name.casefold())[1] in MEDIA: add("unread", name, "그림이나 글꼴 같은 파일"); continue
            add("broken_text", name, "너무 커서 앞부분만 검사함" if len(data) > MAX_TEXT else "글자가 깨져 있음")  # an AI reads the rest of it all the same
        for rule, detail, line in _read(name, text):
            if rule == "hook" and refused and refused[0] == "hook": found.pop((rule, note(*refused)["id"]), None)  # the same file, now with what it sets
            add(rule, name, detail, line)
    items, counted = [], {}
    for item in sorted(found.values(), key=lambda item: (not item["refused"], item["rule"], item["path"])):
        counted[item["rule"]] = counted.get(item["rule"], 0) + 1
        if item["refused"] or counted[item["rule"]] <= SHOWN: items.append(item)
    return items + [note("more", rule, f"{number - SHOWN}개") for rule, number in counted.items() if rule not in REFUSED and number > SHOWN]
