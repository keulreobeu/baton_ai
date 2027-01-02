# TASK-RELEASE-002 — 라운지를 뺀 0.3.0 배포 준비

```toml
kind = "task"
id = "TASK-RELEASE-002"
status = "verified"
owner = "Claude Code"
level = 2
specs = ["docs/specs/RELEASE-001.md"]
scope = ["pyproject.toml", "src/baton/__init__.py", "README.md", "SETUP.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["RELEASE-001-AC-01", "RELEASE-001-AC-02", "RELEASE-001-AC-03"]

[[verification]]
command = "GitHub Actions verify.yml run 53281871305 (pull_request, headSha 8ddd380): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1813
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-RELEASE-002.md"
acs = ["RELEASE-001-AC-01", "RELEASE-001-AC-02", "RELEASE-001-AC-03"]
```

2027-01-02 14:04(KST) 사용자가 "1.0말고 그냥 0.3으로 할까 암튼 이대로 진행해"라고 했고, 18:25(KST) 카드에서 "두 가지 고치고 0.3 준비"를 골랐다.
두 가지는 묶음의 마지막 검토에 지적이 남아도 통과로 보이는 것과 검토만 다시 시킬 방법이 없는 것이다. 수정은 별도 Task에서 하고 이 브랜치에 합쳐 전체 테스트를 한 번만 돌린다. main 병합과 게시는 따로 묻는다. 착수 base는 `53bd24d`이다.

## Route

Route B, L2. 버전과 안내를 맞추고 배포본을 시험한다. 배포본에 넣고 빼는 규칙(RELEASE-001)은 바꾸지 않는다.

## 하는 일

- 버전을 0.3.0으로 올린다. README와 SETUP에서 이전 버전에만 맞던 설명과, 실제 AI로 이미 확인한 기능을 확인하지 않았다고 적은 곳을 고친다.
- PR 65, 74, 75로 병합하고 Windows 전체 테스트를 통과한 Task 14개의 결과를 적는다. 13개는 verified로 올리고, PC 확인이 남은 TASK-FIRST-SETUP-001은 그대로 둔다.
- 게시된 0.1.0과 0.2.0에서 0.3.0으로 올리는 시험을 한다.
- 게시할 파일은 wheel, `SHA256SUMS`, `install-baton.ps1`이다. 병합된 커밋에서 만든다. sdist는 라운지가 들어 있어 올리지 않는다.

## 완료

2027-01-02(KST) PR 76으로 main에 병합했다(`e7c18df`). Windows Python 3.11과 3.12에서 각각 1813개가 통과했다(run 53281871305). 그 커밋에 사용자가 0.3.0을 게시했고, 게시된 파일을 다시 받아 준비한 파일과 같은지와 설치를 확인했다(Linux). 사용자 PC(Windows, PowerShell 5.1)에서도 게시된 스크립트로 새로 설치했다.
