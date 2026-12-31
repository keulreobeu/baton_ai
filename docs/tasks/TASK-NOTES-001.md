# TASK-NOTES-001 — 공개 리뷰를 조사해 배정에 반영하기

```toml
kind = "task"
id = "TASK-NOTES-001"
status = "in_progress"
owner = "Claude Code"
level = 2
specs = ["docs/specs/NOTES-001.md"]
scope = ["src/baton/model_notes.py", "src/baton/managed_cli.py", "src/baton/cli.py", "src/baton/lounge_open.py", "src/baton/group_split.py", "src/baton/static/lounge-session.js", "tests/test_model_notes.py", "tests/test_lounge_open.py", "tests/test_lounge_work.py", "tests/test_group.py", "tests/test_cli_help.py", "tests/test_error_help.py", "README.md", "docs/specs/NOTES-001.md", "docs/tasks/TASK-NOTES-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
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

## 독립 검토

작성에 참여하지 않은 하위 에이전트가 읽기 전용으로 `e617fc5`를 봤다. 판정은 PASS_WITH_FINDINGS(P2 4건, P3 7건)이고 11건을 모두 고쳤다.
P2는 검토 역할에 쓸 수 없는 줄을 제안함, 한도에 걸린 지금 모델의 평가와 기록을 놓침, 총괄 AI에게 승인하지 않은 모델의 단점을 전함, 단점 문장이 묶음을 멈출 수 있음이다.
검토자는 작성자와 같은 회사의 모델이다. 이종 모델 검토는 아니다. 고친 내용을 다시 검토받지는 않았다.

## 검증

모두 가짜 자료로 시험하며 모델 호출과 인터넷 접속은 없다. 실제 AI의 조사 세션은 아직 해 보지 않았다.

Linux 전체 실행에서 1,601개 가운데 1,590개가 돌았고 실패가 있었다.

- 스킬 묶음의 무결성 시험은 이 작업이 `model-routing.md`를 고친 탓이라 그 수정을 되돌렸고 통과했다.
- 라운지의 실행 아이콘, 알림, 폴더 시험은 Windows 기능이 필요하다. 실패한 시험만 `70cfcd9`에서 따로 돌려 같은 실패를 확인했다.
- 여러 프로세스를 띄우는 시험 3개(`test_harness`, `test_harness_gateway`, `test_managed_harness`)는 전체 실행에서만 실패했고 따로 돌리면 이전 코드와 이 후보 모두 통과했다.

Windows CI(실행 52907606813, `c97c0e2`)는 Python 3.11과 3.12에서 각각 1,602개를 건너뜀 없이 통과했고 Codex 검토는 지적이 없었다.
사용자가 2026-12-31 15:14 KST에 "Codex 검토 뒤 병합"을 골랐다. 그 사이 PR 56이 먼저 병합되어 합쳤고, 합친 커밋의 Windows CI를 다시 통과한 뒤 병합한다.
