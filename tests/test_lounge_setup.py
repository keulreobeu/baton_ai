"""Lounge unit 2 (Spec LOUNGE-WEB-001 AC-05–07 and the G2 decision) for both Codex and Claude.

The shipped handlers run on the real loopback server (``port=0``) with a temporary data home and
disposable Git repositories.  Subscription CLIs are offline fakes; the baton-flow installer is the
real trusted script, run in-process by a recording fake or, in one case, as its own subprocess
writing only into a temporary repository.  The AI request path uses the production ``AiDelivery``
with only its subprocess and CLI-resolution boundary replaced by a recording fake (or, once, a
stub executable run through the real process runner).  Each AiDelivery reads a fake user home and
synthetic environment values only; no real account, credential, plugin or setting is read.
Model, provider, network and real-user calls: 0.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from baton import lounge_setup as ls
from tests.test_lounge_projects import make_repo
from tests.test_lounge_server import ROOT, Browser, ServerCase

INSTALLER = ROOT / "scripts" / "install_flow_skill.py"
EMAIL, KEY, ORG = "person@example.invalid", "sk-proj-SECRETVALUE1234567890", "org-secret-7781"
CODEX_IN = (0, b"", b"Logged in using ChatGPT\n")
CODEX_KEY = (0, b"", f"Logged in using an API key - {KEY}\n".encode())
CODEX_OUT = (1, b"", b"Not logged in\n")
POLICY = ("# 프로젝트 정책\n\n사용자 메모: 그대로 둔다.\n\n" + ls.POLICY_START + "\n- Roadmap: Auto\n- SDD: Free\n"
          "- Review: Auto\n- Validation: Auto\n- Checker: Auto\n" + ls.POLICY_END + "\n\n끝 문단.\n")


def claude_json(**fields):
    base = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "email": EMAIL,
            "orgId": ORG, "orgName": "Private Org", "subscriptionType": "max"}
    base.update(fields)
    return 0 if base["loggedIn"] else 1, json.dumps(base).encode(), b""


CLAUDE_IN = claude_json()


class FakeCli:
    """Offline ``codex``/``claude``: records argv, never starts a process."""

    def __init__(self, codex=CODEX_IN, claude=CLAUDE_IN):
        self.installed = {"codex": True, "claude": True}
        self.outputs = {"codex": codex, "claude": claude}
        self.versions = {"codex": (0, b"codex-cli 0.174.0\n", b""), "claude": (0, b"2.1.332 (Claude Code)\n", b"")}
        self.calls = []

    def locate(self, name):
        return f"C:/fake bin/{name}.cmd" if self.installed.get(name) else None

    def run(self, argv, timeout):
        self.calls.append(list(argv))
        name = Path(argv[0]).stem
        result = self.versions[name] if argv[1:] == ["--version"] else self.outputs[name]
        if isinstance(result, BaseException):
            raise result
        return result


CLAUDE_HELP = "Usage: claude [options]\n" + "\n".join("  " + flag + "  ..." for flag in ls.AI_REQUIRED_FLAGS["claude"])
SYNTHETIC = {"OPENAI_API_KEY": "sk-synthetic-openai-0001", "CODEX_API_KEY": "synthetic-codex-0002",
             "OPENAI_BASE_URL": "https://synthetic.invalid/v1", "BATON_TEST_SECRET_TOKEN": "synthetic-token-0003"}


class FakeAiCli:
    """The subprocess boundary of ``AiDelivery``: records argv, folder, prompt and stripped env.

    A call without a prompt is a pre-delivery check (version, help or auth status) and is kept
    apart in ``checks``; ``calls`` holds deliveries only."""

    def __init__(self):
        self.installed = {"codex": True, "claude": True}
        self.executable = {"codex": "C:/fake bin/codex.exe", "claude": "C:/fake bin/claude.exe"}
        self.version = {"codex": (0, "codex-cli 0.174.0\n", "", None), "claude": (0, "2.1.332 (Claude Code)\n", "", None)}
        self.help = {"claude": (0, CLAUDE_HELP, "", None)}
        code, out, _ = claude_json()
        self.auth = {"claude": (code, out.decode(), "", None)}
        self.replies = {}
        self.calls = []
        self.checks = []
        self.during = None
        self.entered = threading.Event()
        self.release = None

    def resolve(self, host):
        return [self.executable[host]] if self.installed[host] else None

    def run(self, argv, cwd, prompt, timeout, env_remove):
        host = next(h for h in ls.PROVIDERS if Path(argv[0]).stem.startswith(h))
        if prompt is None:
            args = list(argv[1:])
            self.checks.append({"host": host, "args": args, "env_remove": tuple(env_remove),
                                "cwd_files": sorted(os.listdir(cwd)), "executable": argv[0]})
            if args == ["--version"]:
                return self.version[host]
            if args == ["--help"]:
                return self.help[host]
            if args == list(ls.STATUS_ARGS[host]):
                return self.auth[host]
            raise AssertionError(f"unexpected check {args}")
        self.calls.append({"host": host, "argv": list(argv), "cwd": Path(cwd), "prompt": prompt, "timeout": timeout,
                           "env_remove": tuple(env_remove), "cwd_files": sorted(os.listdir(cwd))})
        self.entered.set()
        if self.release is not None and not self.release.wait(20):
            return -1, "", "", "timeout"
        if self.during is not None:
            self.during()
        reply = self.replies[host]
        if isinstance(reply, BaseException):
            raise reply
        return reply


def codex_reply(value, code=0):
    text = value if isinstance(value, str) else json.dumps(value)
    events = [{"type": "thread.started", "thread_id": "t-1"},
              {"type": "item.completed", "item": {"type": "agent_message", "text": text}},
              {"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 1}}]
    return code, "\n".join(json.dumps(e) for e in events) + "\n", "", None


def claude_reply(value, code=0, is_error=False):
    text = value if isinstance(value, str) else json.dumps(value)
    return code, json.dumps({"type": "result", "is_error": is_error, "result": text}), "", None


class FakeInstallerRun:
    """Runs the trusted installer's own ``install`` in-process for the argv it receives."""

    def __init__(self):
        self.calls = []
        self.behaviour = {}
        self.entered = threading.Event()
        self.release = threading.Event()
        self.installer = None

    def __call__(self, argv, timeout):
        self.calls.append(list(argv))
        host = argv[argv.index("--host") + 1]
        destination = Path(argv[argv.index("--destination") + 1])
        behaviour = self.behaviour.get(host, "real")
        if behaviour == "fail":
            return 2, b'{"status": "error", "error": "installation_io_error"}\n', b""
        if behaviour == "block":
            self.entered.set()
            if not self.release.wait(20):
                raise subprocess.TimeoutExpired(argv, timeout)
        module = self.installer.module()[0]
        try:
            result = module.install(self.installer.source, destination, host)
        except module.SkillInstallError as error:
            return 2, json.dumps({"status": "error", "error": str(error)}).encode() + b"\n", b""
        return 0, json.dumps(result).encode() + b"\n", b""


def tree(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and ".git" not in p.relative_to(root).parts}


# --- AC-05 parsers and observation (no server) ------------------------------------------------
class ProviderStatusTests(unittest.TestCase):
    def test_codex_and_claude_outputs_normalise_to_four_states(self):
        cases = [
            ("codex", CODEX_IN, ("logged_in", "subscription")),
            ("codex", CODEX_KEY, ("logged_out", "non_subscription_auth")),
            ("codex", CODEX_OUT, ("logged_out", "not_logged_in")),
            ("codex", (1, b"", b"Logged in using ChatGPT\n"), ("unknown", "unrecognized_output")),
            ("codex", (0, b"", b"Logged in using ChatGPT\nNot logged in\n"), ("unknown", "unrecognized_output")),
            ("codex", (0, b"", b"Logged in using something new\n"), ("unknown", "unrecognized_output")),
            ("codex", (0, b"", b""), ("unknown", "unrecognized_output")),
            ("codex", (0, b"WARNING: config notice\n", b"Logged in using ChatGPT\n"), ("logged_in", "subscription")),
            ("claude", CLAUDE_IN, ("logged_in", "subscription")),
            ("claude", claude_json(loggedIn=False, authMethod="none"), ("logged_out", "not_logged_in")),
            ("claude", claude_json(authMethod="api_key"), ("logged_out", "non_subscription_auth")),
            ("claude", claude_json(apiProvider="bedrock"), ("logged_out", "non_subscription_auth")),
            ("claude", claude_json(apiProvider="vertex", authMethod="claude.ai"), ("logged_out", "non_subscription_auth")),
            ("claude", claude_json(authMethod="oauth_token"), ("unknown", "unrecognized_output")),
            ("claude", claude_json(authMethod=["example"]), ("unknown", "auth_not_confirmed")),
            ("claude", claude_json(apiProvider=None), ("unknown", "unrecognized_output")),
            ("claude", (1, CLAUDE_IN[1], b""), ("unknown", "unrecognized_output")),
            ("claude", (0, b"Logged in as person@example.invalid", b""), ("unknown", "unrecognized_output")),
            ("claude", (0, b'{"loggedIn": "yes"}', b""), ("unknown", "unrecognized_output")),
            ("claude", (0, b"[]", b""), ("unknown", "unrecognized_output")),
        ]
        for provider, (code, out, err), expected in cases:
            with self.subTest(provider=provider, out=out, err=err):
                self.assertEqual(ls.PARSERS[provider](code, out, err), expected)

    def test_missing_timeout_and_failed_commands_never_report_subscription(self):
        for provider in ls.PROVIDERS:
            with self.subTest(provider=provider):
                cli = FakeCli()
                cli.installed[provider] = False
                missing = ls.observe_provider(provider, locate=cli.locate, run=cli.run, clock=lambda: 5.0)
                self.assertEqual((missing["state"], missing["subscription"], cli.calls), ("not_installed", False, []))
                for error, state, reason in ((subprocess.TimeoutExpired("x", 10), "unknown", "timeout"),
                                             (OSError("denied"), "unknown", "command_failed"),
                                             (FileNotFoundError("gone"), "not_installed", "executable_not_found")):
                    cli = FakeCli()
                    cli.outputs[provider] = error
                    seen = ls.observe_provider(provider, locate=cli.locate, run=cli.run, clock=lambda: 5.0)
                    self.assertEqual((seen["state"], seen["reason"], seen["subscription"]), (state, reason, False))
                    self.assertEqual(cli.calls[-1][1:], list(ls.STATUS_ARGS[provider]))

    def test_observation_keeps_only_codes_time_command_and_version(self):
        cli = FakeCli(codex=CODEX_KEY)
        cli.versions["claude"] = (0, b"9.9.9 (Claude Code) " + EMAIL.encode(), b"")
        for provider in ls.PROVIDERS:
            seen = ls.observe_provider(provider, locate=cli.locate, run=cli.run, clock=lambda: 1234.5)
            self.assertEqual(set(seen), {"provider", "label", "command", "verified_version", "version",
                                         "version_matches", "model_source", "observed_at", "subscription",
                                         "state", "reason", "executable"})
            self.assertEqual(seen["command"], ls.STATUS_COMMANDS[provider])
            self.assertEqual(seen["observed_at"], 1234.5)
            text = json.dumps(seen)
            for secret in (EMAIL, KEY, ORG, "Private Org", "max", "ChatGPT"):
                self.assertNotIn(secret, text)
        claude = ls.observe_provider("claude", locate=cli.locate, run=cli.run)
        self.assertEqual((claude["version"], claude["version_matches"], claude["state"]), ("9.9.9", False, "logged_in"))
        self.assertEqual(cli.calls[0], ["C:/fake bin/codex.cmd", "--version"])
        self.assertEqual(cli.calls[1], ["C:/fake bin/codex.cmd", "login", "status"])
        self.assertIn(["C:/fake bin/claude.cmd", "auth", "status", "--json"], cli.calls)

    def test_status_observes_the_program_an_ai_request_launches(self):
        """FIX-002 R4: Codex resolves to node + codex.js for delivery, so status runs and shows that."""
        cli = FakeCli()
        launch = {"codex": ["C:/fake/node.exe", "C:/fake/npm/node_modules/@openai/codex/bin/codex.js"],
                  "claude": ["C:/fake/.local/bin/claude.exe"]}
        runs = []

        def run(argv, timeout):
            runs.append(list(argv))
            name = "codex" if "codex" in argv[1 if len(argv) > 1 and argv[0].endswith("node.exe") else 0] else "claude"
            return cli.versions[name] if argv[-1] == "--version" else cli.outputs[name]

        for provider in ls.PROVIDERS:
            seen = ls.observe_provider(provider, resolve=lambda host: launch[host], run=run, clock=lambda: 1.0)
            self.assertEqual((seen["executable"], seen["state"], seen["version"]),
                             (launch[provider][-1], "logged_in", ls.VERIFIED_VERSIONS[provider]))
        self.assertEqual(runs[0], [*launch["codex"], "--version"])
        self.assertEqual(runs[1], [*launch["codex"], "login", "status"])
        gone = ls.observe_provider("codex", resolve=lambda host: None, run=run)
        self.assertEqual((gone["state"], gone["executable"]), ("not_installed", None))


# --- policy and routing document edits (no server) -------------------------------------------
class DocumentEditTests(unittest.TestCase):
    def test_bom_before_fence_and_first_assignment_keeps_original_spans(self):
        fenced = "```md\r\nReview: Self\r\n```\r\nReview: Independent".encode("utf-8-sig")
        self.assertEqual(ls._edit_policy(fenced, {"Review": "Cross"}), fenced.replace(b"Independent", b"Cross"))
        single = "Review: Self\n".encode("utf-8-sig")
        self.assertEqual(ls._edit_policy(single, {"Review": "Cross", "SDD": "Lite"}),
                         single.replace(b"Self", b"Cross") + b"SDD: Lite\n")

    def test_policy_edit_changes_only_edited_values_and_keeps_unknown_values(self):
        raw = POLICY.replace("- Roadmap: Auto", "- Roadmap: Off").replace("\n", "\r\n").encode("utf-8")
        values = ls._parse_policy(raw)
        self.assertEqual(values["Roadmap"], {"value": "Off", "recognized": False, "editable": True})
        edited = ls._edit_policy(raw, {"Review": "Cross"})
        self.assertEqual(edited, raw.replace(b"- Review: Auto", b"- Review: Cross"))
        partial = ("x\n" + ls.POLICY_START + "\n- SDD: Lite\n" + ls.POLICY_END + "\n").encode()
        self.assertEqual(ls._edit_policy(partial, {"Checker": "Required", "SDD": "Lite"}),
                         ("x\n" + ls.POLICY_START + "\n- SDD: Lite\n- Checker: Required\n" + ls.POLICY_END + "\n").encode())
        with self.assertRaisesRegex(ls.SetupError, "policy_duplicate_key"):
            ls._parse_policy((ls.POLICY_START + "\n- SDD: Lite\n- SDD: Free\n" + ls.POLICY_END).encode())

    def test_routing_active_edit_preserves_text_and_validates_with_routing_show(self):
        from baton.routing import profile_path, show
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            reference = profile_path(root).read_text(encoding="utf-8")
            edited = ls._set_active(reference, "claude", "economy")
            (root / "baton-routing.md").write_text(edited, encoding="utf-8")
            self.assertEqual(show(root, None, None, None)["active"], {"provider": "claude", "preset": "economy"})
            again = ls._set_active(edited, "codex", "accelerated")
            self.assertEqual(again.splitlines().count("[active]"), 1)
            (root / "baton-routing.md").write_text(again, encoding="utf-8")
            self.assertEqual(show(root, None, None, None)["active"], {"provider": "codex", "preset": "accelerated"})
            from baton.routing import FENCE
            new, old = FENCE.search(again), FENCE.search(reference)
            self.assertEqual((again[:new.start(2)], again[new.end(2):]),
                             (reference[:old.start(2)], reference[old.end(2):]))
            self.assertEqual(new.group(2).splitlines(), old.group(2).splitlines()
                             + ["[active]", 'provider = "codex"', 'preset = "accelerated"'])


# --- HTTP: the shipped handlers on the loopback server ----------------------------------------
class SetupServerCase(ServerCase):
    def setUp(self):
        super().setUp()
        self.cli = FakeCli()
        self.install_run = FakeInstallerRun()
        self.installer = ls.Installer(INSTALLER, python="python-fixed", run=self.install_run)
        self.install_run.installer = self.installer
        self.ai = FakeAiCli()
        # A test-owned user home: Claude/Codex settings are dummy files here, never the real ones.
        self.fake_home = self.tmp / "fake-user-home"
        (self.fake_home / ".claude").mkdir(parents=True)
        (self.fake_home / ".codex").mkdir()
        self.ai_env = {"CLAUDE_CONFIG_DIR": str(self.fake_home / ".claude"),
                       "CODEX_HOME": str(self.fake_home / ".codex"), **SYNTHETIC}
        self.production = self.httpd.setup  # what the shipped server constructed (serve() defaults)
        self.httpd.setup = ls.LoungeSetup(self.httpd.registry, locate=self.cli.locate, run=self.cli.run,
                                          installer=self.installer,
                                          delivery=ls.AiDelivery(run=self.ai.run, resolve=self.ai.resolve, timeout=5,
                                                                 env=self.ai_env, user_home=self.fake_home))
        self.browser = Browser(self.port)
        self.proof = self.enter(self.browser)

    def api(self, method, path, body=None, *, browser=None, proof=None, **options):
        status, _, payload = (browser or self.browser).request(method, path, proof or self.proof, body=body, **options)
        return status, json.loads(payload) if payload else None

    def ok(self, method, path, body=None, **options):
        status, data = self.api(method, path, body, **options)
        self.assertEqual(status, 200, data)
        return data

    def project(self, name, *, policy=True):
        repo = make_repo(self.tmp / name)
        if policy:
            (repo / ".baton").mkdir()
            (repo / ".baton" / "project.md").write_bytes(POLICY.encode("utf-8"))
        tasks = repo / ".local_runtime" / "harness-managed"
        tasks.mkdir(parents=True)
        (tasks / "TASK-EXISTING.json").write_text('{"task_id": "T1", "body": "기존 Task"}', encoding="utf-8")
        project_id = self.ok("POST", "/api/projects", {"path": str(repo)})["project_id"]
        return repo, project_id

    def no_secrets(self, *texts):
        for text in texts:
            for secret in (EMAIL, KEY, ORG, "Private Org"):
                self.assertNotIn(secret, text)


class ProviderServerTests(SetupServerCase):
    def test_both_hosts_side_by_side_mixed_states_independent_refresh_and_reconnect(self):
        listed = self.ok("GET", "/api/providers")
        self.assertEqual([p["provider"] for p in listed["providers"]], ["codex", "claude", "antigravity"])
        self.assertEqual({p["reason"] for p in listed["providers"]}, {"not_observed"})
        self.assertEqual(self.cli.calls, [], "listing never runs a CLI")
        self.cli.outputs["claude"] = (1, b'{"loggedIn": false}', b"")
        codex = self.ok("POST", "/api/providers/codex/refresh", {})
        self.assertEqual((codex["state"], codex["subscription"], codex["command"]), ("logged_in", True, "codex login status"))
        claude = self.ok("POST", "/api/providers/claude/refresh", {})
        self.assertEqual((claude["state"], claude["reason"], claude["subscription"]), ("logged_out", "not_logged_in", False))
        # The user logs in to Claude in its own CLI; only Claude is observed again.
        self.cli.outputs["claude"] = CLAUDE_IN
        before = len(self.cli.calls)
        again = self.ok("POST", "/api/providers/claude/refresh", {})
        self.assertEqual(again["state"], "logged_in")
        self.assertTrue(all(Path(c[0]).stem == "claude" for c in self.cli.calls[before:]))
        listed = {p["provider"]: p for p in self.ok("GET", "/api/providers")["providers"]}
        self.assertEqual(listed["codex"], codex)
        self.assertEqual(listed["claude"]["state"], "logged_in")
        # Mixed: Codex removed, API key on Claude: neither counts as a subscription.
        self.cli.installed["codex"] = False
        self.cli.outputs["claude"] = claude_json(authMethod="api_key")
        states = [self.ok("POST", f"/api/providers/{p}/refresh", {}) for p in ("codex", "claude")]
        self.assertEqual([(s["state"], s["subscription"]) for s in states],
                         [("not_installed", False), ("logged_out", False)])
        self.assertEqual(self.api("POST", "/api/providers/mock/refresh", {})[0], 404)

    def test_no_lounge_account_session_end_and_storage_keep_provider_login_separate(self):
        self.cli.outputs["codex"] = CODEX_KEY
        responses = [self.browser.request("POST", f"/api/providers/{p}/refresh", self.proof, body={})[2]
                     for p in ls.PROVIDERS]
        responses.append(self.browser.request("GET", "/api/providers", self.proof)[2])
        self.no_secrets(*(r.decode("utf-8") for r in responses))
        database = (self.home / "lounge" / "lounge.sqlite3").read_bytes()
        for secret in (EMAIL, KEY, ORG):
            self.assertNotIn(secret.encode(), database)
        self.assertNotIn(b"Logged in using", database)
        for name in os.listdir(self.home / "lounge"):
            if name.endswith((".json", ".log")):
                self.no_secrets((self.home / "lounge" / name).read_bytes().decode("utf-8", "replace"))
        # The lounge has no account or login route; provider login is not an entry condition.
        self.assertEqual(self.api("POST", "/api/login", {})[0], 404)
        status = self.ok("GET", "/api/providers")
        self.assertEqual(status["login_scope"], "provider_cli")
        self.ok("POST", "/api/session/end", {})
        self.assertEqual(self.api("GET", "/api/providers")[0], 401)
        second = Browser(self.port)
        proof = self.enter(second)
        self.assertEqual(self.api("GET", "/api/providers", browser=second, proof=proof)[1], status)
        # Cookie only or a foreign origin cannot refresh.
        self.assertEqual(second.request("POST", "/api/providers/codex/refresh", None, body={})[0], 401)
        self.assertEqual(second.request("POST", "/api/providers/codex/refresh", proof, body={}, origin=False)[0], 403)
        # Project routing settings are not where host login is stored and vice versa.
        self.browser, self.proof = second, proof
        repo, project_id = self.project("A")
        self.assertFalse((repo / "baton-routing.md").exists())
        self.assertNotIn(b"provider_status", b"".join(tree(repo).values()))


class SettingsServerTests(SetupServerCase):
    def test_first_routing_save_requires_the_displayed_project_reference(self):
        repo, project_id = self.project("routing-example")
        reference = repo / ls.routing.REFERENCE
        reference.parent.mkdir(parents=True)
        reference.write_bytes((ROOT / ls.routing.REFERENCE).read_text(encoding="utf-8").replace("\n", "\r\n").encode("utf-8"))
        api = f"/api/projects/{project_id}"

        def read():
            return self.ok("GET", api + "/setup")["routing"]

        def save(view):
            return self.api("POST", api + "/routing", {"revision": view["revision"], "profile_sha256": view["profile_sha256"],
                                                       "provider": "claude", "preset": "economy", "base_active": view["active"]})

        original = read()
        old_row = next(row for row in reference.read_bytes().splitlines() if b"| implement-local |" in row)
        new_row = old_row.replace(b"| sol medium | sol medium |", b"| sol medium | sol high |")
        self.assertNotEqual(old_row, new_row)
        reference.write_bytes(reference.read_bytes().replace(old_row, new_row))
        changed_tree = tree(repo)
        status, result = save(original)
        self.assertEqual((status, result["error"]), (409, "revision_conflict"))
        old_choice = next(row["choice"] for row in original["roles"] if row["role"] == "implement-local")
        self.assertEqual((old_choice, result["current"]["role_choices"]["implement-local"]),
                         ("codex sol medium normal", "codex sol high normal"))
        self.assertEqual(result["differences"], [], "active provider and preset did not change")
        self.assertEqual(tree(repo), changed_tree)
        # A revision-only client may replay the revision read from a view. Bare absence proves no reference.
        for revision in (original["revision"], "absent"):
            status, result = self.api("POST", api + "/routing", {"revision": revision, "provider": "claude", "preset": "economy"})
            self.assertEqual((status, result["error"]), (409, "revision_conflict"))
            self.assertEqual(result["differences"], [], "no earlier active values were supplied")
        self.assertEqual(tree(repo), changed_tree)
        fresh = read()
        self.assertNotEqual(original["revision"], fresh["revision"])
        status, result = save(fresh)
        self.assertEqual(status, 200, result)
        self.assertEqual(result["status"], "saved")
        self.assertIn(new_row, (repo / ls.ROUTING_FILE).read_bytes().splitlines())
        self.assertEqual(reference.read_bytes(), changed_tree[ls.routing.REFERENCE.as_posix()])
        existing = result["routing"]
        result = self.ok("POST", api + "/routing", {"revision": existing["revision"], "provider": "codex", "preset": "standard"})
        self.assertEqual(result["status"], "saved")
        status, result = save(existing)
        self.assertEqual((status, result["error"]), (409, "revision_conflict"))

    def test_policy_and_routing_save_only_two_documents_of_the_selected_project(self):
        repo_a, a = self.project("A")
        repo_b, b = self.project("B")
        before_a, before_b = tree(repo_a), tree(repo_b)
        view = self.ok("GET", f"/api/projects/{a}/setup")
        policy = view["policy"]
        self.assertEqual((policy["state"], policy["path"]), ("identified", ".baton/project.md"))
        self.assertEqual(policy["values"]["Review"], {"value": "Auto", "recognized": True, "editable": True})
        self.assertEqual(view["routing"]["source"], "packaged_default")
        self.assertEqual(view["routing"]["revision"], "absent")
        self.assertEqual([i["target"] for i in view["installs"]], [".agents/skills/baton-flow", ".claude/skills/baton-flow"])
        saved = self.ok("POST", f"/api/projects/{a}/policy",
                        {"path": policy["path"], "revision": policy["revision"], "values": {"Review": "Cross"}})
        self.assertEqual(saved["status"], "saved")
        self.assertEqual(saved["policy"]["values"]["Review"]["value"], "Cross")
        expected = POLICY.replace("- Review: Auto", "- Review: Cross").encode("utf-8")
        self.assertEqual((repo_a / ".baton" / "project.md").read_bytes(), expected)
        routing = self.ok("POST", f"/api/projects/{a}/routing",
                          {"revision": "absent", "provider": "claude", "preset": "economy"})
        self.assertEqual(routing["status"], "saved")
        self.assertEqual(routing["routing"]["source"], "project")
        self.assertEqual(routing["next_task"]["provider"], "claude")
        self.assertEqual(routing["next_task"]["preset"], "economy")
        after_a = tree(repo_a)
        self.assertEqual(set(after_a) - set(before_a), {"baton-routing.md"})
        changed = {k for k in before_a if after_a[k] != before_a[k]}
        self.assertEqual(changed, {".baton/project.md"})
        self.assertEqual(tree(repo_b), before_b, "project B is byte-identical")
        self.assertEqual(after_a[".local_runtime/harness-managed/TASK-EXISTING.json"],
                         before_a[".local_runtime/harness-managed/TASK-EXISTING.json"])
        # Read back from disk; the next new Task reads the saved active profile.
        view = self.ok("GET", f"/api/projects/{a}/setup")
        self.assertEqual(view["routing"]["active"], {"provider": "claude", "preset": "economy"})
        self.assertEqual(view["policy"]["values"]["Review"]["value"], "Cross")
        unchanged = self.ok("POST", f"/api/projects/{a}/routing",
                            {"revision": view["routing"]["revision"], "provider": "claude", "preset": "economy"})
        self.assertEqual(unchanged["status"], "unchanged")
        self.assertEqual(tree(repo_a), after_a)

    def test_missing_and_ambiguous_policy_sources_are_explicit_and_never_written(self):
        repo, project_id = self.project("missing", policy=False)
        view = self.ok("GET", f"/api/projects/{project_id}/setup")
        self.assertEqual((view["policy"]["state"], view["policy"]["path"]), ("missing", None))
        (repo / "AGENTS.md").write_text("# 지침\n" + ls.POLICY_START + "\n- SDD: Lite\n" + ls.POLICY_END + "\n",
                                        encoding="utf-8")
        (repo / "docs").mkdir()
        (repo / "docs" / "policy.md").write_text(POLICY, encoding="utf-8")
        before = tree(repo)
        view = self.ok("GET", f"/api/projects/{project_id}/setup")
        self.assertEqual(view["policy"]["state"], "ambiguous")
        self.assertEqual(view["policy"]["candidates"], ["AGENTS.md", "docs/policy.md"])
        status, data = self.api("POST", f"/api/projects/{project_id}/policy",
                                {"path": "docs/policy.md", "revision": "0" * 64, "values": {"SDD": "Full"}})
        self.assertEqual((status, data["error"]), (409, "policy_source_changed"))
        status, data = self.api("POST", f"/api/projects/{project_id}/policy",
                                {"path": "../outside.md", "revision": "0" * 64, "values": {"SDD": "Bogus"}})
        self.assertEqual((status, data["error"]), (400, "policy_invalid"))
        self.assertEqual(tree(repo), before)

    def test_external_edit_conflict_returns_409_differences_and_writes_nothing(self):
        repo, project_id = self.project("A")
        view = self.ok("GET", f"/api/projects/{project_id}/setup")
        target = repo / ".baton" / "project.md"
        target.write_bytes(POLICY.replace("- Review: Auto", "- Review: Independent").encode("utf-8"))
        edited = target.read_bytes()
        status, data = self.api("POST", f"/api/projects/{project_id}/policy",
                                {"path": ".baton/project.md", "revision": view["policy"]["revision"],
                                 "values": {"Review": "Cross"}, "base_values": view["policy"]["values"]})
        self.assertEqual((status, data["error"]), (409, "revision_conflict"))
        self.assertEqual(data["differences"], [{"field": "Review", "read": "Auto", "current": "Independent"}])
        self.assertEqual(target.read_bytes(), edited)
        saved = self.ok("POST", f"/api/projects/{project_id}/routing",
                        {"revision": "absent", "provider": "codex", "preset": "standard"})
        routing_file = repo / "baton-routing.md"
        routing_file.write_bytes(routing_file.read_bytes() + "\n사용자 메모\n".encode("utf-8"))
        status, data = self.api("POST", f"/api/projects/{project_id}/routing",
                                {"revision": saved["routing"]["revision"], "provider": "claude", "preset": "standard",
                                 "base_active": {"provider": "codex", "preset": "standard"}})
        self.assertEqual((status, data["error"]), (409, "revision_conflict"))
        self.assertTrue(routing_file.read_bytes().endswith("사용자 메모\n".encode("utf-8")))
        status, data = self.api("POST", f"/api/projects/{project_id}/routing",
                                {"revision": "absent", "provider": "claude", "preset": "standard"})
        self.assertEqual((status, data["error"]), (409, "revision_conflict"))

    def test_concurrent_saves_and_a_failed_replace_leave_one_consistent_document(self):
        repo, project_id = self.project("A")
        revision = self.ok("GET", f"/api/projects/{project_id}/setup")["policy"]["revision"]
        barrier, results = threading.Barrier(2), {}

        def save(value):
            barrier.wait(10)
            results[value] = self.api("POST", f"/api/projects/{project_id}/policy",
                                      {"path": ".baton/project.md", "revision": revision, "values": {"SDD": value}})

        threads = [threading.Thread(target=save, args=(v,)) for v in ("Lite", "Managed")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        statuses = sorted(status for status, _ in results.values())
        self.assertEqual(statuses, [200, 409])
        winner = next(v for v, (status, _) in results.items() if status == 200)
        self.assertEqual((repo / ".baton" / "project.md").read_bytes(),
                         POLICY.replace("- SDD: Free", f"- SDD: {winner}").encode("utf-8"))
        current = (repo / ".baton" / "project.md").read_bytes()
        revision = self.ok("GET", f"/api/projects/{project_id}/setup")["policy"]["revision"]
        with mock.patch.object(ls, "_replace", side_effect=PermissionError("locked")):
            status, data = self.api("POST", f"/api/projects/{project_id}/policy",
                                    {"path": ".baton/project.md", "revision": revision, "values": {"SDD": "Full"}})
            self.assertEqual((status, data["error"]), (500, "write_failed"))
            status, data = self.api("POST", f"/api/projects/{project_id}/routing",
                                    {"revision": "absent", "provider": "claude", "preset": "economy"})
            self.assertEqual((status, data["error"]), (500, "write_failed"))
        self.assertEqual((repo / ".baton" / "project.md").read_bytes(), current)
        self.assertFalse((repo / "baton-routing.md").exists())
        self.assertEqual([p for p in repo.rglob("*.baton-tmp")], [])

    def test_inactive_and_other_projects_refuse_settings_and_routing_preview_uses_resolve(self):
        repo, project_id = self.project("A")
        status, data = self.api("POST", f"/api/projects/{project_id}/routing-preview",
                                {"author": "implement-local", "approved": ["codex model-x medium normal"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["resolve"], {"error": "routing_support_missing"})
        self.assertEqual(data["show"]["active"], {"provider": "codex", "preset": "standard"})
        support = repo / ".local_runtime" / "routing-support.md"
        today = __import__("datetime").date.today().isoformat()
        support.write_text("~~~toml\nschema = 1\n[hosts.codex]\n" + "\n".join(
            f"{k} = {json.dumps(v)}" for k, v in {"plan": "pro", "confirmed": today, "expires": today,
                                                   "subscription_only": True, "overages_disabled": True,
                                                   "normal_speed": True, "quota_available": True}.items())
            + '\n[[models]]\nprovider = "codex"\nfamily = "sol"\nid = "model-x"\nreleased = "2024-01-01"\n'
              'plans = ["pro"]\nefforts = ["medium", "high"]\nstatus = "available"\n~~~\n', encoding="utf-8")
        data = self.ok("POST", f"/api/projects/{project_id}/routing-preview",
                       {"author": "implement-local", "approved": ["codex model-x medium normal"]})
        self.assertEqual(data["resolve"]["author"]["supported"]["model"], "model-x")
        self.assertEqual(self.api("POST", f"/api/projects/{project_id}/routing-preview",
                                  {"provider": "antigravity"})[0], 400)
        repo.rename(repo.with_name("A-moved"))
        for path, body in ((f"/api/projects/{project_id}/setup", None),
                           (f"/api/projects/{project_id}/policy", {"path": ".baton/project.md", "revision": "x",
                                                                    "values": {"SDD": "Lite"}}),
                           (f"/api/projects/{project_id}/install-preview", {"host": "codex"})):
            status, data = self.api("GET" if body is None else "POST", path, body)
            self.assertEqual((status, data["error"]), (409, "project_not_active"))
        self.assertEqual(self.api("GET", "/api/projects/not-a-project/setup")[0], 404)


class InstallServerTests(SetupServerCase):
    def preview(self, project_id, host):
        return self.ok("POST", f"/api/projects/{project_id}/install-preview", {"host": host})["plan"]

    def approve(self, project_id, plan, **override):
        body = {"host": plan["host"], "revision": plan["revision"], "confirmation": plan.get("confirmation"), **override}
        return self.api("POST", f"/api/projects/{project_id}/install", body)

    def test_both_hosts_show_both_targets_approve_individually_with_partial_outcome_and_retry(self):
        repo, project_id = self.project("A")
        other, other_id = self.project("B")
        other_before = tree(other)
        codex, claude = self.preview(project_id, "codex"), self.preview(project_id, "claude")
        self.assertEqual((codex["target"], claude["target"]), (".agents/skills/baton-flow", ".claude/skills/baton-flow"))
        self.assertEqual({codex["state"], claude["state"]}, {"install"})
        self.assertIn("SKILL.md", codex["files"])
        self.assertIn(".baton-flow-install.json", codex["files"])
        self.assertNotEqual(codex["confirmation"], claude["confirmation"])
        self.assertEqual(self.install_run.calls, [], "preview never runs the installer")
        self.install_run.behaviour["claude"] = "fail"
        status, first = self.approve(project_id, codex)
        self.assertEqual((status, first["outcome"], first["readback"]["state"], first["ran"]),
                         (200, "installed", "unchanged", True))
        status, second = self.approve(project_id, claude)
        self.assertEqual((status, second["outcome"], second["error"], second["readback"]["state"]),
                         (200, "failed", "installation_io_error", "install"))
        self.assertEqual([c[c.index("--host") + 1] for c in self.install_run.calls], ["codex", "claude"])
        for call in self.install_run.calls:
            self.assertEqual(call, ["python-fixed", str(INSTALLER), "--host", call[3], "--destination",
                                    self.httpd.registry.get(project_id)["path"]])
        self.assertTrue((repo / ".agents" / "skills" / "baton-flow" / "SKILL.md").is_file())
        self.assertFalse((repo / ".claude" / "skills" / "baton-flow").exists())
        # Retry only the failed host with a fresh preview and approval.
        self.install_run.behaviour.clear()
        retry = self.preview(project_id, "claude")
        status, done = self.approve(project_id, retry)
        self.assertEqual((status, done["outcome"], done["readback"]["state"]), (200, "installed", "unchanged"))
        self.assertTrue((repo / ".claude" / "skills" / "baton-flow" / "SKILL.md").is_file())
        settled = self.preview(project_id, "codex")
        self.assertEqual(settled["state"], "unchanged")
        self.assertNotIn("confirmation", settled)
        self.assertEqual(tree(other), other_before)
        self.assertEqual(self.preview(other_id, "codex")["state"], "install")

    def test_duplicate_stale_crossed_and_foreign_submissions_never_run_again(self):
        repo, project_id = self.project("A")
        _, other_id = self.project("B")
        codex = self.preview(project_id, "codex")
        status, first = self.approve(project_id, codex)
        self.assertEqual((status, first["outcome"]), (200, "installed"))
        status, again = self.approve(project_id, codex)
        self.assertEqual((status, again["outcome"], again["replayed"]), (200, "installed", True))
        self.assertEqual(len(self.install_run.calls), 1)
        # Stale: the user edits the target after the preview; the approval does not write.
        claude = self.preview(project_id, "claude")
        user_file = repo / ".claude" / "skills" / "baton-flow" / "NOTES.md"
        user_file.parent.mkdir(parents=True)
        user_file.write_text("사용자 수정본", encoding="utf-8")
        status, stale = self.approve(project_id, claude)
        self.assertEqual((status, stale["error"], stale["plan"]["state"]), (409, "install_plan_changed", "conflict"))
        self.assertEqual(self.approve(project_id, claude)[1]["error"], "install_plan_changed")
        self.assertEqual(len(self.install_run.calls), 1)
        self.assertEqual(user_file.read_text(encoding="utf-8"), "사용자 수정본")
        conflict = self.preview(project_id, "claude")
        self.assertEqual(conflict["state"], "conflict")
        self.assertNotIn("confirmation", conflict)
        # An approval is bound to its host, project and session.
        user_file.unlink()
        user_file.parent.rmdir()
        fresh = self.preview(project_id, "claude")
        status, crossed = self.approve(project_id, fresh, host="codex")
        self.assertEqual((status, crossed["error"]), (403, "confirmation_required"))
        fresh = self.preview(project_id, "claude")
        status, data = self.api("POST", f"/api/projects/{other_id}/install",
                                {"host": "claude", "revision": fresh["revision"], "confirmation": fresh["confirmation"]})
        self.assertEqual((status, data["error"]), (403, "confirmation_required"))
        fresh = self.preview(project_id, "claude")
        tab = Browser(self.port)
        proof = self.enter(tab)
        status, data = self.api("POST", f"/api/projects/{project_id}/install",
                                {"host": "claude", "revision": fresh["revision"], "confirmation": fresh["confirmation"]},
                                browser=tab, proof=proof)
        self.assertEqual((status, data["error"]), (403, "confirmation_required"))
        status, data = self.api("POST", f"/api/projects/{project_id}/install",
                                {"host": "claude", "revision": codex["revision"], "confirmation": None})
        self.assertEqual((status, data["error"]), (403, "confirmation_required"))
        self.assertEqual(len(self.install_run.calls), 1)
        self.assertFalse((repo / ".claude" / "skills" / "baton-flow").exists())

    def test_in_flight_duplicate_reports_in_progress_and_runs_once(self):
        _, project_id = self.project("A")
        plan = self.preview(project_id, "codex")
        self.install_run.behaviour["codex"] = "block"
        results = {}
        worker = threading.Thread(target=lambda: results.setdefault("first", self.approve(project_id, plan)))
        worker.start()
        self.assertTrue(self.install_run.entered.wait(20))
        status, data = self.approve(project_id, plan)
        self.assertEqual((status, data["error"]), (409, "operation_in_progress"))
        self.install_run.release.set()
        worker.join(30)
        self.assertEqual((results["first"][0], results["first"][1]["outcome"]), (200, "installed"))
        self.assertEqual(len(self.install_run.calls), 1)

    def test_protected_install_needs_origin_proof_and_an_available_installer(self):
        _, project_id = self.project("A")
        plan = self.preview(project_id, "codex")
        status, data = self.api("POST", f"/api/projects/{project_id}/install",
                                {"host": "codex", "revision": plan["revision"], "confirmation": plan["confirmation"]},
                                origin=False)
        self.assertEqual((status, data["error"]), (403, "origin_rejected"))
        status, _, _ = self.browser.request("POST", f"/api/projects/{project_id}/install-preview", None,
                                            body={"host": "codex"})
        self.assertEqual(status, 401)
        self.assertEqual(self.api("POST", f"/api/projects/{project_id}/install-preview", {"host": "antigravity"})[0], 400)
        self.assertEqual(self.install_run.calls, [])
        self.httpd.setup.installer = None
        missing = self.preview(project_id, "claude")
        self.assertEqual(missing["state"], "installer_unavailable")
        self.assertNotIn("confirmation", missing)

    def test_trusted_installer_subprocess_writes_only_each_host_target_of_a_disposable_repo(self):
        argvs = []

        def run(argv, timeout):
            argvs.append(list(argv))
            return ls.run_command(argv, timeout)

        self.httpd.setup.installer = ls.Installer(INSTALLER, run=run)
        for host, prefix in (("codex", ".agents/skills/baton-flow/"), ("claude", ".claude/skills/baton-flow/")):
            with self.subTest(host=host):
                repo, project_id = self.project("real-" + host)
                before = tree(repo)
                plan = self.preview(project_id, host)
                status, done = self.approve(project_id, plan)
                self.assertEqual((status, done["outcome"], done["readback"]["state"]), (200, "installed", "unchanged"),
                                 done)
                root = self.httpd.registry.get(project_id)["path"]
                self.assertEqual(argvs[-1], [ls.child_python(), str(INSTALLER), "--host", host, "--destination", root])
                added = set(tree(repo)) - set(before)
                self.assertIn(prefix + "SKILL.md", added)
                added.remove(prefix.split("/")[0] + "/.gitattributes")  # UPGRADE-001-AC-04, told on the page
                self.assertTrue(all(name.startswith(prefix) for name in added), added)
                self.assertEqual({k: v for k, v in tree(repo).items() if k in before}, before)
        self.assertEqual(len(argvs), 2)


class AiFlow:
    """Preview → approve → follow helpers over the shipped API (mixed into server cases)."""

    def log_in(self, setup=None, hosts=ls.PROVIDERS):
        setup = setup or self.httpd.setup
        setup.locate, setup.run = self.cli.locate, self.cli.run  # status adapters: offline fakes
        for host in hosts:
            self.ok("POST", f"/api/providers/{host}/refresh", {})

    def preview(self, project_id, host, purpose):
        return self.ok("POST", f"/api/projects/{project_id}/ai-preview", {"host": host, "purpose": purpose})["preview"]

    def submit(self, project_id, preview):
        request = preview["request"]
        return self.api("POST", f"/api/projects/{project_id}/ai-request",
                        {"host": request["host"], "purpose": request["purpose"], "revision": preview["revision"],
                         "confirmation": preview.get("confirmation")})

    def wait_done(self, project_id, operation):
        for _ in range(400):
            status, data = self.api("GET", f"/api/projects/{project_id}/operations/{operation}")
            self.assertEqual(status, 200, data)
            if data["state"] == "done":
                return data
            threading.Event().wait(0.02)
        self.fail("operation did not finish")

    def run_request(self, project_id, host, purpose, between=None):
        preview = self.preview(project_id, host, purpose)
        self.assertIn("confirmation", preview, preview.get("host_check"))
        if between is not None:
            between()
        status, started = self.submit(project_id, preview)
        self.assertEqual((status, started["state"]), (202, "running"), started)
        done = self.wait_done(project_id, started["operation"])
        self.assertEqual(done["status"], 200)
        return preview, done["result"]

    def stored_bytes(self):
        """Everything the lounge keeps: readable files of the data home and a dump of its registry."""
        parts = []
        for path in sorted(self.home.rglob("*")):
            try:
                parts.append(path.read_bytes() if path.is_file() else b"")
            except OSError:  # a database file held open by the server; dumped below instead
                pass
        db = sqlite3.connect(self.httpd.registry.path)
        try:
            parts.append("\n".join(db.iterdump()).encode("utf-8"))
        finally:
            db.close()
        return b"".join(parts)



class AiRequestServerTests(AiFlow, SetupServerCase):
    """F2/F3 and FIX-002 R1/R3: the approved request reaches only an enforceable host after a live
    pre-delivery check; BATON applies only the validated change."""

    def test_production_server_delivers_to_claude_with_enforced_isolation_and_refuses_codex_before_launch(self):
        # The setup object the shipped serve() built: real AiDelivery, only its process boundary faked.
        production = self.production
        self.assertIsInstance(production.delivery, ls.AiDelivery)
        self.assertEqual(production.delivery.timeout, ls.AI_TIMEOUT)
        # Status and delivery resolve the same program (Codex: node + codex.js, Claude: claude).
        self.assertIs(production.delivery.resolve, ls._default_ai_resolve)
        self.assertIs(production.resolve, production.delivery.resolve)
        production.delivery.run, production.delivery.resolve = self.ai.run, self.ai.resolve
        production.delivery.env, production.delivery.user_home = self.ai_env, self.fake_home
        production.resolve = self.ai.resolve
        self.httpd.setup = production
        self.log_in(production)
        status_view = {p["provider"]: p for p in self.ok("GET", "/api/providers")["providers"]}
        repo, project_id = self.project("A", policy=False)
        other, _ = self.project("B")
        (repo / "AGENTS.md").write_text("# 지침\n\n정책은 [BATON 정책](docs/policy/baton.md)을 읽는다.\n", encoding="utf-8")
        (repo / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
        source = repo / "docs" / "policy" / "baton.md"
        source.parent.mkdir(parents=True)
        legacy = ("# 프로젝트 BATON 선택\n\n공급자: Claude\n\n| 정책 | 값 |\n|---|---|\n| Roadmap | Auto |\n"
                  "| **SDD** | Lite |\n| Review | Auto |\n| Validation | Merge |\n| Checker | Auto |\n")
        source.write_text(legacy, encoding="utf-8")
        before_instructions = {n: (repo / n).read_bytes() for n in ("AGENTS.md", "CLAUDE.md")}
        other_before = tree(other)
        # Codex: no enforceable read isolation, so no approval exists and no process starts.
        refused = self.preview(project_id, "codex", "policy")
        self.assertNotIn("confirmation", refused)
        self.assertEqual(refused["host_check"]["error"], "host_isolation_unsupported")
        self.assertEqual((refused["request"]["permissions"]["cli"], refused["request"]["permissions"]["blocked"]),
                         (None, "host_isolation_unsupported"))
        direct = production.ai_request(project_id, {"host": "codex", "purpose": "policy",
                                                    "revision": refused["revision"]}, "session")
        self.assertEqual((direct["status"], direct["body"]["error"]), (409, "host_isolation_unsupported"))
        sent = production.delivery.deliver("codex", "x")
        self.assertEqual((sent["status"], sent["error"], sent["delivered"]), ("failed", "host_isolation_unsupported", False))
        with self.assertRaises(ls.SetupError):
            ls.AiDelivery.argv("codex", ["codex"])
        self.assertEqual((self.ai.calls, self.ai.checks), ([], []), "nothing is launched for Codex")
        # Claude: policy.  The check runs first with the same executable and environment as the child.
        self.ai.replies["claude"] = claude_reply({"values": {"review": "independent", "SDD": "Lite"}})
        preview, result = self.run_request(project_id, "claude", "policy")
        request = preview["request"]
        permissions = request["permissions"]
        self.assertEqual(request["target"]["path"], "docs/policy/baton.md")
        self.assertEqual(permissions["write_paths"], ["docs/policy/baton.md"])
        self.assertEqual((permissions["model_writes"], permissions["tools"], permissions["mcp_servers"],
                          permissions["hooks_plugins_skills"], permissions["user_settings_files"], permissions["model_reads"]),
                         (False, "none", "none", "user_disabled", "ignored", "prompt_only"))
        self.assertEqual(permissions["managed_policy"], "applies_if_present")
        for phrase in (f"대상 프로젝트 ID: {project_id}", "Roadmap·SDD·Review·Validation·Checker", '"Roadmap": "Auto"'):
            self.assertIn(phrase, request["prompt"])
        self.assertNotIn(str(repo), request["prompt"], "the absolute local path is not sent")
        call = self.ai.calls[-1]
        self.assertEqual(call["argv"], ["C:/fake bin/claude.exe", "-p", "--output-format", "json", "--tools", "",
                                        "--strict-mcp-config", "--no-session-persistence", "--safe-mode", "--restricted",
                                        "--disable-slash-commands", "--permission-prompts", "none"])
        self.assertNotIn("--setting-sources", call["argv"])
        self.assertEqual(call["prompt"], request["prompt"])
        self.assertEqual(call["cwd_files"], [], "the CLI starts in an empty temporary folder")
        self.assertNotIn(str(repo), str(call["cwd"]))
        from baton.subscription import strip_env
        for name in (*strip_env(), "BATON_TEST_SECRET_TOKEN"):
            self.assertIn(name, call["env_remove"], name)
        for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
            self.assertNotIn(name, call["env_remove"], "the subscription login channel is kept")
        checks = [c for c in self.ai.checks if c["host"] == "claude"]
        self.assertEqual([c["args"] for c in checks[-3:]], [["--version"], ["--help"], ["auth", "status", "--json"]])
        self.assertTrue(all(c["env_remove"] == call["env_remove"] and c["executable"] == call["argv"][0] for c in checks))
        # The status card, the preview and the launched child name the same executable and version.
        self.assertEqual(status_view["claude"]["executable"], call["argv"][0])
        self.assertEqual((preview["host_check"]["executable"], preview["host_check"]["version"]),
                         (call["argv"][0], status_view["claude"]["version"]))
        self.assertEqual((result["outcome"], result["error"], result["proposal"], result["delivered"]),
                         ("applied", None, {"values": {"Review": "Independent", "SDD": "Lite"}}, True))
        self.assertEqual(source.read_text(encoding="utf-8"), legacy.replace("| Review | Auto |", "| Review | Independent |"))
        self.assertEqual(result["readback"]["policy"]["values"]["Review"]["value"], "Independent")
        # Claude routing.
        self.ai.replies["claude"] = claude_reply({"active": {"provider": "claude", "preset": "economy"}})
        preview, result = self.run_request(project_id, "claude", "routing")
        self.assertEqual((result["outcome"], result["readback"]["routing"]["active"]),
                         ("applied", {"provider": "claude", "preset": "economy"}))
        self.assertEqual({n: (repo / n).read_bytes() for n in before_instructions}, before_instructions)
        self.assertEqual(tree(other), other_before)
        self.assertFalse((repo / ".baton").exists(), "no competing policy source is created")
        self.assertEqual(len(self.ai.calls), 2)
        self.assertEqual([p for p in self.fake_home.rglob("*") if p.is_file()], [], "no credential is copied anywhere")
        for value in SYNTHETIC.values():
            self.assertNotIn(value.encode(), self.stored_bytes())

    def test_prompts_use_structured_policy_and_routing_inputs_bound_to_the_approved_source(self):
        repo, project_id = self.project("example-project")
        policy = repo / ".baton/project.md"
        policy.write_text("# Policy\n\n- Roadmap: Managed\n- Review: read C:\\example\\policy first\n"
                          "- Checker: Auto (see /sample/notes)\n\nExample: //sample/share/example\n", encoding="utf-8")
        policy_hash = ls._sha(policy.read_bytes())
        self.ai.replies["claude"] = claude_reply({"values": {"SDD": "Lite"}})
        preview, result = self.run_request(project_id, "claude", "policy")
        self.assertEqual(result["outcome"], "applied")
        prompt = self.ai.calls[-1]["prompt"]
        self.assertEqual(prompt, preview["request"]["prompt"])
        self.assertEqual(preview["request"]["target"]["path"], ".baton/project.md")
        self.assertEqual(preview["request"]["target"]["revision"], policy_hash)
        for sent in (prompt, preview["request"]["prompt"]):
            self.assertNotIn(policy_hash[:12], sent)
        for phrase in (project_id, '"Roadmap": "Managed"', '"Review": null', '"Checker": "Auto"', 'Free | Lite'):
            self.assertIn(phrase, prompt)
        for omitted in ("C:\\example", "/sample/", "example-project", "project.md"):
            self.assertNotIn(omitted, prompt)

        reference = repo / ls.routing.REFERENCE
        reference.parent.mkdir(parents=True)
        template = (ROOT / ls.routing.REFERENCE).read_text(encoding="utf-8")
        row = "implement-local | 단일 모듈 기능 구현 | sol medium | sol medium |"
        self.assertIn(row, template)
        reference.write_text(template.replace(row, "implement-local | example /sample/label | sol medium | "
                                                   "sol medium normal C:/sample/model |"), encoding="utf-8")
        self.ai.replies["claude"] = claude_reply({"active": {"provider": "claude", "preset": "economy"}})
        reference_hash = ls._sha(reference.read_bytes())
        self.ai.during = lambda: reference.write_text(template, encoding="utf-8")
        preview, result = self.run_request(project_id, "claude", "routing")
        prompt = self.ai.calls[-1]["prompt"]
        self.assertEqual(prompt, preview["request"]["prompt"])
        self.assertEqual(preview["request"]["target"]["profile_sha256"], reference_hash)
        for sent in (prompt, preview["request"]["prompt"]):
            self.assertNotIn(reference_hash[:12], sent)
        self.assertIn("implement-local: codex sol medium normal", prompt)
        self.assertIn('"preset": "standard"', prompt)
        for omitted in ("/sample/", "example-project", str(repo)):
            self.assertNotIn(omitted, prompt)
        self.assertEqual((result["outcome"], result["error"]), ("conflict", "revision_conflict"))
        self.assertFalse((repo / ls.ROUTING_FILE).exists())

        local = repo / ls.ROUTING_FILE
        local.write_bytes(reference.read_bytes())
        local_hash = ls._sha(local.read_bytes())
        self.ai.during = None
        preview, result = self.run_request(project_id, "claude", "routing")
        self.assertEqual((result["outcome"], preview["request"]["target"]["revision"]), ("applied", local_hash))
        for sent in (preview["request"]["prompt"], self.ai.calls[-1]["prompt"]):
            self.assertNotIn(local_hash[:12], sent)

    def test_pre_delivery_check_refuses_billing_auth_change_and_unknowns_without_sending(self):
        self.log_in()
        repo, project_id = self.project("A")
        target = repo / ".baton" / "project.md"
        original = target.read_bytes()
        repo_before = tree(repo)
        settings = self.fake_home / ".claude" / "settings.json"

        def refused_preview(error, findings=None):
            preview = self.preview(project_id, "claude", "policy")
            self.assertNotIn("confirmation", preview)
            self.assertEqual(preview["host_check"]["error"], error, preview["host_check"])
            if findings is not None:
                self.assertEqual(preview["host_check"]["findings"], findings)
            return preview

        # The shared quota-window rule: parent billing variables and Claude settings env/apiKeyHelper.
        self.ai_env["ANTHROPIC_API_KEY"] = "sk-ant-synthetic-0004"
        refused_preview("billing_blocked", ["ANTHROPIC_API_KEY"])
        self.assertEqual(self.ai.checks, [], "billing is refused before any process starts")
        del self.ai_env["ANTHROPIC_API_KEY"]
        settings.write_text(json.dumps({"env": {"ANTHROPIC_BASE_URL": "https://synthetic.invalid"},
                                        "apiKeyHelper": "synthetic-helper"}), encoding="utf-8")
        refused_preview("billing_blocked", ["settings.env.ANTHROPIC_BASE_URL", "settings.apiKeyHelper"])
        settings.write_text("{not json", encoding="utf-8")
        refused_preview("billing_blocked", ["claude_settings_unreadable"])
        settings.unlink()
        # Live auth status of the same executable decides; the stored observation is not trusted.
        self.assertEqual(self.httpd.registry.provider_status()["claude"]["state"], "logged_in")
        for auth, error in ((claude_json(authMethod="api_key"), "billing_blocked"),
                            (claude_json(apiProvider="bedrock"), "billing_blocked"),
                            (claude_json(loggedIn=False, authMethod="none"), "auth_not_confirmed"),
                            (claude_json(authMethod="oauth_token"), "auth_not_confirmed"),
                            (claude_json(authMethod=["example"]), "auth_not_confirmed"),
                            (claude_json(authMethod={"example": "value"}), "auth_not_confirmed"),
                            ((0, b"not json", b""), "auth_not_confirmed")):
            with self.subTest(auth=auth[1][:40]):
                self.ai.auth["claude"] = (auth[0], auth[1].decode(), auth[2].decode(), None)
                self.assertEqual(refused_preview(error)["host_state"], "logged_in")
        self.ai.auth["claude"] = (0, "", "", "timeout")
        refused_preview("auth_not_confirmed")
        code, out, _ = claude_json()
        self.ai.auth["claude"] = (code, out.decode(), "", None)
        # Unknown controls or version: refused.
        self.ai.help["claude"] = (0, CLAUDE_HELP.replace("--safe-mode", "--safe"), "", None)
        refused_preview("cli_controls_unsupported", ["--safe-mode"])
        self.ai.help["claude"] = (1, "", "", None)
        refused_preview("cli_controls_unknown")
        self.ai.help["claude"] = (0, CLAUDE_HELP, "", None)
        self.ai.version["claude"] = (0, "Claude Code (dev build)\n", "", None)
        refused_preview("cli_version_unknown")
        self.ai.version["claude"] = (0, "2.1.332 (Claude Code)\n", "", None)
        self.ai.installed["claude"] = False
        refused_preview("cli_not_found")
        self.ai.installed["claude"] = True
        # Changes between approval and delivery: nothing is sent.
        self.ai.replies["claude"] = claude_reply({"values": {"Review": "Cross"}})
        changes = [
            ("config", lambda: settings.write_text('{"theme": "dark"}', encoding="utf-8"), "host_changed"),
            ("billing", lambda: settings.write_text('{"apiKeyHelper": "synthetic-helper"}', encoding="utf-8"),
             "billing_blocked"),
            ("executable", lambda: self.ai.executable.__setitem__("claude", "C:/fake bin/claude-new.exe"), "host_changed"),
            ("version", lambda: self.ai.version.__setitem__("claude", (0, "2.1.333 (Claude Code)\n", "", None)),
             "host_changed"),
            ("logout", lambda: self.ai.auth.__setitem__("claude", (1, json.dumps({"loggedIn": False}), "", None)),
             "auth_not_confirmed"),
            ("method_type", lambda: self.ai.auth.__setitem__(
                "claude", (0, json.dumps({"loggedIn": True, "authMethod": ["example"]}), "", None)),
             "auth_not_confirmed"),
            ("removed", lambda: self.ai.installed.__setitem__("claude", False), "cli_not_found"),
        ]
        for name, change, error in changes:
            with self.subTest(change=name):
                settings.unlink(missing_ok=True)
                self.ai.executable["claude"] = "C:/fake bin/claude.exe"
                self.ai.version["claude"] = (0, "2.1.332 (Claude Code)\n", "", None)
                self.ai.auth["claude"] = (code, out.decode(), "", None)
                self.ai.installed["claude"] = True
                _, result = self.run_request(project_id, "claude", "policy", between=change)
                self.assertEqual((result["outcome"], result["error"], result["delivered"]), ("failed", error, False))
                self.assertEqual(target.read_bytes(), original)
        self.assertEqual(self.ai.calls, [], "no refused request reached the CLI")
        self.assertEqual(tree(repo), repo_before)
        self.assertEqual([p for p in self.fake_home.rglob("*") if p.is_file()], [], "nothing written to the user home")
        for value in (*SYNTHETIC.values(), "sk-ant-synthetic-0004", "https://synthetic.invalid", "synthetic-helper"):
            self.assertNotIn(value.encode(), self.stored_bytes())
        # The allowed normal path still works afterwards.
        settings.unlink(missing_ok=True)
        self.ai.executable["claude"], self.ai.installed["claude"] = "C:/fake bin/claude.exe", True
        self.ai.auth["claude"] = (code, out.decode(), "", None)
        _, result = self.run_request(project_id, "claude", "policy")
        self.assertEqual((result["outcome"], result["delivered"]), ("applied", True))
        self.assertEqual(target.read_bytes(), original.replace(b"- Review: Auto", b"- Review: Cross"))

    def test_failures_timeouts_missing_cli_stale_target_duplicates_and_retry(self):
        self.log_in()
        repo, project_id = self.project("A")
        target = repo / ".baton" / "project.md"
        original = target.read_bytes()
        cases = [("claude", (-1, "", "", "timeout"), "timeout"), ("claude", (3, "", "boom", None), "cli_failed"),
                 ("claude", claude_reply("x", is_error=True, code=1), "cli_reported_error"),
                 ("claude", claude_reply("설명만 있고 JSON 없음"), "proposal_invalid"),
                 ("claude", claude_reply({"values": {"Review": "Sometimes"}}), "proposal_invalid"),
                 ("claude", claude_reply({"values": {"Roadmap": "Auto"}, "write": "AGENTS.md"}), "proposal_invalid"),
                 ("claude", (0, "not json\n", "", None), "reply_unrecognized"),
                 ("claude", FileNotFoundError("gone"), "cli_not_found")]
        for host, reply, code in cases:
            with self.subTest(host=host, code=code):
                self.ai.replies[host] = reply
                _, result = self.run_request(project_id, host, "policy")
                self.assertEqual((result["outcome"], result["error"]), ("failed", code))
                self.assertEqual(target.read_bytes(), original)
                self.assertEqual(result["readback"]["policy"]["revision"], ls._sha(original))
        # The document changes while the AI works: nothing is applied and the user's edit stays.
        edited = original.replace(b"- Review: Auto", b"- Review: Self")
        self.ai.replies["claude"] = claude_reply({"values": {"Review": "Cross"}})
        self.ai.during = lambda: target.write_bytes(edited)
        _, result = self.run_request(project_id, "claude", "policy")
        self.assertEqual((result["outcome"], result["error"]), ("conflict", "revision_conflict"))
        self.assertEqual(target.read_bytes(), edited)
        self.ai.during = None
        # In-flight duplicate: 409 with the same operation; afterwards the recorded result; one run.
        self.ai.release = threading.Event()
        self.ai.entered.clear()
        preview = self.preview(project_id, "claude", "policy")
        runs = len(self.ai.calls)
        status, started = self.submit(project_id, preview)
        self.assertEqual(status, 202)
        self.assertTrue(self.ai.entered.wait(20))
        status, again = self.submit(project_id, preview)
        self.assertEqual((status, again["error"], again["operation"]), (409, "operation_in_progress", started["operation"]))
        other = self.preview(project_id, "claude", "policy")
        status, busy = self.submit(project_id, other)
        self.assertEqual((status, busy["error"]), (409, "ai_request_busy"))
        tab = Browser(self.port)
        tab_proof = self.enter(tab)
        status, _ = self.api("GET", f"/api/projects/{project_id}/operations/{started['operation']}", browser=tab,
                             proof=tab_proof)
        self.assertEqual(status, 404, "another session cannot follow this approval")
        self.ai.release.set()
        done = self.wait_done(project_id, started["operation"])
        self.assertEqual(done["result"]["outcome"], "applied")
        status, replay = self.submit(project_id, preview)
        self.assertEqual((status, replay["outcome"], replay["replayed"]), (200, "applied", True))
        self.assertEqual(len(self.ai.calls), runs + 1)
        self.ai.release = None
        # Retry after a failure needs a fresh preview and approval and runs once more.
        self.ai.replies["claude"] = (5, "", "", None)
        _, failed = self.run_request(project_id, "claude", "policy")
        self.assertEqual(failed["outcome"], "failed")
        self.ai.replies["claude"] = claude_reply({"values": {"Checker": "Required"}})
        _, retried = self.run_request(project_id, "claude", "policy")
        self.assertEqual((retried["outcome"], retried["readback"]["policy"]["values"]["Checker"]["value"]),
                         ("applied", "Required"))

    def test_subscription_gate_missing_source_and_no_competing_or_instruction_writes(self):
        repo, project_id = self.project("A", policy=False)
        self.ai.auth["claude"] = (0, claude_json(authMethod="api_key")[1].decode(), "", None)
        self.log_in()
        status, data = self.api("POST", f"/api/projects/{project_id}/ai-preview", {"host": "codex", "purpose": "policy"})
        self.assertEqual((status, data["error"]), (409, "policy_source_missing"))
        self.assertEqual(data["policy"]["state"], "missing")
        self.assertFalse((repo / ".baton").exists())
        refused = self.preview(project_id, "claude", "routing")
        self.assertNotIn("confirmation", refused)
        self.assertEqual(refused["host_check"]["error"], "billing_blocked")
        self.assertEqual(self.api("POST", f"/api/projects/{project_id}/ai-preview",
                                  {"host": "codex", "purpose": "skill"})[0], 400)
        # A revision that was never previewed (or a forged one) is not accepted.
        direct = self.httpd.setup.ai_request(project_id, {"host": "claude", "purpose": "routing",
                                                          "revision": refused["revision"]}, "session")
        self.assertEqual((direct["status"], direct["body"]["error"]), (409, "ai_request_changed"))
        # Values that live in AGENTS.md itself are shown read-only and never written by the lounge.
        agents = repo / "AGENTS.md"
        agents.write_text("# 지침\n\n- Roadmap: Auto\n- SDD: Lite\n", encoding="utf-8")
        view = self.ok("GET", f"/api/projects/{project_id}/setup")["policy"]
        self.assertEqual((view["state"], view["path"], view["writable"], view["editable_keys"]),
                         ("identified", "AGENTS.md", False, []))
        status, data = self.api("POST", f"/api/projects/{project_id}/policy",
                                {"path": "AGENTS.md", "revision": view["revision"], "values": {"SDD": "Full"}})
        self.assertEqual((status, data["error"]), (409, "policy_source_read_only"))
        status, data = self.api("POST", f"/api/projects/{project_id}/ai-preview", {"host": "claude", "purpose": "policy"})
        self.assertEqual((status, data["error"]), (409, "policy_source_read_only"))
        self.assertEqual(agents.read_text(encoding="utf-8"), "# 지침\n\n- Roadmap: Auto\n- SDD: Lite\n")
        self.assertEqual(self.ai.calls, [])
        # An explicitly unconfigured delivery is reported, not silently approved.
        self.httpd.setup.delivery = None
        status, data = self.api("POST", f"/api/projects/{project_id}/ai-preview", {"host": "codex", "purpose": "routing"})
        self.assertEqual((status, data["error"]), (503, "ai_delivery_not_configured"))


class StubExecutableTests(unittest.TestCase):
    """R1: the real process runner with a stub CLI; synthetic parent variables of both hosts."""

    STUB = r'''
import json, os, sys
args = sys.argv[1:]
if args == ["--version"]:
    print("2.1.332 (Claude Code)")
elif args == ["--help"]:
    print(os.environ["STUB_HELP"])
elif args == ["auth", "status", "--json"]:
    print(json.dumps({"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty"}))
elif args[:1] == ["-p"]:
    prompt = sys.stdin.buffer.read().decode("utf-8")
    seen = sorted(os.environ)
    print(json.dumps({"type": "result", "is_error": False,
                      "result": json.dumps({"env": seen, "args": args, "prompt": prompt, "cwd": os.listdir(".")})}))
else:
    sys.exit(9)
'''

    def test_child_and_checks_never_inherit_billing_or_secret_variables_of_either_host(self):
        with tempfile.TemporaryDirectory(prefix="lounge-stub-") as folder:
            root = Path(folder)
            stub = root / "stub_cli.py"
            stub.write_text(self.STUB, encoding="utf-8")
            home = root / "home"
            (home / ".claude").mkdir(parents=True)
            from baton.subscription import CLAUDE, CODEX, strip_env
            synthetic = {name: "synthetic-" + name.lower() for name in CODEX.billing_env}
            synthetic.update(BATON_TEST_SECRET_TOKEN="synthetic-secret", CLAUDE_CONFIG_DIR=str(home / ".claude"),
                             STUB_HELP=CLAUDE_HELP)
            with mock.patch.dict(os.environ, synthetic):
                for name in CLAUDE.billing_env:
                    os.environ.pop(name, None)
                delivery = ls.AiDelivery(resolve=lambda host: [sys.executable, "-I", "-B", str(stub)],
                                         env=os.environ, user_home=home, timeout=30)
                sent = delivery.deliver("claude", "프롬프트")
                self.assertEqual((sent["status"], sent["error"], sent["delivered"]), ("completed", None, True), sent)
                seen = json.loads(sent["text"])
                for name in (*strip_env(), "BATON_TEST_SECRET_TOKEN"):
                    self.assertNotIn(name, seen["env"], name)
                self.assertIn("CLAUDE_CONFIG_DIR", seen["env"], "the subscription channel is kept")
                self.assertEqual((seen["args"], seen["prompt"], seen["cwd"]), (list(ls.AI_ARGS["claude"]), "프롬프트", []))
                # The other direction: Codex never starts, whatever is set.
                refused = delivery.deliver("codex", "프롬프트")
                self.assertEqual((refused["error"], refused["delivered"]), ("host_isolation_unsupported", False))
                # The reused billing rule applies to the parent environment of the selected host.
                os.environ["ANTHROPIC_API_KEY"] = "synthetic-anthropic"
                blocked = delivery.deliver("claude", "프롬프트")
                self.assertEqual((blocked["error"], blocked["delivered"], blocked["check"]["findings"]),
                                 ("billing_blocked", False, ["ANTHROPIC_API_KEY"]))
                self.assertNotIn("synthetic-anthropic", json.dumps(blocked))
            self.assertEqual(sorted(p.name for p in root.rglob("*") if p.is_file()), ["stub_cli.py"])


class TaskProtectionTests(AiFlow, SetupServerCase):
    """FIX-002 R2 (AC-06): Task documents and tracked task history are never a policy source and
    keep their bytes through discovery, selection, designation, approval, save, AI write and apply."""

    NESTED = ("# 정책\n\n앞 문단은 그대로 둔다.\n\n- Roadmap: Auto\n- SDD: Lite\n- Review: Independent\n  review for L3 only\n"
              "- Validation: Merge\n\n예시(고치지 않음):\n\n```\n- Review: Self\n```\n\nReview: see the checklist below\n\n"
              "뒤 문단의 `Review: Cross` 예시.\n")

    def fixture(self, *, nested=True):
        repo, project_id = self.project("A", policy=False)
        files = {
            "AGENTS.md": "# 지침\n\nStart from `docs/tasks/current.md`. 기록: `docs/HANDOFF.md`, `docs/kind-task.md`.\n"
                         + ("정책은 [정책](docs/policy/baton.md)을 읽는다.\n" if nested else ""),
            "docs/tasks/current.md": "# 현재\n\n- Review: Independent\n- Validation: Task\n",
            "docs/tasks/TASK-A-001.md": '# T\n\n```toml\nkind = "task"\nid = "TASK-A-001"\n```\n\n- Review: Cross\n',
            "docs/HANDOFF.md": "<!-- BATON_RESUME_START -->\n- Roadmap: Managed\n- SDD: Full\n- Checker: Required\n",
            "docs/kind-task.md": ('\ufeff```toml\r\nkind = "task"\r\nid = "TASK-EXAMPLE"\r\nstatus = "in_progress"\r\n'
                                  'owner = "Example"\r\n```\r\n\r\n- Review: Cross\r\n- Checker: Required\r\n'),
            "README.md": "# 다른 파일\n\n- Review: Self\n",
        }
        if nested:
            files["docs/policy/baton.md"] = self.NESTED
        for relative, text in files.items():
            path = repo / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))
        return repo, project_id

    def unchanged_except(self, repo, before, *changed):
        after = tree(repo)
        for path in set(before) | set(after):
            if path not in changed:
                self.assertEqual(after.get(path), before.get(path), path)

    def test_task_documents_are_never_discovered_designated_approved_or_written(self):
        repo, project_id = self.fixture()
        before = tree(repo)
        view = self.ok("GET", f"/api/projects/{project_id}/setup")["policy"]
        self.assertEqual((view["state"], view["path"], view["writable"]), ("identified", "docs/policy/baton.md", True))
        self.assertEqual(set(view["protected"]), {"docs/tasks/current.md", "docs/HANDOFF.md", "docs/kind-task.md"})
        self.assertEqual((view["values"]["Review"]["editable"], view["values"]["Review"]["recognized"]), (False, False))
        self.assertEqual(view["editable_keys"], ["Roadmap", "SDD", "Validation", "Checker"])
        # Ordinary save: only the value token changes; prose, examples and neighbours stay.
        saved = self.ok("POST", f"/api/projects/{project_id}/policy",
                        {"path": view["path"], "revision": view["revision"], "values": {"Roadmap": "Full", "Checker": "Auto"}})
        self.assertEqual(saved["status"], "saved")
        expected = self.NESTED.replace("- Roadmap: Auto", "- Roadmap: Full").replace(
            "- Validation: Merge\n", "- Validation: Merge\n- Checker: Auto\n")
        self.assertEqual((repo / "docs/policy/baton.md").read_text(encoding="utf-8"), expected)
        self.unchanged_except(repo, before, "docs/policy/baton.md")
        # The prose line is never rewritten.
        view = saved["policy"]
        status, data = self.api("POST", f"/api/projects/{project_id}/policy",
                                {"path": view["path"], "revision": view["revision"], "values": {"Review": "Self"}})
        self.assertEqual((status, data["error"]), (409, "policy_value_not_editable"))
        self.assertEqual((repo / "docs/policy/baton.md").read_text(encoding="utf-8"), expected)
        # Designation of any Task or task-history document is refused.
        for path in ("docs/tasks/current.md", "docs/tasks/TASK-A-001.md", "docs/HANDOFF.md", "docs/kind-task.md"):
            with self.subTest(path=path):
                status, data = self.api("POST", f"/api/projects/{project_id}/policy-source", {"path": path})
                self.assertEqual((status, data["error"]), (400, "policy_source_protected"))
        # A designation stored before this check is shown as invalid and never written or requested.
        self.httpd.registry.update_project_setting(project_id, "policy_source", "docs/kind-task.md")
        stale = self.ok("GET", f"/api/projects/{project_id}/setup")["policy"]
        self.assertEqual((stale["state"], stale["error"], stale["writable"]), ("invalid", "policy_source_protected", False))
        status, data = self.api("POST", f"/api/projects/{project_id}/policy",
                                {"path": "docs/kind-task.md", "revision": stale["revision"], "values": {"Review": "Self"}})
        self.assertEqual((status, data["error"]), (409, "policy_source_changed"))
        status, data = self.api("POST", f"/api/projects/{project_id}/ai-preview", {"host": "claude", "purpose": "policy"})
        self.assertEqual((status, data["error"]), (409, "policy_source_invalid"))
        self.ok("POST", f"/api/projects/{project_id}/policy-source", {"path": None})
        # Approved AI write: only the editable keys of the nested document; a prose key is refused.
        self.log_in()
        self.ai.replies["claude"] = claude_reply({"values": {"Review": "Self"}})
        _, result = self.run_request(project_id, "claude", "policy")
        self.assertEqual((result["outcome"], result["error"]), ("failed", "proposal_invalid"))
        self.ai.replies["claude"] = claude_reply({"values": {"SDD": "Managed"}})
        preview, result = self.run_request(project_id, "claude", "policy")
        self.assertEqual(preview["request"]["target"]["keys"], ["Roadmap", "SDD", "Validation", "Checker"])
        self.assertEqual((result["outcome"], result["proposal"]), ("applied", {"values": {"SDD": "Managed"}}))
        self.assertEqual((repo / "docs/policy/baton.md").read_text(encoding="utf-8"),
                         expected.replace("- SDD: Lite", "- SDD: Managed"))
        self.unchanged_except(repo, before, "docs/policy/baton.md")

    def test_only_task_documents_leave_the_project_without_a_source_and_unchanged(self):
        repo, project_id = self.fixture(nested=False)
        before = tree(repo)
        view = self.ok("GET", f"/api/projects/{project_id}/setup")["policy"]
        self.assertEqual((view["state"], view["error"]), ("missing", "policy_source_not_found"))
        self.assertEqual(set(view["protected"]), {"docs/tasks/current.md", "docs/HANDOFF.md", "docs/kind-task.md"})
        status, data = self.api("POST", f"/api/projects/{project_id}/ai-preview", {"host": "claude", "purpose": "policy"})
        self.assertEqual((status, data["error"]), (409, "policy_source_missing"))
        self.assertEqual(self.ai.calls, [])
        self.assertEqual(tree(repo), before)

    def test_pipe_continuation_is_read_only_through_setup_save_and_ai(self):
        repo, project_id = self.project("policy-example")
        policy = repo / ".baton/project.md"
        raw = (b"- Review: Self\r\n  | Independent depending on the change.\r\n  | SDD | Free |\r\n"
               b"- SDD: Lite\r\n| Policy | Value |\r\n|:---|---:|\r\n| Roadmap | Auto |\r\n")
        policy.write_bytes(raw)
        api = f"/api/projects/{project_id}"
        view = self.ok("GET", api + "/setup")["policy"]
        self.assertFalse(view["values"]["Review"]["editable"])
        self.assertTrue(view["values"]["SDD"]["editable"])
        self.assertTrue(view["values"]["Roadmap"]["editable"])
        status, rejected = self.api("POST", api + "/policy", {"path": view["path"], "revision": view["revision"],
                                                              "values": {"Review": "Independent"}})
        self.assertEqual((status, rejected["error"], policy.read_bytes()), (409, "policy_value_not_editable", raw))
        self.ai.replies["claude"] = claude_reply({"values": {"Review": "Cross"}})
        preview, result = self.run_request(project_id, "claude", "policy")
        self.assertNotIn("Review", preview["request"]["target"]["keys"])
        self.assertEqual((result["error"], policy.read_bytes()), ("proposal_invalid", raw))
        self.ai.replies["claude"] = claude_reply({"values": {"SDD": "Full", "Roadmap": "Managed"}})
        _, result = self.run_request(project_id, "claude", "policy")
        self.assertEqual(result["outcome"], "applied")
        self.assertEqual(policy.read_bytes(), raw.replace(b"Lite", b"Full").replace(b"Auto", b"Managed"))

    def test_example_in_an_ordinary_list_paragraph_survives_save_and_approved_ai(self):
        for name, newline, bullet, header in (("crlf", "\r\n", "-", "| Policy | Value |"),
                                               ("lf", "\n", "2.", "Policy | Value")):
            with self.subTest(name=name):
                repo, project_id = self.project(name)
                source = repo / ".baton/project.md"
                api = f"/api/projects/{project_id}"
                indent = " " * (len(bullet) + 1)
                raw = newline.join((f"{bullet} Copy the example row", indent + "| Review | Self |",
                                    indent + "into the documentation.", "", indent + "| Validation | Auto |",
                                    "- SDD: Lite", header, "| --- | --- |", "| Checker | Auto |",
                                    "", "```md", "- SDD: Free", "```", "")).encode()
                source.write_bytes(raw)
                policy = self.ok("GET", api + "/setup")["policy"]
                self.assertFalse(policy["values"]["Review"]["editable"])
                self.assertFalse(policy["values"]["Validation"]["editable"])
                status, body = self.api("POST", api + "/policy", {"path": policy["path"], "revision": policy["revision"],
                                                                 "values": {"Review": "Cross"}})
                self.assertEqual((status, body.get("error"), source.read_bytes()), (409, "policy_value_not_editable", raw))
                self.ai.replies["claude"] = claude_reply({"values": {"Review": "Cross"}})
                preview, result = self.run_request(project_id, "claude", "policy")
                self.assertNotIn("Review", preview["request"]["target"]["keys"])
                self.assertEqual((result["delivered"], result["error"], source.read_bytes()), (True, "proposal_invalid", raw))
                self.ok("POST", api + "/policy", {"path": policy["path"], "revision": policy["revision"],
                                                   "values": {"SDD": "Managed"}})
                expected = raw.replace(b"- SDD: Lite", b"- SDD: Managed")
                self.assertEqual(source.read_bytes(), expected)
                self.ai.replies["claude"] = claude_reply({"values": {"Checker": "Required"}})
                _, result = self.run_request(project_id, "claude", "policy")
                self.assertEqual((result["outcome"], source.read_bytes()),
                                 ("applied", expected.replace(b"| Checker | Auto |", b"| Checker | Required |")))

                # A separate declaration of the example's own key is still an editable legacy value.
                both = raw + (newline + "Review = Independent" + newline).encode()
                self.assertEqual(ls._edit_policy(both, {"Review": "Cross"}), both.replace(b"= Independent", b"= Cross"))

    def test_flat_provider_and_policy_assignments_survive_save_and_approved_ai(self):
        fields = ["Roadmap: Auto", "SDD: Lite", "Review: Self", "Validation: Merge", "Checker: Auto"]
        for position, provider, newline in ((0, "Provider: Codex", "\n"), (3, "Providers = Claude Code, Codex", "\r\n"),
                                            (5, "공급자: Antigravity", "\n")):
            with self.subTest(provider=provider):
                repo, project_id = self.project(f"flat-{position}")
                path = repo / ".baton/project.md"
                raw = newline.join(["# Settings", "", *fields[:position], provider, *fields[position:]]).encode()
                path.write_bytes(raw)
                api = f"/api/projects/{project_id}"
                view = self.ok("GET", api + "/setup")["policy"]
                self.assertEqual((view["state"], view["path"]), ("identified", ".baton/project.md"))
                self.assertCountEqual(view["editable_keys"], ls.POLICY_KEYS)
                self.assertEqual([view["values"][key]["value"] for key in ls.POLICY_KEYS],
                                 ["Auto", "Lite", "Self", "Merge", "Auto"])
                self.ok("POST", api + "/policy", {"path": view["path"], "revision": view["revision"],
                                                  "values": {"Review": "Cross"}})
                saved = raw.replace(b"Review: Self", b"Review: Cross")
                self.assertEqual(path.read_bytes(), saved)
                self.ai.replies["claude"] = claude_reply({"values": {"Review": "Auto", "SDD": "Full"}})
                preview, result = self.run_request(project_id, "claude", "policy")
                self.assertCountEqual(preview["request"]["target"]["keys"], ls.POLICY_KEYS)
                self.assertEqual((result["delivered"], result["outcome"]), (True, "applied"))
                self.assertEqual(path.read_bytes(), saved.replace(b"Review: Cross", b"Review: Auto")
                                 .replace(b"SDD: Lite", b"SDD: Full"))

    def test_flat_provider_metadata_does_not_make_illustrative_assignments_writable(self):
        for i, context in enumerate(("Provider: Codex\nNotes: Example", "Provider: Claude Code for examples",
                                     "The following values illustrate setup.\nProvider: Antigravity",
                                     "\ufeffOrca: enabled for the next example", "Orca: off\nUnrelated: enabled",
                                     "Skills: use these examples", "Revision: see the example below",
                                     "Feature intent: Claude Agent Teams=on for this example",
                                     "Feature intent: Describe these settings=on",
                                     "기능 의도: 세션 재개=나중에 결정", "Personal preference: Claude Agent Teams=on")):
            with self.subTest(context=context):
                repo, project_id = self.project(f"notes-{i}")
                path = repo / ".baton/project.md"
                raw = (context + "\nReview: Self\n\nSDD: Lite\n").encode()
                path.write_bytes(raw)
                api = f"/api/projects/{project_id}"
                view = self.ok("GET", api + "/setup")["policy"]
                self.assertFalse(view["values"]["Review"]["editable"])
                status, body = self.api("POST", api + "/policy", {"path": view["path"], "revision": view["revision"],
                                                                 "values": {"Review": "Cross"}})
                self.assertEqual((status, body["error"], path.read_bytes()), (409, "policy_value_not_editable", raw))
                self.ai.replies["claude"] = claude_reply({"values": {"Review": "Cross"}})
                preview, result = self.run_request(project_id, "claude", "policy")
                self.assertNotIn("Review", preview["request"]["target"]["keys"])
                self.assertEqual((result["error"], path.read_bytes()), ("proposal_invalid", raw))
                self.ok("POST", api + "/policy", {"path": view["path"], "revision": view["revision"],
                                                  "values": {"SDD": "Full"}})
                self.assertEqual(path.read_bytes(), raw.replace(b"SDD: Lite", b"SDD: Full"))

    def test_bom_and_setup_metadata_survive_single_value_saves(self):
        values = {"Roadmap": "Auto", "SDD": "Lite", "Review": "Self", "Validation": "Merge", "Checker": "Auto"}
        fields = [f"{key}: {value}" for key, value in values.items()]
        other, _ = self.project("unrelated-project")
        other_before = tree(other)
        cases = (
            ("short-name", "utf-8", "\r\n", ["Provider: Claude Code", "Feature intent: Agent Teams=on", *fields]),
            ("full-name", "utf-8", "\r\n", ["Provider: Claude Code", "Feature intent: Claude Agent Teams=on", *fields]),
            ("bom-provider", "utf-8-sig", "\r\n", ["Provider: Codex", *fields]),
            ("orca", "utf-8", "\r\n", ["Provider: Codex", "Orca: enabled", *fields]),
            ("both", "utf-8-sig", "\n", ["Orca: disabled", *fields[:2], "공급자: Claude", *fields[2:], ""]),
            ("first-value", "utf-8-sig", "\r\n", [fields[2], *fields[:2], "Providers = Claude Code / Codex",
                                                 "Skills: `baton-flow`, orca-cli",
                                                 "기능 의도: Codex 네이티브 멀티 에이전트, `multi_agent_v2`=enabled, "
                                                 "`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`, 세션 재개:사용, 스킬 등록, Subagent/팀",
                                                 "Pinned revision: `v1.2.3`", "Canonical path: `docs/정책.md`",
                                                 *fields[3:], "Orca = 권장"]),
        )
        for name, encoding, newline, rows in cases:
            with self.subTest(name=name):
                repo, project_id = self.project(name)
                path = repo / ".baton/project.md"
                raw = newline.join(rows).encode(encoding)
                path.write_bytes(raw)
                (repo / "notes.txt").write_bytes(b"neighbor\r\n")
                before = tree(repo)
                api = f"/api/projects/{project_id}"
                view = self.ok("GET", api + "/setup")["policy"]
                self.assertEqual(view["state"], "identified")
                self.assertCountEqual(view["editable_keys"], values)
                self.assertEqual({k: v["value"] for k, v in view["values"].items()}, values)
                self.ok("POST", api + "/policy", {"path": view["path"], "revision": view["revision"],
                                                  "values": {"Review": "Cross"}})
                saved = raw.replace(b"Review: Self", b"Review: Cross")
                self.assertEqual(tree(repo), {**before, view["path"]: saved})
                self.assertEqual(tree(other), other_before)
                self.ai.replies["claude"] = claude_reply({"values": {"Review": "Auto"}})
                preview, result = self.run_request(project_id, "claude", "policy")
                self.assertCountEqual(preview["request"]["target"]["keys"], values)
                self.assertEqual((result["delivered"], result["outcome"]), (True, "applied"))
                self.assertEqual(tree(repo), {**before, view["path"]: saved.replace(b"Review: Cross", b"Review: Auto")})
                self.assertEqual(tree(other), other_before)

    def test_provider_and_orca_are_never_editable_policy_values(self):
        repo, project_id = self.project("readonly-metadata")
        path = repo / ".baton/project.md"
        source = "Provider: Codex\nOrca: enabled\nFeature intent: Claude Agent Teams=on\nReview: Self"
        path.write_bytes(source.encode("utf-8-sig"))
        before = tree(repo)
        api = f"/api/projects/{project_id}"
        view = self.ok("GET", api + "/setup")["policy"]
        self.assertEqual(view["state"], "identified")
        for key, value in (("Provider", "Claude"), ("Orca", "disabled"), ("Feature intent", "Claude Agent Teams=off")):
            with self.subTest(key=key):
                status, error = self.api("POST", api + "/policy", {"path": view["path"], "revision": view["revision"],
                                                                  "values": {key: value}})
                self.assertEqual((status, error["error"], tree(repo)), (400, "policy_invalid", before))
                self.ai.replies["claude"] = claude_reply({"values": {key: value}})
                preview, result = self.run_request(project_id, "claude", "policy")
                self.assertNotIn(key, preview["request"]["target"]["keys"])
                self.assertEqual((result["delivered"], result["error"], tree(repo)), (True, "proposal_invalid", before))

    def test_final_apply_rechecks_the_exact_bytes_it_replaces(self):
        """Even if a view went stale between reading and writing, the write itself refuses a Task."""
        repo, project_id = self.fixture()
        before = tree(repo)
        relative = "docs/kind-task.md"
        task = repo / relative
        raw = task.read_bytes()
        stale = {"state": "identified", "path": relative, "writable": True, "revision": ls._sha(raw),
                 "values": ls._parse_policy(raw)}
        setup = self.httpd.setup
        with mock.patch.object(setup, "policy", return_value=stale):
            with self.assertRaises(ls.SetupError) as raised:
                setup._apply_policy(project_id, repo, relative, ls._sha(raw), {"Review": "Self"})
        self.assertEqual((raw, raised.exception.code, raised.exception.status),
                         (task.read_bytes(), "policy_source_protected", 409))
        self.assertEqual(tree(repo), before)

    def test_approved_nested_policy_becoming_a_bom_task_keeps_its_new_bytes(self):
        repo, project_id = self.fixture()
        before = tree(repo)
        policy = repo / "docs/policy/baton.md"
        task_bytes = (repo / "docs/kind-task.md").read_bytes()
        self.ai.during = lambda: policy.write_bytes(task_bytes)
        self.ai.replies["claude"] = claude_reply({"values": {"Roadmap": "Full"}})
        preview, result = self.run_request(project_id, "claude", "policy")
        self.assertEqual(preview["request"]["target"]["path"], "docs/policy/baton.md")
        self.assertEqual(result["error"], "policy_source_changed")
        self.assertEqual(policy.read_bytes(), task_bytes)
        self.unchanged_except(repo, before, "docs/policy/baton.md")


class ConfirmationWindowTests(SetupServerCase):
    def test_duplicate_arriving_right_after_token_use_sees_in_progress_not_403(self):
        """F5: the operation is recorded in the same store transition that consumes the approval."""
        _, project_id = self.project("A")
        plan = self.ok("POST", f"/api/projects/{project_id}/install-preview", {"host": "codex"})["plan"]
        body = {"host": "codex", "revision": plan["revision"], "confirmation": plan["confirmation"]}
        store = self.httpd.sessions
        original = store.authorize
        seen = {}

        def authorize(kind, **kwargs):
            decision = original(kind, **kwargs)
            if kind == "privileged" and decision.allowed and "started" not in seen:
                # Exactly between token use and the operation: a second submission of the same approval.
                seen["started"] = True
                worker = threading.Thread(target=lambda: seen.__setitem__(
                    "duplicate", self.api("POST", f"/api/projects/{project_id}/install", body)))
                worker.start()
                worker.join(30)
            return decision

        with mock.patch.object(store, "authorize", side_effect=authorize):
            status, first = self.api("POST", f"/api/projects/{project_id}/install", body)
        self.assertEqual((status, first["outcome"]), (200, "installed"))
        status, duplicate = seen["duplicate"]
        self.assertEqual((status, duplicate["error"]), (409, "operation_in_progress"))
        self.assertEqual(len(self.install_run.calls), 1)


class PolicySourceTests(unittest.TestCase):
    """F1/F3/F7: SETUP section 5 sources, old and new documents, without guessing."""

    def setUp(self):
        self._folder = tempfile.TemporaryDirectory(prefix="lounge-policy-")
        self.addCleanup(self._folder.cleanup)
        self.root = Path(self._folder.name)

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def test_setup_section5_documents_without_block_are_read_and_edited_in_place(self):
        listed = "# 선택\n\n공급자: Codex\n\n- Roadmap: Auto\n- SDD: Free\n- Review: Auto\n- Validation: Auto\n- Checker: Auto\n"
        source = self.write(".baton/project.md", listed)
        view = ls.read_policy(self.root)
        self.assertEqual((view["state"], view["path"], view["format"], view["origins"], view["writable"]),
                         ("identified", ".baton/project.md", "document", ["conventional"], True))
        edited = ls._edit_policy(source.read_bytes(), {"Review": "Cross"})
        self.assertEqual(edited.decode("utf-8"), listed.replace("- Review: Auto", "- Review: Cross"))
        # A table, bold keys, lower-case and CRLF; a missing key is added in the same style.
        table = ("| 정책 | 값 | 메모 |\r\n|---|---|---|\r\n| **Roadmap** | `Auto` | 기본 |\r\n| sdd | lite | |\r\n"
                 "| Review | Auto | |\r\n| Validation | Merge | |\r\n")
        source.write_bytes(table.encode("utf-8"))
        values = ls.read_policy(self.root)["values"]
        self.assertEqual(values["Roadmap"], {"value": "Auto", "recognized": True, "editable": True})
        self.assertEqual(values["SDD"], {"value": "Lite", "recognized": True, "editable": True})
        self.assertEqual(values["Checker"], {"value": None, "recognized": False, "editable": True})
        edited = ls._edit_policy(table.encode("utf-8"), {"Roadmap": "Managed", "Checker": "Required"}).decode("utf-8")
        self.assertEqual(edited, table.replace("`Auto`", "`Managed`") + "| Checker | Required | |\r\n")
        bold = "- **Roadmap**: Auto\n- **SDD:** Lite (팀 합의)\n- Review = Self\n"
        source.write_bytes(bold.encode("utf-8"))
        values = ls.read_policy(self.root)["values"]
        self.assertEqual([values[k]["value"] for k in ("Roadmap", "SDD", "Review")], ["Auto", "Lite", "Self"])
        edited = ls._edit_policy(bold.encode("utf-8"), {"Roadmap": "Basic", "Validation": "Task"}).decode("utf-8")
        self.assertEqual(edited, "- **Roadmap**: Basic\n- **SDD:** Lite (팀 합의)\n- Review = Self\n- Validation = Task\n")
        self.assertEqual(edited.count("Roadmap"), 1, "no second Roadmap line is appended")
        # Option lists and prose are kept but not recognised.
        source.write_bytes("- Roadmap: Auto / Basic / Managed\n- SDD: off\n- Review: Self\n".encode("utf-8"))
        values = ls.read_policy(self.root)["values"]
        self.assertEqual((values["Roadmap"]["recognized"], values["Roadmap"]["editable"], values["SDD"]),
                         (False, False, {"value": "off", "recognized": False, "editable": True}))

    def test_only_unambiguous_assignments_are_values_and_prose_is_never_rewritten(self):
        """FIX-002 R2: a policy word inside a sentence, a list of choices or an example is prose."""
        values = [("- Review: Independent.", "Independent"), ("- Review: **Independent** <!-- 팀 합의 -->", "Independent"),
                  ("- Review: `Cross`", "Cross"), ("- Review: Self (팀 합의)", "Self"), ("| Review | Independent |", "Independent"),
                  ("- Review:", None), ("Review = Full", "Full")]
        for line, expected in values:
            with self.subTest(line=line):
                raw = (line + "\n- SDD: Lite\n").encode("utf-8")
                parsed = ls._parse_policy(raw)["Review"]
                self.assertEqual((parsed["value"], parsed["editable"]), (expected, True))
                edited = ls._edit_policy(raw, {"Review": "Auto"}).decode("utf-8")
                self.assertEqual(edited.count("Review"), 1)
                self.assertIn("Auto", edited.splitlines()[0])
                first = line.replace(expected, "Auto", 1) if expected else line + " Auto"
                self.assertEqual(edited, first + "\n- SDD: Lite\n", "only the value token changes")
        prose = ["- Review: Independent review for L3 only", "Review: see the checklist below", "- Review: Auto / Self",
                 "| Review | Independent review for L3 |", "- Review: Independent (L3), Self otherwise",
                 "- Review: Independent\nreview for this project", "Review:\r\n  see the checklist",
                 "- Review: `Cross`\n  when the change affects two groups", "The default is\nReview: Self",
                 "- A sentence about\n  Review: Self"]
        for line in prose:
            with self.subTest(line=line):
                raw = (line + "\n- SDD: Lite\n").encode("utf-8")
                parsed = ls._parse_policy(raw)["Review"]
                self.assertEqual((parsed["recognized"], parsed["editable"]), (False, False))
                with self.assertRaises(ls.SetupError) as raised:
                    ls._edit_policy(raw, {"Review": "Self"})
                self.assertEqual(raised.exception.code, "policy_value_not_editable")
                self.assertEqual(ls._edit_policy(raw, {"SDD": "Full"}), raw.replace(b"- SDD: Lite", b"- SDD: Full"))
        # A policy word in prose that does not start the line is not even an entry.
        raw = "예: `Review: Self`처럼 적는다.\n- SDD: Lite\n".encode("utf-8")
        self.assertIsNone(ls._parse_policy(raw)["Review"]["value"])

        # Adding an absent key must leave the wrapped paragraph contiguous, including at EOF.
        paragraph = b"- Review: Self\r\n  when checking examples"
        for raw in (b"- SDD: Lite\r\n" + paragraph, paragraph):
            edited = ls._edit_policy(raw, {"Checker": "Required"})
            self.assertIn(paragraph, edited)
            self.assertEqual(ls._parse_policy(edited)["Checker"]["value"], "Required")

    def test_instruction_pointers_nested_documents_fences_and_block_documents(self):
        nested = self.write("docs/policy/baton.md", "# BATON\n\n- Roadmap: Managed\n- SDD: Managed\n")
        self.write("AGENTS.md", "규칙: [정책](docs/policy/baton.md#다섯-값), 예시는 아래.\n\n```markdown\n"
                   + ls.POLICY_START + "\n- Roadmap: Full\n" + ls.POLICY_END + "\n```\n")
        self.write("docs/guide.md", "예시:\n\n~~~\n" + ls.POLICY_START + "\n- SDD: Full\n" + ls.POLICY_END + "\n~~~\n")
        view = ls.read_policy(self.root)
        self.assertEqual((view["state"], view["path"], view["origins"]),
                         ("identified", "docs/policy/baton.md", ["pointed:AGENTS.md"]))
        self.assertEqual(view["values"]["Roadmap"]["value"], "Managed")
        # Claude import syntax and backticks point the same way.
        (self.root / "AGENTS.md").unlink()
        self.write("CLAUDE.md", "@docs/policy/baton.md\n")
        self.assertEqual(ls.read_policy(self.root)["origins"], ["pointed:CLAUDE.md"])
        # The earlier block format still works and only its inside counts.
        nested.unlink()
        block = self.write("docs/policy.md", "- Review: Full (블록 밖)\n" + ls.POLICY_START + "\n- Review: Cross\n"
                           + ls.POLICY_END + "\n")
        view = ls.read_policy(self.root)
        self.assertEqual((view["state"], view["path"], view["format"], view["values"]["Review"]["value"]),
                         ("identified", "docs/policy.md", "block", "Cross"))
        edited = ls._edit_policy(block.read_bytes(), {"SDD": "Lite"}).decode("utf-8")
        self.assertIn("- Review: Cross\n- SDD: Lite\n" + ls.POLICY_END, edited)

    def test_several_sources_free_text_missing_files_and_designation(self):
        self.assertEqual((ls.read_policy(self.root)["state"], ls.read_policy(self.root)["error"]),
                         ("missing", "policy_source_not_found"))
        prose = self.write(".baton/project.md", "Roadmap은 자동, SDD는 가볍게, Review는 사람이 한다. Validation도 본다.\n")
        view = ls.read_policy(self.root)
        self.assertEqual((view["state"], view["path"], view["error"]), ("unsupported", ".baton/project.md",
                                                                       "policy_values_unreadable"))
        prose.write_text("- Roadmap: Auto\n", encoding="utf-8")
        self.write("docs/policy.md", ls.POLICY_START + "\n- Roadmap: Basic\n" + ls.POLICY_END + "\n")
        view = ls.read_policy(self.root)
        self.assertEqual((view["state"], view["candidates"], view["values"]),
                         ("ambiguous", ["docs/policy.md", ".baton/project.md"], None))
        chosen = ls.read_policy(self.root, "docs/policy.md")
        self.assertEqual((chosen["state"], chosen["path"], chosen["designated"], chosen["origins"]),
                         ("identified", "docs/policy.md", "docs/policy.md", ["designated"]))
        self.assertEqual(ls.designate_check(self.root, "./docs\\policy.md"), "docs/policy.md")
        for value, code in (("AGENTS.md", "policy_source_instruction_file"), ("../x.md", "path_outside_project"),
                            ("docs/none.md", "policy_file_missing"), ("notes.txt", "policy_path_invalid"), ("", "policy_path_invalid")):
            with self.subTest(value=value):
                with self.assertRaises(ls.SetupError) as raised:
                    ls.designate_check(self.root, value)
                self.assertEqual(raised.exception.code, code)
        (self.root / "docs" / "policy.md").unlink()
        gone = ls.read_policy(self.root, "docs/policy.md")
        self.assertEqual((gone["state"], gone["error"], gone["path"]), ("missing", "policy_file_missing", "docs/policy.md"))
        self.write("docs/dup.md", "- Review: Self\n- Review: Cross\n")
        dup = ls.read_policy(self.root, "docs/dup.md")
        self.assertEqual((dup["state"], dup["error"]), ("ambiguous", "policy_duplicate_key"))


class PolicyServerTests(SetupServerCase):
    def test_old_and_new_documents_and_explicit_designation_over_the_shipped_api(self):
        repo, project_id = self.project("old", policy=False)
        (repo / "AGENTS.md").write_text("정책 정본: `docs/policy/baton.md`\n", encoding="utf-8")
        source = repo / "docs" / "policy" / "baton.md"
        source.parent.mkdir(parents=True)
        source.write_text("# 선택\n\n- **Roadmap**: Auto\n- SDD: Free\n", encoding="utf-8")
        view = self.ok("GET", f"/api/projects/{project_id}/setup")["policy"]
        self.assertEqual((view["state"], view["path"]), ("identified", "docs/policy/baton.md"))
        saved = self.ok("POST", f"/api/projects/{project_id}/policy",
                        {"path": view["path"], "revision": view["revision"], "values": {"Roadmap": "Full", "Checker": "Required"}})
        self.assertEqual(saved["status"], "saved")
        self.assertEqual(source.read_text(encoding="utf-8"),
                         "# 선택\n\n- **Roadmap**: Full\n- SDD: Free\n- Checker: Required\n")
        self.assertEqual((repo / "AGENTS.md").read_text(encoding="utf-8"), "정책 정본: `docs/policy/baton.md`\n")
        # A second holder makes it ambiguous; the user designates one path in the lounge only.
        (repo / ".baton").mkdir()
        (repo / ".baton" / "project.md").write_bytes(POLICY.encode("utf-8"))
        before = tree(repo)
        view = self.ok("GET", f"/api/projects/{project_id}/setup")["policy"]
        self.assertEqual((view["state"], set(view["candidates"])), ("ambiguous", {"docs/policy/baton.md", ".baton/project.md"}))
        chosen = self.ok("POST", f"/api/projects/{project_id}/policy-source", {"path": ".baton/project.md"})["policy"]
        self.assertEqual((chosen["state"], chosen["designated"]), ("identified", ".baton/project.md"))
        self.assertEqual(tree(repo), before, "designation writes nothing into the project")
        self.assertEqual(self.httpd.registry.project_settings(project_id)["value"], {"policy_source": ".baton/project.md"})
        self.assertEqual(self.ok("GET", f"/api/projects/{project_id}/setup")["policy"]["path"], ".baton/project.md")
        for path, status, code in (("AGENTS.md", 400, "policy_source_instruction_file"), ("../x.md", 400, "path_outside_project"),
                                   ("docs/none.md", 404, "policy_file_missing")):
            got, data = self.api("POST", f"/api/projects/{project_id}/policy-source", {"path": path})
            self.assertEqual((got, data["error"]), (status, code))
        cleared = self.ok("POST", f"/api/projects/{project_id}/policy-source", {"path": None})["policy"]
        self.assertEqual((cleared["state"], cleared["designated"]), ("ambiguous", None))
        # A new-format project (block) next to it is unaffected.
        new_repo, new_id = self.project("new")
        self.assertEqual(self.ok("GET", f"/api/projects/{new_id}/setup")["policy"]["format"], "block")
        self.assertEqual(self.httpd.registry.project_settings(new_id)["value"], {})


class CorrectionTests(SetupServerCase):
    def test_installer_preview_writes_no_bytecode_and_routing_reference_is_labelled_as_the_project_file(self):
        """F8 and F9."""
        copy = self.tmp / "baton-copy"
        shutil.copytree(ROOT / "skills" / "baton-flow", copy / "skills" / "baton-flow")
        (copy / "scripts").mkdir()
        shutil.copy2(INSTALLER, copy / "scripts" / "install_flow_skill.py")
        repo = make_repo(self.tmp / "R")
        previous = __import__("sys").dont_write_bytecode
        __import__("sys").dont_write_bytecode = False
        try:
            plan = ls.install_plan(ls.Installer(copy / "scripts" / "install_flow_skill.py"), str(repo), "codex")
        finally:
            __import__("sys").dont_write_bytecode = previous
        self.assertEqual(plan["state"], "install")
        self.assertEqual(sorted(p.name for p in (copy / "scripts").iterdir()), ["install_flow_skill.py"])
        reference = repo / "skills" / "baton-flow" / "references" / "model-routing.md"
        reference.parent.mkdir(parents=True)
        shutil.copy2(ROOT / "skills" / "baton-flow" / "references" / "model-routing.md", reference)
        view = ls.read_routing(repo)
        self.assertEqual((view["source"], view["path"], view["revision"]),
                         ("project_reference", "skills/baton-flow/references/model-routing.md",
                          "reference:" + ls._sha(reference.read_bytes())))
        (repo / "baton-routing.md").write_bytes(reference.read_bytes())
        self.assertEqual(ls.read_routing(repo)["source"], "project")


# --- the shipped page (offline DOM) -------------------------------------------------------------
class SetupPageTests(unittest.TestCase):
    HARNESS = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
class Element {
  children = []; events = {}; dataset = {}; value = ""; hidden = true; textContent = ""; checked = false;
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener(name, fn) { this.events[name] = fn; }
  fire(name) { return this.events[name]?.({preventDefault() {}}); }
}
const html = fs.readFileSync("src/baton/static/lounge.html", "utf8");
const nodes = Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m => [m[1], new Element()]));
const requests = [];
const stored = new Map([["baton.lounge.proof", "restored-tab"]]);
const ok = data => ({ok: true, status: 200, json: async () => data});
const fail = (status, data) => ({ok: false, status, json: async () => data});
const provider = (name, state) => ({provider: name, label: name === "codex" ? "Codex" : "Claude Code", state,
  reason: state === "logged_in" ? "subscription" : "not_logged_in", command: name + " status",
  verified_version: "1.0.0", version: "1.0.0", version_matches: true, model_source: "cli_default",
  observed_at: 1700000000, subscription: state === "logged_in"});
const project = {project_id: "A", name: "A", path: "/A", state: "active", revision: 1};
const policy = {state: "identified", path: ".baton/project.md", revision: "r1", candidates: [".baton/project.md"],
  writable: true, origins: ["conventional"], designated: null, format: "document",
  allowed: {Roadmap: ["Auto"], SDD: ["Free", "Lite"], Review: ["Auto", "Cross"], Validation: ["Auto"], Checker: ["Auto"]},
  values: {Roadmap: {value: "Off", recognized: false}, SDD: {value: "Free", recognized: true},
    Review: {value: "Auto", recognized: true}, Validation: {value: "Auto", recognized: true},
    Checker: {value: null, recognized: false}}};
const routing = {state: "ok", source: "packaged_default", path: null, revision: "absent", profile_sha256: "abc",
  active: {provider: "codex", preset: "standard"}, providers: ["codex", "claude"], presets: ["economy", "standard"],
  roles: [{role: "implement-local", label: "구현", choice: "codex sol medium normal", source: "preset", group: "writing"}]};
const plan = (host, target) => ({host, label: host === "codex" ? "Codex" : "Claude Code", target, destination: "/A",
  state: "install", files: ["SKILL.md", ".baton-flow-install.json"], file_count: 2, error: null,
  command: "python install_flow_skill.py --host " + host, revision: "rev-" + host, confirmation: "tok-" + host});
let routes = {
  "/api/projects": () => ok({projects: [project], settings: {last_selected: "A"}}),
  "/api/providers": () => ok({providers: [provider("codex", "logged_in"), provider("claude", "logged_out")]}),
  "/api/projects/A/setup": () => ok({project, policy, routing, providers: [provider("codex", "logged_in"),
    provider("claude", "logged_out")], installs: [{...plan("codex", ".agents/skills/baton-flow"), state: "install"}]}),
};
const flush = () => new Promise(resolve => setImmediate(resolve));
const settle = async () => { for (let i = 0; i < 20; i++) await flush(); };
const text = node => [node.textContent, ...node.children.map(text)].join(" ");
const find = (node, label) => node.children.find(c => c.textContent === label) || node.children.map(c => find(c, label)).find(Boolean);
vm.runInNewContext(fs.readFileSync("src/baton/static/lounge.js", "utf8"), {
  window: {location: {search: ""}}, URLSearchParams, Array, setTimeout: fn => setImmediate(fn),
  document: {getElementById: id => nodes[id], createElement: () => new Element()},
  sessionStorage: {getItem: k => stored.get(k), removeItem: k => stored.delete(k)},
  fetch: async (path, opts) => {
    requests.push({path, method: opts.method, body: opts.body && JSON.parse(opts.body)});
    const route = routes[path];
    return route ? route(opts) : fail(404, {error: "not_found"});
  }
});
"""

    def page(self, script):
        if shutil.which("node") is None:
            self.fail("node is required for the shipped page cases")
        done = subprocess.run(["node", "-"], input=self.HARNESS + "\n(async () => { await settle();\n"
                              + script + "\nconsole.log('completed'); })().catch(e => { console.error(e); process.exitCode = 1; });",
                              cwd=ROOT, capture_output=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "completed", "page assertions did not finish")

    def test_page_routing_conflict_reloads_the_reference_before_retry(self):
        self.page(r"""
const ref = {...routing, source: "project_reference", path: "skills/baton-flow/references/model-routing.md"};
let digest = "a".repeat(64);
routes["/api/projects/A/setup"] = () => ok({project, policy, routing: {...ref,
  profile_sha256: digest, revision: "reference:" + digest, roles: [{...ref.roles[0],
    choice: digest === "a".repeat(64) ? "codex sol medium normal" : "codex sol high normal"}]}, providers: [], installs: []});
let conflictSnapshot;
routes["/api/projects/A/routing"] = opts => {
  const body = JSON.parse(opts.body);
  if (body.profile_sha256 !== digest || body.revision !== "reference:" + digest)
    return fail(409, {error: "revision_conflict", differences: [], current: conflictSnapshot});
  return ok({status: "saved", routing: {...routing, source: "project", path: "baton-routing.md"},
    next_task: {provider: "codex", preset: "standard", profile_sha256: digest}});
};
routes["/api/select"] = () => ok({project_id: "A"});
await find(nodes.projects, "선택").fire("click"); await settle();
assert.ok(nodes["routing-source"].textContent.includes(ref.path));
digest = "b".repeat(64);
await nodes["routing-save"].fire("click"); await settle();
assert.equal(nodes.conflict.hidden, false);
assert.ok(text(nodes["conflict-list"]).includes("라우팅 문서의 리비전이 바뀌었습니다"));
assert.ok(!text(nodes["conflict-list"]).includes("읽은 값"), "no invented previous value");
conflictSnapshot = {role_choices: {"implement-local": "codex sol high normal"}};
await nodes["routing-save"].fire("click"); await settle();
assert.ok(text(nodes["conflict-list"]).includes("implement-local: 읽은 값 codex sol medium normal → 현재 codex sol high normal"));
await find(nodes["conflict-list"], "다시 읽기").fire("click"); await settle();
await nodes["routing-save"].fire("click"); await settle();
const sent = requests.filter(r => r.path === "/api/projects/A/routing").map(r => r.body);
assert.deepEqual(sent.map(b => b.profile_sha256), ["a".repeat(64), "a".repeat(64), digest]);
assert.deepEqual(sent.map(b => b.revision), sent.map(b => "reference:" + b.profile_sha256));
assert.ok(nodes["routing-source"].textContent.includes("출처: baton-routing.md"));
""")

    def test_page_shows_both_hosts_and_refreshes_only_the_chosen_one(self):
        self.page(r"""
const cards = nodes.providers.children;
assert.equal(cards.length, 2);
assert.deepEqual(cards.map(c => c.dataset.provider), ["codex", "claude"]);
assert.ok(text(cards[0]).includes("구독 로그인됨"));
assert.ok(text(cards[1]).includes("로그인 필요"));
assert.ok(text(cards[0]).includes("codex status"));
const codexCard = cards[0];
routes["/api/providers/claude/refresh"] = () => ok(provider("claude", "logged_in"));
const before = requests.length;
await find(cards[1], "다시 확인").fire("click"); await settle();
assert.deepEqual(requests.slice(before).map(r => r.method + " " + r.path), ["POST /api/providers/claude/refresh"]);
assert.equal(nodes.providers.children[0], codexCard);
assert.ok(text(nodes.providers.children[1]).includes("구독 로그인됨"));
assert.equal(nodes.setup.hidden, false);
assert.ok(nodes["policy-source"].textContent.includes(".baton/project.md"));
assert.ok(nodes["routing-source"].textContent.includes("기본 제공 문서"));
""")

    def test_page_installs_both_hosts_with_separate_approvals_and_partial_results(self):
        self.page(r"""
nodes["install-codex"].checked = true; nodes["install-claude"].checked = true;
routes["/api/projects/A/install-preview"] = opts => {
  const host = JSON.parse(opts.body).host;
  return ok({plan: plan(host, host === "codex" ? ".agents/skills/baton-flow" : ".claude/skills/baton-flow")});
};
let release;
routes["/api/projects/A/install"] = opts => JSON.parse(opts.body).host === "codex"
  ? new Promise(r => release = () => r(ok({host: "codex", outcome: "installed", error: null, readback: {state: "unchanged"}})))
  : fail(409, {error: "install_plan_changed"});
await nodes["install-preview"].fire("click"); await settle();
const cards = nodes["install-plans"].children;
assert.equal(cards.length, 2);
assert.ok(text(cards[0]).includes(".agents/skills/baton-flow"));
assert.ok(text(cards[1]).includes(".claude/skills/baton-flow"));
const approveCodex = find(cards[0], "승인하고 설치 (Codex)");
const approveClaude = find(cards[1], "승인하고 설치 (Claude Code)");
assert.ok(approveCodex && approveClaude);
approveCodex.fire("click"); approveCodex.fire("click"); await settle();
const installs = () => requests.filter(r => r.path === "/api/projects/A/install");
assert.deepEqual(installs().map(r => r.body), [{host: "codex", revision: "rev-codex", confirmation: "tok-codex"}]);
release(); await settle();
await approveClaude.fire("click"); await settle();
assert.deepEqual(installs().map(r => r.body.host), ["codex", "claude"]);
assert.ok(text(cards[0]).includes("설치 완료"));
assert.ok(text(cards[0]).includes("이미 같은 버전 설치됨"));
assert.ok(text(cards[1]).includes("미리보기 뒤 설치 대상이 바뀌어"));
assert.ok(find(cards[1], "다시 미리보기 (Claude Code)"));
assert.equal(find(cards[0], "다시 미리보기 (Codex)"), undefined);
""")

    def test_page_policy_save_sends_only_changes_and_shows_conflict_differences(self):
        self.page(r"""
const selects = nodes["policy-fields"].children.filter(c => c.dataset.key);
assert.deepEqual(selects.map(s => s.dataset.key), ["Roadmap", "SDD", "Review", "Validation", "Checker"]);
assert.equal(selects[0].value, "Off");
assert.ok(text(selects[0]).includes("인식 못함"));
selects[2].value = "Cross";
routes["/api/projects/A/policy"] = () => fail(409, {error: "revision_conflict",
  differences: [{field: "Review", read: "Auto", current: "Independent"}]});
await nodes["policy-save"].fire("click"); await settle();
const sent = requests.filter(r => r.path === "/api/projects/A/policy");
assert.equal(sent.length, 1);
assert.deepEqual(sent[0].body.values, {Review: "Cross"});
assert.equal(sent[0].body.revision, "r1");
assert.equal(nodes.conflict.hidden, false);
assert.ok(text(nodes["conflict-list"]).includes("Review: 읽은 값 Auto → 현재 Independent"));
// Ending the session removes every protected value of the new panels.
routes["/api/session/end"] = () => ok({state: "session_ended"});
await nodes["end-session"].fire("click"); await settle();
assert.equal(nodes.setup.hidden, true);
assert.equal(nodes.providers.children.length, 0);
assert.equal(nodes["policy-fields"].children.length, 0);
assert.equal(nodes["install-plans"].children.length, 0);
assert.equal(nodes["policy-source"].textContent, "");
""")

    def test_page_install_retry_re_previews_only_the_failed_host(self):
        """F6: the other host's pending card is neither re-previewed nor replaced."""
        self.page(r"""
nodes["install-codex"].checked = true; nodes["install-claude"].checked = true;
routes["/api/projects/A/install-preview"] = opts => {
  const host = JSON.parse(opts.body).host;
  return ok({plan: plan(host, host === "codex" ? ".agents/skills/baton-flow" : ".claude/skills/baton-flow")});
};
routes["/api/projects/A/install"] = () => ok({host: "codex", outcome: "failed", error: "installation_io_error",
  readback: {state: "install"}});
await nodes["install-preview"].fire("click"); await settle();
const claudeCard = nodes["install-plans"].children[1];
await find(nodes["install-plans"].children[0], "승인하고 설치 (Codex)").fire("click"); await settle();
const previews = () => requests.filter(r => r.path === "/api/projects/A/install-preview");
const before = previews().length;
await find(nodes["install-plans"].children[0], "다시 미리보기 (Codex)").fire("click"); await settle();
assert.deepEqual(previews().slice(before).map(r => r.body.host), ["codex"]);
assert.equal(nodes["install-plans"].children.length, 2);
assert.equal(nodes["install-plans"].children[1], claudeCard);
assert.ok(find(claudeCard, "승인하고 설치 (Claude Code)"), "the pending Claude approval survives");
assert.ok(find(nodes["install-plans"].children[0], "승인하고 설치 (Codex)"));
""")

    def test_page_ai_request_conveys_target_and_permissions_and_reads_state_only_when_done(self):
        """F2: the normal page sends one approval, follows the operation and re-reads afterwards."""
        self.page(r"""
const request = {host: "claude", purpose: "routing", destination: "/A", project_id: "A",
  target: {path: "baton-routing.md", revision: "absent", keys: ["active.provider", "active.preset"]},
  permissions: {tools: "none", cli: "claude -p --tools \"\"", working_folder: "empty_temporary_folder",
    model_writes: false, apply: "baton_validates_then_writes", write_paths: ["baton-routing.md"],
    write_keys: ["active.provider", "active.preset"], bound_revision: "absent", network_installs: false,
    credentials: false, git: false, model_login: "subscription_only", timeout_seconds: 300,
    hooks_plugins_skills: "user_disabled", managed_policy: "applies_if_present"},
  prompt: "BATON 라운지의 설정 요청이다.\n대상 프로젝트 ID: A"};
routes["/api/projects/A/ai-preview"] = () => ok({preview: {request, revision: "rv", host_state: "logged_in",
  confirmation: "tok-ai"}});
nodes["ai-host"].value = "claude"; nodes["ai-purpose"].value = "routing";
await nodes["ai-preview"].fire("click"); await settle();
const shown = nodes["ai-preview-text"].textContent;
for (const phrase of ["대상 프로젝트: /A", "모델 라우팅 정리", "Claude", "baton-routing.md", "모델 쓰기 없음",
    "도구 없음", "사용자 hook·plugin·skill 끔", "관리자 정책과 관리 플러그인의 hook은 있으면 적용됨",
    "300초", "대상 프로젝트 ID: A"]) assert.ok(shown.includes(phrase), phrase);
assert.equal(nodes["ai-approve"].hidden, false);
let polls = 0;
routes["/api/projects/A/ai-request"] = () => ({ok: true, status: 202,
  json: async () => ({state: "running", operation: "op1", host: "claude", purpose: "routing"})});
routes["/api/projects/A/operations/op1"] = () => { polls += 1; return ok(polls < 3 ? {operation: "op1", state: "running"}
  : {operation: "op1", state: "done", status: 200, result: {host: "claude", purpose: "routing", outcome: "applied",
     error: null, proposal: {active: {provider: "claude", preset: "economy"}}, readback: {}}}); };
const setups = () => requests.filter(r => r.path === "/api/projects/A/setup").length;
const before = setups();
nodes["ai-approve"].fire("click"); nodes["ai-approve"].fire("click");
for (let i = 0; i < 10; i++) await settle();
const sent = requests.filter(r => r.path === "/api/projects/A/ai-request");
assert.deepEqual(sent.map(r => r.body), [{host: "claude", purpose: "routing", revision: "rv", confirmation: "tok-ai"}]);
assert.equal(polls, 3);
assert.equal(setups(), before + 1, "project state is read once, after the operation");
const order = requests.map(r => r.path);
assert.ok(order.lastIndexOf("/api/projects/A/setup") > order.lastIndexOf("/api/projects/A/operations/op1"));
assert.ok(nodes["ai-result"].textContent.includes("AI 제안을 검사해 적용함"));
assert.ok(nodes["ai-result"].textContent.includes("claude · economy"));
// A failed run tells the user to start again from a new preview.
routes["/api/projects/A/ai-request"] = () => ({ok: true, status: 202, json: async () => ({state: "running", operation: "op2"})});
routes["/api/projects/A/operations/op2"] = () => ok({operation: "op2", state: "done", status: 200,
  result: {outcome: "failed", error: "cli_not_found", proposal: null, readback: {}}});
await nodes["ai-preview"].fire("click"); await settle();
nodes["ai-approve"].fire("click");
for (let i = 0; i < 6; i++) await settle();
assert.ok(nodes["ai-result"].textContent.includes("CLI를 찾지 못함"));
assert.ok(nodes["ai-result"].textContent.includes("요청 미리보기부터 다시"));
// A source that cannot be identified is refused before any approval exists.
routes["/api/projects/A/ai-preview"] = () => fail(409, {error: "policy_source_ambiguous"});
await nodes["ai-preview"].fire("click"); await settle();
assert.ok(nodes["ai-result"].textContent.includes("정책 정본 후보가 여럿입니다"));
assert.equal(nodes["ai-approve"].hidden, true);
// FIX-002: Codex is refused before launch; a failed pre-delivery check names only setting names.
const blocked = {...request, host: "codex", permissions: {...request.permissions, cli: null, tools: "blocked",
  blocked: "host_isolation_unsupported"}};
routes["/api/projects/A/ai-preview"] = () => ok({preview: {request: blocked, revision: "rv2", host_state: "logged_in",
  host_check: {host: "codex", ok: false, error: "host_isolation_unsupported", findings: []}}});
await nodes["ai-preview"].fire("click"); await settle();
assert.equal(nodes["ai-approve"].hidden, true);
assert.ok(nodes["ai-preview-text"].textContent.includes("이 AI로는 요청하지 않음"));
assert.ok(nodes["ai-preview-text"].textContent.includes("실행: 없음"));
assert.ok(nodes["ai-result"].textContent.includes("파일 읽기를 막는 설정을 확인하지 못해"));
routes["/api/projects/A/ai-preview"] = () => ok({preview: {request, revision: "rv3", host_state: "logged_in",
  host_check: {host: "claude", ok: false, error: "billing_blocked", findings: ["settings.apiKeyHelper"],
    executable: "C:/x/claude.exe", version: "2.1.333", verified_version: "2.1.332", version_matches: false}}});
await nodes["ai-preview"].fire("click"); await settle();
assert.equal(nodes["ai-approve"].hidden, true);
assert.ok(nodes["ai-result"].textContent.includes("구독이 아닌 과금 경로"));
assert.ok(nodes["ai-result"].textContent.includes("settings.apiKeyHelper"));
assert.ok(nodes["ai-preview-text"].textContent.includes("실행 파일: C:/x/claude.exe · 버전 2.1.333 (검증 버전 2.1.332과 다름)"));
// A refusal at delivery time says nothing was sent.
routes["/api/projects/A/ai-preview"] = () => ok({preview: {request, revision: "rv4", host_state: "logged_in",
  host_check: {ok: true}, confirmation: "tok-4"}});
routes["/api/projects/A/ai-request"] = () => ({ok: true, status: 202, json: async () => ({state: "running", operation: "op4"})});
routes["/api/projects/A/operations/op4"] = () => ok({operation: "op4", state: "done", status: 200,
  result: {outcome: "failed", error: "host_changed", delivered: false, findings: [], proposal: null, readback: {}}});
await nodes["ai-preview"].fire("click"); await settle();
nodes["ai-approve"].fire("click");
for (let i = 0; i < 6; i++) await settle();
assert.ok(nodes["ai-result"].textContent.includes("승인 뒤 CLI 실행 파일·버전·설정이 바뀌어"));
assert.ok(nodes["ai-result"].textContent.includes("AI에 요청을 보내지 않았습니다"));
""")

    def test_page_policy_states_offer_one_explicit_source_without_guessing(self):
        """F1/F3: ambiguous, free-text and missing sources are explained; the user designates one."""
        self.page(r"""
const view = p => ok({project, routing, installs: [], providers: [provider("codex", "logged_in"), provider("claude", "logged_out")],
  policy: {allowed: policy.allowed, values: null, revision: null, path: null, designated: null, origins: [], writable: false,
    format: null, candidate_count: (p.candidates || []).length, ...p}});
routes["/api/select"] = () => ok(project);
const reload = async () => { await find(nodes.projects.children[0], "선택").fire("click"); await settle(); };
routes["/api/projects/A/setup"] = () => view({state: "ambiguous", error: "policy_source_ambiguous",
  candidates: ["docs/a.md", ".baton/project.md"]});
await reload();
assert.ok(nodes["policy-source"].textContent.includes("2곳"));
assert.equal(nodes["policy-save"].hidden, true);
const rows = nodes["policy-candidates"].children;
assert.deepEqual(rows.map(r => r.textContent), ["docs/a.md", ".baton/project.md"]);
routes["/api/projects/A/policy-source"] = () => ok({project_id: "A", policy: {...policy, path: ".baton/project.md",
  designated: ".baton/project.md", origins: ["designated"]}});
await find(rows[1], "이 문서를 정본으로 지정").fire("click"); await settle();
assert.deepEqual(requests.filter(r => r.path === "/api/projects/A/policy-source").map(r => r.body), [{path: ".baton/project.md"}]);
assert.ok(nodes["policy-source"].textContent.includes("라운지에서 지정"));
assert.equal(nodes["policy-save"].hidden, false);
// FIX-002: a prose policy line is shown but cannot be changed; Task documents are named as excluded.
routes["/api/projects/A/setup"] = () => view({...policy, state: "identified", path: "docs/policy.md", writable: true,
  protected: ["docs/tasks/current.md"], values: {...policy.values,
    Review: {value: "Independent review for L3 only", recognized: false, editable: false}}});
await reload();
const selects = nodes["policy-fields"].children.filter(c => c.dataset.key);
assert.equal(selects.find(c => c.dataset.key === "Review").disabled, true);
assert.notEqual(selects.find(c => c.dataset.key === "SDD").disabled, true);
assert.ok(nodes["policy-source"].textContent.includes("Task 문서는 정본 후보에서 뺐습니다: docs/tasks/current.md"));
routes["/api/projects/A/setup"] = () => view({state: "invalid", error: "policy_source_protected", path: "docs/tasks/current.md",
  designated: "docs/tasks/current.md"});
await reload();
assert.ok(nodes["policy-source"].textContent.includes("Task 문서라 정책 정본으로 쓰지 않습니다"));
assert.equal(nodes["policy-save"].hidden, true);
routes["/api/projects/A/setup"] = () => view({state: "unsupported", error: "policy_values_unreadable", path: ".baton/project.md",
  candidates: [".baton/project.md"]});
await reload();
assert.ok(nodes["policy-source"].textContent.includes("다섯 값을 읽을 수 없습니다"));
assert.equal(nodes["policy-designate"].hidden, false);
routes["/api/projects/A/setup"] = () => view({state: "missing", error: "policy_source_not_found"});
await reload();
assert.ok(nodes["policy-source"].textContent.includes("정책 정본 없음"));
assert.equal(nodes["policy-designate"].hidden, false);
nodes["policy-path"].value = "docs/team/policy.md";
routes["/api/projects/A/policy-source"] = () => fail(400, {error: "policy_source_instruction_file"});
await nodes["policy-designate-save"].fire("click"); await settle();
assert.deepEqual(requests.filter(r => r.path === "/api/projects/A/policy-source").slice(-1)[0].body, {path: "docs/team/policy.md"});
assert.ok(nodes.message.textContent.includes("지침 파일은 정본으로 지정하지 않습니다"));
""")


if __name__ == "__main__":
    unittest.main()
