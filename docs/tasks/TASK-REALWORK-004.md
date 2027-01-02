# TASK-REALWORK-004 — 마이플로우 작업에서 나온 불편 고치기

```toml
kind = "task"
id = "TASK-REALWORK-004"
status = "verified"
owner = "Claude Code"
level = 2
specs = ["docs/specs/CHANGE-CHECK-001.md"]
scope = ["src/baton/managed_cli.py", "tests/test_status_table.py", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["CHANGE-CHECK-001-AC-01"]

[[verification]]
command = "GitHub Actions verify.yml run 53268413498 (pull_request, headSha 876f89c): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1804
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-REALWORK-004.md"
acs = ["CHANGE-CHECK-001-AC-01"]
```

2027-01-02 오후(KST) 마이플로우 작업 10건을 BATON으로 돌리다가 네 건이 `changed_files_outside_scope`로 멈췄다. 그 저장소의 AGENTS.md가
AI에게 `baton tasks`를 보라고 하는데, 보기만 하는 명령도 AI의 작업 폴더에 빈 `.local_runtime/harness-managed/state.sqlite3`을 만들었다.
변경 검사는 맞게 막은 것이라 그대로 둔다.

## Route

Route A, L2.

## 고친 것

- 등록한 것이 없는 폴더에서 보기만 하는 명령(`tasks`, `status`, `report`, `providers`, `plan`, 답이 없는 `inbox`, `rd`와 `group`의 `list`와 `show`,
  `routing`의 `report`와 `suggest`)은 임시 폴더를 쓰고 지운다. 출력과 종료 코드는 같다. 기록이 이미 있으면 전과 같다.

## 남는 것

- AI가 등록이나 실행처럼 상태를 바꾸는 명령을 작업 폴더에서 실행하면 지금처럼 멈춘다.

## 완료

2027-01-02(KST) PR 75로 main에 병합했다(`53bd24d`). Windows Python 3.11과 3.12에서 각각 1804개가 통과했다(run 53268413498).
