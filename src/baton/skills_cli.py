"""`baton skills`: look at the skills an AI can load, fetch one without running it, and approve it by hand."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import sys

from .contracts import HarnessError
from .skill_rules import plain


def parser(sub):
    p = sub.add_parser("skills", help="Show, fetch and approve the skills that an AI may load here")
    commands = p.add_subparsers(dest="skills_command")
    s = commands.add_parser("list", help="Show every skill of this project and this user, and whether it is approved (default).")
    s.add_argument("--folder", action="append", default=[], help="Also look in this folder, for example the workspace of a Task.")
    s = commands.add_parser("fetch", help="Put a skill in the waiting folder and check it; nothing in it runs.")
    s.add_argument("source", nargs="?", help="OWNER/REPOSITORY on GitHub"); s.add_argument("--folder", help="A folder on this computer instead of GitHub.")
    s.add_argument("--path", help="Folder of the skill in the repository"); s.add_argument("--commit", help="Full commit id; without it the newest one is taken and kept.")
    s = commands.add_parser("approve", help="Read what was found, answer in this window, and install the skill.")
    s.add_argument("id"); s.add_argument("--host", action="append", choices=("claude", "codex", "antigravity"), required=True); s.add_argument("--by", required=True)
    s = commands.add_parser("register", help="Approve skills that are already installed, after a question for each kind of finding.")
    s.add_argument("--by", required=True); s.add_argument("--name", action="append", help="Only this skill; repeat for several."); s.add_argument("--folder", action="append", default=[])
    commands.add_parser("update", help="After an update of BATON, replace its own untouched baton-flow skill here with the new one.")
    s = commands.add_parser("discard", help="Throw a waiting skill away."); s.add_argument("id")
    s = commands.add_parser("revoke", help="Take an approval back; the files stay, but no AI starts with them."); s.add_argument("id")


def _ask(question):
    """A person's own answer. An AI that runs commands normally has no window to answer in."""
    if not sys.stdin.isatty() or not sys.stderr.isatty(): raise HarnessError("skill_answer_needs_window")
    print(question, end=" ", file=sys.stderr, flush=True)
    return sys.stdin.readline().strip()


def _yes(findings, ask, each=False):
    """Ask for every refused finding, or once for each kind with everything it names."""
    kinds = defaultdict(list)
    for name, item in findings:
        if item["refused"]: kinds[item["id"] if each else item["rule"]].append((item["rule"], f"  {plain(name)}: {item['path']} {item['detail']}"))
    for group in kinds.values():
        print("\n".join(["", f"[{group[0][0]}] {len(group)}개", *(line for _, line in group)]), file=sys.stderr)
        if ask("예외로 승인할까요? (예/아니요)" if each else "이 항목을 모두 예외로 승인할까요? (예/아니요)") not in {"예", "yes", "y"}: raise HarnessError("skill_exceptions_required")


def _told(findings):
    """The findings that need no exception; `_yes` shows the others."""
    return [f"  [{item['rule']}] {item['path']}:{item['line'] or ''} {item['detail']}" for item in findings if not item["refused"]]


def run(args, root, ask=_ask):
    from . import skills
    command = args.skills_command or "list"
    if command == "list":
        rows = skills.listing(root, *map(Path, getattr(args, "folder", [])))
        return {"skills": rows, "waiting": skills.waiting(root), "not_approved": sum(row["state"] not in {"approved", "baton"} for row in rows)}
    if command == "fetch": return skills.fetch(root, args.source, folder=args.folder, path=args.path, commit=args.commit)
    if command == "update": return skills.update_own(root)
    if command == "discard": return skills.discard(args.id)
    if command == "revoke": return skills.revoke(args.id)
    if command == "approve":
        shown = next((row for row in skills.waiting(root) if row["id"] == args.id), None)
        if shown is None: raise HarnessError("skill_unknown")
        if shown["token"] is None: raise HarnessError("skill_changed_since_shown")
        print("\n".join([f"{shown['name']} ({shown['source']} {shown['version'] or ''})", *("  " + plain(name, 300) for name in shown["files"]),
                         *_told(shown["findings"])]), file=sys.stderr)
        _yes([(shown["name"], item) for item in shown["findings"]], ask, each=True)
        if ask(f"설치하려면 스킬 이름 {shown['name']}을(를) 그대로 적어 주세요:") != shown["name"]: raise HarnessError("skill_not_confirmed")
        return skills.approve(args.id, shown["token"], args.host, args.by, [item["id"] for item in shown["findings"] if item["refused"]])
    folders = [root, *map(Path, args.folder)]
    rows = [row for row in skills.listing(*folders) if row["state"] in {"unknown", "changed"} and (not args.name or row["name"] in args.name)]
    if not rows: raise HarnessError("skill_choice_required")
    print("\n".join(f"{plain(row['name'])}: {plain(', '.join(row['places']), 2000)}" + "".join("\n" + line for line in _told(row["findings"])) for row in rows), file=sys.stderr)
    _yes([(row["name"], item) for row in rows for item in row["findings"]], ask)
    if ask(f"스킬 {len(rows)}개를 지금 내용 그대로 승인하려면 {len(rows)}을(를) 적어 주세요:") != str(len(rows)): raise HarnessError("skill_not_confirmed")
    return skills.register(folders, [{"id": row["id"], "token": row["token"], "exceptions": [item["id"] for item in row["findings"] if item["refused"]]} for row in rows], args.by)
