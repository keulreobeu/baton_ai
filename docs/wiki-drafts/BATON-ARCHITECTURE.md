# BATON의 구조와 저장 위치

```json
{"key": "BATON-ARCHITECTURE", "project": "baton_ai", "module": "architecture", "environment": "all", "version": "1", "kind": "guide", "risk": "low", "sources": ["docs/adr/ADR-SWAP-001.md", "docs/specs/SWAP-001.md", "docs/specs/MEMORY-001.md", "docs/specs/WIKIMEM-001.md"]}
```

## 목적 및 적용 범위

BATON 코드를 고치기 전에 어떤 부분이 무엇을 맡고 무엇을 어디에 저장하는지 알려 준다.

## 증상 또는 사용 상황

AI, 검토기, 지식 검색을 더하거나 바꿀 때, 또는 어디에 기록할지 정할 때 읽는다.

## 원인과 미확인 사항

외부 도구를 바꿀 때마다 여러 파일을 고치면 과금 차단 같은 안전 규칙이 빠질 수 있다. 그래서 바뀌는 부분은 규격 뒤에 두고 안전 규칙은 핵심에 둔다.

## 실행 절차

- AI 실행: `src/baton/providers.py`의 등록표에 AI마다 능력, 점검, 사용량 해석을 적는다. 점검을 통과한 결과로만 실행할 수 있다.
- 검토: 검토기는 자료와 실행 함수만 받는다. 복사본, 비밀값 검사, 작성자 제외, 판정 확인은 핵심이 맡는다.
- 지식 검색: 공유 메모리, 위키, R&D 이력, 저장소 문서를 함께 찾고 아무것도 바꾸지 않는다.
- 작업 흐름: `src/baton/orchestrator.py`가 작성, 검사, 검토, 종료를 진행하고 `src/baton/managed.py`가 상태를 저장한다.

저장 위치는 다음과 같다.

- 확정된 결정, 절차, 해결법: BATON 위키
- 작업 중 메모와 미확정 사실: 공유 메모리
- 실험 원본: R&D 이력
- 진행 상황: Task와 HANDOFF
- 계약: `docs/specs`, 구조를 정한 이유: `docs/adr`

## 주의사항 및 예외

- 외부 코드를 설정으로 불러오지 않는다. 새 AI는 코드 변경과 시험을 거쳐 등록표에 더한다.
- 위키는 원래 저장소 폴더에서만 쓴다. 다른 작업 폴더는 읽기만 한다.
- 메모는 누가 적었든 확인되지 않은 자료다. 위키에는 사람이 승인한 것만 올린다.

## 검증 방법 및 결과

승인된 계약과 구조 결정 문서를 대조하고, 적은 파일이 저장소에 있는 것을 확인했다.

## 관련 원본

- `docs/adr/ADR-SWAP-001.md`
- `docs/specs/SWAP-001.md`
- `docs/specs/MEMORY-001.md`
- `docs/specs/WIKIMEM-001.md`

## 충돌

없음

## 열린 질문

없음
