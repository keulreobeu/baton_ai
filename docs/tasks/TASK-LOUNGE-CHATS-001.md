# TASK-LOUNGE-CHATS-001 · 라운지에 채팅 기록 대시보드 만들기

```toml
kind = "task"
id = "TASK-LOUNGE-CHATS-001"
status = "in_progress"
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

Route A. 대화 본문을 저장하고 AI에 보내므로 L3다. 사용자가 2026-12-31 14:00(KST)에 기능을 요청했고, AI에 읽힐 범위는 카드로 물었다. 승인 전에 구현을 먼저 해 별도 브랜치에 올렸다.

## 사용자 승인

2026-12-31 15시 14분(KST) 사용자가 "채팅 기록 대시보드의 설계를 승인하고 병합할까요?" 카드에서 "승인하고 병합"을 골랐다. 카드가 말한 내용은 다음과 같다: Claude 대화의 내 글과 마지막 답변만 Claude가 읽는다. PR 56이 병합되고 Windows 전체 시험을 통과하면 병합한다. 에이전트가 실제 분석을 대신 돌리는 승인은 아니다.

## 이전 작업에서 확인한 것

- 사용자의 PC에 `E:/chat-analysis`(수집기와 모은 기록), `E:/chat-dashboard`(본문 없는 통계 화면), final-pjt의 예전 위키 화면이 있다. 도구의 코드와 문서만 읽었고 대화 본문은 읽지 않았다.
- 2026-12-28에 승인된 분석 범위는 내가 쓴 글만이었다. 답변까지 보내는 것은 새 결정이 필요하다.

## 독립 검토 (2026-12-31, e919d64)

만든 쪽과 다른 Claude 하위 에이전트가 읽기 전용으로 검토했다. 모델 호출은 시험하지 않았다. 판정은 "수정 필요"였고 지적 14건을 모두 고쳤다.

| 지적 | 고친 것 |
|---|---|
| 한글 조사가 붙은 비밀값이 가려지지 않음 | 영숫자 경계로 바꾸고 형식을 더함 |
| 미리보기에 없는 글이 함께 감 | 전체 글을 보이고, 더해지는 것은 AI가 찾은 문제뿐임을 적음 |
| 옛 미리보기로 다시 보냄 | 실행이 시작되면 미리보기를 버리고 보내기 직전에 다시 비교함 |
| 폴더가 없어진 프로젝트의 Claude 끄기가 풀림 | 마지막으로 읽은 설정을 기억하고, 읽지 못하면 끈 것으로 봄 |
| 매일 실행을 꺼도 계속 보냄 | 요청마다 다시 확인함 |
| 시작 중 오류로 계속 "하는 중"이 됨 | 실패하면 대기로 되돌림 |
| 깨진 줄 하나로 한 곳 전체를 잃음 | 그 줄만 건너뜀 |
| 중간 답을 마지막 답으로 봄 | 마지막 메시지 뒤 30분을 기다리고 자동 알림 뒤의 답까지 찾음 |
| Orca로 바꿀 때 분석 표시와 연결을 잃음 | 표시와 항목을 옮기고 번호를 다시 쓰지 않음 |
| 이름이 같은 다른 폴더가 섞임, 글자 수를 적게 셈, 이어 한 대화가 두 번 셈, `-wal` 파일 | 등록된 프로젝트 이름으로 나누고, 보낼 글 그대로 세고, 메시지 번호로 겹침을 없애고, 동작을 AC-01에 적음 |

고친 뒤 PR 58에서 Codex가 다시 검토해(22d7125) 2건을 찾았고 모두 고쳤다: 설정을 한 번도 읽기 전에 폴더가 없어진 프로젝트를 켜진 것으로 봄, 매일 실행을 켜 두면 30초마다 미리보기가 무효가 됨. 고친 것마다 시험을 더했다(`tests/test_lounge_chats.py`).

## 검증

- PC의 기록 사본(e919d64, 2026-12-31): 1회 41.4초에 37,496건, 2회 0.4초에 0건. 예전 DB의 이 PC 메시지 37,498건과 서비스, 역할, 발신 구분이 같고, 빠진 2건은 사본에 없던 대화다. 예전 자료 가져오기는 2,397건, 다시 가져오면 0건. 원본 사본의 크기와 시각은 그대로다. 본문은 읽거나 출력하지 않았다.
- PC에서 고친 커밋 bfe83f8로 다시 확인했다: 메시지와 대화 수는 모두 같고, 분석 준비는 0.4초에 요청 10개다(보내지 않음). 시험 27개 중 2개가 실패해 버그를 찾았다. `C:/Users` 아래 폴더를 연결하면 등록부의 소문자 경로와 대화의 경로가 맞지 않아, Claude를 끈 프로젝트의 대화가 요청에 들어갈 수 있었다. 대소문자를 가리지 않게 고치고 시험을 더했다.
- 합성 기록과 가짜 전달로만 시험했다. 실제 모델 호출은 0이다.
- Linux의 Chromium에서 가짜 기록으로 날짜 목록, 날짜 보기, 대화 보기, 분석 확인과 실행을 열어 보았다. 폭 390px에서 옆으로 넘치지 않는다.

## 남은 일

- 이 Task의 파일은 TASK-LOUNGE-CHATS-002에서 이름을 바꿨다. Windows CI는 c41c047에서 통과했고(3.11, 3.12) PR 58로 2026-12-31 main에 병합했다(a8f563b).
- 실제 AI 분석(사용자가 처음 누른다).
