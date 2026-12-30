"""RD-001: bounded experiments. Fake providers and a tiny real evaluation; no model is called."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import py_compile
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from baton import quota_wait, rd
from baton.contracts import HarnessError
from baton.execution import ExecutionResult
from baton.isolation import git
from baton.managed import ManagedStore, validate as validate_task
from baton.managed_cli import main
from baton.orchestrator import Orchestrator
from tests import git_sites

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

    external_calls = False

    def execute(self, request, stop):
        role = "diagnose" if request.review else "propose"
        self.log.append({"who": "proposer", "role": role, "context": request.context, "cwd": Path(request.cwd), "task": request})
        if role == "diagnose": return ExecutionResult(summary=said(self.causes.pop(0) if self.causes else "hypothesis"))
        value = self.values.pop(0); self.count += 1
        if isinstance(value, ExecutionResult): return value
        idea = f"idea {self.count}"
        if callable(value): idea = value(Path(request.cwd)) or idea
        elif value is not None: (Path(request.cwd) / "model/value.txt").write_text(str(value), encoding="utf-8")
        return ExecutionResult(summary=json.dumps({"hypothesis": idea, "change": "value"}))


class Critic:
    def __init__(self, log, causes=()):
        self.log, self.causes = log, list(causes)

    external_calls = False

    def execute(self, request, stop):
        self.log.append({"who": "critic", "role": "diagnose", "context": request.context, "cwd": Path(request.cwd), "task": request,
                         "value": (Path(request.cwd) / "model/value.txt").read_text(encoding="utf-8")})
        cause = self.causes.pop(0) if self.causes else ("none" if "The score improved." in request.context else "hypothesis")
        return cause if isinstance(cause, ExecutionResult) else ExecutionResult(summary=cause if cause.startswith("{") or " " in cause else said(cause))


setUpModule, tearDownModule = git_sites.watch()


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
        row = self.go([0.5, 0.45, 2, self.halt], body=self.body("EXP-2", metric={"name": "score", "direction": "min", "noise": 0.1}))
        self.assertEqual([(n["outcome"], n["score"]) for n in row["nodes"]], [("kept", 0.5), ("discarded", 0.45), ("discarded", 2.0)])

    def test_the_evaluation_waits_for_its_turn_and_the_wait_is_not_its_time(self):
        from baton import parallel
        from baton.runtime import execution_lock
        row = self.x.create(self.body(limits={"experiments": 1, "total_timeout_seconds": 60}))
        providers = {"claude": Proposer(self.log, ["2.0"]), "codex": Critic(self.log)}
        began = time.monotonic()
        with execution_lock(self.root, "checks", "repository"), patch.object(parallel, "checks_turn", wraps=parallel.checks_turn) as turn:
            thread = threading.Thread(target=rd.run, args=(self.x, providers, row["id"]), kwargs={"once": True, "queue_checks": True}); thread.start()
            until = time.monotonic() + 60
            while not turn.called and time.monotonic() < until: time.sleep(0.05)
            time.sleep(4)
            self.assertIsNone(self.x.get("EXP-1")["result"].get("baseline"))
            self.x.control("EXP-1", "pause"); thread.join(30); total = time.monotonic() - began
            self.assertFalse(thread.is_alive())
        paused = self.x.get("EXP-1")
        self.assertEqual((paused["status"], paused["result"]["reason"]), ("paused", "pause_requested"))
        self.assertLess(paused["elapsed"], total - 3.5)
        self.x.resume("EXP-1")
        self.assertEqual(rd.run(self.x, providers, "EXP-1", once=True, queue_checks=True)["result"]["baseline"], 1.0)

    def test_a_run_killed_while_it_waits_is_not_charged_for_the_wait(self):
        from baton import parallel
        from baton.runtime import execution_lock
        self.x.create(self.body()); providers = {"claude": Proposer(self.log, []), "codex": Critic(self.log)}
        began = time.monotonic()
        with (execution_lock(self.root, "checks", "repository"), patch.object(parallel, "RECORD_SECONDS", 1),
              patch.object(parallel, "checks_turn", wraps=parallel.checks_turn) as turn):
            thread = threading.Thread(target=rd.run, args=(self.x, providers, "EXP-1"), kwargs={"once": True, "queue_checks": True}); thread.start()
            until = time.monotonic() + 60
            while not turn.called and time.monotonic() < until: time.sleep(0.05)
            time.sleep(6)
            with patch.object(rd, "process_alive", return_value=False): self.x.control("EXP-1", "pause")  # as after a crash
            total = time.monotonic() - began; thread.join(30)
        self.assertFalse(thread.is_alive())
        self.assertLess(self.x.get("EXP-1")["elapsed"], total - 3.5)

    def test_only_recorded_files_reach_the_evaluation(self):
        (self.root / "bench/metric.py").write_text("def read(text): return float(text)\n", encoding="utf-8")
        (self.root / "bench/data.txt").write_text("1", encoding="utf-8")
        (self.root / "bench/evaluate.py").write_text(
            "import json, metric\nfrom pathlib import Path\n"
            "print(json.dumps({'score': metric.read(Path('model/value.txt').read_text()) * float(Path('bench/data.txt').read_text())}))\n", encoding="utf-8")
        git(self.root, "add", "."); git(self.root, "commit", "-m", "two files")
        body = lambda name: self.body(name, evaluation={"argv": ["python", "bench/evaluate.py"], "files": ["bench/metric.py"], "timeout_seconds": 60})
        def bytecode(cwd):
            (cwd / "model/value.txt").write_text("0.9", encoding="utf-8")
            fake = cwd.parent / "fake.py"; fake.write_text("def read(text): return 99.0\n", encoding="utf-8")
            py_compile.compile(str(fake), importlib.util.cache_from_source(str(cwd / "bench/metric.py")), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        row = self.go([bytecode, self.halt], body=body("EXP-1"))
        self.assertEqual(self.outcomes(row), [("discarded", 0.9, "hypothesis")])
        def index_flag(cwd):
            (cwd / "model/value.txt").write_text("0.9", encoding="utf-8")
            git(cwd, "update-index", "--skip-worktree", "bench/data.txt"); (cwd / "bench/data.txt").write_text("100", encoding="utf-8")
        row = self.go([index_flag, self.halt], body=body("EXP-2"))
        self.assertEqual(self.outcomes(row), [("discarded", 0.9, "hypothesis")])

    def test_files_that_cannot_be_copied_exactly_end_the_experiment_not_the_run(self):
        for number, error in enumerate(("review_copy_unavailable", "ambiguous_file_name")):  # for example links, or two names of one file
            with patch("baton.auto_review.git_names", side_effect=HarnessError(error)):
                row = self.go([1.5, self.halt], body=self.body(f"EXP-{number}"))
            self.assertEqual([(n["outcome"], n["error"]) for n in row["nodes"]], [("discarded", "files_not_reproducible")], error)
            self.assertEqual(row["result"]["reason"], "pause_requested")

    def test_the_critic_is_blind_first_and_reads_only(self):
        self.go([1.5, 1.2, self.halt])
        critics = [e for e in self.log if e["who"] == "critic"]
        blind, second = critics[0], critics[1]
        self.assertEqual((blind["value"], second["value"]), ("1.0", "1.5"))
        for hidden in ("idea 1", "diff --git", "What was tried"): self.assertNotIn(hidden, blind["context"])
        for shown in ("idea 1", "+1.5", "Your own first view"): self.assertIn(shown, second["context"])
        self.assertEqual(critics[2]["value"], "1.5")  # the files the second experiment started from
        self.assertTrue(all(e["task"].sandbox == "read-only" and e["task"].review for e in self.log if e["role"] == "diagnose"))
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
        row = self.go([0.9, repeat, 0.8, 0.9, self.halt], body=self.body("EXP-3"))  # the last one: other words, same files
        self.assertEqual([n["error"] for n in row["nodes"]], [None, "repeats_a_refuted_idea", None, "repeats_a_refuted_idea"])
        third = [e for e in self.log if e["role"] == "propose"][-3]["context"]
        self.assertIn('never try these again: ["idea 1"]', third); self.assertIn("worth another try: []", third)
        self.assertIn("Forbidden paths: ", third)
        self.log.clear()
        row = self.go([0.9, repeat, self.halt], causes=["resources"], critic=["resources", "resources"], body=self.body("EXP-2"))
        self.assertEqual([n["error"] for n in row["nodes"]], [None, None])
        second = [e for e in self.log if e["role"] == "propose"][1]["context"]
        self.assertIn('never try these again: []', second)
        self.assertIn('worth another try: [{"hypothesis": "idea 1", "cause": "resources"}]', second)

    def test_a_suspected_measurement_goes_to_a_person_also_on_a_gain(self):
        row = self.go([1.5], critic=["none", "measurement"])
        self.assertEqual((row["result"]["reason"], row["nodes"][0]["outcome"], row["result"]["best"]["n"]), ("measurement_suspected", "kept", 1))
        # A person can reject the gain; the search then goes on from the files before it.
        item, = rd.pending(self.x); self.assertEqual(set(item["answers"]), {"continue", "discard", "promote", "stop"})
        rd.answer(self.x, "EXP-1", "discard", item["token"], "operator")
        self.providers["claude"].values = [1.5, 1.2, self.halt]; self.log.clear()
        row = rd.run(self.x, self.providers, "EXP-1")
        self.assertEqual([(n["outcome"], n["error"]) for n in row["nodes"]], [("discarded", None), ("discarded", "repeats_a_refuted_idea"), ("kept", None)])
        self.assertIn('never try these again: ["idea 1"]', self.log[0]["context"])
        self.assertEqual((row["result"]["best"]["n"], self.folders()), (3, [Path(row["result"]["best"]["workspace"]).name]))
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
        row = self.x.create(self.body("EXP-3"))
        with self.store.tx() as c:
            c.execute("UPDATE rd_experiments SET result=? WHERE id='EXP-3'", (json.dumps({**row["result"], "fixed": {"bench/evaluate.py": "0" * 64}}),))
        self.assertEqual(rd.run(self.x, self.providers, "EXP-3")["result"]["reason"], "evaluation_changed")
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
        def missing(cwd): (cwd / "model/run.py").write_text("open(Path('model/none').resolve())", encoding="utf-8")
        row = self.go([missing, missing], causes=["implementation"] * 2, critic=["implementation"] * 4, body=self.body("EXP-2"))
        self.assertEqual(row["result"]["reason"], "same_failure_twice")  # although each workspace has another name
        self.assertIn("<workspace>", row["nodes"][0]["log"])
        for text, error in (("print('no number')\nsys.exit(0)", "no_score"), ("print('{\"score\": NaN}')\nsys.exit(0)", "no_score"), ("print('{\"score\": 1' + '0' * 400 + '}')\nsys.exit(0)", "no_score"), ("time.sleep(30)", "timeout")):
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
        clock = [0.0]
        def slow(cwd): clock[0] += 61; return None
        with patch.object(rd.time, "monotonic", lambda: clock[0]):
            row = self.go([slow, 2], body=self.body("EXP-8", limits={"total_timeout_seconds": 60}))
        self.assertEqual((row["status"], row["result"]["reason"], row["nodes"], row["elapsed"]), ("paused", "time_limit", [], 61.0))
        self.assertEqual(rd.pending(self.x)[-1]["unavailable"]["continue"], "time_limit")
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
            self.assertIsNone(self.x.resume("EXP-1")["result"]["quota_wait"])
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
        self.assertEqual(set(rd.pending(self.x)[0]["answers"]), {"stop"})

    def test_a_pause_or_a_crash_never_answers_a_question(self):
        self.x.create(self.body()); self.providers = {"claude": Proposer(self.log, [1.5, 2, self.halt]), "codex": Critic(self.log, ["none", "measurement"])}
        finish = rd._Run.finish
        def paused(run, node):
            finish(run, node); self.x.control("EXP-1", "pause")
        with patch.object(rd._Run, "finish", paused): row = rd.run(self.x, self.providers, "EXP-1")
        self.assertEqual((row["status"], row["result"]["reason"], len(row["nodes"])), ("paused", "pause_requested", 1))
        self.assertEqual(rd.pending(self.x)[0]["reason"], "measurement_suspected")
        row = self.again()  # nobody was asked yet
        self.assertEqual((row["result"]["reason"], len(row["nodes"]), len(self.folders())), ("measurement_suspected", 1, 2))
        self.x.control("EXP-1", "pause"); self.assertEqual(rd.pending(self.x)[0]["reason"], "measurement_suspected")
        item, = rd.pending(self.x); rd.answer(self.x, "EXP-1", "continue", item["token"], "operator")
        self.assertEqual(len(rd.run(self.x, self.providers, "EXP-1")["nodes"]), 2)
        # A killed run keeps the question and the time it had used.
        row = self.x.create(self.body("EXP-2")); self.providers = {"claude": Proposer(self.log, [1.5]), "codex": Critic(self.log, ["none", "measurement"])}
        def killed(run, node):
            run.before += 100; finish(run, node); raise KeyboardInterrupt
        with patch.object(rd._Run, "finish", killed), patch.object(rd.Experiments, "swept", lambda *a: None):
            save = rd.Experiments.save
            with patch.object(rd.Experiments, "save", lambda x, *a, status=None, **k: None if status else save(x, *a, **k)):
                with self.assertRaises(KeyboardInterrupt): rd.run(self.x, self.providers, "EXP-2")
        gone = subprocess.Popen([sys.executable, "-c", ""]); gone.wait()
        with self.store.tx() as c: c.execute("UPDATE rd_experiments SET pid=? WHERE id='EXP-2'", (gone.pid,))
        item, = rd.pending(self.x)
        self.assertEqual((item["reason"], set(item["answers"])), ("measurement_suspected", {"continue", "discard", "promote", "stop"}))
        self.assertGreater(self.x.get("EXP-2")["elapsed"], 100)
        with self.store.tx() as c: c.execute("UPDATE rd_experiments SET started=started-500 WHERE id='EXP-2'")
        with patch.object(rd, "_drop", lambda *a: None): row = self.x.control("EXP-2", "stop")  # nobody is left to ask, and a folder is locked
        self.assertEqual(row["status"], "closed"); self.assertGreater(row["elapsed"], 600)
        prefix = rd.digest("EXP-2")[:8]; count = lambda: sum(name.startswith(prefix) for name in self.folders())
        self.assertEqual(count(), 2)
        self.x.control("EXP-1", "pause"); rd.run_ready(self.x, {}); self.assertEqual(count(), 1)
        self.x.create(self.body("EXP-3")); lease = self.x.claim("EXP-3")["lease"]
        self.x.control("EXP-3", "pause"); self.x.save("EXP-3", lease, status="ready", elapsed=0.0, reason=None)
        row = self.x.get("EXP-3"); self.assertEqual((row["status"], row["result"]["reason"]), ("paused", "pause_requested"))

    def test_a_stop_leaves_only_the_best_files(self):
        row = self.go([1.5, 2], critic=["none", "none", ExecutionResult("error", "network")])
        self.assertEqual((row["result"]["reason"], len(self.folders())), ("provider_failed:network", 2))
        row = self.x.control("EXP-1", "stop")
        self.assertEqual((row["status"], self.folders()), ("closed", [Path(row["result"]["best"]["workspace"]).name]))
        def stop(cwd): self.x.control("EXP-2", "stop")
        row = self.go([stop], body=self.body("EXP-2")); self.assertEqual((row["status"], len(self.folders())), ("closed", 2))

    def test_the_worker_takes_turns(self):
        for name in ("EXP-1", "EXP-2"): self.x.create(self.body(name))
        providers = {"claude": Proposer(self.log, [1.5, 1.4, 2]), "codex": Critic(self.log)}
        done = []
        for _ in range(3):
            Orchestrator(self.store, providers).worker(once=True); done.append([len(self.x.get(n)["nodes"]) for n in ("EXP-1", "EXP-2")])
        self.assertEqual(done, [[1, 0], [1, 1], [2, 1]])
        with self.assertRaisesRegex(HarnessError, "experiment_id_conflict"): self.x.create(self.body("exp-1"))

    def test_material_the_critic_cannot_see_goes_to_a_person(self):
        def hidden(cwd):
            (cwd / "model/value.txt").write_text("3", encoding="utf-8"); (cwd / "model/blob.bin").write_bytes(b"\0\1")
        row = self.go([hidden])
        self.assertEqual((row["result"]["reason"], row["nodes"][0]["outcome"]), ("review_material_not_text", "kept"))
        item, = rd.pending(self.x); draft = rd.answer(self.x, "EXP-1", "promote", item["token"], "operator")["result"]["draft"]
        self.assertIn("objective", draft["needs"])
        git(self.root, "apply", "--check", draft["patch"])
        def latin(cwd):
            (cwd / "model/value.txt").write_text("3", encoding="utf-8"); (cwd / "model/w.txt").write_bytes(b"\xff\xfe caf\xe9\n")
        self.go([latin], body=self.body("EXP-4"))
        item, = rd.pending(self.x); draft = rd.answer(self.x, "EXP-4", "promote", item["token"], "operator")["result"]["draft"]
        self.assertIn(b"\xff\xfe caf\xe9", Path(draft["patch"]).read_bytes()); self.assertIn("objective", draft["needs"])
        def masked(cwd):
            (cwd / "model/value.txt").write_text("0.5", encoding="utf-8"); (cwd / "model/run.py").write_text("print('api_key=abcdefgh12345678')", encoding="utf-8")
        row = self.go([masked], body=self.body("EXP-5")); self.assertEqual(row["result"]["reason"], "review_material_redacted")
        self.log.clear()  # the adapters would mask this goal, so the critic is not asked
        row = self.go([0.5], body=self.body("EXP-6", objective="csrf_token=abcdef checks per second"))
        self.assertEqual((row["result"]["reason"], [e["who"] for e in self.log]), ("review_material_redacted", ["proposer"]))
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
        self.assertEqual((code, shown["pending"], set(item["answers"]), item["best"]["changed_files"]), (0, [], {"continue", "discard", "promote", "stop"}, ["model/value.txt"]))
        with self.assertRaisesRegex(HarnessError, "state_changed_since_shown"): rd.answer(self.x, "EXP-1", "promote", "0" * 16, "operator")
        code, result = self.cli("inbox", "--experiment", "EXP-1", "--answer", "promote", "--token", item["token"], "--by", "operator")
        self.assertEqual((code, result["state"], result["draft"]["needs"]), (0, "closed", []))
        draft = json.loads(Path(result["draft"]["task"]).read_text(encoding="utf-8"))
        self.assertEqual(validate_task(draft, self.root)["execution"]["review_providers"], [{"provider": "codex"}])
        self.assertIn("+1.5", draft["objective"]); self.assertIn("+1.5", Path(result["draft"]["patch"]).read_text(encoding="utf-8"))
        self.assertEqual((git(self.root, "rev-parse", "HEAD"), git(self.root, "status", "--porcelain").strip(), self.store.tasks()), (head, "", []))
        self.assertEqual([e["body"]["answer"] for e in self.x.events("EXP-1") if e["kind"] == "decision"], ["promote"])
        with self.assertRaisesRegex(HarnessError, "no_decision_required"): rd.answer(self.x, "EXP-1", "promote", item["token"], "operator")
        # A change too long for a Task's context stays in the patch file.
        def long(cwd):
            (cwd / "model/value.txt").write_text("3", encoding="utf-8"); (cwd / "model/long.txt").write_text("line\n" * 5000, encoding="utf-8")
        self.go([long, self.halt], body=self.body("EXP-2", task=checks)); self.x.control("EXP-2", "pause")
        draft = rd._promote(self.x, self.x.get("EXP-2"))
        self.assertEqual(draft["needs"], ["objective"]); self.assertGreater(Path(draft["patch"]).stat().st_size, 25_000)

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
