# TASK-V3-SPLIT-001 — 전체 테스트를 나눠 돌리기

```toml
kind = "task"
id = "TASK-V3-SPLIT-001"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/V3-SPLIT-001.md"]
plan = "docs/plans/v3-split.md"
adr = "docs/adr/ADR-V3-SPLIT-001.md"
scope = ["tests/test_lounge_launcher.py", "tests/test_lounge_notify.py", "tests/test_lounge_setup.py", "tests/test_lounge_work.py", "tests/test_lounge_server.py", "src/baton/verification_shadow.py", "src/baton/handoff.py", "tests/test_flow_evidence.py", "tests/test_flow_runtime.py", "tests/test_handoff_flow_cli.py", "docs/tasks/TASK-WIKIMEM-001.md", "tests/test_verification_shadow.py", "tests/__init__.py", "tests/repository.py", "tests/test_adapter_contract.py", "tests/test_managed_harness.py", "tests/test_parallel.py", "tests/test_provider_chain.py", "tests/test_rd.py", ".github/workflows/verify.yml", "scripts/verify_environment.py", "scripts/suite_groups.py", "scripts/ci_plan.py", "scripts/check_sdd.py", "tests/test_verify_environment.py", "tests/test_ci_plan.py", "tests/test_ci_workflow.py", "tests/test_sdd.py", "AGENTS.md", "README.md", "docs/sdd.md", "docs/specs/CI-OPT-001.md", "docs/adr/ADR-CI-TIME-001.md", "docs/specs/V3-SPLIT-001.md", "docs/plans/v3-split.md", "docs/adr/ADR-V3-SPLIT-001.md", "docs/tasks/TASK-V3-SPLIT-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["V3-SPLIT-001-AC-01", "V3-SPLIT-001-AC-02", "V3-SPLIT-001-AC-03", "V3-SPLIT-001-AC-04"]

[[verification]]
command = "GitHub Actions verify.yml run 52892869643 (pull_request, headSha 06a01dd): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1549
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-V3-SPLIT-001.md"
acs = ["V3-SPLIT-001-AC-01", "V3-SPLIT-001-AC-02", "V3-SPLIT-001-AC-03", "V3-SPLIT-001-AC-04"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-V3-SPLIT-001.md#독립-검토"
```

착수 base는 `e4c5059`이다. 사용자가 2026-12-31 10:01 KST에 아래 측정을 보고 이 방식을 쓰기로 했고, 10:48 KST에 구조 개선까지 하고 한 번에 병합하기로 했다.

## Route

Route A. 검증 진입점과 CI workflow를 바꾸는 L3 작업이다. 나눠 돌린 시간을 먼저 잰 뒤 계약을 적었다.

## 측정 — 이전 상태

지난 로그의 검사 85개를 셌다. 전체 테스트 단계는 PR 45 이전 37.8~64.5분(중앙값 54분, 73개), 이후 29.5~40.7분(중앙값 38.9분, 5개)이다.
준비, plan, gate는 각각 약 30초이고 대기는 5초를 넘지 않았다. `test_verification_shadow`가 23.6%이고 상위 14개 모듈이 85%다.

## 측정 — GitHub windows-latest(CPU 4개), Python 3.12

| 방식 | 전체 테스트 시간 | 결과 |
|---|---|---|
| 한 대, 한 줄, 임시 폴더 D: | 1,614초 / 1,845초 | 통과 |
| 다섯 대, 한 대에 한 줄 | 가장 느린 기계 480초 | 통과 |
| 위 다섯 묶음을 한 대에서 동시에 | 1,070초 / 1,127초 | 통과 |
| 한 대, 동시에 4개, SQLite 개선 전 | 1,078초(D:는 571초) | 테스트 실패 없음, 아래 참고 |
| 한 대, 동시에 8개, D:, SQLite 개선 전 | 648초 | 테스트 실패 없음, 아래 참고 |
| 한 대, 동시에 4개, SQLite 개선 뒤 | 877초(D:는 725초 / 930초) | 통과 |
| 세 대, 한 대에 4개, D:, SQLite 개선 뒤 | 187 / 316 / 296초 | 통과 |

SQLite 개선 전 실행(52801366868)은 테스트가 실패하지 않았지만, 뒤에 고친 `git_sites` 확인 오류 때문에 명령은 코드 1로 끝났다.
같은 방식도 기계에 따라 크게 달라진다. 임시 폴더를 D:로 옮기는 것은 채택하지 않았다. 개선 뒤에는 이득이 분명하지 않고,
저장소와 임시 폴더가 다른 드라이브인 조건의 확인을 잃는다.

채택한 방식의 실제 CI(실행 52809624992, `5e4542c`): 여섯 기계가 315~381초에 모두 통과했고 전체는 7분 33초다.
`4b23ecb`(실행 52812194327)도 206~391초에 모두 통과했고 전체는 7분 44초다.

## 측정 — 사용자 PC(논리 CPU 12개), Python 3.12.16

| 커밋 | 동시 수 | 임시 폴더 | 시간 | 결과 |
|---|---|---|---|---|
| `573774f` | 4 | C: | 1,101.5초(18분 22초) | 1,219개 통과 |
| `573774f` | 8 | C: | 862.8초 / 863.3초(14분 23초) | 1,219개 통과 |
| `573774f` | 8 | E: | 825.7초(13분 46초) | 1,219개 통과 |
| `4b23ecb` | 8 | C: | 761.7초(12분 42초) | 1,220개 통과 |
| `4b23ecb` | 12 | C: | 735.9초(12분 16초) | 1,220개 통과 |

모두 건너뜀 0이고 PC가 거의 쉬는 상태(직전 CPU 2.6~7%)에서 쟀다. `4b23ecb`는 `shadow_snapshot`의 git 실행을 줄인 코드이며 설정마다 한 번만 쟀다.
이전에는 60분 제한에 걸렸다. 12개는 26초만 더 빨라 기본 상한을 8개로 둔다.

## 되풀이되는 실행

최근 병합 22건은 모두 PR에서 통과한 파일 트리와 같은 트리를 main에서 다시 검사했다. 12-29 이후 11회, 기계 시간 19.8시간(전체 89.9시간의 22%)이다.
아무도 이 실행을 기다리지 않는다. main 최신화만을 위한 PR 재실행은 8회 14.6시간이고 그때마다 약 1시간을 기다렸다. 이 작업은 둘 다 바꾸지 않는다.

## 독립 검토

작성에 참여하지 않은 하위 에이전트가 읽기 전용으로 두 번 봤다. 첫 판정은 FAIL(P1 1건, P2 1건, P3 3건)이고 모두 고쳤다. `5e4542c`의 재확인은 PASS_WITH_FINDINGS(P3 4건)다.

- git 설정의 값을 읽던 것은 이름만 읽게 고쳤다.
- 저장소 경로에 줄바꿈이 있으면 shadow 결과가 UNKNOWN이 된다. 받아들인다.
- 테스트의 SQLite 설정이 연결할 때 DB를 한 번 건드린다. 받아들인다.
- `test_parallel`의 10초 제한은 바쁜 기계에서 흔들릴 수 있다. 지켜본다.

검토자는 Windows에서 실행하지 않았고 작성자와 같은 회사의 모델이다. 이종 모델 검토는 아니다.

## 검토 뒤에 바꾼 것

사용자가 PC의 CPU 점유를 걱정해, PC에서 나눠 돌리는 프로세스의 우선순위를 낮췄다(`034a615`). 코드 몇 줄과 테스트 하나이며 CI에는 적용하지 않는다.
별도 에이전트의 읽기 전용 검토는 PASS_WITH_FINDINGS(P3 2건)이고 둘 다 이 문서에 반영했다. 위의 PC 시간은 우선순위를 낮추기 전 값이다.

## 구조 개선 — 2026-12-31

전체 테스트의 프로세스는 약 5만 2천 개였다(Linux에서 부모 프로세스가 직접 띄운 것만 셈). 가장 많은 네 모듈의 전후다.

| 모듈 | 전 | 후 |
|---|---|---|
| `test_verification_shadow` | 15,023 | 10,866 |
| `test_handoff_flow_cli` | 3,402 | 2,936 |
| `test_flow_runtime` | 3,160 | 2,558 |
| `test_flow_evidence` | 2,756 | 2,006 |

라운지와 묶음 실행이 들어온 main(`e60c4d5`)에서 테스트가 1,523개로 늘었다. CI 전체는 구조 개선 전 `a324664` 9분 48초, 뒤 `cfdf0cc` 8분 17초다.
사용자 PC에서 `a324664`는 동시에 8개로 18분 24초였다. 표에 없는 새 모듈 `test_group`이 쪼개지지 않고 끝에 혼자 360초를 돌았다.
그래서 시간표를 CI가 적은 모듈별 시간으로 바꾸고, 표에 없는 모듈은 테스트 하나를 1초로 넉넉히 잡아 잘게 나눈다.

우선순위를 낮춘 `034a615`를 PC에서 잰 값: 동시에 8개 13분 23초(CPU 평균 85%, 최고 99%), 4개 16분 9초(CPU 평균 48%, 최고 56%).

별도 에이전트의 읽기 전용 검토(`cfdf0cc`): PASS_WITH_FINDINGS(P2 1건, P3 4건). 설정 161가지로 전후의 답을 비교해 차이가 없었다. Windows에서 준비 복사본이 남는 것,
한 테스트 안의 겹친 준비, 없는 커밋의 확인, 객체 없음의 오류 이름은 고쳤다. `core.checkStat=minimal`이 같은 초의 같은 크기 변경을 숨길 가능성은 지켜본다. 확인된 사례는 없다.
CI에서 한 번 실패했다(`da3aae1`, Python 3.12의 2번 기계). `SetupPageTests`의 테스트 하나가 `node`를 띄우고 20초 안에 답을 받지 못했다. 그 기계는 다른 기계보다 약 두 배 느렸고,
같은 테스트가 같은 실행의 Python 3.11에서는 통과했다. 이 제한은 멈춘 프로세스를 끊는 용도라, 라운지 테스트가 프로세스를 띄우는 세 곳의 제한을 120초로 늘렸다. 확인하는 내용은 그대로다.

PR의 Codex 자동 검토는 `d98f11b`에서 지적이 없었다.

## 남은 위험

- 여러 테스트가 동시에 돌아 시간 제한이 짧은 테스트가 흔들릴 수 있다. 우선순위를 낮췄으므로 PC가 바쁘면 더 그렇다. 잘못 실패할 수는 있어도 잘못 통과하지는 않는다.
- `test_git_lifecycle`이 시간 제한으로 끊기면 나눈 프로세스가 약 1분 더 돌 수 있다.
- 테스트 속도 개선 `4869a0c`는 V1 작업의 커밋이다. 그쪽이 바뀌면 다시 맞춘다.

## V1과 합치기와 마지막 측정 (2026-12-31 KST)

- `8f88c2a`의 GitHub 전체 실행(52884993475)은 8분 41초에 모두 통과했다.
- 사용자 PC에서 `da3aae1`을 동시에 8개로 돌려 1,523개를 건너뜀 없이 모두 통과했다. 22분 11초가 걸렸지만 다른 테스트와 PC 사용이 겹친 값이라(CPU 평균 92.9%) 속도의 근거로 쓰지 않는다. 프로세스 여덟 개가 끝난 시각의 차이는 17초였고 남은 `flow-fixture-` 폴더는 없었다.
- 사용자가 V1을 쓰기로 정해 `ca61692`와 PR 53이 들어간 main `4b294cb`를 합쳤다. 공식 V3는 시작할 때 V1의 표시를 지우고 진짜 git만 쓴다. PC의 V3에서도 V1의 방법을 켜는 것은 계약을 고치고 사용자가 정해야 하므로 하지 않았다.
- 합친 `12b509e`를 별도 에이전트가 읽기 전용으로 검토했다: PASS_WITH_FINDINGS, P3 2건. 세 부모의 테스트가 하나도 빠지지 않았고, 공식 V3가 V1의 방법을 쓰는 경로가 없으며, 고정 폴더를 쓰는 네 모듈에서 파일로 낸 답 5,139개가 진짜 git과 같았다(diff의 줄 수와 `--git-common-dir`의 표기는 비교하지 않음, Linux). VERIFY-LITE-001이 V3를 한 줄로 실행한다고 적은 문장은 고쳤다. `verify.main()`을 직접 부르는 시험이 같은 V1 묶음의 뒤 시험을 느리게 할 수 있는 것은 결과가 달라지지 않아 남겼다.
- `12b509e`의 GitHub 실행(52886981121)은 한 기계에서 실패했다. 테스트는 모두 통과했고, `ShortcutTests`가 바로가기로 띄운 `pythonw.exe`가 끝나기 전에 임시 폴더를 지우려 했다. 최대 30초 동안 다시 지우고, 그래도 남으면 전처럼 실패하게 했다.
- `72860ff`의 GitHub 실행(52888713814)은 7분 16초에 모두 통과했다. 사용자 PC에서는 동시에 8개로 909.8초(15분 10초)가 걸렸고 1,548개 중 `test_l21`(case c) 하나가 실패했다. 재는 시점의 74%에서 사용자의 입력이 잡혔다. CPU는 평균 87.3%, 최고 96.4%였고, 여덟 프로세스가 끝난 시각의 차이는 12초였다.
- 그 실패는 나눠 돌리기 때문에 생긴 시험의 문제였다. 라운지는 같은 알림이 두 번 뜨지 않게 Windows 로그인 세션이 함께 쓰는 이름표(named mutex)를 만드는데, 시험도 그 이름을 그대로 써서 두 프로세스가 같은 순간에 같은 알림을 시험하면 한쪽이 막혔다. PC에서 12개 동시에 11,333번 가운데 4,011번 재현했고, 이름을 프로세스마다 다르게 하면 3,631번 가운데 0번이었다. 시험이 프로세스마다 다른 이름을 쓰게 했다. 제품 코드는 바꾸지 않았다.

## 병합 — 2026-12-31 12:52 KST

- `06a01dd`의 GitHub 실행(52892869643)은 7분 51초에 통과했다. Python마다 세 기계가 312개, 606개, 631개, 합쳐서 1,549개를 건너뜀 없이 돌렸다.
- 고친 라운지 시험은 사용자 PC에서 12개 동시에 `test_l21` 3,007번, 두 묶음의 시험 1,443개를 돌려 실패가 없었다. `06a01dd`로 PC의 전체 테스트를 다시 돌리지는 않았다.
- 사용자가 카드에서 '지금 병합'을 골라 PR 52를 main에 병합했다(`9d0d9a8`). PC의 V3가 15분 10초로 목표를 10초 넘은 것을 알고 정했다.
- `12b509e` 뒤의 커밋 두 개(라운지 시험의 폴더 정리와 이름표, 문서)는 독립 검토를 받지 않았고 시험으로 확인했다.
