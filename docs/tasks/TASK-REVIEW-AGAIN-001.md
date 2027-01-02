# TASK-REVIEW-AGAIN-001 — 검토 결과의 표시와 검토만 다시 하기

```toml
kind = "task"
id = "TASK-REVIEW-AGAIN-001"
status = "verified"
owner = "Claude Code"
level = 2
specs = ["docs/specs/PARALLEL-001.md", "docs/specs/LIMIT-001.md"]
scope = ["src/baton/assurance.py", "src/baton/auto_review.py", "src/baton/orchestrator.py", "src/baton/group.py", "src/baton/group_run.py", "src/baton/inbox.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/notify.py", "src/baton/static", "tests/test_group.py", "tests/test_assurance.py", "docs/specs/PARALLEL-001.md", "docs/specs/LIMIT-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["PARALLEL-001-AC-07", "PARALLEL-001-AC-11", "LIMIT-001-AC-08"]

[[verification]]
command = "GitHub Actions verify.yml run 53281871305 (pull_request, headSha 8ddd380): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1813
failures = 0
errors = 0
skipped = 0
expected_failures = 0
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
- 지적을 받은 파일을 고쳤다가 되돌리면 그 지적이 다시 살아난다. 전에는 `baton validate`가 이때 검토를 새로 받게 일부러 허용했고 시험도 있었다. 그 동작과 시험을 바꿨다.
- 수정을 요구했지만 지적을 읽을 수 없는 답은 `unreadable_findings`로 적고 `review`를 주지 않는다.
- 테스트를 먼저 다시 통과해야 검토한다. 검토자는 전과 같이 작성에 참여하지 않은 AI다.
- 묶음에서는 AI 실행 횟수에 들어가고, 상한에 닿았으면 고를 수 없다.

## 독립 검토

구현하지 않은 검토자가 `5885a71`을 보고 6건을 찾았다. 승인 조건이 느슨해진 곳은 없었다. 되돌린 파일의 재검토, 일시 정지를 무시하는 worker,
병렬 worker를 끌 때 사라지는 요청, 새 요청을 지우는 경쟁, 재개할 때 작성 AI가 시작되는 것, 읽을 수 없는 수정 요구의 재검토다. 모두 고치고 시험을 더했다.
고친 `fe9c442`를 다시 보고 1건을 더 찾았다(검토가 도는 중에 멈췄다 재개하면 작성 AI가 시작됨). 이것도 고쳤다.

## 남는 것

- 지적을 받은 파일을 고쳐 다른 검토를 한 번 받은 뒤 처음 파일로 되돌리면 그 파일의 검토를 새로 받을 수 있다. 전부터 있던 일이고 손으로 여러 번 고쳐야 한다.
- 묶음의 전체 검토가 결론 없이 멈췄을 때의 `retry`는 전과 같다. 지적을 읽을 수 없는 경우에도 다시 할 수 있다.
- 다시 한 검토가 지적을 남기면 작성 AI가 자동으로 고치지 않는다. 사람이 지적을 보고 정한다.
- 강도를 적지 않고 `review_providers`만 적은 Task에는 `review`가 없다.

## 검증

- Linux, 시험 1,802개를 나눠 실행(`db4ee33`): 예전 동작을 적은 시험 1개가 실패해 시험을 새 동작으로 고쳤고 그 시험은 통과했다(`4db4e08`).
- 라운지 시험의 실패는 Windows에서만 되는 기능(`ctypes.WinDLL` 등) 때문이다. 수정 전 커밋(`53bd24d`)에서도 같은 시험이 실패했다.
- 모두 가짜 AI로 했고 모델 호출은 0이다. Windows CI와 실제 AI로는 아직 확인하지 않았다.

## 완료

2027-01-02(KST) PR 76으로 main에 병합했다(`e7c18df`). Windows Python 3.11과 3.12에서 각각 1813개가 통과했다(run 53281871305). 새 검토 기능은 실제 AI로 아직 써 보지 않았다.
