# TASK-SKILL-GUARD-004 — 스킬을 맞추는 동안 쓰는 폴더 때문에 작업이 멈추지 않게 하기

```toml
kind = "task"
id = "TASK-SKILL-GUARD-004"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SKILL-GUARD-001.md"]
plan = "docs/plans/skill-guard.md"
adr = "docs/adr/ADR-SKILL-GUARD-001.md"
scope = ["README.md", "src/baton/skills.py", "src/baton/contracts.py", "src/baton/dashboard.py", "src/baton/group.py", "src/baton/inbox.py", "src/baton/lounge_work.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/rd.py", "src/baton/runtime.py", "src/baton/wiki_promote.py", "src/baton/static", "tests", "docs/specs/SKILL-GUARD-001.md", "docs/tasks", "docs/sdd/traceability.json", "docs/validation/parallel-group.md"]
acs = ["SKILL-GUARD-001-AC-02"]

[[verification]]
command = "GitHub Actions verify.yml run 53253272306 (pull_request, headSha 77ad42c): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1802
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-SKILL-GUARD-004.md"
acs = ["SKILL-GUARD-001-AC-02"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-SKILL-GUARD-004.md#독립-검토"
```

2027-01-02 00:09(KST) 첫 실제 묶음이 `skills_not_approved`로 멈췄다. 승인한 `.staging`이 7분 전에 바뀌었기 때문이다. 사용자가 "ㅇㅇ 이것도  고쳐"(2027-01-02 13:30)라고 했다. 병합은 따로 묻는다. 착수 base는 `9e0ee98`이다.

## Route

Route B, L3. 확인하는 곳을 하나 줄이는 작은 수정이지만 승인 경계라 독립 검토를 받는다.

## 확인한 것

로그인 정보와 네트워크가 없는 임시 홈에서 프로그램을 띄우고 스킬 목록과 연 파일을 봤다. 모델 호출은 0이다.

| `synced/<계정>/` 아래 | Claude Code 2.1.358의 스킬 목록 |
|---|---|
| `ok/SKILL.md`, 목록 파일에 없는 `nolist/SKILL.md`, `.hidden/SKILL.md` | 나온다 |
| `.staging/SKILL.md` | 나온다 |
| `.staging/<이름>/SKILL.md`, 더 깊은 곳, `.staging/skills`, `.staging/commands`, `.staging/.claude`, 플러그인 모양의 폴더 | 나오지 않고 파일을 열지도 않는다 |

Codex 0.180.0은 `~/.claude`를 열지 않았다. Antigravity는 여기서 띄울 수 없어 확인하지 못했다. Antigravity가 스킬을 읽는 것으로 알려진 폴더에 `~/.claude`는 없다.

## 고친 것

- `.staging`을 통째로 빼면 바로 아래에 둔 `SKILL.md`가 확인 없이 읽힌다. 그래서 바로 아래에 진짜 폴더만 있을 때만 뺀다. 파일이나 링크가 있거나, `.staging`이 링크거나, 읽지 못하면 지금처럼 센다.
- 계정에서 맞춰 오는 스킬 폴더의 `.staging`만 해당한다. 같은 이름의 다른 폴더와 플러그인 쪽은 그대로 확인한다.

### 승인하는 사람의 이름

승인자 이름에 한글을 쓰면 `invalid_identifier`로 거절됐다. 이름은 기록에만 쓰고 파일 이름이나 명령으로 쓰지 않으므로, 모든 언어의 글자와 숫자, `-`, `_`를 받는다. 띄어쓰기, 줄바꿈, 점, 슬래시, 보이지 않는 글자는 지금처럼 거절한다. 모아쓴 한글과 풀어쓴 한글은 같은 이름으로 적는다. 승인함, 묶음, 실험, 스킬, 위키, 관제 화면, 라운지의 이름에 모두 적용된다. Task와 묶음의 이름 규칙은 그대로다.

## 남는 것

앱이 스킬을 새 버전으로 바꾸면 그 스킬은 지금처럼 다시 승인해야 한다.

## 독립 검토

작성에 참여하지 않은 하위 에이전트(작성자와 같은 Claude 계열)가 `.staging` 수정을 검토해 PASS_WITH_FINDINGS로 판정했다. Claude Code가 읽는데 확인에서 빠지는 배치는 찾지 못했다. 추적표에 이 Task가 빠진 것, 맞추는 중에 시작하면 새 버전이 확인 없이 들어갈 수 있는 순간을 적지 않은 것, 시스템 파일의 예외를 적지 않은 것을 지적했고 모두 고쳤다. Windows에서는 돌려 보지 않았다.

이름 규칙은 다른 하위 에이전트가 검토해 FAIL로 판정했다. 위키 문서의 주인 이름만 정리하지 않은 채 저장돼, 풀어쓴 한글로 승인하면 그 사람이 다음에 문서를 고치지 못했다. 고치고 시험을 더했다. 출력이 그 글자를 담지 못하면 목록 명령이 실패하던 것도 고쳤고(이때는 `\u` 표기로 보인다), 빈칸으로 보이는 드문 글자 세 개를 더 거절한다. 이 수정은 다시 검토하지 않았다. 비슷하게 생긴 글자(그리스 문자 `Α` 같은 것)는 받는다. 이름은 기록용이고 권한을 정하지 않는다.

## 완료

2027-01-02(KST) PR 74로 main에 병합했다(`54314ed`). Windows Python 3.11과 3.12에서 각각 1802개가 통과했다(run 53253272306).
