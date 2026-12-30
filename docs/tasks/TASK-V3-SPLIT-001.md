# TASK-V3-SPLIT-001 — 전체 테스트를 나눠 돌리기

```toml
kind = "task"
id = "TASK-V3-SPLIT-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/V3-SPLIT-001.md"]
plan = "docs/plans/v3-split.md"
adr = "docs/adr/ADR-V3-SPLIT-001.md"
scope = [".github/workflows/verify.yml", "scripts/verify_environment.py", "scripts/suite_groups.py", "scripts/ci_plan.py", "scripts/check_sdd.py", "tests/test_verify_environment.py", "tests/test_ci_plan.py", "tests/test_ci_workflow.py", "tests/test_sdd.py", "AGENTS.md", "README.md", "docs/sdd.md", "docs/specs/CI-OPT-001.md", "docs/adr/ADR-CI-TIME-001.md", "docs/specs/V3-SPLIT-001.md", "docs/plans/v3-split.md", "docs/adr/ADR-V3-SPLIT-001.md", "docs/tasks/TASK-V3-SPLIT-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["V3-SPLIT-001-AC-01", "V3-SPLIT-001-AC-02", "V3-SPLIT-001-AC-03"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/tasks/TASK-V3-SPLIT-001.md"
acs = ["V3-SPLIT-001-AC-01", "V3-SPLIT-001-AC-02", "V3-SPLIT-001-AC-03"]
```

착수 base는 `e4c5059`이다. main에 넣을지는 사용자가 아래 측정을 보고 정한다.

## Route

Route A. 검증 진입점과 CI workflow를 바꾸는 L3 작업이다. 나눠 돌린 시간을 먼저 잰 뒤 계약을 적었다.
