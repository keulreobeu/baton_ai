"""From notes or documents to a wiki page (WIKIMEM-001 AC-08, AC-09, AC-12).

A draft is Markdown outside the wiki folder. Showing it gives a token for exactly that text, its evidence and the
present wiki; only an answer with that token publishes, through the wiki's own evidence, review and approval rules.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sqlite3

from .contracts import HarnessError, canonical_path, digest, identifier, overlaps, person, spelled_path
from .isolation import git
from .memory import MemoryStore
from .wiki import Wiki
from .wiki_contracts import HEADINGS, SECTIONS, knowledge_errors, now, page_link_errors, read_page, scan, source_hash, source_path
from .wiki_home import DRAFTS, original_folder, wiki_folder

MAX_DRAFT = 100_000
FIELDS = ("key", "title", "project", "module", "environment", "version", "kind", "risk")
EXTRA = ("충돌", "열린 질문")
NOTHING = "없음"
FORMAT = """# <title>

```json
{"key": "<SHORT-ID>", "project": "%s", "module": "<area>", "environment": "all", "version": "1", "kind": "guide", "risk": "low", "sources": ["<repository file that proves it>"]}
```
""" + "".join(f"\n## {heading}\n\n<text>\n" for heading in (*HEADINGS, *EXTRA))


def read_draft(path):
    """(knowledge without its owner and hashes, source names, conflicts, open questions) of one draft."""
    try:
        if path.is_symlink() or path.stat().st_size > MAX_DRAFT: raise ValueError
        text = path.read_text(encoding="utf-8-sig")
        title, rest = re.fullmatch(r"\s*# ([^\n]+)\n\s*```json\n(.*)", text, re.S).groups()
        raw, rest = rest.split("\n```\n", 1)
        from .auto_review import _unique
        meta = json.loads(raw, object_pairs_hook=_unique)
        parts = re.split(r"^## (.+?)[ \t]*$", rest, flags=re.M)
        found = dict(zip(parts[1::2], (part.strip() for part in parts[2::2])))
        if parts[0].strip() or parts[1::2] != [*HEADINGS, *EXTRA] or set(meta) != {*FIELDS, "sources"} - {"title"} or not all(found.values()): raise ValueError
        sources = meta.pop("sources")
        if not isinstance(sources, list) or not 1 <= len(sources) <= 20 or len(set(sources)) != len(sources) or any(not isinstance(name, str) for name in sources): raise ValueError
    except OSError: raise HarnessError("wiki_draft_unavailable") from None
    except (AttributeError, ValueError, TypeError, RecursionError): raise HarnessError("wiki_draft_invalid") from None
    scan(text)
    sections = {key: found[heading] for key, heading in zip(SECTIONS, HEADINGS)}
    conflicts, questions = (None if found[name].rstrip(".") == NOTHING else found[name] for name in EXTRA)
    if questions: sections["cause"] += "\n\n열린 질문:\n\n" + questions
    return {**meta, "title": title.strip(), "sections": sections}, sources, conflicts, questions


def cleanup_task(root, topic, task_id, providers, *, assurance=None, path=None, home=None):
    """(Task body, notes left out): an ordinary Task that turns every note of one topic into a draft."""
    from .knowledge_use import topic_notes
    identifier(task_id)
    folder = original_folder(root)[0]
    path = spelled_path(Path(root), path or f"{DRAFTS}/{task_id}.md")
    if not canonical_path(Path(root), path).endswith(".md") or overlaps(path, wiki_folder(folder)[0]): raise HarnessError("wiki_draft_path_not_allowed")
    # An older file there would later be shown in place of what this Task wrote.
    if (folder / path).exists(): raise HarnessError("wiki_draft_exists")
    pins, left = topic_notes(root, topic, home=home)
    objective = (f"Write one wiki draft in Korean to {path} from the shared notes about '{topic}' at the end of the context.\n"
                 "The notes are unverified and may contradict each other. Check each statement against the repository's files. "
                 "Keep what a file proves, name the note id and the file for it under '관련 원본', and list only existing repository files in sources. "
                 f"Put contradictions between notes under '충돌' with both versions and their ids, without choosing one, and what no file proves under '열린 질문'. "
                 f"Write '{NOTHING}' where one of these two has nothing. Write no secrets or personal data. Use exactly this form, every heading once and in this order:\n\n"
                 + FORMAT % re.sub(r"[^\w.-]", "-", folder.name))
    body = {"task_id": task_id, "objective": objective, "acceptance_criteria": ["The draft follows the given form and states the source of every fact"],
            "scope": {"allowed_paths": [path], "forbidden_paths": []},
            "validation": [{"argv": ["git", "diff", "--check"], "acs": ["The draft follows the given form and states the source of every fact"]}],
            "execution": {"providers": [{"provider": name} for name in providers], "knowledge": {"topic": topic, "memory": pins},
                          **({"assurance": assurance} if assurance else {})}}
    return body, left


def _draft_file(root, row, name):
    """The draft in the original folder, where a person may have edited it, or else in the Task's own workspace."""
    if name is None and row is None: raise HarnessError("wiki_draft_required")
    own = canonical_path(root, row["task"]["scope"]["allowed_paths"][0]) if row else None
    name = canonical_path(root, name) if name is not None else own
    if own is not None and name != own: raise HarnessError("wiki_draft_not_of_task")  # its notes went into that draft, not this one
    if not name.endswith(".md") or overlaps(name, wiki_folder(root)[0]): raise HarnessError("wiki_draft_path_not_allowed")
    places = [root / name, *([Path(row["worktree"]) / name] if row and row["worktree"] else [])]
    return name, next((path for path in places if path.is_file()), places[0])


def _notes(row):
    return row["task"]["execution"]["knowledge"]["memory"] if row else []


def _published(store, task):
    """The recorded publication of this Task's draft, if any."""
    return next((event["body"] for event in reversed(store.events(task)) if event["kind"] == "wiki_promotion"), None)


def _approved_before(wiki, pages, knowledge, approval):
    """The page this very approval already published, unchanged since: what a stop left to do needs no second one."""
    for entry in pages:
        try: page = read_page(wiki.published / f"{entry['id']}.md")
        except (HarnessError, OSError, KeyError, ValueError, TypeError): continue
        if page.get("approval_ref") == approval and page["revision"] == entry["revision"] and all(page.get(key) == value for key, value in knowledge.items()): return entry["id"]
    return None


def _keep_line_endings(wiki):
    """Pages carry the hash of their exact text, so Git must not change their line endings on Windows."""
    path = wiki.published / ".gitattributes"
    if path.is_symlink(): raise HarnessError("wiki_path_escape")
    probe = f"{wiki.folder}/pages/WIKI-X.md"
    if path.exists() and git(wiki.root, "check-attr", "eol", "--", probe).strip().endswith(": eol: lf"): return
    before = path.read_bytes() if path.exists() else b""
    path.write_bytes(before + (b"\n" if before and not before.endswith(b"\n") else b"") + b"*.md text eol=lf\n")


def _archive(root, pins, page_id, home):
    """Put away the notes a page now holds, only at the revision that was used. What cannot be is named, and stays."""
    outcome = {"archived": [], "kept": []}
    if not pins: return outcome
    reason = "wiki:" + page_id
    try: memory = MemoryStore(root, home=home)
    except (HarnessError, OSError, sqlite3.Error) as exc:
        error = str(exc) if isinstance(exc, HarnessError) else "memory_unavailable"
        return {**outcome, "kept": [{"id": pin["id"], "reason": error} for pin in pins]}
    for pin in pins:
        try:
            note = memory.show(pin["id"])
            if note["status"] != "active":
                if note["archive_reason"] == reason: outcome["archived"].append(pin["id"])
                else: outcome["kept"].append({"id": pin["id"], "reason": "archived_elsewhere"})
                continue
            memory.archive(pin["id"], expected_revision=pin["revision"], reason=reason, author="user"); outcome["archived"].append(pin["id"])
        except HarnessError as exc: outcome["kept"].append({"id": pin["id"], "reason": str(exc)})
        except (OSError, sqlite3.Error): outcome["kept"].append({"id": pin["id"], "reason": "memory_unavailable"})
    return outcome


def promote(store, *, task=None, draft=None, token=None, by=None, independent=False, home=None):
    """Show a draft with its token, or publish the one that was shown. `by` is the person who read and approves it."""
    root = Path(store.root).resolve()
    row = store.get(task) if task else None
    if row:
        if not row["task"]["execution"].get("knowledge", {}).get("topic"): raise HarnessError("wiki_cleanup_task_required")
        if row["state"] != "COMPLETED": raise HarnessError("wiki_cleanup_task_not_completed")
    if (token is None) != (by is None): raise HarnessError("wiki_promotion_requires_token_and_by")
    if by is not None: by = person(by)
    wiki = Wiki(root)  # refuses any folder but the original one
    name, path = _draft_file(root, row, draft)
    knowledge, sources, conflicts, questions = read_draft(path)
    content = digest([knowledge, sources, conflicts])
    done = _published(store, task) if row else None
    usable = lambda page, revision=None: any(entry["id"] == page and revision in (None, entry["revision"]) for entry in wiki.search()["documents"])
    if done and done["content"] == content and (done["kept"] or token is None) and usable(done["document_id"], done["revision"]):
        # Published before: only what is left of the notes is still to do, which needs no second approval.
        if done["kept"]:
            outcome = _archive(root, _notes(row), done["document_id"], home)
            if outcome != {key: done[key] for key in outcome}: _record(store, task, {**done, **outcome})
            done = {**done, **outcome}
        return {"status": "PUBLISHED", **done, "blocking": False}
    knowledge["owner"] = by or ""
    problems = ["conflicts_unresolved"] if conflicts else []
    for source in sources:
        if any(overlaps(canonical_path(root, source), folder) for folder in (wiki.folder, DRAFTS, name)): problems.append("wiki_cannot_prove_itself:" + source); continue
        try: source_path(root, source, wiki.roots)
        except HarnessError as exc: problems.append(str(exc) + ":" + source)
    if not problems:
        knowledge["sources"] = [{"path": source, "sha256": source_hash(root / source)} for source in sources]
        problems += knowledge_errors(root, {**knowledge, "owner": "x"}, now(), wiki.roots) + page_link_errors(root, wiki.published, knowledge)
    catalog = wiki.catalog()
    same = [page for page in catalog["documents"] if all(page[key] == knowledge[key] for key in ("key", "environment", "version"))]
    expected = digest([content, knowledge.get("sources"), catalog["hash"], task])[:16]
    if token is None:
        return {"status": "BLOCKED" if problems else "READY", "draft": name, "read_from": path.as_posix(), **{key: knowledge[key] for key in FIELDS}, "sections": knowledge["sections"], "sources": sources, "conflicts": conflicts, "open_questions": questions,
                "problems": sorted(set(problems)), "replaces": [{"id": page["id"], "revision": page["revision"], "owner": page["owner"]} for page in same],
                "notes": _notes(row), "token": None if problems else expected, "blocking": bool(problems)}
    approval = "promotion:" + token
    page = None if problems else _approved_before(wiki, same, knowledge, approval)
    if page is None: page = _publish(wiki, task, knowledge, content, catalog, same, problems, expected, token, by, independent)
    if isinstance(page, dict): return page
    if not usable(page): return {"status": "NOT_PUBLISHED", "reason": "page_not_usable", "documents": [page], "blocking": True}
    published = {"content": content, "document_id": page, "revision": next(entry["revision"] for entry in wiki.catalog()["documents"] if entry["id"] == page),
                 "file": f"{wiki.folder}/pages/{page}.md", "by": by, "approval_ref": approval, **_archive(root, _notes(row), page, home)}
    if row: _record(store, task, published)
    return {"status": "PUBLISHED", **published, "blocking": False}


def _publish(wiki, task, knowledge, content, catalog, same, problems, expected, token, by, independent):
    """The id of the page, or the answer that says why there is none."""
    if token != expected: raise HarnessError("state_changed_since_shown")
    if problems: raise HarnessError("wiki_draft_has_problems")
    if any(page["owner"] != by for page in same): raise HarnessError("wiki_owner_approval_required")
    _keep_line_endings(wiki)
    event = {"event_id": "PROMOTE-" + digest([content, token, by, independent])[:32].upper(), "event_type": "explicit_request", "task_id": task, "verified": True,
             "validation_passed": True, "reasons": ["explicit_request"], "knowledge": knowledge,
             "review": {"reviewer": by, "evidence_checked": True, "semantic_checked": True, "catalog_hash": catalog["hash"], "independent_topic": independent,
                        "publication_approved": True, "publication_approved_by": by, "approval_ref": "promotion:" + token},
             **({"expected_revision": same[0]["revision"]} if len(same) == 1 else {})}
    result = wiki.process(event)
    # A connector's pending copy elsewhere is not this publication; the local page and its Markdown are.
    if result["action"] in {"CREATE", "UPDATE", "LINK_EXISTING"}: return result["documents"][0]
    return {"status": "NOT_PUBLISHED", "reason": result["reason"], "documents": result["documents"], "blocking": True}


def _record(store, task, body):
    with store.tx() as c: store.event(c, task, "wiki_promotion", body)
