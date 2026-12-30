"""The one-time Jipdam import. No network, no OS key store."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

try:
    import cryptography  # noqa: F401
except ImportError:
    raise unittest.SkipTest("the credentials extra is not installed") from None

from baton.credential_import import _rows, import_jipdam
from baton.credential_vault import CredentialVault, CredentialVaultError

real_connect = sqlite3.connect
SECRET = "synthetic-secret-value-0001"
LEDGER = "gms-budget.sqlite3"


class Keys:
    def __init__(self, value=None):
        self.value = value

    def read(self):
        return self.value

    def write(self, value):
        self.value = value

    def delete(self):
        self.value = None


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def vault(self, name="baton", keys=None):
        (self.root / name).mkdir(exist_ok=True)
        return CredentialVault(self.root / name / "credentials.sqlite3", keys if keys is not None else Keys())

    def seeded(self, vault):
        folder = vault.create_folder("GMS")
        return vault.add_credential(folder_id=folder["id"], provider_id="gms", alias="gms", api_key=SECRET)["id"]


class ImportTests(Base):
    def setUp(self):
        super().setUp()
        self.old_keys = Keys()
        self.old = self.vault("jipdam", self.old_keys)
        self.credential = self.seeded(self.old)
        self.old.path.with_name(LEDGER).write_bytes(b"earlier spending record")
        self.new_keys = Keys()
        self.target = self.root / "baton" / "credentials.sqlite3"

    def run_import(self):
        return import_jipdam(source=self.old.path, target=self.target,
                             source_keys=self.old_keys, target_keys=self.new_keys)

    def test_keys_keep_their_ids_and_decrypt_in_baton(self):
        result = self.run_import()
        self.assertEqual((result["folders"], result["credentials"]), (1, 1))
        self.assertEqual(CredentialVault(self.target, self.new_keys).get_secret(self.credential), SECRET)

    def test_result_holds_counts_only(self):
        self.assertEqual(self.run_import(), {"imported": True, "folders": 1, "credentials": 1})

    def test_original_and_every_spending_record_are_left_alone(self):
        self.target.parent.mkdir()
        self.target.with_name(LEDGER).write_bytes(b"baton record")
        before = self.old.path.read_bytes()
        self.run_import()
        self.assertEqual(self.old.path.read_bytes(), before)
        self.assertEqual(self.old.path.with_name(LEDGER).read_bytes(), b"earlier spending record")
        self.assertEqual(self.target.with_name(LEDGER).read_bytes(), b"baton record")

    def test_refuses_to_overwrite_existing_baton_data(self):
        existing = self.vault("baton", self.new_keys)
        kept = self.seeded(existing)
        key = self.new_keys.value
        with self.assertRaises(CredentialVaultError):
            self.run_import()
        self.assertEqual(self.new_keys.value, key)
        self.assertEqual(existing.get_secret(kept), SECRET)

    def test_empty_baton_vault_created_by_opening_the_page_is_replaced(self):
        self.vault("baton", self.new_keys).list_state()
        self.run_import()
        self.assertEqual(CredentialVault(self.target, self.new_keys).get_secret(self.credential), SECRET)

    def test_wrong_key_changes_nothing(self):
        self.old_keys.value = b"\0" * 32
        with self.assertRaises(CredentialVaultError):
            self.run_import()
        self.assertIsNone(self.new_keys.value)
        self.assertFalse(self.target.exists())
        self.assertEqual(sorted(p.name for p in self.target.parent.glob(".import-*")) if self.target.parent.exists() else [], [])

    def test_locked_baton_vault_stops_the_guard(self):
        path = self.root / "locked.sqlite3"
        holder = sqlite3.connect(path, isolation_level=None)
        self.addCleanup(holder.close)
        holder.execute("CREATE TABLE credentials(id TEXT)")
        holder.execute("BEGIN EXCLUSIVE")
        with patch("sqlite3.connect", lambda *a, **k: real_connect(*a, **{**k, "timeout": 0})):
            with self.assertRaises(sqlite3.OperationalError):
                _rows(path, "SELECT COUNT(*) FROM credentials")

    def test_missing_source_is_reported(self):
        with self.assertRaises(CredentialVaultError):
            import_jipdam(source=self.root / "missing.sqlite3", target=self.target,
                          source_keys=self.old_keys, target_keys=self.new_keys)


if __name__ == "__main__":
    unittest.main()
