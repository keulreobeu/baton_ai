"""RESEARCH-AUTO-001: the questions a repository raises. No model is called: the CLI boundary is a fake."""
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unicodedata
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from baton import research_weekly as weekly
from baton.ai_delivery import AiDelivery
from baton.contracts import HarnessError
from baton.managed_cli import main

NOW = datetime(2027, 1, 4, 9, 0, tzinfo=timezone.utc)
GOOD = "SQLite WAL 모드에서 여러 프로세스가 동시에 쓸 때 권장되는 방법은 무엇인가?"


def answer(*questions):
    return json.dumps({"questions": [{"question": q, "why": "이유", "files": ["docs/plan.md"], "decision": "결정"} for q in questions]}, ensure_ascii=False)


class Runs:
    """The process boundary of AiDelivery: what was started, with what, and in which folder."""

    def __init__(self, *answers): self.answers, self.seen, self.write, self.denied = list(answers), [], {"report.md": "보고서", "evidence.md": "근거"}, []

    def run(self, argv, cwd, prompt, timeout, remove):
        web = any("WebSearch" in part for part in argv)
        files = {path.relative_to(cwd).as_posix(): path.read_text(encoding="utf-8") for path in Path(cwd).rglob("*") if path.is_file()}
        self.seen.append({"argv": argv, "web": web, "files": files, "prompt": prompt, "remove": remove, "cwd": Path(cwd)})
        text = self.answers.pop(0)
        if web:
            for name, body in self.write.items(): (Path(cwd) / name).write_text(body, encoding="utf-8")
        if text.startswith("!"): return 1, json.dumps({"type": "result", "is_error": True, "result": text[1:]}), "", None
        return 0, json.dumps({"type": "result", "is_error": False, "result": text, "permission_denials": self.denied, "usage": {"output_tokens": 7}}), "", None


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="research-weekly-", ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        home = Path(folder.name).resolve()
        self.root = home / "moonshop"
        self.root.mkdir()
        environment = patch.dict(os.environ, {"BATON_HOME": str(home / "baton-home"), "GIT_CONFIG_GLOBAL": str(home / "none"), "GIT_CONFIG_NOSYSTEM": "1"})
        environment.start(); self.addCleanup(environment.stop)
        gate = patch("baton.skills.unapproved", return_value=[])
        self.gate = gate.start(); self.addCleanup(gate.stop)
        for args in (("init", "-q"), ("config", "user.name", "Kim Dev"), ("config", "user.email", "kimdev@example.com"),
                     ("remote", "add", "origin", "https://github.com/acme-team/moon-shop.git")): self.git(*args)
        for name, text in {"docs/plan.md": "열린 질문: 동시 쓰기", "src/app.py": "print(1)\n", "config.txt": "password = hunter2secret\n"}.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8")
        self.git("add", "-A"); self.git("commit", "-qm", "first")
        (self.root / ".env").write_text("KEY=untracked", encoding="utf-8")

    def git(self, *args): subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

    def claude(self, *answers):
        self.runs = Runs(*answers)
        delivery = AiDelivery(run=self.runs.run)
        delivery.check = lambda host: {"ok": True, "error": None, "launch": ["claude"]}
        return weekly.Claude(delivery)

    def ask(self, *questions): return weekly.ask(self.root, self.claude(answer(*questions)), now=NOW)

    def refused(self, code, work, *args, **given):
        with self.assertRaises(HarnessError) as caught: work(*args, **given)
        self.assertEqual(str(caught.exception), code)
        return caught.exception

    def test_reading_has_no_web_and_sees_only_tracked_files_without_secrets(self):
        row = self.ask(GOOD)
        [seen] = self.runs.seen
        self.assertFalse(seen["web"])
        tools = seen["argv"][seen["argv"].index("--tools") + 1]
        self.assertEqual(tools, "Read,Glob,Grep")
        for flag in ("--restricted", "--safe-mode", "--strict-mcp-config"): self.assertIn(flag, seen["argv"])
        self.assertIn("docs/plan.md", seen["files"])
        self.assertIn("first", seen["files"][weekly.MATERIAL + "/changes.md"])
        self.assertNotIn(".env", seen["files"]); self.assertNotIn("config.txt", seen["files"])
        self.assertEqual((row["status"], row["left_out"], row["questions"][0]["refused"]), ("waiting", 1, []))
        self.assertFalse(seen["cwd"].exists())

    def test_waiting_questions_are_shown_again_without_an_ai(self):
        first = self.ask(GOOD)
        again = weekly.ask(self.root, self.claude())
        self.assertEqual((again["id"], self.runs.seen), (first["id"], []))

    def test_nothing_is_searched_before_a_person_chooses_and_the_web_sees_only_the_question(self):
        row = self.ask(GOOD, "다른 질문")
        self.refused("research_questions_changed", weekly.go, self.root, "jinho", self.claude(), number=1, token="other")
        done = weekly.go(self.root, "jinho", self.claude("끝", "뜻"), number=1, token=row["id"])
        web, relate = self.runs.seen
        self.assertEqual((web["web"], relate["web"]), (True, False))
        self.assertEqual({name.split("/")[0] for name in web["files"]}, {"skills", "question.txt"})
        self.assertEqual(web["files"]["question.txt"], GOOD)
        allowed = web["argv"][web["argv"].index("--allowedTools") + 1].split(",")
        self.assertLessEqual({"Write", "Edit"}, set(allowed))  # no one answers a prompt
        self.assertIn("--restricted", web["argv"])  # which keeps both in the folder
        self.assertNotIn(GOOD, web["prompt"])
        self.assertEqual(relate["files"][weekly.MATERIAL + "/report.md"], "보고서")
        self.assertEqual((done["status"], done["by"], done["asked"], len(done["files"])), ("done", "jinho", GOOD, 3))
        self.assertEqual([used["output_tokens"] for used in done["used"]], [7, 7, 7])
        status = subprocess.run(["git", "-C", str(self.root), "status", "--porcelain"], capture_output=True, text=True).stdout
        self.assertNotIn(".local_runtime", status)
        self.refused("research_nothing_waiting", weekly.go, self.root, "jinho", self.claude(), number=1, token=row["id"])

    def test_private_words_stop_a_question_before_the_web(self):
        (self.root / weekly.BLOCKED).parent.mkdir(parents=True)
        (self.root / weekly.BLOCKED).write_text("달빛상점\n", encoding="utf-8")
        for text, why in (("moonshop의 결제 오류", "project_name"), ("Moon Shop 결제", "project_name"), ("acme-team 사례", "project_name"), ("달빛상점의 경쟁사", "project_name"),
                          ("src/app.py가 느린 이유", "file_path"), (r"src\app.py 오류", "file_path"), ("app.py 오류", "file_path"), (r"C:\work\a 오류", "file_path"),
                          ("someone@example.org에게 온 오류", "secret_or_person"), ("password = hunter2secret 오류", "secret")):
            with self.subTest(text): self.assertIn(why, weekly.private_parts(text, self.root))
        for text in (GOOD, "CI/CD에서 Node.js 24 캐시를 쓰는 방법", "pywebview와 Tauri 2의 차이", "TCP/IP 설정"):
            with self.subTest(text): self.assertEqual(weekly.private_parts(text, self.root), [])
        row = self.ask("moonshop의 결제 오류")
        self.assertEqual(row["questions"][0]["refused"], ["project_name"])
        claude = self.claude()
        self.assertEqual(self.refused("research_question_private", weekly.go, self.root, "jinho", claude, number=1, token=row["id"]).where, ["project_name"])
        self.refused("research_question_private", weekly.go, self.root, "jinho", claude, text="src/app.py 오류", token=row["id"])
        self.assertEqual(self.runs.seen, [])

    def test_a_used_up_limit_is_not_tried_again_and_two_in_a_row_advise_a_pause(self):
        row = self.ask(GOOD)
        limit = "!Claude usage limit reached"
        stopped = weekly.go(self.root, "jinho", self.claude(limit), number=1, token=row["id"])
        self.assertEqual((stopped["status"], stopped["error"], stopped["advice"], len(self.runs.seen)), ("waiting", "quota", None, 1))
        self.assertEqual([name.rsplit("/", 1)[-1] for name in stopped["files"]], ["report.md", "evidence.md", "answer.md"])
        self.assertIn("usage limit", (self.root / stopped["files"][2]).read_text(encoding="utf-8"))
        self.assertIsNotNone(weekly.go(self.root, "jinho", self.claude(limit), number=1, token=row["id"])["advice"])
        self.assertIsNone(weekly.go(self.root, "jinho", self.claude("끝", "뜻"), number=1, token=row["id"])["advice"])

    def test_a_limit_after_the_search_leaves_only_the_last_step_to_do(self):
        row = self.ask(GOOD, "다른 질문")
        stopped = weekly.go(self.root, "jinho", self.claude("끝", "!Claude usage limit reached"), number=1, token=row["id"])
        self.assertEqual((stopped["status"], stopped["error"], len(stopped["files"])), ("waiting", "quota", 2))
        self.refused("research_already_searched", weekly.go, self.root, "jinho", self.claude(), number=2, token=row["id"])
        done = weekly.go(self.root, "jinho", self.claude("뜻"), number=1, token=row["id"])
        self.assertEqual([seen["web"] for seen in self.runs.seen], [False])
        self.assertEqual(self.runs.seen[0]["files"][weekly.MATERIAL + "/report.md"], "보고서")
        self.assertEqual((done["status"], done["error"], len(done["files"])), ("done", None, 3))

    def test_names_that_are_not_ascii_words_stop_a_question_too(self):
        for name in ("비공개계획.md", "문서/내부 메모.txt", "src/my notes.md"):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text("글", encoding="utf-8")
        self.git("add", "-A")
        for text in ("비공개계획.md 오류를 해결하는 방법", "비공개계획.md의 오류", "내부 메모.txt를 읽는 법", "문서\\내부 메모.txt 오류", "my notes.md 오류",
                     unicodedata.normalize("NFD", "비공개계획.md 오류")):
            with self.subTest(text): self.assertEqual(weekly.private_parts(text, self.root), ["file_path"])
        self.assertEqual(weekly.private_parts("비공개 계획 문서를 쓰는 방법", self.root), [])

    def test_a_missing_report_leaves_what_the_ai_said_and_was_denied(self):
        row = self.ask(GOOD)
        claude = self.claude("쓰지 못했습니다 someone@example.org")
        self.runs.write, self.runs.denied = {"evidence.md": "근거"}, [{"tool_name": "Write", "tool_input": {"content": "길다"}}]
        failed = weekly.go(self.root, "jinho", claude, number=1, token=row["id"])
        self.assertEqual((failed["status"], failed["error"], failed["used"][-1]["denied"]), ("waiting", "report_missing", ["Write"]))
        self.assertEqual([name.rsplit("/", 1)[-1] for name in failed["files"]], ["evidence.md", "answer.md"])
        said = (self.root / failed["files"][1]).read_text(encoding="utf-8")
        self.assertIn("쓰지 못했습니다", said); self.assertNotIn("someone@example.org", said)
        done = weekly.go(self.root, "jinho", self.claude("끝", "뜻"), number=1, token=row["id"])
        self.assertEqual([name.rsplit("/", 1)[-1] for name in done["files"]], ["report.md", "evidence.md", "meaning.md"])

    def test_an_answer_of_another_shape_waits_for_nobody(self):
        self.assertEqual(weekly.ask(self.root, self.claude("모르겠습니다"), now=NOW)["error"], "answer_not_understood")
        later = NOW.replace(hour=10)
        self.assertEqual(weekly.ask(self.root, self.claude(answer()), now=later)["status"], "nothing")
        self.refused("research_nothing_waiting", weekly.skip, self.root, "jinho", "x")

    def test_only_one_round_runs_and_a_dead_one_does_not_block(self):
        with weekly._alone(self.root): self.refused("research_busy", weekly.ask, self.root, self.claude())
        (self.root / weekly.FOLDER / "running").write_text("999999999", encoding="utf-8")
        with patch("baton.research_weekly.process_alive", return_value=False): self.assertEqual(self.ask(GOOD)["status"], "waiting")

    def test_skills_settings_and_billing_stop_it_before_an_ai(self):
        self.gate.return_value = ["bad-skill"]
        self.refused("skills_not_approved", weekly.ask, self.root, self.claude())
        self.gate.return_value = []
        with patch("baton.research_weekly.disabled_ais", return_value={"claude"}): self.refused("research_ai_disabled", weekly.ask, self.root, self.claude())
        claude = self.claude()
        claude.delivery.check = lambda host: {"ok": False, "error": "billing_blocked"}
        self.refused("research_ai_billing_blocked", weekly.ask, self.root, claude)
        self.assertEqual(self.runs.seen, [])

    def test_the_command_shows_and_skips_without_an_ai(self):
        row = self.ask(GOOD)
        def told(*args):
            out = io.StringIO()
            with redirect_stdout(out): code = main(["research", *args], workspace=self.root)
            return code, json.loads(out.getvalue())
        self.assertEqual(told("show")[1]["rounds"][0]["questions"][0]["question"], GOOD)
        self.assertEqual(told("skip", "--round", row["id"], "--by", "jinho")[1]["status"], "skipped")
        code, error = told("go", "--round", row["id"], "--question", "1", "--by", "jinho")
        self.assertEqual((code, error["error"]), (2, "research_nothing_waiting"))
        self.assertTrue(error["message"])


if __name__ == "__main__":
    unittest.main()
