# TASK-SPLIT-001 — 대화 나누기 추천 스킬과 Orca 플러그인

```toml
kind = "task"
id = "TASK-SPLIT-001"
status = "verified"
owner = "Claude Code"
level = 2
specs = ["docs/specs/SPLIT-001.md"]
scope = ["integrations/orca-split", "src/baton/bundled/baton-split", "tests/test_split_skill.py", "README.md", "docs/specs/SPLIT-001.md", "docs/tasks/TASK-SPLIT-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SPLIT-001-AC-01", "SPLIT-001-AC-02", "SPLIT-001-AC-03", "SPLIT-001-AC-04"]

[[verification]]
command = "GitHub Actions verify.yml run 53253272306 (pull_request, headSha 77ad42c): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1802
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-SPLIT-001.md"
acs = ["SPLIT-001-AC-01", "SPLIT-001-AC-02", "SPLIT-001-AC-03", "SPLIT-001-AC-04"]
```

base는 `932f2c7`이다.

- AGENTS.md가 아니라 스킬로 만들었다. 대화는 여러 프로젝트에서 하고, AGENTS.md에 적으면 BATON 작업을 하는 워커에게도 적용된다.
- 추천은 파일로 넘긴다. Orca가 플러그인의 MCP 서버에 플러그인 폴더의 위치를 알려 주지 않고, 파일은 모든 AI가 쓸 수 있다.
- 파일을 지켜보지 않고 Orca가 AI의 상태 변화를 알릴 때만 읽는다. 어느 대화의 추천인지도 이때 알 수 있다.
- 플러그인의 워커는 형식 없는 `.mjs`다. Windows CI의 Node로 Orca 없이 시험하기 위해서다.
- CI 계획의 크기가 경고 기준에 닿아 추적표에서 LOUNGE-CHATS-001의 보조 시험 이름 두 개(AC-01, AC-07)를 뺐다. 시험은 그대로 돈다.

## Route

Route B, L2. 새 기능이지만 BATON의 실행, 인증, 과금, 승인, 복구를 바꾸지 않는다. 플러그인의 권한은 Orca가 사람에게 묻고, AI는 사람이 버튼을 눌러야 시작한다.

## 검증

모델을 부르지 않는다.

- Linux 컨테이너의 실제 Orca 1.4.322에 플러그인을 올리고, Claude Code 대신 인자를 보여 주고 Orca가 설치한 훅을 부르는 가짜 프로그램을 썼다. 추천 파일을 쓰고 멈추면 패널에 나타났고, 인계는 첫 메시지가 전달됐고, 포크는 `--resume ... --fork-session`으로 열렸고, 여기서 계속은 원래 대화에 적혔다.
- 처음에 가짜 프로그램이 입력칸을 흉내 내지 않았을 때는 Orca가 첫 메시지를 전달하지 못했다. 그래서 넘긴 글을 파일로도 남긴다.
- PC 알림이 화면에 뜨는 것, Windows의 Orca, 실제 AI가 주제 변화를 알아채고 추천하는 것은 아직 확인하지 않았다.
- 플러그인의 `src/split.test.tsx`는 Orca가 있어야 돌아서 CI에 넣지 않았다. Orca 1.4.322의 시험 도구로 4개가 통과했다.
- Codex 검토(PR 68): 닫힌 대화가 남긴 추천이 다음에 멈춘 대화에 붙던 것을 고쳤다. 실제 Orca에서 다시 확인했다: AI가 자기 `ORCA_TERMINAL_HANDLE`로 쓴 추천은 그 대화에 붙고, 닫힌 대화의 추천은 버려진다.

## 추천 벤치마크 (2027-01-02)

사용자가 예전 싸피레이스 대화로 재 달라고 했고, 설명을 고쳐 다시 재는 것도 승인했다. Opus 5.6을 구독으로 81번씩 두 번 불렀다.

| 상황 | 횟수 | 고치기 전 추천 | 고친 뒤 추천 |
| --- | --- | --- | --- |
| 다른 주제로 넘어감(인계) | 14 | 4 | 9 |
| 같은 목표를 다른 방법으로(포크) | 6 | 2 | 3 |
| 추천하면 안 됨 | 49 | 0 | 0 |
| 애매해서 점수에서 뺌 | 12 | 0 | 0 |

- 고치기 전에는 놓친 14번 모두 스킬을 열지 않고 바로 일을 시작했다. 그래서 본문은 두고 `description`만 고쳤다: 파일을 찾거나 명령을 실행하기 전에 먼저 열고, 한 줄짜리 부탁과 별도 실험도 포함한다.
- 고친 뒤 인계 14번 중 12번 스킬을 열었다. 세 번은 열고도 추천하지 않았다. 하나는 글에 "전용 세션"이라고 적혀 있어서, 하나는 짧은 일로 봐서였고, 하나는 이유를 말하지 않았다. 채팅 백업 부탁은 두 번 모두 열지 않았다.
- 방법: 실제 대화의 최근 30번(사용자 글과 그 앞의 마지막 답변)을 이어받은 대화로 만들고 다음 글을 보냈다. 스킬 말고 다른 도구는 훅으로 막았다. 정답표는 첫 실행 전에 고정했고 두 번째에도 그대로 썼다.
- 한계: 정답은 Claude가 정했고 사용자가 확인하지 않았다. 놓친 글을 본 뒤 설명을 고치고 같은 글로 다시 재서, 새 대화에서는 더 낮을 수 있다. 포크는 6개뿐이고 상황마다 한 번씩만 돌렸다. 인계는 다른 대화의 첫 글 7개를 두 곳씩 끼워 넣은 것이라 실제로 있던 전환이 아니다. Codex, Antigravity, Orca 안에서의 추천은 재지 않았다.
- 대화 본문은 저장소에 넣지 않는다.

## 완료

PR 68과 69로 main에 병합했다. Windows 전체 테스트는 두 변경을 담은 PR 74에서 확인했다. Windows Python 3.11과 3.12에서 각각 1802개가 통과했다(run 53253272306).
