"""LOUNGE-CHATS-001: collecting, analysing and showing the kept chats. Made-up records only; no model is called."""
from __future__ import annotations

import http.client
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from baton import chat_records
from baton.ai_delivery import AiDelivery, SetupError
from baton.chat_dashboard import create_server
from baton.chats import CHUNK, KST, MODEL, REQUESTS, ChatDelivery, ChatHistory
from baton.lounge_projects import Registry
from baton.lounge_server import LoungeHTTPServer, classify
from baton.lounge_session import READ, WRITE
from baton.lounge_setup import LoungeSetup
from baton.managed_cli import main as managed_main
from tests import test_lounge_work

NOW = datetime(2026, 12, 31, 12, 0, tzinfo=KST)
SECRET = "sk-" + "a" * 30


class Delivery:
    """The boundary to the CLI. It keeps what it was given and answers with fixed text."""

    def __init__(self, *answers, error=None):
        self.answers, self.error, self.sent = list(answers), error, []

    def check(self, host):
        return {"ok": self.error is None, "error": self.error, "fingerprint": "f"}

    def deliver(self, host, prompt, approved=None):
        self.sent.append((host, prompt, approved))
        answer = self.answers.pop(0) if self.answers else {"summary": "정리"}
        if isinstance(answer, str) and answer.startswith("!"):
            return {"text": None, "error": answer[1:]}
        return {"text": answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False), "error": None}


class ChatsCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="lounge-chats-", ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve() / "user"
        lounge = self.home.parent / "lounge"
        lounge.mkdir()
        self.home.mkdir()
        self.registry, self.now, self.delivery = Registry(lounge), NOW, Delivery()
        self.chats = self.open()

    def open(self, alone=False):
        """`alone` is the page without the lounge: the same record, no connected projects."""
        chats = ChatHistory(self.registry.path.with_name("chats.sqlite3"), projects=None if alone else self.registry.list, delivery=self.delivery,
                            clock=lambda: self.now.timestamp(), sources=lambda: chat_records.sources({}, self.home), user_home=self.home)
        self.addCleanup(chats.close)
        return chats

    def claude(self, session, *rows, cwd="C:/Users/someone/Desktop/shop/web"):
        """rows: (minutes before now, who, text); who is me, ai, or another promptSource."""
        path = self.home / ".claude/projects/p" / f"{session}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as out:
            for n, (minutes, who, text) in enumerate(rows):
                at = datetime.fromtimestamp(NOW.timestamp() - minutes * 60, timezone.utc).isoformat().replace("+00:00", "Z")
                row = {"sessionId": session, "timestamp": at, "cwd": cwd, "uuid": f"{session}-{minutes}-{n}"}
                if who == "ai":
                    row |= {"type": "assistant", "message": {"id": f"a-{session}-{minutes}-{n}", "model": "claude-x", "content": [{"type": "text", "text": text}]}}
                else:
                    row |= {"type": "user", "message": {"content": text}, "promptSource": "typed" if who == "me" else who, "turnOrigin": {"kind": "human" if who == "me" else who}}
                out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        return path

    def rows(self, query, *args):
        with closing(sqlite3.connect(self.chats.path)) as db:
            return db.execute(query, args).fetchall()

    def wait(self):
        for thread in self.chats.threads:
            thread.join(30)
        self.assertEqual(self.chats.view()["job"]["state"], "idle")

    def analyse(self, **body):
        plan = self.chats.plan(body)
        self.chats.analyse({"revision": plan["revision"]})
        self.wait()
        return plan

    def refused(self, code, work, *args):
        with self.assertRaises(SetupError) as caught:
            work(*args)
        self.assertEqual(caught.exception.code, code)


class CollectTests(ChatsCase):
    def test_chats_are_kept_once_with_who_wrote_them_and_survive_their_source(self):
        path = self.claude("s1", (90, "me", "로그인이 안 돼"), (89, "ai", "고쳤습니다"), (80, "sdk", "You are a worker started by Orca"),
                           (70, "me", "<command-name>/clear</command-name>"))
        first = self.chats.collect()
        self.assertEqual([(r["name"], r["state"], r["new"]) for r in first],
                         [("Orca", "none", 0), ("Claude Code", "ok", 4), ("Codex", "none", 0), ("Antigravity", "none", 0)])
        self.assertEqual(self.rows("SELECT role,origin FROM messages ORDER BY at"),
                         [("user", "likely"), ("assistant", ""), ("user", "agent"), ("user", "system")])
        self.assertEqual(self.rows("SELECT project,folder FROM sessions"), [("shop", "~/Desktop/shop/web")])
        self.claude("s1", (10, "me", "고마워"))
        self.assertEqual(self.chats.collect()[1]["new"], 1)
        self.assertEqual(self.chats.collect()[1]["new"], 0)
        path.unlink()
        self.chats.collect()
        self.assertEqual(self.rows("SELECT COUNT(*) FROM messages"), [(5,)])

    def test_secrets_are_replaced_before_they_are_kept(self):
        self.claude("s1", (5, "me", f"키는 {SECRET} 이고 메일은 me@example.com, password: hunter2222"))
        self.chats.collect()
        text = self.rows("SELECT text FROM messages")[0][0]
        self.assertEqual(text, "키는 [토큰] 이고 메일은 [이메일], password: [비밀값]")
        self.assertNotIn(SECRET.encode(), b"".join(p.read_bytes() for p in self.chats.path.parent.glob("chats.sqlite3*")))

    def test_secrets_beside_korean_words_are_replaced_and_ordinary_words_are_not(self):
        for text in ("010-1234-5678로 전화", "900101-1234567입니다", f"키는{SECRET}이고", "토큰은ghp_" + "b" * 30, "+82 10-1234-5678", "Authorization: Basic dXNlcjpwYXNzd29yZA==",
                     "sk_live_" + "4" * 24, "비밀번호는 hunter2222", "password=Abcdef1,secondhalf"):
            masked = chat_records.mask(text)
            for left in ("1234-5678", "1234567", "aaaa", "bbbb", "dXNl", "4444", "hunter", "secondhalf"):
                self.assertNotIn(left, masked)
        for text in ("비밀번호는 바꾸지 마", "basic understanding of it", "task-runner-is-long", "2026-12-31 14:00", "커밋 e919d641a684f311be1eedee44fed23b87f59921"):
            self.assertEqual(chat_records.mask(text), text)

    def test_a_cut_emoji_or_a_broken_row_costs_only_itself(self):
        path = self.claude("s1", (90, "me", "앞"), (89, "ai", "뒤"))
        with path.open("a", encoding="utf-8") as out:
            out.write('{"type":"user","sessionId":"s1","uuid":"x","timestamp":"2026-12-31T01:00:00Z","promptSource":"typed","turnOrigin":"human","message":{"content":"잘린 \\ud83d"}}\n')
            out.write('{"type":"user","sessionId":"s1","uuid":"y","timestamp":5,"message":{"content":[{"type":"text","text":7}]}}\n')
        self.assertEqual(self.chats.collect()[1]["new"], 3)
        self.assertEqual(self.rows("SELECT text FROM messages ORDER BY at")[0][0], "잘린 ?")

    def test_a_resumed_chat_that_copied_its_past_is_counted_once(self):
        first = self.claude("s1", (90, "me", "처음 말"))
        copied = json.loads(first.read_text(encoding="utf-8")) | {"sessionId": "s2"}
        first.with_name("s2.jsonl").write_text(json.dumps(copied, separators=(",", ":")) + "\n", encoding="utf-8")
        self.assertEqual(self.chats.collect()[1]["new"], 1)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM messages"), [(1,)])

    def test_a_folder_is_the_same_whatever_the_case_of_its_path(self):
        for path in ("C:\\Users\\Me\\Desktop\\shop", "c:\\users\\me\\desktop\\shop", "\\\\?\\C:\\USERS\\me\\Desktop\\shop\\"):
            self.assertEqual(chat_records.folder(path).casefold(), "~/desktop/shop")

    def test_a_connected_project_names_its_chats(self):
        self.claude("s1", (90, "me", "하나"), cwd=str(self.home / "work/a/shop/src"))
        self.claude("s2", (90, "me", "둘"), cwd="C:\\Users\\me\\source\\repos\\other")
        self.chats.collect()
        root = self.home / "work/a/shop"
        root.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
        self.registry.register(str(root))
        self.chats.collect()
        self.assertEqual(self.rows("SELECT project FROM sessions ORDER BY sid"), [("shop",), ("other",)])

    def test_an_unreadable_source_does_not_stop_the_others(self):
        self.claude("s1", (5, "me", "안녕"))
        codex = self.home / ".codex"
        codex.mkdir()
        for name in ("thread_history_1.sqlite", "state_5.sqlite"):
            (codex / name).write_bytes(b"not a database" * 100)
        report = {r["name"]: r["state"] for r in self.chats.collect()}
        self.assertEqual((report["Claude Code"], report["Codex"]), ("ok", "unreadable"))

    def codex(self):
        codex = self.home / ".codex"
        codex.mkdir()
        with closing(sqlite3.connect(codex / "state_5.sqlite")) as db, db:
            db.execute("CREATE TABLE threads(id,cwd,model,source,thread_source,originator)")
            db.executemany("INSERT INTO threads VALUES(?,?,?,?,?,?)", [
                ("t1", "E:\\shop", "gpt", "app", None, "Codex Desktop"), ("t2", "E:\\shop", "gpt", "app", "subagent", "Codex Desktop")])
        with closing(sqlite3.connect(codex / "thread_history_1.sqlite")) as db, db:
            db.execute("CREATE TABLE thread_items(thread_id,item_id,item_type,created_at_ms,item_json,rollout_ordinal)")
            at = int(NOW.timestamp() * 1000)
            for tid in ("t1", "t2"):
                db.execute("INSERT INTO thread_items VALUES(?,?,?,?,?,1)", (tid, "u" + tid, "userMessage", at, json.dumps({"content": [{"type": "text", "text": "codex 질문"}]})))
                db.execute("INSERT INTO thread_items VALUES(?,?,?,?,?,2)", (tid, "a" + tid, "agentMessage", at + 1, json.dumps({"text": "codex 답"})))

    def test_codex_chats_are_counted_without_the_helpers(self):
        self.codex()
        self.chats.collect()
        day = self.chats.view()["days"][0]
        self.assertEqual((day["talks"], day["inputs"], day["providers"], day["waiting"], day["projects"]), (1, 1, {"codex": 1}, 0, ["shop"]))

    def test_an_orca_chat_replaces_its_own_transcript(self):
        self.claude("native", (50, "me", "두 번 세지 말 것"))
        self.chats.collect()
        self.delivery.answers = [{"summary": "정리", "topics": [{"talk": 1, "text": "이야기"}]}]
        self.analyse()
        empty = chat_records.Chats()
        empty.links["native"] = "gone"
        with self.chats._db(write=True) as db:
            self.chats._keep(db, empty)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM messages"), [(1,)])  # Orca names the chat but holds nothing of it
        orca = self.home / "orca"
        orca.mkdir()
        at = int(NOW.timestamp() * 1000)
        with closing(sqlite3.connect(orca / "agent-session-domain.db")) as db, db:
            db.executescript("""CREATE TABLE agent_session_records(session_id,record_json); CREATE TABLE journal_chat_state(session_id,workspace_id);
              CREATE TABLE agent_session_command_receipts(session_id,method,caller_key,operation_id,result_json,accepted_at,status);
              CREATE TABLE journal_submission_attempts(session_id,epoch,message_id,item_id,ordinal,payload_json,admission_body_json,submitted_at,
                admitted_personal,recovered,codex_turn_id,current,dispatch_state);
              CREATE TABLE journal_items(session_id,epoch,item_id,message_role,codex_turn_id,payload_json,hidden,subagent_row);""")
            db.execute("INSERT INTO agent_session_records VALUES('o1',?)", (json.dumps({"provider": "claude", "location": {"workspaceId": "E:/shop"},
                       "providerHandleChain": [{"handle": {"sessionId": "native"}}]}),))
            db.execute("INSERT INTO agent_session_command_receipts VALUES('o1','agentSession.send','desktop-renderer','op',?,?,'accepted')", (json.dumps({"messageId": "m1"}), at))
            for mid, body in (("m1", {"typedBy": {"by": "host"}, "blocks": [{"type": "text", "text": "두 번 세지 말 것"}]}),
                              ("m2", {"from": {"kind": "agent"}, "blocks": [{"type": "text", "text": "일꾼의 보고"}]})):
                db.execute("INSERT INTO journal_submission_attempts VALUES('o1',1,?,?,1,?,?,?,1,0,NULL,1,'accepted')",
                           (mid, "i" + mid, json.dumps({"origin": "host"}), json.dumps(body), at))
            db.execute("INSERT INTO journal_items VALUES('o1',1,'r1','assistant',NULL,?,0,0)", (json.dumps({"observedAt": at + 5, "body": {"blocks": [{"type": "text", "text": "답"}]}}),))
        self.chats.collect()
        self.assertEqual(self.rows("SELECT sid,origin,text FROM messages ORDER BY at,mid"),
                         sorted([("main-pc:orca:o1", "direct", "두 번 세지 말 것"), ("main-pc:orca:o1", "agent", "일꾼의 보고")],
                                key=lambda r: chat_records.message_id(("main-pc", "orca", "o1"), "o1|1|" + ("m1" if r[1] == "direct" else "m2")))
                         + [("main-pc:orca:o1", "", "답")])
        self.assertEqual(self.rows("SELECT batch FROM messages WHERE origin='direct'"), [(1,)])  # what was analysed is not sent again
        self.assertEqual(self.rows("SELECT i.session=s.id FROM items i,sessions s"), [(1,)])
        self.claude("native", (40, "me", "새 줄"))
        self.chats.collect()
        self.assertEqual(self.rows("SELECT DISTINCT sid FROM messages"), [("main-pc:orca:o1",)])

    def test_an_older_collection_is_added_without_doubling(self):
        self.claude("s1", (90, "me", "이미 있는 말"))
        self.chats.collect()
        have = self.rows("SELECT mid FROM messages")[0][0]
        old = self.home / "chat-analysis"
        (old / "corpus/text").mkdir(parents=True)
        at = int(NOW.timestamp() * 1000) - 40 * 86400_000
        with closing(sqlite3.connect(old / "corpus/chats.sqlite")) as db, db:
            db.execute("CREATE TABLE sessions(sid,provider,folder,model,subagent)")
            db.execute("CREATE TABLE messages(mid,sid,ts_ms,role,origin)")
            db.executemany("INSERT INTO sessions VALUES(?,?,?,?,?)", [("main-pc:claude:s1", "claude", "~/Desktop/shop/web", "m", 0), ("main-pc:claude:old", "claude", "E:/baton_ai", "m", 0),
                                                                      ("main-pc:claude:sub", "claude", "E:/baton_ai", "m", 1)])
            db.executemany("INSERT INTO messages VALUES(?,?,?,?,?)", [(have, "main-pc:claude:s1", at, "user", "likely"), ("b" * 24, "main-pc:claude:old", at, "user", "direct"),
                                                                      ("c" * 24, "main-pc:claude:sub", at, "user", "agent")])
        with closing(sqlite3.connect(old / "corpus/text/claude.sqlite")) as db, db:
            db.execute("CREATE TABLE texts(mid,text)")
            db.executemany("INSERT INTO texts VALUES(?,?)", [(have, "이미 있는 말"), ("b" * 24, "11월의 말"), ("c" * 24, "일꾼")])
        self.assertEqual(self.chats.import_old({"path": str(old)}), {"new": 1})
        self.assertEqual(self.chats.import_old({"path": str(old)}), {"new": 0})
        self.assertEqual({d["projects"][0] for d in self.chats.view()["days"]}, {"shop", "baton_ai"})
        self.refused("chats_import_missing", self.chats.import_old, {"path": str(self.home)})
        self.refused("path_invalid", self.chats.import_old, {"path": "relative"})


class AnalysisTests(ChatsCase):
    def test_only_what_was_shown_is_sent_once_and_the_answer_is_kept_by_day(self):
        self.claude("s1", (90, "me", "로그인이 안 돼"), (89, "ai", "찾는 중"), (88, "ai", "쿠키 문제라 고쳤습니다"), (70, "sdk", "일꾼에게 준 말"))
        self.chats.collect()
        self.delivery.answers = [{"summary": "로그인을 고침", "topics": [{"talk": 1, "text": "로그인 오류"}],
                                  "problems": [{"talk": 1, "text": "쿠키가 안 구워짐", "state": "resolved", "how": "경로를 고침"}, {"talk": 99, "text": "느림", "state": "?"}],
                                  "decisions": [{"talk": 1, "text": "세션 쿠키를 씀"}, "틀린 줄", {"talk": 1}], "resolved": [{"id": 5, "how": "없는 문제"}]}]
        plan = self.analyse()
        self.assertEqual((plan["requests"], plan["messages"], plan["left"], plan["model"]), (1, 1, 0, MODEL))
        [(host, prompt, approved)] = self.delivery.sent
        self.assertEqual((host, prompt, approved), ("claude", plan["text"], "f"))
        self.assertIn("쿠키 문제라 고쳤습니다", prompt)
        for unsent in ("찾는 중", "일꾼에게 준 말", "someone", "Desktop"):
            self.assertNotIn(unsent, prompt)
        [project] = self.chats.day("2026-12-31")["projects"]
        self.assertEqual((project["project"], project["summaries"]), ("shop", ["로그인을 고침"]))
        self.assertEqual([(i["kind"], i["text"], i["state"], i["how"], i["session"]) for i in project["items"]],
                         [("topic", "로그인 오류", None, "", 1), ("problem", "쿠키가 안 구워짐", "resolved", "경로를 고침", 1),
                          ("problem", "느림", "open", "", None), ("decision", "세션 쿠키를 씀", None, "", 1)])
        self.assertEqual(self.chats.plan({})["requests"], 0)
        self.refused("chats_plan_changed", self.chats.analyse, {"revision": "x"})

    def test_a_later_chat_solves_an_earlier_problem_and_the_owner_can_correct_it(self):
        self.claude("s1", (2 * 1440, "me", "배포가 멈춘다"), (2 * 1440 - 1, "ai", "원인을 모릅니다"))
        self.chats.collect()
        self.delivery.answers = [{"summary": "배포 문제", "problems": [{"talk": 1, "text": "배포가 멈춤", "state": "open"}]}]
        self.analyse()
        [item] = self.chats.view()["open"]
        self.claude("s1", (50, "me", "이제 되네"), (49, "ai", "디스크를 비웠습니다"))
        self.chats.collect()
        self.delivery.answers = [{"summary": "배포 해결", "resolved": [{"id": item["id"], "how": "디스크를 비움"}]}]
        self.analyse()
        self.assertIn('"배포가 멈춤"', self.delivery.sent[-1][1])
        self.assertNotIn("원인을 모릅니다", self.delivery.sent[-1][1])
        self.assertEqual(self.chats.view()["open"], [])
        [row] = self.chats.day("2026-12-29")["projects"][0]["items"]
        self.assertEqual((row["state"], row["how"], row["resolved_day"]), ("resolved", "디스크를 비움", "2026-12-31"))
        self.chats.mark({"id": item["id"], "state": "open"})
        self.assertEqual(len(self.chats.view()["open"]), 1)
        self.refused("chats_item_missing", self.chats.mark, {"id": 999, "state": "open"})

    def test_an_unusable_answer_leaves_the_messages_waiting_and_an_error_ends_the_run(self):
        self.claude("s1", (90, "me", "하나"), (89, "ai", "답"))
        self.claude("s2", (1500, "me", "둘"), (1499, "ai", "답"))
        self.chats.collect()
        self.delivery.answers = ["JSON이 아닌 글", {"summary": "됨"}]
        self.analyse()
        self.assertEqual({k: self.chats.view()["analysed"][k] for k in ("done", "total", "error")}, {"done": 1, "total": 2, "error": "reply_unrecognized"})
        self.assertEqual(self.chats.plan({})["messages"], 1)
        self.claude("s3", (80, "me", "셋"), (79, "ai", "답"), cwd="E:/other")
        self.chats.collect()
        self.delivery.sent, self.delivery.answers = [], ["!timeout"]
        self.analyse()
        self.assertEqual((len(self.delivery.sent), self.chats.view()["analysed"]["error"]), (1, "timeout"))
        self.delivery.error = "billing_blocked"
        shown = self.chats.plan({})
        self.assertEqual((shown["error"], "revision" in shown), ("billing_blocked", False))

    def test_the_size_of_one_run_is_limited_and_old_days_wait_for_the_button(self):
        for n in range(REQUESTS + 2):
            self.claude(f"s{n}", *((100 + i, "me", f"{n} {i} " + "가" * 1900) for i in range(CHUNK // 1900 - 1)), cwd=f"E:/p{n:02}")
        self.claude("old", (20 * 1440, "me", "오래된 말"))
        self.chats.collect()
        plan = self.chats.plan({})
        self.assertEqual(plan["requests"], REQUESTS)
        self.assertGreater(plan["left"], 0)
        self.assertNotIn("2026-12-11", {p["day"] for p in plan["parts"]})
        self.assertEqual(self.chats.plan({"day": "2026-12-11"})["messages"], 1)
        self.refused("bad_request", self.chats.plan, {"day": "2026-13-01"})

    def test_an_old_preview_and_a_running_job_send_nothing(self):
        self.claude("s1", (90, "me", "질문"), (89, "ai", "답"))
        self.chats.collect()
        plan = self.chats.plan({})
        with self.chats._db(write=True) as db:
            db.execute("INSERT INTO batches VALUES(1,'2026-12-31','shop',0,'먼저 한 분석')")
            db.execute("UPDATE messages SET batch=1")
        self.chats.analyse({"revision": plan["revision"]})
        self.wait()
        self.assertEqual((self.delivery.sent, self.chats.view()["analysed"]["error"]), ([], "chats_plan_changed"))
        self.assertTrue(self.chats._begin("collecting"))
        self.refused("chats_busy", self.chats.plan, {})
        self.refused("chats_busy", self.chats.start_collect)

    def test_the_final_reply_is_waited_for_and_found_behind_a_notice(self):
        self.claude("s1", (3, "me", "고쳐줘"), (2, "ai", "찾는 중입니다"))
        self.claude("s2", (90, "me", "돌려줘"), (89, "ai", "돌리는 중"), (80, "sdk", "<task-notification>끝"), (79, "ai", "다 됐습니다"), cwd="E:/other")
        self.chats.collect()
        plan = self.chats.plan({})
        self.assertEqual((plan["messages"], plan["settling"]), (1, 1))
        self.assertIn("다 됐습니다", plan["text"])
        self.assertNotIn("찾는 중입니다", plan["text"])
        self.assertEqual(plan["chars"], len(plan["text"]))

    def test_a_message_that_still_waits_for_its_reply_and_a_reply_after_midnight(self):
        self.claude("s1", (3, "me", "방금 물은 것"))
        self.claude("s2", (12 * 60 + 5, "me", "자정 전 질문"), (11 * 60 + 55, "ai", "자정 뒤 답"), cwd="E:/other")
        self.chats.collect()
        plan = self.chats.plan({})
        self.assertEqual([(p["day"], p["messages"]) for p in plan["parts"]], [("2026-12-30", 1)])
        self.assertIn("자정 뒤 답", plan["text"])

    def test_a_project_that_switched_claude_off_is_not_sent(self):
        root = self.home / "Desktop/shop"
        (root / "tooling").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
        self.registry.register(str(root))
        self.claude("s1", (90, "me", "질문"), (89, "ai", "답"), cwd=str(root))
        self.chats.collect()
        plan = self.chats.plan({})
        self.assertEqual(plan["requests"], 1)
        (root / "tooling/baton-adapters.json").write_text('{"disabled_ais": ["claude"]}', encoding="utf-8")
        self.chats.analyse({"revision": plan["revision"]})  # switched off after the preview
        self.wait()
        self.assertEqual(self.delivery.sent, [])
        self.assertEqual(self.chats.plan({})["requests"], 0)
        root.rename(root.with_name("moved"))  # what a project said last still holds when its folder is gone
        self.assertEqual(self.chats.plan({})["requests"], 0)

    def test_a_project_that_moved_before_it_was_ever_asked_is_not_sent(self):
        root = self.home / "work/shop"
        root.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
        self.registry.register(str(root))
        self.claude("s1", (90, "me", "질문"), (89, "ai", "답"), cwd=str(root))
        self.chats.collect()
        root.rename(root.with_name("moved"))
        self.assertEqual(self.chats.plan({})["requests"], 0)

    def test_the_request_goes_through_the_checked_delivery_on_the_cheaper_model(self):
        made = ChatDelivery.like(AiDelivery(run="runner", resolve="resolver"))
        self.assertEqual((made.run, made.resolve), ("runner", "resolver"))
        argv = made.argv("claude", ["claude"])
        self.assertEqual(argv, [*AiDelivery.argv("claude", ["claude"]), "--model", MODEL])
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        with self.assertRaises(SetupError):
            made.argv("codex", ["codex"])


class DailyTests(ChatsCase):
    def test_it_is_off_until_switched_on_and_runs_once_a_day(self):
        self.claude("s1", (90, "me", "질문"), (89, "ai", "답"))
        self.assertFalse(self.chats.tick())
        self.assertIsNone(self.chats.due())
        self.assertFalse(self.chats.path.exists())
        self.chats.set_daily({"enabled": True, "time": "09:00"})  # 12:00 now: today's time has passed
        self.assertFalse(self.chats.tick())
        self.assertEqual(self.chats.due(), datetime(2027, 1, 1, 9, 0, tzinfo=KST).timestamp())
        self.now = datetime(2027, 1, 1, 9, 0, 20, tzinfo=KST)
        self.assertTrue(self.chats.tick())
        self.wait()
        self.assertEqual(len(self.delivery.sent), 1)
        self.assertFalse(self.chats.tick())

    def test_switching_it_off_stops_a_run_that_has_started(self):
        self.claude("s1", (90, "me", "질문"), (89, "ai", "답"))
        self.chats.collect()
        units = self.chats._units()
        self.chats.set_daily({"enabled": False, "time": "09:00"})
        self.assertEqual(self.chats._send(units, None, True), "chats_daily_off")
        self.assertEqual(self.delivery.sent, [])

    def test_a_look_that_is_not_due_keeps_the_preview(self):
        self.claude("s1", (90, "me", "질문"), (89, "ai", "답"))
        self.chats.collect()
        self.chats.set_daily({"enabled": True, "time": "09:00"})
        plan = self.chats.plan({})
        self.assertFalse(self.chats.tick())
        self.chats.analyse({"revision": plan["revision"]})
        self.wait()
        self.assertEqual(len(self.delivery.sent), 1)

    def test_a_failure_while_starting_does_not_block_the_next_run(self):
        self.chats.set_daily({"enabled": True, "time": "09:00"})
        self.now = datetime(2027, 1, 1, 9, 1, tzinfo=KST)
        with patch.object(self.chats, "_put", side_effect=sqlite3.OperationalError("locked")), self.assertRaises(sqlite3.OperationalError):
            self.chats.tick()
        self.assertTrue(self.chats.tick())
        self.wait()

    def test_a_missed_time_is_made_up_for_once_after_a_restart(self):
        self.chats.set_daily({"enabled": True, "time": "23:30"})
        self.now = datetime(2027, 1, 4, 10, 0, tzinfo=KST)
        self.chats = self.open()
        self.assertTrue(self.chats.tick())
        self.wait()
        self.assertFalse(self.chats.tick())
        self.chats.set_daily({"enabled": False, "time": "23:30"})
        self.now = datetime(2027, 1, 6, 10, 0, tzinfo=KST)
        self.assertFalse(self.chats.tick())
        for wrong in ({"enabled": True, "time": "24:00"}, {"enabled": 1, "time": "10:00"}, {"enabled": True}):
            self.refused("chats_time_invalid", self.chats.set_daily, wrong)


class PageAndRouteTests(ChatsCase):
    def test_the_original_words_can_be_opened(self):
        self.claude("s1", (90, "me", "질문"), (89, "ai", "답"), (80, "sdk", "모름"))
        self.chats.collect()
        [talk] = self.chats.day("2026-12-31")["projects"][0]["talks"]
        shown = self.chats.talk(str(talk["id"]), "2026-12-31")
        self.assertEqual([(m["role"], m["person"], m["text"]) for m in shown["messages"]], [("user", True, "질문"), ("assistant", False, "답"), ("user", False, "모름")])
        self.refused("chats_talk_missing", self.chats.talk, "99", "2026-12-31")
        self.refused("bad_request", self.chats.talk, "1;", "2026-12-31")

    def test_routes(self):
        self.assertEqual(classify("GET", "/api/chats"), (READ, "chats"))
        self.assertEqual(classify("GET", "/api/chats/day/2026-12-31"), (READ, "chats_day"))
        self.assertEqual(classify("GET", "/api/chats/day/2026-12-31/7"), (READ, "chats_talk"))
        for name in ("collect", "import", "plan", "analyse", "daily", "problem"):
            self.assertEqual(classify("POST", "/api/chats/" + name), (WRITE, "chats_" + name))
            self.assertIsNone(classify("GET", "/api/chats/" + name))
        self.assertIsNone(classify("GET", "/api/chats/day/"))

    def test_the_server_gives_the_chats_the_checked_delivery(self):
        server = LoungeHTTPServer(0, nonce="n", launch_key="k", registry=self.registry, setup=LoungeSetup(self.registry, installer=None))
        self.addCleanup(server.server_close)
        self.assertIsInstance(server.chats.delivery, ChatDelivery)
        self.assertIsNone(server.chats.due())

    def test_the_page_plans_after_collecting_and_sends_only_when_told(self):
        # one shipped page: the harness of the lounge page with this script added
        page = test_lounge_work.PageTests()
        page.HARNESS = page.HARNESS.replace('"lounge-home.js"]', '"lounge-home.js", "chats.js"]')
        page.page(r"""
const bodies = [], before = respond;
const view = {days: [{day: "2026-12-31", talks: 1, inputs: 2, waiting: 2, projects: ["shop"], providers: {claude: 2}, problems: 1, open: 1, decisions: 0, analysed: true}],
  job: {state: "idle"}, collected: null, analysed: null, daily: {enabled: false, time: "23:30", next: null}, model: "sonnet", window: 7,
  open: [{id: 4, text: "<b>문제</b>", state: "open", session: 1, day: "2026-12-31", project: "shop"}], decisions: []};
context.document.activeElement = null;
respond = (path, opts) => {
  if (!path.startsWith("/api/chats")) return before(path, opts);
  if (opts.method === "POST") bodies.push([path, opts.body]);
  return path === "/api/chats" ? reply(200, view) : path.endsWith("/plan") ? reply(200, {requests: 1, messages: 2, chars: 10, left: 0, model: "sonnet",
    parts: [{day: "2026-12-31", project: "shop", messages: 2}], revision: "r", text: "보낼 글"}) : reply(200, {});
};
await nodes["menu-chats"].fire("click"); await flush();
assert.equal(nodes["view-chats"].hidden, false);
assert.ok(all(nodes["chats-open"]).some(e => e.textContent === "<b>문제</b>"));
await nodes["chats-run"].fire("click"); await flush();
assert.deepEqual(bodies.map(b => b[0]), ["/api/chats/collect", "/api/chats/plan"]);
assert.equal(nodes["chats-plan"].hidden, false);
assert.equal(nodes["chats-plan-text"].textContent, "보낼 글");
await nodes["chats-send"].fire("click"); await flush();
assert.deepEqual(bodies[2], ["/api/chats/analyse", '{"revision":"r"}']);
await nodes["chats-send"].fire("click"); await flush();
assert.equal(bodies.length, 3);
""")


class AloneTests(ChatsCase):
    """AC-08: the page without the lounge."""

    def ask(self, server, method, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20)
        self.addCleanup(connection.close)
        if method == "POST":
            headers = {"Origin": server.origin, "X-Baton-CSRF": server.csrf_token, "Content-Type": "application/json", **headers}
        connection.request(method, path, None if body is None else json.dumps(body), headers)
        answer = connection.getresponse()
        text = answer.read().decode("utf-8")
        return answer.status, json.loads(text) if answer.headers.get_content_type() == "application/json" else text

    def serve(self):
        server = create_server(chats=self.open(alone=True))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def test_nothing_of_the_lounge_is_loaded(self):
        code = "import sys, baton.chat_dashboard; print([m for m in sys.modules if m.startswith('baton.lounge')])"
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": "src"})
        self.assertEqual((done.stdout.strip(), done.stderr), ("[]", ""))
        page = Path("src/baton/static/chats.html").read_text(encoding="utf-8")
        self.assertNotIn("lounge", page)

    def test_the_two_pages_show_the_same_view(self):
        pages = [Path("src/baton/static", name).read_text(encoding="utf-8") for name in ("lounge.html", "chats.html")]
        views = [page.split('<p class="eyebrow">BATON · CHATS</p>')[1].split('<ol id="chats-talk-said" class="said"></ol>')[0] for page in pages]
        self.assertEqual(*views)

    def test_the_page_and_its_requests_need_the_address_and_the_token(self):
        self.claude("s1", (90, "me", "질문"), (89, "ai", "답"))
        server = self.serve()
        inside = "/" + server.secret
        status, page = self.ask(server, "GET", inside + "/")
        self.assertEqual(status, 200)
        self.assertIn(server.csrf_token, page)
        for name in re.findall(r'(?:href|src)="(static/[^"]+)"', page):
            self.assertEqual(self.ask(server, "GET", f"{inside}/{name}")[0], 200, name)
        self.assertEqual(self.ask(server, "POST", inside + "/api/chats/collect", {}), (200, {"state": "collecting"}))
        for thread in server.chats.threads:
            thread.join(30)
        status, view = self.ask(server, "GET", inside + "/api/chats")
        self.assertEqual((status, view["days"][0]["inputs"]), (200, 1))
        [talk] = self.ask(server, "GET", inside + "/api/chats/day/2026-12-31")[1]["projects"][0]["talks"]
        self.assertEqual(self.ask(server, "GET", f"{inside}/api/chats/day/2026-12-31/{talk['id']}")[1]["messages"][0]["text"], "질문")
        for path in ("/", "/api/chats", "/x" + inside + "/api/chats"):
            self.assertEqual(self.ask(server, "GET", path), (404, {"error": "not_found"}))
        self.assertEqual(self.ask(server, "GET", inside + "/api/projects")[0], 404)
        self.assertEqual(self.ask(server, "GET", inside + "/api/chats", Host="evil.example")[0], 421)
        for headers in ({"X-Baton-CSRF": "x"}, {"Origin": "http://evil.example"}):
            self.assertEqual(self.ask(server, "POST", inside + "/api/chats/collect", {}, **headers), (403, {"error": "request_not_allowed"}))
        self.assertEqual(self.ask(server, "POST", inside + "/api/chats/analyse", {"revision": "x"}), (409, {"error": "chats_plan_changed"}))
        self.assertEqual(self.ask(server, "POST", inside + "/api/chats/plan", [])[0], 400)
        self.assertEqual(self.delivery.sent, [])

    def test_only_one_page_of_this_computer_works_at_a_time(self):
        other = self.open(alone=True)
        self.assertTrue(self.chats._begin("collecting"))
        self.refused("chats_busy", other.start_collect)
        self.chats._end({"state": "idle"})
        self.assertTrue(other._begin("collecting"))
        self.assertFalse(self.chats._begin("collecting"))
        other._end({"state": "idle"})

    def test_a_folder_that_switched_claude_off_is_not_sent_without_a_connected_project(self):
        root = self.home / "Desktop/shop"
        (root / "tooling").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
        (root / "web").mkdir()
        self.claude("s1", (90, "me", "질문"), (89, "ai", "답"), cwd="C:/Users/someone/Desktop/shop/web")
        self.claude("s2", (90, "me", "다른 곳"), (89, "ai", "답"), cwd="E:/gone/other")
        alone = self.open(alone=True)
        alone.collect()
        self.assertEqual(alone.plan({})["messages"], 2)
        settings = root / "tooling/baton-adapters.json"
        settings.write_text('{"disabled_ais": ["claude"]}', encoding="utf-8")
        plan = alone.plan({})
        self.assertEqual([part["project"] for part in plan["parts"]], ["gone"])
        root.rename(root.with_name("moved"))
        self.assertEqual(alone.plan({})["messages"], 1)  # what it said last still holds
        (root / "web").mkdir(parents=True)
        (root / "tooling").mkdir()
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
        settings.write_text("{", encoding="utf-8")
        self.assertEqual(alone.plan({})["messages"], 1)  # unreadable is off

    def test_a_setting_above_the_folder_counts_without_git(self):
        for place, cwd in (("shop", "C:/Users/someone/shop/web"), ("", "C:/Users/someone")):
            with self.subTest(cwd=cwd):
                (self.home / place / "web").mkdir(parents=True, exist_ok=True)
                self.claude("s" + place, (90, "me", "질문"), (89, "ai", "답"), cwd=cwd)
                alone = self.open(alone=True)
                alone.collect()
                self.assertEqual(alone.plan({})["messages"], 1)
                tooling = self.home / place / "tooling"
                tooling.mkdir()
                (tooling / "baton-adapters.json").write_text('{"disabled_ais": ["claude"]}', encoding="utf-8")
                self.assertEqual(alone.plan({})["messages"], 0)

    def test_the_projects_of_a_lounge_count_here_too(self):
        root = self.home / "work/shop"
        root.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
        self.registry.register(str(root))
        (root / "tooling").mkdir()
        (root / "tooling/baton-adapters.json").write_text('{"disabled_ais": ["claude"]}', encoding="utf-8")
        self.claude("s1", (90, "me", "질문"), (89, "ai", "답"), cwd="C:/Users/someone/orca/workspaces/shop/gone")
        self.chats.collect()
        with patch("baton.chat_dashboard.secure_dir"):  # the folder of this test was not made private
            server = create_server(home=self.registry.path.parent.parent)
        self.addCleanup(server.server_close)
        alone = server.chats
        alone.delivery, alone.clock, alone.user_home = self.chats.delivery, self.chats.clock, self.home
        self.assertEqual((self.chats.plan({})["messages"], alone.plan({})["messages"]), (0, 0))
        root.rename(root.with_name("moved"))
        self.assertEqual(alone.plan({})["messages"], 0)

    def test_a_problem_another_page_found_after_the_preview_is_not_sent(self):
        self.claude("s1", (90, "me", "오늘"), (89, "ai", "답"))
        self.claude("s2", (60 * 24 + 90, "me", "어제"), (60 * 24 + 89, "ai", "답"))
        self.chats.collect()
        plan = self.chats.plan({"day": "2026-12-31"})
        other = self.open(alone=True)
        self.delivery.answers = [{"summary": "정리", "problems": [{"talk": 1, "text": "나중에 찾은 문제", "state": "open"}]}]
        other.analyse({"revision": other.plan({"day": "2026-12-30"})["revision"]})
        for thread in other.threads:
            thread.join(30)
        self.chats.analyse({"revision": plan["revision"]})
        for thread in self.chats.threads:
            thread.join(30)
        self.assertEqual(len(other._open("shop", "2026-12-31")), 1)
        self.assertEqual(self.delivery.sent[-1][1], plan["text"])

    @unittest.skipIf(os.name == "nt", "the access list on Windows is covered by the lounge launcher tests")
    def test_the_kept_chats_are_for_this_user_only(self):
        folder = self.home / "baton/lounge"
        folder.mkdir(parents=True, mode=0o755)
        create_server(home=self.home / "baton").server_close()
        self.assertEqual(folder.stat().st_mode & 0o077, 0)

    def test_a_name_the_lounge_gave_stays(self):
        self.claude("s1", (90, "me", "질문"), cwd=str(self.home / "work/a/shop/src"))
        root = self.home / "work/a/shop"
        root.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
        self.registry.register(str(root))
        self.chats.collect()
        self.claude("s1", (80, "me", "더"), cwd=str(self.home / "work/a/shop/src"))
        self.open(alone=True).collect()
        self.assertEqual(self.rows("SELECT project FROM sessions"), [("shop",)])

    def test_the_page_starts_and_asks_inside_its_address(self):
        done = subprocess.run(["node", "-"], input=r"""
const assert = require("node:assert/strict"), fs = require("fs"), vm = require("vm");
class Element { constructor() { this.children = []; this.listeners = {}; this.textContent = ""; this.hidden = false; }
  append(...n) { this.children.push(...n); } replaceChildren(...n) { this.children = n; } addEventListener(k, f) { this.listeners[k] = f; } }
const read = name => fs.readFileSync("src/baton/static/" + name, "utf8");
const nodes = Object.fromEntries([...read("chats.html").matchAll(/id="([^"]+)"/g)].map(m => [m[1], new Element()]));
let start, answer = {ok: true, json: async () => ({days: [], job: {state: "idle"}, collected: null, analysed: null, daily: {enabled: false, time: "23:30", next: null}, open: [], decisions: [], window: 7})};
const asked = [];
const document = {querySelector: () => ({content: "token"}), getElementById: id => nodes[id], createElement: () => new Element(), addEventListener: (k, f) => { start = f; }};
const context = {document, fetch: async (path, options) => { asked.push([path, options]); return answer; }, setTimeout, Date, Object, String, JSON, encodeURIComponent};
context.window = context; vm.createContext(context);
for (const name of ["chats-page.js", "chats.js"]) vm.runInContext(read(name), context);
(async () => {
  await start();
  assert.equal(asked[0][0], "api/chats");
  assert.match(nodes["chats-daily-about"].textContent, /baton chats/);
  assert.equal(nodes["chats-days-empty"].hidden, false);
  answer = {ok: false, json: async () => ({error: "chats_busy"})};
  await nodes["chats-collect"].listeners.click();
  assert.equal(asked[1][0], "api/chats/collect");
  assert.equal(asked[1][1].headers["X-Baton-CSRF"], "token");
  assert.match(nodes.message.textContent, /이미 모으거나/);
})().catch(e => { console.error(e); process.exit(1); });
""", capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_command_opens_the_page(self):
        with patch("baton.chat_dashboard.serve") as serve:
            self.assertEqual(managed_main(["chats", "--no-browser"]), 0)
        serve.assert_called_once_with(port=0, open_browser=False)


if __name__ == "__main__":
    unittest.main()
