# BATON의 주요 결정과 이유

```json
{"key": "BATON-DECISIONS", "project": "baton_ai", "module": "decisions", "environment": "all", "version": "1", "kind": "guide", "risk": "low", "sources": ["docs/adr/ADR-SWAP-001.md", "docs/specs/PROVIDER-001.md", "docs/specs/REVIEW-001.md", "docs/specs/LIMIT-001.md", "docs/specs/POLICY-001.md", "docs/specs/SELECT-001.md", "docs/specs/NOTIFY-001.md", "docs/specs/WIKIMEM-001.md", "docs/designs/user-decisions.md"]}
```

## 목적 및 적용 범위

이미 정한 것을 다시 묻거나 뒤집지 않도록 사용자가 승인한 주요 결정을 모았다.

## 증상 또는 사용 상황

설계를 바꾸거나 새 계약을 쓰기 전에 읽는다.

## 원인과 미확인 사항

- 실행과 과금: 구독 로그인만 쓴다. 예상하지 못한 비용을 막기 위해서다.
- 전환: 기본은 한도, 로그인 만료, 미설치일 때만 적어 둔 순서로 넘어간다. 단계 목록을 적은 작업만 테스트 실패나 검토 지적으로도 다른 AI로 바꿀 수 있다.
- 교체 규격: 새 틀 대신 이미 있던 실행 모양을 규격으로 삼았다. 외부 코드를 불러오는 플러그인 방식은 과금 점검을 우회할 수 있어 버렸다.
- 구조의 방향: 새 기술로 바꾸는 비용이 적고 개인에 맞추기 쉬운 모듈형 구조를 우선한다.
- 지식 전달: Claude는 셸과 MCP 없이 실행하므로 AI가 직접 찾게 하지 않고 BATON이 자료에 넣어 준다.

## 실행 절차

- 교차 검토의 수정 왕복은 작업마다 최대 2회다.
- 한도 대기는 켠 작업에만 적용하고 작업마다 최대 3회, 처음 멈춘 때부터 24시간까지다.
- 강도를 고른 작업은 조건을 통과하면 사람의 승인 한 번으로 완료된다. 변경은 별도 브랜치에 커밋하고 병합은 사람이 한다.
- AI 자동 선택은 배정표에서 시작하고 실패 원인별로 대응한다. 단계 올리기는 최대 2회다.
- 확정된 지식은 위키에, 작업 중 메모는 공유 메모리에 둔다. 메모는 사람이 승인해야 위키에 올라간다.
- 승인함 알림은 프로젝트마다 한 번 켜며 기본은 꺼짐이다.

## 주의사항 및 예외

- BATON 저장소에서는 작은 변경만 승인 한 번으로 완료된다. 바뀐 파일이 모두 허용 목록에 있고, 작성하지 않은 AI의 검토와 관련 테스트(V2), SDD 검사를 통과해야 한다. 전체 테스트는 여러 변경을 모은 PR의 Windows CI가 맡는다. 나머지는 기존 증거 규칙을 따른다.
- 외부 저장소 orchestration-kit은 참고만 한다. 수정, 포크, PR을 하지 않는다.
- 계약이 승인됐다고 구현이 끝난 것은 아니다. 구현 여부는 각 Task에서 확인한다.
- 결정이 바뀌면 원본 계약을 먼저 고치고 이 문서를 다시 승인받는다.

## 검증 방법 및 결과

승인된 계약, 구조 결정 문서, 채팅에서 정한 결정의 기록에서 뽑아 원문과 대조했다.

## 관련 원본

- `docs/adr/ADR-SWAP-001.md`
- `docs/specs/PROVIDER-001.md`
- `docs/specs/REVIEW-001.md`
- `docs/specs/LIMIT-001.md`
- `docs/specs/POLICY-001.md`
- `docs/specs/SELECT-001.md`
- `docs/specs/NOTIFY-001.md`
- `docs/specs/WIKIMEM-001.md`
- `docs/designs/user-decisions.md`

## 충돌

없음

## 열린 질문

없음
