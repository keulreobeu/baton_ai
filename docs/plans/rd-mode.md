# RD-001 구현 계획

```toml
kind = "plan"
id = "PLAN-RD-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/RD-001.md"]
```

1. `rd.py`: 등록 검증, 저장, 평가 실행, 제안과 반박, 판정, 상한, 승인함 답, 초안 저장.
2. `auto_review.py`: 복사본 만들기와 자료 누락 검사를 R&D 모드에서도 쓰도록 나눈다. 동작은 바꾸지 않는다.
3. `managed_cli.py`: `baton rd`와 `baton inbox --experiment`. `orchestrator.py`: worker가 실험을 하나씩 진행.
4. 가짜 공급자와 작은 실제 평가 스크립트로 시험하고 Linux 전체 회귀와 독립 검토를 수행한다.

Windows 테스트는 2026-12-29 사용자 결정으로 문서 3개의 구현이 끝날 때까지 건너뛴다.
되돌리기: 실험을 등록하지 않으면 새 경로는 실행되지 않는다. 같은 로컬 DB에 `rd_` 테이블 3개만 더한다.
