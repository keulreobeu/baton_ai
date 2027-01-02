# TASK-CI-PLAN-SIZE-001 — CI 계획의 크기 줄이기

```toml
kind = "task"
id = "TASK-CI-PLAN-SIZE-001"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/V3-SPLIT-001.md"]
plan = "docs/plans/v3-split.md"
adr = "docs/adr/ADR-V3-SPLIT-001.md"
scope = ["scripts/ci_plan.py", "tests/test_ci_plan.py", "docs/tasks/TASK-CI-PLAN-SIZE-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["V3-SPLIT-001-AC-03"]

[[verification]]
command = "GitHub Actions verify.yml run 53253272306 (pull_request, headSha 77ad42c): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1802
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-CI-PLAN-SIZE-001.md"
acs = ["V3-SPLIT-001-AC-03"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-CI-PLAN-SIZE-001.md#검토와-결과"
```

CI의 계획은 환경 변수로 전달하며 30,000자가 한도이고 시험의 경고 기준은 25,000자다. main이 24,972자라 추적표에 시험 이름을 두 개쯤 더하면 시험이 실패했다.
착수 base는 `9e0ee98`이다.

## Route

Route B, L3. 전달하는 글의 압축 방식만 바꾼다. 계획의 내용, 내용을 확인하는 해시(digest), 고르는 테스트, 한도와 경고 기준은 그대로다. 기존 Plan과 ADR의 나누는 구조가 바뀌지 않아 새 설계 검토는 하지 않았다.

## 고친 것

- `pack_remote`와 `unpack_remote`가 zlib 대신 표준 라이브러리의 bz2를 쓴다. 같은 계획이 25,040자에서 20,884자로 줄었다.
- 푸는 쪽은 전처럼 크기 한도까지만 풀고, 잘리거나 손상되거나 뒤에 무엇이 붙은 글은 거부한다. 시험에 이 경우를 더했다.

## 검토와 결과

독립 검토(다른 Claude) 1회, PASS. 모든 길이로 자른 글 5,083개와 무작위 글 4,000개를 거부했고, 한 비트를 바꾼 40,664개는 거부되거나 같은 내용으로 풀렸다. 다른 내용으로 풀린 것은 없다. 500MB로 풀리는 글도 한도에서 멈췄다.

업데이트 시험(TASK-UPGRADE-001)이 추적표에 시험 이름을 더해 이 변경이 있어야 CI가 돈다. 그래서 같은 PR에 따로 커밋했다.

## 완료

2027-01-02(KST) PR 74로 main에 병합했다(`54314ed`). Windows Python 3.11과 3.12에서 각각 1802개가 통과했다(run 53253272306).
