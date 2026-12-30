# TASK-SELECT-RUN-001 — AI 자동 선택으로 하는 첫 실제 작업

```toml
kind = "task"
id = "TASK-SELECT-RUN-001"
status = "in_progress"
owner = "Claude Code"
level = 1
specs = ["docs/specs/SDD-001.md"]
scope = ["tests/test_contracts.py", "docs/tasks/TASK-SELECT-RUN-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SDD-001-AC-06", "SDD-001-AC-08"]

[[verification]]
command = "사용자 PC에서 첫 실제 실행"
result = "not_run"
evidence = "docs/tasks/TASK-SELECT-RUN-001.md"
acs = ["SDD-001-AC-06", "SDD-001-AC-08"]
```

## Route

Route C, L1. 배정표의 역할 `unit-fixtures`로 작은 단위 테스트 하나를 BATON 자신에게 맡긴다. AI와 단계는 BATON이 배정표에서 고른다.
2026-12-30 사용자가 결정 카드 "자동 선택으로 첫 실제 작업을 실행할까요?"에서 "작은 작업 1건 실행"을 골랐다. 이 승인은 이 작업 한 건에만 쓴다.

## 작업

`src/baton/contracts.py`의 경로와 이름 검사 함수에 직접 확인하는 테스트 `tests/test_contracts.py`를 더한다. 제품 코드는 고치지 않는다.

## 관리 기록

실행한 뒤 적는다.

## 기록

작업을 맡은 AI가 한 줄을 더한다.
