"""Local shadow metrics. Only numeric usage and allowlisted provenance are retained.

Managed state remains authoritative for execution/approval. This ledger is separate:
Task -> Run (frozen profile) -> Attempt -> Invocation -> turn observations.
Reports fold immutable events; they never interpret missing usage as zero.
"""
from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
import uuid

VERSION = "1.0"
MAX_DATABASE_BYTES = 64 * 1024 * 1024
MAX_TOKENS = 2**53 - 1
CODEX_VERSIONS = {"0.164.0"}
USAGE_FIELDS = {"input_tokens", "cached_input_tokens", "cache_write_input_tokens",
                "output_tokens", "reasoning_output_tokens", "total_tokens",
                "cache_read_input_tokens", "cache_creation_input_tokens",
                "cache_read_tokens", "thinking_tokens"}
GATES = ("ac", "regression", "security", "scope", "review", "approval")
PURPOSES = {"initial", "repair", "retry", "fallback", "review", "unknown"}
FAILURES = {"quota", "quota_exhausted", "rate_limit", "timeout", "auth", "network", "permission",
            "pause", "cancel", "interrupted", "uncertain", "budget", "DEFERRED_GMS", "unknown"}
CI_EVENT_FIELDS = {
    "task_id", "commit_sha", "worktree", "target_base", "index_id", "generation", "freshness", "coverage",
    "requested_level", "effective_level", "stage", "status", "selected_tests", "total_tests", "executed_test_count",
    "selection_reasons", "graph_seconds", "ci_seconds", "validation_seconds", "escalations", "fallback_reasons",
    "reuse_decision", "equality_checks", "source_evidence", "v3_only_defects", "measurement_kind", "coverage_state",
    "suite_execution", "suite_fingerprint", "reused_test_count",
}
CI_SUITE_EXECUTIONS = {"executed", "reused", "not_run"}
CI_LEVELS = {1, 2, 3}
CI_FRESHNESS = {"fresh", "stale", "failed", "partial", "unknown", "not_run"}
CI_COVERAGE = {"complete", "partial", "unknown", "unavailable", "not_run"}
CI_STAGES = {"editing", "in_progress", "debugging", "checkpoint", "task_complete", "pre_merge", "pull_request", "main", "dispatch"}
CI_STATUSES = {"passed", "failed", "not_run"}
CI_REUSE = {"accepted", "rejected", "not_requested", "not_configured", "unknown"}
CI_MEASUREMENTS = {"measured", "measured_calculation", "assumed", "unknown"}


def suite_execution(request, executed, source_evidence):
    """CI-OPT-001 AC-12 rev5 suite_execution combinations; anything else is rejected.

    The table governs V3 (effective_level 3). Lower tiers carry no suite fields.
    """
    suite, fp, reused = request["suite_execution"], request["suite_fingerprint"], request["reused_test_count"]
    status, decision = request["status"], request["reuse_decision"]
    hexfp = isinstance(fp, str) and re.fullmatch(r"[a-f0-9]{64}", fp) is not None

    def bad():
        raise ValueError("invalid_ci_suite_execution")
    if suite is None:
        # 23rd review R2303: not_configured belongs to an executed V3 suite only.
        if request["effective_level"] == 3 or fp is not None or reused is not None or decision == "not_configured":
            bad()
        return None
    if suite not in CI_SUITE_EXECUTIONS or request["effective_level"] != 3:
        bad()
    if reused is not None and (type(reused) is not int or not 0 < reused <= 1000000):
        bad()
    if suite == "executed":
        ok = (reused is None and decision in {"not_requested", "rejected"}
              and ((status == "passed" and executed > 0 and hexfp) or (status == "failed" and (hexfp or fp is None))))
        # CI-OPT-001 2026-11-19: reuse feature off. No fingerprint is computed; the
        # status is the executed suite's own result (not_configured is not a pass).
        ok = ok or (reused is None and decision == "not_configured" and fp is None
                    and ((status == "passed" and executed > 0) or status == "failed"))
    elif suite == "reused":
        refs = source_evidence
        ok = (status in {"passed", "failed"} and hexfp and decision == "accepted" and reused is not None
              and len(refs) == 3 and re.fullmatch(r"run:[A-Za-z0-9_.:-]{1,128}", refs[0]) is not None
              and re.fullmatch(r"commit:[a-f0-9]{40}", refs[1]) is not None
              and re.fullmatch(r"evidence:[a-f0-9]{64}", refs[2]) is not None
              and (status == "passed" or executed > 0))
    else:
        ok = (executed == 0 and reused is None and fp is None
              and ((status == "not_run" and decision in {"rejected", "unknown"})
                   or (status == "failed" and decision == "not_requested")))
    if not ok:
        bad()
    return suite


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def hashed(value):
    return hashlib.sha256(encoded(value).encode("utf-8")).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def identity(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", value):
        raise ValueError("invalid_metrics_identifier")
    # Identifiers must not become an escape hatch for credential-shaped strings.
    if value.startswith(("sk-", "ghp_", "github_pat_", "hf_", "eyJ")):
        raise ValueError("invalid_metrics_identifier")
    return value


def sha(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError("invalid_evidence_hash")
    return value


def normalize_usage(provider, value):
    """Preserve explicit zero and missing NULL; reasoning is already in output."""
    raw, flags = {}, []
    if not isinstance(value, dict):
        value = {}
    for key in USAGE_FIELDS & value.keys():
        n = value[key]
        if n is None:
            continue
        if type(n) is not int or not 0 <= n <= MAX_TOKENS:
            flags.append("invalid_" + key)
        else:
            raw[key] = n
    result = dict.fromkeys(("input_total", "input_uncached", "cache_read", "cache_write",
                           "output_total", "reasoning_output", "processed_total", "provider_reported_total"))
    if provider == "codex":
        result.update(input_total=raw.get("input_tokens"), cache_read=raw.get("cached_input_tokens"),
                      cache_write=raw.get("cache_write_input_tokens"))
        if result["input_total"] is not None and result["cache_read"] is not None:
            cache = result["cache_read"] + (result["cache_write"] or 0)
            result["input_uncached"] = result["input_total"] - cache
            if result["input_uncached"] < 0:
                flags.append("cache_exceeds_input")
    elif provider == "claude":
        result.update(input_uncached=raw.get("input_tokens"), cache_read=raw.get("cache_read_input_tokens"),
                      cache_write=raw.get("cache_creation_input_tokens"))
        parts = [result[k] for k in ("input_uncached", "cache_read", "cache_write")]
        if all(n is not None for n in parts):
            result["input_total"] = sum(parts)
    elif provider == "antigravity":
        # agy 1.6.4 reported more cache reads than input in a real run: they are counted beside the
        # input, and its total_tokens leaves them out. Thinking is part of output.
        result.update(input_uncached=raw.get("input_tokens"), cache_read=raw.get("cache_read_tokens"),
                      reasoning_output=raw.get("thinking_tokens"))
        if result["input_uncached"] is not None and result["cache_read"] is not None:
            result["input_total"] = result["input_uncached"] + result["cache_read"]
    else:
        flags.append("unsupported_provider")
    result.update(output_total=raw.get("output_tokens"),
                  reasoning_output=raw.get("reasoning_output_tokens", result["reasoning_output"]),
                  provider_reported_total=raw.get("total_tokens"))
    if result["input_total"] is not None and result["output_total"] is not None:
        result["processed_total"] = result["input_total"] + result["output_total"]
    if result["reasoning_output"] is not None and result["output_total"] is not None and result["reasoning_output"] > result["output_total"]:
        flags.append("reasoning_exceeds_output")
    counted = result["processed_total"]
    if provider == "antigravity" and counted is not None: counted -= result["cache_read"]
    if result["provider_reported_total"] is not None and counted is not None and result["provider_reported_total"] != counted:
        flags.append("total_conflict")
    if any(n is not None and abs(n) > MAX_TOKENS for n in result.values()):
        flags.append("total_overflow")
    state = "invalid" if flags else "partial" if result["processed_total"] is None else "observed"
    return {"raw_allowed_usage": raw, "normalized_usage": result, "validation_flags": flags,
            "coverage_state": state, "normalizer_version": VERSION, "unit": "tokens"}


def count_usage(totals, provider, observations, whole=True):
    """`totals` plus one model call: {provider: {calls, unclear, input, output}}.

    Only numbers a CLI printed are added. A call without them, or with a part missing, is `unclear`.
    """
    row = dict(totals.get(provider) or {"calls": 0, "unclear": 0, "input": 0, "output": 0})
    row["calls"] += 1
    known = [normalize_usage(provider, item.get("usage")) for item in observations if item.get("invalid_usage") is not True]
    clear = [item["normalized_usage"] for item in known if item["coverage_state"] == "observed"]
    for item in clear: row["input"] += item["input_total"]; row["output"] += item["output_total"]
    if not whole or not clear or len(clear) != len(observations): row["unclear"] += 1
    return {**totals, provider: row}


class CodexUsageCollector:
    """Turn ordinals are local receipt identities, never invented provider IDs."""
    def __init__(self, version=None, sink=None):
        self.version, self.sink = version, sink
        self.session_id = None
        self.turns = self.started = self.finished = 0
        self.flags = set()
        self.observations = []
        self.failed = False
        self.active_turn = False

    def problem(self, code):
        self.flags.add(code if code in {"line_overflow", "malformed_json"} else "collector_failed")

    def line(self, line):
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            self.problem("malformed_json")
            return
        if not isinstance(event, dict):
            self.problem("malformed_json")
            return
        kind = event.get("type")
        if kind == "thread.started":
            try:
                self.session_id = identity(event["thread_id"])
            except (ValueError, KeyError):
                self.problem("malformed_json")
        elif kind == "turn.started":
            if self.active_turn: self.flags.add("incomplete_turn")
            self.active_turn = True
            self.started += 1
        elif kind in {"turn.failed", "error"}:
            self.failed = True
        elif kind == "turn.completed":
            identifiable = self.active_turn
            self.active_turn = False
            if not identifiable: self.flags.add("incomplete_turn")
            self.finished += 1
            self.turns += 1
            normalized = normalize_usage("codex", event.get("usage"))
            # Only sanitized numeric fields leave this parser. Invalid fields survive
            # as an invalid flag, never as their potentially sensitive original value.
            observation = {"event_id": uuid.uuid4().hex, "provider": "codex", "source_version": self.version,
                           "accounting_semantics": "incremental_turn" if identifiable else "unknown", "request_local_id": "turn-" + str(self.turns),
                           "provider_session_id": self.session_id, "usage": normalized["raw_allowed_usage"]}
            observation["invalid_usage"] = normalized["coverage_state"] == "invalid"
            if normalized["coverage_state"] == "invalid":
                self.flags.add("collector_failed")
            elif normalized["coverage_state"] == "partial":
                self.flags.add("incomplete_turn")
            if self.version not in CODEX_VERSIONS:
                self.flags.add("unsupported_version")
            if len(self.observations) < 10000:
                self.observations.append(observation)
            else:
                self.flags.add("collector_failed")
            if self.sink:
                try:
                    self.sink(observation)
                except Exception:
                    self.flags.add("collector_failed")

    def measurement(self, stopped=False):
        if self.started > self.finished or self.failed:
            self.flags.add("incomplete_turn")
        state = "complete" if self.turns and not self.flags and not stopped else "partial" if self.turns or self.flags else "unavailable"
        return {"coverage_state": state, "flags": sorted(self.flags), "source_version": self.version}


class MetricsStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "metrics.sqlite3"
        with self.tx() as c:
            c.execute("CREATE TABLE IF NOT EXISTS runs(run_id TEXT PRIMARY KEY, task_id TEXT NOT NULL, profile TEXT NOT NULL, profile_hash TEXT NOT NULL, created_at TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,event_id TEXT UNIQUE NOT NULL,run_id TEXT NOT NULL REFERENCES runs(run_id),attempt_id TEXT,invocation_id TEXT,kind TEXT NOT NULL,at TEXT NOT NULL,body TEXT NOT NULL)")
            c.execute("CREATE INDEX IF NOT EXISTS events_run ON events(run_id,seq)")
            c.execute("CREATE TABLE IF NOT EXISTS suites(suite_id TEXT PRIMARY KEY,created_at TEXT NOT NULL,body TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS outcomes(seq INTEGER PRIMARY KEY AUTOINCREMENT,suite_id TEXT NOT NULL REFERENCES suites(suite_id),item_id TEXT NOT NULL,at TEXT NOT NULL,body TEXT NOT NULL)")
            for table in ("runs", "events", "suites", "outcomes"):
                for operation in ("UPDATE", "DELETE"):
                    c.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_{operation} BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'append_only'); END")

    @contextmanager
    def tx(self):
        for suffix in ("", "-wal"):
            target = Path(str(self.path) + suffix)
            if target.exists() and target.stat().st_size > MAX_DATABASE_BYTES:
                raise ValueError("metrics_storage_limit")
        c = sqlite3.connect(self.path, timeout=2)
        c.row_factory = sqlite3.Row
        try:
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def _append(self, run_id, kind, body, *, attempt_id=None, invocation_id=None, event_id=None):
        event_id = identity(event_id or uuid.uuid4().hex)
        payload = encoded(body)
        if len(payload.encode("utf-8")) > 24000:
            raise ValueError("metrics_payload_limit")
        with self.tx() as c:
            old = c.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()
            if old:
                if (old["run_id"], old["attempt_id"], old["invocation_id"], old["kind"], old["body"]) != (run_id, attempt_id, invocation_id, kind, payload):
                    c.execute("INSERT INTO events(event_id,run_id,attempt_id,invocation_id,kind,at,body) VALUES(?,?,?,?,?,?,?)",
                              (uuid.uuid4().hex, run_id, attempt_id, invocation_id, "identity.conflict", utc(), encoded({"event_id": event_id})))
                return event_id
            c.execute("INSERT INTO events(event_id,run_id,attempt_id,invocation_id,kind,at,body) VALUES(?,?,?,?,?,?,?)",
                      (event_id, run_id, attempt_id, invocation_id, kind, utc(), payload))
        return event_id

    def begin(self, row, root):
        from .isolation import git
        task = row["task"]
        repository = (Path(root) / git(root, "rev-parse", "--git-common-dir").strip()).resolve()  # the same for every worktree
        context = []
        for name in task.get("context_files", []):
            path = (Path(root) / name).resolve()
            if not path.is_relative_to(Path(root).resolve()) or not path.is_file():
                raise ValueError("metrics_context_unavailable")
            data = path.read_bytes()
            context.append({"path": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "strategy": "full_file"})
        profile = {"schema_version": VERSION, "profile_id": "managed-shadow-v1", "project_id": hashed(repository.as_posix())[:16],
                   "repo_commit_sha": git(root, "rev-parse", "HEAD").strip(),
                   "repo_dirty": bool(git(root, "status", "--porcelain")),
                   "task_hash": hashed(task), "ac_hash": hashed(task["acceptance_criteria"]),
                   "validation_hash": hashed(task["validation"]), "context_manifest": context,
                   "execution_hash": hashed(task["execution"]), "configured_model": task["execution"].get("model"),
                   "observed_model": None, "rules_sha256": {}}
        for name in ("AGENTS.md", "outputs/budongi_mvp_temp/AGENTS.md"):
            path = Path(root) / name
            if path.is_file():
                profile["rules_sha256"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
        profile_hash = hashed(profile)
        with self.tx() as c:
            previous = c.execute("SELECT * FROM runs WHERE run_id=? AND task_id=?", (row["result"].get("metrics_run_id"), row["id"])).fetchone()
            previous_profile = json.loads(previous["profile"]) if previous else {}
            stable = ("task_hash", "repo_commit_sha", "execution_hash")
            run_id = previous["run_id"] if previous and all(previous_profile.get(k) == profile[k] for k in stable) else uuid.uuid4().hex
            if not previous or run_id != previous["run_id"]:
                c.execute("INSERT INTO runs VALUES(?,?,?,?,?)", (run_id, row["id"], encoded(profile), profile_hash, utc()))
        ids = {"run_id": run_id, "attempt_id": uuid.uuid4().hex}
        self._append(run_id, "attempt.started", {"number": row["attempt"], "context_manifest": context,
                     "execution_snapshot_hash": profile_hash, "repo_dirty": profile["repo_dirty"]}, attempt_id=ids["attempt_id"])
        return ids

    def invocation(self, ids, provider, purpose="unknown"):
        if purpose not in PURPOSES: raise ValueError("invalid_invocation_purpose")
        invocation_id = uuid.uuid4().hex
        surface = {"codex": "codex_cli_local", "claude": "claude_cli_local",
                   "antigravity": "antigravity_cli_local", "mock": "mock", "gms": "gms"}.get(provider, "not_integrated")
        self._append(ids["run_id"], "invocation.started", {"provider": identity(provider), "execution_surface": surface,
                     "orchestration_owner": "baton", "primary_phase_id": "review" if purpose == "review" else "implementation", "purpose": purpose},
                     attempt_id=ids["attempt_id"], invocation_id=invocation_id)
        return invocation_id

    def usage(self, ids, invocation_id, observation):
        # Adapter envelope is reconstructed; no generic event dictionary is persisted.
        provider = identity(observation.get("provider", "codex"))
        normalized = normalize_usage(provider, observation.get("usage"))
        if observation.get("invalid_usage") is True:
            normalized["coverage_state"] = "invalid"
            normalized["validation_flags"].append("adapter_rejected_usage")
        version = observation.get("source_version")
        version = version if isinstance(version, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) else None
        semantics = observation.get("accounting_semantics", "unknown")
        if provider != "codex" or version not in CODEX_VERSIONS or semantics != "incremental_turn":
            semantics = "unknown"
        body = {**normalized, "provider": provider, "source_type": {"codex": "codex_cli_jsonl", "claude": "claude_cli_json",
                                "antigravity": "antigravity_cli_jsonl"}.get(provider, "offline_contract"),
                "source_version": version, "source_scope": "turn", "accounting_semantics": semantics,
                "request_local_id": identity(observation["request_local_id"]),
                "provider_session_id": None, "provider_request_id": None, "provider_turn_id": None,
                "collector_version": VERSION, "payload_hash": hashed(normalized["raw_allowed_usage"])}
        if observation.get("provider_session_id"):
            body["provider_session_id"] = identity(observation["provider_session_id"])
        if observation.get("supersedes_event_id"):
            prior = identity(observation["supersedes_event_id"])
            with self.tx() as c:
                old = c.execute("SELECT * FROM events WHERE event_id=? AND kind='usage.observed' AND run_id=? AND invocation_id=?", (prior, ids["run_id"], invocation_id)).fetchone()
                if not old or json.loads(old["body"])["request_local_id"] != body["request_local_id"]:
                    raise ValueError("invalid_usage_revision")
            body["supersedes_event_id"] = prior
        return self._append(ids["run_id"], "usage.observed", body, attempt_id=ids["attempt_id"],
                            invocation_id=invocation_id, event_id=observation.get("event_id"))

    def end_invocation(self, ids, invocation_id, outcome, duration):
        health = outcome.measurement or {}
        flags = [f for f in health.get("flags", []) if f in {"malformed_json", "line_overflow", "collector_failed", "incomplete_turn", "unsupported_version"}]
        error = outcome.error if isinstance(outcome.error, str) and outcome.error in FAILURES else "unknown"
        self._append(ids["run_id"], "invocation.finished", {"status": outcome.status if outcome.status in {"success", "error", "draft"} else "error",
                     "failure_type": error if outcome.status == "error" else None,
                     "duration_seconds": max(0, duration), "flags": flags,
                     "coverage_state": health.get("coverage_state") if health.get("coverage_state") in {"complete", "partial", "unavailable", "invalid", "conflict"} else "unavailable"},
                     attempt_id=ids["attempt_id"], invocation_id=invocation_id)

    def end_attempt(self, ids, row, duration):
        self._append(ids["run_id"], "attempt.finished", {"state": identity(row["state"]), "duration_seconds": max(0, duration),
                     "validation_passed": row["result"].get("validation_passed") is True}, attempt_id=ids["attempt_id"])

    def lifecycle(self, run_id, state):
        return self._append(run_id, "lifecycle", {"state": identity(state)})

    def phase(self, ids, phase, duration):
        if phase not in {"validation", "planning", "git", "jira", "approval", "recovery"}:
            raise ValueError("invalid_phase")
        return self._append(ids["run_id"], "phase.finished", {"phase": phase, "duration_seconds": max(0, duration)}, attempt_id=ids["attempt_id"])

    def record_ci_validation(self, request):
        """Append a bounded, sanitized CI observation to the existing metrics ledger."""
        if not isinstance(request, dict):
            raise ValueError("invalid_ci_observation")
        allowed = {"run_id", "event_id", "evidence_sha256"} | CI_EVENT_FIELDS
        if set(request) != allowed:
            raise ValueError("invalid_ci_fields")
        run_id, event_id = identity(request["run_id"]), identity(request["event_id"])
        evidence_hash = sha(request["evidence_sha256"])
        task_id = identity(request["task_id"])
        commit_sha = request["commit_sha"]
        target_base = request["target_base"]
        if not isinstance(commit_sha, str) or not re.fullmatch(r"[a-f0-9]{40}", commit_sha):
            raise ValueError("invalid_ci_commit")
        if target_base is not None and (not isinstance(target_base, str) or not re.fullmatch(r"[a-f0-9]{40}", target_base)):
            raise ValueError("invalid_ci_target_base")
        worktree = request["worktree"]
        if not isinstance(worktree, str) or not re.fullmatch(r"[a-f0-9]{64}", worktree):
            raise ValueError("invalid_ci_worktree")
        if any(type(request[field]) is not int or request[field] not in CI_LEVELS
               for field in ("requested_level", "effective_level")):
            raise ValueError("invalid_ci_level")
        enums = (("freshness", CI_FRESHNESS), ("coverage", CI_COVERAGE), ("stage", CI_STAGES),
                 ("status", CI_STATUSES), ("reuse_decision", CI_REUSE),
                 ("measurement_kind", CI_MEASUREMENTS), ("coverage_state", CI_COVERAGE))
        for field, choices in enums:
            if not isinstance(request[field], str) or request[field] not in choices:
                raise ValueError("invalid_ci_" + field)
        def identifiers(field, *, maximum=256):
            value = request[field]
            if not isinstance(value, list) or len(value) > maximum:
                raise ValueError("invalid_ci_" + field)
            result = []
            for item in value:
                if not isinstance(item, str) or not re.fullmatch(r"[A-Za-z0-9_.:/\\-]{1,400}", item):
                    raise ValueError("invalid_ci_" + field)
                if ".." in item.split("/"):
                    raise ValueError("invalid_ci_" + field)
                result.append(item)
            if len(set(result)) != len(result):
                raise ValueError("invalid_ci_" + field)
            return result
        selected = identifiers("selected_tests", maximum=10000)
        if any(not re.fullmatch(r"[A-Za-z0-9_.:-]{1,400}", item) for item in selected):
            raise ValueError("invalid_ci_selected_tests")
        def reason_codes(field):
            value = request[field]
            if not isinstance(value, list) or len(value) > 256 or any(
                    not isinstance(item, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,127}", item) for item in value):
                raise ValueError("invalid_ci_" + field)
            if len(set(value)) != len(value):
                raise ValueError("invalid_ci_" + field)
            return value
        reasons = reason_codes("selection_reasons")
        escalations = reason_codes("escalations")
        fallback_reasons = reason_codes("fallback_reasons")
        source_evidence = identifiers("source_evidence")
        defects = identifiers("v3_only_defects")
        total_tests = request["total_tests"]
        if total_tests is not None and (type(total_tests) is not int or not 0 <= total_tests <= 1000000):
            raise ValueError("invalid_ci_total_tests")
        if total_tests is not None and len(selected) > total_tests:
            raise ValueError("invalid_ci_test_counts")
        executed_test_count = request["executed_test_count"]
        if type(executed_test_count) is not int or not 0 <= executed_test_count <= 1000000:
            raise ValueError("invalid_ci_executed_test_count")
        suite = suite_execution(request, executed_test_count, source_evidence)
        if request["status"] == "passed" and (total_tests == 0 or (executed_test_count <= 0 and suite != "reused")):
            raise ValueError("invalid_ci_empty_success")
        equality = request["equality_checks"]
        if not isinstance(equality, dict) or len(equality) > 32 or any(
                not isinstance(k, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", k)
                or not isinstance(v, str) or v not in {"equal", "different", "unknown", "missing"}
                for k, v in equality.items()):
            raise ValueError("invalid_ci_equality_checks")
        durations = {}
        for field in ("graph_seconds", "ci_seconds", "validation_seconds"):
            value = request[field]
            if value is not None and (type(value) not in {int, float} or not 0 <= value <= 86400):
                raise ValueError("invalid_ci_duration")
            durations[field] = value
        index_id = request["index_id"]
        generation = request["generation"]
        for field, value in (("index_id", index_id), ("generation", generation)):
            if value is not None:
                identity(value)
        body = {"task_id": task_id, "commit_sha": commit_sha, "worktree": worktree, "target_base": target_base,
                "index_id": index_id, "generation": generation, "freshness": request["freshness"],
                "coverage": request["coverage"], "requested_level": request["requested_level"],
                "effective_level": request["effective_level"], "stage": request["stage"], "status": request["status"],
                "selected_tests": selected, "selected_count": len(selected), "total_tests": total_tests,
                "executed_test_count": executed_test_count,
                "selection_reasons": reasons, **durations, "escalations": escalations,
                "fallback_reasons": fallback_reasons, "reuse_decision": request["reuse_decision"],
                "equality_checks": dict(sorted(equality.items())), "source_evidence": source_evidence,
                "v3_only_defects": defects, "measurement_kind": request["measurement_kind"],
                "coverage_state": request["coverage_state"], "evidence_sha256": evidence_hash,
                "suite_execution": suite, "suite_fingerprint": request["suite_fingerprint"],
                "reused_test_count": request["reused_test_count"],
                "selected_tests_sha256": hashed(selected), "selection_detail": "full"}
        while len(encoded(body).encode("utf-8")) > 24000 and body["selected_tests"]:
            keep = max(0, len(body["selected_tests"]) // 2)
            body["selected_tests"] = body["selected_tests"][:keep]
            body["selection_detail"] = "digest_only"
        with self.tx() as c:
            run = c.execute("SELECT task_id FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if not run:
                raise ValueError("unknown_metrics_run")
            if run["task_id"] != task_id:
                raise ValueError("ci_task_mismatch")
        self._append(run_id, "ci.validation", body, event_id=event_id)
        return {"event_id": event_id, "run_id": run_id, "kind": "ci.validation", "status": body["status"],
                "selected_count": len(selected), "total_tests": total_tests, "coverage_state": body["coverage_state"]}

    def _manual(self, request, kind):
        from .contracts import relative_path, safe
        if not isinstance(request, dict): raise ValueError("invalid_manual_observation")
        allowed = {"run_id", "event_id", "evidence_sha256"}
        allowed |= {"channel", "risk", "status", "head_sha", "scope", "reason"} if kind == "review.recorded" else {"reason"}
        if set(request) - allowed: raise ValueError("unexpected_manual_field")
        run_id, event_id = identity(request["run_id"]), identity(request["event_id"])
        body = {"source": "user_reported", "evidence_sha256": sha(request["evidence_sha256"])}
        if kind == "review.recorded":
            if request.get("channel") not in {"chat_manual", "native_in_host", "human_manual"}: raise ValueError("invalid_review_channel")
            if request.get("risk") not in {"LIGHT", "STANDARD", "STRICT"}: raise ValueError("invalid_review_risk")
            if request.get("status") not in {"requested", "invoked", "skipped", "incomplete", "findings", "no_findings"}: raise ValueError("invalid_review_status")
            head = request.get("head_sha")
            if not isinstance(head, str) or not re.fullmatch(r"[a-f0-9]{40}", head): raise ValueError("invalid_review_sha")
            scope = request.get("scope")
            if not isinstance(scope, list) or not 1 <= len(scope) <= 30: raise ValueError("invalid_review_scope")
            scope = sorted({relative_path(path) for path in scope})
            if any(len(path) > 400 for path in scope): raise ValueError("invalid_review_scope")
            reason = request.get("reason")
            if reason not in {None, "light", "not_useful", "unavailable", "precheck_failed", "not_requested"}: raise ValueError("invalid_review_reason")
            body.update(channel=request["channel"], risk=request["risk"], status=request["status"],
                        head_sha=head, scope=scope, reason=reason, chat_tokens=None, approval_granted=False)
            body["gate"] = "independent_review_pending" if request["risk"] == "STRICT" and request["status"] in {"skipped", "incomplete", "requested"} else "observation_only"
        else:
            if request.get("reason") not in {"quota_ui", "user_limit_observed"}: raise ValueError("invalid_quota_reason")
            body["reason"] = request["reason"]
        safe(body)
        with self.tx() as c:
            if not c.execute("SELECT 1 FROM runs WHERE run_id=?", (run_id,)).fetchone(): raise ValueError("unknown_metrics_run")
        self._append(run_id, kind, body, event_id=event_id)
        return {"event_id": event_id, "run_id": run_id, "kind": kind, "source": "user_reported", "approval_granted": False}

    def record_review(self, request):
        return self._manual(request, "review.recorded")

    def record_quota(self, request):
        return self._manual(request, "quota.user_reported")

    def report(self, run_id):
        with self.tx() as c:
            run = c.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if not run:
                raise ValueError("unknown_metrics_run")
            events = [dict(r, body=json.loads(r["body"])) for r in c.execute("SELECT * FROM events WHERE run_id=? ORDER BY seq", (run_id,))]
        invocations, attempts, state, conflict = {}, {}, "running", False
        lifecycle_state = None
        conflicting_events = set()
        for e in events:
            b, kind = e["body"], e["kind"]
            if kind == "attempt.started":
                attempts[e["attempt_id"]] = {"attempt_id": e["attempt_id"], "state": "running", "duration_seconds": None, "number": b["number"]}
            elif kind == "attempt.finished":
                attempts[e["attempt_id"]].update(b)
                state = b["state"]
            elif kind == "lifecycle":
                lifecycle_state = b["state"]
            elif kind == "invocation.started":
                invocations[e["invocation_id"]] = {**b, "attempt_id": e["attempt_id"], "coverage_state": "partial", "observations": [], "flags": []}
            elif kind == "invocation.finished" and e["invocation_id"] in invocations:
                invocations[e["invocation_id"]].update(b)
            elif kind == "usage.observed" and e["invocation_id"] in invocations:
                invocations[e["invocation_id"]]["observations"].append({**b, "event_id": e["event_id"]})
            elif kind == "identity.conflict":
                conflict = True
                conflicting_events.add(b["event_id"])
        totals, states, failed_tokens = [], [], []
        known_turns = 0
        for inv in invocations.values():
            selected = {}
            ambiguous = set()
            for obs in inv.pop("observations"):
                key = obs["request_local_id"]
                previous = selected.get(key)
                if previous and obs.get("supersedes_event_id") != previous["event_id"]:
                    if any(previous.get(k) != obs.get(k) for k in ("payload_hash", "source_type", "source_version", "accounting_semantics", "coverage_state")):
                        conflict = True
                        ambiguous.add(key)
                    continue
                selected[key] = obs
            inv_totals = []
            for obs in selected.values():
                if obs["request_local_id"] in ambiguous or obs["event_id"] in conflicting_events:
                    inv["coverage_state"] = "conflict"
                elif obs["coverage_state"] == "invalid":
                    inv["coverage_state"] = "invalid"
                elif obs["coverage_state"] != "observed" or obs["accounting_semantics"] == "unknown":
                    if inv["coverage_state"] != "invalid":
                        inv["coverage_state"] = "partial"
                else:
                    inv_totals.append(obs["normalized_usage"]["processed_total"])
            if not selected and inv["coverage_state"] == "complete":
                inv["coverage_state"] = "unavailable"
            inv["usage_observations"] = list(selected.values())
            inv["known_completed_turns"] = sum(o["accounting_semantics"] == "incremental_turn"
                                                  and o["source_version"] in CODEX_VERSIONS
                                                  and o["request_local_id"] not in ambiguous
                                                  and o["event_id"] not in conflicting_events for o in selected.values())
            known_turns += inv["known_completed_turns"]
            inv["known_observed_tokens"] = sum(inv_totals) if inv_totals else None
            totals.extend(inv_totals)
            states.append(inv["coverage_state"])
            if inv.get("status") != "success" or attempts[inv["attempt_id"]]["state"] in {"RETRYING", "FAILED", "BLOCKED", "INTERRUPTED"}:
                failed_tokens.extend(inv_totals)
        coverage = ("conflict" if conflict else "invalid" if "invalid" in states else "complete" if states and all(s == "complete" for s in states)
                    else "partial" if totals or "partial" in states else "unavailable")
        if any(a["state"] == "running" for a in attempts.values()):
            coverage = "partial"
        collector_health = "ok"
        management = self.directory / "state.sqlite3"
        if management.is_file():
            # A failed write to this ledger is recorded in the independent managed
            # DB. Do not lose that warning on restart or in standalone suite reports.
            with closing(sqlite3.connect(f"{management.as_uri()}?mode=ro", uri=True, timeout=2)) as c:
                failure = c.execute("SELECT 1 FROM managed_settings WHERE key=?", ("metrics_error:" + run["task_id"],)).fetchone()
                if failure:
                    collector_health = "collector_unavailable"
                    if coverage not in {"conflict", "invalid"}: coverage = "partial"
        known = sum(totals) if totals else None
        failures = {}
        for inv in invocations.values():
            if inv.get("status") == "error":
                key = inv.get("failure_type") or "unknown"
                failures[key] = failures.get(key, 0) + 1
        purposes_known = bool(invocations) and all(i.get("purpose", "unknown") != "unknown" for i in invocations.values())
        reviews = [e["body"] for e in events if e["kind"] == "review.recorded"]
        quota_reports = [e["body"] for e in events if e["kind"] == "quota.user_reported"]
        ci_validations = [{"event_id": e["event_id"], **e["body"]} for e in events if e["kind"] == "ci.validation"]
        return {"schema_version": VERSION, "run_id": run_id, "task_id": run["task_id"], "profile": json.loads(run["profile"]),
                "accounting_version": "lean-p0-v1", "provider_invocations_observed": len(invocations),
                "provider_invocations": len(invocations) if collector_health == "ok" else None,
                "known_completed_turn_events": known_turns,
                "model_turns_observed": known_turns if coverage == "complete" else None,
                "verification_phases_observed": sum(e["kind"] == "phase.finished" and e["body"]["phase"] == "validation" for e in events),
                "repair_invocations": sum(i.get("purpose") == "repair" for i in invocations.values()) if purposes_known else None,
                "known_repair_invocations": sum(i.get("purpose") == "repair" for i in invocations.values()),
                "failure_buckets": failures,
                "quota_block_events": {"provider_result": failures.get("quota", 0) + failures.get("quota_exhausted", 0),
                                       "user_reported": len(quota_reports), "account_ui_coverage": "not_integrated",
                                       "failure_coverage": "partial" if failures.get("unknown") else "observed"},
                "review_observations": reviews, "ci_validations": ci_validations,
                "chat_tokens": None, "quality_approval_granted_by_observer": False,
                "profile_hash": run["profile_hash"], "run_revision": hashed([(e["event_id"], e["body"]) for e in events]),
                "state": lifecycle_state if lifecycle_state is not None else state, "coverage_state": coverage, "known_observed_tokens": known,
                "collector_health": collector_health,
                "complete_run_tokens": known if coverage == "complete" else None, "reported_session_tokens": None,
                "failed_attempt_tokens_known": sum(failed_tokens) if failed_tokens else None,
                "retry_count": max(0, len(attempts) - 1), "attempts": list(attempts.values()), "invocations": list(invocations.values()),
                "expected_invocations": len(invocations), "observed_invocations": sum(i["known_observed_tokens"] is not None for i in invocations.values()),
                "model_duration_seconds": sum(i.get("duration_seconds", 0) for i in invocations.values()),
                "phase_duration_seconds": {p: sum(e["body"]["duration_seconds"] for e in events if e["kind"] == "phase.finished" and e["body"]["phase"] == p) for p in {e["body"]["phase"] for e in events if e["kind"] == "phase.finished"}},
                "task_wall_time_seconds": max(0, (datetime.fromisoformat(events[-1]["at"]) - datetime.fromisoformat(run["created_at"])).total_seconds()) if events else None,
                "human_attention_minutes": None, "outside_scope_possible": True,
                "scope_coverage": "managed_provider_turns_only", "as_of": utc(), "normalizer_version": VERSION,
                "contract_basis": "official_jsonl_documentation_and_offline_fixtures",
                "provider_coverage": {"codex_cli_local": "supported_0.164.0", "claude_cli_local": "observed_unverified",
                                      "antigravity_cli_local": "observed_unverified", "codex_cloud": "not_integrated", "gms": "not_integrated", "mock": "synthetic_only"}}

    def runs(self, task_id=None):
        with self.tx() as c:
            return [dict(r) for r in c.execute("SELECT run_id,task_id,profile_hash,created_at FROM runs ORDER BY created_at") if task_id is None or r["task_id"] == task_id]

    def suite(self, request):
        suite_id = identity(request["suite_id"])
        items, tasks = [], set()
        for item in request["items"]:
            ids = [identity(t) for t in item["task_ids"]]
            if not ids or len(ids) != len(set(ids)) or tasks.intersection(ids):
                raise ValueError("benchmark_task_identity_conflict")
            tasks.update(ids)
            difficulty = item["difficulty"]
            if difficulty not in {"S", "M", "L", "XL"}:
                raise ValueError("invalid_difficulty")
            items.append({"item_id": identity(item["item_id"]), "task_ids": ids, "difficulty": difficulty,
                          "ac_sha256": sha(item["ac_sha256"]), "evaluation_sha256": sha(item["evaluation_sha256"])})
        if not items or len(items) > 100 or len({i["item_id"] for i in items}) != len(items):
            raise ValueError("invalid_benchmark_items")
        body = {"suite_id": suite_id, "suite_version": identity(request["suite_version"]), "items": items}
        with self.tx() as c:
            old = c.execute("SELECT body FROM suites WHERE suite_id=?", (suite_id,)).fetchone()
            if old:
                if old[0] != encoded(body):
                    raise ValueError("immutable_suite")
            else:
                if any(r[0] in tasks for r in c.execute("SELECT task_id FROM runs")):
                    raise ValueError("suite_must_precede_runs")
                c.execute("INSERT INTO suites VALUES(?,?,?)", (suite_id, utc(), encoded(body)))
        return body

    def suite_report(self, suite_id):
        with self.tx() as c:
            suite = c.execute("SELECT * FROM suites WHERE suite_id=?", (suite_id,)).fetchone()
            if not suite:
                raise ValueError("unknown_suite")
            outcomes = [json.loads(r[0]) for r in c.execute("SELECT body FROM outcomes WHERE suite_id=? ORDER BY seq", (suite_id,))]
        items, all_reports = [], []
        for item in json.loads(suite["body"])["items"]:
            reports = [self.report(r["run_id"]) for t in item["task_ids"] for r in self.runs(t) if r["created_at"] >= suite["created_at"]]
            all_reports.extend(reports)
            revisions = {r["run_id"]: r["run_revision"] for r in reports}
            outcome = next((o for o in reversed(outcomes) if o["item_id"] == item["item_id"]), None)
            approved_tasks = {r["task_id"] for r in reports if r["state"] == "COMPLETED"}
            success = bool(outcome and outcome["run_revisions"] == revisions and all(outcome["gates"].values()) and set(item["task_ids"]) <= approved_tasks)
            latest = {r["task_id"]: r for r in reports}
            status = "verified_success" if success else "not_attempted" if not reports else "blocked" if any(r["state"] in {"BLOCKED", "WAITING_FOR_PROVIDER"} for r in latest.values()) else "failed" if any(r["state"] in {"FAILED", "INTERRUPTED", "CANCELLED"} for r in latest.values()) else "unverified"
            items.append({**item, "status": status, "verified_success": success, "run_revisions": revisions})
        success_count = sum(i["verified_success"] for i in items)
        complete = bool(all_reports) and all(r["coverage_state"] == "complete" for r in all_reports)
        known_values = [r["known_observed_tokens"] for r in all_reports if r["known_observed_tokens"] is not None]
        known = sum(known_values) if known_values else None
        return {"suite_id": suite_id, "items": items, "predefined_item_count": len(items),
                "attempted_item_count": sum(i["status"] != "not_attempted" for i in items), "verified_success_count": success_count,
                "blocked_count": sum(i["status"] == "blocked" for i in items), "not_attempted_count": sum(i["status"] == "not_attempted" for i in items),
                "failed_count": sum(i["status"] == "failed" for i in items),
                "unverified_count": sum(i["status"] == "unverified" for i in items),
                "quality_pass_rate": success_count / len(items), "known_observed_tokens": known,
                "coverage_state": "complete" if complete else "partial" if known is not None else "unavailable",
                "tokens_per_verified_success": known / success_count if complete and success_count and known is not None else None,
                "ratio_status": "defined" if complete and success_count else "undefined_zero_success" if not success_count else "undefined_incomplete_usage",
                "as_of": utc()}

    def outcome(self, request):
        report = self.suite_report(identity(request["suite_id"]))
        item = next((i for i in report["items"] if i["item_id"] == request["item_id"]), None)
        if not item or not item["run_revisions"] or request["run_revisions"] != item["run_revisions"]:
            raise ValueError("evaluation_subject_changed")
        if sha(request["evaluation_sha256"]) != item["evaluation_sha256"]:
            raise ValueError("independent_evaluation_mismatch")
        gates = request["gates"]
        if set(gates) != set(GATES) or any(type(v) is not bool for v in gates.values()):
            raise ValueError("explicit_quality_gates_required")
        if request.get("independent") is not True:
            raise ValueError("independent_evaluation_required")
        # This is a deliberate operator/evaluator attestation, not model self-grading.
        # Its artifact lives outside provider worktrees and is checked byte-for-byte.
        runtime = next((p for p in (self.directory, *self.directory.parents) if p.name == ".local_runtime"), None)
        if runtime is None:
            raise ValueError("independent_evidence_directory_required")
        name = request.get("evidence_file")
        if not isinstance(name, str) or Path(name).is_absolute():
            raise ValueError("independent_evidence_file_required")
        path = (runtime.parent / name).resolve()
        allowed = (runtime / "observability-evaluations").resolve()
        if not path.is_relative_to(allowed) or path.suffix != ".json" or not path.is_file() or path.stat().st_size > 24000:
            raise ValueError("invalid_independent_evidence_path")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != sha(request["evidence_sha256"]):
            raise ValueError("independent_evidence_hash_mismatch")
        artifact = json.loads(data)
        for key in ("suite_id", "item_id", "run_revisions", "evaluation_sha256", "gates", "independent", "evaluator"):
            if artifact.get(key) != request[key]:
                raise ValueError("independent_evidence_subject_mismatch")
        body = {"item_id": item["item_id"], "run_revisions": item["run_revisions"], "gates": gates,
                "evaluation_sha256": item["evaluation_sha256"], "evidence_sha256": sha(request["evidence_sha256"]),
                "evaluator": identity(request["evaluator"]), "independent": True, "evaluation_method": "operator_attestation"}
        with self.tx() as c:
            c.execute("INSERT INTO outcomes(suite_id,item_id,at,body) VALUES(?,?,?,?)", (report["suite_id"], item["item_id"], utc(), encoded(body)))
        return self.suite_report(report["suite_id"])
