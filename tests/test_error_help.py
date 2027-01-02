"""Errors of `baton` carry a Korean explanation (TASK-REALWORK-001). Temporary folders only; no model is called."""
from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from baton.cli import ERROR_HELP, error_help
from baton.contracts import HarnessError
from baton.managed_cli import main

CODES = {
    "skills_not_approved", "skills_unreadable", "skills_record_unreadable", "skill_answer_needs_window", "setup_needs_window", "lounge_not_included", "skill_path_required",
    "skill_changed_since_shown", "skill_exceptions_required", "skill_conflict", "skill_fetch_failed",
    "request_file_not_found", "request_file_unreadable", "invalid_json_file", "input_too_large", "unknown_task",
    "task_id_conflict", "task_not_ready", "task_cannot_resume", "worker_busy", "worker_still_alive",
    "recovery_confirmation_required", "execution_budget_exhausted", "dependency_not_completed", "dependency_not_merged",
    "validation_not_ready", "approval_requires_validated_result", "related_tests_required", "changes_since_validation",
    "state_directory_must_be_local_runtime", "invalid_input_or_storage",
    "group_not_for_baton", "group_branch_exists", "group_task_approved_with_group", "group_task_collected",
    "plan_field_not_allowed", "plan_paths_overlap", "plan_criterion_without_task",
    "context_outside_scope", "context_too_large", "review_requires_assurance", "git_settings_changed",
    "checks_confinement_unavailable", "checks_write_limit_changed",
    "model_notes_invalid", "model_notes_sensitive", "model_notes_repeated", "model_notes_too_large", "model_notes_draft_missing",
    "model_notes_draft_changed", "model_notes_draft_has_ratings", "model_notes_rating_model",
    "research_busy", "research_nothing_waiting", "research_questions_changed", "research_already_searched", "research_question_invalid",
    "research_question_private", "research_ai_disabled", "research_ai_billing_blocked", "research_ai_auth_not_confirmed",
    "research_ai_cli_not_found", "research_ai_cli_controls_unsupported",
}


class ErrorHelpTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def call(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(list(argv), workspace=self.root)
        return code, out.getvalue()

    def test_every_listed_code_has_a_korean_text(self):
        self.assertEqual(set(ERROR_HELP), CODES)
        for code in sorted(CODES):
            with self.subTest(code=code):
                self.assertRegex(error_help(code), "[가-힣]")

    def test_named_commands_exist(self):
        for name in sorted({n for text in ERROR_HELP.values() for n in re.findall(r"`baton ([a-z-]+)", text)}):
            with self.subTest(command=name), redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as stopped:
                main([name, "--help"], workspace=self.root)
            self.assertEqual(stopped.exception.code, 0)

    def test_finished_tasks_are_sent_to_status_first(self):
        for code in ("validation_not_ready", "approval_requires_validated_result"):
            with self.subTest(code=code):
                self.assertEqual(re.findall(r"`baton ([a-z-]+)", error_help(code))[0], "status")

    def test_unknown_code_adds_no_key(self):
        self.assertIsNone(error_help("no_such_code"))
        with patch("baton.managed_cli.ManagedStore", side_effect=HarnessError("no_such_code")):
            code, text = self.call("status")
        self.assertEqual((code, json.loads(text)), (2, {"status": "error", "error": "no_such_code"}))

    def test_unknown_task(self):
        code, text = self.call("status", "--task", "MISSING")
        self.assertEqual((code, json.loads(text)), (2, {
            "status": "error", "error": "unknown_task",
            "message": "그 이름의 Task가 없습니다. `baton tasks`로 등록된 이름을 확인해 주세요."}))
        self.assertIn("등록된 이름", text)  # readable as printed, not escaped

    def test_missing_request_file(self):
        code, text = self.call("create", "--request", str(self.root / "missing.json"))
        self.assertEqual((code, json.loads(text)), (2, {
            "status": "error", "error": "request_file_not_found",
            "message": "요청 파일을 찾을 수 없습니다. 파일 경로와 이름을 확인한 뒤 다시 실행해 주세요."}))

    def test_invalid_input_or_storage(self):
        with patch("baton.managed_cli.ManagedStore", side_effect=OSError):
            code, text = self.call("status")
        self.assertEqual((code, json.loads(text)), (2, {
            "status": "error", "error": "invalid_input_or_storage", "message": ERROR_HELP["invalid_input_or_storage"]}))

    def test_output_that_cannot_show_korean_gets_the_same_json_escaped(self):
        _, readable = self.call("status", "--task", "MISSING")
        raw = io.BytesIO()
        out = io.TextIOWrapper(raw, encoding="cp1252")
        with redirect_stdout(out):
            code = main(["status", "--task", "MISSING"], workspace=self.root)
        out.flush()
        text = raw.getvalue().decode("ascii")
        self.assertEqual(code, 2)
        self.assertIn("\\u", text)
        self.assertEqual(json.loads(text), json.loads(readable))


if __name__ == "__main__":
    unittest.main()
