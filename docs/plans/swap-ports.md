# PLAN-SWAP-001 — 교체 규격, AI 자동 선택, 위키 공유 메모리의 구현 순서

```toml
kind = "plan"
id = "PLAN-SWAP-001"
status = "draft"
owner = "Claude Code"
specs = ["docs/specs/SWAP-001.md", "docs/specs/SELECT-001.md", "docs/specs/WIKIMEM-001.md"]
```

PR 33 병합과 계약 승인 뒤에 시작한다. 한 줄이 PR 하나다. 세 계약 모두 L3이며 구현 Task는 승인 뒤 계약별로 만든다.

| 순서 | 내용 | 완료 기준 | 먼저 끝나야 할 것 |
|---|---|---|---|
| S1 | 현재 실행 인자·환경·프롬프트 고정 시험, 등록표, `RunRequest`, R&D까지 같은 실행 함수, 시험용 가짜 공급자에 `external_calls=False` | SWAP AC-01(생성 목록), 02, 03, 04 | PR 33 병합 |
| S2 | 이름 목록, 과금 점검, 사용량 해석을 설명서로 이동 | SWAP AC-01 전체, 04 | S1 |
| S3 | 검토 규격과 기본 검토기 | SWAP AC-05, 06 | S1 |
| S4 | 지식 검색 규격과 세 출처, 쓰지 않는 위키 읽기 | SWAP AC-07, 08, WIKIMEM AC-03, 04, 05, 10 | PR 33 병합 |
| S5 | 작성자 보고, 설정, 공통 시험, 시험용 네 번째 AI | SWAP AC-09, 10, 11 | S2, S3, S4 |
| A1 | 배정표를 직접 실행에 적용, 단계 고정 | SELECT AC-01, 02, 03 | S5 |
| A2 | 원인별 대응과 질문 | SELECT AC-04, 05, 07 | A1 |
| A3 | 작성 AI의 질문과 승인함 답변 | SELECT AC-06 | A2 |
| A4 | 결과 기록과 배정표 보고 | SELECT AC-08, 09 | A2 |
| W1 | 지식 넣기와 메모 돌려받기 | WIKIMEM AC-01, 02, 06, 07 | S5 |
| W2 | 정리 Task와 승격 | WIKIMEM AC-08, 09 | W1 |

S1이 끝나면 S2와 S3을, S1과 별개로 S4를 동시에 진행할 수 있다. S5 뒤에는 A 묶음과 W 묶음을 동시에 진행한다.
A2와 W1은 모두 `Orchestrator._run`을 고치므로 병합은 한 번에 하나씩 한다.

## 되돌리기

S1~S3은 동작을 바꾸지 않으므로 PR 단위로 되돌린다. A와 W는 Task에서 켜야 동작하며, 끄면 지금과 같다. DB 형식을 바꾸지 않고 항목만 더한다.

## 구현 전에 정할 것

- META-001 초안의 실행 배정·위임 조항과 겹치는 범위. 동시 실행 단계 전에 사용자가 이어 쓸지 정한다. 이 계획은 META-001을 바꾸지 않는다.
- SELECT-001의 원인별 대응과 WIKIMEM-001의 역할 분담은 사용자 선택을 기다린다.
