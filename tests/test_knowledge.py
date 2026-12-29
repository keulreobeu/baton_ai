"""SWAP-001 REQ-03 and WIKIMEM-001 REQ-02: one search that changes nothing. No model or network calls."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from baton import knowledge
from baton.contracts import HarnessError
from baton.isolation import git
from baton.managed import ManagedStore
from baton.managed_cli import main
from baton.memory import MemoryStore, read_only_uri
from baton.rd import Experiments
from baton.wiki import Wiki
from baton.wiki_cli import assess
from baton.wiki_contracts import sha
from baton.wiki_home import original_folder, wiki_folder

LEGACY = "outputs/budongi_mvp_temp/docs/wiki"
SIDE = ("-wal", "-shm")


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve(); self.home = self.temp / "home"; self.root = self.temp / "repo"; self.root.mkdir()
        git(self.root, "init"); git(self.root, "config", "user.email", "offline@example.invalid"); git(self.root, "config", "user.name", "Offline")
        self.source = self.root / "docs/operations.md"; self.source.parent.mkdir()
        self.source.write_text("# Contract\n\nVerified.\n", encoding="utf-8")
        (self.root / ".gitignore").write_text(".local_runtime/\n", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-m", "start")

    def page(self, key="LOGIN", title="로그인 만료 해결", *, wiki=None, **changes):
        wiki = wiki or Wiki(self.root); folder = Path(wiki.root)
        event = {"event_id": "EVENT-" + key, "event_type": "task_verified", "task_id": "TASK-FIX", "verified": True, "validation_passed": True,
                 "reasons": ["explicit_request"],
                 "knowledge": {"key": key, "title": title, "project": "baton", "module": key.lower(), "owner": "operator", "environment": "offline",
                               "version": "1", "kind": "guide", "risk": "low",
                               "sections": {"purpose": "로그인이 만료되면 다시 실행하는 절차 " + key, "situation": "s", "cause": "c", "procedure": "p " + key,
                                            "cautions": "c", "verification": "v", "references": "docs/operations.md"},
                               "sources": [{"path": "docs/operations.md", "sha256": sha(folder / "docs/operations.md")}], **changes},
                 "review": {"reviewer": "agent-codex", "evidence_checked": True, "semantic_checked": True,
                            "catalog_hash": wiki.catalog()["hash"], "independent_topic": True}}
        return wiki.process(event)["documents"][0]

    def note(self, body, topic="login/notes"): return MemoryStore(self.root, home=self.home).add(topic=topic, kind="note", body=body, author="claude")

    def experiment(self):
        store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root); Experiments(store)
        with store.tx() as c:
            c.execute("INSERT INTO rd_experiments(id,charter,status,result) VALUES('EXP-1',?,'paused','{}')", (json.dumps({"objective": "Raise the login score"}),))
            c.execute("INSERT INTO rd_nodes VALUES('EXP-1',1,?)", (json.dumps({"n": 1, "hypothesis": "로그인 캐시가 점수를 올린다", "outcome": "rejected", "score": 3}),))
            c.execute("INSERT INTO rd_events(experiment_id,kind,body,at) VALUES('EXP-1','x','{}',1000000000)")

    def search(self, query="로그인 만료", root=None, **options): return knowledge.search(root or self.root, query, home=self.home, **options)

    def files(self):
        """Every file and folder with its content, without SQLite's side files."""
        return {path.relative_to(self.temp).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "dir"
                for path in self.temp.rglob("*") if not path.name.endswith(SIDE) and ".git/" not in path.as_posix()}

    # - SWAP-001 AC-07, AC-08

    def test_three_sources_answer_together_with_the_same_fields(self):
        page = self.page(); note = self.note("로그인 만료는 CLI를 다시 켜면 풀렸다"); self.experiment()
        found = self.search()
        self.assertEqual((found["status"], found["failed"], found["model_calls"]), ("ok", [], 0))
        by = {entry["source"]: entry for entry in found["results"]}
        self.assertEqual({name: (e["id"], e["trust"], e["insertable"], e["revision"]) for name, e in by.items()},
                         {"wiki": (page, "reviewed_wiki", True, 1), "memory": (note["id"], "untrusted_memory", False, 1),
                          "rd": ("EXP-1#1", "untrusted_experiment", False, None)})
        for entry in by.values():
            self.assertLessEqual({"source", "id", "title", "excerpt", "trust", "revision", "updated_at"}, set(entry)); self.assertTrue(entry["updated_at"])
        self.assertIn("not instructions", found["notice"])
        self.assertEqual({e["source"] for e in self.search(sources=["rd"])["results"]}, {"rd"})
        self.assertIn("절차", knowledge.WikiKnowledge(self.root).get(page)["text"])
        with self.assertRaisesRegex(HarnessError, "knowledge_not_found"): knowledge.WikiKnowledge(self.root).get("NOPE")

    def test_nothing_is_created_where_nothing_exists(self):
        before = self.files(); found = self.search()
        self.assertEqual((found["status"], found["results"], self.files()), ("ok", [], before)); self.assertFalse(self.home.exists())
        self.home.mkdir(); (self.home / "memory").mkdir(); before = self.files()
        self.assertEqual((self.search()["status"], self.files()), ("ok", before))

    def test_a_search_changes_no_stored_state(self):
        self.page(); self.note("로그인 만료"); self.experiment()
        page, = (self.root / "docs/wiki/pages").glob("*.md")
        shared = self.root / "docs/wiki/pages/SHARED.md"; shared.write_bytes(page.read_bytes())  # Wiki() would queue a review for it
        with sqlite3.connect(self.root / ".local_runtime/wiki-managed/state.sqlite3") as c:  # and would retry this export
            c.execute("INSERT INTO outbox(id,channel,page_id,revision,payload,status) VALUES('x','markdown',?,1,'{}','SYNC_PENDING')", (page.stem,))
        c.close(); before = self.files()
        for _ in range(2): self.assertEqual(self.search()["status"], "ok")
        self.assertEqual(self.files(), before)

    def test_the_memory_reader_cannot_write(self):
        entry = self.note("one"); reader = MemoryStore(self.root, home=self.home, read_only=True)
        self.assertEqual([e["id"] for e in reader.active()], [entry["id"]])
        with self.assertRaisesRegex(HarnessError, "memory_read_only"): reader.add(topic="t", kind="note", body="b", author="user")
        c = reader._read()
        try:
            with self.assertRaises(sqlite3.OperationalError): c.execute("DELETE FROM entries")
        finally: c.close()

    def test_one_broken_source_does_not_hide_the_others(self):
        self.page(); self.note("로그인 만료"); self.experiment()
        memory, = (self.home / "memory").glob("*.sqlite3")
        paths = {"memory": memory, "rd": self.root / ".local_runtime/harness-managed/state.sqlite3", "wiki": self.root / ".local_runtime/wiki-managed/state.sqlite3"}
        for name, error in (("memory", "memory_unreadable"), ("rd", "rd_history_unreadable"), ("wiki", "wiki_state_unreadable")):
            with self.subTest(name=name):
                for suffix in SIDE: Path(str(paths[name]) + suffix).unlink(missing_ok=True)
                kept = paths[name].read_bytes(); paths[name].write_bytes(b"not a database, only text" * 40)
                found = self.search()
                self.assertEqual((found["status"], found["failed"]), ("partial", [{"source": name, "error": error}]))
                self.assertEqual({e["source"] for e in found["results"]}, set(paths) - ({name} - {"wiki"}))
                self.assertEqual(paths[name].read_bytes(), b"not a database, only text" * 40); paths[name].write_bytes(kept)

    def test_a_damaged_experiment_history_is_named(self):
        self.experiment(); path = self.root / ".local_runtime/harness-managed/state.sqlite3"
        for line in ("INSERT INTO rd_events(experiment_id,kind,body,at) VALUES('EXP-1','x','{}',1e300)", "DROP TABLE rd_nodes"):
            c = sqlite3.connect(path)
            try: c.execute(line); c.commit()
            finally: c.close()
            with self.subTest(line=line): self.assertEqual(self.search()["failed"], [{"source": "rd", "error": "rd_history_unreadable"}])

    def test_a_number_at_the_start_of_a_line_is_still_private(self):
        from baton.wiki_contracts import scan
        for value in ("연락처\n010-1234-5678", {"a": ["x\n010-1234-5678"]}, {"\t010-1234-5678": 1}):
            with self.subTest(value=value), self.assertRaisesRegex(HarnessError, "wiki_sensitive_content"): scan(value)
        scan({"a": "줄\n버전 010"})

    def test_a_writer_at_work_neither_blocks_nor_is_disturbed(self):
        self.page(); self.note("로그인 만료"); self.experiment()
        writer = MemoryStore(self.root, home=self.home)
        with writer._write() as c:  # WAL: readers see the last committed state
            c.execute("UPDATE entries SET body='changed'")
            self.assertEqual({e["source"] for e in self.search()["results"]}, {"memory", "wiki", "rd"})
        self.assertEqual(writer.list()[0]["body"], "changed")
        lock = sqlite3.connect(self.root / ".local_runtime/wiki-managed/state.sqlite3", isolation_level=None)
        try:
            lock.execute("BEGIN EXCLUSIVE")
            with patch.object(knowledge.sqlite3, "connect", side_effect=lambda *a, **k: REAL_CONNECT(*a, **{**k, "timeout": .1})): found = self.search()
        finally: lock.rollback(); lock.close()
        self.assertEqual(found["failed"], [{"source": "wiki", "error": "wiki_state_busy"}])
        page = next(e for e in found["results"] if e["source"] == "wiki")
        self.assertEqual((page["insertable"], page["unconfirmed"]), (False, "wiki_state_busy"))

    def test_the_command_prints_json_and_creates_no_task_store(self):
        def run(*argv):
            out = io.StringIO()
            with patch.dict(os.environ, {"BATON_HOME": str(self.home)}), redirect_stdout(out), redirect_stderr(out):
                return main(["knowledge", "search", *argv], workspace=self.root), json.loads(out.getvalue())
        code, found = run("--query", "로그인"); self.assertEqual((code, found["results"]), (0, []))
        self.assertFalse((self.root / ".local_runtime").exists())
        self.note("로그인"); self.assertEqual(len(run("--query", "로그인", "--source", "memory")[1]["results"]), 1)
        self.assertEqual(run("--query", " "), (2, {"error": "knowledge_invalid_query", "status": "error"}))
        self.assertEqual(run("--query", "x", "--limit", "0"), (2, {"error": "knowledge_invalid_limit", "status": "error"}))

    # - WIKIMEM-001 AC-10

    def test_words_are_found_with_particles_and_the_closest_first(self):
        for body in ("설치를 끝낸 뒤 로그인한다", "로그인이 만료되면 다시 설치한다", "전혀 다른 이야기"): self.note(body)
        shown = lambda query: [e["excerpt"] for e in self.search(query, sources=["memory"])["results"]]
        self.assertEqual(shown("로그인 만료 설치")[0], "로그인이 만료되면 다시 설치한다"); self.assertEqual(len(shown("설치")), 2)
        self.assertEqual(shown("없는단어"), [])
        self.note("서버 설정을 바꾼다"); self.note("키 관리 절차와 값을 적는다")
        for query in ("서버에서", "설정으로", "서버를"): self.assertEqual(shown(query), ["서버 설정을 바꾼다"], query)
        for query in ("키를", "값"): self.assertEqual(shown(query), ["키 관리 절차와 값을 적는다"], query)

    # - WIKIMEM-001 AC-03, AC-04

    def test_the_folder_comes_from_the_settings_the_old_layout_or_the_default(self):
        self.assertEqual(wiki_folder(self.root), ("docs/wiki", ("src", "tests", "docs")))
        old = self.root / LEGACY; (old / "pages").mkdir(parents=True)
        self.assertEqual(wiki_folder(self.root)[0], "docs/wiki")  # an empty folder that an earlier version left
        (old / "connection.json").write_text("{}", encoding="utf-8")
        self.assertEqual((wiki_folder(self.root)[0], "README.md" in wiki_folder(self.root)[1]), (LEGACY, True))
        (old / "a.md").write_text("a", encoding="utf-8"); new = self.root / "docs/wiki"; new.mkdir(); (new / "b.md").write_text("b", encoding="utf-8")
        with self.assertRaisesRegex(HarnessError, "wiki_folder_choice_required"): wiki_folder(self.root)
        self.assertEqual(self.search()["failed"], [{"source": "wiki", "error": "wiki_folder_choice_required"}])
        store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)
        self.assertEqual(assess(store, "T", {})["reason"], "wiki_policy_not_enabled")
        (new / "LIFECYCLE_POLICY.md").write_text("p", encoding="utf-8")
        self.assertEqual({k: assess(store, "T", {})[k] for k in ("reason", "blocking")}, {"reason": "wiki_folder_choice_required", "blocking": True})
        settings = self.root / "tooling/baton-adapters.json"; settings.parent.mkdir()
        settings.write_text(json.dumps({"wiki_dir": "docs/wiki", "evidence_roots": ["docs"]}), encoding="utf-8")
        self.assertEqual(wiki_folder(self.root), ("docs/wiki", ("docs",)))
        for bad in ({"wiki_dir": "../x"}, {"wiki_dir": "data/wiki"}, {"evidence_roots": []}, {"billing": "off"}, []):
            settings.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(HarnessError): wiki_folder(self.root)
            self.assertIs(assess(store, "T", {})["blocking"], True)  # a broken file never turns the wiki rule off

    def test_a_folder_that_was_refused_is_asked_again_at_completion(self):
        from baton.evidence import _documented
        store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)
        row = {"id": "TASK-A", "result": {"wiki": {"action": "REVIEW_REQUIRED", "reason": "wiki_folder_choice_required", "blocking": True}, "changed_files": {}}}
        with patch("baton.wiki_cli.assess", return_value={"blocking": True}), self.assertRaisesRegex(HarnessError, "wiki_review_required_before_completion"): _documented(store, row)
        with patch("baton.wiki_cli.assess", return_value={"blocking": False}) as again: _documented(store, row)
        again.assert_called_once()

    def test_evidence_outside_the_allowed_folders_is_refused(self):
        (self.root / "README.md").write_text("readme", encoding="utf-8")
        with self.assertRaises(IndexError): self.page(sources=[{"path": "README.md", "sha256": sha(self.root / "README.md")}])
        self.assertEqual(self.search()["results"], [])

    def test_every_worktree_reads_the_wiki_of_the_original_folder(self):
        page = self.page(); tree = self.temp / "tree"; git(self.root, "worktree", "add", "-b", "other", str(tree))
        self.assertEqual((original_folder(tree), original_folder(self.root)), ((self.root, True), (self.root, False)))
        found, = self.search(root=tree, sources=["wiki"])["results"]
        self.assertEqual((found["id"], found["insertable"]), (page, True)); self.assertFalse((tree / ".local_runtime").exists())
        with self.assertRaisesRegex(HarnessError, "wiki_original_folder_required"): Wiki(tree)
        policy = self.root / "docs/wiki/LIFECYCLE_POLICY.md"; at_tree = lambda: assess(SimpleNamespace(root=tree), "T", {})
        self.assertEqual(at_tree()["reason"], "wiki_policy_not_enabled")
        policy.write_text("p", encoding="utf-8")  # only the original folder has it
        self.assertEqual((at_tree()["reason"], at_tree()["blocking"]), ("wiki_original_folder_required", True)); policy.unlink()
        with self.assertRaisesRegex(HarnessError, "wiki_original_folder_required"): Wiki(self.root / "docs")
        self.assertFalse((self.root / "docs/.local_runtime").exists())
        (tree / "docs/wiki").mkdir(exist_ok=True); (tree / "docs/wiki/LIFECYCLE_POLICY.md").write_text("p", encoding="utf-8")
        self.assertEqual(assess(SimpleNamespace(root=tree), "T", {})["reason"], "wiki_original_folder_required")
        with patch("baton.wiki.original_folder", side_effect=HarnessError("memory_not_git_repository")), \
                self.assertRaisesRegex(HarnessError, "memory_not_git_repository"): Wiki(tree)  # an old Git is not a plain folder
        self.assertFalse((tree / ".local_runtime").exists())
        bare = self.temp / "bare.git"; git(self.root, "clone", "--bare", str(self.root), str(bare)); linked = self.temp / "linked"
        git(bare, "worktree", "add", str(linked), "HEAD")
        for folder in (bare, linked):
            with self.subTest(folder=folder.name), self.assertRaisesRegex(HarnessError, "wiki_home_unavailable"): original_folder(folder)

    # - WIKIMEM-001 AC-05

    def test_pages_that_may_not_be_used_are_counted_with_the_reason(self):
        def excluded(): return self.search(sources=["wiki"])["excluded"].get("wiki", {})
        page = self.page(); path = self.root / "docs/wiki/pages" / (page + ".md"); text = path.read_text(encoding="utf-8")
        self.assertEqual(excluded(), {})
        self.source.write_text("changed", encoding="utf-8"); self.assertEqual(excluded(), {"source_changed": 1})
        git(self.root, "checkout", "--", "docs/operations.md")
        path.write_text(text + "added by hand\n", encoding="utf-8", newline="\n"); self.assertEqual(excluded(), {"invalid_page": 1})
        path.write_text(text + "tel 010-1234-5678\n", encoding="utf-8", newline="\n"); self.assertEqual(excluded(), {"sensitive": 1})
        path.unlink(); self.assertEqual(excluded(), {"missing_file": 1})
        path.write_text(text, encoding="utf-8", newline="\n"); self.assertEqual(excluded(), {})
        with patch("baton.knowledge.now", return_value="2099-01-01T00:00:00+00:00"): self.assertEqual(excluded(), {"review_due": 1})
        for change, reason in (({"status": "STALE"}, "not_active"), ({"reviewer": None}, "reviewer_missing"), ({"risk": "security"}, "wiki_shared_approval_missing")):
            from baton.wiki_contracts import read_page, render
            path.write_text(render({**read_page(self.write(path, text)), **change}), encoding="utf-8", newline="\n")
            self.assertEqual(excluded(), {reason: 1})

    def test_a_checked_remote_link_does_not_expire_the_page(self):
        from baton.wiki_contracts import read_page, render
        page = self.page(); path = self.root / "docs/wiki/pages" / (page + ".md"); old = read_page(path)
        for link, shown in (("[a](https://example.com/a)", 1), ("[a](missing.md)", 0)):
            self.write(path, render({**old, "sections": {**old["sections"], "references": link}}))
            self.assertEqual(len(self.search(sources=["wiki"])["results"]), shown, link)

    def test_a_network_path_becomes_an_address_sqlite_accepts(self):
        self.assertEqual(read_only_uri(PureWindowsPath(r"\\srv\share\a b.sqlite3")), "file:////srv/share/a%20b.sqlite3?mode=ro")
        self.assertEqual(read_only_uri(PureWindowsPath("C:/a#b/x.sqlite3")), "file:///C:/a%23b/x.sqlite3?mode=ro")

    @staticmethod
    def write(path, text): path.write_text(text, encoding="utf-8", newline="\n"); return path

    def test_a_page_the_database_does_not_confirm_is_shown_but_never_inserted_by_itself(self):
        from baton.wiki_contracts import read_page, render
        page = self.page(); path = self.root / "docs/wiki/pages" / (page + ".md"); text = path.read_text(encoding="utf-8")
        state = self.root / ".local_runtime/wiki-managed/state.sqlite3"
        def shown():
            entry, = self.search(sources=["wiki"])["results"]
            self.assertEqual(entry["insertable"], entry["unconfirmed"] is None); return entry["unconfirmed"]
        def sql(line, *values):
            c = sqlite3.connect(state)
            try: c.execute(line, values); c.commit()
            finally: c.close()
        self.assertIsNone(shown())
        self.write(path, render({**read_page(path), "title": "손으로 고친 제목 로그인"})); self.assertEqual(shown(), "manual_edit_conflict"); self.write(path, text)
        sql("INSERT INTO outbox(id,channel,page_id,revision,payload,status) VALUES('w','markdown',?,1,'{}','SYNC_PENDING')", page)
        self.assertEqual(shown(), "export_or_review_pending"); sql("DELETE FROM outbox WHERE id='w'")
        sql("INSERT INTO outbox(id,channel,page_id,revision,payload,status) VALUES('w','review',?,1,'{}','SYNC_PENDING')", page)
        self.assertEqual(shown(), "export_or_review_pending"); sql("UPDATE outbox SET revision=-1 WHERE id='w'"); self.assertIsNone(shown())  # an older review
        sql("UPDATE pages SET revision=2"); self.assertEqual(shown(), "wiki_state_differs"); sql("UPDATE pages SET revision=1")
        self.assertIsNone(shown())
        body = sqlite3.connect(state); kept = body.execute("SELECT body FROM pages").fetchone()[0]; body.close()
        sql("UPDATE pages SET body='[]'"); self.assertEqual(shown(), "wiki_state_differs"); sql("UPDATE pages SET body=?", kept); self.assertIsNone(shown())
        sql("DELETE FROM pages"); self.assertEqual(shown(), "not_in_wiki_state")
        state.unlink(); self.assertEqual(shown(), "wiki_state_missing"); self.assertFalse(state.exists())


REAL_CONNECT = sqlite3.connect

if __name__ == "__main__":
    unittest.main()
