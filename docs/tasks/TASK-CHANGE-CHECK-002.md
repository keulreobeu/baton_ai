# TASK-CHANGE-CHECK-002 — 테스트의 쓰기 제한

```toml
kind = "task"
id = "TASK-CHANGE-CHECK-002"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/CHANGE-CHECK-001.md"]
plan = "docs/plans/change-check.md"
adr = "docs/adr/ADR-CHANGE-CHECK-001.md"
scope = ["src/baton/confine.py", "src/baton/orchestrator.py", "src/baton/rd.py", "src/baton/git_lifecycle.py", "src/baton/untouched.py", "src/baton/managed_cli.py", "src/baton/cli.py", "src/baton/static", "scripts/verify_environment.py", "scripts/suite_groups.py", "tests", "README.md", "docs/guides/how-baton-checks.md", "docs/tasks", "docs/specs/CHANGE-CHECK-001.md", "docs/plans/change-check.md", "docs/adr/ADR-CHANGE-CHECK-001.md", "docs/sdd/traceability.json"]
acs = ["CHANGE-CHECK-001-AC-06", "CHANGE-CHECK-001-AC-07"]
```

2026-12-31 15:14(KST) 사용자가 카드에서 "BATON과 모든 프로젝트에 적용"을 골랐다. 폴더 밖 쓰기가 막히고, 제한 안에서 못 도는 테스트는 GitHub에 맡기며, BATON의 V1이
약 71초에서 100초쯤으로 늘 것 같다고 알린 뒤의 결정이다. 착수 base는 `087decd`다. 병합은 따로 묻는다.

## Route

Route A, L3. 테스트를 돌리는 자리를 바꾸므로 독립 검토를 받는다.

## 남은 일

- 사용자 PC에서 전체 테스트를 제한 안에서 돌려 목록을 만들고 V1 시간을 잰다.
- 독립 검토와 Windows CI.
