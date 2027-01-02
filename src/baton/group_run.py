"""PARALLEL-001: put the finished Tasks of a group together on its own branch, and check the whole.

A worker does this itself, one step at a time. Nothing reaches the person's branch, files or index, and
nothing is merged or pushed. The branch moves only from the commit that was checked to the next one.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile

from . import group as groups, ladder as steps
from .auto_review import MAX_DIFF_BYTES, _remove, disposable, manifest_hash
from .autocommit import _command, _receipt, eligible_paths, scan_content, staged_as_validated
from .contracts import HarnessError, canonical_path, digest, encode, overlaps, safe
from .isolation import WORKTREE_SECONDS, check_scope, git, git_names, repository_lock, snapshot
from .runtime import execution_lock
from .untouched import check_repository, guarded, standing

BUSY = {"worker_busy", "git_unavailable", "storage_unavailable"}  # over by itself; the next round tries again


# -- trees without touching anybody's index ---------------------------------------

def _feed(root, args, data, env):
    try: done = subprocess.run(["git", "-C", str(root), *args], input=data, capture_output=True, timeout=60, env=env)
    except (OSError, subprocess.SubprocessError): raise HarnessError("git_unavailable") from None
    if done.returncode: raise HarnessError("group_merge_conflict")


def _names(root, one, two):
    return [name for name in git(root, "diff-tree", "-r", "-z", "--no-renames", "--name-only", one, two).split("\0") if name]


def combined_tree(store, tree, base, files, onto):
    """The tree of `onto` with exactly the changes `files` of the workspace, whose start was `base`."""
    scratch = store.directory / "commits"; scratch.mkdir(parents=True, exist_ok=True)
    keys = eligible_paths(files); spelled = git_names(tree, base) if files else {}
    names = [spelled.get(key, key) for key in keys]
    for name in names:
        target = tree / name
        if not target.resolve().is_relative_to(tree) or target.is_symlink(): raise HarnessError("unsafe_commit_path")
        if target.is_file(): scan_content(target.read_bytes(), name)
    if base != onto and any(overlaps(canonical_path(tree, name), key) for name in _names(tree, base, onto) for key in keys):
        raise HarnessError("group_merge_conflict")  # the plan rules it out, so it is an error and nobody resolves it
    with tempfile.TemporaryDirectory(prefix="group-", dir=scratch) as folder:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "one"))
        _command(tree, ["read-tree", base], env)
        if names:
            paths = Path(folder) / "paths"; paths.write_bytes(b"\0".join(name.encode("utf-8") for name in names) + b"\0")
            _command(tree, ["add", "--force", "--pathspec-from-file=" + str(paths), "--pathspec-file-nul"], {**env, "GIT_LITERAL_PATHSPECS": "1"})
        staged_as_validated(tree, files, env)
        own = _command(tree, ["write-tree"], env)
        if {canonical_path(tree, name) for name in _names(tree, base, own)} != set(keys): raise HarnessError("autocommit_manifest_mismatch")
        if base == onto: return own
        lines = []
        raw = git(tree, "diff-tree", "-r", "-z", "--no-renames", base, own).split("\0")
        for head, name in zip(raw[::2], raw[1::2]):
            mode, sha = head.split()[1], head.split()[3]
            lines.append((mode != "000000", f"{'0' if mode == '000000' else mode} {sha}\t{name}\0"))
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "two"))
        _command(tree, ["read-tree", onto], env)
        _feed(tree, ["update-index", "-z", "--index-info"], "".join(line for _, line in sorted(lines)).encode("utf-8"), env)  # deletions first
        return _command(tree, ["write-tree"], env)


def lay(folder, tree):
    """Put the files of `tree` into the clean worktree as changes that nobody committed."""
    git(folder, "read-tree", "-m", "-u", "HEAD", tree)
    git(folder, "reset", "--quiet")


# -- the steps ----------------------------------------------------------------

def _free_branch(root, name):
    """Refuse to move a branch that is open in some folder: its files would look changed there."""
    ref = "branch refs/heads/" + groups.branch(name)
    if any(line.lower() == ref.lower() for line in git(root, "worktree", "list", "--porcelain").splitlines()): raise HarnessError("group_branch_checked_out")


def _trouble(store, name, reason):
    if groups.get(store, name)["result"]["trouble"] != reason:
        with groups.edit(store, name) as (_, row): row["result"]["trouble"] = reason


def recover(store, name):
    """Finish or undo the move that a stopped worker had begun."""
    with groups.edit(store, name) as (c, row):
        moving = row["result"]["moving"]
        if not moving: return
        tip = groups.branch_sha(store.root, name)
        if tip == moving["commit"]: _moved(store, c, row, moving)
        elif tip == moving["onto"]: row["result"]["moving"] = None
        else: row["result"]["trouble"] = "group_branch_moved"


def _moved(store, c, row, moving):
    row["result"]["collected"].append({key: moving[key] for key in ("task", "commit", "onto", "files")})
    row["result"].update(moving=None, final=None, too_large=moving["too_large"])
    row["result"]["accepted"].pop(moving["task"], None)
    store.event(c, moving["task"], "collected", {"group": row["id"], "commit": moving["commit"], "onto": moving["onto"]})


def _stop(store, name, task, reason, checks=()):
    with groups.edit(store, name) as (c, row):
        if task in groups.collected(row): return
        row["result"]["stops"][task] = {"reason": reason, "checks": _brief(checks)}
        row["result"]["trouble"] = None  # it came past the branch
        store.event(c, task, "collect_stopped", {"reason": reason})


def _brief(checks): return [{key: check.get(key) for key in ("argv", "exit_code", "test_count", "failed_tests", "write_limit") if key in check or key != "write_limit"} for check in checks][:20]


def _checks(row, rows, task):
    """The checks of this Task and of every Task that is already on the branch, each once."""
    done, seen, found = groups.collected(row), set(), []
    for member in [task, *(r for r in rows if r["id"] in done)]:
        for check in member["task"]["validation"]:
            if (key := encode(check["argv"])) not in seen: seen.add(key); found.append(check)
    return found


def _too_large(root, base, tree):
    size = len(git(root, "-c", "core.quotePath=false", "diff", "--text", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "-U10", base, tree).encode("utf-8"))
    return "review_material_too_large" if size > MAX_DIFF_BYTES else None


def collect(runner, name, task, stop):
    """Try to move the group's branch over one finished Task. True when something was settled."""
    store = runner.store
    with execution_lock(store.root, "task", task):
        with store.tx() as c: row = groups._row(c, name); rows = groups.members(c, row)
        member = next(r for r in rows if r["id"] == task)
        if member["state"] != "REVIEW_REQUIRED" or member["lease"] or groups.held(member, row): return False
        tree, result = Path(member["worktree"]).resolve(), member["result"]
        base, files = result["base_commit"], result["changed_files"]
        with execution_lock(store.root, "worktree", tree):
            onto = groups.branch_sha(store.root, name)
            if onto is None or onto != (row["result"]["collected"][-1]["commit"] or row["result"]["collected"][-1]["onto"] if row["result"]["collected"] else row["result"]["base"]):
                raise HarnessError("group_branch_moved")
            _free_branch(store.root, name)
            for who in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
                try: git(store.root, "var", who)
                except HarnessError: raise HarnessError("git_identity_missing") from None
            from .evidence import _documented
            _documented(store, member); check_repository(store)
            if git(tree, "rev-parse", "HEAD").strip() != base: raise HarnessError("worktree_head_changed")
            if snapshot(tree, base=base) != files: raise HarnessError("changes_since_validation")
            check_scope(member["task"], files)
            after = combined_tree(store, tree, base, files, onto)
            body = {**member["task"], "validation": _checks(row, rows, member)}
            checks, changed = _run_checks(runner, "group:" + name, body, onto, after, stop)
            if (halted := stop()): return False
            if any(check.get("stop_reason") for check in checks) or changed or not checks:
                _stop(store, name, task, changed or "group_checks_stopped", checks); return True
            if any(check["exit_code"] != 0 for check in checks):
                failure, unclear = steps.verdict(checks)
                if unclear: _stop(store, name, task, unclear, checks)
                elif row["result"]["fixes"].get(task) or not groups.budget_left(member): _stop(store, name, task, "group_checks_failed", checks)
                else: _send_back(store, name, member, onto, after, checks, failure)
                return True
            commit = None
            if files:
                commit = _command(store.root, ["-c", "commit.gpgsign=false", "commit-tree", after, "-p", onto, "-m", "harness: " + task,
                                               "-m", "Harness-Group: " + name + "\nHarness-Receipt: " + _receipt(task, base, files)])
            if snapshot(tree, base=base) != files: raise HarnessError("changes_since_validation")  # also edits made during the checks
            _move(store, name, member, {"task": task, "commit": commit, "onto": onto, "files": sorted(git_names(tree, base).values()) if files else [],
                                        "too_large": _too_large(store.root, row["result"]["base"], after)})
    return True


def _run_checks(runner, key, body, commit, tree, stop):
    """(results, why the folder can no longer be trusted) of the checks in a new folder that holds only `tree`."""
    with disposable(runner.store, key, commit) as folder:
        lay(folder, tree); before = snapshot(folder), standing(folder)
        with guarded(runner.store, folder): checks = runner.validate(body, folder, stop)
        changed = (snapshot(folder), standing(folder)) != before or git(folder, "rev-parse", "HEAD").strip() != commit
    return checks, "checks_changed_files" if changed else None


def _unchanged(c, name, member):
    """The group and the Task as they are now, or None when either was changed, paused or cancelled meanwhile."""
    row = groups._row(c, name); current = groups._member(c, member["id"])
    if (row["status"] != groups.RUNNING or row["control"] or current["lease"] or current["control"] or current["state"] != "REVIEW_REQUIRED"
            or member["id"] in groups.collected(row) or current["hash"] != member["hash"] or digest(current["result"]) != digest(member["result"])): return None
    return row


def _move(store, name, member, moving):
    """Note the move, then make it and store it in one step. Between the two only a crash can come, and `recover` reads the note."""
    with store.tx() as c:
        row = _unchanged(c, name, member)
        if row is None: return
        if not moving["commit"]:  # nothing changed, so there is nothing to commit
            _moved(store, c, row, moving); groups._save(c, row); return
        row["result"]["moving"] = moving; groups._save(c, row)
    with store.tx() as c:
        row = _unchanged(c, name, member)
        if row is None:  # paused or cancelled just now
            row = groups._row(c, name); row["result"]["moving"] = None; groups._save(c, row); return
        _free_branch(store.root, name)
        try: git(store.root, "update-ref", "refs/heads/" + groups.branch(name), moving["commit"], moving["onto"])
        except HarnessError: raise HarnessError("group_branch_moved") from None
        _moved(store, c, row, moving); groups._save(c, row)


def _folders(store, task):
    """The usual folder of a Task and the one for its fix. No Task can be called like the second one."""
    first = store.directory / "worktrees" / task
    return first, first.with_name(first.name + "~fix")


def _new_folder(store, member, commit):
    """An unused folder for the Task beside its present one."""
    target = next(path for path in _folders(store, member["id"]) if path != Path(member["worktree"]))
    with repository_lock(store.root, wait_seconds=WORKTREE_SECONDS):
        if target.exists(): _remove(store, target)
        if target.exists(): raise HarnessError("worktree_unavailable")
        git(store.root, "worktree", "add", "--detach", str(target), commit)
    return target


def _send_back(store, name, member, onto, tree, checks, failure):
    """The change passes alone but not with the others: its AI gets it once more, on top of the newest branch."""
    target = _new_folder(store, member, onto)
    lay(target, tree)
    files = snapshot(target)
    check_scope(member["task"], files)
    checks = sorted(checks, key=lambda check: check["exit_code"] == 0)  # the author sees only the beginning
    with store.tx() as c:
        row = _unchanged(c, name, member)
        if row is not None:
            values = {**member["result"], "base_commit": onto, "changed_files": files, "validation": checks, "validation_passed": False, "validation_status": None,
                      "ladder_due": failure, "retry_cause": "validation_failed", "reason": "group_checks_failed", "session_id": None, "clean_check": None}
            review = values.get("auto_review")
            if isinstance(review, dict): values["auto_review"] = {**review, "status": "stale"}
            safe(values)
            c.execute("UPDATE managed_tasks SET state='READY',worktree=?,result=? WHERE id=?", (str(target), encode(values), member["id"]))
            store.event(c, member["id"], "READY", {"reason": "group_checks_failed", "onto": onto})
            row["result"]["fixes"][member["id"]] = 1; row["result"]["accepted"].pop(member["id"], None)
            groups._save(c, row)
    with repository_lock(store.root, wait_seconds=WORKTREE_SECONDS): _remove(store, target if row is None else Path(member["worktree"]))


def restart(store, task, decision):
    """Drop the change of one Task. Its next run begins on the newest branch; tries, time and climbs stay counted."""
    with execution_lock(store.root, "task", task):
        member = store.get(task); folder = Path(member["worktree"]) if member["worktree"] else None
        with execution_lock(store.root, "worktree", (folder or store.directory / "worktrees" / task).resolve()):
            # The repository first and the records second, as everywhere: nobody waits for the records while Git works elsewhere.
            with repository_lock(store.root, wait_seconds=WORKTREE_SECONDS), store.tx() as c:
                r = store.row(c, task); body = member["task"]
                row = groups._row(c, body["execution"]["group"])
                if row["status"] != groups.RUNNING or row["control"] or task in groups.collected(row): raise HarnessError("group_not_running")
                groups.refuse_collected(c, body)
                if r["lease"] or not groups.budget_left(member): raise HarnessError("answer_not_available")
                store._decide(c, r, decision)
                kept = {key: value for key, value in member["result"].items() if key in {"ladder_index", "climbs", "ladder_history", "last_failure", "extra_attempts", "answered_questions",
                                                                                         "provider_attempts", "provider_index", "metrics_run_id", "memory_notes"}}
                c.execute("UPDATE managed_tasks SET state='READY',worktree=NULL,control=NULL,result=? WHERE id=?", (encode(kept), task))
                store.event(c, task, "READY", {"reason": "restarted", "worktree": str(folder) if folder else None})
                for key in ("stops", "accepted", "fixes"): row["result"][key].pop(task, None)
                groups._save(c, row)
                for old in _folders(store, task):  # inside: a folder in use refuses the whole restart
                    if old.exists() or old == folder: _remove(store, old)  # also one that was deleted by hand, which Git still knows
                    if old.exists(): raise HarnessError("worktree_unavailable")
    return store.get(task)


# -- the whole ------------------------------------------------------------------

def finish(runner, name, stop):
    """The final checks and the one review of everything, for the commit the branch points to."""
    store = runner.store
    with store.tx() as c: row = groups._row(c, name); rows = [groups._member(c, task) for task in groups.collected(row)]
    body, base, tip = row["body"], row["result"]["base"], groups.branch_sha(store.root, name)
    last = row["result"]["collected"][-1]
    if tip != (last["commit"] or last["onto"]): raise HarnessError("group_branch_moved")
    task = groups.whole_task(body)
    final = {"sha": tip, "status": "passed", "reason": None, "review": None}
    with disposable(store, "group:" + name, base) as folder:
        lay(folder, tip); manifest = snapshot(folder); before = standing(folder)
        with guarded(store, folder): checks = runner.validate(task, folder, stop)
        if stop(): return False
        final["checks"] = _brief(checks)
        failure, unclear = steps.verdict(checks)
        if snapshot(folder) != manifest or standing(folder) != before or git(folder, "rev-parse", "HEAD").strip() != base: final.update(status="stopped", reason="checks_changed_files")
        elif not checks or any(check.get("stop_reason") for check in checks): final.update(status="stopped", reason="group_checks_stopped")
        elif any(check["exit_code"] != 0 for check in checks):
            final.update(status="failed" if failure else "stopped", reason="group_checks_failed" if failure else unclear,
                         output="\n".join(check["output"] for check in checks if check["exit_code"] != 0)[-4000:])
        elif body["assurance"] != "fast":
            final["review"] = _whole_review(runner, name, task, rows, folder, base, manifest, checks, stop)
            if stop(): return False
    safe(final)
    with groups.edit(store, name) as (c, now):
        if now["status"] != groups.RUNNING or now["control"] or now["result"]["collected"] != row["result"]["collected"]: return False
        now["result"]["final"] = final
        groups._event(store, c, name, "CHECKED", {"commit": tip, "status": groups.outcome(final), "review": final["review"] and final["review"]["status"]})
    return True


def _whole_review(runner, name, task, rows, folder, base, manifest, checks, stop):
    from .auto_review import MAX_FIX_ROUNDS
    authors = sorted({author for r in rows for author in r["result"].get("author_providers") or []})
    entries = groups.whole_reviewers([r["task"] for r in rows], authors)
    seconds = task["execution"]["total_timeout_seconds"]
    # Nobody fixes these findings by themselves, so the round counts as the last one.
    record = runner.review_round("group:" + name + ":review", task, entries, folder, base, manifest, checks, authors, {"fixes": MAX_FIX_ROUNDS}, stop, None,
                                 lambda: seconds, lambda record: None, lambda: groups.spend(runner.store, name, whole=True))
    return {key: record[key] if (key, record[key]) != ("reason", "fix_limit_reached") else None for key in ("status", "reason", "reviewer_provider", "reviewer_model", "findings")}


# -- the worker's part -------------------------------------------------------------

def _next(store, name):
    """What to do for a running group: (kind, Task) or None."""
    with store.tx() as c: row = groups._row(c, name); rows = groups.members(c, row)
    if row["control"]: return None
    if row["status"] == groups.SPLITTING: return None if groups.out_of_runs(row) else ("split", None)
    if row["status"] != groups.RUNNING: return None
    paused = {r["id"] for r in rows if r["control"]}
    if again := [task for task in row["result"]["recheck"] if task not in paused]: return "verify", again[0]
    done = groups.collected(row)
    for r in rows:
        if r["id"] not in done and r["state"] == "REVIEW_REQUIRED" and not r["lease"] and not r["control"] and not groups.held(r, row): return "collect", r["id"]
    live = groups._live(row, rows)
    if live and all(r["id"] in done for r in live) and row["result"]["final"] is None and not (row["result"]["too_large"] and row["body"]["assurance"] == "strict"): return "finish", None
    return None


def _left_over(store, name):
    with store.tx() as c: return bool(groups.dead(c, groups._row(c, name)))


def _verify(runner, name, task, stop):
    """Repeat the checks and the review of a Task whose review had met the limit of runs. Its author is not asked."""
    try: runner.verify(task)
    except HarnessError as exc:
        if str(exc) in BUSY: raise
    if stop() or runner.store.get(task)["state"] == "PAUSED": return False  # it goes on from here later
    with groups.edit(runner.store, name) as (_, row):
        if task in row["result"]["recheck"]: row["result"]["recheck"].remove(task)
    return True


def _reviews(runner, halt):
    """The reviews that a person asked for alone, of Tasks outside a group. True when one was settled."""
    store, settled = runner.store, False
    for task in store.queued_reviews():
        if halt(): break
        row = store.get(task)
        if not store.review_queued(row): continue  # paused or cancelled since
        try:
            check_repository(store)
            runner.verify(task, stage="checkpoint", review=True)
        except Exception as exc:  # one Task must not end the worker for all others
            if isinstance(exc, HarnessError) and (str(exc) in BUSY or str(exc).startswith("git_settings_")): continue  # it stays queued
        if halt(): break  # it goes on from here later
        if store.get(task)["state"] == "PAUSED": continue  # also this, once a person resumes it
        store.review_ended(task, row["result"]["review_due"]); settled = True
    return settled


def due(store):
    return bool(store.queued_reviews()) or any(_next(store, name) or groups.get(store, name)["result"]["moving"] or _left_over(store, name) for name in groups.names(store, active=True))


def advance(runner, halt=lambda: None):
    """One step for each group that has something to do. True when anything was settled."""
    store, settled = runner.store, _reviews(runner, halt)
    for name in groups.names(store, active=True):
        def stop():
            if (reason := halt()): return reason
            row = groups.get(store, name)
            return "cancel" if row["status"] in groups.ENDED else row["control"]
        if halt(): break
        task = None
        try:
            with execution_lock(store.root, "group", name):
                with store.tx() as c: groups.settle_dead(store, c, groups._row(c, name))
                recover(store, name)
                step = _next(store, name)
                if step is None: continue
                kind, task = step
                check_repository(store)
                if (groups.get(store, name)["result"]["trouble"] or "").startswith("git_settings_"): _trouble(store, name, None)
                if kind == "collect": done = collect(runner, name, task, stop)
                elif kind == "finish": done = finish(runner, name, stop)
                elif kind == "verify": done = _verify(runner, name, task, stop)
                else:
                    from .group_split import split
                    done = split(runner, name, stop)
                if done and groups.get(store, name)["result"]["trouble"]: _trouble(store, name, None)
                settled = settled or done
        except Exception as exc:  # one group, or one Task, must not end the worker for all others
            reason = str(exc) if isinstance(exc, HarnessError) else "group_step_failed"
            if reason in BUSY or stop(): continue
            settled = True
            if reason.startswith(("group_branch_", "git_identity_", "git_settings_", "checks_confinement_")): _trouble(store, name, reason); settled = False
            elif task: _stop(store, name, task, reason)
            else:
                with groups.edit(store, name) as (_, row):
                    if row["status"] == groups.SPLITTING: row["status"] = groups.STOPPED; row["result"].update(reason=reason, where=getattr(exc, "where", None))
                    else: row["result"]["trouble"] = None; row["result"]["final"] = {"sha": None, "status": "stopped", "reason": reason, "review": None, "checks": []}
    return settled
