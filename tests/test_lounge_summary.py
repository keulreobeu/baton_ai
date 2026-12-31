"""LOUNGE-WORK-001 AC-08: the summary on request. The delivery is a fake; no model is called."""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from baton.lounge_server import classify
from baton.lounge_session import PRIVILEGED, WRITE
from baton.lounge_summary import SHOWN, Summary
from tests import test_lounge_work as work_tests


class FakeDelivery:
    def __init__(self):
        self.ok, self.sent, self.reply = True, [], {"text": "먼저 T1을 결정하세요.", "error": None, "delivered": True}

    def check(self, host):
        return {"host": host, "ok": self.ok, "error": None if self.ok else "billing_blocked", "fingerprint": "f" if self.ok else None}

    def deliver(self, host, prompt, approved=None):
        self.sent.append((host, prompt, approved))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class SummaryTests(work_tests.WorkCase):
    def setUp(self):
        super().setUp()
        self.delivery, self.finished, self.issued = FakeDelivery(), [], []
        setup = SimpleNamespace(delivery=self.delivery, _attach=lambda *_: None, finish=lambda bound, result: self.finished.append(result))
        self.summary = Summary(self.work, setup)
        self.root, self.id = self.project("p")

    def preview(self):
        return self.summary.preview(self.id, {}, lambda *bound: self.issued.append(bound) or "token")

    def send(self, revision):
        started = self.summary.send(self.id, {"revision": revision}, "s", ("token",))
        for thread in self.summary.threads:
            thread.join(20)
        return started

    def test_only_what_was_shown_is_sent_and_only_after_the_click(self):
        self.task(self.root, "T1", "BLOCKED", reason="validation_failed", worktree_note="비밀 경로")
        self.task(self.root, "T2")
        self.task(self.root, "T3", "COMPLETED")
        shown = self.preview()
        self.assertEqual(self.delivery.sent, [])
        for part in ("T1", "validation_failed", "목표 T1", "T2"):
            self.assertIn(part, shown["prompt"])
        for part in ("T3", str(self.root), "비밀 경로", "src/a.py"):
            self.assertNotIn(part, shown["prompt"])
        self.assertEqual(self.send(shown["revision"])["status"], 202)
        self.assertEqual(self.delivery.sent, [("claude", shown["prompt"], "f")])
        self.assertEqual(self.finished[0]["body"], {"text": "먼저 T1을 결정하세요.", "error": None, "delivered": True})
        self.refused("summary_changed", self.summary.send, self.id, {"revision": shown["revision"]})  # one approval, one call

    def test_a_changed_page_is_not_sent(self):
        store = self.task(self.root, "T1", "BLOCKED", reason="validation_failed")
        shown = self.preview()
        store.control("T1", "cancel")
        self.task(self.root, "T2")
        self.refused("summary_changed", self.summary.send, self.id, {"revision": shown["revision"]})
        self.assertEqual(self.delivery.sent, [])

    def test_a_refused_check_gives_no_approval_and_nothing_to_say_needs_no_model(self):
        self.refused("summary_nothing", self.preview)
        self.task(self.root, "T1", "BLOCKED")
        self.delivery.ok = False
        self.assertNotIn("confirmation", self.preview())
        self.assertEqual(self.issued, [])
        self.summary.setup.delivery = None
        self.refused("ai_delivery_not_configured", self.preview)

    def test_an_ai_that_the_project_switched_off_is_not_asked(self):
        self.task(self.root, "T1", "BLOCKED")
        shown = self.preview()
        with patch("baton.lounge_summary.disabled_ais", return_value={"claude"}):
            self.refused("summary_ai_disabled", self.preview)
            self.refused("summary_ai_disabled", self.summary.send, self.id, {"revision": shown["revision"]})
        self.assertEqual(self.delivery.sent, [])

    def test_a_failure_ends_with_a_fixed_code(self):
        self.task(self.root, "T1", "BLOCKED")
        self.delivery.reply = RuntimeError("secret detail")
        self.send(self.preview()["revision"])
        self.assertEqual(self.finished[0]["body"], {"text": None, "error": "internal_error", "delivered": False})
        self.delivery.reply = {"text": "가" * 5000, "error": None, "delivered": True}
        self.send(self.preview()["revision"])
        self.assertEqual(len(self.finished[1]["body"]["text"]), 2000)

    def test_a_long_list_is_cut_and_says_so(self):
        for n in range(SHOWN + 2):
            self.task(self.root, f"T{n}")
        self.assertIn("나머지 2건은 넣지 않았다", self.preview()["prompt"])

    def test_sending_needs_an_approval(self):
        self.assertEqual(classify("POST", "/api/projects/x/summary"), (PRIVILEGED, "summary"))
        self.assertEqual(classify("POST", "/api/projects/x/summary-preview"), (WRITE, "summary_preview"))


if __name__ == "__main__":
    unittest.main()
