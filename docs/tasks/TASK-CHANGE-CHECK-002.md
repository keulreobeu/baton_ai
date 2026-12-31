# TASK-CHANGE-CHECK-002 — 테스트의 쓰기 제한

```toml
kind = "task"
id = "TASK-CHANGE-CHECK-002"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/CHANGE-CHECK-001.md"]
plan = "docs/plans/change-check.md"
adr = "docs/adr/ADR-CHANGE-CHECK-001.md"
scope = ["src/baton/confine.py", "src/baton/orchestrator.py", "src/baton/rd.py", "src/baton/git_lifecycle.py", "src/baton/untouched.py", "src/baton/runtime.py", "src/baton/group_run.py", "src/baton/inbox.py", "src/baton/parallel.py", "src/baton/managed_cli.py", "src/baton/cli.py", "src/baton/static", "scripts/verify_environment.py", "scripts/suite_groups.py", "tests", "README.md", "docs/guides/how-baton-checks.md", "docs/tasks", "docs/specs/CHANGE-CHECK-001.md", "docs/plans/change-check.md", "docs/adr/ADR-CHANGE-CHECK-001.md", "docs/sdd/traceability.json"]
acs = ["CHANGE-CHECK-001-AC-06", "CHANGE-CHECK-001-AC-07"]

[[verification]]
command = "GitHub Actions verify.yml run 52927433641 (pull_request, headSha ee0bc3e): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1655
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-CHANGE-CHECK-002.md"
acs = ["CHANGE-CHECK-001-AC-06", "CHANGE-CHECK-001-AC-07"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-CHANGE-CHECK-002.md#독립-검토"
```

2026-12-31 15:14(KST) 사용자가 카드에서 "BATON과 모든 프로젝트에 적용"을 골랐다. 폴더 밖 쓰기가 막히고, 제한 안에서 못 도는 테스트는 GitHub에 맡기며, BATON의 V1이
약 71초에서 100초쯤으로 늘 것 같다고 알린 뒤의 결정이다. 착수 base는 `087decd`다. 병합은 따로 묻는다.

## Route

Route A, L3. 테스트를 돌리는 자리를 바꾸므로 독립 검토를 받는다.

## PC 시험에서 뜬 창

2026-12-31 15:25(KST)쯤 제한 안에서 `test_lounge_launcher`를 돌리다 사용자 화면에 "파일 열기 - 보안 경고"가 떴다. 시험용 바로가기를 여는 테스트였다. 시험을 멈추고
이 모듈을 목록에 넣었다. 두 번은 취소되어 실행된 것이 없고, 두 번은 임시 폴더의 시험용 프로그램이 잠깐 돌고 끝났다. 실제 라운지와 바탕 화면은 바뀌지 않았다.

## 독립 검토

`baa416d`를 작성에 참여하지 않은 하위 에이전트(작성자와 같은 Claude 계열)가 검토했다. 첫 판정은 FAIL이었다.

| 지적 | 조치 |
|---|---|
| High: 테스트가 V3에 넘기는 목록 파일을 고쳐 실패한 테스트를 뺄 수 있음 | 테스트가 쓸 수 없는 곳에 두고, 실제로 뺀 이름이 목록 안에 있는지 비교 |
| Medium: 옆 폴더가 원래 쓰기 금지면 제한이 없어도 통과 | BATON이 쓸 수 있는 곳에서만 확인 |
| Medium: Codex 설정으로 다른 폴더를 임시 폴더로 만들 수 있음 | 임시 폴더를 명령에 직접 적고, 프로젝트가 따로 정했으면 거부 |
| Medium: 쓸 수 없는 PC에서 실행 횟수를 씀 | 맡기 전에 확인하고, worker는 시작할 때 알림 |
| Medium: AI가 실행 중에 제한을 끌 수 있음 | AI나 테스트가 돌 때마다 비교해 다시 켜고 멈춤. 끈 채로 한 테스트는 승인함에 표시 |
| Medium: Orca와 이어서 하는 R&D는 AI를 부른 뒤에야 확인 | 부르기 전에 확인 |
| Low: 시간 초과를 제한 문제로 알림, 현재 폴더의 `codex.exe`, 남는 임시 폴더 | 고침 |

두 번째 검토(`bde2494`)는 PASS_WITH_FINDINGS였다. 목록을 바꿔치기하는 공격은 끝까지 해 봐도 막혔다. 남은 지적(테스트 없이 끝난 실행과 R&D, Orca에서 제한이 꺼진
것을 모름, 묶음과 R&D의 표시, 임시 폴더를 지우다 링크가 가리키는 파일의 권한을 바꿈, worker의 잦은 확인)을 모두 고쳤다.

세 번째 검토(`2aefc8a`)는 PASS였다. 남은 Low 두 가지(임시 폴더를 따로 정한 프로젝트를 AI를 부른 뒤에야 거부, Orca 검토자가 끈 제한)도 고쳤다.

네 번째 검토(`e47c1f3`, 세 번째 뒤에 바뀐 부분)는 PASS_WITH_FINDINGS였고 구멍은 없었다. Low 두 가지를 고쳤다. Orca의 AI가 제한을 끄고 자기 작업 폴더를 망가뜨려
일찍 끝나면 꺼진 채로 남던 것을 먼저 다시 켜게 했고, 검토자가 끈 것은 검토 기록에 적는다. 이 수정(`ee0bc3e`)의 확인 검토는 PASS였다.

## 사용자 PC의 확인

`bde2494`, codex-cli 0.180.0, 모델 호출 없음.

| 확인 | 결과 |
|---|---|
| 폴더 옆, 홈, 실제 `%TEMP%`, `.git`에 쓰기 | 모두 막힘 |
| 폴더 밖에 쓰는 테스트를 넣은 가짜 AI Task | 실패로 끝나고 밖에 파일이 없음 |
| 바깥 TCP 접속 | 막힘. 자기 PC 안의 접속은 됨 |
| 시간 초과 뒤 안에서 띄운 프로그램 3개 | 모두 함께 끝남 |
| 프로젝트의 Codex 설정이 정한 다른 임시 폴더 | BATON이 명령에 적은 값이 이김 |
| 제한을 거는 시간 | 검증마다 약 0.4초, 테스트 명령마다 약 0.3초 |

제한 안에서 보이는 `TEMP`는 Codex가 정한 폴더다. 이 이름을 비교하던 첫 구현은 모든 Task를 거부해 비교를 뺐다.

`2aefc8a`를 고치지 않고 다시 확인했다. 정상 가짜 AI Task는 REVIEW_REQUIRED(3.5초), 폴더 밖에 쓰는 테스트를 넣은 Task는 FAILED로 끝났다.

## 제한 안에서 못 도는 테스트

창을 여는 테스트를 뺀 나머지를 제한 안에서 돌리고, 실패한 것은 밖에서 다시 돌려 통과하는지 확인했다. `tests/left_to_ci.txt`에는 235개(`e47c1f3`의 전체 1,653개)가 있다.

| 원인 | 수 |
|---|---|
| 창을 염(돌려 보지 않은 것도 있음) | 68 |
| 라운지 폴더의 권한 확인이 거부됨 | 63 |
| 같은 PC의 저장소로 git push와 clone이 안 됨 | 59 |
| 정션이나 하드 링크를 만들지 못함(하드 링크 17개는 같은 저장 단계라 추정) | 34 |
| git hook, 필터, submodule이 `sh.exe`를 못 띄움 | 3 |
| Windows 자격 증명 관리자에 접근하지 못함 | 1 |
| 원인 미확인(`test_flow_evidence`의 `git rev-list` 실패) | 1 |

나머지는 앞서 찾은 `test_readset`, `test_quick_git`, `test_scope_path`의 6개다. SAMPLE_TESTS는 하나도 들어 있지 않다.
`test_existing_w1_restore_is_read_from_its_owned_management_directory`는 여럿을 함께 돌릴 때 밖에서도 한 번 실패했고, 혼자 두 번 돌리면 통과했다.

## V1 시간

`2aefc8a`, 사용자 PC, 273개 목록에서 실제로 돈 198개, 모두 통과. 사용자가 PC를 쓰는 중이라 앞의 71초와 견주지 않고 안과 밖만 견준다.

| | 첫 번째 | 두 번째 |
|---|---|---|
| 제한 밖 | 90.8초 | 92.1초 |
| 제한 안 | 114.5초 | 117.3초 |

약 24초(27%) 늘었다.

## Windows CI

`f9a29ca`에서 `test_harness_gateway`의 열 프로세스 테스트가 SQLite의 5초 기다림을 넘겨 한 번 실패했다. 확인하는 내용은 그대로 두고 기다리는 시간을 늘렸다.
main과 합친 `4f9aada`에서는 `test_provider_chain`의 한 테스트가 끝난 프로그램이 작업 폴더를 놓기 전에 폴더를 지우려다 실패해, 놓을 때까지 기다리게 했다.
`ee0bc3e`는 두 Python 버전에서 1,655개씩 모두 통과했다.

## 남은 일

- 병합. 사용자에게 따로 묻는다.
