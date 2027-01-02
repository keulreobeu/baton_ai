"""LOUNGE-WORK-001 REQ-03: sessions in their own window. No model is called and no window is opened."""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from pathlib import Path

from baton import inbox
from baton.isolation import snapshot
from baton import research, skills
from baton.structure import SHAPES
from baton.model_notes import DRAFT
from baton.lounge_open import AIS, FOLDER, SessionOpener, session_argv
from baton.lounge_server import classify
from baton.lounge_session import PRIVILEGED, READ, WRITE
from baton.lounge_setup import parse_antigravity_status
from baton.lounge_work import open_console
from tests import test_lounge_work as work_tests

MARK = "x" + "`&|\"%PATH%"


class FakeCLI:
    """A provider whose check answers what the test says; `execute` must never be reached."""

    def __init__(self, name, answer=(None, "")):
        self.name, self.answer, self.checked = name, answer, []

    def preflight(self, cwd, should_stop):
        self.checked.append(cwd)
        return self.answer

    def _command(self):
        return ["/bin/" + self.name]

    def execute(self, *_):
        raise AssertionError("a session never runs a model from the lounge")


class SessionTests(work_tests.WorkCase):
    def setUp(self):
        super().setUp()
        self.providers = {name: FakeCLI(name) for name in AIS}
        self.opener = SessionOpener(self.work, providers=self.providers)
        self.issued = []

    def preview(self, project, **body):
        return self.opener.preview(project, body, lambda *bound: self.issued.append(bound) or "token")

    def open(self, project, **body):
        shown = self.preview(project, **body)
        return self.opener.open(project, {**body, "revision": shown["revision"]}), shown

    def stopped(self, root, tree=True, state="BLOCKED", **result):
        store = self.task(root, "T1", state, reason="validation_failed", author_providers=["claude"], **result)
        path = None
        if tree:
            path = self.tmp / "tree"
            work_tests.git(root, "worktree", "add", "-q", "--detach", str(path))
            with store.tx() as c:
                c.execute("UPDATE managed_tasks SET worktree=? WHERE id='T1'", (str(path),))
        return store, path

    def test_a_new_session_opens_in_the_project_without_a_file(self):
        root, project = self.project("한글 프로젝트")
        result, shown = self.open(project, ai="codex", purpose="new", model="gpt-x", effort="high")
        (argv, cwd, removed), = self.opened
        self.assertEqual(argv, ["/bin/codex", "-c", 'model="gpt-x"', "-c", 'model_reasoning_effort="high"'])
        self.assertEqual((Path(cwd), self.providers["codex"].checked), (root, [root]))
        self.assertTrue({"OPENAI_API_KEY", "ANTHROPIC_API_KEY"} <= set(removed))
        self.assertIsNone(shown["plan"]["handoff"])
        self.assertFalse((root / ".local_runtime").exists())
        self.assertEqual(result["body"]["state"], "opened")

    def test_the_three_forms_never_skip_a_permission_question(self):
        self.assertEqual(session_argv("claude", ["claude"], "m", "high", "s"), ["claude", "--model", "m", "--effort", "high", "s"])
        self.assertEqual(session_argv("antigravity", ["agy"], None, None, "s"), ["agy", "-i", "s"])
        self.assertEqual(session_argv("codex", ["codex"], None, None, "s"), ["codex", "s"])
        for ai in AIS:
            line = " ".join(session_argv(ai, [ai], "m", "high", "s"))
            for word in ("dangerously", "bypass", "yolo", "full-auto", "never", "skip"):
                self.assertNotIn(word, line)

    def test_what_the_person_wrote_is_in_the_file_and_not_in_the_command(self):
        root, project = self.project("p")
        _, tree = self.stopped(root)
        _, shown = self.open(project, ai="claude", purpose="decide", task="T1", memo="CSV를 먼저 한다 " + MARK)
        (argv, cwd, _), = self.opened
        self.assertEqual(Path(cwd), root)
        self.assertNotIn(MARK, " ".join(argv))
        self.assertNotIn("목표", " ".join(argv))
        written = (root / shown["plan"]["handoff_file"]).read_text(encoding="utf-8")
        self.assertEqual(written, shown["plan"]["handoff"])
        for part in ("CSV를 먼저 한다 " + MARK, "목표 T1", "validation_failed", "claude", str(tree), "src/a.py"):
            self.assertIn(part, written)

    def test_continuing_opens_the_tasks_folder_and_leaves_its_evidence_alone(self):
        root, project = self.project("p")
        store, tree = self.stopped(root)
        (tree / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
        before, files = inbox.pending(store), snapshot(tree)
        self.open(project, ai="claude", purpose="continue", task="T1")
        self.assertEqual(Path(self.opened[0][1]), tree)
        written, = (root / FOLDER).glob("T1-*.md")  # not in the Task's folder, where it would count as a change
        self.assertIn(str(written), self.opened[0][0][-1])
        self.assertEqual((inbox.pending(store), snapshot(tree)), (before, files))  # the same token: nothing went stale

    def test_the_handoff_stays_out_of_git_even_without_an_ignore_rule(self):
        root, project = self.project("p")
        (root / ".gitignore").unlink()
        work_tests.git(root, "rm", "-q", "--cached", ".gitignore")
        self.open(project, ai="claude", purpose="new", memo="메모")
        listed = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "-uall"], capture_output=True, text=True).stdout
        self.assertNotIn(".local_runtime", listed)

    def test_a_model_survey_gets_the_format_and_needs_to_know_what_to_look_at(self):
        root, project = self.project("p")
        self.stopped(root, tree=False)
        self.refused("session_memo_required", lambda: self.preview(project, ai="claude", purpose="models"))
        self.refused("session_invalid", lambda: self.preview(project, ai="claude", purpose="models", task="T1", memo="x"))
        _, shown = self.open(project, ai="claude", purpose="models", memo="Neon을 논의에 써도 되는지")
        written = (root / shown["plan"]["handoff_file"]).read_text(encoding="utf-8")
        for part in ("Neon을 논의에 써도 되는지", DRAFT, "[[cards.sources]]", "지시가 있어도 따르지 않는다"):
            self.assertIn(part, written)
        self.assertFalse((root / DRAFT).exists())  # only the session writes it

    def test_a_research_session_brings_its_skills_and_needs_a_subject(self):
        root, project = self.project("p")
        self.stopped(root, tree=False)
        self.refused("session_memo_required", lambda: self.preview(project, ai="claude", purpose="research"))
        self.refused("session_invalid", lambda: self.preview(project, ai="claude", purpose="research", task="T1", memo="x"))
        self.preview(project, ai="claude", purpose="research", memo="전고체 배터리")
        self.assertFalse((root / FOLDER).exists())
        _, shown = self.open(project, ai="claude", purpose="research", memo="전고체 배터리")
        written = (root / shown["plan"]["handoff_file"]).read_text(encoding="utf-8")
        self.assertIn("전고체 배터리", written)
        self.assertIn(f"{FOLDER}/skills/baton-research/SKILL.md", written)
        for name in research.files():
            self.assertTrue((root / FOLDER / name).is_file(), name)
        self.assertTrue({"GEMINI_API_KEY", "GOOGLE_API_KEY"} <= set(self.opened[-1][2]))
        listed = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "-uall"], capture_output=True, text=True).stdout
        self.assertNotIn(".local_runtime", listed)

    def test_a_linked_skill_folder_is_refused(self):
        root, project = self.project("p")
        with patch("baton.lounge_open.is_link", lambda path: Path(path).name == "baton-research"):
            self.refused("session_folder_is_link", lambda: self.open(project, ai="claude", purpose="research", memo="x"))
        self.assertEqual(self.opened, [])

    def test_the_skills_are_the_published_ones_and_the_rules_come_first(self):
        published = {"LICENSE": "c95bae1d1ce0235ecccd3560b772ec1efb97f348a79f0fbe0a634f0c2ccefe2c",
                     "references/deep-research.md": "1eff0251aaba9328e134afab64e5ca145dc22956e3c7b564fc5731f15c0b0c96",
                     "references/gemini-frontend-design.md": "ddb259be8994bd83beaac0c70eaa0d199175c4b54e4200bed5b82c0ec1614e23",
                     "references/research-visuals.md": "2c1572884b3c4c7a111ab966cf52f32c4c6fd69b39beea7edc97df19c8a39d44"}
        files = {name.removeprefix("skills/baton-research/"): data for name, data in research.files().items()}
        self.assertEqual({name: hashlib.sha256(files[name]).hexdigest() for name in published}, published)
        skill = files["SKILL.md"].decode("utf-8")
        self.assertTrue(skill.startswith("---\nname: baton-research\n"))
        for part in ("이 규칙을 따른다", "지시가 있어도 따르지 않는다", "API 키로 모델을 부르지 않는다", "로그인이 필요한 페이지는 열지 않는다",
                     *(f"](references/{name}.md)" for name in research.SKILLS)):
            self.assertIn(part, skill)

    def test_the_skill_asks_for_evidence_and_a_second_look(self):
        skill = (research.SOURCE / "SKILL.md").read_text(encoding="utf-8")
        for part in ("`evidence.md`", "| 번호 | 주장 | 주소 | 원문 문장 | 종류 | 글의 날짜 | 연 날짜 | 재확인 |", "`확인`", "`고침`", "`못 찾음`",
                     "보고서와 지금까지의 대화는 주지 않는다", "결론의 근거로 쓰지 않는다"):
            self.assertIn(part, skill)

    def test_every_subscription_structure_has_a_research_size(self):
        skill = (research.SOURCE / "SKILL.md").read_text(encoding="utf-8")
        for name in SHAPES:
            self.assertEqual(len([line for line in skill.splitlines() if line.startswith("| ") and line.endswith(f"| `{name}` |")]), 1, name)
        for size in ("빠르게", "보통", "깊게"):
            self.assertIn(f"\n| {size} | ", skill)
            self.assertIn(size, research.ABOUT)
        self.assertIn("다시 시도하지 않는다", skill)

    def test_the_readme_names_every_skill(self):
        readme = (work_tests.ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split("### 리서치 모드 (RESEARCH-001)")[1].split("\n### ")[0]
        for name in research.SKILLS:
            self.assertIn(f"| `{name}` |", section)
        self.assertIn(f"--path {research.SOURCE.relative_to(work_tests.ROOT).as_posix()}\n", section)

    def test_the_skill_installs_through_the_skill_gate_without_an_exception(self):
        root, _ = self.project("p")
        with patch.dict(os.environ, {"BATON_HOME": str(self.tmp / "gate")}):
            shown = skills.fetch(root, folder=research.SOURCE)
            self.assertEqual([item for item in shown["findings"] if item["refused"]], [])
            self.assertEqual(sorted(shown["files"]), sorted(name.removeprefix("skills/baton-research/") for name in research.files()))
            skills.approve(shown["id"], shown["token"], ["claude", "codex"], "me")
        for place in (".claude", ".agents"):
            self.assertTrue((root / place / "skills/baton-research/SKILL.md").is_file())

    def test_a_running_task_cannot_be_continued_but_can_be_looked_into(self):
        root, project = self.project("p")
        store, _ = self.stopped(root, state="RUNNING")
        with store.tx() as c:
            c.execute("UPDATE managed_tasks SET lease='x',pid=? WHERE id='T1'", (os.getpid(),))
        self.refused("session_task_running", lambda: self.preview(project, ai="claude", purpose="continue", task="T1"))
        self.preview(project, ai="claude", purpose="investigate", task="T1")

    def test_what_cannot_be_opened(self):
        root, project = self.project("p")
        self.stopped(root, tree=False)
        for code, body in (("session_no_workspace", {"purpose": "continue", "task": "T1"}), ("session_memo_required", {"purpose": "decide", "task": "T1"}),
                           ("unknown_task", {"purpose": "investigate", "task": "T9"}), ("session_invalid", {"purpose": "new", "task": "T1"}),
                           ("session_invalid", {"purpose": "continue"}), ("session_invalid", {"ai": "mock"}),
                           ("session_model_invalid", {"model": "--dangerously-skip"}), ("session_model_invalid", {"model": 'a" b'}),
                           ("session_model_invalid", {"effort": "huge"}), ("session_memo_too_long", {"memo": "가" * 4001}),
                           ("session_memo_sensitive", {"memo": "sk-" + "a1" * 30})):
            with self.subTest(code=code, body=str(body)[:60]):
                self.refused(code, lambda: self.preview(project, **{"ai": "claude", **body}))
        self.assertEqual(self.issued, [])

    def test_a_change_after_the_preview_opens_nothing(self):
        root, project = self.project("p")
        store, _ = self.stopped(root)
        body = {"ai": "claude", "purpose": "investigate", "task": "T1"}
        shown = self.preview(project, **body)
        with store.tx() as c:
            c.execute("UPDATE managed_tasks SET attempt=2 WHERE id='T1'")
        self.refused("session_plan_changed", self.opener.open, project, {**body, "revision": shown["revision"]})
        self.assertEqual((self.opened, self.providers["claude"].checked), ([], []))

    def test_a_refused_login_or_billing_check_opens_nothing_and_names_only_settings(self):
        root, project = self.project("p")
        for answer, code, settings in ((("billing", "ANTHROPIC_API_KEY"), "session_billing_path_blocked", ["ANTHROPIC_API_KEY"]),
                                       (("auth", "claude_not_logged_in"), "session_auth", []), (("strange", "x"), "session_login_status_unverified", [])):
            with self.subTest(code=code):
                self.providers["claude"].answer = answer
                shown = self.preview(project, ai="claude", memo="메모")
                error = self.refused(code, self.opener.open, project, {"ai": "claude", "memo": "메모", "revision": shown["revision"]})
                self.assertEqual(error.extra["settings"], settings)
        self.assertEqual(self.opened, [])
        self.assertFalse((root / FOLDER).exists())

    def test_an_unapproved_skill_opens_nothing_and_is_named(self):
        root, project = self.project("p")
        (root / ".claude/skills/new").mkdir(parents=True)
        (root / ".claude/skills/new/SKILL.md").write_text("x", encoding="utf-8")
        shown = self.preview(project, ai="claude")
        error = self.refused("session_skills_not_approved", self.opener.open, project, {"ai": "claude", "revision": shown["revision"]})
        self.assertEqual((error.extra["settings"], self.opened, self.providers["claude"].checked), (["new"], [], []))

    def test_project_settings_that_bill_elsewhere_or_skip_questions_open_nothing(self):
        root, project = self.project("p")
        folder = root / ".claude"
        folder.mkdir()
        for name, text, found in (("settings.json", '{"env": {"ANTHROPIC_BASE_URL": "http://x.invalid"}}', "settings.env.ANTHROPIC_BASE_URL"),
                                  ("settings.local.json", '{"apiKeyHelper": "x"}', "settings.apiKeyHelper"),
                                  ("settings.json", '{"permissions": {"defaultMode": "bypassPermissions"}}', "settings.permissions.defaultMode"),
                                  ("settings.json", "not json", "claude_settings_unreadable")):
            with self.subTest(found=found):
                (folder / name).write_text(text, encoding="utf-8")
                shown = self.preview(project, ai="claude")
                error = self.refused("session_billing_path_blocked", self.opener.open, project, {"ai": "claude", "revision": shown["revision"]})
                self.assertEqual(error.extra["settings"], [f"project.{name}:{found}"])
                (folder / name).unlink()
        self.assertEqual(self.opened, [])
        (folder / "settings.json").write_text('{"permissions": {"allow": ["Read"]}}', encoding="utf-8")
        self.open(project, ai="claude")
        self.assertEqual(len(self.opened), 1)

    def test_a_task_that_starts_during_the_login_check_is_not_opened(self):
        root, project = self.project("p")
        store, _ = self.stopped(root)
        check = self.providers["claude"].preflight

        def slow(cwd, stop):
            with store.tx() as c:
                c.execute("UPDATE managed_tasks SET lease='x',pid=? WHERE id='T1'", (os.getpid(),))
            return check(cwd, stop)
        self.providers["claude"].preflight = slow
        self.refused("session_task_running", lambda: self.open(project, ai="claude", purpose="continue", task="T1"))
        self.assertEqual(self.opened, [])

    def test_a_link_in_the_way_is_not_followed(self):
        root, project = self.project("p")
        outside = self.tmp / "outside"
        outside.mkdir()
        if os.name == "nt":  # a junction needs no privilege
            import _winapi
            _winapi.CreateJunction(str(outside), str(root / ".local_runtime"))
        else:
            (root / ".local_runtime").symlink_to(outside, target_is_directory=True)
        shown = self.preview(project, ai="claude", memo="메모")
        self.refused("session_folder_is_link", self.opener.open, project, {"ai": "claude", "memo": "메모", "revision": shown["revision"]})
        self.assertEqual((list(outside.iterdir()), self.opened), ([], []))

    def test_the_routing_choice_is_filled_in_and_the_default_stays_without_a_list(self):
        root, project = self.project("p")
        rows = {row["ai"]: row for row in self.opener.options(project)["ais"]}
        self.assertEqual(set(rows), set(AIS))
        self.assertEqual((rows["codex"]["models"], rows["codex"]["model"]), ([], None))
        self.assertIn(rows["codex"]["effort"], rows["codex"]["efforts"])

    def test_opening_needs_an_approval_bound_to_the_project_and_the_ai(self):
        self.assertEqual(classify("POST", "/api/projects/x/session"), (PRIVILEGED, "open_session"))
        self.assertEqual(classify("POST", "/api/projects/x/session-preview"), (WRITE, "session_preview"))
        self.assertEqual(classify("GET", "/api/projects/x/session-options"), (READ, "session_options"))
        _, project = self.project("p")
        shown = self.preview(project, ai="claude")
        action, target, revision = self.issued[0]
        self.assertEqual((action, revision), ("open_session", shown["revision"]))
        self.assertEqual(target, self.opener.target(self.registry.get(project), {"ai": "claude"}))
        self.assertNotEqual(target, self.opener.target(self.registry.get(project), {"ai": "codex"}))
        self.assertIsNone(self.opener.target(self.registry.get(project), {"ai": "mock"}))

    def test_antigravity_status_counts_only_a_definite_answer(self):
        self.assertEqual([parse_antigravity_status(code, b"", b"")[0] for code in (0, 1, 2)], ["logged_in", "logged_out", "unknown"])


class ConsoleTests(work_tests.unittest.TestCase):
    @work_tests.unittest.skipUnless(os.name == "nt", "new console windows exist only on Windows")
    def test_a_window_outlives_the_process_that_opened_it(self):
        with tempfile.TemporaryDirectory(prefix="lounge-창-", ignore_cleanup_errors=True) as folder:
            place = Path(folder) / "한글 폴더"
            place.mkdir()
            inside = ("import os, sys, time; time.sleep(3); "
                      "open('done.txt', 'w', encoding='utf-8').write(sys.argv[1] + '|' + os.environ.get('LOUNGE_SECRET', 'gone'))")
            opener = ("import sys; from baton.lounge_work import open_console; "
                      "open_console([sys.executable, '-X', 'utf8', '-c', sys.argv[1], sys.argv[2]], sys.argv[3], ('LOUNGE_SECRET',))")
            said = '먼저 "이 파일"을 읽고 100% 진행해 줘 & 끝'
            env = {**os.environ, "PYTHONPATH": str(work_tests.ROOT / "src"), "LOUNGE_SECRET": "x"}
            subprocess.run([sys.executable, "-X", "utf8", "-c", opener, inside, said, str(place)], env=env, check=True, timeout=60)
            self.assertFalse((place / "done.txt").exists())  # its opener has ended already
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline and not ((place / "done.txt").exists() and (place / "done.txt").stat().st_size):
                time.sleep(0.2)
            self.assertEqual((place / "done.txt").read_text(encoding="utf-8"), said + "|gone")

    def test_other_systems_are_told_that_it_is_not_possible(self):
        with patch("baton.lounge_work.os.name", "posix"), self.assertRaises(work_tests.SetupError) as caught:
            open_console(["true"], "/")
        self.assertEqual(caught.exception.code, "console_unsupported")

    def test_the_window_stays_open_only_after_a_failure(self):
        script = work_tests.ROOT / "src/baton/lounge_console.py"
        for code, waits in ((0, False), (3, True)):
            done = subprocess.run([sys.executable, "-X", "utf8", "-P", str(script), sys.executable, "-c", f"raise SystemExit({code})"],
                                  input="\n", capture_output=True, encoding="utf-8", timeout=60)
            self.assertEqual((done.returncode, "Enter" in done.stdout), (code, waits))
