# RESEARCH-AUTO-001 구현 계획

```toml
kind = "plan"
id = "PLAN-RESEARCH-AUTO-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/RESEARCH-AUTO-001.md"]
```

1. `research_weekly.py`: 저장소 복사, 질문 받기, 질문 검사, 조사, 맞춰 보기, 기록.
2. `managed_cli.py`에 `baton research ask | go | skip | show`를, `cli.py`에 오류 설명을 더한다.
3. 프로세스 경계만 가짜로 바꿔 시험한다. 모델 호출은 없다.
4. 독립 검토와 Windows CI.
5. 사용자가 승인하면 PC에서 한 번 실제로 돌려 한도와 질문의 질을 본다. 예약은 사용자가 등록한다.

되돌리기: 커밋을 되돌린다. 남은 기록은 `.local_runtime/research/weekly/`뿐이고 다른 기능은 읽지 않는다.
