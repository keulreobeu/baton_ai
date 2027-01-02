"""Throwaway: what happens on Windows around an install."""
import sys, os, subprocess, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import qualify_upgrade as q
work = Path(tempfile.mkdtemp(prefix="bt-")).resolve(); old = Path(sys.argv[1]).resolve()
new = q.build(work, "9.9.9"); pc = q.Installed(work)
def raw(*command, env=None, timeout=120):
    d = subprocess.run([str(c) for c in command], cwd=pc.project, env={**pc.env, **(env or {})}, capture_output=True, timeout=timeout)
    return d.returncode, d.stdout, d.stderr
pc.install(old); print("old", pc.version())
pc.install(new); print("new", pc.version())
for page in ("cp949", "cp1252", None):
    env = {"PYTHONIOENCODING": page} if page else {}
    for command in (["--help"], ["inbox", "--task", "없는작업"], ["status", "--task", "NONE"], ["create", "--request", "none.json"], ["skills"], ["lounge"]):
        code, out, err = raw(pc.baton_program, *command, env=env)
        print(page, command, code, len(out), out[:160], err[-300:])
for name in ("chats", "credentials"):
    p = subprocess.Popen([str(pc.baton_program), name, "--no-browser"], cwd=pc.project, env=pc.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    time.sleep(6); alive = p.poll()
    print(name, "running", alive is None)
    code, out, err = raw(pc.python, "-m", "pip", "install", "--force-reinstall", "--no-deps", new)
    print("upgrade while running", code, out[-600:], err[-900:])
    print("works after", raw(pc.baton_program, "status"), raw(pc.python, "-m", "baton", "status"))
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True); print(p.stdout.read()[-500:])
    code, out, err = raw(pc.python, "-m", "pip", "install", "--force-reinstall", "--no-deps", new)
    print("again", code, out[-300:], err[-300:], raw(pc.baton_program, "status")[:2])
    print("left", [str(x) for x in pc.venv.rglob("~*")][:10])
# A project that keeps the skill in Git, with the Git for Windows default.
(pc.project / ".gitignore").write_text(".local_runtime/\n__pycache__/\n"); (pc.project / "src").mkdir(); (pc.project / "src/a.py").write_text("a = 1\n")
(pc.project / "tests").mkdir(); (pc.project / "tests/__init__.py").write_text(""); (pc.project / "tests/test_a.py").write_text("import unittest\nclass A(unittest.TestCase):\n    def test_a(self): pass\n")
pc.git("init", "-q", "-b", "main")
for name, value in (("user.name", "t"), ("user.email", "t@example.invalid"), ("core.autocrlf", "true")): pc.git("config", name, value)
pc.run([pc.python, pc.venv / "share/baton/scripts/install_flow_skill.py", "--host", "claude", "--destination", pc.project])
pc.git("add", "."); pc.git("commit", "-q", "-m", "i"); pc.baton("write-limit", "--set", "off")
pc.ask("create", **q.task("CRLF")); code, row = pc.baton("run", "--task", "CRLF", expected=None)
print("committed skill, autocrlf", code, row["state"], row["result"].get("reason"), row["result"].get("provider_check"))
