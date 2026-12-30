"""Agents learn which API keys are registered, by name only (VAULT-001 REQ-01, REQ-03). No OS key store, no network."""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import sqlite3
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from baton import credential_registry as registry
from baton import managed_cli, memory_mcp
from baton.contracts import HarnessError, safe
from baton.execution import MockProvider, redact
from baton.isolation import git, pack_context
from baton.managed import ManagedStore
from baton.orchestrator import Orchestrator
from baton.runtime import _fits_command_line
from baton.subscription import billing_findings, strip_env

try:
    from baton.credential_vault import CredentialVault
except ImportError:
    CredentialVault = None

SECRET = "synthetic-secret-value-0001"
TASK = {"objective": "x", "acceptance_criteria": ["AC1"], "context_files": [],
        "scope": {"allowed_paths": ["src"], "forbidden_paths": []}}


class Keys:
    value = None
    def read(self): return self.value
    def write(self, value): self.value = value


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root / "Baton/credentials.sqlite3"
        patcher = patch.object(registry, "vault_path", lambda: self.path); patcher.start(); self.addCleanup(patcher.stop)

    def fill(self, *names, folder="공공 데이터"):
        """The vault's own tables, without `cryptography`: (alias, provider) rows with an unreadable value."""
        self.path.parent.mkdir(exist_ok=True)
        with contextlib.closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("CREATE TABLE IF NOT EXISTS credential_folders(id TEXT PRIMARY KEY, name TEXT);"
                             "CREATE TABLE IF NOT EXISTS credentials(id TEXT PRIMARY KEY, folder_id TEXT, provider_id TEXT, alias TEXT, nonce BLOB, ciphertext BLOB);"
                             "PRAGMA user_version=1;")
            db.execute("INSERT OR REPLACE INTO credential_folders VALUES('f',?)", (folder,))
            db.execute("DELETE FROM credentials")
            db.executemany("INSERT INTO credentials VALUES(?,'f',?,?,x'00',?)",
                           [(f"id-{n:03}", provider, alias, SECRET.encode()) for n, (alias, provider) in enumerate(names)])


class RegistryTests(Base):
    def test_only_alias_provider_and_folder_are_told(self):
        self.fill(("지도 검색", "kakao_local"), ("팀 키", "gms"))
        found = registry.registered()
        self.assertEqual(found, {"status": "ok", "total": 2, "keys": [
            {"alias": "지도 검색", "provider": "Kakao Local", "folder": "공공 데이터"}, {"alias": "팀 키", "provider": "GMS", "folder": "공공 데이터"}]})
        for text in (json.dumps(found), registry.task_section()):
            for hidden in (SECRET, "id-0", "ciphertext", "nonce", "••", str(self.path)): self.assertNotIn(hidden, text)

    def test_names_that_look_like_secrets_are_hidden(self):
        for name in ("sk-abcdefghijklmnop", "password: hunter2", "Bearer abc", "AKIAABCDEFGHIJKLMNOP", "a1B2" * 10, "5a4b6c7d8e9f0a1b2c3d4e5f6a7b8c"):
            self.fill((name, "generic"), folder=name)
            text = registry.task_section()
            self.assertNotIn(name, text); self.assertIn(registry.HIDDEN, text)
            self.assertEqual(registry.registered()["keys"][0]["folder"], registry.HIDDEN)
            safe(text); self.assertEqual(redact(text), text)

    def test_one_odd_name_hides_only_itself(self):
        self.fill(("password:", "generic"), ("네이버 API_KEY=", "generic"), ("지도 검색", "kakao_local"), ("backend-2026-production-key", "generic"))
        text = registry.task_section()
        for name, shown in (("password:", False), ("API_KEY=", False), ("지도 검색", True), ("backend-2026-production-key", True)):
            self.assertEqual(name in text, shown, name)
        self.assertEqual((text.count('"alias"'), text.count(registry.HIDDEN)), (4, 2))

    def test_the_list_never_makes_an_orca_command_too_long(self):
        self.fill(*[(f"키 {n:02}", "molit_trade_detail") for n in range(50)])
        for size in (0, 24000, 29000, 29900, 31000):
            prompt = ('"q" ' * size)[:size]
            text = registry.with_keys(prompt, _fits_command_line)
            self.assertTrue(text == prompt or len(subprocess.list2cmdline([text])) <= 30000, size)
        self.assertIn("Registered API keys", registry.with_keys("x" * 28000, _fits_command_line))
        self.assertEqual(registry.with_keys("x" * 29900, _fits_command_line), "x" * 29900)

    def test_a_long_list_becomes_a_count_and_never_stops_a_task(self):
        self.fill(*[(f"{n:03} " + "가" * 70, "generic") for n in range(60)])
        self.assertEqual((registry.registered()["total"], len(registry.registered()["keys"])), (60, 50))
        text = registry.task_section()
        self.assertLessEqual(len(text.encode()), registry.SECTION_BYTES[0])
        listed = text.count('"alias"'); self.assertGreater(listed, 0)
        self.assertIn(f"{60 - listed} more registered", text)
        plain = pack_context(TASK, self.root)
        full = {**TASK, "objective": "가" * ((32000 - len(plain.encode())) // 3)}
        self.assertEqual(pack_context(full, self.root, keys=True), pack_context(full, self.root))

    def test_no_vault_changes_nothing_and_creates_nothing(self):
        self.assertEqual(registry.registered(), {"status": "ok", "total": 0, "keys": []})
        self.assertEqual(pack_context(TASK, self.root, keys=True), pack_context(TASK, self.root))
        self.assertFalse(self.path.parent.exists())
        self.fill()
        before = self.path.read_bytes()
        self.assertEqual(pack_context(TASK, self.root, keys=True), pack_context(TASK, self.root))
        self.assertEqual((self.path.read_bytes(), [p.name for p in self.path.parent.iterdir()]), (before, [self.path.name]))

    def test_an_unreadable_vault_is_not_reported_as_empty(self):
        self.path.parent.mkdir()
        for content in (b"not a database", b""):
            self.path.write_bytes(content)
            self.assertEqual(registry.registered()["status"], "unreadable")
            self.assertIn("could not be read", pack_context(TASK, self.root, keys=True))
        self.path.unlink(); self.path.mkdir()
        self.assertEqual(registry.registered()["status"], "unreadable")
        self.path.rmdir(); self.fill(("a", "generic"))
        with patch.object(registry.os, "lstat", side_effect=PermissionError):
            self.assertEqual(registry.registered()["status"], "unreadable")
        with patch.object(registry, "vault_path", lambda: None):
            for name, status in (("nt", "unreadable"), ("posix", "ok")):
                with patch.object(registry, "os", SimpleNamespace(name=name)): self.assertEqual(registry.registered()["status"], status)
        with contextlib.closing(sqlite3.connect(self.path, isolation_level=None)) as holder:
            holder.execute("BEGIN EXCLUSIVE")
            self.assertEqual(registry.registered()["status"], "unreadable")
        self.assertEqual(registry.registered()["total"], 1)

    def test_the_command_and_the_mcp_tool_tell_the_same(self):
        self.fill(("지도 검색", "kakao_local"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(managed_cli.main(["credentials-list"], workspace=self.root), 0)
        self.assertEqual(json.loads(out.getvalue()), registry.registered())
        self.assertIn("credentials_list", [tool["name"] for tool in memory_mcp.TOOLS])
        self.assertEqual(memory_mcp.call_tool(None, "credentials_list", {}, author=None, session="s"), registry.registered())
        with self.assertRaises(HarnessError):
            memory_mcp.call_tool(None, "credentials_list", {"alias": "x"}, author=None, session="s")
        self.path.write_bytes(b"broken")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(managed_cli.main(["credentials-list"], workspace=self.root), 3)


class AuthorTests(Base):
    def test_the_author_is_told_on_the_next_run_and_gets_no_value(self):
        git(self.root, "init"); git(self.root, "config", "user.email", "offline@example.invalid"); git(self.root, "config", "user.name", "Offline test")
        (self.root / "tests").mkdir(); (self.root / "tests/test_value.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n", encoding="utf-8")
        (self.root / ".gitignore").write_text(".local_runtime/\nBaton/\n", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-m", "offline fixture")
        store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)
        seen = []
        class Author(MockProvider):
            def execute(self, request, stop): seen.append(request); return super().execute(request, stop)
        for number, names in enumerate(([], [("지도 검색", "kakao_local")], [("새 이름", "kakao_local")])):
            if names: self.fill(*names)
            store.create({"task_id": f"TASK-{number}", "objective": "Offline fixture", "acceptance_criteria": ["AC1"],
                          "scope": {"allowed_paths": ["tests"], "forbidden_paths": []},
                          "validation": [{"argv": ["python", "-m", "unittest", "discover", "-s", "tests"], "acs": ["AC1"]}],
                          "execution": {"preferred_provider": "mock", "timeout_seconds": 30, "total_timeout_seconds": 120}})
            Orchestrator(store, {"mock": Author()}).run(f"TASK-{number}")
        texts = [request.context for request in seen]
        self.assertEqual([("Registered API keys" in t, "지도 검색" in t, "새 이름" in t) for t in texts],
                         [(False, False, False), (True, True, False), (True, False, True)])
        for request in seen:
            self.assertIn("access credentials", request.context)
            self.assertNotIn(SECRET, repr(request))

    def test_registered_keys_do_not_change_the_billing_checks(self):
        def state(env):
            return [(name, billing_findings(name, env=env, user_home=self.root), strip_env(name)) for name in ("claude", "codex", "antigravity")]
        blocked = {"ANTHROPIC_API_KEY": "x", "OPENAI_API_KEY": "x"}
        before, stopped, environment = state({}), state(blocked), dict(os.environ)
        self.fill(("ANTHROPIC_API_KEY", "generic"), ("지도 검색", "kakao_local"))
        registry.task_section(); registry.registered()
        self.assertEqual((state({}), state(blocked), dict(os.environ)), (before, stopped, environment))
        self.assertTrue(stopped[0][1] and stopped[1][1])


@unittest.skipIf(CredentialVault is None, "the credentials extra is not installed")
class RealVaultTests(Base):
    def test_every_provider_is_managed_the_same_way_and_saved_gms_keys_stay(self):
        vault = CredentialVault(self.path, Keys())
        first, second = (vault.create_folder(name)["id"] for name in ("하나", "둘"))
        offered = [provider["id"] for provider in vault.list_state()["providers"]]
        self.assertEqual(offered, list(registry.PROVIDERS)); self.assertIn("gms", offered)
        for provider in offered:
            key = vault.add_credential(folder_id=first, provider_id=provider, alias="처음", api_key=SECRET)["id"]
            vault = CredentialVault(self.path, vault.key_store)  # opened again by a new version
            vault.update_credential(key, alias="나중", folder_id=second)
            self.assertEqual(vault.get_secret(key, expected_provider_id=provider), SECRET)
            self.assertEqual(registry.registered()["keys"], [{"alias": "나중", "provider": registry.PROVIDERS[provider], "folder": "둘"}])
            vault.delete_credential(key)
        self.assertEqual(registry.registered()["total"], 0)

    def test_the_list_reads_no_master_key_and_makes_none(self):
        keys = Keys(); CredentialVault(self.path, keys)
        with patch.object(Keys, "read", side_effect=AssertionError("read")), patch.object(Keys, "write", side_effect=AssertionError("write")):
            self.assertEqual(registry.registered()["total"], 0)
        self.assertIsNone(keys.value)


class VaultPathTests(unittest.TestCase):
    def test_local_and_shared_folders_open_read_only(self):
        for path, uri in ((PureWindowsPath("C:/사용자/a #1/c.sqlite3"), "file:///C:/%EC%82%AC%EC%9A%A9%EC%9E%90/a%20%231/c.sqlite3?mode=ro"),
                          (PureWindowsPath("//server/share/c.sqlite3"), "file:////server/share/c.sqlite3?mode=ro")):
            self.assertEqual(registry._uri(SimpleNamespace(absolute=lambda path=path: path)), uri)

    def test_the_path_is_the_users_own_or_nothing(self):
        from tests import real_vault_path
        with patch.object(registry, "sys", SimpleNamespace(platform="linux")), patch.object(registry, "os", SimpleNamespace(name="posix", environ={})):
            self.assertIsNone(real_vault_path())
        with patch.object(registry, "sys", SimpleNamespace(platform="win32")):
            for local, known in ((None, False), ("relative", False), (str(Path.cwd()), True)):
                with patch.object(registry, "os", SimpleNamespace(name="nt", environ={"LOCALAPPDATA": local} if local else {})):
                    self.assertEqual(real_vault_path(), Path.cwd() / "Baton/credentials.sqlite3" if known else None)


if __name__ == "__main__":
    unittest.main()
