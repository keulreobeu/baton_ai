# TASK-LOST-TESTS-001 — 지워진 테스트를 승인함에 경고하기

```toml
kind = "task"
id = "TASK-LOST-TESTS-001"
status = "verified"
owner = "Claude Code"
level = 2
specs = ["docs/specs/LOST-TESTS-001.md"]
scope = ["src/baton/lost_tests.py", "src/baton/inbox.py", "src/baton/group.py", "src/baton/static/dashboard.js", "src/baton/static/lounge-work.js", "tests", "README.md", "docs/specs/LOST-TESTS-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["LOST-TESTS-001-AC-01", "LOST-TESTS-001-AC-02", "LOST-TESTS-001-AC-03"]

[[verification]]
command = "GitHub Actions verify.yml run 53253272306 (pull_request, headSha 77ad42c): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1802
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-LOST-TESTS-001.md"
acs = ["LOST-TESTS-001-AC-01", "LOST-TESTS-001-AC-02", "LOST-TESTS-001-AC-03"]
```

1.0 전에 필요한 일 가운데 하나다. 병합은 사용자에게 묻는다. 착수 base는 `9e0ee98`이다.

## Route

Route B, L2. 새 기능이지만 읽어서 보이기만 하고 승인 조건과 저장하는 상태를 바꾸지 않는다.

## 만든 것

- `src/baton/lost_tests.py`가 시작할 때의 파일과 지금 파일을 비교한다. 승인함의 항목과 묶음에 `lost_tests`로 넣고 두 화면에 `주의:`로 보인다.
- 화면이 몇 초마다 새로 읽으므로, 파일 내용이 그대로면 앞의 결과를 쓴다.

## 이 저장소의 지난 병합으로 시험

2027-01-02에 main의 지난 병합 40개를 비교했다. 경고는 5개에서만 나왔다. GMS 기능을 지운 PR은 지운 테스트 파일이 모두 나왔고, 나머지 4개도 실제로 테스트 이름과 내용을 바꾸거나 검사를 줄인 것이었다. 한 번에 0.1초에서 3.3초가 걸렸다(Linux). 오래 걸린 것은 수십 개 테스트 파일을 바꾼 큰 PR이다.

## CI 계획의 크기

시험 이름 3개를 추적표에 더하자 CI 계획이 25,108자가 되어 경고 기준 25,000자를 넘었다(실제 한도 30,000자). TASK-RELEASE-001처럼 추적표의 이름을 줄였다. 지금 꺼져 있는 결과 재사용(CI-OPT-001 AC-12)의 시험 30개 가운데 세부 시험 10개의 이름을 뺐고 핵심 20개는 남겼다. 뺀 시험도 전체 테스트에서 그대로 돈다. 계획 자체를 줄이는 방법은 여전히 따로 정해야 한다.

## 독립 검토

작성에 참여하지 않은 하위 에이전트(작성자와 같은 Claude 계열)가 첫 구현을 검토해 FAIL로 판정했다. 따옴표가 닫히지 않은 테스트 파일 하나로 승인함이 멈추거나(정규식), 깊게 겹친 식으로 승인함 전체가 오류가 날 수 있었다(`MemoryError`).
Ruby, Swift, C#, Go에서 놓치는 모양, 이름만 같은 새 테스트가 없어진 것을 가리는 경우, 줄 끝 주석, 잠깐 읽지 못한 결과가 남는 문제도 찾았다. 모두 고치고 시험을 더했다.
원인: 텍스트를 나누는 단계 없이 정규식을 원문에 바로 썼다. 주석과 문자열을 먼저 걷어 낸 뒤 찾도록 바꿨다.

두 번째 검토는 PASS_WITH_FINDINGS였고 멈추거나 오류가 나는 경우는 더 나오지 않았다. 값이 상수뿐인 `assertLogs` 같은 검사, 같은 이름이 여러 번 나오는 테스트, Ruby 블록, 테스트 표시 위에 적은 끄는 표시, JavaScript 정규식 안의 따옴표에서 놓치거나 잘못 알리던 것을 고치고 시험을 더했다. 이 마지막 수정은 다시 검토하지 않았다.
PR의 Codex 검토는 바뀐 파일 목록을 읽지 못할 때 경고도 나오지 않는 것(AC-03 위반)을 찾았고 고쳤다.
Git이 무시하는 `node_modules` 안의 테스트 200개 이상이 작업 폴더에 생기면 확인하지 못했다고 보일 수 있다. 그런 파일은 승인함의 바뀐 파일에도 이미 나온다.

## 완료

2027-01-02(KST) PR 74로 main에 병합했다(`54314ed`). Windows Python 3.11과 3.12에서 각각 1802개가 통과했다(run 53253272306).
