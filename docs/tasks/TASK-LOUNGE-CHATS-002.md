# TASK-LOUNGE-CHATS-002 · 라운지 없이 채팅 기록 대시보드 열기

```toml
kind = "task"
id = "TASK-LOUNGE-CHATS-002"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/LOUNGE-CHATS-001.md"]
plan = "docs/plans/lounge-chats.md"
adr = "docs/adr/ADR-LOUNGE-CHATS-001.md"
base = "13250c3"
scope = ["README.md", "src/baton/ai_delivery.py", "src/baton/private_dir.py", "src/baton/lounge_launcher.py", "src/baton/chats.py", "src/baton/chat_records.py", "src/baton/chat_dashboard.py", "src/baton/lounge_chats.py", "src/baton/lounge_server.py", "src/baton/lounge_setup.py", "src/baton/managed_cli.py", "src/baton/static", "tests/test_chats.py", "tests/test_lounge_launcher.py", "tests/test_lounge_chats.py", "docs/specs/LOUNGE-CHATS-001.md", "docs/plans/lounge-chats.md", "docs/adr/ADR-LOUNGE-CHATS-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["LOUNGE-CHATS-001-AC-05", "LOUNGE-CHATS-001-AC-07", "LOUNGE-CHATS-001-AC-08"]

[[verification]]
command = "GitHub Actions verify.yml run 53026577349 (pull_request, headSha 2ac9faf): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1749
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-LOUNGE-CHATS-002.md"
acs = ["LOUNGE-CHATS-001-AC-05", "LOUNGE-CHATS-001-AC-07", "LOUNGE-CHATS-001-AC-08"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-LOUNGE-CHATS-002.md#독립-검토"
```

## Route

Route A. 대화 본문을 다루는 화면과 AI 전달 코드의 자리를 바꾸므로 L3다. 구조는 기존 Plan과 ADR(D7, D8)이 덮는다.

## 사용자 승인

2027-01-01(KST) 사용자가 "라운지는 UI 개선 되기 전까지는 일단 베포에는 안올리도록 해야할듯?"이라고 했고, 라운지에서만 되는 기능을 설명하자 "채팅기록은 전용 대쉬보드만 넣으면 될것같아"라고 했다. 이어 "지금 결정된걸로만 배포를 우선 업데이트 해줘"라고 했다. 보내는 범위와 한도는 2026-12-31 승인 그대로다.

## 바뀐 것

- `lounge_chats.py`를 `chats.py`로, `lounge-chats.js`를 `chats.js`로 옮겼다. 함께 쓰는 모양은 `page.css`로 나눴다.
- AI 전달과 그 검사를 `lounge_setup.py`에서 `ai_delivery.py`로 그대로 옮겼다. 동작은 바꾸지 않았다.
- Claude를 껐는지는 대화를 한 폴더에서 직접 읽는다. 전에는 라운지에 연결한 프로젝트만 물었다.
- 현재 사용자 전용 폴더를 만드는 코드를 `lounge_launcher.py`에서 `private_dir.py`로 그대로 옮겼다.
- 한 PC에서 한 번에 하나만 모으고 분석한다.

## 독립 검토

구현하지 않은 Claude 하위 에이전트가 봤다. 지적 5건을 모두 고치고 시험을 넣었다.

1. 라운지가 보내지 않는 대화(지운 worktree, 옮긴 프로젝트)를 전용 화면은 보냈다. 라운지의 연결 목록을 읽기만 해서 같은 규칙을 쓴다.
2. 미리보기 뒤 다른 화면이 찾은 문제가 함께 갔다. 보여 준 문제와 이번 실행이 찾은 문제만 보낸다.
3. 기록 폴더의 권한을 좁히지 않았다. 라운지와 같은 `secure_dir`를 쓴다.
4. 홈 폴더에서 바로 한 대화의 설정을 읽지 않았다.
5. Git 없는 프로젝트의 아래 폴더에서 한 대화가 위 폴더의 설정을 따르지 않았다.

## 검증

- Linux: 채팅 시험 42개와 영향 받는 라운지 시험을 돌렸다. 라운지 시험의 실패는 Windows 전용 부분이며 바꾸기 전과 같다.
- 화면: 가짜 답으로 목록, 하루 보기, 대화 보기, 미리보기, 분석까지 눌러 봤고 390px에서 넘치지 않는다.
- 남은 것: 사용자가 처음 누르는 실제 분석.

## 완료

2027-01-01(KST) PR 65로 main에 병합했다(`932f2c7`). Windows Python 3.11과 3.12에서 각각 1749개가 통과했다(run 53026577349).
