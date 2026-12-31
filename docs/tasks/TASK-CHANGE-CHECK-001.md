# TASK-CHANGE-CHECK-001 — 작업 전 기록 비교와 깨끗한 폴더 테스트

```toml
kind = "task"
id = "TASK-CHANGE-CHECK-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/CHANGE-CHECK-001.md"]
plan = "docs/plans/change-check.md"
adr = "docs/adr/ADR-CHANGE-CHECK-001.md"
scope = ["src/baton/untouched.py", "src/baton/orchestrator.py", "src/baton/runtime.py", "src/baton/static", "tests", "docs/tasks", "docs/specs/CHANGE-CHECK-001.md", "docs/plans/change-check.md", "docs/adr/ADR-CHANGE-CHECK-001.md", "docs/sdd/traceability.json"]
acs = ["CHANGE-CHECK-001-AC-01", "CHANGE-CHECK-001-AC-02", "CHANGE-CHECK-001-AC-03", "CHANGE-CHECK-001-AC-04"]

[[verification]]
command = "GitHub Actions verify.yml (pull_request): offline windows-latest 3.11/3.12 official V3"
result = "not_run"
evidence = "docs/tasks/TASK-CHANGE-CHECK-001.md"
acs = ["CHANGE-CHECK-001-AC-01", "CHANGE-CHECK-001-AC-02", "CHANGE-CHECK-001-AC-03", "CHANGE-CHECK-001-AC-04"]

[independent_review]
result = "not_run"
evidence = "docs/tasks/TASK-CHANGE-CHECK-001.md"
```

2026-12-31(KST) 사용자가 카드에서 "세 겹 모두 만들기"를 골랐다. 이 Task는 앞의 두 겹이다. 셋째 겹인 쓰기 제한 실행은 PC에서 시험한 뒤 별도 Task로 한다. 착수 base는 `e60c4d5`다.
V1을 1분으로 줄인 브랜치와는 별개다.

## Route

Route A, L3. AI의 변경을 받아들이는 안전 검사와 테스트를 돌리는 자리를 바꾸므로 독립 검토를 받는다. 병합은 사용자에게 따로 묻는다.

## 달라지는 것

- 작성자 폴더에서만 통과하는 테스트(예: 남긴 Python 캐시 덕분에 통과)는 이제 모든 강도에서 첫 검증부터 실패한다. 전에는 `strict`의 새 폴더 확인에서야 드러났다.
- 테스트 결과에 나오는 새 폴더의 경로는 작성자 폴더의 경로로 바꿔 적는다.

## 남은 일

독립 검토, Windows 전체 테스트, 사용자 PC의 V1·V2·V3 시간 전후 비교.
