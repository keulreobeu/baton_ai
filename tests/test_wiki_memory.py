"""WIKIMEM-001: knowledge in a Task, its notes back, cleanup, promotion and the documents source. Fake programs only; no model is called."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import unittest
from unittest.mock import patch

from baton import knowledge_use, wiki_promote
from baton.contracts import HarnessError
from baton.isolation import git
from baton.knowledge import DocsKnowledge, WikiKnowledge, rank, search
from baton.managed import ManagedStore, validate
from baton.managed_cli import main
from baton.memory import MemoryStore
from baton.wiki import Wiki
from baton.wiki_contracts import sha, source_hash, source_hashes
from tests import test_adapter_contract as fixture

DRAFT = """# {title}

```json
{{"key": "{key}", "project": "repo", "module": "login", "environment": "all", "version": "1", "kind": "guide", "risk": "{risk}", "sources": {sources}}}
```

## 목적 및 적용 범위

{purpose}

## 증상 또는 사용 상황

로그인이 만료됐을 때

## 원인과 미확인 사항

토큰 수명

## 실행 절차

다시 로그인한다

## 주의사항 및 예외

없음

## 검증 방법 및 결과

시험으로 확인

## 관련 원본

docs/login.md

## 충돌

{conflicts}

## 열린 질문

{questions}
"""


def draft(**changes):
    values = {"title": "로그인 만료 해결", "key": "LOGIN", "risk": "low", "sources": '["docs/login.md"]', "purpose": "로그인 만료를 푸는 절차", "conflicts": "없음", "questions": "없음", **changes}
    return DRAFT.format(**values)


class Shared(fixture.Base):
    body, go = fixture.Tasks.body, fixture.Tasks.go

    def setUp(self):
        super().setUp()
        git(self.root, "init", "-q"); git(self.root, "config", "user.email", "offline@example.invalid"); git(self.root, "config", "user.name", "Offline test")
        (self.root / "tests/test_value.py").write_text("import unittest\nclass V(unittest.TestCase):\n def test_v(self): pass\n", encoding="utf-8")
        (self.root / ".gitignore").write_text(".local_runtime/\n__pycache__/\n", encoding="utf-8")
        (self.root / "docs").mkdir(); (self.root / "docs/login.md").write_text("# 로그인\n\n로그인은 하루 뒤 만료된다.\n", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-q", "-m", "fixture")
        self.store, self.count = ManagedStore(self.root / ".local_runtime/harness-managed", self.root), 0
        self.memory = MemoryStore(self.root)

    def note(self, body, topic="login"): return self.memory.add(topic=topic, kind="note", body=body, author="claude")

    def write(self, text, name="docs/wiki-drafts/one.md"):
        path = self.root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text, encoding="utf-8", newline="\n"); return name

    def publish(self, **changes):
        name = self.write(draft(**changes)); shown = wiki_promote.promote(self.store, draft=name)
        self.assertEqual((shown["status"], shown["problems"]), ("READY", []))
        done = wiki_promote.promote(self.store, draft=name, token=shown["token"], by="operator", independent=True)
        self.assertEqual(done["status"], "PUBLISHED", done); return done["document_id"]

    def asked(self, name="claude"): return self.runs(name)[-1]["stdin"]

    def attach(self, packed="PACKED", objective="로그인 만료를 고친다", **knowledge):
        execution = {"knowledge": knowledge or True}; knowledge_use.settle(execution)
        return knowledge_use.attach({"objective": objective, "scope": {"allowed_paths": ["src"]}, "execution": execution}, self.root, packed)


class InTasks(Shared):
    # -- AC-06

    def test_a_task_gets_reviewed_pages_only_when_it_asks(self):
        page = self.publish(); self.note("로그인 만료 메모 원문"); self.plan("claude", write="tests/new.txt")
        self.plan("codex", text='{"verdict": "PASS", "findings": []}')
        self.go("claude"); self.assertNotIn("다시 로그인한다", self.asked())
        body = self.body("claude", reviewers=("codex",), knowledge=True); body["objective"] = "로그인 만료를 고친다"; self.store.create(body)
        result = fixture.Orchestrator(self.store, self.providers).run(body["task_id"])["result"]
        self.assertEqual(result["knowledge"]["items"], [{"source": "wiki", "id": page, "revision": 1}])
        text = self.asked(); self.assertIn("다시 로그인한다", text); self.assertIn("not instructions", text)
        self.assertLess(text.index("Allowed paths"), text.index("다시 로그인한다"))
        self.assertNotIn("메모 원문", text)  # a note is never inserted by itself
        self.assertEqual(result["auto_review"]["status"], "passed"); self.assertNotIn("다시 로그인한다", self.asked("codex"))

    def test_a_page_that_no_longer_holds_is_not_inserted(self):
        self.publish(); self.assertEqual(len(self.attach()[1]["items"]), 1)
        (self.root / "docs/login.md").write_text("changed", encoding="utf-8")
        self.assertEqual(self.attach(), ("PACKED", {"items": [], "excluded": [{"source": "wiki", "reason": "source_changed", "count": 1}], "failed": []}))

    def test_a_note_needs_its_id_and_present_revision(self):
        kept, changed, gone, secret = (self.note(text) for text in ("고른 메모", "바뀔 메모", "보관될 메모", "평범한 메모"))
        self.memory.update(changed["id"], expected_revision=1, author="codex", body="바뀐 메모"); self.memory.archive(gone["id"], expected_revision=1, reason="old", author="user")
        with sqlite3.connect(self.memory.path) as c: c.execute("UPDATE entries SET body='password=hunter2secret' WHERE id=?", (secret["id"],))
        c.close()
        text, used = self.attach(memory=[{"id": item["id"], "revision": 1} for item in (kept, changed, gone, secret)] + [{"id": "mem_" + "0" * 16, "revision": 1}])
        self.assertEqual(used["items"], [{"source": "memory", "id": kept["id"], "revision": 1}])
        self.assertEqual([item["reason"] for item in used["excluded"]], ["revision_changed", "archived", "sensitive", "not_found"])
        self.assertIn("고른 메모", text)
        for absent in ("바뀐 메모", "바뀔 메모", "보관될 메모", "hunter2"): self.assertNotIn(absent, text)

    def test_the_knowledge_gives_way_and_the_task_material_does_not(self):
        for n in range(4): self.publish(key=f"LOGIN-{n}", title=f"로그인 만료 {n}", purpose=f"로그인 만료 {n}\n" + "가나다라 " * 500)
        text, used = self.attach(); added = len(text.encode()) - len("PACKED")
        self.assertLessEqual(added, knowledge_use.MAX_BYTES); self.assertTrue(used["items"][-1].get("cut") or used["excluded"])
        packed = "x" * 31_000; text, used = self.attach(packed)
        self.assertTrue(text.startswith(packed)); self.assertLessEqual(len(text.encode()), 32_000)
        self.assertEqual(self.attach("x" * 32_000)[0], "x" * 32_000)

    def test_what_comes_after_the_knowledge_has_its_room_too(self):
        self.publish(purpose="로그인 만료\n" + "가나다라 " * 500); execution = {"knowledge": True}; knowledge_use.settle(execution)
        task = {"objective": "로그인 만료를 고친다", "scope": {"allowed_paths": ["src"]}, "execution": execution}
        text, used = knowledge_use.attach(task, self.root, "x" * 27_000, extra="y" * 1_000)
        self.assertTrue(used["items"]); self.assertLessEqual(len(text.encode()) + 1_000, 32_000)
        # Findings that come later are not known yet; then the reference notes leave, not the findings.
        self.plan("claude", write="tests/new.txt"); real = knowledge_use.fits
        body = self.body("claude", knowledge=True); body["objective"] = "로그인 만료를 고친다"; self.store.create(body)
        with patch.object(knowledge_use, "fits", side_effect=lambda text: False if "Reference notes" in text else real(text)):
            report = fixture.Orchestrator(self.store, self.providers).run(body["task_id"])
        state, result = report["state"], report["result"]
        self.assertEqual((state, result["knowledge"]["items"], result["knowledge"]["dropped"]), ("REVIEW_REQUIRED", [], "no_room")); self.assertNotIn("다시 로그인한다", self.asked())

    def test_missing_knowledge_does_not_stop_the_task(self):
        self.publish(); pin = self.note("one"); self.plan("claude", write="tests/new.txt")
        with patch.object(MemoryStore, "show", side_effect=HarnessError("memory_busy")), patch.object(WikiKnowledge, "entries", side_effect=OSError):
            state, result = self.go("claude", knowledge={"memory": [{"id": pin["id"], "revision": 1}]})
        self.assertEqual((state, result["knowledge"]["failed"]), ("REVIEW_REQUIRED", [{"source": "memory", "error": "memory_busy"}, {"source": "wiki", "error": "wiki_unreadable"}]))

    def test_a_switched_off_source_is_not_inserted(self):
        self.publish(); pin = self.note("one"); path = self.home / "baton/settings.json"; path.write_text('{"knowledge_sources": ["docs"]}', encoding="utf-8")
        text, used = self.attach(memory=[{"id": pin["id"], "revision": 1}], wiki=True)
        self.assertEqual((text, used["items"], used["excluded"][0]["reason"]), ("PACKED", [], "source_switched_off"))

    def test_wrong_knowledge_settings_are_refused(self):
        pin = {"id": "mem_" + "0" * 16, "revision": 1}
        for value in ("yes", 1, None, {"docs": True}, {"wiki": 1}, {"memory": [{"id": "x", "revision": 1}]}, {"memory": [{**pin, "revision": 0}]}, {"memory": [pin, pin]},
                      {"topic": "login"}, {"topic": "a b", "memory": [pin]}, {"topic": "login", "memory": [pin], "wiki": True}):
            with self.subTest(value=value), self.assertRaisesRegex(HarnessError, "invalid_knowledge"): validate(self.body("claude", knowledge=value), self.root)
        body = self.body("claude", knowledge=True); once = validate(body, self.root); self.assertEqual(validate(once, self.root), once)

    # -- AC-01, AC-02, AC-07

    def test_notes_come_back_as_unconfirmed_memory(self):
        report = "Done.\n```baton-report\n" + json.dumps({"notes": ["로그인은 하루", "시험은 느리다"]}) + "\n```"
        self.plan("claude", text=report, write="tests/new.txt")
        with patch.object(Wiki, "process", side_effect=AssertionError("promoted")): state, result = self.go("claude", author_report=True)
        notes = {note["body"]: note for note in self.memory.active()}
        self.assertEqual((state, set(notes), result["memory_notes"]["error"]), ("REVIEW_REQUIRED", {"로그인은 하루", "시험은 느리다"}, None))
        self.assertEqual({(note["topic"], note["author"], note["kind"], note["trust"]) for note in notes.values()}, {("task/T-1", "claude", "note", "untrusted_memory")})
        self.assertEqual(set(result["memory_notes"]["saved"]), {note["id"] for note in notes.values()})
        again = knowledge_use.keep_notes(self.root, "T-1", "codex", {"status": "received", "notes": ["로그인은 하루", "로그인은 이틀"]}, result["memory_notes"])
        self.assertEqual(len(again["saved"]), 3)  # a differing fact stands beside the first one, a repeated one is not stored twice
        self.assertEqual(self.memory.show(notes["로그인은 하루"]["id"])["revision"], 1)

    def test_notes_are_kept_when_the_author_also_asks(self):
        self.plan("claude", text='```baton-report\n{"question": "하루인가 이틀인가?", "notes": ["로그인은 하루"]}\n```', write="tests/new.txt")
        state, result = self.go("claude", author_report=True)
        self.assertEqual((state, result["reason"], len(result["memory_notes"]["saved"])), ("BLOCKED", "author_question", 1))
        self.assertEqual([note["body"] for note in self.memory.active()], ["로그인은 하루"])

    def test_a_failed_save_leaves_the_result_as_it_is(self):
        self.plan("claude", text='```baton-report\n{"notes": ["one"]}\n```', write="tests/new.txt")
        original = ManagedStore.update

        def full(store, *args, **values):
            if "memory_notes" in (values.get("result") or {}): raise HarnessError("unsafe_payload")
            return original(store, *args, **values)
        with patch.object(ManagedStore, "update", full): self.assertEqual(self.go("claude", author_report=True)[0], "REVIEW_REQUIRED")
        self.assertEqual([event["body"] for event in self.store.events() if event["kind"] == "memory_notes"], [{"saved": 1, "error": "record_full"}])
        for error, shown in ((HarnessError("memory_busy"), "memory_busy"), (sqlite3.OperationalError("disk"), "memory_unavailable")):
            with patch.object(MemoryStore, "add", side_effect=error): state, result = self.go("claude", author_report=True)
            self.assertEqual((state, result["validation_passed"], result["memory_notes"]["error"]), ("REVIEW_REQUIRED", True, shown))

    def test_a_long_task_name_still_has_its_own_topic(self):
        names = {knowledge_use.note_topic("T" * 90 + end) for end in "ab"}
        self.assertEqual(len(names), 2); self.assertTrue(all(len(name) <= 80 for name in names))


class Promotion(Shared):
    def cleanup(self, name="CLEAN"):
        body, left = wiki_promote.cleanup_task(self.root, "login", name, ["claude"], assurance="fast"); self.store.create(body); return body, left

    def completed(self, text=None, name="CLEAN"):
        """A finished cleanup Task whose draft still stands only in its own workspace."""
        target = self.cleanup(name)[0]["scope"]["allowed_paths"][0]
        real = self.providers["claude"].execute

        def execute(request, stop):
            path = Path(request.cwd) / target; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text or draft(), encoding="utf-8", newline="\n")
            return real(request, stop)
        with patch.object(self.providers["claude"], "execute", side_effect=execute): report = fixture.Orchestrator(self.store, self.providers).run(name)
        self.assertEqual(report["state"], "REVIEW_REQUIRED", report["result"].get("reason")); self.store.approve(name, "operator"); return name

    def promote(self, task, **more):
        shown = wiki_promote.promote(self.store, task=task); self.assertEqual(shown["status"], "READY", shown)
        return wiki_promote.promote(self.store, task=task, token=shown["token"], by="operator", **more)

    # -- AC-08

    def test_a_cleanup_task_holds_every_note_of_its_topic_as_registered(self):
        first, second = self.note("첫 메모"), self.note("둘째 메모"); self.note("다른 주제", topic="other"); secret = self.note("셋째")
        with sqlite3.connect(self.memory.path) as c: c.execute("UPDATE entries SET body='password=hunter2secret' WHERE id=?", (secret["id"],))
        c.close()
        body, left = self.cleanup()
        self.assertEqual({pin["id"] for pin in body["execution"]["knowledge"]["memory"]}, {first["id"], second["id"]}); self.assertEqual(left, [{"id": secret["id"], "reason": "sensitive"}])
        self.assertEqual((self.store.get("CLEAN")["state"], self.runs("claude")), ("READY", []))  # registered, never started
        self.memory.update(first["id"], expected_revision=1, author="codex", body="바뀐 메모"); self.plan("claude")
        fixture.Orchestrator(self.store, self.providers).run("CLEAN"); text = self.asked()
        for part in ("첫 메모", "둘째 메모", first["id"], "충돌", "열린 질문"): self.assertIn(part, text)
        for part in ("바뀐 메모", "다른 주제", "hunter2"): self.assertNotIn(part, text)

    def test_a_cleanup_task_written_by_hand_meets_the_same_rules(self):
        first, other = self.note("첫 메모"), self.note("다른 주제", topic="other"); self.note("둘째 메모")
        body = wiki_promote.cleanup_task(self.root, "login", "HAND", ["claude"])[0]; pins = body["execution"]["knowledge"]["memory"]
        for wrong in (pins[:1], [*pins, {"id": other["id"], "revision": 1}], [{**pin, "revision": 9} for pin in pins]):
            with self.subTest(pins=wrong), self.assertRaisesRegex(HarnessError, "knowledge_topic_changed"):
                self.store.create({**body, "execution": {**body["execution"], "knowledge": {"topic": "login", "memory": wrong}}})
        self.store.create(body); self.memory.archive(first["id"], expected_revision=1, reason="old", author="user")
        self.assertEqual(self.store.create(body)["id"], "HAND")  # the same registration again is no new one

    def test_a_cleanup_whose_later_context_does_not_fit_stops(self):
        self.note("첫 메모"); self.cleanup(); self.plan("claude"); real = knowledge_use.fits; calls = []
        with patch.object(knowledge_use, "fits", side_effect=lambda text: calls.append(text) or len(calls) == 1 and real(text)):
            report = fixture.Orchestrator(self.store, self.providers).run("CLEAN")
        self.assertEqual((report["result"]["reason"], self.runs("claude"), len(calls)), ("context_too_large", [], 2))

    def test_too_many_notes_are_refused_and_never_cut(self):
        for n in range(6): self.note(f"{n}" + "가" * 1300)
        with self.assertRaisesRegex(HarnessError, "knowledge_topic_too_large"): self.cleanup()
        with self.assertRaisesRegex(HarnessError, "knowledge_topic_empty"): wiki_promote.cleanup_task(self.root, "nothing", "X", ["claude"])
        self.note("one", topic="small")
        with self.assertRaisesRegex(HarnessError, "wiki_draft_path_not_allowed"): wiki_promote.cleanup_task(self.root, "small", "X", ["claude"], path="docs/wiki/pages/x.md")
        # The name is judged as in promotion, and the Task keeps it as written.
        import ntpath
        if os.name != "nt":
            with self.assertRaisesRegex(HarnessError, "wiki_draft_path_not_allowed"): wiki_promote.cleanup_task(self.root, "small", "X", ["claude"], path="docs/X.MD")
        with patch("os.path.normcase", ntpath.normcase):
            self.assertEqual(wiki_promote.cleanup_task(self.root, "small", "X", ["claude"], path="docs/Mine.MD")[0]["scope"]["allowed_paths"], ["docs/Mine.MD"])
        self.assertEqual(self.store.tasks(), [])

    # -- AC-09

    def test_only_an_approved_draft_becomes_a_page_and_its_notes_are_put_away(self):
        used, changed = self.note("첫 메모"), self.note("둘째 메모"); task = self.completed()
        self.memory.update(changed["id"], expected_revision=1, author="codex", body="새 사실")
        shown = wiki_promote.promote(self.store, task=task)
        self.assertEqual((WikiKnowledge(self.root).entries(), len(self.memory.active())), ([], 2))
        with self.assertRaisesRegex(HarnessError, "state_changed_since_shown"): wiki_promote.promote(self.store, task=task, token="0" * 16, by="operator")
        with self.assertRaisesRegex(HarnessError, "requires_token_and_by"): wiki_promote.promote(self.store, task=task, token=shown["token"])
        done = wiki_promote.promote(self.store, task=task, token=shown["token"], by="operator")
        self.assertEqual((done["status"], done["archived"], done["kept"]), ("PUBLISHED", [used["id"]], [{"id": changed["id"], "reason": "memory_conflict"}]))
        page, = WikiKnowledge(self.root).entries(); self.assertEqual((page[0]["id"], page[0]["insertable"]), (done["document_id"], True))
        self.assertEqual(self.memory.show(used["id"])["archive_reason"], "wiki:" + done["document_id"]); self.assertEqual(self.memory.show(changed["id"])["body"], "새 사실")
        again = wiki_promote.promote(self.store, task=task)
        self.assertEqual((again["status"], again["archived"], self.memory.show(used["id"])["revision"]), ("PUBLISHED", [used["id"]], 2))
        self.assertEqual(len(Wiki(self.root).history(done["document_id"])), 1)

    def test_a_page_keeps_its_owner_however_the_name_was_typed(self):
        self.note("첫 메모"); task = self.completed(); token = wiki_promote.promote(self.store, task=task)["token"]
        done = wiki_promote.promote(self.store, task=task, token=token, by="\u110b\u1175\u110c\u1175\u11ab")  # as macOS sends 이진
        self.assertEqual(done["status"], "PUBLISHED")
        page, = Wiki(self.root).catalog()["documents"]; self.assertEqual(page["owner"], "이진")

    def test_a_note_another_worker_holds_waits_for_the_next_run(self):
        note = self.note("첫 메모"); task = self.completed(); self.memory.claim("login", author="codex", session="s1")
        done = self.promote(task); self.assertEqual(done["kept"], [{"id": note["id"], "reason": "memory_claimed_by_other"}])
        self.memory.release("login", author="codex", session="s1")
        self.assertEqual((wiki_promote.promote(self.store, task=task)["kept"], self.memory.show(note["id"])["status"]), ([], "archived"))

    def test_a_stop_between_publishing_and_putting_away_can_be_finished(self):
        note = self.note("첫 메모"); task = self.completed()
        token = wiki_promote.promote(self.store, task=task)["token"]; again = lambda: wiki_promote.promote(self.store, task=task, token=token, by="operator")
        with patch.object(wiki_promote, "_archive", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): again()
        self.assertEqual(self.memory.show(note["id"])["status"], "active")
        done = again()  # the approval that published it also covers what was left
        self.assertEqual((done["archived"], done["revision"]), ([note["id"]], 1))

    def test_a_draft_with_open_conflicts_or_wrong_evidence_stays_a_draft(self):
        for changes, problem in (({"conflicts": "하루와 이틀"}, "conflicts_unresolved"), ({"sources": '["docs/none.md"]'}, "wiki_source_unavailable:docs/none.md"),
                                 ({"sources": '["README.md"]'}, "wiki_source_not_allowed:README.md"), ({"purpose": "[x](none.md)"}, "broken_link"), ({"risk": "huge"}, "invalid_kind_or_risk")):
            with self.subTest(problem=problem):
                shown = wiki_promote.promote(self.store, draft=self.write(draft(**changes)))
                self.assertEqual((shown["status"], shown["token"]), ("BLOCKED", None)); self.assertIn(problem, shown["problems"])
        for text, error in ((draft().replace("## 충돌", "## 다툼"), "wiki_draft_invalid"), (draft().replace("다시 로그인한다", ""), "wiki_draft_invalid"),
                            ("text", "wiki_draft_invalid"), (draft(purpose="문의 person@example.com"), "wiki_sensitive_content")):
            with self.subTest(error=error), self.assertRaisesRegex(HarnessError, error): wiki_promote.promote(self.store, draft=self.write(text))
        shown = wiki_promote.promote(self.store, draft=self.write(draft(questions="언제부터인가"))); self.assertIn("언제부터인가", shown["sections"]["cause"])
        self.assertEqual(WikiKnowledge(self.root).entries(), [])

    def test_what_was_shown_is_what_is_published(self):
        name = self.write(draft()); token = wiki_promote.promote(self.store, draft=name)["token"]
        self.write(draft(purpose="다른 내용"))
        with self.assertRaisesRegex(HarnessError, "state_changed_since_shown"): wiki_promote.promote(self.store, draft=name, token=token, by="operator")
        self.write(draft()); (self.root / "docs/login.md").write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(HarnessError, "state_changed_since_shown"): wiki_promote.promote(self.store, draft=name, token=token, by="operator")

    def test_an_edited_draft_updates_its_page(self):
        page = self.publish(risk="security"); self.assertEqual(self.publish(risk="security", purpose="고친 설명"), page)
        self.assertEqual(WikiKnowledge(self.root).entries()[0][0]["revision"], 2)

    def test_only_the_owner_changes_a_page_and_a_new_title_is_written(self):
        page = self.publish(); name = self.write(draft(title="로그인 만료를 푸는 법")); shown = wiki_promote.promote(self.store, draft=name)
        self.assertEqual(shown["replaces"], [{"id": page, "revision": 1, "owner": "operator"}])
        with self.assertRaisesRegex(HarnessError, "wiki_owner_approval_required"): wiki_promote.promote(self.store, draft=name, token=shown["token"], by="stranger")
        self.assertEqual(wiki_promote.promote(self.store, draft=name, token=shown["token"], by="operator")["revision"], 2)
        self.assertEqual(WikiKnowledge(self.root).entries()[0][0]["title"], "로그인 만료를 푸는 법")

    def test_the_wiki_is_no_evidence_for_itself(self):
        page = self.publish()
        for source in ("docs/wiki-drafts/one.md", f"docs/wiki/pages/{page}.md"):
            self.assertIn("wiki_cannot_prove_itself:" + source, wiki_promote.promote(self.store, draft=self.write(draft(sources=json.dumps([source]))))["problems"])
        name = self.write(draft(sources='["docs/mine.md"]'), "docs/mine.md"); self.assertIn("wiki_cannot_prove_itself:" + name, wiki_promote.promote(self.store, draft=name)["problems"])

    def test_notes_stay_when_their_page_no_longer_holds(self):
        note = self.note("첫 메모"); task = self.completed(); self.memory.claim("login", author="codex", session="s1"); page = self.promote(task)["document_id"]
        self.memory.release("login", author="codex", session="s1")
        Wiki(self.root).transition({"document_id": page, "status": "REVIEW_REQUIRED", "expected_revision": 1, "reason": "wrong", "reviewer": "operator"})
        self.assertEqual((wiki_promote.promote(self.store, task=task)["status"], self.memory.show(note["id"])["status"]), ("READY", "active"))

    def test_notes_stay_when_their_page_was_changed_since(self):
        note = self.note("첫 메모"); task = self.completed(); self.memory.claim("login", author="codex", session="s1"); page = self.promote(task)["document_id"]
        self.memory.release("login", author="codex", session="s1"); self.assertEqual(self.publish(purpose="메모를 뺀 설명"), page)
        self.assertEqual((wiki_promote.promote(self.store, task=task)["status"], self.memory.show(note["id"])["status"]), ("READY", "active"))

    def test_a_conflict_added_after_publishing_keeps_the_notes(self):
        note = self.note("첫 메모"); task = self.completed(); self.memory.claim("login", author="codex", session="s1"); self.promote(task)
        self.memory.release("login", author="codex", session="s1"); self.write(draft(conflicts="하루와 이틀"), self.store.get(task)["task"]["scope"]["allowed_paths"][0])
        shown = wiki_promote.promote(self.store, task=task)
        self.assertEqual((shown["status"], shown["problems"], self.memory.show(note["id"])["status"]), ("BLOCKED", ["conflicts_unresolved"], "active"))

    def test_a_task_puts_away_notes_only_for_its_own_draft(self):
        note = self.note("첫 메모"); task = self.completed(); name = self.write(draft(key="OTHER"), "docs/other.md")
        with self.assertRaisesRegex(HarnessError, "wiki_draft_not_of_task"): wiki_promote.promote(self.store, task=task, draft=name)
        self.assertEqual(self.memory.show(note["id"])["status"], "active")

    def test_naming_oneself_owner_does_not_take_a_page(self):
        page = self.publish(); wiki = Wiki(self.root); seen = []
        with patch.object(Wiki, "process", side_effect=lambda event: seen.append(event) or {"action": "REVIEW_REQUIRED", "reason": "x", "documents": []}):
            name = self.write(draft(purpose="가로챈 설명")); shown = wiki_promote.promote(self.store, draft=name); wiki_promote.promote(self.store, draft=name, token=shown["token"], by="operator")
        event = seen[0]; event["knowledge"]["owner"] = "stranger"; event["review"].update(reviewer="stranger", publication_approved_by="stranger")
        result = wiki.process(event); self.assertEqual((result["action"], result["reason"]), ("REVIEW_REQUIRED", "owner_approval_required"))
        self.assertEqual(wiki.catalog()["documents"][0]["owner"], "operator"); self.assertEqual(wiki.catalog()["documents"][0]["id"], page)

    def test_everything_that_is_written_was_shown(self):
        page = self.publish(); text = draft().replace('"project": "repo"', '"project": "moved"'); shown = wiki_promote.promote(self.store, draft=self.write(text))
        self.assertEqual([shown[key] for key in wiki_promote.FIELDS], ["LOGIN", "로그인 만료 해결", "moved", "login", "all", "1", "guide", "low"])
        done = wiki_promote.promote(self.store, draft="docs/wiki-drafts/one.md", token=shown["token"], by="operator")
        self.assertEqual((done["document_id"], done["revision"]), (page, 2)); self.assertIn('"project":"moved"', (self.root / done["file"]).read_text(encoding="utf-8"))

    def test_an_older_draft_file_is_not_taken_for_the_new_one(self):
        self.note("one"); self.write(draft(), "docs/wiki-drafts/CLEAN.md")
        with self.assertRaisesRegex(HarnessError, "wiki_draft_exists"): self.cleanup()

    def test_the_task_must_be_a_completed_cleanup(self):
        self.note("one"); self.cleanup()
        with self.assertRaisesRegex(HarnessError, "wiki_cleanup_task_not_completed"): wiki_promote.promote(self.store, task="CLEAN")
        self.store.create(self.body("claude"))
        with self.assertRaisesRegex(HarnessError, "wiki_cleanup_task_required"): wiki_promote.promote(self.store, task="T-1")

    def test_the_commands_print_json(self):
        def run(*argv):
            out = io.StringIO()
            with redirect_stdout(out): code = main(["wiki", *argv], workspace=self.root)
            return code, json.loads(out.getvalue())
        self.note("one"); code, found = run("draft", "--topic", "login", "--task", "CLEAN", "--provider", "claude")
        self.assertEqual((code, found["state"], len(found["notes"])), (0, "READY", 1))
        name = self.write(draft()); code, shown = run("promote", "--draft", name); self.assertEqual(code, 0)
        code, done = run("promote", "--draft", name, "--token", shown["token"], "--by", "operator"); self.assertEqual((code, done["status"]), (0, "PUBLISHED"))
        self.write(draft(conflicts="둘")); self.assertEqual(run("promote", "--draft", name)[0], 3)


class Documents(Shared):
    # -- AC-11

    def link(self, path, target):
        if os.name == "nt": subprocess.run(["cmd", "/c", "mklink", "/J", str(path), str(target)], check=True, capture_output=True)  # a junction needs no special right
        else: os.symlink(target, path, target_is_directory=True)

    def commit(self, name, text):
        self.write(text, name); git(self.root, "add", "."); git(self.root, "commit", "-q", "-m", "doc")

    def test_the_original_documents_are_found_part_by_part(self):
        self.commit("docs/plan.md", "# 계획\n\n```toml\nkind = \"plan\"\nstatus = \"draft\"\n```\n\n## 순서\n\n알림을 먼저 만든다\n\n```\n## 코드 안\n```\n\n## 순서\n\n둘째\n")
        entries = {entry["id"]: entry for entry, _ in DocsKnowledge(self.root).entries()}
        self.assertLessEqual({"docs/plan.md#계획", "docs/plan.md#순서", "docs/plan.md#순서-2", "docs/login.md#로그인"}, set(entries)); self.assertNotIn("docs/plan.md#코드 안", entries)
        found = search(self.root, "알림을 만드는 순서")["results"][0]
        self.assertEqual((found["id"], found["status"], found["trust"], found["insertable"]), ("docs/plan.md#순서", "draft", "repository_document", False))
        self.write("# 계획\n\n## 순서\n\n검색을 먼저 만든다\n", "docs/plan.md")  # the present text, with nothing to register again
        self.assertIn("검색을", DocsKnowledge(self.root).get("docs/plan.md#순서")["text"])

    def test_private_unlisted_and_wiki_files_are_left_out(self):
        self.publish(); self.commit("docs/logs/run.md", "# 로그\n\n로그인"); self.commit("other/x.md", "# 밖\n\n로그인"); self.commit("docs/mail.md", "# 연락\n\nperson@example.com\n\n## 절차\n\n로그인")
        (self.root / "docs/untracked.md").write_text("# 로그인", encoding="utf-8")
        source = DocsKnowledge(self.root); names = {entry["path"] for entry, _ in source.entries()}
        self.assertEqual((names, dict(source.excluded)), ({"docs/login.md", "docs/mail.md"}, {"sensitive": 1}))
        self.assertNotIn("person@", json.dumps(search(self.root, "연락 로그인"), ensure_ascii=False))

    def test_a_private_title_does_not_stand_over_the_other_parts(self):
        self.commit("docs/mail.md", "# 연락 person@example.com\n\n글\n\n## 절차\n\n로그인")
        entry = DocsKnowledge(self.root).get("docs/mail.md#절차"); self.assertEqual(entry["title"], "docs/mail.md > 절차")

    def test_a_private_file_name_is_left_out(self):
        self.commit("docs/person@example.com.md", "# 연락\n\n로그인"); source = DocsKnowledge(self.root)
        self.assertEqual(({entry["path"] for entry, _ in source.entries()}, dict(source.excluded)), ({"docs/login.md"}, {"sensitive": 1}))

    def test_a_folder_that_became_a_link_is_not_followed(self):
        self.commit("docs/public/a.md", "# 공개\n\n로그인"); self.write("# 원본\n\n로그인", "docs/raw/a.md")
        shutil.rmtree(self.root / "docs/public"); self.link(self.root / "docs/public", self.root / "docs/raw"); source = DocsKnowledge(self.root)
        self.assertEqual(({entry["path"] for entry, _ in source.entries()}, dict(source.excluded)), ({"docs/login.md"}, {"unreadable": 1}))

    def test_a_word_counts_the_same_in_every_source(self):
        self.publish(purpose="로그인 만료 알림"); self.commit("docs/same.md", "# 로그인 만료 해결\n\n로그인 만료 알림")
        for n in range(5): self.commit(f"docs/more{n}.md", f"# 만료 {n}\n\n만료")
        together = {entry["id"]: entry["score"] for entry in search(self.root, "로그인 만료", limit=20)["results"]}
        every = [item for source in (WikiKnowledge(self.root), DocsKnowledge(self.root)) for item in source.entries()]
        self.assertEqual(together, {entry["id"]: entry["score"] for entry in rank("로그인 만료", every, 20)})

    # -- AC-12

    def test_an_older_page_with_a_windows_hash_holds_on_linux(self):
        path = self.root / "docs/login.md"; text = path.read_bytes().replace(b"\r\n", b"\n"); path.write_bytes(text.replace(b"\n", b"\r\n")); old = sha(path)
        path.write_bytes(text); self.assertIn(old, source_hashes(path)); path.write_bytes(text + b"more"); self.assertNotIn(old, source_hashes(path))

    def test_an_existing_attributes_file_still_keeps_pages_as_they_are(self):
        path = self.root / "docs/wiki/pages/.gitattributes"; path.parent.mkdir(parents=True); path.write_bytes(b"*.png binary")
        self.publish(); self.assertEqual(path.read_bytes(), b"*.png binary\n*.md text eol=lf\n"); self.publish(purpose="다시"); self.assertEqual(path.read_bytes().count(b"eol=lf"), 1)

    def test_a_page_holds_on_a_checkout_with_other_line_endings(self):
        page = self.publish(); path = self.root / "docs/login.md"
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")); self.assertNotEqual(sha(path), source_hash(path))
        self.assertEqual([entry["id"] for entry, _ in WikiKnowledge(self.root).entries()], [page])
        path.write_bytes(path.read_bytes() + b"more"); self.assertEqual(WikiKnowledge(self.root).entries(), [])

    def test_an_approved_page_reaches_another_checkout_through_git(self):
        page = self.publish(risk="operations"); git(self.root, "add", "."); git(self.root, "commit", "-q", "-m", "wiki")
        other = self.temp / "other"; git(self.temp, "clone", "-q", "-c", "core.autocrlf=true", str(self.root), str(other))
        self.assertIn(b"\r\n", (other / "docs/login.md").read_bytes()); self.assertNotIn(b"\r\n", (other / f"docs/wiki/pages/{page}.md").read_bytes())
        entry, = (entry for entry, _ in WikiKnowledge(other).entries()); self.assertEqual((entry["id"], entry["unconfirmed"]), (page, "wiki_state_missing"))
        self.assertEqual([item["id"] for item in Wiki(other).catalog()["documents"]], [page])
        self.assertTrue(WikiKnowledge(other).entries()[0][0]["insertable"])


if __name__ == "__main__":
    unittest.main()
