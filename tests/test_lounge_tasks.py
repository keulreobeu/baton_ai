"""LOUNGE-WORK-001 REQ-02: hand a Task to the queue, open the worker. No model is called and no window is opened."""
from __future__ import annotations

import json
import os
import threading
from datetime import date, timedelta
from unittest.mock import patch

from baton.lounge_server import classify
from baton.lounge_session import PRIVILEGED, READ, WRITE
from baton.lounge_tasks import PROMPTS, TaskDesk
from baton.managed import ManagedStore
from baton.lounge_work import STATE_DIR
from tests import test_lounge_server as server_tests, test_lounge_work as work_tests

BODY = {"goal": "오류 문구를 한국어로 바꾼다", "paths": "src/a.py\n", "checks": "python -m unittest tests.test_a\n", "ai": "claude", "reviewer": "codex",
        "assurance": "standard"}


class TaskDeskTests(work_tests.WorkCase):
    def setUp(self):
        super().setUp()
        self.desk = TaskDesk(self.work)
        self.root, self.id = self.project("한글 프로젝트")
        self.issued = []

    def preview(self, **body):
        return self.desk.preview(self.id, body, lambda *bound: self.issued.append(bound) or "token")

    def approved(self, **body):
        shown = self.preview(**body)
        return {**body, "task_id": shown["task"]["task_id"], "revision": shown["revision"]}, shown

    def prompt(self, name, text):
        folder = self.root / PROMPTS
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")

    def test_the_task_that_was_shown_is_registered_once(self):
        body, shown = self.approved(**BODY)
        self.assertFalse((self.root / ".local_runtime").exists())  # looking creates nothing
        results = []
        threads = [threading.Thread(target=lambda: results.append(self.desk.add(self.id, body))) for _ in range(4)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(30)
        self.assertEqual([r["body"]["state"] for r in results], ["READY"] * 4)
        store = ManagedStore(self.root / STATE_DIR, self.root)
        (row,) = store.tasks()
        task = store.get(row["id"])["task"]
        self.assertEqual((task["objective"], task["scope"]["allowed_paths"]), (BODY["goal"], ["src/a.py"]))
        self.assertEqual((shown["task"]["authors"], shown["task"]["reviewers"]), (task["execution"]["providers"], task["execution"]["review_providers"]))
        self.assertEqual(self.opened, [])  # registering starts nothing

    def test_a_prompt_file_that_changed_after_the_preview_is_not_registered(self):
        self.prompt("고치기.md", "# 고치기\n\n문구를 바꾼다.\n")
        body = {**BODY, "prompt": "고치기.md"}
        del body["goal"]
        self.assertEqual(self.desk.options(self.id)["prompts"], ["고치기.md"])
        ready, shown = self.approved(**body)
        self.assertEqual(shown["task"]["objective"], "# 고치기\n\n문구를 바꾼다.")
        self.prompt("고치기.md", "# 고치기\n\n모두 지운다.\n")
        self.refused("task_plan_changed", self.desk.add, self.id, ready)
        self.assertFalse((self.root / STATE_DIR).exists())

    def test_only_plain_files_directly_in_the_folder_are_prompts(self):
        self.prompt("a.md", "가")
        self.prompt("b.txt", "나")
        (self.root / PROMPTS / "sub").mkdir()
        (self.root / PROMPTS / "sub" / "c.md").write_text("다", encoding="utf-8")
        secret = self.tmp / "outside.md"
        secret.write_text("밖", encoding="utf-8")
        try: (self.root / PROMPTS / "link.md").symlink_to(secret)
        except OSError: pass  # links need a privilege on Windows
        self.assertEqual(self.desk.options(self.id)["prompts"], ["a.md"])
        for name in ("link.md", "sub/c.md", "../../outside.md", "b.txt"):
            with self.subTest(name=name):
                self.refused("prompt_not_found", lambda: self.preview(**{k: v for k, v in BODY.items() if k != "goal"}, prompt=name))
        self.prompt("big.md", "가" * 20000)
        self.refused("prompt_too_large", lambda: self.preview(**{k: v for k, v in BODY.items() if k != "goal"}, prompt="big.md"))

    def test_a_link_is_not_an_allowed_path(self):
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(self.root / "src"), str(self.root / "lnk"))
        else:
            (self.root / "lnk").symlink_to(self.root / "src", target_is_directory=True)
        for path in ("lnk", "lnk/a.py"):
            self.refused("task_path_is_link", lambda: self.preview(**{**BODY, "paths": path}))

    def test_what_is_refused(self):
        for code, change in (("task_goal_required", {"goal": " "}), ("task_goal_required", {"prompt": "a.md"}), ("task_paths_required", {"paths": "\n"}),
                             ("task_checks_required", {"checks": ""}), ("task_ai_required", {"ai": ""}), ("task_ai_required", {"role": "implement-local"}),
                             ("task_invalid", {"command": "x"}), ("task_invalid", {"goal": 3}), ("task_check_unreadable", {"checks": "python -m unittest 'x"}),
                             ("task_check_unreadable", {"checks": "python -m unittest tests\\a"}),
                             ("validation_command_not_allowed", {"checks": "rm -rf ."}), ("unsafe_payload", {"goal": "키는 sk-" + "a1" * 30}),
                             ("review_requires_another_provider", {"reviewer": "claude"})):
            with self.subTest(code=code, change=str(change)[:50]):
                self.refused(code, lambda: self.preview(**{**BODY, **change}))
        for path in ("../outside.py", "/etc/passwd", ".git/config"):
            with self.subTest(path=path), self.assertRaises(work_tests.SetupError):
                self.preview(**{**BODY, "paths": path})
        self.assertEqual(self.issued, [])

    def test_a_role_shows_and_approves_only_the_models_it_selects(self):
        with self.assertRaises(work_tests.SetupError) as missing: self.preview(**self.routed())
        self.assertEqual(missing.exception.code, "routing_support_missing")
        today = date.today()
        support = f'''# 지원 목록

```toml
schema = 1
[hosts.codex]
plan = "plus"
confirmed = "{today}"
expires = "{today + timedelta(days=9)}"
subscription_only = true
overages_disabled = true
normal_speed = true
quota_available = true
plus_astra_ack = true
[hosts.claude]
plan = "pro"
confirmed = "{today}"
expires = "{today + timedelta(days=9)}"
subscription_only = true
overages_disabled = true
normal_speed = true
quota_available = true
'''
        families = {(c["provider"], c["family"]) for c in self.choices()}
        for provider, family in sorted(families):
            if provider in ("codex", "claude"):
                support += f'''[[models]]
provider = "{provider}"
family = "{family}"
id = "{provider}-{family}-1"
released = "2026-01-01"
plans = ["{'plus' if provider == 'codex' else 'pro'}"]
efforts = ["low", "medium", "high", "xhigh", "max"]
status = "available"
'''
        (self.root / ".local_runtime").mkdir(exist_ok=True)
        (self.root / ".local_runtime" / "routing-support.md").write_text(support + "```\n", encoding="utf-8")
        body, shown = self.approved(**self.routed())
        used = {(row["provider"], row["model"]) for row in shown["task"]["authors"] + shown["task"]["reviewers"]}
        self.assertTrue(used)
        self.desk.add(self.id, body)
        store = ManagedStore(self.root / STATE_DIR, self.root)
        approved = store.get(body["task_id"])["task"]["execution"]["routing"]["approved"]
        self.assertEqual({tuple(value.split()[:2]) for value in approved}, used)

    def routed(self):
        return {**{key: BODY[key] for key in ("goal", "paths", "checks")}, "role": "implement-local"}

    def choices(self):
        from baton.routing import show
        return [row["choice"] for provider in ("codex", "claude") for row in show(self.root, provider, None, None)["roles"].values()]

    def worker(self, **body):
        return self.desk.worker_preview(self.id, body, lambda *bound: self.issued.append(bound) or "token")

    def test_the_worker_opens_only_after_a_confirmation_and_only_once(self):
        shown = self.worker(parallel=3)
        self.assertEqual((shown["worker"]["parallel"], shown["worker"]["queued"], self.opened), (3, 0, []))
        self.assertIn("claude", shown["worker"]["ais"])
        self.refused("worker_plan_changed", self.desk.start_worker, self.id, {"parallel": 2, "revision": shown["revision"]})
        self.desk.start_worker(self.id, {"parallel": 3, "revision": shown["revision"]})
        (argv, cwd, removed), = self.opened
        self.assertEqual((argv[-3:], cwd, removed), (["worker", "--parallel", "3"], str(self.root), ()))
        self.refused("worker_starting", lambda: self.worker(parallel=2))  # its window has not taken the lock yet
        self.desk._opened.clear()
        for count in (1, 5, "2", True, None):
            self.refused("worker_count_invalid", lambda: self.worker(parallel=count))

    def test_a_worker_that_runs_is_not_opened_again(self):
        shown = self.worker()
        with patch("baton.lounge_tasks.lock_held", return_value=True):
            self.refused("worker_already_running", self.worker)
            self.refused("worker_already_running", self.desk.start_worker, self.id, {"revision": shown["revision"]})
        self.assertEqual(self.opened, [])

    def test_both_need_an_approval_bound_to_what_was_shown(self):
        self.assertEqual(classify("POST", "/api/projects/x/task"), (PRIVILEGED, "add_task"))
        self.assertEqual(classify("POST", "/api/projects/x/worker"), (PRIVILEGED, "start_worker"))
        self.assertEqual(classify("POST", "/api/projects/x/task-preview"), (WRITE, "task_preview"))
        self.assertEqual(classify("GET", "/api/projects/x/task-options"), (READ, "task_options"))
        body, shown = self.approved(**BODY)
        action, target, revision = self.issued[0]
        self.assertEqual((action, target, revision), ("add_task", self.desk.target(self.registry.get(self.id), body), shown["revision"]))
        self.assertIsNone(self.desk.target(self.registry.get(self.id), BODY))  # without the name that was shown


class ApprovalOverHttpTests(server_tests.ServerCase):
    def test_a_lost_answer_repeats_the_first_result_and_no_approval_registers_nothing(self):
        root = self.tmp / "p"
        root.mkdir()
        for args in (("init", "-q"), ("-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "base")):
            work_tests.git(root, *args)
        browser = server_tests.Browser(self.port)
        proof = self.enter(browser)

        def call(path, body):
            status, _, payload = browser.request("POST", path, proof, body=body)
            return status, json.loads(payload)
        project = call("/api/projects", {"path": str(root)})[1]["project_id"]
        base = f"/api/projects/{project}"
        _, shown = call(base + "/task-preview", BODY)
        body = {**BODY, "task_id": shown["task"]["task_id"], "revision": shown["revision"]}
        self.assertEqual(call(base + "/task", body), (403, {"error": "confirmation_required"}))
        self.assertFalse((root / STATE_DIR).exists())
        body["confirmation"] = shown["confirmation"]
        first, again = call(base + "/task", body), call(base + "/task", body)
        self.assertEqual((first[0], first[1]["state"]), (200, "READY"))
        self.assertEqual(again, (200, {**first[1], "replayed": True}))
        self.assertEqual(len(ManagedStore(root / STATE_DIR, root).tasks()), 1)


if __name__ == "__main__":
    work_tests.unittest.main()
