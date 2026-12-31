# TASK-PARALLEL-DESIGN-001 — 동시 실행 구조의 설계 초안

```toml
kind = "task"
id = "TASK-PARALLEL-DESIGN-001"
status = "verified"
owner = "Claude Code"
level = 2
specs = ["docs/specs/SDD-001.md"]
scope = ["docs/tasks/TASK-PARALLEL-DESIGN-001.md", "docs/sdd/traceability.json", "docs/specs/PARALLEL-001.md",
         "docs/adr/ADR-PARALLEL-001.md", "docs/plans/parallel-group.md"]
acs = ["SDD-001-AC-01"]

[[verification]]
command = "GitHub Actions verify.yml run 52752917455 (pull_request, headSha 60a215f): plan, offline windows-latest 3.11/3.12 official V3, gate"
result = "passed"
tests_run = 1211
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-PARALLEL-DESIGN-001.md"
acs = ["SDD-001-AC-01"]
```

2026-12-29 사용자가 PR 33 병합을 기다리는 동안 미리 할 작업을 물었고, 코디네이터가 마지막 단계인 동시 실행의 설계 초안을 배정했다.
이 Task는 설계 문서만 만든다. 코드, 시험, 기존 계약은 바꾸지 않는다. PARALLEL-001은 승인됐지만 구현되지 않았고, 이 Task가 그 AC를 검증하지 않는다.

## Route

Route A. 새 구조이고 실행과 복구 경계에 닿는다. 기준 코드는 PR 33 `068efb1`, 문서 branch의 base는 승인된 세 계약의 `92fe348`이다.

## 사용자 결정

- 2026-12-29: 결정 카드에서 "한 번 확인하고 시작"을 골랐다. AC-03이 이 방식이다. PARALLEL-001 전체의 승인은 아니다.
- 2026-12-29: 결정 카드에서 "마지막에 한 번만 승인"을 골랐다. AC-07, 11, 12가 이 방식이다. PARALLEL-001 전체의 승인은 아니다.
- 2026-12-29: 결정 카드 "동시 실행 계약(PARALLEL-001)을 승인할까요?"에서 "승인"을 골랐다. `5e7f318`의 내용과 거기 적은 기존 계약 개정을 승인한다.

## 확인과 검토 기록

- 2026-12-29 코드 대조와 가짜 AI 실행: 결과는 ADR-PARALLEL-001의 표에 있다. 모델 호출은 0이다.
- 2026-12-29 1차(Claude 하위 에이전트, 같은 모델 계열, 읽기 전용, 코드 `068efb1`, 초안 `5288103`): 승인 준비 안 됨. 차단 5건, 중요 10건, 나머지 4건을 반영했다.
  원인: 구성 Task의 개별 승인 경로, 일시 정지가 끝난 Task를 다시 실행함, 수정 뒤 검사 누락, 합치기 중 취소와 중단, 승인과 검사한 commit의 연결 누락.
  이 반영은 다시 검토받지 않았다. 의심으로 남은 것: 작업 폴더를 동시에 여러 개 만들 때 저장소 잠금 10초 대기를 넘을 수 있어 P1에서 시험한다.

## 마무리

이 Task가 만들기로 한 문서는 모두 main에 있다. PARALLEL-001을 사용자가 승인했고 구현은 [TASK-PARALLEL-001](TASK-PARALLEL-001.md)에서 한다. 남은 의심이던 저장소 잠금 대기는 그 Task의 P1에서 60초로 늘렸다.
위의 검증 기록은 문서가 저장소의 형식 검사와 전체 테스트를 통과했다는 뜻이며, 설계의 AC를 검증했다는 뜻이 아니다.
