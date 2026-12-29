# TASK-RD-001 — R&D 모드

```toml
kind = "task"
id = "TASK-RD-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/RD-001.md"]
plan = "docs/plans/rd-mode.md"
adr = "docs/adr/ADR-RD-001.md"
scope = ["src/baton/rd.py", "src/baton/auto_review.py", "src/baton/orchestrator.py", "src/baton/managed_cli.py", "tests/test_rd.py", "docs/specs/RD-001.md", "docs/plans/rd-mode.md", "docs/adr/ADR-RD-001.md", "docs/tasks/TASK-RD-001.md", "docs/validation/rd-mode.md", "docs/sdd/traceability.json", "docs/tasks/current.md", "docs/HANDOFF.md", "README.md"]
acs = ["RD-001-AC-01", "RD-001-AC-02", "RD-001-AC-03", "RD-001-AC-04", "RD-001-AC-05", "RD-001-AC-06", "RD-001-AC-07", "RD-001-AC-08"]

[[verification]]
command = "GitHub Actions verify.yml run 52498511126 (pull_request, headSha e1ebfcf): plan, offline windows-latest 3.11/3.12 official V3, gate"
result = "passed"
evidence = "docs/validation/rd-mode.md"
acs = ["RD-001-AC-01", "RD-001-AC-02", "RD-001-AC-03", "RD-001-AC-04", "RD-001-AC-05", "RD-001-AC-06", "RD-001-AC-07", "RD-001-AC-08"]

[independent_review]
result = "passed"
evidence = "docs/validation/rd-mode.md#review"
```

착수 base는 `548cb4e9a92c6bf46b940939fab6b3070251c6fe`이다. TASK-LIMIT-001 위에 쌓는다.

## Route

Route A. 에이전트가 고친 코드를 반복 실행하고 채택을 자동으로 판정하는 L3 작업이라 Spec·Plan·ADR과 독립 검토를 둔다.

## 남은 일

Windows CI는 2026-12-29에 통과했다. 사용자 PC의 첫 실제 실험이 남았고, 그전에는 verified로 올리지 않는다.
