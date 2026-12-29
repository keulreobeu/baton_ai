# POLICY-001 구현 계획

```toml
kind = "plan"
id = "PLAN-POLICY-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/POLICY-001.md"]
```

1. `assurance.py`: 강도 등록 규칙, 올리기, 승인 조건, 권고. `managed.py`와 `inbox.py`가 쓴다.
2. `orchestrator.py`: 새 폴더 확인과, `validate`에서 빠진 검토를 다시 받는 경로.
3. `dashboard.py`와 정적 파일: 읽기용 상태와 승인함 답. `http_helpers.py`로 로컬 화면의 공통 요청 검사를 옮겨 기존 설정 화면과 함께 쓴다.
4. `observability.py`, `rd.py`: CLI가 적어 준 토큰 합산.
5. 가짜 공급자와 실제 로컬 HTTP로 시험하고 Linux 전체 회귀와 독립 검토를 수행한다.

Windows 테스트는 2026-12-29 사용자 결정으로 문서 3개의 구현이 끝날 때까지 건너뛴다.
되돌리기: `assurance`를 적지 않고 `dashboard`를 실행하지 않으면 새 경로는 실행되지 않는다. DB 구조는 바뀌지 않는다.
