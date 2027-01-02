# TASK-PARALLEL-001 — 서로 상관없는 Task의 동시 실행 (P1)

```toml
kind = "task"
id = "TASK-PARALLEL-001"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SDD-001.md", "docs/specs/PARALLEL-001.md"]
plan = "docs/plans/parallel-group.md"
adr = "docs/adr/ADR-PARALLEL-001.md"
scope = ["README.md", "docs/adr/ADR-PARALLEL-001.md", "docs/plans/parallel-group.md", "docs/sdd/traceability.json", "docs/specs/PARALLEL-001.md", "docs/tasks/TASK-PARALLEL-001.md", "docs/tasks/TASK-PARALLEL-DESIGN-001.md", "docs/tasks/current.md", "docs/validation/parallel-worker.md", "src/baton/auto_review.py", "src/baton/isolation.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/orchestrator.py", "src/baton/parallel.py", "src/baton/rd.py", "src/baton/runtime.py", "tests/test_notify.py", "tests/test_parallel.py", "tests/test_rd.py"]
acs = ["SDD-001-AC-01"]

[[verification]]
command = "GitHub Actions verify.yml run 52817134275 (pull_request, headSha b662a71): plan, offline windows-latest 3.11/3.12, gate"
result = "passed"
tests_run = 1262
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/validation/parallel-group.md"
acs = ["SDD-001-AC-01"]

[independent_review]
result = "passed"
evidence = "docs/validation/parallel-worker.md"
```

2026-12-30 (KST) 사용자가 "다른작업들도 같이진행해"라고 했다. 승인된 PARALLEL-001의 구현을 실제 작업 10건과 함께 시작하라는 뜻으로 읽었다.
PARALLEL-001의 완료 기준 13개 가운데 P1의 AC-04와 AC-05만 구현했다. 추적표는 한 Spec의 기준을 모두 등록해야 하므로 아직 넣지 않고, 마지막 단계에서 한꺼번에 등록한다. 그때까지 두 기준의 시험은 여기에 적는다.

| 기준 | 시험 |
|---|---|
| AC-04 | `tests/test_parallel.py`의 `WorkerTests`, `WorkerProcessTests` |
| AC-05 | `tests/test_parallel.py`의 `ChecksTurnTests`, `tests/test_rd.py`의 `test_the_evaluation_waits_for_its_turn_and_the_wait_is_not_its_time` |

## Route

Route A. 승인된 계약, 계획, ADR이 설계를 덮는다. 설계 기준 `068efb1` 이후의 main(`e602a74`)과 대조했고 P1의 전제는 그대로였다.

## 결정

- Task 하나가 `baton run` 프로세스 하나다. 기존 `run_process`는 부모가 죽으면 자식도 끝내므로 쓰지 않는다.
- worker가 자식을 멈추는 통로는 파일이다. Windows에서는 다른 콘솔의 프로세스에 Ctrl+C를 보낼 수 없기 때문이다. 자식은 이 파일을 보면 Ctrl+C를 받은 것과 같은 길로 끝난다.
- 실행마다 자기가 보는 멈춤 파일을 적어 둔다. 그래서 worker가 꺼진 뒤 다시 켠 worker의 Ctrl+C도 앞 worker가 띄운 실행을 멈춘다.
- 의존 Task를 기다리는 것처럼 지금 시작할 수 없는 Task에는 프로세스를 띄우지 않는다. 시작하지 못하고 끝난 실행은 60초 뒤에 다시 시도한다.
- Task와 실험이 함께 기다리면 번갈아 시작한다. 실험은 한 번에 한 단계만 한다.
- 이 worker가 띄운 실험의 평가도 테스트와 같은 차례를 기다린다. 계약에는 Task의 테스트만 적혀 있지만 PC의 부하와 점수의 흔들림은 같은 이유로 생긴다.
- 직접 실행한 `baton run`과 `baton validate`는 차례를 기다리지 않는다. 계약대로다.
- 작업 폴더를 만들 때 잠금을 기다리는 시간을 10초에서 60초로 늘렸다. 여러 Task가 한꺼번에 만들기 때문이다.

## 검증

[검증 기록](../validation/parallel-worker.md)
