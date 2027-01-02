# TASK-FIRST-SETUP-001 — 설치 스크립트와 첫 설정 안내

```toml
kind = "task"
id = "TASK-FIRST-SETUP-001"
status = "in_progress"
owner = "Claude Code"
level = 2
specs = ["docs/specs/FIRST-SETUP-001.md"]
scope = ["scripts/install-baton.ps1", "src/baton/setup.py", "src/baton/managed_cli.py", "src/baton/cli.py", "src/baton/routing.py", "tests/test_setup.py", "tests/test_error_help.py", "README.md", "SETUP.md", "docs/guides/first-task.md", "docs/specs/FIRST-SETUP-001.md", "docs/tasks/TASK-FIRST-SETUP-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["FIRST-SETUP-001-AC-01", "FIRST-SETUP-001-AC-02", "FIRST-SETUP-001-AC-03", "FIRST-SETUP-001-AC-04"]

[[verification]]
command = "GitHub Actions verify.yml run 53253272306 (pull_request, headSha 77ad42c): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1802
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-FIRST-SETUP-001.md"
acs = ["FIRST-SETUP-001-AC-01", "FIRST-SETUP-001-AC-02", "FIRST-SETUP-001-AC-03", "FIRST-SETUP-001-AC-04"]
```

base는 `9e0ee98`이다.

- 로그인, 스킬, 쓰기 제한은 작업을 시작할 때 쓰는 검사를 그대로 부른다. 여기서 통과하면 작업에서도 통과한다.
- `routing.py`는 지원 목록에 `models`가 없어도 빈 목록으로 읽는다. 요금제를 먼저 적고 모델을 나중에 더하기 위해서다. 모델이 없으면 배정은 지금처럼 막힌다.
- CI 계획의 크기가 경고 기준을 넘어 추적표의 CI-OPT-001-AC-12에서 보조 시험 이름 7개(`ReadsetTests`)를 뺐다. 지금 꺼 둔 기능의 시험이고 전체 테스트에서 그대로 돈다.
- 설치 스크립트는 다음 릴리스의 첨부 파일에 함께 올린다.

## Route

Route B, L2. 새 명령이지만 로그인, 과금, 스킬 승인의 규칙은 바꾸지 않고 기존 검사를 부른다.

## 검증

모델을 부르지 않는다.

- Linux의 PowerShell 7.4로 게시된 0.2.0을 실제로 내려받아 설치하고, 다시 실행해 업데이트하고, 바꾼 파일이 거절되는 것을 확인했다.
- 가짜 `claude`로 실제 터미널에서 `baton setup`을 끝까지 실행했다.
- Windows의 PowerShell 5.1은 CI가 확인한다. 사용자 PATH를 바꾸는 부분과 실제 AI 로그인 확인은 아직 Windows PC에서 해 보지 않았다.
- Linux 전체 테스트에서 실패한 것은 라운지 시험뿐이다. 그중 실행기(`test_lounge_launcher`)는 Windows 전용이라 비교하지 않았고, 나머지 16개는 base에서도 똑같이 실패했다. Windows 결과는 CI로 확인한다.
- Codex 검토(PR 72)의 지적 세 가지를 고쳤다: 스크립트가 만들지 않은 가상환경은 건드리지 않고, 첫 작업 전에도 프로젝트의 `.codex/config.toml`을 확인하고, `--check`가 상태 DB를 만들지 않는다.

## 병합

2027-01-02(KST) PR 74로 main에 병합했다(`54314ed`). Windows Python 3.11과 3.12에서 각각 1802개가 통과했다(run 53253272306). AC-01의 PATH 변경과 실제 로그인 확인을 사용자 PC에서 해 보지 않았고, 설치 스크립트 시험은 PowerShell이 없으면 건너뛰는 시험이라 아직 verified로 올리지 않는다.
