"""Evidence bound to immutable content, never a free-standing PASS string.

validated source -> candidate -> independent review + integration -> approval
All expensive checks happen outside SQLite transactions. State commits compare
the complete checked result and task fingerprint before accepting new evidence.
"""
from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .contracts import HarnessError, digest, encode, identifier, safe
from .isolation import check_scope, git, repository_lock, snapshot
from .runtime import execution_lock, repository_key, project_paths
from .untouched import guarded, standing


def _sha(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value):
        raise HarnessError("invalid_candidate_sha")
    return value


@dataclass(frozen=True)
class CandidateRegistration:
    stage: str
    sha: str | None = None
    proof: str | None = None
    author: str | None = None


def observe_candidate_registration(conn, task_id):
    """Read the evidence owner's registration and attribution in the caller's snapshot.

    Checkpoint means no registration or a superseded registration. Unknown
    means the existing facts cannot establish either case. A registered SHA
    still needs the same Git and source proof as every other evidence consumer.
    """
    receipt = conn.execute(
        "SELECT id, json_extract(body, '$.evidence_hash') FROM managed_events "
        "WHERE task_id=? AND kind='evidence_recorded' AND json_extract(body, '$.kind')='candidate' "
        "ORDER BY id DESC LIMIT 1", (task_id,)).fetchone()
    item = conn.execute(
        "SELECT attempt, json_extract(body, '$.execution.runtime'), "
        "json_extract(result, '$.candidate'), json_extract(result, '$.author_worker'), "
        "json_extract(result, '$.runtime.dispatch_id'), json_extract(result, '$.runtime.attempt'), "
        "json_extract(result, '$.validation_passed'), json_type(result, '$.candidate'), "
        "json_type(result, '$.review_evidence'), json_type(result, '$.integration_evidence'), "
        "(SELECT MAX(id) FROM managed_events WHERE task_id=managed_tasks.id AND kind='PLANNING') "
        "FROM managed_tasks WHERE id=?", (task_id,)).fetchone()
    (attempt, runtime, raw_candidate, author, dispatch, binding_attempt, validated,
     candidate_type, review_type, integration_type, last_claim) = item
    if runtime == "orca":
        has_binding = isinstance(dispatch, str) and bool(dispatch) and binding_attempt == attempt
        expected_author = f"orca:{dispatch}" if has_binding else None
    else:
        expected_author = f"local:{task_id}:{attempt}"
    unknown = CandidateRegistration("unknown")
    if not receipt:
        records = (candidate_type, review_type, integration_type)
        if any(value not in {None, "null"} for value in records):
            return unknown
        if (validated == 1 or author is not None) and (not expected_author or author != expected_author):
            return unknown
        return CandidateRegistration("checkpoint", author=author)
    if candidate_type != "object" or not expected_author or author != expected_author:
        return unknown
    registered_at, proof = receipt
    candidate = json.loads(raw_candidate)
    candidate_author = candidate.get("author_worker")
    if not isinstance(candidate_author, str) or not candidate_author or digest(candidate) != proof:
        return unknown
    try:
        sha = _sha(candidate.get("candidate_sha"))
    except HarnessError:
        return unknown
    if candidate_author == author:
        return CandidateRegistration("registered", sha, proof, author)
    # PLANNING may also be emitted when the same attempt validates again.
    # Use event order only after observing a different author.
    if last_claim and registered_at < last_claim:
        return CandidateRegistration("checkpoint", proof=proof, author=author)
    return unknown


def _tree(store, path, sha, *, inspect_snapshot=snapshot):
    if not isinstance(path, str): raise HarnessError("candidate_unavailable")
    tree = Path(path)
    if tree.is_symlink() or not tree.is_dir(): raise HarnessError("candidate_unavailable")
    tree = tree.resolve()
    if repository_key(tree) != repository_key(store.root): raise HarnessError("foreign_candidate_repository")
    if git(tree, "rev-parse", "HEAD").strip() != _sha(sha): raise HarnessError("candidate_head_changed")
    if inspect_snapshot(tree): raise HarnessError("candidate_not_clean")
    return tree


def source_proof(row, *, inspect_snapshot=snapshot):
    result = row["result"]
    if row["state"] != "REVIEW_REQUIRED" or row["lease"] or result.get("validation_passed") is not True:
        raise HarnessError("approval_requires_validated_result")
    if not row["worktree"]: raise HarnessError("approval_requires_validated_result")
    source = Path(row["worktree"])
    base = result.get("base_commit")
    if inspect_snapshot(source, base=base or "HEAD") != result.get("changed_files"):
        raise HarnessError("changes_since_validation")
    if git(source, "rev-parse", "HEAD").strip() != base:
        raise HarnessError("worktree_head_changed")
    check_scope(row["task"], result["changed_files"])
    if not isinstance(result.get("author_worker"), str) or not result["author_worker"]:
        raise HarnessError("author_identity_requires_revalidation")
    return {"base_sha": base, "manifest": result["changed_files"], "task_hash": digest(row["task"]),
            "validation_hash": digest(row["task"]["validation"]), "author_worker": result["author_worker"]}


def _current_candidate(store, row, *, allow_completed=False, inspect_snapshot=snapshot):
    candidate = row["result"].get("candidate")
    historical = allow_completed and row["state"] == "COMPLETED"
    if historical:
        # Completed author worktrees may have been committed or reused. Their
        # immutable candidate and accepted review, not that mutable source, are
        # the historical proof carried into an already-checked integration.
        if row["lease"] or not isinstance(candidate, dict):
            raise HarnessError("candidate_evidence_stale")
        proof = {"task_hash": digest(row["task"]), "validation_hash": digest(row["task"]["validation"])}
        check_scope(row["task"], candidate.get("manifest", {}))
    else:
        proof = source_proof(row, inspect_snapshot=inspect_snapshot)
    if not isinstance(candidate, dict): raise HarnessError("independent_review_required")
    if any(candidate.get(k) != v for k, v in proof.items()): raise HarnessError("candidate_evidence_stale")
    if candidate.get("profile_hash") != digest(project_paths(store.root)):
        raise HarnessError("evidence_validation_changed")
    if git(store.root, "rev-parse", "HEAD").strip() != candidate["base_sha"]:
        raise HarnessError("candidate_base_advanced")
    tree = _tree(store, candidate["candidate_root"], candidate["candidate_sha"], inspect_snapshot=inspect_snapshot)
    if inspect_snapshot(tree, base=candidate["base_sha"]) != candidate["manifest"]:
        raise HarnessError("candidate_manifest_changed")
    if git(tree, "rev-parse", "HEAD^{tree}").strip() != candidate["tree_sha"]:
        raise HarnessError("candidate_tree_changed")
    return candidate, tree


EVIDENCE_BYTES = 256_000  # one full run names every test, and BATON itself has more than 128 KB of test names


def _write(store, row, name, value, *, clear=False):
    safe(value, limit=EVIDENCE_BYTES)
    with store.tx() as c:
        current = store.row(c, row["id"])
        result = json.loads(current["result"])
        if (current["state"] != row["state"] or current["lease"] or current["control"]
                or current["hash"] != row["hash"] or digest(result) != digest(row["result"])):
            raise HarnessError("evidence_state_changed")
        if clear:
            result.pop("review_evidence", None); result.pop("integration_evidence", None)
        result[name] = value
        # 5th review R504: evidence recorded from a complete passing official V3 resolves
        # an earlier V3 failure in the same transaction that checked the stored result.
        from .orchestrator import official_v3_fields
        if official_v3_fields(value.get("checks") or []) == {"official_v3_unresolved": False}:
            result["official_v3_unresolved"] = False
        c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (encode(result), row["id"]))
        store.event(c, row["id"], "evidence_recorded", {"kind": name, "evidence_hash": digest(value)})
    return store.export(row["id"])


def _note_official_v3(store, row, checks):
    """CI-VTIER-001 4th review R403: an official V3 failure found by the evidence gate
    stays unresolved for later plans. True when it is unresolved (the gate then fails).
    A pass does not clear the flag here (the stored result must stay what the gate read);
    the next complete passing V3 of the Task clears it."""
    from .orchestrator import official_v3_fields
    if official_v3_fields(checks).get("official_v3_unresolved") is not True:
        return False
    with store.tx() as c:
        current = store.row(c, row["id"])
        values = json.loads(current["result"])
        # 5th review R504: earlier review/integration evidence no longer stands once an
        # official V3 of the same Task failed; approval needs new evidence.
        stale = [k for k in ("review_evidence", "integration_evidence") if values.get(k) is not None]
        if values.get("official_v3_unresolved") is not True or stale:
            values["official_v3_unresolved"] = True
            for key in stale:
                values.pop(key)
            c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (encode(values), row["id"]))
            store.event(c, row["id"], "official_v3_recorded", {"official_v3_unresolved": True, "invalidated": stale})
    return True


def _checks(store, row, tree, note_row=None):
    """note_row: the Task whose evidence the result decides (6th review R605: an integration
    tree's failure belongs to the integration Task, not to a member, so a COMPLETED member's
    evidence is never removed by another Task's run)."""
    from .orchestrator import Orchestrator
    checks = Orchestrator(store).validate(row["task"], tree, lambda: None)
    if _note_official_v3(store, note_row or row, checks):
        raise HarnessError("evidence_validation_failed")
    configured = row["task"]["validation"]
    if len(checks) != len(configured) or any(x.get("exit_code") != 0 for x in checks):
        raise HarnessError("evidence_validation_failed")
    covered = set()
    for check in checks:
        if check.get("test_count", 0) > 0 and not check.get("skipped", 0) and not check.get("expected_failures", 0):
            covered.update(check["acs"])
    if covered != set(row["task"]["acceptance_criteria"]):
        raise HarnessError("evidence_requires_nonzero_tests_for_all_criteria")
    return checks


def _review_proof(store, row, candidate, *, inspect_snapshot=snapshot):
    item = row["result"].get("review_evidence")
    if not isinstance(item, dict) or item.get("candidate_hash") != digest(candidate):
        raise HarnessError("independent_review_required")
    if item.get("validation_hash") != candidate["validation_hash"]:
        raise HarnessError("evidence_validation_changed")
    reviewer = item.get("reviewer_worker")
    if not reviewer or reviewer == candidate["author_worker"]:
        raise HarnessError("author_cannot_review_own_work")
    if row["task"]["execution"].get("runtime") == "orca":
        binding = row["result"].get("review_runtime", {})
        if (item.get("identity_authority") != "orca_dispatch_readback"
                or not binding.get("settled") or binding.get("state") != "succeeded"
                or reviewer != "orca:" + str(binding.get("dispatch_id"))
                or binding.get("verdict") != "PASS" or binding.get("report", {}).get("findings") != []
                or binding.get("base_sha") != candidate["candidate_sha"]):
            raise HarnessError("review_dispatch_proof_required")
        if row["state"] != "COMPLETED":
            from .runtime import workspace_path
            _tree(store, str(workspace_path(binding["workspace_id"])), candidate["candidate_sha"],
                  inspect_snapshot=inspect_snapshot)
    elif item.get("identity_authority") != "operator_attested":
        raise HarnessError("local_reviewer_attestation_required")
    return item


def _member_ids(task_id, requested):
    names = [task_id] if requested is None else requested
    if (not isinstance(names, list) or not names or len(names) > 20
            or any(not isinstance(name, str) for name in names)
            or len(set(names)) != len(names) or task_id not in names):
        raise HarnessError("invalid_integration_members")
    return sorted(identifier(name) for name in names)


def _member_proofs(store, names, task_id):
    rows, bindings = [], {}
    base = None
    for name in names:
        row = store.get(name)
        if row["result"].get("official_v3_unresolved") is True:
            # 6th review R604: a member with an unresolved official V3 failure (also one
            # recorded before evidence was invalidated on failure) cannot be integrated.
            raise HarnessError("integration_member_official_v3_unresolved")
        candidate, _ = _current_candidate(store, row, allow_completed=name != task_id)
        review = _review_proof(store, row, candidate)
        if base is not None and candidate["base_sha"] != base:
            raise HarnessError("integration_members_base_mismatch")
        base = candidate["base_sha"]
        bindings[name] = {"candidate_hash": digest(candidate), "review_hash": digest(review),
                          "task_hash": digest(row["task"]), "candidate_sha": candidate["candidate_sha"],
                          "base_sha": base}
        rows.append(row)
    return rows, bindings


def validate_member_records(connection, members):
    """Recheck bound rows in the caller's short completion transaction, no I/O."""
    if not isinstance(members, dict) or not members:
        raise HarnessError("integration_members_required")
    for task_id, proof in members.items():
        current = connection.execute("SELECT body,state,lease,result FROM managed_tasks WHERE id=?", (task_id,)).fetchone()
        if current is None:
            raise HarnessError("integration_member_evidence_changed")
        result = json.loads(current["result"])
        if result.get("official_v3_unresolved") is True:
            raise HarnessError("integration_member_official_v3_unresolved")  # 6th review R604
        if (current["state"] not in {"REVIEW_REQUIRED", "COMPLETED"} or current["lease"]
                or digest(json.loads(current["body"])) != proof.get("task_hash")
                or digest(result.get("candidate")) != proof.get("candidate_hash")
                or digest(result.get("review_evidence")) != proof.get("review_hash")):
            raise HarnessError("integration_member_evidence_changed")


def _union_tree(store, bindings, *, scratch=None):
    """Structural three-tree union in a private index; never run merge drivers."""
    base = next(iter(bindings.values()))["base_sha"]
    environment = dict(os.environ)
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        environment.pop(name, None)
    with tempfile.TemporaryDirectory(prefix="integration-index-", dir=scratch or store.directory) as temporary:
        environment["GIT_INDEX_FILE"] = str(Path(temporary) / "index")

        def index_git(*arguments):
            try:
                result = subprocess.run(["git", "-C", str(store.root), *arguments], env=environment,
                                        capture_output=True, timeout=60)
            except (OSError, subprocess.TimeoutExpired):
                raise HarnessError("integration_index_unavailable") from None
            if result.returncode:
                raise HarnessError("integration_conflict_requires_owner_resolution")
            return result.stdout.decode("utf-8", errors="replace").strip()

        with ExitStack() as stack:
            if scratch is None:
                stack.enter_context(repository_lock(store.root, wait_seconds=10))
            else:
                # A private bare repository reads original objects as alternates.
                # Its refs, temporary index, generated trees and locks are private.
                objects = git(store.root, "rev-parse", "--path-format=absolute", "--git-path", "objects").strip()
                object_format = git(store.root, "rev-parse", "--show-object-format").strip()
                private = str(Path(temporary) / "objects.git")
                index_git("init", "--bare", "--template=", "--object-format=" + object_format, private)
                environment["GIT_DIR"] = private
                environment["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = json.dumps(objects, ensure_ascii=False)
            accumulated = base
            index_git("read-tree", base)
            for proof in bindings.values():
                # -i makes this independent of the controller's working files;
                # only the private index participates, and -u is never used.
                # --aggressive resolves one-sided deletions; same-path edits stay unmerged.
                index_git("read-tree", "-m", "-i", "--aggressive", base, accumulated, proof["candidate_sha"])
                if index_git("ls-files", "--unmerged", "-z"):
                    raise HarnessError("integration_conflict_requires_owner_resolution")
                accumulated = index_git("write-tree")
            return accumulated


def _integration_locks(store, row, names):
    stack = ExitStack()
    try:
        for name in names:
            if name != row["id"]:
                stack.enter_context(execution_lock(store.root, "task", name))
        source = Path(row["worktree"]).resolve()
        paths = set()
        for name in names:
            if name == row["id"]:
                continue
            member = store.get(name)
            if member["state"] != "COMPLETED":
                if not member["worktree"]:
                    raise HarnessError("evidence_requires_worktree")
                paths.add(Path(member["worktree"]).resolve())
        for path in sorted(paths, key=str):
            if path != source:
                stack.enter_context(execution_lock(store.root, "worktree", path))
        return stack
    except BaseException:
        stack.close()
        raise


def _record_integration(store, row, request, value):
    names = _member_ids(row["id"], request.get("members"))
    with _integration_locks(store, row, names):
        rows, bindings = _member_proofs(store, names, row["id"])
        integration_sha = _sha(request.get("integration_sha"))
        tree = _tree(store, request.get("integration_root"), integration_sha)
        source_paths = {Path(member["worktree"]).resolve() for member in rows if member["worktree"]
                        and (member["id"] == row["id"] or member["state"] != "COMPLETED")}
        with ExitStack() as locks:
            if tree not in source_paths:
                locks.enter_context(execution_lock(store.root, "worktree", tree))
            parents = {proof["candidate_sha"] for proof in bindings.values()} | {value["base_sha"]}
            for parent in parents:
                if git(tree, "merge-base", parent, integration_sha).strip() != parent:
                    raise HarnessError("integration_does_not_include_candidate_and_base")
            expected_tree = _union_tree(store, bindings)
            if git(tree, "rev-parse", "HEAD^{tree}").strip() != expected_tree:
                raise HarnessError("integration_tree_requires_review")
            checks, files = {}, standing(tree)
            for member in rows:
                with guarded(store, tree): checks[member["id"]] = _checks(store, member, tree, note_row=row)
                _tree(store, str(tree), integration_sha)
                if standing(tree) != files: raise HarnessError("candidate_not_clean")
            _, current = _member_proofs(store, names, row["id"])
            if bindings != current:
                raise HarnessError("integration_member_evidence_changed")
            value.update(integration_sha=integration_sha, integration_root=str(tree),
                         integration_tree=expected_tree, members=bindings,
                         checks=checks[row["id"]], member_checks=checks)
            return _write(store, row, "integration_evidence", value)


def record(store, task_id, request):
    safe(request)
    if not isinstance(request, dict): raise HarnessError("invalid_evidence")
    with execution_lock(store.root, "task", task_id):
        row = store.get(task_id)
        if not row["worktree"]: raise HarnessError("evidence_requires_worktree")
        with execution_lock(store.root, "worktree", Path(row["worktree"]).resolve()):
            kind = request.get("kind")
            if kind == "candidate":
                proof = source_proof(row)
                candidate_sha = _sha(request.get("candidate_sha"))
                tree = _tree(store, request.get("candidate_root"), candidate_sha)
                if snapshot(tree, base=proof["base_sha"]) != proof["manifest"]:
                    raise HarnessError("candidate_manifest_mismatch")
                if git(store.root, "rev-parse", "HEAD").strip() != proof["base_sha"]:
                    raise HarnessError("candidate_base_advanced")
                value = {**proof, "candidate_sha": candidate_sha, "candidate_root": str(tree),
                         "tree_sha": git(tree, "rev-parse", "HEAD^{tree}").strip(),
                         "profile_hash": digest(project_paths(store.root))}
                return _write(store, row, "candidate", value, clear=True)
            candidate, tree = _current_candidate(store, row)
            if kind not in {"review", "integration"}: raise HarnessError("invalid_evidence_kind")
            if request.get("candidate_sha") != candidate["candidate_sha"] or request.get("base_sha") != candidate["base_sha"]:
                raise HarnessError("evidence_candidate_mismatch")
            value = {"candidate_hash": digest(candidate), "candidate_sha": candidate["candidate_sha"],
                     "base_sha": candidate["base_sha"], "validation_hash": candidate["validation_hash"]}
            if kind == "review":
                worker = request.get("reviewer_worker")
                if not isinstance(worker, str) or not worker.strip() or len(worker) > 200:
                    raise HarnessError("invalid_reviewer_identity")
                if worker == candidate["author_worker"]: raise HarnessError("author_cannot_review_own_work")
                if request.get("verdict") != "PASS" or request.get("findings") != []:
                    raise HarnessError("independent_review_not_passed")
                if row["task"]["execution"].get("runtime") == "orca":
                    binding = row["result"].get("review_runtime", {})
                    if (not binding.get("settled") or binding.get("state") != "succeeded"
                            or worker != "orca:" + str(binding.get("dispatch_id"))
                            or binding.get("verdict") != "PASS" or binding.get("report", {}).get("findings") != []
                            or binding.get("base_sha") != candidate["candidate_sha"]):
                        raise HarnessError("review_dispatch_proof_required")
                    from .runtime import workspace_path
                    review_tree = workspace_path(binding["workspace_id"])
                    _tree(store, str(review_tree), candidate["candidate_sha"])
                    value["identity_authority"] = "orca_dispatch_readback"
                else:
                    # Explicit local-operator attestation, not cryptographic authentication.
                    # The candidate tests below are executed independently by the controller.
                    if request.get("identity_authority") != "operator_attested":
                        raise HarnessError("local_reviewer_attestation_required")
                    value["identity_authority"] = "operator_attested"
                external = row["task"]["execution"].get("runtime") == "orca"
                value.update(reviewer_worker=worker,
                             reviewer_model=binding.get("model") if external else request.get("reviewer_model"),
                             author_model=row["result"].get("runtime", {}).get("model") if external else request.get("author_model"))
                a, r = value["author_model"], value["reviewer_model"]
                value["model_diversity"] = "unknown" if not a or not r else "different" if a != r else "same"
            else:
                return _record_integration(store, row, request, value)
            before, files = git(tree, "rev-parse", "HEAD").strip(), standing(tree)
            with guarded(store, tree): value["checks"] = _checks(store, row, tree)
            _tree(store, str(tree), before)
            if standing(tree) != files: raise HarnessError("candidate_not_clean")
            current = store.get(task_id)
            _current_candidate(store, current)
            if digest(current["result"]) != digest(row["result"]): raise HarnessError("evidence_state_changed")
            return _write(store, row, "review_evidence" if kind == "review" else "integration_evidence", value)


def completion_evidence_proof(candidate, review, integration):
    return digest({"candidate": candidate, "review": review, "integration": integration})


def approval_proof(store, row, approver):
    candidate, _ = _current_candidate(store, row)
    # Approver IDs cannot hold ":", so compare against the bare worker ID as well.
    if approver in {candidate["author_worker"], candidate["author_worker"].split(":", 1)[-1]}:
        raise HarnessError("author_cannot_approve_own_work")
    _review_proof(store, row, candidate)
    integration = row["result"].get("integration_evidence")
    if not isinstance(integration, dict) or integration.get("candidate_hash") != digest(candidate):
        raise HarnessError("integration_evidence_required")
    if integration.get("validation_hash") != candidate["validation_hash"]:
        raise HarnessError("evidence_validation_changed")
    bindings = integration.get("members")
    if not isinstance(bindings, dict):
        raise HarnessError("integration_members_required")
    names = _member_ids(row["id"], list(bindings))
    with _integration_locks(store, row, names):
        _, current = _member_proofs(store, names, row["id"])
        if bindings != current:
            raise HarnessError("integration_member_evidence_changed")
        tree = _tree(store, integration["integration_root"], integration["integration_sha"])
        if git(tree, "rev-parse", "HEAD^{tree}").strip() != integration.get("integration_tree"):
            raise HarnessError("integration_tree_requires_review")
    _documented(store, row)
    return completion_evidence_proof(candidate, row["result"]["review_evidence"], integration)


def direct_commit(store, row):
    """POLICY-001 AC-09: commit exactly the validated files, before the Task may complete.

    Refused files leave the Task as it was. Repeated after an interruption it finds its own commit.
    """
    from .autocommit import commit_verified
    from .untouched import check_repository
    check_repository(store); _documented(store, row)
    try: done = commit_verified(Path(row["worktree"]), row["id"], row["task"], row["result"], scratch=store.directory / "commits", direct=True)
    except OSError: raise HarnessError("autocommit_git_failed") from None
    return {"direct_approval": True, "commit_status": "committed" if done["commit_sha"] else "no_changes", "commit_error": None, **done}


def _documented(store, row):
    documentation = row["result"].get("wiki")
    if documentation and documentation.get("blocking"):
        from .wiki import Wiki
        from .wiki_cli import assess
        # Without an event the wiki folder itself was refused: the question is asked again now.
        decision = Wiki(store.root).decision(documentation["event_id"]) if documentation.get("event_id") else assess(store, row["id"], row["result"])
        if decision.get("blocking"):
            raise HarnessError("wiki_review_required_before_completion")
