"""Durable management state. Existing native/manual Store is intentionally unchanged."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import uuid

from .contracts import HarnessError, canonical_path, digest, encode, identifier, overlaps, person, replace_file, safe, spelled_path
from .providers import EFFORTS, PROVIDERS, REMOVED_PROVIDERS, listed, single

from .ladder import MAX_QUESTIONS, attempt_limit, open_question, readable_answer

PAYLOAD_LIMIT = 128_000  # contracts.safe's size limit

ACTIVE = {"PLANNING", "RUNNING", "VALIDATING", "RETRYING"}
TERMINAL = {"COMPLETED", "CANCELLED"}
STATES = ACTIVE | TERMINAL | {"CREATED", "READY", "REVIEW_REQUIRED", "FAILED", "BLOCKED", "PAUSED",
                            "QUOTA_EXHAUSTED", "WAITING_FOR_PROVIDER", "WAITING_FOR_APPROVAL", "INTERRUPTED"}
ORCA_PROVIDERS = {"codex", "claude", "antigravity"}  # Orca starts these itself, so it does not follow the registry
PRIORITIES = {"high": 0, "normal": 1, "low": 2}
# Why a ready Task cannot start at this moment; it stays queued.
NOT_NOW = {"worker_busy", "orca_concurrency_limit", "dependency_not_completed", "execution_budget_exhausted", "unknown_task",
           "group_not_running", "group_run_limit", "group_review_too_large", "group_waits_for_old_tasks", "group_task_collected"}


def _validate_orca_settings(model, effort):
    if model is not None and (not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}", model)):
        raise HarnessError("invalid_orca_model")
    if effort is not None and effort not in EFFORTS:
        raise HarnessError("invalid_orca_effort")


def _entries(entries, error):
    """Provider names of an ordered `[{provider, model?, effort?}]` list."""
    if not isinstance(entries, list) or not entries or any(not isinstance(entry, dict) for entry in entries):
        raise HarnessError(error)
    names = [entry.get("provider") for entry in entries]
    if any(name not in listed() for name in names):
        raise HarnessError("unsupported_provider")
    if len(set(names)) != len(names) or any(set(entry) - {"provider", "model", "effort"} for entry in entries):
        raise HarnessError(error)
    for entry in entries:
        _validate_orca_settings(entry.get("model"), entry.get("effort"))
        if entry.get("effort") is not None and entry["effort"] not in PROVIDERS[entry["provider"]].efforts:
            raise HarnessError("invalid_orca_effort")
    return names


def _pending_route(execution):
    """SELECT-001: a direct run that only names its role. Registration fills in everything that is refused here."""
    if (any(key in execution for key in ("providers", "review_providers", "ladder", "model", "effort", "preferred_provider", "fallback_provider", "session_id"))
            or execution.get("allow_fallback", False) is not False):
        raise HarnessError("routing_conflicts_with_explicit_execution")
    from .assurance import LEVELS
    if "assurance" in execution and execution["assurance"] not in LEVELS: raise HarnessError("invalid_assurance")
    if type(execution.setdefault("continue_partial", False)) is not bool: raise HarnessError("invalid_continue_partial")
    if type(execution.get("wait_for_quota", False)) is not bool: raise HarnessError("invalid_wait_for_quota")
    execution.setdefault("max_attempts", 3)


def _provider_chain(execution):
    """PROVIDER-001: the approved local providers in switching order; None without `providers`."""
    from .assurance import settle
    routed = execution.get("runtime", "local") == "local" and "routing" in execution
    if routed and "routing_selection" not in execution: return _pending_route(execution)
    if "ladder" in execution and not (routed and isinstance(execution["ladder"], list) and execution["ladder"] and "providers" in execution):
        raise HarnessError("ladder_is_read_only")
    settle(execution)  # POLICY-001: may name the reviewers
    if "providers" not in execution:
        if "continue_partial" in execution:
            raise HarnessError("continue_partial_requires_providers")
        if "review_providers" in execution:
            raise HarnessError("review_providers_requires_providers")
        if "wait_for_quota" in execution:
            raise HarnessError("wait_for_quota_requires_providers")
        return None
    chain = execution["providers"]
    if execution.get("runtime", "local") != "local":
        raise HarnessError("provider_chain_requires_local_runtime")
    if ("routing" in execution or "routing_selection" in execution) and not (routed and "ladder" in execution):
        raise HarnessError("routing_conflicts_with_explicit_execution")
    names = _entries(chain, "invalid_provider_chain")
    # REVIEW-001: the only possible author can never be the only reviewer.
    if "review_providers" in execution and _entries(execution["review_providers"], "invalid_review_providers") == names[:1] == names:
        raise HarnessError("review_requires_another_provider")
    if type(execution.setdefault("continue_partial", False)) is not bool:
        raise HarnessError("invalid_continue_partial")
    if type(execution.get("wait_for_quota", False)) is not bool:
        raise HarnessError("invalid_wait_for_quota")
    # The chain is the only switching rule of its Task; contradictory settings are rejected.
    if (execution.get("preferred_provider", names[0]) != names[0] or execution.get("fallback_provider", "none") != "none"
            or execution.get("allow_fallback", False) is not False
            or any(key in execution for key in ("model", "effort"))):
        raise HarnessError("provider_chain_conflicts_with_execution")
    execution["preferred_provider"] = names[0]
    return names


def _replace_orca_settings(execution, provider, model, effort):
    previous = execution["preferred_provider"]
    if effort is not None and model is None:
        raise HarnessError("orca_effort_requires_model")
    _validate_orca_settings(model, effort)
    if previous != provider and model is None and (execution.get("model") or execution.get("effort")):
        raise HarnessError("replacement_orca_model_required")
    before = {"provider": previous, "model": execution.get("model"), "effort": execution.get("effort")}
    if model is not None:
        execution["model"] = model
        execution.pop("effort", None)
        if effort is not None:
            execution["effort"] = effort
    after = {"provider": provider, "model": execution.get("model"), "effort": execution.get("effort")}
    if before == after:
        return {}
    review = execution["orca"]
    if any(review.get(key) for key in ("review_provider", "review_model", "review_effort")):
        review_provider = review.get("review_provider", previous)
        if provider != previous:
            review["review_provider"] = review_provider
        for field in ("model", "effort"):
            if review.get("review_" + field) is not None:
                continue
            # Unset reviewer options inherit from a same-provider author. Keep the
            # existing effective request, including omissions that meant host default.
            inherited = before[field] if review_provider == previous else None
            new_default = after[field] if review_provider == provider else None
            if inherited != new_default:
                if inherited is None:
                    raise HarnessError("replacement_would_change_reviewer_settings")
                review["review_" + field] = inherited
    return {"previous_author": before, "requested_author": after}


def _require_orca_model(execution):
    if execution["runtime"] != "orca":
        return
    config = execution["orca"]
    if execution.get("effort") and not execution.get("model"):
        raise HarnessError("orca_effort_requires_model")
    review_inherits = config.get("review_provider", execution["preferred_provider"]) == execution["preferred_provider"]
    if config.get("review_effort") and not (config.get("review_model") or (review_inherits and execution.get("model"))):
        raise HarnessError("orca_effort_requires_model")


def _comparable(body):
    """A Task without the case of its scope on Windows: older Tasks were stored in lower case there."""
    return {**body, "scope": {key: [os.path.normcase(name).replace("\\", "/") for name in names] for key, names in body["scope"].items()}}


def validate(body, root, *, for_registration=False, saved=False):
    safe(body)
    if not isinstance(body, dict):
        raise HarnessError("invalid_task")
    try:
        identifier(body["task_id"])
        if not isinstance(body["objective"], str) or not body["objective"].strip():
            raise HarnessError("invalid_objective")
        acs = body["acceptance_criteria"]
        scope = body["scope"]
        if not isinstance(acs, list) or not acs or any(not isinstance(x, str) or not x.strip() for x in acs):
            raise HarnessError("invalid_criteria")
        allowed = scope["allowed_paths"]
        if not isinstance(allowed, list) or not allowed:
            raise HarnessError("empty_scope")
        scope = {"allowed_paths": [spelled_path(root, p) for p in allowed],
                 "forbidden_paths": [spelled_path(root, p) for p in scope.get("forbidden_paths", [])]}
        for path in scope["allowed_paths"]:
            if any(overlaps(path, p) for p in scope["forbidden_paths"]):
                raise HarnessError("conflicting_scope")
        priority = body.get("priority", "normal")
        if priority not in PRIORITIES:
            raise HarnessError("invalid_priority")
        execution = dict(body.get("execution", {}))
        if "group" in execution and not saved: raise HarnessError("group_is_read_only")  # PARALLEL-001: only an approved plan sets it
        if "routing" in execution and "routing_selection" not in execution and "preferred_provider" in execution:
            raise HarnessError("routing_conflicts_with_explicit_execution")
        chain = _provider_chain(execution)
        defaults = {"preferred_provider": "codex", "fallback_provider": "none", "max_attempts": 2,
                    "timeout_seconds": 1800, "total_timeout_seconds": 3600, "sandbox": "workspace-write",
                    "allow_fallback": False, "runtime": "local"}
        for k, v in defaults.items():
            execution.setdefault(k, v)
        if execution["runtime"] not in {"local", "orca"}:
            raise HarnessError("unsupported_runtime")
        providers = set(chain) if chain else set(single()) if execution["runtime"] == "local" else ORCA_PROVIDERS
        removed = REMOVED_PROVIDERS if saved else set()
        if execution["preferred_provider"] not in providers | removed:
            raise HarnessError("unsupported_provider")
        if execution["runtime"] == "orca":
            config = execution.get("orca", {})
            if not isinstance(config, dict): raise HarnessError("invalid_orca_configuration")
            if set(config) - {"run_id", "repo_id", "coordinator_id", "max_active_tasks", "review_provider", "review_model", "review_effort"}:
                raise HarnessError("invalid_orca_configuration")
            for key in ("run_id", "repo_id", "coordinator_id"):
                identifier(config.get(key))
            cap = config.get("max_active_tasks", 2)
            if type(cap) is not int or not 1 <= cap <= 16:
                raise HarnessError("invalid_orca_concurrency")
            execution["orca"] = {**config, "max_active_tasks": cap}
            if config.get("review_provider", execution["preferred_provider"]) not in providers:
                raise HarnessError("unsupported_review_provider")
            _validate_orca_settings(execution.get("model"), execution.get("effort"))
            _validate_orca_settings(config.get("review_model"), config.get("review_effort"))
            if execution["allow_fallback"]: raise HarnessError("orca_implicit_fallback_forbidden")
        # "none" disables quota fallback.
        if execution["fallback_provider"] not in {*single(), "none", *removed}:
            raise HarnessError("unsupported_provider")
        for key, cap in (("max_attempts", 5), ("timeout_seconds", 7200), ("total_timeout_seconds", 14400)):
            if type(execution[key]) is not int or not 1 <= execution[key] <= cap:
                raise HarnessError("invalid_execution_limit")
        if "objective_mode" in execution and execution["objective_mode"] not in ("repeat", "once"):
            raise HarnessError("invalid_objective_mode")
        if execution["sandbox"] not in {"read-only", "workspace-write"} or type(execution["allow_fallback"]) is not bool:
            raise HarnessError("unsafe_execution_policy")
        safety = {"require_approval": True, "allow_destructive_operations": False, **body.get("safety", {})}
        if type(safety["require_approval"]) is not bool or safety["allow_destructive_operations"] is not False:
            raise HarnessError("unsafe_safety_policy")
        if type(execution.get("author_report", False)) is not bool: raise HarnessError("invalid_author_report")
        if execution.get("author_report") and execution["runtime"] != "local": raise HarnessError("author_report_requires_local_runtime")
        from .knowledge_use import settle as settle_knowledge
        settle_knowledge(execution)
        deps = body.get("depends_on", [])
        if not isinstance(deps, list) or body["task_id"] in deps:
            raise HarnessError("invalid_dependencies")
        for dep in deps:
            identifier(dep)
        files = body.get("context_files", [])
        if not isinstance(files, list) or len(files) > 20:
            raise HarnessError("invalid_context")
        files = [canonical_path(root, p) for p in files]
        # Context is explicitly limited to product source, tests and documentation.
        from .runtime import project_paths
        roots = project_paths(root)["context_roots"]
        for p in files:
            if not any(p.startswith(d + "/") for d in roots):
                raise HarnessError("context_not_code")
        checks = body.get("validation", [])
        if not isinstance(checks, list) or len(checks) > 20:
            raise HarnessError("invalid_validation")
        covered = set()
        for check in checks:
            if not isinstance(check, dict) or not isinstance(check.get("argv"), list):
                raise HarnessError("invalid_validation")
            argv = check["argv"]
            if not argv or any(not isinstance(s, str) for s in argv):
                raise HarnessError("invalid_validation")
            python_check = len(argv) >= 3 and argv[0] == "python" and argv[1] == "-m" and argv[2] in {"unittest", "pytest", "compileall"}
            if not python_check and argv != ["git", "diff", "--check"]:
                raise HarnessError("validation_command_not_allowed")
            # Never accept arbitrary test-runner options: pytest --basetemp clears paths,
            # and config/plugin options can redirect execution outside the declared checkout.
            if python_check:
                mode = argv[2]
                options = {"unittest": {"-v", "-q", "-f", "-b", "-c", "--verbose", "--quiet", "--failfast", "--buffer"},
                           "pytest": {"-v", "-q", "-x", "--disable-warnings", "--strict-markers"},
                           "compileall": {"-q"}}[mode]
                paired = {"-s", "--start-directory", "-p", "--pattern", "-t", "--top-level-directory", "-k"} if mode == "unittest" else set()
                expect = None
                for token in argv[3:]:
                    if expect:
                        if token.startswith("-") or "=" in token: raise HarnessError("unsafe_validation_arguments")
                        expect = None
                    elif token in paired: expect = token
                    elif token.startswith("-") and token not in options: raise HarnessError("unsafe_validation_arguments")
                    elif "=" in token: raise HarnessError("unsafe_validation_arguments")
                if expect: raise HarnessError("unsafe_validation_arguments")
            if any(s in {"-c", "--output-directory"} or Path(s).is_absolute() or ".." in Path(s).parts for s in argv[3:]):
                raise HarnessError("unsafe_validation_arguments")
            if not isinstance(check.get("acs"), list) or not check["acs"] or any(ac not in acs for ac in check["acs"]):
                raise HarnessError("invalid_validation_coverage")
            covered.update(check["acs"])
        if not checks or covered != set(acs):
            raise HarnessError("all_criteria_require_validation")
        result = dict(task_id=body["task_id"], objective=body["objective"], priority=priority, scope=scope,
                    acceptance_criteria=acs, execution=execution, safety=safety, depends_on=deps,
                    context_files=files, validation=checks, documentation=body.get("documentation", {}))
        if for_registration:
            return _registration(result, root)
        return result
    except (KeyError, TypeError, AttributeError):
        raise HarnessError("invalid_task") from None


def legacy_official_v3_failed(checks):
    """A failed official V3 in a validation list written before official_v3_unresolved
    existed (CI-VTIER-001 3rd/4th review R02/R403)."""
    if not isinstance(checks, list):
        return False
    planners = [c.get("planner") for c in checks if isinstance(c, dict) and isinstance(c.get("planner"), dict)]
    return any(p.get("effective_tier") == "V3" and p.get("actual_status") == "failed" for p in planners)


def _registration(body, root, *, previous=None):
    execution = body["execution"]
    if "routing_selection" in execution:
        raise HarnessError("routing_selection_is_read_only")
    if "routing" in execution:
        from .routing import is_local, prepare
        body = prepare(root, body, previous)
        if is_local(body["execution"]): _provider_chain(body["execution"])
    _require_orca_model(body["execution"])
    safe(body)
    return body


class ManagedStore:
    def __init__(self, directory, root):
        self.directory, self.root = Path(directory).resolve(), Path(root).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "state.sqlite3"
        self._metrics = None
        with self.tx() as c:
            c.execute("CREATE TABLE IF NOT EXISTS managed_tasks(id TEXT PRIMARY KEY, body TEXT NOT NULL, hash TEXT NOT NULL, state TEXT NOT NULL, priority INTEGER NOT NULL, lease TEXT, pid INTEGER, started REAL, attempt INTEGER NOT NULL DEFAULT 0, elapsed REAL NOT NULL DEFAULT 0, control TEXT, worktree TEXT, result TEXT NOT NULL DEFAULT '{}')")
            c.execute("CREATE TABLE IF NOT EXISTS managed_events(id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL, at REAL NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS managed_settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS managed_groups(id TEXT PRIMARY KEY, body TEXT NOT NULL, hash TEXT NOT NULL, status TEXT NOT NULL, control TEXT, result TEXT NOT NULL)")

    def observe(self, task, action, *args, connection=None):
        """Shadow failures cannot change execution, but remain visible after restart."""
        try:
            if self._metrics is None:
                from .observability import MetricsStore
                self._metrics = MetricsStore(self.directory)
            return getattr(self._metrics, action)(*args)
        except Exception:
            values = ("metrics_error:" + task, '"collector_unavailable"')
            if connection is not None:
                connection.execute("INSERT OR IGNORE INTO managed_settings VALUES(?,?)", values)
            else:
                with self.tx() as c:
                    c.execute("INSERT OR IGNORE INTO managed_settings VALUES(?,?)", values)
            return None

    def observe_idle_state(self, task):
        # Serialize the read AND projection append with claim/control/ready. A stale
        # PAUSED/READY snapshot must never arrive after a newer worker completion.
        # Reuse this connection for failure warnings rather than opening a nested tx.
        with self.tx() as c:
            row = self.row(c, task)
            run_id = json.loads(row["result"]).get("metrics_run_id")
            if not row["lease"] and run_id:
                self.observe(task, "lifecycle", run_id, row["state"], connection=c)
        return self.get(task)

    @contextmanager
    def tx(self):
        c = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        c.row_factory = sqlite3.Row
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except sqlite3.Error:
            c.rollback()
            raise HarnessError("storage_unavailable") from None
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def event(self, c, task, kind, body=None):
        safe(body or {})
        c.execute("INSERT INTO managed_events(task_id,kind,body,at) VALUES(?,?,?,?)", (task, kind, encode(body or {}), time.time()))

    def row(self, c, task):
        r = c.execute("SELECT * FROM managed_tasks WHERE id=?", (task,)).fetchone()
        if r is None:
            raise HarnessError("unknown_task")
        return r

    def create(self, body, *, restored=False):
        """`restored`: the Task goes on in a folder of its own, whose files are not those of this checkout."""
        # Compare an idempotent submission under the original row's input contract.
        # Every new insert must meet the current Orca launch contract.
        body = validate(body, self.root)
        with self.tx() as c:
            old = c.execute("SELECT hash,body FROM managed_tasks WHERE id=?", (body["task_id"],)).fetchone()
            previous = validate(json.loads(old[1]), self.root, saved=True) if old else None
            if not old or "routing" in body["execution"] or "routing_selection" in body["execution"]:
                body = _registration(body, self.root, previous=previous["execution"] if previous else None)
            if old and old[0] != digest(body) and _comparable(previous) != _comparable(body):
                raise HarnessError("task_id_conflict")
            if not old:
                from .knowledge_use import check_topic
                check_topic(self.root, body["execution"])
                from .isolation import check_context
                if not restored: check_context(body, self.root)
                from .planning import build_plan
                try:
                    build_plan([json.loads(r[0]) for r in c.execute("SELECT body FROM managed_tasks")] + [body])
                except ValueError as exc:
                    raise HarnessError("invalid_dependency_graph_" + str(exc)) from None
                c.execute("INSERT INTO managed_tasks(id,body,hash,state,priority) VALUES(?,?,?,'CREATED',?)", (body["task_id"], encode(body), digest(body), PRIORITIES[body["priority"]]))
                self.event(c, body["task_id"], "CREATED", {"spec_hash": digest(body)})
                c.execute("UPDATE managed_tasks SET state='READY' WHERE id=?", (body["task_id"],))
                self.event(c, body["task_id"], "READY")
        return self.get(body["task_id"])

    def get(self, task):
        with self.tx() as c:
            row = dict(self.row(c, task))
        row["task"] = json.loads(row.pop("body")); row["result"] = json.loads(row["result"])
        return row

    def tasks(self, state=None):
        with self.tx() as c:
            return [dict(r) for r in c.execute("SELECT id,state,priority,attempt,pid,worktree,elapsed FROM managed_tasks ORDER BY priority,id") if state is None or r["state"] == state]

    def unmerged(self, row):
        """The directly approved Tasks this one depends on whose change its checkout does not have yet."""
        from .isolation import git
        missing = []
        for name in row["task"]["depends_on"]:
            result = self.get(name)["result"]; sha = result.get("commit_sha")
            if not result.get("direct_approval") or not sha: continue
            tree = row["worktree"] if row["worktree"] and Path(row["worktree"]).is_dir() else self.root
            try:
                # Merged, or taken over as an equal change (cherry-pick), or the same files among others (squash).
                if (git(tree, "cherry", "HEAD", sha, sha + "^").startswith("+")
                        and git(tree, "diff", "--name-only", sha, "HEAD", "--", *(":(top,literal)" + n for n in git(tree, "diff", "--name-only", "--no-renames", "-z", sha + "^", sha).split("\0") if n)).strip()):
                    missing.append(name)
            except HarnessError: missing.append(name)  # one unreadable commit must not stop the other Tasks
        return missing

    def _admit(self, c, r, body, validation_only=False):
        """Refuse a start that has to wait for another Task or has no try or time left."""
        if r["lease"]:
            raise HarnessError("worker_busy")
        active = c.execute("SELECT id,worktree,body FROM managed_tasks WHERE lease IS NOT NULL").fetchall()
        if r["worktree"] and any(x["worktree"] and Path(x["worktree"]).resolve() == Path(r["worktree"]).resolve() for x in active):
            raise HarnessError("worker_busy")
        if body["execution"].get("runtime") == "orca":
            cap = body["execution"]["orca"].get("max_active_tasks", 2)
            if sum(json.loads(x["body"])["execution"].get("runtime") == "orca" for x in active) >= cap:
                raise HarnessError("orca_concurrency_limit")
        if body["execution"].get("group"):
            from .group import admit
            admit(self, c, body, validation_only=validation_only)
        else:
            for dep in body["depends_on"]:
                if self.row(c, dep)["state"] != "COMPLETED":
                    raise HarnessError("dependency_not_completed")
        if (not validation_only and r["attempt"] >= attempt_limit(body["execution"], json.loads(r["result"]))) or r["elapsed"] >= body["execution"]["total_timeout_seconds"]:
            raise HarnessError("execution_budget_exhausted")

    def startable(self, task):
        """Whether a process started for this ready Task would get to claim it. Changes nothing."""
        try:
            with self.tx() as c:
                r = self.row(c, task)
                if r["state"] != "READY": return False
                self._admit(c, r, json.loads(r["body"]))
        except HarnessError as exc:
            if str(exc) not in NOT_NOW: raise
            return False
        return not self.unmerged(self.get(task))

    def exclude_wait(self, task, seconds):
        """PARALLEL-001: time spent waiting for a turn to test is recorded, and is not the Task's own time."""
        if seconds < 0.05: return
        with self.tx() as c:
            r = c.execute("SELECT * FROM managed_tasks WHERE id=?", (task,)).fetchone()  # a group's own checks are of no Task
            if r is None or not r["lease"] or r["pid"] != os.getpid(): return
            c.execute("UPDATE managed_tasks SET started=started+? WHERE id=?", (seconds, task))
            self.event(c, task, "checks_waited", {"seconds": round(seconds, 1)})

    def claim(self, task, *, validation_only=False):
        row = self.get(task)
        if (row["state"] == "READY" or validation_only) and not row["lease"] and self.unmerged(row): raise HarnessError("dependency_not_merged")
        with self.tx() as c:
            r = self.row(c, task)
            if validation_only:  # one step: a refused start leaves the Task as it was, and a queued author run stays one
                self._prepare_validation(c, r); r = self.row(c, task)
            if r["state"] != "READY":
                raise HarnessError("task_not_ready")
            body = json.loads(r["body"])
            self._admit(c, r, body, validation_only)
            # A removed AI never starts, so finding that out must not use up a try.
            counted = not validation_only and body["execution"]["preferred_provider"] not in REMOVED_PROVIDERS
            lease = uuid.uuid4().hex
            c.execute("UPDATE managed_tasks SET state='PLANNING',lease=?,pid=?,started=?,attempt=attempt+?,control=NULL WHERE id=?", (lease, os.getpid(), time.time(), int(counted), task))
            values = json.loads(r["result"])
            if values.pop("postponed", None): c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (encode(values), task))
            self.event(c, task, "PLANNING", {"lease": lease, "pid": os.getpid(), "validation_only": validation_only})
        return self.get(task)

    def update(self, task, lease, state, *, result=None, worktree=None, release=False, settled_external=False,
               yield_to_control=False, headroom=0):
        overridden = False
        if state not in STATES:
            raise HarnessError("invalid_state")
        with self.tx() as c:
            r = self.row(c, task)
            if not lease or r["lease"] != lease:
                raise HarnessError("stale_lease")
            if settled_external:
                if (json.loads(r["body"])["execution"].get("runtime") != "orca"
                        or not result or result.get("runtime", {}).get("settled") is not True):
                    raise HarnessError("orca_settlement_required")
                if r["control"]:
                    overridden = state not in {"PAUSED", "CANCELLED"}
                    state = "CANCELLED" if r["control"] == "cancel" else "PAUSED"
            if r["control"] and yield_to_control:
                # CI-VTIER-001 5th review R501 / 6th review R602: the latest control decides the
                # final state, also over a PAUSED or INTERRUPTED decision (a later cancel wins).
                latest = "CANCELLED" if r["control"] == "cancel" else "PAUSED"
                overridden = state not in {"PAUSED", "CANCELLED", "INTERRUPTED"}
                if state != latest and not (state == "CANCELLED" and latest == "PAUSED"):
                    state = latest
            if r["control"] and state not in {"PAUSED", "CANCELLED", "INTERRUPTED"}:
                raise HarnessError("control_requested")
            values = json.loads(r["result"])
            if settled_external:
                incoming = dict(result["runtime"])
                actual = values.get("runtime", {})
                if actual.get("dispatch_id") and incoming.get("dispatch_id") != actual["dispatch_id"]:
                    raise HarnessError("runtime_binding_changed")
                for field in ("stop_requested", "stop_status"):
                    if field in actual: incoming[field] = actual[field]
                if actual and incoming.get("attempt") != actual.get("attempt"):
                    self.event(c, task, "runtime_checkpoint", {"role": "author", "binding": actual})
                result = {**result, "runtime": incoming}
            result = dict(result or {})
            if overridden and ({"validation", "validation_passed", "validation_status", "official_v3_unresolved"} & set(result)):
                # CI-VTIER-001 4th review R402: a settlement turned into PAUSED/CANCELLED by a
                # control that arrived first is no validation result (atomically, here).
                result.update(validation_passed=False, validation_status=None, wiki=None)
                result.pop("official_v3_unresolved", None)
            if ("validation" in result and "official_v3_unresolved" not in result
                    and "official_v3_unresolved" not in values and legacy_official_v3_failed(values.get("validation"))):
                # 4th review R403: a record from before the flag keeps its official V3
                # failure when its validation list is replaced.
                result["official_v3_unresolved"] = True
            values.update(result)
            if release and state not in {"INTERRUPTED", "PAUSED"}: values.pop("review_due", None)  # whatever ran, it was the answer to that
            safe(values)
            if headroom and len(encode(values).encode()) + headroom > PAYLOAD_LIMIT:
                # CI-VTIER-001 8th review R802: room a later write to this record must still have.
                raise HarnessError("unsafe_payload")
            elapsed = r["elapsed"] + (max(0, time.time() - r["started"]) if release else 0)
            c.execute("UPDATE managed_tasks SET state=?,result=?,worktree=?,lease=?,pid=?,elapsed=? WHERE id=?", (state, encode(values), worktree or r["worktree"], None if release else lease, None if release else r["pid"], elapsed, task))
            self.event(c, task, state, result)
        return self.get(task)

    def control(self, task, action, *, decision=None):
        if action not in {"pause", "cancel"}:
            raise HarnessError("invalid_control")
        with self.tx() as c:
            r = self.row(c, task)
            if r["state"] in TERMINAL:
                raise HarnessError("terminal_task")
            self._uncollected(c, r)
            self._decide(c, r, decision)
            values = json.loads(r["result"])
            if action == "pause" and not r["lease"] and open_question(values): raise HarnessError("author_question")
            review, wait = values.get("review_runtime", {}), values.get("quota_wait")
            if decision and r["lease"]:
                # LIMIT-001: the inbox shows a leased Task only when its local worker is gone, so nobody would settle this.
                from .isolation import process_alive
                if json.loads(r["body"])["execution"].get("runtime") == "orca" or process_alive(r["pid"]):
                    raise HarnessError("worker_still_alive")
                c.execute("UPDATE managed_tasks SET lease=NULL,pid=NULL WHERE id=?", (task,))
                r = self.row(c, task)
            if r["lease"] or review and not review.get("settled"):
                c.execute("UPDATE managed_tasks SET control=? WHERE id=?", (action, task))
            else:
                if isinstance(wait, dict) and wait.get("status") in {"waiting", "resuming"}:
                    values["quota_wait"] = {**wait, "status": "ended", "reason": action + "_requested"}
                c.execute("UPDATE managed_tasks SET state=?,control=?,result=? WHERE id=?",
                          ("PAUSED" if action == "pause" else "CANCELLED", action, encode(values), task))
            self.event(c, task, "control_requested", {"action": action})
        return self.observe_idle_state(task)

    @staticmethod
    def _uncollected(c, row):
        body = json.loads(row["body"])
        if body["execution"].get("group"):
            from .group import refuse_collected
            refuse_collected(c, body)

    def _decide(self, c, row, decision):
        """LIMIT-001: an inbox answer applies only to the state it was given for."""
        if decision:
            from .inbox import record
            record(self, c, row, decision)

    def ready(self, task, *, recover=False, automatic=False, decision=None):
        with self.tx() as c:
            r = self.row(c, task)
            self._decide(c, r, decision)
            if r["state"] in TERMINAL or r["state"] in {"REVIEW_REQUIRED", "WAITING_FOR_APPROVAL"}:
                raise HarnessError("task_cannot_resume")
            if automatic and (r["state"] != "RETRYING" or r["control"]):
                raise HarnessError("automatic_retry_interrupted")
            values = json.loads(r["result"])
            if open_question(values): raise HarnessError("author_question")
            wait = values.get("quota_wait")
            if not automatic and isinstance(wait, dict) and wait.get("status") in {"waiting", "resuming"}:
                # LIMIT-001: a person resumes now, so the state kept for the automatic resume no longer binds.
                values["quota_wait"] = {**wait, "status": "ended", "reason": "resumed_by_person"}
                c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (encode(values), task))
            if values.get("uncertain_dispatch"):
                # Resending could pay twice. The operator confirms the ledger with --recover-running.
                if not recover:
                    raise HarnessError("uncertain_dispatch_requires_review")
                values.pop("uncertain_dispatch")
                c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (encode(values), task))
            if r["lease"]:
                if json.loads(r["body"])["execution"].get("runtime") == "orca":
                    raise HarnessError("orca_settlement_required")
                if not recover:
                    raise HarnessError("recovery_confirmation_required")
                # Never fence a live worker; PID reuse conservatively blocks recovery.
                from .isolation import process_alive
                if process_alive(r["pid"]):
                    raise HarnessError("worker_still_alive")
                elapsed = r["elapsed"] + max(0, time.time() - r["started"])
                c.execute("UPDATE managed_tasks SET elapsed=? WHERE id=?", (elapsed, task))
                self.event(c, task, "INTERRUPTED", {"reason": "dead_worker"})
            state = "REVIEW_REQUIRED" if self._review_pending(c, r) else "READY"
            c.execute("UPDATE managed_tasks SET state=?,lease=NULL,pid=NULL,control=NULL WHERE id=?", (state, task))
            self.event(c, task, state, {"recovered": recover})
        return self.observe_idle_state(task)

    def answer_question(self, task, text, *, by, decision=None):
        """SELECT-001: store a person's answer and queue the Task again, all in one step or not at all."""
        by = person(by); text = readable_answer(text)
        from .isolation import git, snapshot
        from .runtime import execution_lock
        with execution_lock(self.root, "task", task):
            row = self.get(task); question = open_question(row["result"])
            if question is None or not row["worktree"]: raise HarnessError("no_open_question")
            tree = Path(row["worktree"])
            with execution_lock(self.root, "worktree", tree.resolve()):
                with self.tx() as c:
                    r = self.row(c, task); values = json.loads(r["result"]); execution = json.loads(r["body"])["execution"]
                    self._decide(c, r, decision)
                    if r["lease"] or r["state"] in TERMINAL or open_question(values) != question: raise HarnessError("no_open_question")
                    answered = values.get("answered_questions", [])
                    if len(answered) >= MAX_QUESTIONS: raise HarnessError("question_limit_reached")
                    if r["elapsed"] >= execution["total_timeout_seconds"]: raise HarnessError("execution_budget_exhausted")
                    try: same = (git(tree, "rev-parse", "HEAD").strip() == values.get("base_commit")
                                 and digest(snapshot(tree)) == question["files_hash"])
                    except (HarnessError, OSError): same = False
                    if not same: raise HarnessError("question_workspace_changed")
                    values.update(author_question=None, extra_attempts=values.get("extra_attempts", 0) + 1, retry_cause="answered", reason=None,
                                  answered_questions=[*answered, {"question": question["text"], "answer": text, "by": by,
                                                                  "provider": question["provider"], "at": time.time()}])
                    safe(values)
                    c.execute("UPDATE managed_tasks SET state='READY',control=NULL,result=? WHERE id=?", (encode(values), task))
                    self.event(c, task, "READY", {"reason": "question_answered"})
        return self.observe_idle_state(task)

    def configure(self, task, *, priority=None, provider=None, model=None, effort=None, assurance=None):
        from .runtime import execution_lock
        if provider is None and (model is not None or effort is not None):
            raise HarnessError("provider_required")
        orca_change = provider is not None and self.get(task)["task"]["execution"].get("runtime") == "orca"
        lock = execution_lock(self.root, "task", task) if orca_change else nullcontext()
        with lock, self.tx() as c:
            r = self.row(c, task)
            if r["lease"] or r["state"] in TERMINAL:
                raise HarnessError("task_busy_or_terminal")
            if open_question(json.loads(r["result"])): raise HarnessError("author_question")
            body = json.loads(r["body"])
            route_change = {}
            if priority is not None:
                if priority not in PRIORITIES: raise HarnessError("invalid_priority")
                body["priority"] = priority
            if provider is not None:
                if body["execution"].get("routing_selection"):
                    raise HarnessError("registered_route_requires_new_task")
                if "providers" in body["execution"]:
                    raise HarnessError("provider_chain_requires_new_task")
                choices = ORCA_PROVIDERS if orca_change else single()
                if provider not in choices: raise HarnessError("unsupported_provider")
                if orca_change:
                    review = json.loads(r["result"]).get("review_runtime")
                    if review and not review.get("settled"):
                        raise HarnessError("task_busy_or_terminal")
                    route_change = _replace_orca_settings(body["execution"], provider, model, effort)
                elif model is not None or effort is not None:
                    raise HarnessError("orca_settings_require_orca_runtime")
                body["execution"]["preferred_provider"] = provider
                values = json.loads(r["result"])
                if values.get("retry_cause") == "answered":  # a person's later choice counts, not who asked
                    values["retry_cause"] = None
                    c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (encode(values), task))
                if route_change:
                    _require_orca_model(body["execution"])
            if assurance is not None:
                from .assurance import raised
                self._uncollected(c, r)  # it can no longer be checked again by itself
                body = validate({**body, "execution": raised(body["execution"], assurance)}, self.root, saved=True)
                route_change = {"assurance": assurance}
            safe(body)
            c.execute("UPDATE managed_tasks SET body=?,hash=?,priority=? WHERE id=?", (encode(body), digest(body), PRIORITIES[body["priority"]], task))
            self.event(c, task, "configured", {"priority": body["priority"], "provider": body["execution"]["preferred_provider"], **route_change})
        return self.get(task)

    def approve(self, task, reviewer, *, decision=None):
        reviewer = person(reviewer)
        from .runtime import execution_lock
        from .assurance import direct, unverified
        from .evidence import approval_proof, direct_commit
        from .untouched import check_repository
        check_repository(self)
        with execution_lock(self.root, "task", task):
            row = self.get(task)
            if row["task"]["execution"].get("group"): raise HarnessError("group_task_approved_with_group")
            if not row["worktree"]:
                raise HarnessError("approval_requires_validated_result")
            with execution_lock(self.root, "worktree", Path(row["worktree"]).resolve()):
                extra = {"decision": decision} if decision else {}
                if direct(self.root, row):
                    self._approvable(row["state"], row["lease"], row["task"], row["result"])
                    if missing := unverified(self.root, row): raise HarnessError(missing)
                    if row["control"]: raise HarnessError("changes_since_validation")
                    extra["commit"] = direct_commit(self, row)
                    proof = digest({"direct": row["task"]["execution"]["assurance"], "task": digest(row["task"]), "commit": extra["commit"]["commit_receipt"]})
                else: proof = approval_proof(self, row, reviewer)
                return self._approve(task, reviewer, row, proof, **extra)

    @staticmethod
    def _approvable(state, lease, body, result):
        from .assurance import gap
        if state != "REVIEW_REQUIRED" or lease or result.get("validation_passed") is not True:
            raise HarnessError("approval_requires_validated_result")
        if result.get("official_v3_unresolved") is True:
            # CI-VTIER-001 5th review R504: an unresolved official V3 failure blocks approval.
            raise HarnessError("official_v3_unresolved")
        if missing := gap(body, result): raise HarnessError(missing)

    def _approve(self, task, reviewer, checked, proof, decision=None, commit=None):
        # Filesystem, candidate/test and wiki I/O have completed before BEGIN IMMEDIATE.
        with self.tx() as c:
            r = self.row(c, task); result = json.loads(r["result"])
            self._approvable(r["state"], r["lease"], json.loads(r["body"]), result)
            if digest(result) != digest(checked["result"]) or r["hash"] != checked["hash"] or r["control"]:
                raise HarnessError("changes_since_validation")
            if not commit:
                from .evidence import validate_member_records
                validate_member_records(c, result["integration_evidence"]["members"])  # incl. members' V3 (R604)
            self._decide(c, r, decision)
            result_hash = digest(result)
            if commit:
                safe(commit); result.update(commit); self.event(c, task, "auto_commit", commit)
            c.execute("UPDATE managed_tasks SET state='COMPLETED',result=? WHERE id=?", (encode(result) if commit else r["result"], task))
            self.event(c, task, "COMPLETED", {"reviewer": reviewer, "result_hash": result_hash, "proof": proof})
        return self.observe_idle_state(task)

    @staticmethod
    def _only_validating(c, task):
        """Whether the last start of this Task only repeated its checks, so that no author was stopped halfway."""
        last = c.execute("SELECT body FROM managed_events WHERE task_id=? AND kind='PLANNING' ORDER BY id DESC LIMIT 1", (task,)).fetchone()
        return bool(last) and json.loads(last["body"]).get("validation_only") is True

    def _repeatable(self, c, r):
        """A `validate` that was stopped, or whose process is gone, may start again on the files the author finished."""
        if not self._only_validating(c, r["id"]): return False
        if not r["lease"]: return r["state"] in {"INTERRUPTED", "READY"} and not r["control"] or r["state"] == "PAUSED" and r["control"] in {None, "pause"}
        from .isolation import process_alive
        return not r["control"] and json.loads(r["body"])["execution"].get("runtime") != "orca" and not process_alive(r["pid"])

    def _author_finished(self, c, r):
        """Whether the files may be checked as they are: no author is at work, was stopped halfway or is still to run.

        FAILED and BLOCKED count as finished, also after a restart that never reached the author: a person may complete those by hand.
        """
        if not r["worktree"]: return False
        idle = not r["lease"] and not r["control"] and r["state"] in {"WAITING_FOR_APPROVAL", "REVIEW_REQUIRED", "FAILED", "BLOCKED"}
        return idle or self._repeatable(c, r)

    def author_finished(self, task):
        with self.tx() as c: return self._author_finished(c, self.row(c, task))

    def validation_interrupted(self, row):
        """An interrupted `validate` can be repeated without running the author again."""
        with self.tx() as c: return bool(row["worktree"]) and self._repeatable(c, self.row(c, row["id"]))

    def queue_review(self, task, decision):
        """LIMIT-001: a person asks for the review of these files alone. A worker carries it out; no author is started."""
        with self.tx() as c:
            r = self.row(c, task)
            self._decide(c, r, decision)
            c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (encode({**json.loads(r["result"]), "review_due": uuid.uuid4().hex}), task))
        return self.get(task)

    def review_queued(self, row):
        """Whether a worker still has to carry out `queue_review`, also after one that was stopped in the middle."""
        if not row["result"].get("review_due") or row["control"] or row["state"] == "READY": return False
        return row["state"] == "REVIEW_REQUIRED" and not row["lease"] or self.validation_interrupted(row)

    def queued_reviews(self):
        with self.tx() as c: names = [r["id"] for r in c.execute("SELECT id FROM managed_tasks WHERE json_extract(result,'$.review_due') IS NOT NULL ORDER BY priority,id")]
        return [name for name in names if self.review_queued(self.get(name))]

    def _review_pending(self, c, r):
        """Whether the next step of this Task is its review, so that going on must not start its author."""
        group = json.loads(r["body"])["execution"].get("group")
        if not group: return bool(json.loads(r["result"]).get("review_due"))
        from .group import _row
        return r["id"] in _row(c, group)["result"]["recheck"]

    def review_ended(self, task, request):
        """Forget this request. One that a person made meanwhile stays."""
        with self.tx() as c:
            values = json.loads(self.row(c, task)["result"])
            if values.get("review_due") == request and values.pop("review_due", None): c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (encode(values), task))

    def _prepare_validation(self, c, r):
        if not self._author_finished(c, r): raise HarnessError("worker_busy" if r["lease"] else "validation_not_ready")
        elapsed = r["elapsed"] + (max(0, time.time() - r["started"]) if r["lease"] else 0)
        if elapsed >= json.loads(r["body"])["execution"]["total_timeout_seconds"]: raise HarnessError("execution_budget_exhausted")
        if open_question(json.loads(r["result"])): raise HarnessError("author_question")
        review = json.loads(r["result"]).get("review_runtime", {})
        if review and not review.get("settled"):
            # claim() clears control, so READY here would lose a later cancel.
            raise HarnessError("orca_settlement_required")
        if r["lease"]: self.event(c, r["id"], "INTERRUPTED", {"reason": "dead_worker"})
        c.execute("UPDATE managed_tasks SET state='READY',lease=NULL,pid=NULL,elapsed=?,control=NULL WHERE id=?", (elapsed, r["id"]))
        self.event(c, r["id"], "READY", {"reason": "operator_requested_validation"})

    def events(self, task=None):
        with self.tx() as c:
            return [dict(r, body=json.loads(r["body"])) for r in c.execute("SELECT * FROM managed_events ORDER BY id") if task is None or r["task_id"] == task]

    def export(self, task):
        report = self.get(task)
        run_id = report["result"].get("metrics_run_id")
        measurement = self.observe(task, "report", run_id) if run_id else None
        with self.tx() as c:
            failed = c.execute("SELECT 1 FROM managed_settings WHERE key=?", ("metrics_error:" + task,)).fetchone()
        if measurement is not None:
            if failed:
                measurement.update(coverage_state="partial", complete_run_tokens=None, collector_health="collector_unavailable")
            report["measurement"] = measurement
        else:
            report["measurement"] = {"coverage_state": "partial" if failed else "unavailable", "known_observed_tokens": None,
                                     "collector_health": "collector_unavailable" if failed else "not_observed"}
        directory = self.directory / "reports"; directory.mkdir(exist_ok=True)
        # Unique temporary file + replace; snapshots are derivative, DB remains authoritative.
        target = directory / (identifier(task) + ".json")
        tmp = target.with_suffix("." + uuid.uuid4().hex + ".tmp")
        tmp.write_text(encode(report), encoding="utf-8"); replace_file(tmp, target)
        lines = self.directory / "events.jsonl"
        tmp = lines.with_suffix("." + uuid.uuid4().hex + ".tmp")
        tmp.write_text("".join(encode(e) + "\n" for e in self.events()), encoding="utf-8"); replace_file(tmp, lines)
        return report

    def auto_commit_setting(self, enabled=None):
        with self.tx() as c:
            if enabled is not None:
                if type(enabled) is not bool: raise HarnessError("invalid_autocommit_setting")
                c.execute("INSERT OR REPLACE INTO managed_settings VALUES('auto_commit',?)", (encode(enabled),))
                self.event(c, "MANAGEMENT", "auto_commit_setting", {"enabled": enabled})
            row = c.execute("SELECT value FROM managed_settings WHERE key='auto_commit'").fetchone()
            return {"enabled": json.loads(row[0]) if row else False}

    def record_commit(self, task, result):
        safe(result)
        with self.tx() as c:
            r = self.row(c, task)
            if r["state"] != "COMPLETED" or r["lease"]: raise HarnessError("autocommit_requires_completed")
            previous = json.loads(r["result"]); previous.update(result)
            c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (encode(previous), task))
            self.event(c, task, "auto_commit", result)
        return self.export(task)
