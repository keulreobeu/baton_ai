"""LOST-TESTS-001: tells a person which tests, or checks inside them, a change took away.

It reads the files and runs none of them. It only warns: nothing here refuses an approval, since removing
a test can be right. Python is read by its own parser, other languages by patterns.
"""
from __future__ import annotations

import ast
from collections import namedtuple
from functools import lru_cache
from pathlib import Path, PurePosixPath
import re
import warnings

from .assurance import touched
from .contracts import HarnessError
from .isolation import git, interpreter_cache

MESSAGE = "테스트나 그 안의 검사가 줄었습니다. 지운 것이 맞는지 확인한 뒤 답하세요."
UNKNOWN = "테스트가 줄었는지 확인하지 못했습니다. 바뀐 테스트 파일을 직접 확인하세요."
MAX_FILES, MAX_BYTES, SHOWN_NAMES, SHOWN_LINES = 200, 512 * 1024, 5, 30
OTHERS = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts", ".vue", ".svelte", ".java", ".kt", ".kts", ".groovy",
          ".scala", ".cs", ".go", ".rs", ".rb", ".php", ".swift", ".dart"}
_SCRIPTS = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts", ".vue", ".svelte"}
NOT_READ = {".c", ".cc", ".cpp", ".cxx", ".m", ".mm", ".ex", ".exs", ".lua", ".pl", ".r", ".jl", ".sh", ".ps1", ".bats", ".vb", ".fs"}  # code whose tests are not known here
Unit = namedtuple("Unit", "test checks body")  # one function, or what is outside of them under the name ""

NEAR = 20  # how many tests of the same name are looked at for one that is missing
_UNREADABLE = (HarnessError, OSError, ValueError, RecursionError, SyntaxError, MemoryError)  # of a file, or of the whole comparison
_CHECK_NAMES = {"fail", "raises", "warns", "deprecated_call", "expect"}
_VALUES = re.compile(r"assert(?:Not)?(?:\w*Equal|True|False|Is\w*|In|Greater\w*|Less\w*)")  # say nothing about constants
_OFF = {"skip", "xfail", "expectedFailure"}
# The patterns below run on text an AI wrote, so each has to take time in proportion to the text. They see it after
# `_plain`: no comments, a number in quotes for each string, and one space for each gap.
_STRINGS = r"""|"(?:\\.|[^"\\\n])*"?|`(?:\\.|[^`\\])*`?"""
_PARTS = re.compile(r"//[^\n]*|/\*(?:[^*]|\*(?!/))*(?:\*/)?|'(?:\\.|[^'\\\n])*'?" + _STRINGS, re.S)
_REGEX = r"|(?:(?<=[(,=:\[!&|?])|(?<=return))[ \t]{0,4}/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n]){0,100}\]|[^/\\\n\[]){1,200}/"
_SCRIPT_PARTS = re.compile(_PARTS.pattern + _REGEX, re.S)
_GO_PARTS = re.compile(r"//[^\n]*|/\*(?:[^*]|\*(?!/))*(?:\*/)?|'(?:\\.|[^'\\\n])*'?|\"(?:\\.|[^\"\\\n])*\"?|`[^`]*`?", re.S)
_RUST_PARTS = re.compile(r"//[^\n]*|/\*(?:[^*]|\*(?!/))*(?:\*/)?|'(?:\\.|[^'\\\n])'" + _STRINGS, re.S)  # 'a is a lifetime there
_RUBY_PARTS = re.compile(r"#[^\n]*|'(?:\\.|[^'\\\n])*'?" + _STRINGS, re.S)
_TEST = re.compile(r'''(?<![\w.$])(?P<call>x?(?:it|test))(?P<chain>(?:\.\w+){0,5})(?: ?\(? ?"(?P<title>\d+)"|(?<=\.each)\b)'''
                   r"|\b(?:func(?:tion)? (?:\([^()]{0,100}\) ?)?|def )(?P<function>[Tt]est\w*)"
                   r"|@(?:Test|ParameterizedTest|RepeatedTest)\b|\[(?:Fact|Theory|Test|TestCase|TestMethod)\b|#\[(?:\w+::){0,3}test\b")
_EACH = re.compile(r'.{0,2000}?[)"] ?\( ?"(\d+)"')
_NAME = re.compile(r'(?<![@\w.\[:])(?:"(\d+)"|(\w+)) ?\(')
_CHAIN, _CHAIN_OFF = {"only", "concurrent", "sequential", "failing", "fails", "each"}, {"skip", "todo", "fixme"}
_SWITCHED_OFF = re.compile(r"\bSkip ?=|\benabled ?= ?false|@(?:Disabled|Ignore)\b|\[Ignore\b|#\[ignore\b")
_CHECK = re.compile(r"(?:(?<![\w$.])(?:expect|verify)|(?<![\w$])(?:[Aa]ssert|refute|XCT(?:Assert|Fail|Unwrap))\w*(?:\.\w+){0,5}!?|(?<![\w$.])require\.[A-Z]\w*)"
                    r"(?:<[^<>()]{0,80}>)? ?[({](?! ?(?:true|1) ?\))|\bt\.(?:Error|Fatal|Fail)\w* ?\(|\.[Ss]hould\b|\.(?:must|wont)_\w+")
_BARE_CHECK = re.compile(r'(?<![\w$.])(?:assert|refute)\w* (?!true\b)[\w":@\[!-]')  # `assert x`, in the languages that have it
_BARE = {".java", ".kt", ".kts", ".groovy", ".scala", ".php", ".dart", ".rb", ".swift"}


def _constant(node): return not any(isinstance(part, (ast.Name, ast.Call, ast.Attribute)) for part in ast.walk(node))


def _is_check(node):
    """A check that can fail. `assert True` and `assertEqual(1, 1)` cannot."""
    if isinstance(node, ast.Assert):
        if isinstance(node.test, ast.Tuple) and node.test.elts: return False
        return not _constant(node.test) or isinstance(node.test, ast.Constant) and not node.test.value
    if not isinstance(node, ast.Call): return False
    name = getattr(node.func, "attr", None) or getattr(node.func, "id", "")
    if _VALUES.fullmatch(name) and node.args and all(map(_constant, node.args)): return False
    return name.lower().startswith("assert") or name in _CHECK_NAMES


def _checks(node): return sum(map(_is_check, ast.walk(node)))


def _off(node):
    """Whether a decorator always keeps it from counting."""
    for mark in node.decorator_list:
        given = mark.args if isinstance(mark, ast.Call) else []
        mark = mark.func if isinstance(mark, ast.Call) else mark
        name = getattr(mark, "attr", None) or getattr(mark, "id", "")
        if name in _OFF: return True
        if given and isinstance(given[0], ast.Constant) and name.lower() in {"skipif", "skipunless"} and bool(given[0].value) is (name.lower() == "skipif"): return True
    return False


def _python(text):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tree = ast.parse(text)
    units, inside = {}, 0
    def visit(node, path, runs):
        nonlocal inside
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, (*path, child.name), runs and not _off(child) and bool(child.bases or child.name.startswith("Test")))
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                checks = _checks(child); inside += checks
                # The last one of a name is the one that exists.
                units[".".join((*path, child.name))] = Unit(runs and child.name.startswith("test") and not _off(child), checks,
                                                            "\n".join(map(ast.unparse, child.body)))
            else: visit(child, path, runs)
    visit(tree, (), True)
    units[""] = Unit(False, _checks(tree) - inside, "")
    return units


def _plain(text, suffix):
    """(text as the patterns read it, the strings its numbers stand for)"""
    strings = []
    def part(match):
        found = match[0]
        if found.startswith(("//", "/*", "#")): return " "
        strings.append(found if found.lstrip().startswith("/") else found[1:-1] if len(found) > 1 and found[-1] == found[0] else found[1:])
        return f'"{len(strings) - 1}"'
    parts = {".rb": _RUBY_PARTS, ".rs": _RUST_PARTS, ".go": _GO_PARTS}.get(suffix, _SCRIPT_PARTS if suffix in _SCRIPTS else _PARTS)
    return " ".join(parts.sub(part, text).split()), strings


def _end(part, depth, opening, closing):
    """Where the brackets that are open `depth` times at the start are closed, or the whole length."""
    for match in re.finditer(f"[{opening}{closing}]", part):
        depth += 1 if match[0] == opening else -1
        if depth == 0: return match.end()
    return len(part)


def _patterns(text, suffix):
    text, strings = _plain(text, suffix)
    bare = suffix in _BARE
    checks = lambda part: len(_CHECK.findall(part)) + (len(_BARE_CHECK.findall(part)) if bare else 0)
    def chained(match): return [word for word in (match["chain"] or "").split(".") if word]
    found = [match for match in _TEST.finditer(text) if not match["call"] or set(chained(match)) <= _CHAIN | _CHAIN_OFF]
    outside, units, seen = checks(text[:found[0].start()] if found else text), {}, {}
    for at, match in enumerate(found):
        part = text[match.end():found[at + 1].start() if at + 1 < len(found) else len(text)]
        on, title, begin = True, match["function"], 0
        if match["call"]:
            on = not match["call"].startswith("x") and not set(chained(match)) & _CHAIN_OFF
            named = None if match["title"] else _EACH.match(part)
            title = strings[int(match["title"] or named[1])] if match["title"] or named else None
            begin = named.end() if named else 0
            end = begin + _end(part[begin:], 1, "(", ")") if named or "(" in match[0] else len(part)
        else:
            if not title:  # an annotation: the name follows it, maybe after other ones
                after = text[match.end():match.end() + 600]
                named = _NAME.search(after, after.find(")") + 1 if after.startswith("(") else 0)
                if named and at + 1 < len(found) and match.end() + named.start() > found[at + 1].start(): continue  # several on one function
                if named: title = strings[int(named[1])] if named[1] else named[2]; begin = min(named.end(), len(part))
                ahead = re.split(r"[{};]", text[max(0, match.start() - 300):match.start()])[-1]
                on = not _SWITCHED_OFF.search(ahead + match[0] + after[:named.start() if named else len(after)])
            opened = part.find("{", begin) if suffix != ".rb" else -1
            end = len(part) if opened < 0 else opened + _end(part[opened:], 0, "{", "}")
        if suffix == ".rb": end = part.find(" def ", begin) + 1 or len(part)
        outside += checks(part[end:])
        title = (title or "이름 없음").replace("\0", ""); seen[title] = seen.get(title, 0) + 1
        body = re.sub(r'"(\d+)"', lambda m: '"' + strings[int(m[1])] + '"', part[begin:end])
        units[title if seen[title] == 1 else f"{title}\0{seen[title]}"] = Unit(on, checks(part[begin:end]), body)
    units[""] = Unit(False, outside, "")
    return units


def read(name, data):
    """{name: Unit} of one file, a name that comes again ending in \\0 and its number, or {} for a kind that is not known. Raises one of `_UNREADABLE` when it cannot be."""
    suffix = PurePosixPath(name).suffix.lower()
    if suffix not in {".py", *OTHERS}: return {}
    if len(data) > MAX_BYTES: raise ValueError("too large")
    text = data.decode("utf-8-sig", errors="replace")  # as `git` does, so that both sides are read alike
    return _python(text) if suffix == ".py" else _patterns(text, suffix)


def _found_by_name(name):
    """Whether a Python test runner looks into the file. Other languages are not judged."""
    base = PurePosixPath(name).name.lower()
    return not base.endswith(".py") or base.startswith("test") or base.endswith("_test.py")


def compare(before, after):
    """({file: [names]} of the tests that are gone, {file: [(name, checks before, after)]}) for {file: {name: Unit}}.

    One that only moved to another file, or has a new name and the same content, is not gone. Neither is one of the
    same name with much the same content elsewhere. The same content under another name in another file is no match.
    """
    old = {(file, name): unit for file, units in before.items() for name, unit in units.items() if unit.test or unit.checks}
    now = {(file, name): unit for file, units in after.items() for name, unit in units.items()}
    title = lambda key: key[1].split("\0")[0]
    repeated = {(key[0], title(key)) for key in (*old, *now) if "\0" in key[1]}  # which one is which shows only in the content
    alone = lambda key: (key[0], title(key)) not in repeated
    pairs = {key: now[key] for key in old if key in now and alone(key)}
    last = lambda key: title(key).rsplit(".", 1)[-1]
    words = {}
    def alike(one, other):
        """The share of the words that two bodies have in common."""
        if old[one].body == now[other].body: return 1.0
        for side, key, unit in ((0, one, old[one]), (1, other, now[other])):
            if (side, key) not in words: words[side, key] = set(re.findall(r"\w+", unit.body))
        one, other = words[0, one], words[1, other]
        return len(one & other) / max(1, len(one | other))
    same_body, same_name, used = {}, {}, set()
    for key, unit in now.items():
        if key[1] and not (alone(key) and key[1] in before.get(key[0], {})):
            same_body.setdefault((key[0], unit.test, unit.body), []).append(key); same_name.setdefault((last(key), unit.test), []).append(key)
    missing = [key for key in old if key not in pairs and key[1]]
    for key in missing:
        left = same_body.get((key[0], old[key].test, old[key].body))
        if left: pairs[key] = now[left[-1]]; used.add(left.pop())
    for key in missing:
        if key in pairs: continue
        near = [other for other in same_name.get((last(key), old[key].test), [])[:NEAR] if other not in used and (_found_by_name(other[0]) or not _found_by_name(key[0]))]
        best = max(near, key=lambda other: alike(key, other), default=None)
        if best and alike(key, best) >= 0.5: pairs[key] = now[best]; used.add(best)
    gone, fewer = {}, {}
    for key, unit in old.items():
        file, name = key[0], title(key); left = pairs.get(key)
        if unit.test and not (left and left.test): gone.setdefault(file, []).append(name)
        elif (left.checks if left else 0) < unit.checks: fewer.setdefault(file, []).append((name or "함수 밖", unit.checks, left.checks if left else 0))
    return gone, fewer


def _some(names): return ", ".join(names[:SHOWN_NAMES]) + (f" 외 {len(names) - SHOWN_NAMES}개" if len(names) > SHOWN_NAMES else "")


def _names(root, base, tip):
    """{name: whether the change adds it}, spelled as Git does, for the test files of a change."""
    rows = iter(git(root, "-c", "diff.autoRefreshIndex=false", "diff", "--raw", "--numstat", "--no-renames", "--no-ext-diff", "--no-textconv", "-z", base, *([tip] if tip else [])).split("\0"))
    added, names = set(), {}
    for row in rows:  # first how each file differs, also where only its time does, then the lines of those whose content does
        if row.startswith(":"):
            name = next(rows)
            if row.endswith("A"): added.add(name)
        elif row: name = row.split("\t", 2)[2]; names[name] = name in added
    if not tip: names.update({name: True for name in git(root, "ls-files", "--others", "-z").split("\0") if name and name not in names})
    return {name: new for name, new in sorted(names.items()) if not interpreter_cache(name) and "tests" in touched(name)}


def _content(root, name, tip):
    """The bytes of a file after the change."""
    if tip: return git(root, "show", f"{tip}:{name}").encode("utf-8")
    path = Path(root) / name
    if path.is_symlink() or not path.resolve().is_relative_to(Path(root).resolve()): raise ValueError("link")
    with path.open("rb") as stream: return stream.read(MAX_BYTES + 1)


class _Again(Exception):
    """A result that a later look may change, such as a file another program held: it is not kept."""


@lru_cache(maxsize=256)
def _compared(root, base, tip, key):
    """`key` names the content of the files, so that a page that asks every few seconds reads them once."""
    names = _names(root, base, tip)
    suffix = lambda name: PurePosixPath(name).suffix.lower()
    there = set(git(root, "ls-tree", "-r", "--name-only", "-z", tip).split("\0")) if tip else {name for name in names if (Path(root) / name).is_file()}
    deleted = [name for name, new in names.items() if not new and name not in there]
    known = [name for name in names if suffix(name) in {".py", *OTHERS}]
    unread = [*known[MAX_FILES:], *(name for name, new in names.items() if suffix(name) in NOT_READ and not new and name in there)]
    before, after, again = {}, {}, False
    for name in known[:MAX_FILES]:
        try:
            first = {} if names[name] else read(name, git(root, "show", f"{base}:{name}").encode("utf-8"))
            left = read(name, _content(root, name, tip)) if name in there else {}
        except _UNREADABLE as exc: unread.append(name); again = again or isinstance(exc, (OSError, HarnessError)); continue
        before[name], after[name] = first, left
    gone, fewer = compare(before, after)
    moved = {PurePosixPath(name).name for name, new in names.items() if new}
    lines = []
    for name in names:
        if name in gone: lines.append(f"{name}: 없어지거나 꺼진 테스트 {len(gone[name])}개 ({_some(gone[name])})")
        if name in fewer: lines.append(f"{name}: 검사가 줄어든 곳 {len(fewer[name])}개 ({_some([f'{unit} {was}→{now}' for unit, was, now in fewer[name]])})")
        if (name in deleted and name not in {*gone, *fewer, *unread} and PurePosixPath(name).name not in moved
                and not any(unit.test for unit in before.get(name, {}).values())): lines.append(f"{name}: 파일이 없어짐")
    hidden = len(lines) - SHOWN_LINES
    shown = [*lines[:SHOWN_LINES], *([f"이 밖에 {hidden}건"] if hidden > 0 else []), *([f"읽지 못한 테스트 파일 {len(unread)}개: {_some(unread)}"] if unread else [])]
    result = (MESSAGE if lines else UNKNOWN, tuple(shown)) if shown else None
    if again: raise _Again(result)
    return result


def lost(root, base, key, tip=None):
    """{message, lines} for a person, or None when no test became less. `tip` compares two commits instead of the folder."""
    try: found = _compared(str(root), base, tip, key)
    except _Again as exc: found, = exc.args
    except _UNREADABLE: found = UNKNOWN, ()
    return found and {"message": found[0], "lines": list(found[1])}
