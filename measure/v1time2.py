"""Run in the clone, PYTHONPATH=src.
python v1time2.py ids <base> <ids.json>              only plan, save the selected IDs
python v1time2.py run <base> <ids.json|-> <split|all>  time a V1 with 4 workers; "-" = the planner's own selection"""
import json, sys, time
from pathlib import Path
from types import SimpleNamespace
root = Path.cwd().resolve()
sys.path[:0] = [str(root), str(root / "src")]
import baton.orchestrator as o
from scripts import ci_plan
assert Path(o.__file__).resolve().is_relative_to(root), o.__file__
mode, base, ids = sys.argv[1:4]
if mode == "ids":
    plan = ci_plan.plan(root, base=base, stage="in_progress")
    Path(ids).write_text(json.dumps(plan["selected_ids"]), encoding="utf-8")
    print(json.dumps({"tier": plan["effective_tier"], "selected": len(plan["selected_ids"])})); sys.exit()
o.FAST_WORKERS = 4
if sys.argv[4] == "all": o.SLOW_TESTS = ()
if ids != "-":
    wanted, real = set(json.loads(Path(ids).read_text(encoding="utf-8"))), ci_plan.plan
    def plan(tree, **kw):
        found = real(tree, **kw)
        have = {i for items in ci_plan.inventory(tree)["modules"].values() for i in items}
        return {**found, "selected_ids": sorted(wanted & have), "required_ids": [], "required_modules": []}
    o.validation_planner = lambda *a, **k: SimpleNamespace(**{**vars(ci_plan), "plan": plan})
orc = o.Orchestrator.__new__(o.Orchestrator)
orc.queue_checks = False
orc.store = SimpleNamespace(get=lambda t: {"result": {"validation": []}})
task = {"task_id": "BENCH", "execution": {"total_timeout_seconds": 3000, "timeout_seconds": 300},
        "validation": [{"argv": ["python", "-c", "pass"], "acs": ["A"]}]}
start = time.monotonic()
p = orc.validate(task, root, lambda: None, stage="in_progress", target_base=base)[0]["planner"]
print(json.dumps({"seconds": round(time.monotonic() - start, 1), "tier": p["effective_tier"], "selected": len(p["selected_ids"]),
    "left_out": p.get("deferred", {}).get("tests", 0), "status": p["actual_status"], "complete": p["execution_complete"],
    "tests": [c["test_count"] for c in p["executed_checks"] if c["test_count"]],
    "failed_output": [c["output"][-600:] for c in p["executed_checks"] if c["exit_code"]]}))
