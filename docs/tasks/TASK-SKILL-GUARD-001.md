# TASK-SKILL-GUARD-001 — 스킬 설치 관문과 시작 전 확인

```toml
kind = "task"
id = "TASK-SKILL-GUARD-001"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SKILL-GUARD-001.md"]
plan = "docs/plans/skill-guard.md"
adr = "docs/adr/ADR-SKILL-GUARD-001.md"
scope = ["src/baton/skills.py", "src/baton/skill_rules.py", "src/baton/skills_cli.py", "src/baton/lounge_skills.py", "src/baton/providers.py", "src/baton/runtime.py", "src/baton/orchestrator.py", "src/baton/quota_window.py", "src/baton/managed_cli.py", "src/baton/cli.py", "src/baton/lounge_open.py", "src/baton/lounge_server.py", "src/baton/lounge_work.py", "src/baton/static", "tests", "README.md", "docs/specs/SKILL-GUARD-001.md", "docs/plans/skill-guard.md", "docs/adr/ADR-SKILL-GUARD-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["SKILL-GUARD-001-AC-01", "SKILL-GUARD-001-AC-02", "SKILL-GUARD-001-AC-03", "SKILL-GUARD-001-AC-04", "SKILL-GUARD-001-AC-05", "SKILL-GUARD-001-AC-06", "SKILL-GUARD-001-AC-07", "SKILL-GUARD-001-AC-08"]

[[verification]]
command = "GitHub Actions verify.yml run 52963204834 (pull_request, headSha cb8762a): plan, offline windows-latest 3.11/3.12, gate"
result = "passed"
tests_run = 1721
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-SKILL-GUARD-001.md"
acs = ["SKILL-GUARD-001-AC-01", "SKILL-GUARD-001-AC-02", "SKILL-GUARD-001-AC-03", "SKILL-GUARD-001-AC-04", "SKILL-GUARD-001-AC-05", "SKILL-GUARD-001-AC-06", "SKILL-GUARD-001-AC-07", "SKILL-GUARD-001-AC-08"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-SKILL-GUARD-001.md#독립-검토"
```

2026-12-31 20:09(KST) 사용자가 악성 스킬을 설치 전에 탐지하고 방어할 수단을 넣을 수 없는지 물었고, 20:20(KST) 카드에서 "설치 관문과 시작 전 확인"을 골랐다. 착수 base는 `24ac870`이다. 병합은 따로 묻는다.

## Route

Route A, L3. AI를 시작해도 되는지 정하는 승인 경계를 새로 만든다. 사용자가 고른 설계안과 실행되는 시제품에서 시작했고, 착수 전 문서 검토는 따로 받지 않았다. 구현 뒤 독립 검토가 계약과 코드를 함께 본다.

## 사용자 PC에서 본 것

2026-12-31에 `E:\baton_ai`의 스킬 폴더를 읽기만 했다. 57개 스킬에서 공개된 공격의 흔적은 없었다. 사용자 폴더(`~/.claude`, `~/.codex`, `~/.agents`)는 보지 않았다.

## 검증

실제 악성 스킬은 내려받거나 실행하지 않았다. 공개된 글의 수법을 흉내 낸 해 없는 파일로 시험하며 모델 호출은 없다.

## 독립 검토

작성에 참여하지 않은 하위 에이전트(작성자와 같은 Claude 계열)가 검토했다. 첫 판정은 FAIL이었다.

| 지적 | 조치 |
|---|---|
| High: 링크로 된 `.claude` 폴더를 확인하지 않음 | 링크여도 안의 스킬을 확인 |
| High: 원본 옆의 `.pyc`를 바꿔 다른 코드를 돌릴 수 있음 | 무시하지 않고 지우며, 못 지우면 거부 |
| High: 깨진 글자 하나로 모든 글 검사가 꺼짐 | 깨진 글도 끝까지 검사하고 그 자체를 막는 항목으로 |
| High: 외부 주소를 많이 넣으면 중요한 항목이 화면에서 밀려남 | 종류마다 따로 셈 |
| High: Orca가 만든 작업 폴더를 확인하지 않음 | AI를 시작하기 직전에 확인 |
| Medium: 빠진 폴더, 해시에 안 들어가는 파일, 스킬 설정을 다르게 써서 피하기, 명령 하나만 보임, 느린 정규식, Orca 거부가 worker를 멈춤, 한도 맞추기 요청, 사용자의 Git 설정을 따름, 링크된 명령을 승인할 수 없음 | 모두 고침 |
| Low: `.git`이 든 스킬을 덮어씀, 설치에 실패해도 승인이 남음, 명령의 예외를 종류마다 받음, 이름에 제어 문자, Windows 장치 이름, OneDrive 폴더를 링크로 봄 | 모두 고침 |

두 번째 검토도 FAIL이었다. 앞의 지적은 막혔지만 새 구멍 11가지가 나왔다. 파일 앞에 UTF-16 표시를 붙여 모든 검사를 피하기(High), 목록 안의 명령 블록, 끝나지 않는 스킬 설정, 링크된 명령의 글,
`.git` 안의 링크, 설정으로 옮긴 사용자 폴더, Orca에서 막힌 스킬의 이름이 보이지 않음(Medium), 실행한 스킬의 업데이트가 막힘, 자기를 가리키는 링크, 같은 이름이 두 번 나오는 JSON,
한도 맞추기의 이름 표시(Low)다. 모두 고쳤다.

세 번째 검토는 PASS_WITH_FINDINGS였다. 남은 세 가지(특이하게 쓴 명령 블록 두 가지, 긴 블록이 일부만 보임, `Bash(bash:*)`처럼 사실상 모든 명령을 허용하는 권한)도 고치고 시험을 더했다.
검토자는 이 마지막 수정을 다시 보지 않았다.

검토자가 확인하지 못한 것: Windows의 junction, 실제 AI가 스킬을 읽는 방식, 실제 Orca 배정.

PR의 Codex 검토는 `baton skills register`가 알리는 항목을 보이지 않은 채 승인을 받는다고 지적했다(`5b39b15`). 묻기 전에 모두 보이게 고쳤다.

## 확인한 것

- `cb8762a`가 Windows 전체 시험을 통과해 2026-12-31 22:19(KST) 사용자가 카드에서 고른 대로 PR 61을 main에 병합하고(`6efff03`) 사용자 PC의 라운지를 업데이트했다.
- `5b39b15`는 Windows 전체 시험을 통과했다(CI run 52961790202, Python 3.11과 3.12).
- Linux 전체 시험의 실패 61개(라운지 실행 아이콘과 알림이 대부분)는 바꾸기 전 `24ac870`에서도 똑같이 실패한다. Windows에서만 도는 기능이다.
- 공개 저장소 `google-gemini/demolab`에서 `deep-research`를 실제로 받아 검사했다. 막은 항목이 없었다.
- Anthropic이 배포하는 스킬 18개를 검사했다. 2개가 보이지 않는 문자로 막혔고 나머지는 막은 항목이 없었다.
- 라운지의 스킬 화면을 실제 브라우저로 열어 확인했다.

## 남은 일

- CI 계획의 크기가 경고 기준 25,000자에 가깝다(이 작업 뒤 24,840자, 실제 한도 30,000자). 추적표에 이름을 올리는 시험이 늘면 다음 작업에서 기준을 넘는다. 이 작업은 시험을 AC마다 핵심만 올렸다. 계획을 줄이는 방법은 따로 정한다.
