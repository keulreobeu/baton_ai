# TASK-GMS-001

```toml
kind = "task"
id = "TASK-GMS-001"
status = "in_progress"
owner = "Claude"
level = 3
specs = ["docs/specs/GMS-001.md"]
plan = "docs/plans/gms-credentials.md"
adr = "docs/adr/ADR-GMS-001.md"
scope = ["src/baton", "tests", "docs/specs/GMS-001.md", "docs/plans/gms-credentials.md", "docs/adr/ADR-GMS-001.md", "docs/tasks/TASK-GMS-001.md", "docs/tasks/current.md", "docs/HANDOFF.md", "docs/validation/gms-credentials.md", "docs/sdd/traceability.json", "docs/sdd.md", "AGENTS.md", "README.md", "pyproject.toml", ".github/workflows/verify.yml"]
acs = ["GMS-001-AC-01", "GMS-001-AC-02", "GMS-001-AC-06", "GMS-001-AC-07"]

[[verification]]
command = "python -X utf8 -m unittest discover -s tests -t ."
result = "passed"
evidence = "docs/validation/gms-credentials.md"
acs = ["GMS-001-AC-01", "GMS-001-AC-02", "GMS-001-AC-06", "GMS-001-AC-07"]
tests_run = 418
failures = 0
errors = 0
skipped = 1
expected_failures = 0
```

The credential and GMS code in f586625 predates this contract and is brought under it here. PR #2 CI passed on 5ee3169 and merged as e3275b6. The Task stays in_progress because the final draft fix has no independent re-review. Real GMS calls did not run. See docs/validation/gms-credentials.md.

## GMS credential selection

Route A, L3. The release branch at `3a7c58b` matches the tree of `main` at `c3e60f4`. The previous tag differs only in documentation. Review the local vault and outbound GMS key selection with synthetic credentials.

| Decision | Scope | Acceptance |
| --- | --- | --- |
| Explicit provider selection | Vault editor and GMS selector | Keep existing records and allow deliberate reclassification |
| Enforce provider on use | GMS policy and secret reads | Reject unrelated and reclassified keys before any provider request, including stale policy use |

### 재계획 판단

Independent review identified two cases where authorization could change during I/O. The worker added checks before dispatch and automatic balance requests, and tests with synthetic credentials. The backend worker reported 96 passing tests. UI syntax and mock DOM checks passed. Independent re-review reported 47 passing tests and nine fake scenarios, with both findings resolved. No live provider calls were used.

The release branch checkpoint covers GMS code, tests, user instructions and these decision records. Its parent is the published `3a7c58b`. Other local branches and the package version change are excluded. Full V3, CI and release publication are deferred.

The coordinator checked the ten reviewed file hashes, the 13-path SDD scope, added lines for private data patterns and the diff. All 133 offline tests in the GMS, GMS budget, switch, optional dependency, credential server, credential regression and vault modules passed.

## 2026-12-29 VAULT-001

The user removed the paid GMS execution. AC-03 to AC-05 left this Task with revision 2 of the Spec; the records above describe the code before that. Work continues in [TASK-VAULT-001](TASK-VAULT-001.md).
