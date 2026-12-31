# TASK-CHANGE-CHECK-001 — 작업 전 기록 비교와 깨끗한 폴더 테스트

```toml
kind = "task"
id = "TASK-CHANGE-CHECK-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/CHANGE-CHECK-001.md"]
plan = "docs/plans/change-check.md"
adr = "docs/adr/ADR-CHANGE-CHECK-001.md"
scope = ["src/baton/untouched.py", "src/baton/orchestrator.py", "src/baton/runtime.py", "src/baton/static", "src/baton/auto_review.py", "src/baton/autocommit.py", "src/baton/cli.py", "src/baton/evidence.py", "src/baton/group.py", "src/baton/managed.py", "src/baton/group_run.py", "src/baton/group_split.py", "src/baton/rd.py", "src/baton/managed_cli.py", "README.md", "docs/guides/how-baton-checks.md", "tests", "docs/tasks", "docs/specs/CHANGE-CHECK-001.md", "docs/plans/change-check.md", "docs/adr/ADR-CHANGE-CHECK-001.md", "docs/sdd/traceability.json"]
acs = ["CHANGE-CHECK-001-AC-01", "CHANGE-CHECK-001-AC-02", "CHANGE-CHECK-001-AC-03", "CHANGE-CHECK-001-AC-04", "CHANGE-CHECK-001-AC-05"]

[[verification]]
command = "GitHub Actions verify.yml (pull_request): offline windows-latest 3.11/3.12 official V3"
result = "not_run"
evidence = "docs/tasks/TASK-CHANGE-CHECK-001.md"
acs = ["CHANGE-CHECK-001-AC-01", "CHANGE-CHECK-001-AC-02", "CHANGE-CHECK-001-AC-03", "CHANGE-CHECK-001-AC-04", "CHANGE-CHECK-001-AC-05"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-CHANGE-CHECK-001.md#독립-검토"
```

2026-12-31(KST) 사용자가 카드에서 "세 겹 모두 만들기"를 골랐다. 이 Task는 앞의 두 겹이다. 셋째 겹인 쓰기 제한 실행은 PC에서 시험한 뒤 별도 Task로 한다. 착수 base는 `e60c4d5`다.
V1을 1분으로 줄인 브랜치와는 별개다.

## Route

Route A, L3. AI의 변경을 받아들이는 안전 검사와 테스트를 돌리는 자리를 바꾸므로 독립 검토를 받는다. 병합은 사용자에게 따로 묻는다.

## 달라지는 것

- 작성자 폴더에서만 통과하는 테스트(예: 남긴 Python 캐시 덕분에 통과)는 이제 모든 강도에서 첫 검증부터 실패한다. 전에는 `strict`의 새 폴더 확인에서야 드러났다.
- 테스트 결과에 나오는 새 폴더의 경로는 작성자 폴더의 경로로 바꿔 적는다.

- 저장소의 그래프 색인(CBM)은 새 폴더와 짝이 맞지 않아 V1의 테스트 선택에 쓰이지 않는다. 작성자 폴더도 색인되지 않아 전과 같다.

## 독립 검토

`aecea90`을 작성에 참여하지 않은 하위 에이전트(작성자와 같은 Claude 계열)가 가짜 AI로 실행해 보며 검토했다. 첫 판정은 FAIL이었다.

| 지적 | 조치 |
|---|---|
| P1 설정 변경으로 막힌 Task를 다시 검증하면 통과하고, 필터가 바꾼 내용이 커밋됨 | 사람이 답할 때까지 저장소 전체에서 거부하고, 커밋할 내용을 검증한 파일과 비교 |
| P2 테스트가 작성자 폴더에 숨긴 변경을 남겨도 통과 | 테스트 뒤에 다시 비교 |
| P2 사용자의 브랜치를 다른 커밋으로 옮겨도 모름 | 사람의 커밋과 구별할 수 없어 Spec의 "막지 못하는 것"에 적음. 셋째 겹에서 막는다 |
| P2 파일 기록을 못 쓰면 Orca Task가 실행 중으로 남음 | 정해진 오류로 바꿔 정리 |
| P2 UTF-8이 아닌 파일 이름이 있는 저장소에서 실행 불가 | 이름을 바꿔 적음 |
| P2 `gh`가 적는 설정으로도 막힘 | 제외 |
| P2 그래프 색인이 맞지 않음 | 위 "달라지는 것"에 적음 |
| P3 설정이 가리키는 훅·속성 파일을 안 봄, 없어진 기록, 캐시 비교, 이유 표시, 잠긴 파일과 긴 경로, 남은 이유 | 고침 |
| P3 기록 파일을 지우지 않음 | 작업 폴더도 남기므로 그대로 둠 |

두 번째 검토(`309aa06`)도 FAIL이었다. 첫 P1은 막혔고 새 길 하나를 찾았다.

| 지적 | 조치 |
|---|---|
| P1 테스트가 BATON의 브랜치에 가짜 커밋을 만들어 두면 두 번째 승인이 그것을 받아들임 | 이미 있는 커밋을 다시 쓸 때도 바뀐 이름과 파일 내용을 비교하고, 다르면 다른 이름의 브랜치를 쓴다 |
| P2 설정이 막힌 동안 묶음이 AI 실행 횟수를 헛되이 씀 | 묶음의 각 단계 전에 먼저 확인 |
| P2 이름을 읽을 수 없는 훅 파일로 worker가 멈춤, 빈 `core.hooksPath` | 고침 |
| P3 Orca 시작과 모든 승인에도 적용, 대체 객체의 대상, 값 없는 설정, 동시에 적는 기록, 잠깐 못 읽는 파일, 네트워크 경로와 HOME, 사라진 폴더 | 고침 |

세 번째 검토(`04f24c8`)도 FAIL이었다. 두 번째의 P1을 막은 비교를 피하는 길이 두 가지 남아 있었다.

| 지적 | 조치 |
|---|---|
| P1 대소문자만 다른 이름, 링크 뒤의 파일, 무시하도록 적은 서브모듈로 가짜 커밋에 다른 내용을 넣음 | 달라진 것을 나열하지 않고, 승인할 파일로 만든 전체 트리와 커밋의 트리가 같은지 본다. 새 커밋도 만든 뒤 같은 확인을 한다 |
| P2 검증한 뒤 실행 권한만 바꾸면 그대로 커밋됨 | 남김. 내용은 들어오지 않고 Windows에는 없는 표시다. Spec에 적음 |
| P3 대체 객체로 속이는 커밋, 묶음에 남는 이전 이유 | 고침. 계획을 나누는 중인 묶음의 표시는 남김 |

네 번째 검토(`130b722`, 세 번째의 수정만)는 PASS_WITH_FINDINGS이고 병합 전에 고칠 것은 없었다. 가짜 커밋 7가지가 모두 거부됐고, 중단된 승인의
복구 8가지가 모두 끝까지 갔다. 자동 커밋에서 가짜 브랜치가 막을 때 이유가 `git_operation_failed`로만 보이는 것을 남겼다(P3).

PR의 Codex 자동 검토(`309aa06`)는 네 가지를 지적했다. 모든 승인 경로와 대체 객체의 대상은 위에서 이미 고쳤다. 나머지 둘은 새로 고쳤다.

| 지적 | 조치 |
|---|---|
| P1 테스트가 새 폴더의 다른 파일을 숨겨서 고치고 그 덕분에 통과함 | 테스트 전후로 새 폴더의 파일도 직접 비교한다. 묶음, 증거, `strict`, R&D의 평가에도 적용 |
| P2 원래 폴더에만 있는 worktree 설정의 변경을 못 봄 | 원래 폴더도 따로 비교 |

다섯 번째 검토(`0ab4dc7`, main과 1분 V1을 합치고 그동안 고친 것만)는 PASS_WITH_FINDINGS이다. 실제 Task의 검사를 피하는 길은 찾지 못했다. 세 가지를 모두 고쳤고, 고친 뒤에는 시험으로만 확인했다.

| 지적 | 조치 |
|---|---|
| P2 V1의 빠른 답이 같은 커밋을 가진 두 시험 저장소의 대체 객체를 섞어 시험이 가끔 실패함 | 대체 객체가 있으면 진짜 git에 묻는다 |
| P3 설정을 읽다가 예상하지 못한 오류가 나면 Task는 멈추지만 기록이 남지 않음 | 읽지 못한 것은 바뀐 것으로 보고 사람이 답할 때까지 막는다. 동시에 읽을 수 없으면 차례로 읽는다 |
| P3 설정 목록을 묻는 사이에 설정이 바뀌면 이전 이름으로 저장됨 | 물은 뒤에 다시 확인 |

테스트가 도는 동안 파일을 고쳤다가 끝나기 전에 되돌리는 것은 비교로 알 수 없다. 테스트 코드 자체를 사람과 다른 AI가 검토하는 것이 이를 막는 방법이다.

## Windows에서 잰 시간

사용자 PC에서 가짜 AI로 `notify.py`와 그 Task 문서만 바꾸는 작은 작업을 돌렸다(전 `e60c4d5`, 후 `c83ae43`, 테스트 11개). 모델 호출은 없다.

| | 전 | 후 | 새 검사 자체 |
|---|---|---|---|
| V1 (각 세 번 평균) | 34.3초 | 47.5초 | 5초 |
| V2 (한 번씩) | 54.5초 | 75.7초 | 3.5초 |

나머지 증가는 BATON의 테스트가 그 안에서 BATON을 다시 실행하기 때문이다. 다른 프로젝트에는 새 검사 자체의 시간만 붙는다. 그래서 여러 폴더의
설정을 동시에 읽게 했다. 이 수정의 효과는 아직 재지 않았다.

첫 Windows 전체 테스트(`c83ae43`, Actions run 52885500587, Python 3.11)는 1,532개 중 오류 2개였다. 하나는 Windows가 숨긴 `.git` 파일을 시험 코드가
열지 못한 것이고, 하나는 V1의 대표 테스트가 지나지 않는 git 호출이 생긴 것이다. 둘 다 테스트를 고쳤다.

## 쓰기 제한 실행의 시험 (다음 Task의 재료)

2026-12-31 사용자 PC(Windows 26300.10251, codex-cli 0.180.0)에서 모델 호출 없이 `codex sandbox`로 명령만 돌려 봤다.

| 방법 | 폴더 밖 쓰기 | `.git` 쓰기 | 네트워크 | 시작 시간 | 테스트 21개 |
|---|---|---|---|---|---|
| 제한 없음 | 됨 | 됨 | 됨 | 0.03초 | 21개 통과, 7.6초 |
| `mxc` | 막힘(자식 프로세스 포함) | 막힘 | 막힘 | 0.23초 | 20개 통과, 9.1초. 폴더 링크를 만드는 시험 1개는 실패 |
| `unelevated` | 막힘 | 막힘 | 됨 | 0.18초 | 임시 폴더에 접근하지 못해 대부분 실패, 권한 항목이 남음 |

`mxc`가 후보다. 폴더 밖 읽기는 막지 않는다.

## 남은 일

고친 코드의 Windows 전체 테스트, 1분 V1과 합친 상태의 시간 확인.
