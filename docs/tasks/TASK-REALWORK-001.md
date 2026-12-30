# TASK-REALWORK-001 — BATON으로 해 보는 작은 작업 10건

```toml
kind = "task"
id = "TASK-REALWORK-001"
status = "verified"
owner = "Claude Code"
level = 1
specs = ["docs/specs/SDD-001.md"]
scope = ["README.md", "SETUP.md", "src/baton/cli.py", "src/baton/managed_cli.py", "src/baton/planning.py", "src/baton/observability.py", "tests", "docs/tasks/TASK-REALWORK-001.md", "docs/tasks/current.md", "docs/tasks/history.md", "docs/guides", "docs/sdd/traceability.json"]
acs = ["SDD-001-AC-06", "SDD-001-AC-08"]

[[verification]]
command = "GitHub Actions verify.yml run 52733302760 (pull_request, headSha 25c2ae2): plan, offline windows-latest 3.11/3.12 official V3, gate"
result = "passed"
tests_run = 1202
failures = 0
errors = 0
skipped = 0
expected_failures = 0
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
| 1 | 2026-12-30, Claude 작성, Codex 검토 | 1분 43초, 지적 없음(작성 40초, 테스트 26초, 검토 28초). 처음에는 전체 테스트가 60분 제한에 걸려 중단됐고, PR 42 뒤 관련 테스트 157개를 2분 14초에 통과해 승인. 진행 표시가 없고, 결과가 긴 JSON 한 줄이며, 실행 전에 로그인 상태를 알 수 없음 |
| 2 | 같은 날, 4·10번과 함께 실행 | 8분 13초, 지적 2회 수정. 관련 테스트 168개를 2분 21초에 통과해 승인. 읽을 파일이 허용 경로 밖이면 등록은 되고 실행할 때 `changed_files_outside_scope`로 막혀 다시 등록함(4·10번도 같음) |
| 3 | 같은 날, 6·9번과 함께 실행 | 4분 50초, 지적 1회 수정. 관련 테스트 142개를 2분 40초에 통과해 승인 |
| 4 | 같은 날 | 4분 1초, 지적 1회 수정. 관련 테스트 189개를 2분 56초에 통과해 승인 |
| 5 | 같은 날 | 3분 4초, 지적 1회 수정. 관련 테스트 150개를 3분 5초에 통과해 승인. 모을 때 `managed_cli.py`가 2·4번과 한 곳 겹침 |
| 6 | 같은 날 | 첫 실행은 7분 36초 뒤 검토 왕복 한도로 멈춤. 1번이 만든 테스트를 함께 고쳐야 했는데 허용 범위에 없었고, V1 테스트가 아니라 Codex 검토가 찾아냄. 범위를 넓혀 다시 등록할 때 참고 파일이 32,000바이트를 넘어 `context_too_large`로 한 번 막힘. 세 번째 요청은 3분 20초, 지적 없음. 관련 테스트 174개를 2분 51초에 통과해 승인 |
| 9 | 같은 날 | 7분 28초, 검토 왕복 한도로 멈춤. 옮긴 114줄은 원문과 같았으나 함께 만든 링크 검사 테스트에 지적이 이어짐. 테스트 범위를 좁혀 다시 해 3분 12초, 지적 없음. 관련 테스트 82개를 1분 29초에 통과해 승인 |
| 10 | 같은 날 | 9분 11초, 지적 2회 수정. 관련 테스트 113개를 1분 37초에 통과했으나 승인이 `secret_in_commit`으로 거절됨. 이 작업이 아니라 README에 원래 있던 타입 표기 예시가 비밀값 검사에 걸렸음. 검사는 그대로 두고 README의 표현을 바꿈. base를 옮기니 교차 검토가 무효가 됐고, 검토만 다시 받으려 해도 전체 테스트가 필요해 새로 실행함(2분 49초, 지적 없음). 관련 테스트 105개를 1분 43초에 통과해 승인. 안내 문서는 처음과 같고 테스트는 9개에서 5개로 줄어듦 |

2·4·10번은 함께 돌려 21분 25초 분량이 9분 16초에 끝났다. 서로 기다리거나 막힌 일은 없었다. 3·6·9번도 약 3분 13초 동안 함께 돌았다. 기록 줄은 모든 작업이 같은 곳에 더하므로 모을 때마다 겹친다.

다음에 고칠 만한 것(아직 정하지 않음):

- 읽을 파일이 허용 경로 밖이거나 참고 파일이 한도를 넘는 요청은 실행할 때가 아니라 등록할 때 알린다.
- 관련 테스트(`--stage checkpoint`)에서도 무효가 된 교차 검토를 다시 받을 수 있게 한다.
- 비밀값 검사가 파일 전체가 아니라 새로 더한 줄을 보게 할지 검토한다. 보안 검사라 따로 다룬다.

## 마무리

10건을 모두 승인했고 PR 44(`dc66793`)로 병합했다. 병합 직전 커밋 `25c2ae2`가 Windows CI를 통과했다. 위의 세 가지 가운데 앞의 둘은
[TASK-REALWORK-003](TASK-REALWORK-003.md)에서 고친다.

## 기록

작업을 맡은 AI가 한 줄씩 더한다.

- 작업 1: 요청 파일이 없으면 `request_file_not_found`, 있어도 읽을 수 없으면 `request_file_unreadable`, 내용이 UTF-8이나 JSON이 아니면 `invalid_json_file`, 한도를 넘으면 `input_too_large`로 나누어 알리고 `tests/test_cli_errors.py`를 더했다.
- 작업 2: `baton create`와 `baton new-task`가 요청을 거절할 때, 어느 항목이 틀렸는지 알 수 있으면 오류 JSON에 `field`로 항목 이름을 함께 알린다(요청에 적힌 값은 보여 주지 않음).
- 작업 3: `managed_cli.py`가 직접 등록하는 명령 중 도움말이 비어 있던 것에 모두 짧은 영어 설명을 넣어 `baton --help`와 하위 명령의 `--help`에 보이게 하고, 설명이 빠지면 실패하는 `tests/test_cli_help.py`를 더했다. 인자와 동작은 전과 같다.
- 작업 4: `baton status`와 `baton tasks`에 `--table`을 더해 작업의 이름, 상태, 우선순위, 시도 횟수, 걸린 시간(분)을 줄 맞춘 표로 보여 준다. `--table`이 없으면 출력은 전과 같다.
- 작업 5: `run`, `report`, `pause`, `cancel`, `resume`, `retry`, `approve`, `provider`, `priority`, `validate`가 `--task` 없이 작업 이름만 적어도 받는다. 이름이 없거나 두 방식으로 서로 다른 이름을 적으면 저장소를 열기 전에 사용법과 종료 코드 2로 끝난다.
- 작업 6: `baton` 명령의 오류 JSON에 자주 만나는 코드 20개의 한국어 설명과 다음 할 일을 `message`로 함께 알린다. 오류 코드와 종료 코드는 그대로이고, 한글을 표시할 수 없는 출력에는 같은 JSON을 `\u` 표기로 보여 준다. `tests/test_error_help.py`를 더했다.
- 작업 9: `docs/tasks/current.md`에 섞여 있던 지난 작업 기록을 문장 그대로 `docs/tasks/history.md`로 옮기고 그 자리에 링크를 남겼으며, 두 문서의 구분과 링크를 확인하는 `tests/test_current_tasks.py`를 더했다.
- 작업 10: 처음 쓰는 사람이 작은 Task 하나를 등록부터 승인까지 따라 해 보는 안내 `docs/guides/first-task.md`를 만들고 README의 실행 절에 링크를 더했다. 안내의 JSON 예시, 링크, `baton` 명령이 실제와 맞는지는 `tests/test_first_task_guide.py`가 확인한다.
