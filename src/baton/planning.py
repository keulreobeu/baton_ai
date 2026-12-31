"""Explicit dependency planner. No model calls here."""
def build_plan(tasks: list[dict]) -> list[str]:
    if not isinstance(tasks, list) or any(not isinstance(t, dict) for t in tasks):
        raise ValueError("tasks")
    rank = {"high": 0, "normal": 1, "low": 2}
    by_id = {}
    priorities = {}

    for task in tasks:
        task_id = task.get("task_id")
        if not isinstance(task_id, str) or not task_id:
            raise ValueError("task_id")
        if task_id in by_id:
            raise ValueError("duplicate")
        priority = task.get("priority", "normal")
        if not isinstance(priority, str) or priority not in rank:
            raise ValueError("priority")
        deps = task.get("depends_on", [])
        if not isinstance(deps, list) or any(not isinstance(dep, str) for dep in deps):
            raise ValueError("depends_on")
        if len(deps) != len(set(deps)):
            raise ValueError("duplicate_dependency")
        by_id[task_id] = set(deps)
        priorities[task_id] = rank[priority]

    dependents = {task_id: [] for task_id in by_id}
    indegree = {}
    for task_id, deps in by_id.items():
        if task_id in deps:
            raise ValueError("self")
        if any(dep not in by_id for dep in deps):
            raise ValueError("missing")
        indegree[task_id] = len(deps)
        for dep in deps:
            dependents[dep].append(task_id)

    ready = [(priorities[t], t) for t in by_id if indegree[t] == 0]
    plan = []
    while ready:
        ready.sort()
        _, task_id = ready.pop(0)
        plan.append(task_id)
        for child in dependents[task_id]:
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append((priorities[child], child))

    if len(plan) != len(by_id):
        raise ValueError("cycle")
    return plan


# Refusal codes of managed.validate that always concern one field. A rule about a whole section
# names the section. Codes shared by unrelated fields (invalid_identifier, invalid_path, scope_escape,
# unsupported_provider, invalid_orca_model, ...) are left out on purpose.
_REQUEST_FIELDS = {
    "invalid_objective": "objective",
    "invalid_criteria": "acceptance_criteria",
    "empty_scope": "scope.allowed_paths",
    "conflicting_scope": "scope",
    "invalid_priority": "priority",
    "routing_conflicts_with_explicit_execution": "execution",
    "provider_chain_conflicts_with_execution": "execution",
    "unsafe_execution_policy": "execution",
    "routing_selection_is_read_only": "execution.routing_selection",
    "ladder_is_read_only": "execution.ladder",
    "invalid_assurance": "execution.assurance",
    "assurance_requires_local_runtime": "execution.assurance",
    "assurance_requires_providers": "execution.assurance",
    "invalid_provider_chain": "execution.providers",
    "provider_chain_requires_local_runtime": "execution.providers",
    "invalid_review_providers": "execution.review_providers",
    "review_providers_requires_providers": "execution.review_providers",
    "invalid_routing_request": "execution.routing",
    "routing_task_approval_required": "execution.routing.approved",
    "invalid_routing_approval": "execution.routing.approved",
    "routing_floating_model_alias": "execution.routing.approved",
    "routing_reviewer_provider_conflicts_with_override": "execution.routing.review_provider",
    "routing_request_conflicts_with_ladder": "execution.routing",
    "routing_ladder_requires_continue_partial": "execution.continue_partial",
    "invalid_continue_partial": "execution.continue_partial",
    "continue_partial_requires_providers": "execution.continue_partial",
    "invalid_wait_for_quota": "execution.wait_for_quota",
    "wait_for_quota_requires_providers": "execution.wait_for_quota",
    "unsupported_runtime": "execution.runtime",
    "invalid_orca_configuration": "execution.orca",
    "invalid_orca_concurrency": "execution.orca.max_active_tasks",
    "unsupported_review_provider": "execution.orca.review_provider",
    "orca_implicit_fallback_forbidden": "execution.allow_fallback",
    "invalid_objective_mode": "execution.objective_mode",
    "invalid_author_report": "execution.author_report",
    "author_report_requires_local_runtime": "execution.author_report",
    "invalid_knowledge": "execution.knowledge",
    "knowledge_requires_local_runtime": "execution.knowledge",
    "unsafe_safety_policy": "safety",
    "invalid_dependencies": "depends_on",
    "invalid_context": "context_files",
    "context_not_code": "context_files",
    "context_outside_scope": "context_files",
    "sensitive_context_path": "context_files",
    "invalid_validation": "validation",
    "validation_command_not_allowed": "validation",
    "unsafe_validation_arguments": "validation",
    "invalid_validation_coverage": "validation",
    "all_criteria_require_validation": "validation",
}


def _execution(body):
    """The execution settings as managed.validate reads them: also a list of pairs counts as a dict."""
    try:
        return dict(body.get("execution", {})) if isinstance(body, dict) else {}
    except (TypeError, ValueError):
        return {}


def _reviewer_field(code, execution):
    """The setting that named the refused reviewer: the explicit list, the routing, or only the author list."""
    if "review_providers" in execution:
        return "execution.review_providers"
    routing = execution.get("routing")
    if isinstance(routing, dict):
        for key in ("review_provider", "reviewer"):
            if key in routing:
                return "execution.routing." + key
    # An assurance level without reviewers takes them from `providers`, which then holds only the author.
    if code == "review_requires_another_provider" and "providers" in execution:
        return "execution.providers"
    return None


def request_field(code, body):
    """Dotted name of the request field that managed.validate refused with `code`, or None when
    that cannot be told. Never raises and never returns a value of the request."""
    if not isinstance(code, str):
        return None
    if code == "invalid_task" and isinstance(body, dict):
        for key in ("task_id", "objective", "acceptance_criteria", "scope"):
            if key not in body:
                return key
        if not isinstance(body["scope"], dict):
            return "scope"
        return None if "allowed_paths" in body["scope"] else "scope.allowed_paths"
    if code == "invalid_execution_limit":
        execution = _execution(body)
        for key, cap in (("max_attempts", 5), ("timeout_seconds", 7200), ("total_timeout_seconds", 14400)):
            # An absent limit gets a valid default; a bool is not an integer here.
            if key in execution and (type(execution[key]) is not int or not 1 <= execution[key] <= cap):
                return "execution." + key
        return None
    if code == "context_too_large":  # without files it is the objective, the criteria or the paths
        return "context_files" if isinstance(body, dict) and body.get("context_files") else None
    if code in ("fast_excludes_review_providers", "review_requires_another_provider"):
        return _reviewer_field(code, _execution(body))
    return _REQUEST_FIELDS.get(code)
