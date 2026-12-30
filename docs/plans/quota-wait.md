# LIMIT-001 구현 계획

```toml
kind = "plan"
id = "PLAN-LIMIT-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/LIMIT-001.md"]
```

1. `quota_wait.py`: 초기화 시각 해석, 대기 판단, worker의 재개. `execution.py`, `cli_providers.py`: 보고된 오류에서 시각 전달.
2. `managed.py`: `wait_for_quota` 등록 검증, 답을 상태 변경과 함께 기록. `orchestrator.py`: 대기 기록과 재개 확인.
3. `inbox.py`, `managed_cli.py`: `baton inbox` 목록과 답.
4. 가짜 CLI와 가짜 시계로 시험하고 Linux 전체 회귀와 독립 검토를 수행한다.

Windows 테스트는 2026-12-29 사용자 결정으로 문서 3개의 구현이 끝날 때까지 건너뛴다.
되돌리기: Task에서 `wait_for_quota`를 쓰지 않으면 대기는 생기지 않는다. 저장 형식 이전은 없다.
