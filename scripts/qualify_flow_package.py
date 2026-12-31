"""Build/install BATON in a temporary scratch directory; no network/model calls."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile


def main():
    root = Path(__file__).resolve().parents[1]
    # Deeply nested worktrees can exceed the Windows wheel builder's path limit.
    work = Path(tempfile.mkdtemp(prefix="baton-pq-"))
    source = work / "s"; source.mkdir()
    shutil.copy2(root / "pyproject.toml", source / "pyproject.toml")
    shutil.copy2(root / "setup.py", source / "setup.py")
    shutil.copy2(root / "SETUP.md", source / "SETUP.md")
    (source / "docs").mkdir()
    shutil.copy2(root / "docs/setup-policies.md", source / "docs/setup-policies.md")
    shutil.copytree(root / "src/baton", source / "src/baton", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(root / "skills", source / "skills")
    (source / "scripts").mkdir(); shutil.copy2(root / "scripts/install_flow_skill.py", source / "scripts/install_flow_skill.py")
    (source / "tooling").mkdir(); shutil.copy2(root / "tooling/pstack-source.json", source / "tooling/pstack-source.json")
    temporary = work / "tmp"; temporary.mkdir()
    environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PIP_NO_INDEX="1", PIP_DISABLE_PIP_VERSION_CHECK="1",
                       TEMP=str(temporary), TMP=str(temporary), TMPDIR=str(temporary))

    def run(arguments, expected=(0,)):
        result = subprocess.run(arguments, cwd=work, env=environment, capture_output=True, text=True, encoding="utf-8", timeout=120)
        if result.returncode not in expected:
            raise RuntimeError("package_qualification_failed: " + (result.stdout + result.stderr)[-1500:])
        return result

    # A build folder that an earlier build left behind must not bring the lounge back.
    stale = source / "build/lib/baton"; stale.mkdir(parents=True)
    (stale / "lounge_old.py").write_text("")
    wheels = work / "wheels"; wheels.mkdir()
    installed = work / "installed"
    run([sys.executable, "-m", "pip", "wheel", str(source), "--no-deps", "--no-build-isolation", "--no-index", "--wheel-dir", str(wheels)])
    wheel = next(wheels.glob("*.whl"))
    with zipfile.ZipFile(wheel) as archive: packed = set(archive.namelist())
    kept = {path.relative_to(source / "src").as_posix() for path in (source / "src/baton").rglob("*") if path.is_file() and not path.name.startswith("lounge")}
    assert not [name for name in packed if "lounge" in name], "lounge_in_release"
    assert kept <= packed, sorted(kept - packed)
    run([sys.executable, "-m", "pip", "install", "--no-deps", "--no-index", "--target", str(installed), str(wheel)])
    # Confirm the normal venv data scheme as well as the explicit --target layout.
    venv = work / "venv"
    run([sys.executable, "-m", "venv", "--without-pip", str(venv)])
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    run([sys.executable, "-m", "pip", "--python", str(python), "install", "--no-deps", "--no-index", str(wheel)])
    setup_path = run([str(python), "-I", "-c", "from pathlib import Path; import sysconfig; "
                      "print(Path(sysconfig.get_path('data')) / 'share/baton/SETUP.md')"])
    environment.update(PYTHONPATH=str(installed), ORCA_CLI_COMMAND="missing-orca-qualification", BATON_HOME=str(work / "home"))
    help_result = run([sys.executable, "-B", "-m", "baton", "--help"])
    assert "runtime" in help_result.stdout and "evidence" in help_result.stdout
    before = set(work.rglob("state.sqlite3"))
    doctor = json.loads(run([sys.executable, "-B", "-m", "baton", "runtime", "doctor"], expected=(3,)).stdout)
    assert doctor["available"] is False and doctor["live_qualified"] is False
    assert set(work.rglob("state.sqlite3")) == before
    helper = installed / "share/baton/scripts/install_flow_skill.py"
    assert helper.is_file()
    run([sys.executable, "-B", str(helper), "--host", "codex", "--destination", str(work / "workspace")])
    assert (work / "workspace/.agents/skills/baton-flow/SKILL.md").is_file()
    routing_ref = Path("skills/baton-flow/references/model-routing.md")
    assert (work / "workspace/.agents" / routing_ref).read_bytes() == (root / routing_ref).read_bytes()
    for command in ([sys.executable, "-B", "-X", "utf8", "-m", "baton"],
                    [str(python), "-I", "-X", "utf8", "-m", "baton"]):
        routing = json.loads(run([*command, "routing", "show"]).stdout)
        assert len(routing["roles"]) == 37
        assert "lounge" not in run([*command, "--help"]).stdout
        assert json.loads(run([*command, "lounge"], expected=(2,)).stdout)["error"] == "lounge_not_included"
        assert routing["roles"]["implement-local"]["choice"]["effort"] == "medium"
        assert Path(routing["path"]).read_bytes() == (root / routing_ref).read_bytes()
    # The chat page opens without the lounge. Opening it collects nothing and asks no AI.
    page = subprocess.Popen([str(python), "-I", "-X", "utf8", "-m", "baton", "chats", "--no-browser"], cwd=work, env=environment,
                            stdout=subprocess.PIPE, text=True, encoding="utf-8")
    try:
        address = re.search(r"http://127\.0\.0\.1:\S+", page.stdout.readline())
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        assert address and opener.open(address.group(), timeout=30).status == 200
    finally:
        page.kill(); page.wait(); page.stdout.close()
    # The normal install recognises its own skill without an approval.
    run([str(python), "-I", "-c", "from baton import skills; assert skills._shipped()"])
    for entry in (installed / "share/baton/SETUP.md", Path(setup_path.stdout.strip())):
        assert entry.read_bytes() == (root / "SETUP.md").read_bytes()
        assert "](docs/setup-policies.md)" in entry.read_text(encoding="utf-8")
        assert (entry.parent / "docs/setup-policies.md").read_bytes() == (root / "docs/setup-policies.md").read_bytes()
    print(json.dumps({"status": "PASS", "wheel": wheel.name, "isolated_import": True,
                      "missing_orca_local_cli": True, "doctor_state_writes": 0, "installed_skill_integrity": True,
                      "setup_documents_installed": True, "routing_resource_installed": True, "lounge_left_out": True, "chat_page_opens": True,
                      "provider_calls": 0, "artifact_root": str(work)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
