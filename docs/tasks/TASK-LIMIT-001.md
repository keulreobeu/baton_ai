# TASK-LIMIT-001 — 한도 대기와 재개, 승인함

```toml
kind = "task"
id = "TASK-LIMIT-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/LIMIT-001.md"]
plan = "docs/plans/quota-wait.md"
adr = "docs/adr/ADR-LIMIT-001.md"
scope = ["src/baton/quota_wait.py", "src/baton/inbox.py", "src/baton/execution.py", "src/baton/cli_providers.py", "src/baton/orchestrator.py", "src/baton/managed.py", "src/baton/managed_cli.py", "tests/test_quota_wait.py", "docs/specs/LIMIT-001.md", "docs/plans/quota-wait.md", "docs/adr/ADR-LIMIT-001.md", "docs/tasks/TASK-LIMIT-001.md", "docs/validation/quota-wait.md", "docs/sdd/traceability.json", "docs/tasks/current.md", "docs/HANDOFF.md", "README.md"]
acs = ["LIMIT-001-AC-01", "LIMIT-001-AC-02", "LIMIT-001-AC-03", "LIMIT-001-AC-04", "LIMIT-001-AC-05", "LIMIT-001-AC-06", "LIMIT-001-AC-07", "LIMIT-001-AC-08"]

[[verification]]
command = "GitHub Actions verify.yml run 52498511126 (pull_request, headSha e1ebfcf): plan, offline windows-latest 3.11/3.12 official V3, gate"
result = "passed"
evidence = "docs/validation/quota-wait.md"
acs = ["LIMIT-001-AC-01", "LIMIT-001-AC-02", "LIMIT-001-AC-03", "LIMIT-001-AC-04", "LIMIT-001-AC-05", "LIMIT-001-AC-06", "LIMIT-001-AC-07", "LIMIT-001-AC-08"]

[independent_review]
result = "passed"
evidence = "docs/validation/quota-wait.md#review"
```

착수 base는 `a4dec4b8ee131fd3ab88cb4931cbf22a65f06dd7`이다. TASK-REVIEW-001 위에 쌓는다.

## Route

Route A. 자동 재실행과 승인 경로를 함께 바꾸는 L3 작업이라 Spec·Plan·ADR과 독립 검토를 둔다.

## 남은 일

Windows CI는 2026-12-29에 통과했다. 실제 한도 오류와 재개 확인이 남았고, 그전에는 verified로 올리지 않는다.
