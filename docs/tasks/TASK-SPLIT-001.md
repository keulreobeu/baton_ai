# TASK-SPLIT-001 — 대화 나누기 추천 스킬과 Orca 플러그인

```toml
kind = "task"
id = "TASK-SPLIT-001"
status = "in_progress"
owner = "Claude Code"
level = 2
specs = ["docs/specs/SPLIT-001.md"]
scope = ["integrations/orca-split", "src/baton/bundled/baton-split", "tests/test_split_skill.py", "README.md", "docs/specs/SPLIT-001.md", "docs/tasks/TASK-SPLIT-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SPLIT-001-AC-01", "SPLIT-001-AC-02", "SPLIT-001-AC-03", "SPLIT-001-AC-04"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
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
