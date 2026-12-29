# TASK-SWAP-DESIGN-001 — 교체 규격과 후속 두 계약의 설계 초안

```toml
kind = "task"
id = "TASK-SWAP-DESIGN-001"
status = "in_progress"
owner = "Claude Code"
level = 2
specs = ["docs/specs/SDD-001.md"]
scope = ["docs/tasks/TASK-SWAP-DESIGN-001.md", "docs/sdd/traceability.json", "docs/specs/SWAP-001.md", "docs/specs/SELECT-001.md",
         "docs/specs/WIKIMEM-001.md", "docs/adr/ADR-SWAP-001.md", "docs/plans/swap-ports.md"]
acs = ["SDD-001-AC-01"]
```

2026-12-29 사용자가 교체 규격을 계획에 넣고 병렬 진행을 요청했다. 이 Task는 초안 문서만 만든다. 코드, 시험, 기존 계약은 바꾸지 않는다.
Spec은 모두 draft이며 이 Task가 그 AC를 승인하거나 검증하지 않는다. 구현 Task는 승인 뒤 계약별로 만든다.

## Route

Route A. 새 구조이고 과금·실행 경계에 닿는다. 기준 코드는 PR 33 `e1ebfcf`(처음에는 `1dbd412`), 문서 branch의 base는 main `f2882f1`이다.

## 사용자 결정

- 2026-12-29: AI 자동 선택은 실패 원인별로 대응한다. SELECT-001 전체의 승인은 아니다.
- 2026-12-29: 공유 메모리는 확정 지식은 위키, 작업 중 메모는 공유 메모리로 나눈다. WIKIMEM-001 전체의 승인은 아니다.

## 검토 기록

- 2026-12-29 1차(별도 에이전트, 같은 모델 계열, 읽기 전용, PR 33 `1dbd412` 코드 대조): 수정 필요. 차단 6건, 중요 8건, 축소 1건과 문구 3건을 반영했다.
  주요 원인: GMS 불확실 전송 표시 유실, 단계를 `providers`에 넣은 구조, 승인된 계약 개정 누락, 시험 수 판정, 질문 상태.
- 2026-12-29 2차(같은 검토자): 1차의 14건 중 12건 해결 확인, 남은 6건을 제안 문구대로 반영했다. 이 마지막 수정은 다시 검토받지 않았다.
  구현 착수 전에 다른 공급자의 독립 검토가 필요하다.
- 2026-12-29 기준 갱신: `1dbd412..e1ebfcf`의 코드 변경을 대조했다. 줄 번호, 5초 정리, 공급자별 사용량 합계 규칙을 반영했다. 승인 한 번으로 완료되는 규칙(POLICY-001 AC-09)은 세 초안과 충돌하지 않는다.
