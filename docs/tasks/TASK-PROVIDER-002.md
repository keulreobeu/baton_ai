# TASK-PROVIDER-002 — Claude 앱이 넘기는 기본 주소를 과금 위험으로 보지 않기

```toml
kind = "task"
id = "TASK-PROVIDER-002"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/PROVIDER-001.md"]
plan = "docs/plans/provider-chain.md"
adr = "docs/adr/ADR-PROVIDER-001.md"
scope = ["src/baton/subscription.py", "tests/test_provider_chain.py", "README.md", "docs/specs/PROVIDER-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["PROVIDER-001-AC-04"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/tasks/TASK-PROVIDER-002.md"
acs = ["PROVIDER-001-AC-04"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-PROVIDER-002.md#독립-검토"
```

2027-01-02(KST) 0.3.0을 사용자 PC에서 확인하다가, Claude 데스크톱 앱의 대화에서 BATON을 실행하면 `billing`(`ANTHROPIC_BASE_URL`)으로 Claude를 쓸 수 없다고 나오는 것을 찾았다.
앱이 모든 대화에 이 변수를 Anthropic의 기본 주소로 넘기는데, BATON은 변수가 있기만 하면 막았다. 사용자가 20:58(KST) 카드에서 "고쳐서 PR 올리기"를 골랐다. 병합은 따로 묻는다. 착수 base는 `e7c18df`이다.

## Route

Route B, L3. 한 줄이지만 과금을 막는 경계라 독립 검토를 받는다. 기존 Plan과 ADR의 구조는 바뀌지 않는다.

## 고친 것

- 환경 변수 `ANTHROPIC_BASE_URL`의 값이 `https://api.anthropic.com`과 글자까지 같을 때만 막지 않는다. 끝의 `/`나 포트가 붙은 주소, 빈 값, 다른 주소는 막는다.
- 이 변수는 전처럼 BATON이 직접 시작하는 모든 AI 실행에서 제거한다. 그래서 base URL로 모델을 부르지 않는다는 규칙은 그대로다.
- API 키 같은 다른 변수가 함께 있으면 막는다. 사용자 설정 파일의 `env`에 적은 주소는 실행할 때 제거되지 않으므로 기본 주소여도 막는다.

## 독립 검토

작성에 참여하지 않은 하위 에이전트(작성자와 같은 Claude 계열)가 PASS_WITH_FINDINGS로 판정했다. 다른 주소나 유료 경로가 통과하는 길은 찾지 못했다.

- 값이 `None`인 다른 과금 변수가 통과할 수 있었다(실제 환경 변수에는 없는 값). 막고 시험을 더했다.
- 변수를 제거한다는 설명이 Orca가 시작하는 실행까지 포함하는 것처럼 읽혔다. 범위를 바로 적었다.

이 수정은 다시 검토하지 않았다.

## 남는 것

- 전부터 있던 것: Orca로 맡기는 경로(`runtime.py`)는 환경 변수를 그대로 넘기고 과금 확인을 하지 않는다. 워커까지 전달되는지는 확인하지 않았다. 따로 다룬다.

- 앱의 대화에서 시작한 BATON이 실제로 Claude를 부르는 것은 확인하지 않았다. 실제 모델을 쓰므로 사용자가 해 본다.
