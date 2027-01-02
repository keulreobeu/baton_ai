# TASK-SKILL-GUARD-005 — 플러그인 동기화 기록 때문에 작업이 멈추지 않게 하기

```toml
kind = "task"
id = "TASK-SKILL-GUARD-005"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SKILL-GUARD-001.md"]
plan = "docs/plans/skill-guard.md"
adr = "docs/adr/ADR-SKILL-GUARD-001.md"
scope = ["src/baton/skills.py", "tests/test_skills.py", "docs/specs/SKILL-GUARD-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["SKILL-GUARD-001-AC-02"]

[[verification]]
command = "GitHub Actions verify.yml run 53268413498 (pull_request, headSha 876f89c): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1804
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-SKILL-GUARD-005.md"
acs = ["SKILL-GUARD-001-AC-02"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-SKILL-GUARD-005.md#독립-검토"
```

2027-01-02 14:36(KST) 마이플로우 작업 10건을 시작하기 직전에 `skills_not_approved`로 멈췄다. 걸린 5개 가운데 2개는 스킬이 아니라 Claude Code 2.1.358이
`~/.claude/plugins/synced/<계정>/`에 남긴 동기화 기록이었다. 사용자가 카드에서 "BATON을 먼저 고치고 시작"을 골랐다(2027-01-02 14:38). 병합은 따로 묻는다. 착수 base는 `54314ed`이다.

## Route

Route B, L3. 작은 수정이지만 승인 경계라 독립 검토를 받는다.

## 확인한 것

| 파일 | 내용 | 걸린 이유 |
|---|---|---|
| `.last-complete-round` | `<uuid> converted-skills` | 뒤의 낱말에 하이픈이 있어 기존 형식과 맞지 않았다 |
| `.marketplaces.json` | `etag`, `parserVersion`, `rows`(이름, 표시 이름, 범위, 번호, 갱신 시각, 출처) | 거르는 규칙이 없었다 |

두 파일은 동기화 시각에 함께 바뀌어 있었다. 동기화마다 바뀌는지는 확인하지 않았다.

## 고친 것

- `.last-complete-round`의 뒤 낱말에 하이픈을 받는다. 띄어쓴 글이나 다른 모양은 지금처럼 센다. 같은 날 15:50에 `<uuid> cli,claude-desktop`으로 바뀌어 작업이 또 멈췄으므로, 24자까지의 낱말을 쉼표로 8개까지 이은 것도 받는다.
- `.marketplaces.json`은 빼지 않는다. 이름과 출처는 자유롭게 쓸 수 있는 글이라 바뀌면 사람이 봐야 한다. 대신 `etag`와 `updated_at`만 빼고 비교하므로 한 번 승인하면 동기화만으로는 다시 묻지 않는다. 두 값이 정해진 모양이 아니거나 같은 이름이 두 번 나오면 통째로 센다.

## 남는 것

- 마켓이 늘거나 이름, 출처, `parserVersion`이 바뀌면 다시 승인해야 한다.
- 앱이 스킬을 새 버전으로 바꾸면 그 스킬은 지금처럼 다시 승인해야 한다. 작업 도중에 바뀌어도 멈춘다.

## 독립 검토

작성에 참여하지 않은 하위 에이전트(작성자와 같은 Claude 계열)가 PASS_WITH_FINDINGS로 판정했다. 이름, 출처, 다른 값, 새 줄이 바뀐 채 승인으로 남는 경우는 찾지 못했다. 지적과 처리는 다음과 같다.

- `NaN`이나 반쪽 글자가 든 JSON, 이 파일과 이름이 같은 폴더가 있으면 확인이 오류로 끝났다(`manifest.json`에도 전부터 있던 문제). 통째로 세게 고치고 시험을 더했다.
- 글자가 아닌 값과 다른 나라 숫자를 `etag`와 시각으로 받았다. 막았다.
- `etag`(100자)와 동기화 표시의 낱말(24자, 8개까지)에는 하이픈으로 이은 짧은 글이 들어갈 수 있다. 남겨 둔 위험이다. 두 파일을 AI가 읽는지는 확인하지 않았다.

이 수정은 다시 검토하지 않았다. 실제 Windows와 PC의 실제 값은 이 검토에서 확인하지 않았다.

## 완료

2027-01-02(KST) PR 75로 main에 병합했다(`53bd24d`). Windows Python 3.11과 3.12에서 각각 1804개가 통과했다(run 53268413498).
