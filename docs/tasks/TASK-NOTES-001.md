# TASK-NOTES-001 — 공개 리뷰를 조사해 배정에 반영하기

```toml
kind = "task"
id = "TASK-NOTES-001"
status = "in_progress"
owner = "Claude Code"
level = 2
specs = ["docs/specs/NOTES-001.md"]
scope = ["src/baton/model_notes.py", "src/baton/managed_cli.py", "src/baton/cli.py", "src/baton/lounge_open.py", "src/baton/group_split.py", "src/baton/static/lounge-session.js", "tests/test_model_notes.py", "tests/test_lounge_open.py", "tests/test_group.py", "tests/test_cli_help.py", "tests/test_error_help.py", "README.md", "skills/baton-flow/references/model-routing.md", "docs/specs/NOTES-001.md", "docs/tasks/TASK-NOTES-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["NOTES-001-AC-01", "NOTES-001-AC-02", "NOTES-001-AC-03", "NOTES-001-AC-04", "NOTES-001-AC-05", "NOTES-001-AC-06", "NOTES-001-AC-07", "NOTES-001-AC-08", "NOTES-001-AC-09", "NOTES-001-AC-10"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/tasks/TASK-NOTES-001.md"
acs = ["NOTES-001-AC-01", "NOTES-001-AC-02", "NOTES-001-AC-03", "NOTES-001-AC-04", "NOTES-001-AC-05", "NOTES-001-AC-06", "NOTES-001-AC-07", "NOTES-001-AC-08", "NOTES-001-AC-09", "NOTES-001-AC-10"]
```

착수 base는 `f06eaca`다. 사용자가 2026-12-31 13:59 KST에 설계를 보고 "승인 후 반영으로 구현"을 골랐다. main 병합은 따로 묻는다.

## Route

Route A. 새 모듈 하나와 기존 명령, 라운지 목적, 총괄 AI 입력에 더하는 L2 작업이다. 인증, 과금, 권한, 복구를 바꾸지 않는다.

## 설계에서 달라진 것

- 카드에서 판단 문장을 뺐다. 출처마다 찬성, 반대, 중립을 적고 BATON이 센다.
- 초안은 라운지 인계 파일과 같은 `.local_runtime/lounge-handoff`에 둔다. 이미 Git에 올라가지 않는 폴더다.
- 제안하는 줄은 모델 계열로 적는다. 새 버전이 나오면 배정표의 기존 규칙대로 새 버전을 쓴다. 사람이 옛 버전을 좋다고 한 때만 정확한 버전으로 고정한다.

## 검증

모두 가짜 자료로 시험하며 모델 호출과 인터넷 접속은 없다. 실제 AI의 조사 세션은 아직 해 보지 않았다.
