# TASK-VERIFY-LITE-001 — 구현 전 문서 검토 상한과 V1 나눠 돌리기

```toml
kind = "task"
id = "TASK-VERIFY-LITE-001"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/VERIFY-LITE-001.md"]
plan = "docs/plans/verify-lite.md"
adr = "docs/adr/ADR-VERIFY-LITE-001.md"
scope = ["src/baton/orchestrator.py", "src/baton/assurance.py", "tests/git_sites.py", "tests/test_parallel.py", "docs/validation/parallel-worker.md", "tests/test_assurance.py", "tests/test_auto_review.py", "tests/test_rd.py", "scripts/check_sdd.py", "scripts/spec_kit_map.py", "src/baton/managed_cli.py", "src/baton/isolation.py", "src/baton/runtime.py", "src/baton/wiki_home.py", "scripts/verify_environment.py", "scripts/run_tests_fast.py", "tests/test_scope_path.py", "tests/test_run_tests_fast.py", "tests/test_verify_environment.py", "tests/test_adapter_contract.py", "tests/test_ladder.py", "docs/specs/CI-VTIER-001.md", "tests/test_managed_harness.py", "tests/test_sdd.py", "tests/test_adapt_docs.py", "docs/sdd.md", "docs/templates/task.md", "docs/specs/VERIFY-LITE-001.md", "docs/plans/verify-lite.md", "docs/adr/ADR-VERIFY-LITE-001.md", "docs/tasks/TASK-VERIFY-LITE-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["VERIFY-LITE-001-AC-01", "VERIFY-LITE-001-AC-02", "VERIFY-LITE-001-AC-03", "VERIFY-LITE-001-AC-04", "VERIFY-LITE-001-AC-05", "VERIFY-LITE-001-AC-06"]

[[verification]]
command = "GitHub Actions verify.yml run 52752917455 (pull_request, headSha 60a215f): plan, offline windows-latest 3.11/3.12, gate"
result = "passed"
tests_run = 1211
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-VERIFY-LITE-001.md"
acs = ["VERIFY-LITE-001-AC-01", "VERIFY-LITE-001-AC-02", "VERIFY-LITE-001-AC-03", "VERIFY-LITE-001-AC-04", "VERIFY-LITE-001-AC-05", "VERIFY-LITE-001-AC-06"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-VERIFY-LITE-001.md#독립-검토"
```

착수 base는 `1dbd4120723deecb200b94847e808acef7c76e84`이고, 커밋 전에 `e1ebfcf` 위로 옮겼다. TASK-POLICY-001 위에 쌓는다.

## Route

Route A. `check_sdd.py`와 검증 실행 경로를 바꾸는 L3 작업이다. 시제품을 먼저 실행해 시간을 잰 뒤 문서를 썼다.

## 측정 — 2026-12-29, Linux, CPU 4개, Python 3.13

`Orchestrator.validate(stage="in_progress")`를 base `78151d4`로 실행했다. 고른 테스트는 86개로 같고, 다른 작업 없이 차례로 쟀다.

| 방식 | 시간 | 결과 |
|---|---|---|
| 한 줄 | 180.4초 | 86개 통과 |
| 4개 묶음 | 70.1초 | 86개 통과 |

2.6배 빠르다. 같은 비율이면 Windows의 378초는 약 147초가 되지만 이는 추정이다. Windows 실측은 아직 없다.

구현을 마친 뒤 고른 테스트 220개를 4개 묶음으로 세 번 돌려 모두 통과했다(82.8초, 75.0초, 75.6초).

## 검증 — 2026-12-29, Linux, Python 3.13

모듈별 전체 실행(base `1dbd412` 위): 구현 전 1,030개 중 25개 실패, 구현 뒤 1,038개 중 같은 25개 실패. 새 실패는 없다. 실패는 `test_verification_shadow`,
`test_readset`, `test_ci_plan`의 `SuiteReuseTests`, `test_handoff_flow_cli`에 있고 이 변경 전에도 있었다. 공식 V3와 Windows는 실행하지 않았다.
`e1ebfcf` 위로 옮긴 뒤에는 영향받는 모듈 11개만 다시 돌렸고, 실패는 위의 `SuiteReuseTests` 2개뿐이다.
이어 나머지 34개 모듈도 돌려 전체 1,050개를 확인했다. 실패는 구현 전과 같은 25개이고 새 실패는 없다. PR 33의 `e1ebfcf`는 Windows CI를 통과했다.
PR 33의 `068efb1`까지 충돌 없이 병합한 뒤 전체 1,053개를 다시 돌렸다. 실패는 같은 25개이고 새 실패는 없다.

게시 전 점검: 대상은 원격에 아직 없는 `claude/project-thread-imdxio`이고 미게시 커밋은 이 작업의 구현 커밋과 이어지는 기록·병합 커밋이다. 변경 파일 15개는 모두 scope 안이며
비밀값, 계정 이메일, 원장 DB는 없다. PR은 PR 33 병합 뒤에 연다.

## 독립 검토

작성에 참여하지 않은 하위 에이전트가 읽기 전용으로 두 번 봤다. 첫 판정은 PASS_WITH_FINDINGS 6건, 반영 뒤 재확인은 PASS다.
주요 지적은 Ctrl+C나 한 묶음의 오류가 다른 묶음을 바로 멈추지 못한 것, `design_review` 증거가 Spec Kit 보기에 빠진 것,
검토 상한이 재계획 규칙과 부딪힌 것이다. 작성자와 같은 회사의 모델이 검토했으므로 이종 모델 검토는 아니다.
승인 카드에는 없던 세부가 검토 반영으로 늘었다. 재계획으로 검토가 더 필요하면 새 Task에서 다시 세고, Ctrl+C와 실행 오류도 모든 묶음을 멈춘다.

PR 34의 Codex 자동 검토(P2 1건)도 반영했다. 한 묶음이 자체 시간 제한으로 멈추면 같은 이유로 나머지 묶음도 멈추고, 기다리던 묶음은 시작하지 않는다.

PR 34의 `1cd1e07`은 Windows CI(run 52528690702)에서 Python 3.11과 3.12 각 1,054개를 실패와 건너뜀 없이 통과했다.
그 뒤 main의 PR 36(`86a5b03`)을 병합했다. 충돌은 `traceability.json` 하나였고 양쪽 항목을 모두 남겼다. 병합한 코드의 Windows CI는 다시 확인한다.

rev 2(AC-05)는 작성에 참여하지 않은 다른 하위 에이전트가 읽기 전용으로 봤다. 판정은 PASS_WITH_FINDINGS 4건이다.
기억한 저장소 위치가 저장소를 옮긴 뒤에도 쓰일 수 있던 것(중간), git 시간 초과를 빈 저장소로 잘못 보고할 수 있던 것,
시험이 빠진 곳, 문서 표현(각 낮음)을 모두 반영했다. 같은 검토자의 재확인에서 네 건은 해결됐고
새로 나온 낮음 2건 중 하나(옮긴 폴더 자리에 링크를 남긴 경우)는 고쳤다. 다른 하나는 `.git` 안을 손으로 망가뜨린 경우로, Spec에 한계로 적었다. 작성자와 같은 회사의 모델이 검토했다.

## 사용자 PC 측정 — 2026-12-30, Windows 11, 논리 CPU 12개, Python 3.12.16

`fdb427e`에서 base `e1ebfcf`로 고른 같은 테스트 276개이고 매번 모두 통과했다. PC는 다른 프로그램도 쓰는 중이었다.

| 방식 | 시간 |
|---|---|
| 한 줄 | 1163.2초 |
| 4개 묶음 | 444.3초, 507.0초, 463.6초, 454.9초 |
| 6개 묶음 | 457.9초 |
| 8개 묶음 | 422.5초(게임 실행 중), 387.1초, 364.6초 |
| 4개 묶음, 실행기를 건너뛴 git | 407.2초, 404.8초 |

2026-11-18의 378초는 다른 테스트 262개라 직접 비교할 수 없다. 5분 목표는 이때까지 달성하지 못했다.
시간의 75%는 `test_assurance`, `test_rd`, `test_auto_review`에서 나왔다. 이 PC의 Git에는 `mingw64`가 없고 `ucrt64`가 있어
V3에 이미 있던 실행기 건너뛰기도 동작하지 않았다.

## 반복되는 git 호출 없애기 (AC-05) — 2026-12-30, base `e602a74`

Linux에서 `test_rd`의 프로세스 실행은 5,428번에서 3,828번으로 줄었다. 검토 반영 뒤 전체 1,130개는 26건이 실패했고, 실패가 있는 네 모듈을
고치기 전 코드로 다시 돌린 목록과 같다. 모두 `test_verification_shadow`, `test_readset`, `test_ci_plan`, `test_handoff_flow_cli`에 있다.
고친 뒤의 PC 시간과 Windows CI는 아직 없다.

## 검토 전에는 대표 14개만 (AC-06) — 2026-12-30

느린 세 모듈의 테스트는 83개다. Linux에서 이 83개가 git을 부르는 위치를 모두 기록하고, 그 위치를 전부 지나면서 시간이 짧은 14개를 골랐다.
14개는 43초, 83개는 278초였다. 83개를 한 프로세스에서 돌리면 대표가 빠뜨린 위치가 없는지 함께 확인하며, 통과했다.

첫 구현은 느린 테스트를 작업 실행 안에서 이어 돌렸고, 사용자의 다음 결정에 따라 대표 방식으로 바꿨다. 첫 구현의 독립 검토에서 나온 지적(그래프가 실패한 V2가
V1이 남긴 모듈을 놓칠 수 있음, 중간)은 남긴 모듈을 Task에 기록하고 승인을 막는 것으로 반영했다.

바꾼 구현도 같은 검토자가 봤다. PASS_WITH_FINDINGS 4건이다. 검토가 수정을 요청하면 남긴 모듈의 기록이 사라지던 것(중간)은 검토 전에 저장하도록,
이름을 알 수 없는 실패가 해결된 것으로 바뀌던 것(낮음~중간)과 단계 목록이 없는 Task에서 실패한 테스트를 다시 남기던 것(낮음)은 그런 때 남기지 않도록 고쳤다.
고친 것을 다시 본 검토에서 일시정지 때 실패 기록이 사라지는 새 문제(중간)와 단계 목록이 없는 Task의 수정이 실제로는 동작하지 않던 것(낮음)이 나와 둘 다 고쳤다. 마지막 확인에서 남은 낮음 1건(멈춘 작성 AI의 미완성 요약이 저장된 요약을 덮던 것)도 고쳤다.
그래프가 V1과 V2에서 모두 실패할 때의 한계(낮음, 전부터 있던 것)는 Spec에 적었다.

PC에서 `a949419`를 한 번 쟀다. 이전과 같은 선택(없어진 2개를 뺀 274개)에서 61개를 남기고 213개를 돌려 186.7초였다. 직전 CPU가 47%로 바쁜 상태였고,
`test_notify`의 테스트 1개가 실패해 통과한 실행은 아니다. 원인은 이 변경이 아니라 테스트였다. 알림 스레드를 막으려고 모든 스레드를 막았는데,
켠 지 한 시간이 넘은 Windows에서는 worker가 위키 정리를 하며 git을 부르고 그때 스레드가 필요하다. main에도 있던 문제이며 PR 44가 같은 테스트를 고쳐 그쪽 수정을 따랐다.
나머지 측정은 사용자가 PC를 쓰지 않는 밤에 한다.

PR 44의 main(`dc66793`)과 맞춘 뒤 Linux 전체 1,183개를 모듈별로 돌려 실패 없이 통과했다. 앞의 26건은 main에서 이미 고쳐졌다. 이어 PR 43의 테스트 수정 하나를 함께 넣었다.

합친 코드에서 대표 확인이 한 번 실패했다. 새 테스트가 잠금을 직접 잡은 것을 BATON의 git 호출 위치로 센 것이어서, 잠금도 부른 쪽을 위치로 세게 고쳤다. 대표 14개는 그대로다.

### GitHub Windows에서 전후 비교

사용자 동의를 받아 임시 브랜치 `claude/v1-time-measure`에서 쟀다(run 52743595934, `windows-latest`, Python 3.12, 4묶음). 기계 3대에서 각각 변경 전(`fdb427e`)과
변경 뒤(`26ef76a`)를 같은 선택으로 이어 돌렸고 모두 통과했다. PC와 성능이 달라 5분 목표의 근거로 쓰지 않는다.

| | 1 | 2 | 3 | 평균 |
|---|---|---|---|---|
| 변경 전, 276개 | 316.0초 | 290.5초 | 401.2초 | 335.9초 |
| 변경 뒤, 느린 테스트까지 274개 | 297.3초 | 268.5초 | 372.3초 | 312.7초 |
| 변경 뒤 V1, 213개 | 192.8초 | 145.9초 | 236.9초 | 191.9초 |

git 호출을 줄인 효과는 7%, 대표만 돌리는 것까지 더하면 43%다.

Windows CI(run 52746750573, `e098ceb`)에서 1,211개는 통과했지만 대표 확인이 실패했다. 줄바꿈이 변환되는 Windows에서만 지나는 git 호출 위치 2곳을
대표가 지나지 않았다. Linux에서 같은 변환을 흉내 내 같은 2곳을 재현했고, 다른 대표와 겹치는 하나를 `test_promotion_writes_a_draft_and_never_merges`로 바꿨다.
두 환경의 위치를 모두 지나며 개수는 14개 그대로다.

### 사용자 PC에서 최종 측정

`e098ceb`를 2026-12-30 밤(KST)에 쟀다. 직전 CPU는 29~44%였다.

| | 시간 | 결과 |
|---|---|---|
| 이전과 같은 선택, 213개 실행하고 61개 남김 | 161.5초, 164.0초, 149.0초 | 통과 |
| base `dc66793`의 선택, 201개 실행하고 72개 남김 | 208.1초, 207.1초 | 첫 실행 1개 실패, 둘째 통과 |
| 이전과 같은 선택, 남기지 않고 274개 | 358.7초 | 통과 |

5분 목표를 달성했다. 같은 선택의 변경 전은 444~507초였다. 실패 1개는 AI 앱이 넣은 `GIT_CEILING_DIRECTORIES`가 있으면 저장소 위치를 기억하지 않는데
테스트가 그 변수가 없다고 본 것이어서, 테스트가 그런 변수를 지우고 시작하게 고쳤다. 둘째 실행은 그 변수를 빼고 쟀다.
대표 하나를 바꾼 뒤의 PC 시간은 다시 재지 않았다. 바꾼 테스트의 시간 차이는 Linux에서 3초쯤이다.

## 완료

PR 45의 `60a215f`가 Windows CI(run 52752917455)에서 Python 3.11과 3.12 각 1,211개를 실패와 건너뜀 없이 통과했다.
사용자의 지시로 2026-12-31(KST)에 main에 병합했다(`e4c5059`). 병합한 내용은 통과한 커밋과 같다.
독립 검토 뒤에 바뀐 것은 검토자가 마지막에 짚은 한 줄 수정, 테스트, 대표 목록 하나, main과의 병합이다. 이것들은 다시 검토받지 않았다.
