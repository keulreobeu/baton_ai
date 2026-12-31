# TASK-LOUNGE-CHATS-001 · 라운지에 채팅 기록 대시보드 만들기

```toml
kind = "task"
id = "TASK-LOUNGE-CHATS-001"
status = "draft"
owner = "Claude Code"
level = 3
specs = ["docs/specs/LOUNGE-CHATS-001.md"]
plan = "docs/plans/lounge-chats.md"
adr = "docs/adr/ADR-LOUNGE-CHATS-001.md"
base = "70cfcd9"
scope = ["src/baton/chat_records.py", "src/baton/lounge_chats.py", "src/baton/lounge_server.py", "src/baton/static/lounge-chats.js", "src/baton/static/lounge-home.js", "src/baton/static/lounge-work.js", "src/baton/static/lounge.css", "src/baton/static/lounge.html", "src/baton/static/credentials.html", "tests/test_lounge_chats.py", "tests/test_lounge_work.py", "docs/specs/LOUNGE-CHATS-001.md", "docs/plans/lounge-chats.md", "docs/adr/ADR-LOUNGE-CHATS-001.md", "docs/tasks/TASK-LOUNGE-CHATS-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["LOUNGE-CHATS-001-AC-01", "LOUNGE-CHATS-001-AC-02", "LOUNGE-CHATS-001-AC-03", "LOUNGE-CHATS-001-AC-04", "LOUNGE-CHATS-001-AC-05", "LOUNGE-CHATS-001-AC-06", "LOUNGE-CHATS-001-AC-07"]
```

## Route

Route A. 대화 본문을 저장하고 AI에 보내므로 L3다. 사용자가 2026-12-31 14:00(KST)에 기능을 요청했고, AI에 읽힐 범위는 카드로 물었다. 세부 계약은 승인 전 초안이며, 구현을 먼저 해 별도 브랜치에 올린다. main 병합은 사용자가 정한다.

## 이전 작업에서 확인한 것

- 사용자의 PC에 `E:/chat-analysis`(수집기와 모은 기록), `E:/chat-dashboard`(본문 없는 통계 화면), final-pjt의 예전 위키 화면이 있다. 도구의 코드와 문서만 읽었고 대화 본문은 읽지 않았다.
- 2026-12-28에 승인된 분석 범위는 내가 쓴 글만이었다. 답변까지 보내는 것은 새 결정이 필요하다.

## 검증

- 합성 기록과 가짜 전달로만 시험했다. 실제 모델 호출은 0이다.
- Linux의 Chromium에서 가짜 기록으로 날짜 목록, 날짜 보기, 대화 보기, 분석 확인과 실행을 열어 보았다. 폭 390px에서 옆으로 넘치지 않는다.

## 남은 일

- 독립 검토, Windows CI, PC의 기록 사본으로 모으기 확인, Spec 승인.
