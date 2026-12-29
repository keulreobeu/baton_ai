# REVIEW-001 구현 계획

```toml
kind = "plan"
id = "PLAN-REVIEW-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/REVIEW-001.md"]
```

1. `auto_review.py`: 일회용 복사본, 검토 자료, 판정 해석.
2. `managed.py`: `review_providers` 등록 검증. `orchestrator.py`: 검사 통과 뒤 검토, 수정 왕복, 기록.
3. `cli_providers.py`, `observability.py`: 검토용 안내문과 `review` 호출 구분.
4. 가짜 공급자로 통과, 지적, 한도, 무효, 취소를 시험하고 Linux 전체 회귀와 독립 검토를 수행한다.

Windows 테스트는 2026-12-29 사용자 결정으로 문서 3개의 구현이 끝날 때까지 건너뛴다.
되돌리기: Task에서 `review_providers`를 쓰지 않으면 새 경로는 실행되지 않는다. 저장 형식 이전은 없다.
