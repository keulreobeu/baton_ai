# TASK-REVIEW-002 — 평범한 코드와 가짜 값을 비밀값으로 보지 않기

```toml
kind = "task"
id = "TASK-REVIEW-002"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/REVIEW-001.md"]
plan = "docs/plans/auto-review.md"
adr = "docs/adr/ADR-REVIEW-001.md"
scope = ["src/baton/contracts.py", "src/baton/autocommit.py", "src/baton/execution.py", "src/baton/isolation.py", "tests/test_auto_review.py", "docs/specs/REVIEW-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["REVIEW-001-AC-04"]

[[verification]]
command = "GitHub Actions verify.yml run 53268413498 (pull_request, headSha 876f89c): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1804
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-REVIEW-002.md"
acs = ["REVIEW-001-AC-04"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-REVIEW-002.md#독립-검토"
```

2027-01-02 15:50(KST) 마이플로우 작업 두 건이 비밀값 검사에 걸려 멈췄다. 둘 다 비밀값이 아니었다.

| 걸린 글 | 이유 코드 |
|---|---|
| `authenticate(request, password=b["password"])` | `unsafe_payload` |
| `{"BIZINFO_API_KEY": "test-key"}` (새 테스트) | `review_material_redacted` |

사용자가 "고쳐서 이어가"라고 했다(2027-01-02 15:55). 시험용 복제본에서 먼저 쓰고 main 병합은 따로 묻는다. 착수 base는 `54314ed`이다.

## Route

Route B, L3. 비밀값을 막는 경계라 독립 검토를 받는다.

## 고친 것

`contracts.NO_SECRET` 하나를 `SECRET`(보내기 전과 커밋 검사)과 `redact`(가리기)가 함께 쓴다. Python 파일의 커밋 검사도 같은 가짜 값을 받는다. 공유 메모리는 자체 규칙이 더 있어 지금처럼 거절한다.

같은 날 저녁 JSONL 작업이 `"SECRET": true`와 `secret = "private-line-marker"`로 두 번 더 멈췄다. 앞의 것은 비밀값이 될 수 없는 값이라 통과시킨다.
뒤의 것은 여러 낱말로 지은 진짜 비밀번호와 가릴 수 없어 그대로 막고, 대신 작성 AI에게 가짜 값을 적는 방법을 알린다.

## 남는 것

- 이름에 숫자가 든 읽기(`os.getenv("OAUTH2_KEY")`)는 진짜 키를 이름 자리에 잘못 적은 것과 가릴 수 없어 막는다.
- 점으로만 이어진 값(`password = form.password`)은 진짜 비밀번호와 모양이 같을 수 있어 여전히 막는다.
- 기본값이 있는 읽기(`os.environ.get("PW", "기본값")`)와 값을 이어 붙인 식도 막는다.
- `"test-password"` 같은 값을 진짜 비밀번호로 쓰면 걸러지지 않는다.

## 독립 검토

작성에 참여하지 않은 하위 에이전트(작성자와 같은 Claude 계열)가 세 번 검토했다. 앞의 두 번은 FAIL, 마지막(`301ff01`)은 PASS_WITH_FINDINGS(낮음만)였다.

- 첫 번째: 줄을 바꿔 이은 기본값(`b["password"]` 다음 줄의 `or "hunter2"`), 이름 자리에 잘못 적은 진짜 키, 같은 줄의 나머지 식이 통과했다. 동기화 기록은 앞 200바이트만 보아 그 뒤의 글이 숨었다. 모두 막고 시험을 더했다. Python 커밋 검사가 같은 가짜 값을 막던 것도 맞췄다.
- 두 번째: 위의 지적은 고쳐졌다. 세 줄로 나눈 `if`와 `else`, 사이에 낀 주석 줄, `f"..."`로 이은 값이 남아 있어 막고 시험을 더했다.
- 네 번째(`None`, `true`, 수를 더한 뒤): PASS_WITH_FINDINGS. `PASSWORD=42}x7Kq`처럼 수로 시작하는 진짜 비밀번호가 통과해 막고 시험을 더했다. 이 수정은 작성자만 시험했다. YAML에서 다음 줄로 접은 값(`password: 1` 다음 줄)은 남겼다.

알고 남긴 것: 다음 줄의 주석에 적은 비밀번호, `f(password=b["x"]).get("pw", "비밀번호")`, 숫자가 없는 긴 키를 이름 자리에 적은 것, 쉼표와 주석 줄 다음에 홀로 놓인 값, Ruby의 `unless`로 이은 값은 걸러지지 않는다.

## 완료

2027-01-02(KST) PR 75로 main에 병합했다(`53bd24d`). Windows Python 3.11과 3.12에서 각각 1804개가 통과했다(run 53268413498).
