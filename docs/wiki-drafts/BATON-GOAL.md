# BATON의 목표와 범위

```json
{"key": "BATON-GOAL", "project": "baton_ai", "module": "goal", "environment": "all", "version": "1", "kind": "guide", "risk": "low", "sources": ["docs/specs/PROVIDER-001.md", "docs/specs/REVIEW-001.md", "docs/specs/LIMIT-001.md", "docs/specs/RD-001.md", "docs/specs/POLICY-001.md", "docs/specs/SELECT-001.md"]}
```

## 목적 및 적용 범위

BATON이 무엇을 위한 도구이고 어디까지 하는지 처음 보는 AI와 사람에게 알려 준다.

BATON은 AI나 PC를 바꿔도 작업을 이어 갈 수 있게 작업 범위, 검증 결과, 다음 행동을 기록한다. 작업 하나를 사용자의 구독 로그인으로 Claude Code, Codex, Antigravity가 이어서 수행한다.

## 증상 또는 사용 상황

새 기능을 제안하거나, 어떤 요청이 BATON의 범위인지 판단할 때 읽는다.

## 원인과 미확인 사항

AI마다 사용 한도와 로그인이 따로라 한 AI가 멈추면 작업도 멈춘다. 같은 AI가 만들고 확인하면 놓치는 문제도 있다. 그래서 순서대로 넘기고, 다른 AI가 검토하고, 결정은 사람이 한다.

## 실행 절차

- 직접 실행: 목록에 적힌 순서로 AI를 바꿔 가며 작업한다.
- 자동 교차 검토: 작성하지 않은 AI가 읽기 전용으로 검토한다.
- 한도 대기와 승인함: 대기를 켠 작업은 목록의 모든 AI가 한도에 걸리면 기다리고, 실행 중인 worker가 이어서 한다. 단계 목록을 적은 작업은 지금 확정된 단계의 AI와 그 뒤에 남은 AI만 본다. 사람이 정할 일은 승인함에 모은다.
- R&D 모드: 테스트로 정답이 정해지지 않는 일은 숫자 지표로 반복 실험한다.
- 검증 강도와 관제 화면: 작업마다 빠름, 표준, 엄격 중에서 고르고 진행 상황을 본다.

## 주의사항 및 예외

- 병합과 push는 사람이 직접 한다. AI의 통과 판정은 승인이 아니다.
- 구독이 아닌 과금 경로가 보이면 실행하지 않는다.
- 지금 어디까지 만들었는지는 이 문서에 적지 않는다. `docs/tasks/current.md`와 각 Task를 본다.

## 검증 방법 및 결과

승인된 여섯 계약의 본문과 대조해 요약했다. 자세한 조건은 원본이 우선한다.

## 관련 원본

- `docs/specs/PROVIDER-001.md`
- `docs/specs/REVIEW-001.md`
- `docs/specs/LIMIT-001.md`
- `docs/specs/RD-001.md`
- `docs/specs/POLICY-001.md`
- `docs/specs/SELECT-001.md`

## 충돌

없음

## 열린 질문

없음
