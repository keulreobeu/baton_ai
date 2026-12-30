# TASK-REALWORK-001 — BATON으로 해 보는 작은 작업 10건

```toml
kind = "task"
id = "TASK-REALWORK-001"
status = "in_progress"
owner = "Claude Code"
level = 1
specs = ["docs/specs/SDD-001.md"]
scope = ["README.md", "SETUP.md", "src/baton/cli.py", "src/baton/managed_cli.py", "src/baton/planning.py", "src/baton/observability.py", "tests", "docs/tasks/TASK-REALWORK-001.md", "docs/tasks/current.md", "docs/tasks/history.md", "docs/guides", "docs/sdd/traceability.json"]
acs = ["SDD-001-AC-06", "SDD-001-AC-08"]

[[verification]]
command = "작업 1의 실제 실행"
result = "not_run"
evidence = "docs/tasks/TASK-REALWORK-001.md"
acs = ["SDD-001-AC-06", "SDD-001-AC-08"]
```

## Route

Route C, L1. 기존 계약 안에서 고치는 작은 작업을 BATON 자신에게 맡겨 보며 걸린 시간과 불편한 점을 적는다. 각 작업은 POLICY-001 AC-11에
따라 교차 검토와 관련 테스트를 거쳐 한 번 승인하고, 모아서 PR 하나로 Windows CI의 전체 테스트를 받는다. 허용 목록 밖의 파일이나 새 기능 계약이 필요한
작업은 이 문서로 하지 않고 따로 등록한다.

## 작업

| 번호 | 내용 |
|---|---|
| 1 | 요청 파일이 없을 때와 내용이 잘못됐을 때를 다른 오류로 알린다 |
| 2 | 작업 요청이 틀렸을 때 어느 항목이 틀렸는지 알린다 |
| 3 | 도움말에 설명이 없는 명령을 채운다 |
| 4 | `baton status`를 읽기 쉬운 표로도 보여 준다 |
| 5 | `--task` 없이 작업 이름만 적어도 받는다 |
| 6 | 오류 코드에 한국어 설명과 다음 할 일을 붙인다 |
| 7 | Windows에서 새 파일 이름이 소문자로 바뀔 수 있는 문제 (허용 목록 밖일 수 있음) |
| 8 | Linux에서만 실패하는 테스트 정리 (허용 목록 밖일 수 있음) |
| 9 | 현재 작업 문서에서 지난 기록을 나눈다 |
| 10 | 첫 작업을 따라 해 보는 짧은 안내를 만든다 |

## 관리 기록

| 번호 | 실행 | 결과와 불편한 점 |
|---|---|---|
| 1 | 2026-12-30, Claude 작성, Codex 검토 | 1분 43초, 지적 없음(작성 40초, 테스트 26초, 검토 28초). 전체 테스트는 60분 제한에 걸려 중단. 진행 표시가 없고, 결과가 긴 JSON 한 줄이며, 실행 전에 로그인 상태를 알 수 없음 |

## 기록

작업을 맡은 AI가 한 줄씩 더한다.

- 작업 1: 요청 파일이 없으면 `request_file_not_found`, 있어도 읽을 수 없으면 `request_file_unreadable`, 내용이 UTF-8이나 JSON이 아니면 `invalid_json_file`, 한도를 넘으면 `input_too_large`로 나누어 알리고 `tests/test_cli_errors.py`를 더했다.
- 작업 2: `baton create`와 `baton new-task`가 요청을 거절할 때, 어느 항목이 틀렸는지 알 수 있으면 오류 JSON에 `field`로 항목 이름을 함께 알린다(요청에 적힌 값은 보여 주지 않음).
- 작업 4: `baton status`와 `baton tasks`에 `--table`을 더해 작업의 이름, 상태, 우선순위, 시도 횟수, 걸린 시간(분)을 줄 맞춘 표로 보여 준다. `--table`이 없으면 출력은 전과 같다.
- 작업 5: `run`, `report`, `pause`, `cancel`, `resume`, `retry`, `approve`, `provider`, `priority`, `validate`가 `--task` 없이 작업 이름만 적어도 받는다. 이름이 없거나 두 방식으로 서로 다른 이름을 적으면 저장소를 열기 전에 사용법과 종료 코드 2로 끝난다.
- 작업 9: `docs/tasks/current.md`에 섞여 있던 지난 작업 기록을 문장 그대로 `docs/tasks/history.md`로 옮기고 그 자리에 링크를 남겼으며, 두 문서의 구분과 링크를 확인하는 `tests/test_current_tasks.py`를 더했다.
