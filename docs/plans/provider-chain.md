# PROVIDER-001 구현 계획

```toml
kind = "plan"
id = "PLAN-PROVIDER-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/PROVIDER-001.md"]
```

1. `subscription.py`: quota-window의 과금·로그인 판정을 공용 모듈로 옮기고 Antigravity와 명확한 로그아웃 구분을 더한다.
2. `cli_providers.py`: Claude와 Antigravity 어댑터. `execution.py`: 한도 문구 분류, Codex 모델·추론 강도·환경 변수 제거.
3. `managed.py`: `execution.providers`, `continue_partial` 등록 검증. `orchestrator.py`: 전환, 이어받기, 작성자 기록.
4. 가짜 CLI로 성공·실패·전환·거부를 시험하고 전체 오프라인 회귀와 독립 검토를 수행한다.
5. 원격 Windows CI와 사용자 PC의 첫 실제 실행은 별도 확인 뒤 진행한다.

되돌리기: Task에서 `providers`를 쓰지 않으면 새 경로는 실행되지 않는다. 저장 형식 이전은 없다.
