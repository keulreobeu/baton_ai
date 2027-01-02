"""Install a released BATON, keep real work with it, upgrade it and check that nothing is lost (UPGRADE-001).

Everything is in one new temporary folder. No model is called: the built-in mock does the work.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CHECK = ["python", "-m", "unittest", "discover", "-s", "tests", "-t", "."]
VAULT = """
import sys
from baton.credential_vault import CredentialVault
vault = CredentialVault()
if sys.argv[1] == "save":
    folder = vault.create_folder("업데이트 시험")
    saved = vault.add_credential(folder_id=folder["id"], provider_id="generic", alias="시험 키", api_key="not-a-real-key-123")
    print(saved["id"])
else:
    assert vault.get_secret(sys.argv[2]) == "not-a-real-key-123"
    vault.key_store.delete()
"""


class Installed:
    """One virtual environment, the work folder of a person and their BATON_HOME."""

    def __init__(self, work):
        # A Korean name and a space, as in many Windows user folders.
        self.place = work / "사용자 폴더"; self.place.mkdir()
        self.venv, self.project, self.home = self.place / "venv", self.place / "내 프로젝트", self.place / "home"
        self.scripts = self.venv / ("Scripts" if os.name == "nt" else "bin")
        self.python = self.scripts / ("python.exe" if os.name == "nt" else "python")
        self.baton_program = self.scripts / ("baton.exe" if os.name == "nt" else "baton")
        for folder in (self.project, self.place / "user", self.place / "local"): folder.mkdir()
        self.env = {**{key: value for key, value in os.environ.items() if key.upper() not in {"PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING"}
                        and not key.upper().startswith(("CLAUDE_", "CODEX_", "GEMINI_", "XDG_", "BATON_"))},  # these name folders of the person who runs this
                    "BATON_HOME": str(self.home), "HOME": str(self.place / "user"), "USERPROFILE": str(self.place / "user"),
                    "PYTHONIOENCODING": "cp949",  # what a pipe gets on a Korean Windows, where most answers are read by an AI
                    "LOCALAPPDATA": str(self.place / "local"), "PATH": str(self.scripts) + os.pathsep + os.environ["PATH"], "PIP_DISABLE_PIP_VERSION_CHECK": "1", "ORCA_CLI_COMMAND": "missing-orca-qualification"}
        self.run([sys.executable, "-m", "venv", str(self.venv)], cwd=work)

    def run(self, command, *, cwd=None, expected=(0,)):
        done = subprocess.run([str(item) for item in command], cwd=cwd or self.project, env=self.env, capture_output=True, timeout=600)
        text = done.stdout.decode("cp949", errors="replace")
        if expected is not None and done.returncode not in expected:
            raise RuntimeError(f"{command[1:6]} ended with {done.returncode}: {(text + done.stderr.decode('cp949', errors='replace'))[-2500:]}")
        return done.returncode, text

    def install(self, wheel, *more, expected=(0,)):
        return self.run([self.python, "-m", "pip", "install", "--upgrade", *more, wheel], cwd=self.place, expected=expected)

    def baton(self, *arguments, expected=(0,)):
        """The answer of the real `baton` program."""
        code, text = self.run([self.baton_program, *arguments], expected=expected)
        answer = json.loads(text)
        return answer if expected is not None else (code, answer)

    def ask(self, *arguments, **request):
        """A command that reads its request from a file."""
        path = self.place / "request.json"; path.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
        return self.baton(*arguments, "--request", str(path))

    def git(self, *arguments, cwd=None):
        return self.run(["git", *arguments], cwd=cwd)[1].strip()

    def version(self):
        return self.run([self.python, "-c", "import importlib.metadata as m, baton; print(m.version('baton-ai'))"])[1].strip()

    def records(self):
        """Every row of every database, and the settings files."""
        found = {}
        for folder in (self.project / ".local_runtime", self.home, self.place / "local"):
            for path in sorted(folder.rglob("*")) if folder.exists() else []:
                name = path.relative_to(self.place).as_posix()
                if path.suffix == ".sqlite3":
                    with closing(sqlite3.connect(path)) as db:
                        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
                            found[name, table] = sorted(map(repr, db.execute(f'SELECT * FROM "{table}"')))
                elif path.suffix == ".json" and path.is_relative_to(self.home): found[name, None] = [path.read_text(encoding="utf-8")]
        return found


def task(name, **execution):
    return {"task_id": name, "objective": f"{name} 작업", "scope": {"allowed_paths": [f"src/{name.lower()}.py"]}, "acceptance_criteria": ["AC1"],
            "validation": [{"argv": CHECK, "acs": ["AC1"]}], "execution": {"preferred_provider": "mock", **execution}}


def reviewed(pc, name):
    """Bring a Task to the point where only a person's approval is missing, as its AI would."""
    pc.ask("create", **task(name))
    row = pc.baton("run", "--task", name, expected=(0, 3))
    tree = Path(row["worktree"]); (tree / "src").mkdir(exist_ok=True)
    (tree / f"src/{name.lower()}.py").write_text("value = 1\n", encoding="utf-8", newline="\n")
    row = pc.baton("validate", "--task", name)
    assert row["state"] == "REVIEW_REQUIRED" and row["result"]["validation_passed"], row
    candidate = pc.place / f"candidate-{name}"; base = row["result"]["base_commit"]
    pc.git("worktree", "add", "--detach", str(candidate), base)
    shutil.copy2(tree / f"src/{name.lower()}.py", candidate / f"src/{name.lower()}.py")
    pc.git("add", ".", cwd=candidate); pc.git("commit", "-q", "-m", name, cwd=candidate)
    sha = pc.git("rev-parse", "HEAD", cwd=candidate)
    pc.ask("evidence", "record", "--task", name, kind="candidate", candidate_root=str(candidate), candidate_sha=sha)
    proof = {"candidate_sha": sha, "base_sha": base}
    pc.ask("evidence", "record", "--task", name, kind="review", reviewer_worker="other-reviewer", verdict="PASS", findings=[], identity_authority="operator_attested", **proof)
    pc.ask("evidence", "record", "--task", name, kind="integration", integration_root=str(candidate), integration_sha=sha, **proof)


def use(pc, old):
    """Ordinary use of the old version: every kind of record it can write."""
    for folder in ("src", "tests", "docs"): (pc.project / folder).mkdir(parents=True)
    (pc.project / "src/base.py").write_text("value = 0\n", encoding="utf-8")
    (pc.project / "tests/__init__.py").write_text("", encoding="utf-8")
    (pc.project / "tests/test_base.py").write_text("import unittest\n\nclass BaseTests(unittest.TestCase):\n    def test_base(self): self.assertTrue(True)\n", encoding="utf-8")
    source = pc.project / "docs/guide.md"; source.write_bytes("# 운영\n\n확인한 절차.\n".encode())
    (pc.project / ".gitignore").write_text(".local_runtime/\n__pycache__/\n.claude/\n", encoding="utf-8")
    pc.git("init", "-q", "-b", "main")
    for name, value in (("user.name", "Offline test"), ("user.email", "offline@example.invalid"), ("core.autocrlf", "false")): pc.git("config", name, value)
    pc.git("add", "."); pc.git("commit", "-q", "-m", "start")
    share = json.loads(pc.run([pc.python, "-c", "import json, sysconfig; print(json.dumps(sysconfig.get_path('data')))"])[1])
    pc.run([pc.python, Path(share) / "share/baton/scripts/install_flow_skill.py", "--host", "claude", "--destination", pc.project])
    pc.baton("autocommit", "--enable")
    if old != "0.1.0": pc.baton("write-limit", "--set", "off")  # a test computer has no Codex to limit the checks with
    reviewed(pc, "APPROVED"); pc.baton("approve", "--task", "APPROVED", "--reviewer", "user")
    row = pc.baton("status", "--task", "APPROVED")
    assert row["state"] == "COMPLETED" and row["result"].get("commit_sha"), row["result"]
    reviewed(pc, "WAITING")
    pc.ask("create", **task("READY", max_attempts=3)); pc.ask("create", **task("PAUSED")); pc.baton("pause", "--task", "PAUSED")
    pc.ask("create", **task("FAILED", mock_outcomes=["auth"])); pc.baton("run", "--task", "FAILED", expected=(0, 3))
    if old == "0.1.0": pc.ask("create", **task("OLD-PAID", preferred_provider="gms", fallback_provider="codex"))
    pc.baton("quota-window", "config", "--enabled", "true", "--dry-run", "true")
    pc.baton("memory", "add", "--author", "user", "--topic", "rules", "--kind", "decision", "--body", "업데이트해도 남아야 하는 메모")
    section = {name: "오프라인 시험에서 확인한 내용" for name in ("purpose", "situation", "cause", "procedure", "cautions", "verification")}
    pc.ask("wiki", "event", event_id="EVENT-1", event_type="task_verified", task_id="TASK-FIX", verified=True, validation_passed=True,
           reasons=["explicit_request"], knowledge={"key": "OPERATIONS", "title": "운영 안내", "project": "practice", "module": "harness", "owner": "operator",
               "environment": "offline", "version": "1", "kind": "guide", "risk": "low", "sections": {**section, "references": "docs/guide.md"},
               "sources": [{"path": "docs/guide.md", "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}]},
           review={"reviewer": "agent-codex", "evidence_checked": True, "semantic_checked": True,
                   "catalog_hash": pc.baton("wiki", "catalog")["hash"], "independent_topic": True})
    assert pc.baton("wiki", "search", "--query", "운영")["documents"]
    if old != "0.1.0":
        pc.baton("notify", "--enable", expected=(0, 2, 3))
        (pc.home / "settings.json").write_text('{"disabled_ais": ["antigravity"]}', encoding="utf-8")


def kept(pc, before):
    """Look at everything with the new version first. Looking may add rows and never changes or removes one."""
    for command in (("status",), ("inbox",), ("routing", "report"), ("providers",), ("metrics", "runs"), ("wiki", "catalog"), ("wiki", "metrics"), ("memory", "list"),
                    ("quota-window", "status"), ("knowledge", "search", "--query", "메모"), ("rd", "list"), ("group", "list"), ("notify",), ("autocommit",)):
        pc.baton(*command)
    after = pc.records()
    lost = {name: [row for row in rows if row not in after.get(name, [])] for name, rows in before.items()}
    lost = {"/".join(filter(None, name)): rows[:2] for name, rows in lost.items() if rows}
    assert not lost, f"records_changed_by_upgrade: {lost}"
    return sum(map(len, before.values()))


def go_on(pc, old):
    """Go on with what the old version left."""
    told = pc.baton("skills", "update")["skills"]
    assert [row["status"] for row in told] == ["updated" if old == "0.1.0" else "unchanged"], told
    states = {row["id"]: row["state"] for row in pc.baton("status")}
    assert states["APPROVED"] == "COMPLETED" and states["PAUSED"] == "PAUSED", states
    assert pc.baton("autocommit")["enabled"] is True
    if old == "0.1.0": pc.baton("write-limit", "--set", "off")
    assert pc.baton("quota-window", "status")["config"]["enabled"] is True
    assert "남아야" in json.dumps(pc.baton("memory", "list"), ensure_ascii=False)
    assert pc.baton("wiki", "search", "--query", "운영")["documents"]
    assert pc.baton("report", "--task", "APPROVED")["result"]["commit_sha"]
    assert pc.baton("approve", "--task", "WAITING", "--reviewer", "user")["state"] == "COMPLETED"
    # The skill kept in Git, with what Git for Windows does by default.
    pc.git("config", "core.autocrlf", "true"); pc.git("add", "-f", ".claude"); pc.git("commit", "-q", "-m", "skill")
    # The same request again is the same Task, not a conflict.
    pc.ask("create", **task("READY", max_attempts=3))
    row = pc.baton("run", "--task", "READY", expected=(0, 3))
    assert row["state"] == "REVIEW_REQUIRED", row
    pc.baton("resume", "--task", "PAUSED")
    assert pc.baton("run", "--task", "PAUSED", expected=(0, 3))["state"] == "REVIEW_REQUIRED"
    pc.baton("retry", "--task", "FAILED")
    # A character that the code page lacks: the command did its work, and its answer arrives whole.
    sign = {**task("SIGN"), "objective": "표시 – ✅ 🎉"}
    assert pc.ask("create", **sign)["task"]["objective"] == sign["objective"]
    if old == "0.1.0":
        row = pc.baton("run", "--task", "OLD-PAID", expected=(0, 3))
        assert row["state"] in {"BLOCKED", "FAILED", "WAITING_FOR_PROVIDER"}, row
        pc.baton("cancel", "--task", "OLD-PAID")


def build(work, version):
    """A wheel of this checkout with a later version number."""
    source = work / "s"; source.mkdir()
    for name in ("pyproject.toml", "setup.py", "SETUP.md"): shutil.copy2(ROOT / name, source / name)
    (source / "docs").mkdir(); shutil.copy2(ROOT / "docs/setup-policies.md", source / "docs/setup-policies.md")
    shutil.copytree(ROOT / "docs/templates", source / "docs/templates")
    for name in ("src/baton", "skills"): shutil.copytree(ROOT / name, source / name, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    for name in ("scripts/install_flow_skill.py", "tooling/pstack-source.json"):
        (source / name).parent.mkdir(exist_ok=True); shutil.copy2(ROOT / name, source / name)
    project = source / "pyproject.toml"; text = project.read_text(encoding="utf-8")
    current = next(line for line in text.splitlines() if line.startswith("version = "))
    project.write_text(text.replace(current, f'version = "{version}"'), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "pip", "wheel", str(source), "--no-deps", "--wheel-dir", str(work / "wheels")], check=True, capture_output=True, timeout=600)
    return next((work / "wheels").glob("*.whl"))


def upgrade(old_wheel, new_wheel, work, *, vault):
    pc = Installed(work)
    pc.install(old_wheel); old = pc.version()
    use(pc, old)
    script = work / "vault.py"; script.write_text(VAULT, encoding="utf-8")
    if vault:
        pc.run([pc.python, "-m", "pip", "install", "cryptography>=42"])
        saved = pc.run([pc.python, "-X", "utf8", script, "save"])[1].strip()
    before = pc.records()
    pc.install(new_wheel); new = pc.version()
    assert new != old
    with zipfile.ZipFile(new_wheel) as archive: names = {name for name in archive.namelist() if name.startswith("baton/")}
    folder = Path(json.loads(pc.run([pc.python, "-c", "import baton, json; print(json.dumps(baton.__path__[0]))"])[1]))
    left = {path.relative_to(folder.parent).as_posix() for path in folder.rglob("*") if path.is_file() and "__pycache__" not in path.parts} - names
    assert not left, f"old_files_left: {sorted(left)}"
    rows = kept(pc, before)
    go_on(pc, old)
    if vault:
        assert pc.baton("credentials-list")["status"] == "ok"
        pc.run([pc.python, "-X", "utf8", script, "read", saved])
    return pc, {"from": old, "to": new, "records": rows, "vault": vault}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", nargs="+", type=Path, help="Wheels of released versions")
    parser.add_argument("--new", type=Path, help="The new wheel; without it one is built from this checkout")
    parser.add_argument("--vault", action="store_true", help="Also save a made-up API key. This uses the real key store of this computer, so only on a throwaway computer.")
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="baton-up-")).resolve()
    new = args.new or build(work, "9.9.9")
    for number, old in enumerate(args.old):
        folder = work / str(number); folder.mkdir()
        _, result = upgrade(old.resolve(), new.resolve(), folder, vault=args.vault)
        print(json.dumps({"status": "PASS", **result, "provider_calls": 0, "artifact_root": str(folder)}, ensure_ascii=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
