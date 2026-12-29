# TASK-VERIFY-LITE-001 — 구현 전 문서 검토 상한과 V1 나눠 돌리기

```toml
kind = "task"
id = "TASK-VERIFY-LITE-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/VERIFY-LITE-001.md"]
plan = "docs/plans/verify-lite.md"
adr = "docs/adr/ADR-VERIFY-LITE-001.md"
scope = ["src/baton/orchestrator.py", "scripts/check_sdd.py", "scripts/spec_kit_map.py", "docs/specs/CI-VTIER-001.md", "tests/test_managed_harness.py", "tests/test_sdd.py", "tests/test_adapt_docs.py", "docs/sdd.md", "docs/templates/task.md", "docs/specs/VERIFY-LITE-001.md", "docs/plans/verify-lite.md", "docs/adr/ADR-VERIFY-LITE-001.md", "docs/tasks/TASK-VERIFY-LITE-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["VERIFY-LITE-001-AC-01", "VERIFY-LITE-001-AC-02", "VERIFY-LITE-001-AC-03", "VERIFY-LITE-001-AC-04"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/tasks/TASK-VERIFY-LITE-001.md"
acs = ["VERIFY-LITE-001-AC-01", "VERIFY-LITE-001-AC-02", "VERIFY-LITE-001-AC-03", "VERIFY-LITE-001-AC-04"]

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

## 남은 일

PR 33 병합 뒤 Windows CI와 사용자 PC의 V1 재측정. 둘 다 끝나기 전에는 verified로 올리지 않는다.
