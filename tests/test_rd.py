"""RD-001: bounded experiments. Fake providers and a tiny real evaluation; no model is called."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from baton import quota_wait, rd
from baton.contracts import HarnessError
from baton.execution import ExecutionResult
from baton.isolation import git
from baton.managed import ManagedStore, validate as validate_task
from baton.managed_cli import main
from baton.orchestrator import Orchestrator

EVALUATE = '''import json, os, sys, time
from pathlib import Path
exec(Path("model/run.py").read_text(encoding="utf-8")) if Path("model/run.py").is_file() else None
print("steps 10")
print(json.dumps({"score": float(Path("model/value.txt").read_text(encoding="utf-8"))}))
'''


def said(cause): return json.dumps({"cause": cause, "reason": f"evidence for {cause}"})


class Proposer:
    """Writes the next planned value and diagnoses with the next planned cause."""
    def __init__(self, log, values, causes=()):
        self.log, self.values, self.causes, self.count = log, list(values), list(causes), 0

    def execute(self, task, context, cwd, stop):
        role = "diagnose" if task.get("_review") else "propose"
        self.log.append({"who": "proposer", "role": role, "context": context, "cwd": Path(cwd), "task": task})
        if role == "diagnose": return ExecutionResult(summary=said(self.causes.pop(0) if self.causes else "hypothesis"))
        value = self.values.pop(0); self.count += 1
        if isinstance(value, ExecutionResult): return value
        idea = f"idea {self.count}"
        if callable(value): idea = value(Path(cwd)) or idea
        elif value is not None: (Path(cwd) / "model/value.txt").write_text(str(value), encoding="utf-8")
        return ExecutionResult(summary=json.dumps({"hypothesis": idea, "change": "value"}))


class Critic:
    def __init__(self, log, causes=()):
        self.log, self.causes = log, list(causes)

    def execute(self, task, context, cwd, stop):
        self.log.append({"who": "critic", "role": "diagnose", "context": context, "cwd": Path(cwd), "task": task,
                         "value": (Path(cwd) / "model/value.txt").read_text(encoding="utf-8")})
        cause = self.causes.pop(0) if self.causes else ("none" if "The score improved." in context else "hypothesis")
        return cause if isinstance(cause, ExecutionResult) else ExecutionResult(summary=cause if cause.startswith("{") or " " in cause else said(cause))


class RDTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "repo"; (self.root / "model").mkdir(parents=True); (self.root / "bench").mkdir()
        (self.root / "model/value.txt").write_text("1.0", encoding="utf-8")
        (self.root / "bench/evaluate.py").write_text(EVALUATE, encoding="utf-8")
        (self.root / ".gitignore").write_text(".local_runtime/\n__pycache__/\n", encoding="utf-8")
        git(self.root, "init"); git(self.root, "config", "user.email", "offline@example.invalid"); git(self.root, "config", "user.name", "Offline test")
        git(self.root, "add", "."); git(self.root, "commit", "-m", "fixture")
        self.store = ManagedStore(self.root / ".local_runtime/harness-managed", self.root)
        self.x, self.log = rd.Experiments(self.store), []

    def body(self, name="EXP-1", **changes):
        return {"experiment_id": name, "objective": "raise the score", "metric": {"name": "score", "direction": "max", "noise": 0.1},
                "scope": {"allowed_paths": ["model"]}, "evaluation": {"argv": ["python", "bench/evaluate.py"], "timeout_seconds": 60},
                "proposer": {"provider": "claude"}, "critic": {"provider": "codex"}, "limits": {"experiments": 30}, **changes}

    def go(self, values, *, causes=(), critic=(), body=None):
        """Create and run one experiment with planned values: the stored row."""
        row = self.x.create(body or self.body())
        self.providers = {"claude": Proposer(self.log, values, causes), "codex": Critic(self.log, critic)}
        return rd.run(self.x, self.providers, row["id"])

    def again(self, name="EXP-1"):
        self.x.resume(name); return rd.run(self.x, self.providers, name)

    def halt(self, cwd):
        """A planned value that ends the run after the experiments before it."""
        self.x.control(next(n for n in self.x.names() if self.x.get(n)["lease"]), "pause")

    def folders(self): return sorted(p.name for p in (self.store.directory / "rd").iterdir() if p.is_dir())

    def outcomes(self, row): return [(n["outcome"], n["score"], n["cause"]) for n in row["nodes"]]

    def test_only_a_gain_above_the_noise_is_kept(self):
        row = self.go([1.05, 1.5, 1.4, self.halt])
        self.assertEqual((row["status"], row["result"]["reason"], row["result"]["baseline"]), ("paused", "pause_requested", 1.0))
        self.assertEqual(self.outcomes(row), [("discarded", 1.05, "hypothesis"), ("kept", 1.5, "none"), ("discarded", 1.4, "hypothesis")])
        best = row["result"]["best"]
        self.assertEqual((best["n"], best["score"], (Path(best["workspace"]) / "model/value.txt").read_text(encoding="utf-8")), (2, 1.5, "1.5"))
        self.assertEqual(self.folders(), [Path(best["workspace"]).name])
        self.assertEqual((self.root / "model/value.txt").read_text(encoding="utf-8"), "1.0")
        self.assertEqual(git(self.root, "status", "--porcelain").strip(), "")
        self.assertEqual(self.store.tasks(), [])
        # Lower is better, and the third experiment started from the kept files.
        row = self.go([0.95, 0.5], body=self.body("EXP-2", metric={"name": "score", "direction": "min", "noise": 0.1}, limits={"experiments": 2}))
        self.assertEqual([n["outcome"] for n in row["nodes"]], ["discarded"])

    def test_the_critic_is_blind_first_and_reads_only(self):
        self.go([1.5, 1.2, self.halt])
        critics = [e for e in self.log if e["who"] == "critic"]
        blind, second = critics[0], critics[1]
        self.assertEqual((blind["value"], second["value"]), ("1.0", "1.5"))
        for hidden in ("idea 1", "diff --git", "What was tried"): self.assertNotIn(hidden, blind["context"])
        for shown in ("idea 1", "+1.5", "Your own first view"): self.assertIn(shown, second["context"])
        self.assertTrue(all(e["task"]["execution"]["sandbox"] == "read-only" and e["task"]["_review"] for e in self.log if e["role"] == "diagnose"))
        self.assertTrue(all(str(e["cwd"]).startswith(str(self.store.directory / "reviews")) for e in critics))
        # On a failure the proposer states its own view before it hears the critic.
        order = [e["who"] for e in self.log if e["role"] == "diagnose"][2:]
        self.assertEqual(order, ["critic", "proposer", "critic"])
        proposer = [e for e in self.log if e["who"] == "proposer" and e["role"] == "diagnose"][0]
        self.assertNotIn("The other side says", proposer["context"])
        self.assertIn("-1.5", critics[-1]["context"]); self.assertIn("+1.2", critics[-1]["context"])

    def test_no_agreement_after_two_round_trips_goes_to_a_person(self):
        row = self.go([0.9], causes=["resources", "resources"], critic=["hypothesis", "hypothesis", "implementation"])
        node, = row["nodes"]
        self.assertEqual((row["status"], row["result"]["reason"], node["cause"], len(node["talk"])), ("paused", "cause_not_agreed", None, 5))
        row = self.go([0.9, self.halt], causes=["resources", "hypothesis"], critic=["hypothesis", "hypothesis"], body=self.body("EXP-2"))
        self.assertEqual((row["nodes"][0]["cause"], len(row["nodes"][0]["talk"])), ("hypothesis", 4))

    def test_only_a_refuted_idea_is_blocked(self):
        def repeat(cwd):
            (cwd / "model/value.txt").write_text("0.7", encoding="utf-8"); return "Idea  1"
        row = self.go([0.9, repeat, self.halt])
        self.assertEqual([(n["error"], n["cause"]) for n in row["nodes"]], [(None, "hypothesis"), ("repeats_a_refuted_idea", None)])
        self.log.clear()
        row = self.go([0.9, repeat, self.halt], causes=["resources"], critic=["resources", "resources"], body=self.body("EXP-2"))
        self.assertEqual([n["error"] for n in row["nodes"]], [None, None])
        second = [e for e in self.log if e["role"] == "propose"][1]["context"]
        self.assertIn('never try these again: []', second)
        self.assertIn('worth another try: [{"hypothesis": "idea 1", "cause": "resources"}]', second)

    def test_a_suspected_measurement_goes_to_a_person_also_on_a_gain(self):
        row = self.go([1.5], critic=["none", "measurement"])
        self.assertEqual((row["result"]["reason"], row["nodes"][0]["outcome"], row["result"]["best"]["n"]), ("measurement_suspected", "kept", 1))
        row = self.go([0.5], critic=["measurement", "measurement", "measurement"], body=self.body("EXP-2"))
        self.assertEqual(row["result"]["reason"], "measurement_suspected")

    def test_the_evaluation_is_fixed(self):
        for change, error in (({"scope": {"allowed_paths": ["bench"]}}, "evaluation_inside_scope"),
                              ({"evaluation": {"argv": ["python", "bench/missing.py"]}}, "evaluation_must_be_committed"),
                              ({"evaluation": {"argv": ["bash", "bench/evaluate.py"]}}, "invalid_evaluation")):
            with self.assertRaisesRegex(HarnessError, error): self.x.create(self.body(**change))
        (self.root / "bench/evaluate.py").write_text(EVALUATE + "#", encoding="utf-8")
        with self.assertRaisesRegex(HarnessError, "evaluation_must_be_committed"): self.x.create(self.body())
        (self.root / "bench/evaluate.py").write_text(EVALUATE, encoding="utf-8")
        def edit(cwd): (cwd / "bench/evaluate.py").write_text("print('{\"score\": 99}')", encoding="utf-8")
        row = self.go([edit, edit])
        self.assertEqual([(n["error"], n["score"]) for n in row["nodes"]], [("changed_files_outside_scope", None)] * 2)
        self.assertEqual(row["result"]["reason"], "same_failure_twice")
        # The evaluated code itself cannot swap it either.
        def swap(cwd): (cwd / "model/run.py").write_text("Path('bench/evaluate.py').write_text('x')", encoding="utf-8")
        row = self.go([swap, self.halt], body=self.body("EXP-2"))
        self.assertEqual((row["nodes"][0]["error"], row["result"]["best"]["n"]), ("evaluation_changed_files", 0))

    def test_failed_runs_are_never_kept_and_the_same_failure_twice_stops(self):
        def crash(cwd): (cwd / "model/run.py").write_text("raise SystemExit('boom %d' % os.getpid())", encoding="utf-8")
        row = self.go([crash, crash, 5], causes=["implementation"] * 2, critic=["implementation"] * 4)
        self.assertEqual(([n["error"] for n in row["nodes"]], row["result"]["reason"]), (["exit_code"] * 2, "same_failure_twice"))
        row = self.again()  # a person accepted it, so the search goes on
        self.assertEqual((row["nodes"][2]["outcome"], row["nodes"][2]["score"]), ("kept", 5.0))
        for text, error in (("print('no number')\nsys.exit(0)", "no_score"), ("print('{\"score\": NaN}')\nsys.exit(0)", "no_score"), ("time.sleep(30)", "timeout")):
            name = "EXP-" + str(len(self.x.names()) + 1)
            def write(cwd, text=text): (cwd / "model/run.py").write_text(text, encoding="utf-8")
            row = self.go([write, ExecutionResult("error", "auth")], body=self.body(name, evaluation={"argv": ["python", "bench/evaluate.py"], "timeout_seconds": 2}))
            self.assertEqual((row["nodes"][0]["error"], row["nodes"][0]["outcome"], row["result"]["reason"]), (error, "discarded", "provider_failed:auth"))

    def test_a_broken_baseline_stops_before_any_model_call(self):
        (self.root / "model/value.txt").write_text("x", encoding="utf-8"); git(self.root, "commit", "-qam", "broken")
        row = self.go([2])
        self.assertEqual((row["status"], row["result"]["reason"], self.log), ("paused", "baseline_failed:exit_code", []))

    def test_limits_and_checkpoints(self):
        row = self.go([1.5, 2, 2.5, 3], body=self.body(limits={"experiments": 4}))
        self.assertEqual((len(row["nodes"]), row["result"]["reason"]), (2, "checkpoint"))
        row = self.again(); self.assertEqual((len(row["nodes"]), row["result"]["reason"]), (3, "checkpoint"))
        row = self.again(); self.assertEqual((len(row["nodes"]), row["result"]["reason"]), (4, "experiment_limit"))
        item, = rd.pending(self.x)
        self.assertEqual((set(item["answers"]), item["unavailable"]), ({"promote", "stop"}, {"continue": "experiment_limit"}))
        for limits in ({"experiments": 31}, {"experiments": 0}, {"experiments": True}, {"other": 1}):
            with self.assertRaisesRegex(HarnessError, "invalid_experiment_limit"): self.x.create(self.body("EXP-9", limits=limits))
        self.assertEqual(rd.validate({k: v for k, v in self.body("EXP-9").items() if k != "limits"}, self.root)["limits"]["experiments"], 10)
        with self.assertRaisesRegex(HarnessError, "critic_requires_another_provider"): self.x.create(self.body("EXP-9", critic={"provider": "claude"}))

    def test_a_used_up_limit_waits_and_the_worker_continues(self):
        clock = [1_800_000_000.0]
        quota = ExecutionResult("error", "quota")
        with patch.object(quota_wait, "now", lambda: clock[0]):
            row = self.go([1.5, quota, 2, self.halt], critic=["none", quota], body=self.body(wait_for_quota=True))
            # The limit came after the measurement, so the measured experiment is kept open.
            self.assertEqual((row["status"], len(row["nodes"]), row["result"]["open"]["score"]), ("waiting", 0, 1.5))
            worker = Orchestrator(self.store, self.providers)
            worker.worker(once=True); self.assertEqual(self.x.get("EXP-1")["status"], "waiting")
            self.assertEqual(rd.pending(self.x), [])
            clock[0] += 5.1 * 3600
            worker.worker(once=True)
            row = self.x.get("EXP-1")
            self.assertEqual((row["status"], self.outcomes(row), self.providers["claude"].count), ("ready", [("kept", 1.5, "none")], 1))
            worker.worker(once=True)
            row = self.x.get("EXP-1"); self.assertEqual((row["status"], row["result"]["quota_wait"]["count"]), ("waiting", 2))
            clock[0] += 30 * 3600
            item, = rd.pending(self.x); self.assertEqual(item["reason"], "quota_wait_expired")
            worker.worker(once=True); self.assertEqual(self.x.get("EXP-1")["status"], "paused")
        row = self.go([quota], body=self.body("EXP-2"))
        self.assertEqual((row["status"], row["result"]["reason"]), ("paused", "quota"))

    def test_an_interrupted_experiment_continues_or_starts_over(self):
        row = self.go([1.5, 2, self.halt], critic=["none", ExecutionResult("error", "network")])
        self.assertEqual((row["status"], row["result"]["reason"]), ("paused", "provider_failed:network"))
        Path(row["result"]["open"]["workspace"], "model/value.txt").write_text("9", encoding="utf-8")
        row = self.again()  # the changed files are not the measured ones
        self.assertEqual(self.outcomes(row), [("kept", 2.0, "none")])
        self.assertEqual(self.folders(), [Path(row["result"]["best"]["workspace"]).name])
        Path(row["result"]["best"]["workspace"], "model/value.txt").write_text("9", encoding="utf-8")
        row = self.again(); self.assertEqual(row["result"]["reason"], "best_files_changed")

    def test_material_the_critic_cannot_see_goes_to_a_person(self):
        def hidden(cwd):
            (cwd / "model/value.txt").write_text("3", encoding="utf-8"); (cwd / "model/blob.bin").write_bytes(b"\0\1")
        row = self.go([hidden])
        self.assertEqual((row["result"]["reason"], row["nodes"][0]["outcome"]), ("review_material_not_text", "kept"))
        row = self.go([0.5], critic=["not json at all"], body=self.body("EXP-2"))
        self.assertEqual(row["result"]["reason"], "unreadable_diagnosis")

    def cli(self, *arguments):
        output = io.StringIO()
        with redirect_stdout(output): code = main(list(arguments), workspace=self.root)
        return code, json.loads(output.getvalue())

    def test_promotion_writes_a_draft_and_never_merges(self):
        checks = {"acceptance_criteria": ["AC1"], "validation": [{"argv": ["git", "diff", "--check"], "acs": ["AC1"]}]}
        self.go([1.5, self.halt], critic=["none", "measurement"], body=self.body(task=checks))
        head = git(self.root, "rev-parse", "HEAD")
        code, shown = self.cli("inbox"); item, = shown["experiments"]
        self.assertEqual((code, shown["pending"], set(item["answers"]), item["best"]["changed_files"]), (0, [], {"continue", "promote", "stop"}, ["model/value.txt"]))
        with self.assertRaisesRegex(HarnessError, "state_changed_since_shown"): rd.answer(self.x, "EXP-1", "promote", "0" * 16, "operator")
        code, result = self.cli("inbox", "--experiment", "EXP-1", "--answer", "promote", "--token", item["token"], "--by", "operator")
        self.assertEqual((code, result["state"], result["draft"]["needs"]), (0, "closed", []))
        draft = json.loads(Path(result["draft"]["task"]).read_text(encoding="utf-8"))
        self.assertEqual(validate_task(draft, self.root)["execution"]["review_providers"], [{"provider": "codex"}])
        self.assertIn("+1.5", draft["objective"]); self.assertIn("+1.5", Path(result["draft"]["patch"]).read_text(encoding="utf-8"))
        self.assertEqual((git(self.root, "rev-parse", "HEAD"), git(self.root, "status", "--porcelain").strip(), self.store.tasks()), (head, "", []))
        self.assertEqual([e["body"]["answer"] for e in self.x.events("EXP-1") if e["kind"] == "decision"], ["promote"])
        with self.assertRaisesRegex(HarnessError, "no_decision_required"): rd.answer(self.x, "EXP-1", "promote", item["token"], "operator")

    def test_commands_and_a_dead_worker(self):
        request = self.root / ".local_runtime/request.json"; request.write_text(json.dumps(self.body()), encoding="utf-8")
        self.assertEqual(self.cli("rd", "start", "--request", str(request))[1]["status"], "ready")
        self.assertEqual(self.cli("rd", "pause", "--experiment", "EXP-1")[1]["status"], "paused")
        self.assertEqual(self.cli("inbox")[1], {"pending": [], "experiments": []})
        self.assertEqual(self.cli("rd", "resume", "--experiment", "EXP-1")[1]["status"], "ready")
        self.x.claim("EXP-1")
        gone = subprocess.Popen([sys.executable, "-c", ""]); gone.wait()
        with self.store.tx() as c: c.execute("UPDATE rd_experiments SET pid=?", (gone.pid,))
        item, = rd.pending(self.x); self.assertEqual((item["reason"], set(item["answers"])), ("worker_stopped", {"continue", "stop"}))
        self.assertEqual(rd.answer(self.x, "EXP-1", "continue", item["token"], "operator")["status"], "ready")
        self.assertEqual(self.cli("rd", "stop", "--experiment", "EXP-1")[1]["status"], "closed")
        self.assertEqual(self.cli("rd", "show", "--experiment", "EXP-1")[1]["experiments"], [])


if __name__ == "__main__":
    unittest.main()
