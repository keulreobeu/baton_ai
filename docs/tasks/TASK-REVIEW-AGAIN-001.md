# TASK-REVIEW-AGAIN-001 — 검토 결과의 표시와 검토만 다시 하기

```toml
kind = "task"
id = "TASK-REVIEW-AGAIN-001"
status = "in_progress"
owner = "Claude Code"
level = 2
specs = ["docs/specs/PARALLEL-001.md", "docs/specs/LIMIT-001.md"]
scope = ["src/baton/assurance.py", "src/baton/group.py", "src/baton/group_run.py", "src/baton/inbox.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/notify.py", "src/baton/static", "tests/test_group.py", "tests/test_assurance.py", "docs/specs/PARALLEL-001.md", "docs/specs/LIMIT-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["PARALLEL-001-AC-07", "PARALLEL-001-AC-11", "LIMIT-001-AC-08"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/tasks/TASK-REVIEW-AGAIN-001.md"
acs = ["PARALLEL-001-AC-07", "PARALLEL-001-AC-11", "LIMIT-001-AC-08"]
```

마이플로우 작업 10건에서 나온 불편 두 가지다. 2027-01-02 18:25(KST) 사용자가 "두 가지 고치고 0.3 준비" 카드를 골랐다.

## Route

Route A, L2. 두 계약에 한 항목씩 더했다. 승인과 합치기의 조건은 바꾸지 않았다.

## 원인

- 묶음의 `final.status`에는 마지막 테스트의 결과만 들어 있었다. 전체 검토의 결과는 `final.review`에 따로 있어 지적이 남아도 `passed`로 보였다. `strict`의 승인은 전부터 막혀 있었다.
- 검토가 결론 없이 멈추면 `baton validate`로 다시 할 수 있었지만 승인함에는 그 답이 없었고, `restart`는 작성까지 다시 했다.

## 고친 것

- 보이는 상태는 테스트와 전체 검토를 함께 본다. 지적이 남으면 `unresolved`, 검토하지 못했으면 `not_reviewed`이고 테스트 결과는 `checks_status`다. 저장한 기록의 모양은 그대로라 예전 묶음도 바르게 보인다.
- 승인함의 이유를 `group_review_findings`, `group_review_missing`으로 나누고, 승인 답에 "지적이 남은 채로"를 적는다.
- 승인함에 답 `review`를 더했다. worker가 같은 파일의 테스트와 검토를 다시 한다. worker가 중간에 꺼지면 다음 worker가 이어서 한다.

## 검토를 피하는 길이 되지 않게 한 것

- 통과했거나 지적을 남긴 검토에는 `review`가 나오지 않는다. 지적을 읽을 수 없게 가려진 경우도 같다.
- 테스트를 먼저 다시 통과해야 검토한다. 검토자는 전과 같이 작성에 참여하지 않은 AI다.
- 묶음에서는 AI 실행 횟수에 들어가고, 상한에 닿았으면 고를 수 없다.

## 남는 것

- 다시 한 검토가 지적을 남기면 작성 AI가 자동으로 고치지 않는다. 사람이 지적을 보고 정한다.
- 강도를 적지 않고 `review_providers`만 적은 Task에는 `review`가 없다.
