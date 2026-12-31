# TASK-SWAP-DESIGN-001 — 교체 규격과 후속 두 계약의 설계 초안

```toml
kind = "task"
id = "TASK-SWAP-DESIGN-001"
status = "verified"
owner = "Claude Code"
level = 2
specs = ["docs/specs/SDD-001.md"]
scope = ["docs/tasks/TASK-SWAP-DESIGN-001.md", "docs/sdd/traceability.json", "docs/specs/SWAP-001.md", "docs/specs/SELECT-001.md",
         "docs/specs/WIKIMEM-001.md", "docs/adr/ADR-SWAP-001.md", "docs/plans/swap-ports.md"]
acs = ["SDD-001-AC-01"]

[[verification]]
command = "GitHub Actions verify.yml run 52752917455 (pull_request, headSha 60a215f): plan, offline windows-latest 3.11/3.12 official V3, gate"
result = "passed"
tests_run = 1211
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-SWAP-DESIGN-001.md"
acs = ["SDD-001-AC-01"]
```

2026-12-29 사용자가 교체 규격을 계획에 넣고 병렬 진행을 요청했다. 이 Task는 설계 문서만 만든다. 코드, 시험, 기존 계약은 바꾸지 않는다.
세 Spec은 사용자가 승인했지만 구현되지 않았으며, 이 Task가 그 AC를 검증하지 않는다. 구현 Task는 PR 33 병합 뒤 계약별로 만든다.

## Route

Route A. 새 구조이고 과금·실행 경계에 닿는다. 기준 코드는 PR 33 `e1ebfcf`(처음에는 `1dbd412`), 문서 branch의 base는 main `f2882f1`이다.

## 사용자 결정

- 2026-12-29: AI 자동 선택은 실패 원인별로 대응한다. SELECT-001 전체의 승인은 아니다.
- 2026-12-29: 공유 메모리는 확정 지식은 위키, 작업 중 메모는 공유 메모리로 나눈다. WIKIMEM-001 전체의 승인은 아니다.
- 2026-12-29: 결정 카드에서 "세 계약 모두 승인"을 골랐다. SWAP-001, SELECT-001, WIKIMEM-001의 `bca74f5` 내용과 SELECT-001에 적은 기존 계약 개정을 승인한다.
  세 계약이 근거로 삼는 ADR-SWAP-001도 이에 따라 accepted로 바꿨다. 구현은 PR 33 병합 뒤에 시작한다.

## 검토 기록

- 2026-12-29 1차(별도 에이전트, 같은 모델 계열, 읽기 전용, PR 33 `1dbd412` 코드 대조): 수정 필요. 차단 6건, 중요 8건, 축소 1건과 문구 3건을 반영했다.
  주요 원인: GMS 불확실 전송 표시 유실, 단계를 `providers`에 넣은 구조, 승인된 계약 개정 누락, 시험 수 판정, 질문 상태.
- 2026-12-29 2차(같은 검토자): 1차의 14건 중 12건 해결 확인, 남은 6건을 제안 문구대로 반영했다. 이 마지막 수정은 다시 검토받지 않았다.
  구현 착수 전에 다른 공급자의 독립 검토가 필요하다.
- 2026-12-29 기준 갱신: `1dbd412..e1ebfcf`의 코드 변경을 대조했다. 줄 번호, 5초 정리, 공급자별 사용량 합계 규칙을 반영했다. 승인 한 번으로 완료되는 규칙(POLICY-001 AC-09)은 세 초안과 충돌하지 않는다.
- 2026-12-29 3차(Codex CLI 0.180.0, `gpt-6.2-sol`, 구독 로그인, 읽기 전용 1회, 코드 `e1ebfcf`, 초안 `587a5d9`): 승인 준비 안 됨. 차단 5건, 중요 7건을 코드와 대조해 모두 반영했다.
  원인: GMS 과금 경계, 위키 게시 무효화, 메모 작성자 신뢰, 질문 우회 경로, 단계의 속도 누락, 한도 탐색 위치, 횟수 정의, 실패 분류.
- 2026-12-29 4차(Claude 하위 에이전트, 읽기 전용, 3차 반영분만): 단계 저장 시점, 필수 시험 누락의 뜻, 꺼진 GMS의 점검 답, 답변 보존, 건너뛸 단계가 없을 때의 5건을 반영했다. 이 마지막 반영은 재검토하지 않았다.

## 마무리

이 Task가 만들기로 한 문서는 모두 main에 있다. 세 계약을 사용자가 승인했고 구현은 [TASK-SWAP-001](TASK-SWAP-001.md), [TASK-SELECT-001](TASK-SELECT-001.md), [TASK-WIKIMEM-001](TASK-WIKIMEM-001.md)에서 했다.
위의 검증 기록은 문서가 저장소의 형식 검사와 전체 테스트를 통과했다는 뜻이며, 설계의 AC를 검증했다는 뜻이 아니다.
