# LOUNGE-CHATS-001 구현 계획

```toml
kind = "plan"
id = "PLAN-LOUNGE-CHATS-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/LOUNGE-CHATS-001.md"]
```

1. `chat_records.py`: 네 가지 기록을 읽고 가리고 발신을 나눈다. 사용자의 수집기에서 옮기고 토큰 집계는 뺀다.
2. `lounge_chats.py`: 저장, 분석할 것 고르기, 요청과 답 검사, 매일 실행.
3. `lounge_server.py`에 경로를, `lounge.html`과 `lounge-chats.js`에 화면을 더한다. 홈에는 타일과 스케줄 한 줄을 더한다.
4. 합성 기록으로 시험하고, 사용자가 모아 둔 원본 사본에서 수만 비교한다.
5. 독립 검토와 Windows CI 뒤 PC의 라운지에서 모으기를 확인한다.

6. 라운지 없는 배포본을 위해 `chats.py`, `chat_dashboard.py`, `ai_delivery.py`로 나누고 `baton chats`로 연다(TASK-LOUNGE-CHATS-002).

되돌리기: 커밋을 되돌리고 `chats.sqlite3`를 지운다. 다른 라운지 자료는 이 파일을 쓰지 않는다.
