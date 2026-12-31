# TASK-REALWORK-003 — 실제 작업에서 나온 불편 고치기

```toml
kind = "task"
id = "TASK-REALWORK-003"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/POLICY-001.md"]
plan = "docs/plans/policy-dashboard.md"
adr = "docs/adr/ADR-POLICY-001.md"
scope = ["README.md", "src/baton/assurance.py", "src/baton/cli.py", "src/baton/handoff.py", "src/baton/isolation.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/orchestrator.py", "src/baton/planning.py", "tests", "docs/tasks", "docs/validation/vault-unify.md", "docs/sdd/traceability.json"]
acs = ["POLICY-001-AC-03", "POLICY-001-AC-11"]

[[verification]]
command = "GitHub Actions verify.yml run 52803034729 (pull_request, headSha 08c371a): plan, offline windows-latest 3.11/3.12, gate"
result = "passed"
tests_run = 1220
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-REALWORK-003.md"
acs = ["POLICY-001-AC-03", "POLICY-001-AC-11"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-REALWORK-003.md#독립-검토"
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

- Task는 커밋에서 시작하므로, 크기는 파일이 커밋된 그대로일 때만 거절의 이유가 된다. `depends_on`이 있는 Task는 앞 Task가 파일을 바꿀 수 있어 크기를 재지 않는다. 아직 없는 파일도
  막지 않는다. 이미 등록된 Task와 같은 요청을 다시 보내는 것은 새 등록이 아니므로 확인하지 않는다.
  다른 PC에서 인계받아 복원하는 Task도 자기 폴더를 쓰므로 확인하지 않는다.
- `--review`가 없으면 checkpoint는 지금처럼 모델을 부르지 않는다. 검토가 빠져 있으면 결과의 `review_missing`에 다음 명령을 보여 준다.
- `--review`로 검토를 다시 받아도 승인 조건은 같다. 현재 파일에 대한 검토 통과와 V2 또는 V3 통과가 모두 있어야 한다(AC-11).
- 전부터 막혀 있던 Task, 기다리느라 시작하지 못한 Task, R&D 실험은 worker의 종료 코드에 넣지 않는다.

## 독립 검토

`cd1a84c`를 작성에 참여하지 않은 하위 에이전트가 읽기 전용으로 검토하고 가짜 AI로 실행해 봤다. 작성자와 같은 Claude 계열이다.
판정은 PASS_WITH_FINDINGS이고 P1은 없었다. 계약보다 쉽게 승인되는 길이나 `--review` 없이 모델을 부르는 길은 찾지 못했다. 5건을 모두 고쳤고
시험으로만 확인했다.

| 지적 | 조치 |
|---|---|
| P2 인계 복원이 받는 쪽 폴더의 큰 파일 때문에 실패함 | 복원할 때는 확인하지 않음 |
| P2 아주 큰 요청(20,000바이트 파일 7개 이상)이 등록됨 | 크기를 먼저 확인 |
| P3 커밋하지 않은 수정 때문에 실행할 수 있는 요청을 거절함 | 커밋된 파일일 때만 거절 |
| P3 없어진 AI를 쓰는 예전 Task가 막히면 종료 코드가 0 | 준비 상태였다가 막힌 Task도 셈 |
| P3 `assurance.py`의 낡은 설명 | 고침 |

## 문서 정리

병합된 작업의 문서를 확인해 증거가 있는 것만 verified로 올렸다: TASK-REALWORK-001, TASK-REALWORK-002, TASK-REVIEW-001,
TASK-PARALLEL-DESIGN-001, TASK-SWAP-DESIGN-001. 올리지 않은 것과 이유는 다음과 같다.

| Task | 남은 것 |
|---|---|
| PROVIDER-001, LIMIT-001 | 실제 한도 전환과 재개를 아직 보지 못함 |
| VAULT-001 | 확인은 끝남. `cryptography`가 없으면 건너뛰는 시험이 AC에 연결되어 있어 검사기가 받지 않음 |
| RD-001 | 사용자 PC의 첫 실제 실험 |
| POLICY-001 | 고친 승인 흐름을 사용자가 직접 써 보는 일 |
| SWAP-001, WIKIMEM-001, SELECT-001 | Codex 지적을 고친 코드를 독립 검토자가 다시 보지 않음 |
| PARALLEL-001 | P2~P5 구현과 PC 확인 |
| 2026-11월의 이전 Task | 문서마다 독립 검토, 게시 결정, 건너뛴 테스트 같은 남은 일이 적혀 있음 |

## 모아서 검사하기

PR 46(자동 선택의 첫 실제 작업), PR 47(위키 요약), PR 48(설치 안내)을 이 브랜치에 함께 병합했다. 겹친 곳은 `current.md` 한 곳이며 양쪽을 모두 남겼다.
원래 PR은 닫지 않았다. 동시 실행 P2~P5는 넣지 않았다.

## 아침에 물을 것

아래는 구현하지 않았다.

- 승인함은 BATON 저장소의 Task에서 교차 검토가 무효가 됐을 때 다음에 할 일을 보여 주지 않는다. `validate --stage checkpoint --review`를
  안내하게 할지 정한다. 승인함 코드는 동시 실행의 다음 단계에서 고치고 있어 함께 고치지 않았다.
- VAULT-001을 verified로 올리려면 AC-01, 02, 08에 연결된 시험을 건너뛰지 않는 것으로 나눠야 한다. 기준을 느슨하게 하지 않는지 봐야 해 하지 않았다.
- R&D 기록이 비평을 600자에서 자른다. 전문을 남기면 기록 하나의 크기 한도(128,000바이트)와 실험 횟수를 함께 봐야 해 고치지 않았다.
- 비밀값 검사가 새로 더한 줄만 보게 할지는 보안 검사라 이번에 다루지 않았다.

## 검증

- Linux 전체 테스트(Python 3.13, 모듈별 실행): 59개 모듈 1,220개 통과, 실패 0, 건너뜀 1(`test_credentials`). 이 뒤에는 문서만 바뀌었다.
- `check_sdd.py --base origin/main` PASS. 실제 모델 호출은 0이다.
- 게시 전 점검: 대상은 원격에 없던 `claude/project-thread-32zohu`이다. 원격에 없는 커밋은 이 작업의 커밋, PR 46~48을 모은 병합 커밋, PR 46에 이어지는
  기록 커밋이다. 비밀값, 계정 이메일, 원장 DB, 개인 경로는 없다.
- Windows CI: PR에서 확인한다.
