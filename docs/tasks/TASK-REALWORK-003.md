# TASK-REALWORK-003 — 실제 작업에서 나온 불편 고치기

```toml
kind = "task"
id = "TASK-REALWORK-003"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/POLICY-001.md"]
plan = "docs/plans/policy-dashboard.md"
adr = "docs/adr/ADR-POLICY-001.md"
scope = ["README.md", "src/baton/cli.py", "src/baton/isolation.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/orchestrator.py", "src/baton/planning.py", "tests", "docs/tasks", "docs/validation/vault-unify.md", "docs/sdd/traceability.json"]
acs = ["POLICY-001-AC-03", "POLICY-001-AC-11"]

[[verification]]
command = "GitHub Actions verify.yml (pull_request): offline windows-latest 3.11/3.12 official V3"
result = "not_run"
evidence = "docs/tasks/TASK-REALWORK-003.md"
acs = ["POLICY-001-AC-03", "POLICY-001-AC-11"]
```

실제 작업 10건([TASK-REALWORK-001](TASK-REALWORK-001.md))에서 "다음에 고칠 만한 것"으로 적은 것 가운데 두 개와, 동시 실행 확인에서 나온
한 개를 고친다. 2026-12-31(KST) 사용자가 아침까지 할 수 있는 것을 스스로 판단해 진행하라고 했다. 항목을 하나씩 승인받은 것은 아니다. 착수 base는 `e4c5059`다.

## Route

Route A, L3. 승인에 쓰는 교차 검토를 다시 받는 길에 닿으므로 독립 검토를 받는다. 승인된 POLICY-001의 계획과 ADR이 설계를 덮어 새 계획은
만들지 않았다. 승인 조건, 검증 단계를 고르는 규칙, 계약 문구는 바꾸지 않는다.

## 고친 것

| 불편 | 이제 |
|---|---|
| 읽을 파일이 허용 경로 밖이거나 자료가 한도를 넘는 요청이 등록되고, 실행할 때에야 막힘 | `baton create`와 `baton plan`이 `context_outside_scope`나 `context_too_large`로 거절하고 이유를 한국어로 알린다 |
| base를 옮겨 교차 검토가 무효가 되면, 검토만 다시 받으려 해도 전체 테스트가 필요함 | `baton validate --stage checkpoint --review`가 관련 테스트를 통과한 뒤 빠진 검토만 다시 받는다. `strict`는 새 폴더 확인도 한다 |
| 작업이 막혀도 `baton worker --once`의 종료 코드가 0임 | 이번에 시작한 Task 가운데 하나라도 막히거나 실패하거나 멈추면 `baton run`처럼 3으로 끝난다. `--parallel`도 같다 |

## 결정

- 등록할 때는 지금 폴더에 있는 파일의 크기를 잰다. `depends_on`이 있는 Task는 앞 Task가 파일을 바꿀 수 있어 크기를 재지 않는다. 아직 없는 파일도
  막지 않는다. 이미 등록된 Task와 같은 요청을 다시 보내는 것은 새 등록이 아니므로 확인하지 않는다.
- `--review`가 없으면 checkpoint는 지금처럼 모델을 부르지 않는다. 검토가 빠져 있으면 결과의 `review_missing`에 다음 명령을 보여 준다.
- `--review`로 검토를 다시 받아도 승인 조건은 같다. 현재 파일에 대한 검토 통과와 V2 또는 V3 통과가 모두 있어야 한다(AC-11).
- 전부터 막혀 있던 Task, 기다리느라 시작하지 못한 Task, R&D 실험은 worker의 종료 코드에 넣지 않는다.

## 아침에 물을 것

아래는 구현하지 않았다.

- 승인함은 BATON 저장소의 Task에서 교차 검토가 무효가 됐을 때 다음에 할 일을 보여 주지 않는다. `validate --stage checkpoint --review`를
  안내하게 할지 정한다. 승인함 코드는 동시 실행의 다음 단계에서 고치고 있어 함께 고치지 않았다.
- 비밀값 검사가 새로 더한 줄만 보게 할지는 보안 검사라 이번에 다루지 않았다.
