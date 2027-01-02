# TASK-UPGRADE-001 — Windows 설치와 업데이트 확인

```toml
kind = "task"
id = "TASK-UPGRADE-001"
status = "verified"
owner = "Claude Code"
level = 2
specs = ["docs/specs/UPGRADE-001.md"]
scope = ["scripts/qualify_upgrade.py", "scripts/install_flow_skill.py", "src/baton/__main__.py", "src/baton/skills.py", "src/baton/skills_cli.py", "src/baton/cli.py", "tests/test_upgrade.py", "tests/test_lounge_setup.py", "src/baton/static/lounge.html", "README.md", "SETUP.md", "docs/specs/UPGRADE-001.md", "docs/tasks/TASK-UPGRADE-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["UPGRADE-001-AC-01", "UPGRADE-001-AC-02", "UPGRADE-001-AC-03", "UPGRADE-001-AC-04"]

[[verification]]
command = "GitHub Actions verify.yml run 53253272306 (pull_request, headSha 77ad42c): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1802
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-UPGRADE-001.md"
acs = ["UPGRADE-001-AC-01", "UPGRADE-001-AC-02", "UPGRADE-001-AC-03", "UPGRADE-001-AC-04"]
```

착수 base는 `9e0ee98`이다.

## Route

Route B. 게시된 wheel로 재현한 문제만 고치는 L2 작업이다. 승인 없이 인정하는 스킬은 지금처럼 이 버전에 들어 있는 것뿐이라 스킬 승인 규칙은 바뀌지 않는다.

## 시험

`scripts/qualify_upgrade.py`는 게시된 wheel을 새 가상환경에 설치해 실제 명령으로 기록을 만들고, 새 버전으로 올린 뒤 모든 데이터베이스의 행을 비교하고 하던 작업을 이어 한다.
만드는 기록은 승인해서 커밋한 작업, 승인을 기다리는 작업, 준비, 일시 정지, 실패한 작업, 0.1.0의 GMS 작업, 자동 커밋과 사용량 창 설정, 공유 메모리, 위키, 알림과 개인 설정, `baton-flow` 스킬, API 보관함의 가짜 키다.
사용자 폴더는 한글과 공백이 든 새 임시 폴더이고, 출력은 한국어 Windows의 cp949로 읽는다. 모델 호출은 없다.
`--vault`는 그 컴퓨터의 진짜 키 저장소를 쓰므로 버리는 컴퓨터(CI)에서만 켠다.

```powershell
python -X utf8 scripts/qualify_upgrade.py baton_ai-0.1.0-py3-none-any.whl baton_ai-0.2.0-py3-none-any.whl
```

## 찾아서 고친 것

- 0.1.0이 설치한 `baton-flow`가 새 배포본과 달라 모든 작업이 `skills_not_approved`로 멈추고, 설치 프로그램을 다시 실행해도 `skill_conflict`로 끝났다. 손대지 않은 옛 스킬은 `baton skills update`로 바꾼다.
- 출력이 창이 아니면 Windows는 코드 페이지를 쓴다. 답에 이모지처럼 그 표에 없는 문자가 있으면 작업을 등록하고도 `invalid_input_or_storage`로 끝났다. AI가 명령을 실행할 때 늘 이 경우다.
- `baton-flow`를 Git에 올린 프로젝트는 Git for Windows의 기본 설정이 작업 폴더에서 줄바꿈을 바꿔 작업이 시작되지 않았다.

- 독립 검토에서 나온 두 가지: 스킬을 바꾸는 사이 다른 프로그램이 같은 자리에 폴더를 만들면 이전 스킬이 지워질 수 있었고, 옛 사본을 지우지 못하면 그 사본이 스킬로 보여 AI 시작이 막혔다. 이제 이전 스킬은 새 스킬이 자리 잡은 뒤에만 지우고, 사본은 스킬 폴더 밖에 둔다.

## 결과

- 2027-01-02, windows-latest, Python 3.11과 3.14, 커밋 `4daba35`: 0.1.0과 0.2.0 모두 새 버전으로 올린 뒤 기록이 그대로였고 승인과 남은 작업이 이어졌다. API 보관함의 키도 읽혔다. 임시 워크플로로 네 번을 나눠 돌렸고 그 워크플로는 지웠다.
- Windows에서 `baton chats`와 `baton credentials`를 켜 둔 채 올려도 설치되고 명령이 동작했다. 켜져 있던 창은 다시 열 때까지 이전 버전이라 먼저 닫으라고 안내한다.
- 독립 검토(다른 Claude) 1회: 위 두 가지와 `memory export`의 표기 한계를 지적했고 모두 반영했다.

## 완료

2027-01-02(KST) PR 74로 main에 병합했다(`54314ed`). Windows Python 3.11과 3.12에서 각각 1802개가 통과했다(run 53253272306).
