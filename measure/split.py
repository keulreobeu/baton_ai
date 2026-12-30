"""Temporary measurement only: run the whole suite in groups and report times. Never verification evidence."""
import json, os, subprocess, sys, time, unittest, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"; os.environ["PYTHONPATH"] = str(ROOT / "src")
from scripts.verify_environment import prepare_git_path
TOGETHER = ("test_assurance", "test_rd", "test_auto_review")  # tests/git_sites.py compares these in one process
# Average seconds of the two offline jobs of run 52752917455 (60a215f)
SECONDS = json.loads((ROOT / "measure/seconds.json").read_text())

def flat(suite):
    for x in suite:
        if isinstance(x, unittest.TestSuite): yield from flat(x)
        else: yield x

def groups(count):
    tests = list(flat(unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))))
    units = {}
    for t in tests:
        m = type(t).__module__.split(".")[-1]
        if m == "test_verification_shadow":
            sib = units.setdefault("_shadow", []); sib.append(t); continue
        units.setdefault("together" if m in TOGETHER else m, []).append(t)
    shadow = units.pop("_shadow")
    cost = {k: (sum(SECONDS[m] for m in TOGETHER) if k == "together" else SECONDS.get(k, 1)) for k in units}
    for i in range(4):
        units[f"shadow{i}"] = shadow[i::4]; cost[f"shadow{i}"] = SECONDS["test_verification_shadow"] / 4
    out = [[0, []] for _ in range(count)]
    for k in sorted(units, key=lambda k: -cost[k]):
        g = min(out, key=lambda g: g[0]); g[0] += cost[k]; g[1] += units[k]
    assert sum(len(g[1]) for g in out) == len(tests)
    order = {id(t): i for i, t in enumerate(tests)}
    return [sorted(g[1], key=lambda t: order[id(t)]) for g in out], [round(g[0]) for g in out]

def probe(folder):
    """Seconds for 60 git processes that write to a repository in this folder."""
    with tempfile.TemporaryDirectory(dir=folder) as d:
        run = lambda *a: subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", *a], cwd=d, check=True, capture_output=True)
        run("init", "-q"); s = time.perf_counter()
        for i in range(20):
            Path(d, f"{i}.txt").write_text(str(i)); run("add", "-A"); run("commit", "-qm", str(i)); run("rev-parse", "HEAD")
        return round(time.perf_counter() - s, 2)

def main():
    prepare_git_path()
    mode, count = sys.argv[1], int(sys.argv[2])
    if mode == "one":
        index = int(sys.argv[3]); g, est = groups(count); s = time.perf_counter()
        took = {}
        class Timed(unittest.TextTestResult):
            def startTest(self, t): self.began = time.perf_counter(); super().startTest(t)
            def stopTest(self, t): took[t.id()] = round(time.perf_counter() - self.began, 1); super().stopTest(t)
        r = unittest.TextTestRunner(verbosity=0, resultclass=Timed).run(unittest.TestSuite(g[index]))
        print("RESULT", json.dumps({"mode": "one", "count": count, "index": index, "tests": r.testsRun, "seconds": round(time.perf_counter() - s, 1),
              "estimate": est[index], "failures": len(r.failures), "errors": len(r.errors), "skipped": len(r.skipped), "slowest": sorted(took.items(), key=lambda x: -x[1])[:12]}), flush=True)
        return not r.wasSuccessful()
    if mode == "all":  # every group at once on this one machine
        s = time.perf_counter()
        ps = [subprocess.Popen([sys.executable, "-X", "utf8", __file__, "one", str(count), str(i)], cwd=ROOT) for i in range(count)]
        codes = [p.wait() for p in ps]
        print("RESULT", json.dumps({"mode": "all", "count": count, "seconds": round(time.perf_counter() - s, 1), "codes": codes})); return any(codes)
    if mode == "probe":
        temp = tempfile.gettempdir(); out = {"cpus": os.cpu_count(), "temp": Path(temp).drive or "/", "temp_seconds": [probe(None), probe(None)]}
        if Path("D:/").exists() and os.name == "nt": out["d_seconds"] = [probe("D:/"), probe("D:/")]
        out["workspace"] = ROOT.drive; print("PROBE", json.dumps(out))
if __name__ == "__main__": raise SystemExit(main())
