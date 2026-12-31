# TASK-V1-MINUTE-001 — V1을 1분 안으로 줄이기

```toml
kind = "task"
id = "TASK-V1-MINUTE-001"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/VERIFY-LITE-001.md"]
plan = "docs/plans/v1-minute.md"
adr = "docs/adr/ADR-V1-MINUTE-001.md"
scope = ["src/baton/orchestrator.py", "scripts/check_sdd.py", "tests/__init__.py", "tests/quick_git.py", "tests/repository.py", "tests/test_quick_git.py", "tests/test_adapter_contract.py", "tests/test_managed_harness.py", "tests/test_parallel.py", "tests/test_provider_chain.py", "tests/test_rd.py", "tests/test_sdd.py", "tests/test_scope_path.py", "tests/test_verify_environment.py", "docs/specs/VERIFY-LITE-001.md", "docs/plans/v1-minute.md", "docs/adr/ADR-V1-MINUTE-001.md", "docs/tasks/TASK-V1-MINUTE-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["VERIFY-LITE-001-AC-07", "VERIFY-LITE-001-AC-08"]

[[verification]]
command = "GitHub Actions verify.yml run 52892869643 (pull_request, headSha 06a01dd): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1549
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-V1-MINUTE-001.md"
acs = ["VERIFY-LITE-001-AC-07", "VERIFY-LITE-001-AC-08"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-V1-MINUTE-001.md#독립-검토"
```

착수 base는 `e4c5059ff26aaf956953ec346a42d177cbb32e66`이다.

## Route

Route A. 검증 실행 경로와 `check_sdd.py`를 바꾸는 L3 작업이다. 시험판으로 시간을 잰 뒤 문서를 썼다.

## 결과

사용자 PC(논리 CPU 12개, Python 3.12.16)에서 쉬고 있을 때 V1이 약 154초에서 57.0~57.6초로 줄었다(`8b9108a`, 네 번). 매번 고른 273개 가운데 72개를 전처럼 뒤로 미루고 201개를 모두 통과했다. 새로 뺀 테스트는 없다.
그 뒤의 `6281d1a`는 검토에서 나온 두 가지만 고쳤고 PC에서 다시 재지 않았다. 다른 작업이 함께 돌면 1분을 넘을 수 있다.

| 방법 | 줄어든 시간 | 놓칠 수 있는 것과 대신 확인하는 곳 |
| --- | --- | --- |
| 테스트의 SQLite가 디스크 확정을 기다리지 않음, 저장소와 BATON 복사, 같은 파일을 한 번만 읽고 해석함(AC-08) | 약 33초(154초에서 121초) | 정전 뒤의 자료 보존. 전에도 테스트하지 않았다 |
| V1에서만 git 대신 파일로 답하고 작업 폴더를 복사함(AC-07) | 약 64초(121초에서 57초) | git을 부르는 방식의 잘못. V2와 V3가 진짜 git으로 확인한다 |

앞의 방법은 V1, V2, V3에 모두 쓰인다. 효과가 없거나 위험해 버린 방법:

- 묶음을 더 잘게 나누기: 오히려 느렸다.
- SQLite 되돌리기 기록을 메모리에 두기: 빨라지지 않았고 프로세스를 죽이는 시험에서 자료가 깨질 수 있다.
- 시각과 크기만 보고 파일을 읽지 않기: 방금 바뀐 규칙을 놓쳐 git과 답이 달랐다.
- 제품 코드에서 git을 바꾸기, pygit2: ADR에 이유를 적었다.

## 확인한 것

- GitHub Windows에서 `6281d1a`의 V1: 228.7초에서 37.9~39.0초(세 번). 진짜 git을 쓰면 66.9초.
- GitHub Windows에서 `6281d1a`의 전체 테스트(`verify_environment.py --base e4c5059`): Python 3.11과 3.12에서 각각 1,230개 통과, 건너뜀 0개(실행 52830643909). 그 뒤의 커밋은 측정용 임시 파일을 지우고 문서만 고쳤다. 임시 워크플로로 돌린 것이라 병합하려면 PR의 CI를 다시 통과해야 한다.
- 진짜 git과의 비교: 상태 약 50가지를 줄바꿈 변환을 켠 저장소와 끈 저장소에서 맞춰 본다(`tests/test_quick_git.py`). 사용자 PC의 git 2.56에서 `8b9108a`로 통과했다.
- 비교 시험이 Windows에서만 나는 차이 두 가지(새 git이 만드는 `refs` 폴더, 파일 시각 비교)를 찾아 고쳤다.

## 독립 검토

같은 계열 모델의 별도 에이전트가 읽기 전용으로 다섯 번 검토했다. 결과는 모두 PASS_WITH_FINDINGS이다. 다른 공급자의 검토는 받지 않았다.

- 무작위 비교 12,000여 답과 작업 폴더 167개에서 다른 결과가 0건이었다.
- 지적 가운데 다른 호출자의 작업 폴더를 지울 수 있는 경합, 링크를 따라가 밖의 파일을 지우는 경우, 저장소 자체 설정이 섞이는 경우, `test_parallel`에서 빠진 확인 하나를 고쳤다. 마지막 두 가지를 고친 `6281d1a`는 다시 검토받지 않고 시험으로만 확인했다.
- 받아들인 한계는 ADR에 적었다.

## 사용자 결정과 합치기

- 사용자가 2026-12-31 11:27 KST에 카드 '1분 안으로 줄인 V1을 쓸까요?'에서 '둘 다 쓰기 (57초)'를 골랐다. PR을 열어 Windows 전체 테스트를 다시 돌리고, main 병합은 통과한 뒤 다시 묻는다.
- 최종본 `ca61692`를 V3 시간 줄이기 브랜치에 합쳐 PR 52로 함께 올린다. `verify_environment.py`는 시작할 때 V1 표시 두 개를 지운다. 그래서 공식 V3와 원격 CI는 언제나 진짜 git을 쓴다.

## 병합과 그 뒤

- 사용자가 "지금 병합"을 골라 PR 52를 2026-12-31 병합했다(`9d0d9a8`). `06a01dd`의 전체 테스트는 Python 3.11과 3.12에서 각각 1,549개를 통과했고 건너뜀은 0개다.
- 변경 검사(PR 54)는 설정 목록을 자주 묻는다. V1에서는 같은 설정 파일마다 진짜 git에 한 번만 묻도록 PR 54에서 더했고, 독립 검토를 받았다.
- 같은 PC에서 낮에 다시 재니 이 Task만으로 66초, 변경 검사까지 더하면 73초였다. 새벽에 57초였던 코드도 낮에는 64초였다.
