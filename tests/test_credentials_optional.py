"""Base installs work without `cryptography`, and Tasks saved for the removed GMS provider stay safe (VAULT-001)."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from baton import managed_cli
from baton.contracts import HarnessError, encode
from baton.execution import MockProvider
from baton.isolation import git
from baton.managed import ManagedStore, validate
from baton.orchestrator import Orchestrator

CHECK = "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n"


class CredentialsOptionalTests(unittest.TestCase):
    def run_cli(self, *argv, modules=()):
        out, error = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as folder, patch.dict(sys.modules, {name: None for name in modules}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(error):
            code = managed_cli.main(list(argv), workspace=Path(folder))
        return code, out.getvalue(), error.getvalue()

    def test_credentials_commands_report_the_missing_extra(self):
        for command in ("credentials", "credentials-import"):
            code, _, error = self.run_cli(command, modules=("baton.credential_vault",))
            self.assertEqual((code, json.loads(error)), (2, {"error": "credentials_extra_required"}))

    def test_the_list_works_without_the_extra(self):
        code, out, _ = self.run_cli("credentials-list", modules=("baton.credential_vault", "cryptography"))
        self.assertEqual((code, json.loads(out)), (0, {"status": "ok", "total": 0, "keys": []}))

    def test_no_option_or_command_reaches_a_paid_provider(self):
        for argv in (["--enable-gms", "providers"], ["--gms-port", "8786", "providers"], ["codex-gms-check"],
                     ["provider", "--task", "T", "--name", "gms"]):
            with self.assertRaises(SystemExit) as stopped:
                self.run_cli(*argv)
            self.assertEqual(stopped.exception.code, 2)


class SavedTaskTests(unittest.TestCase):
    def test_settings_that_switched_gms_off_still_work(self):
        (self.root / "tooling").mkdir()
        (self.root / "tooling/baton-adapters.json").write_text('{"disabled_ais": ["gms"]}', encoding="utf-8")
        self.saved(preferred_provider="mock")
        self.assertEqual(self.run_task()["state"], "REVIEW_REQUIRED")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        git(self.root, "init")
        git(self.root, "config", "user.email", "offline@example.invalid")
        git(self.root, "config", "user.name", "Offline test")
        (self.root / "tests").mkdir()
        (self.root / "tests/test_value.py").write_text(CHECK, encoding="utf-8")
        (self.root / ".gitignore").write_text(".local_runtime/\n", encoding="utf-8")
        git(self.root, "add", ".")
        git(self.root, "commit", "-m", "offline fixture")
        self.store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)
        self.store.create({"task_id": "TASK-ONE", "objective": "Offline fixture", "acceptance_criteria": ["AC1"],
                           "scope": {"allowed_paths": ["tests"], "forbidden_paths": []},
                           "validation": [{"argv": ["python", "-m", "unittest", "discover", "-s", "tests"], "acs": ["AC1"]}],
                           "execution": {"preferred_provider": "mock", "allow_fallback": True,
                                         "timeout_seconds": 30, "total_timeout_seconds": 120}})
        self.saved(preferred_provider="gms", fallback_provider="mock")

    def saved(self, **execution):
        """What an earlier version left in the store."""
        body = self.store.get("TASK-ONE")["task"]; body["execution"].update(execution)
        with self.store.tx() as c: c.execute("UPDATE managed_tasks SET body=? WHERE id='TASK-ONE'", (encode(body),))

    def run_task(self):
        return Orchestrator(self.store, {"mock": MockProvider()}).run("TASK-ONE")

    def test_a_saved_task_stops_and_is_not_handed_to_another_ai(self):
        self.assertEqual(self.store.get("TASK-ONE")["task"]["execution"]["preferred_provider"], "gms")
        self.assertEqual(len(self.store.tasks()), 1)
        result = self.run_task()
        self.assertEqual((result["state"], result["result"]["reason"], result["result"]["blocked_provider"]), ("BLOCKED", "provider_removed", "gms"))
        self.assertNotIn("provider", result["result"]); self.assertEqual(result["attempt"], 0)  # no try is used up
        self.store.configure("TASK-ONE", provider="mock"); self.store.ready("TASK-ONE")  # a person picks another AI
        self.assertEqual(self.run_task()["state"], "REVIEW_REQUIRED")

    def test_a_saved_fallback_is_never_used_and_the_task_stays_editable(self):
        self.saved(preferred_provider="mock", fallback_provider="gms", mock_outcomes=["quota"])
        result = self.run_task()
        self.assertEqual((result["state"], result["result"]["reason"]), ("WAITING_FOR_PROVIDER", "fallback_provider_disabled"))
        body = self.store.get("TASK-ONE")["task"]
        self.assertEqual(validate(body, self.root, saved=True)["execution"]["fallback_provider"], "gms")
        with self.assertRaisesRegex(HarnessError, "unsupported_provider"): self.store.create({**body, "task_id": "TASK-NEW"})

    def test_uncertain_failure_requires_operator_review(self):
        with self.store.tx() as c:
            c.execute("UPDATE managed_tasks SET state='WAITING_FOR_PROVIDER',result=? WHERE id='TASK-ONE'",
                      (encode({"reason": "uncertain", "provider": "gms", "uncertain_dispatch": True}),))
        with self.assertRaisesRegex(HarnessError, "uncertain_dispatch_requires_review"):
            self.store.ready("TASK-ONE")
        self.assertTrue(self.store.get("TASK-ONE")["result"]["uncertain_dispatch"])
        self.assertEqual(self.store.ready("TASK-ONE", recover=True)["state"], "READY")
        self.assertEqual(self.run_task()["result"]["reason"], "provider_removed")


if __name__ == "__main__":
    unittest.main()
