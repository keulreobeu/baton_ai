# TASK-POLICY-001 — 검증 강도 선택과 관제 화면

```toml
kind = "task"
id = "TASK-POLICY-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/POLICY-001.md"]
plan = "docs/plans/policy-dashboard.md"
adr = "docs/adr/ADR-POLICY-001.md"
scope = ["src/baton/assurance.py", "src/baton/dashboard.py", "src/baton/static/dashboard.html", "src/baton/static/dashboard.css", "src/baton/static/dashboard.js", "src/baton/static/common.js", "src/baton/http_helpers.py", "src/baton/credential_server.py", "src/baton/managed.py", "src/baton/inbox.py", "src/baton/orchestrator.py", "src/baton/managed_cli.py", "src/baton/observability.py", "src/baton/rd.py", "src/baton/auto_review.py", "tests/test_rd.py", "src/baton/execution.py", "src/baton/cli_providers.py", "src/baton/evidence.py", "src/baton/autocommit.py", "src/baton/isolation.py", "tests/test_assurance.py", "tests/test_provider_chain.py", "scripts/ci_plan.py", "tests/test_ci_plan.py", "docs/tasks/TASK-CI-OPT-001.md", "docs/specs/POLICY-001.md", "docs/plans/policy-dashboard.md", "docs/adr/ADR-POLICY-001.md", "docs/tasks/TASK-POLICY-001.md", "docs/validation/policy-dashboard.md", "docs/specs/RD-001.md", "docs/validation/rd-mode.md", "docs/sdd/traceability.json", "docs/tasks/current.md", "docs/HANDOFF.md", "docs/specs/CI-VTIER-001.md", "README.md", "AGENTS.md", "docs/sdd.md", "tests/test_managed_harness.py", "docs/tasks/TASK-REALWORK-001.md"]
acs = ["POLICY-001-AC-01", "POLICY-001-AC-02", "POLICY-001-AC-03", "POLICY-001-AC-04", "POLICY-001-AC-05", "POLICY-001-AC-06", "POLICY-001-AC-07", "POLICY-001-AC-08", "POLICY-001-AC-09", "POLICY-001-AC-10", "POLICY-001-AC-11"]

[[verification]]
command = "GitHub Actions verify.yml run 52498511126 (pull_request, headSha e1ebfcf): plan, offline windows-latest 3.11/3.12 official V3, gate"
result = "passed"
evidence = "docs/validation/policy-dashboard.md"
acs = ["POLICY-001-AC-01", "POLICY-001-AC-02", "POLICY-001-AC-03", "POLICY-001-AC-04", "POLICY-001-AC-05", "POLICY-001-AC-06", "POLICY-001-AC-07", "POLICY-001-AC-08", "POLICY-001-AC-09", "POLICY-001-AC-10"]

[independent_review]
result = "passed"
evidence = "docs/validation/policy-dashboard.md#review"
```

착수 base는 `78151d4320d80be95f8fea0ad47ae49e866e2dd4`이다. TASK-RD-001 위에 쌓는다. RD-001 문서는 사용자 확인을 기록하려고 함께 고친다.

## Route

Route A. 승인 조건과 로컬 HTTP 경계를 바꾸는 L3 작업이라 Spec·Plan·ADR과 독립 검토를 둔다.

## CI 계획 전달의 크기 한도

2026-12-29 Windows CI(run 52497436977)의 `plan`이 `REMOTE_TRANSPORT_LIMIT`으로 실패했다. 테스트가 늘어 압축한 계획이 32,400자가
되어 한도 30,000자를 넘었다. 대부분은 전체 테스트 ID 목록이었다. 목록은 선택한 모듈에서 정해지므로 전달에서 빼고 각 checkout이
다시 만든다. digest는 목록을 포함한 전체 계획에 대한 값 그대로라 한 개라도 다르면 거부된다. CI-OPT-001의 검사 범위, 단계, 판정은
바꾸지 않는다. 5d0fd77의 독립 검토는 PASS_WITH_FINDINGS(P3 3건: 오류 이름, 한도 시험, 기록)이며 모두 고쳤다.

## Windows의 파일 이름

2026-12-29 PR 33의 자동 검토(Codex)가 찾은 결함이다. 소문자로 바뀐 변경 목록의 이름을 Git과 새 파일에 그대로 쓰던 것을 Git의 이름으로
바꿨다. 215ebb2의 독립 검토는 PASS_WITH_FINDINGS이고, 색인 갱신과 겹치는 이름의 지적도 고쳤다.

## BATON 저장소의 작은 변경 (AC-11)

2026-12-30(KST) 사용자가 실제 작업 10건을 BATON으로 하기로 하고, 이 저장소에도 승인 한 번 규칙을 적용하기로 결정했다. 시작 base는 `fdb427e`다.
Route A, L3. 승인 조건을 바꾸므로 Spec 개정 3과 ADR을 고치고 독립 검토를 받는다. 검증 단계(V1~V3)는 바꾸지 않는다.

- 실행은 V1로 끝난다. 승인하려면 `baton validate`로 공식 V3를 통과해야 하므로 작업마다 전체 테스트가 돈다. 사용자 PC에서 걸리는 시간은 아직 모르며 첫 작업에서 잰다.
- 독립 검토: e5f9c56은 FAIL이었다. P1은 V1 결과만으로 승인되던 것, P2는 같은 이름의 패키지와 빠진 승인 코드였다. 4bdce03에서 고쳤고
  재검토는 PASS_WITH_FINDINGS(P3 2건)다. 규칙을 지키는 테스트를 제외 목록에 더하고 ADR의 받아들인 위험을 넓혀 적었다. 이 마지막 수정은
  테스트로만 확인했다. 검토자는 작성에 참여하지 않은 하위 에이전트이며 작성자와 같은 Claude 계열이다.
- 바뀐 파일마다 SDD 검사기가 갱신된 Task 문서를 요구하므로, 작은 작업의 허용 경로에는 그 작업을 기록하는 Task 문서를 함께 넣는다.

## 첫 작업에서 나온 결함

2026-12-30 사용자 PC에서 REALWORK-1의 `validate`가 60분 18초에 중단됐다. Task의 총 시간은 4시간이었으나 `run_process`가 프로그램
하나를 60분으로 잘랐다. 계획 검사와 전체 테스트는 Task의 남은 시간까지 돌게 했다. 다른 프로그램의 60분 상한은 그대로다. 중단된 `validate`는
작성자를 다시 부르지 않고 되풀이할 수 있게 했고, 승인함이 이를 안내한다. 작성 중에 멈춘 실행은 지금처럼 다시 실행해야 한다.

## 전체 테스트를 관련 테스트로 (AC-11 개정 4)

2026-12-30 사용자가 카드에서 "관련 테스트로 줄이기"를 골랐다. Route A, L3, 시작 base는 `e602a74`다. V2나 V3를 끝까지 통과한 같은 파일만
승인할 수 있고, 승인함과 화면은 `baton validate --task ID --stage checkpoint`를 안내한다. 검증 단계를 고르는 규칙은 그대로 두고, V2의 필수 회귀 표에
허용 목록의 모듈을 모두 더했다.
문서만 바꿔 관련 테스트가 없으면 지금 규칙대로 전체 테스트로 올라간다.

- 독립 검토: a34e8f7은 FAIL이었다. P1은 영향 그래프가 없을 때 README를 함께 고치면 바뀐 모듈의 테스트가 빠진 채 승인되던 것이다. P2는 검증 시작이
  거부된 뒤 작성자 실행을 검증으로 오인하던 것, 프로세스가 사라진 `validate`를 되풀이할 수 없던 것, 시간을 다 쓴 Task의 `validate`가 승인 가능한
  상태를 없애던 것이다. 모두 고쳤고 `validate --base`와 일시정지의 같은 구멍도 막았다. `strict`의 새 폴더 확인이 Task의 테스트만 돌리는
  점은 계약대로라 ADR에 한계로 적었다.
- 재검토: d86e8c5도 FAIL이었다. 앞 지적은 닫혔지만, 다시 실행 대기 중인 Task에 `validate`를 쓰면 작성하다 멈춘 파일이 검증되는 새 P1이
  있었다. 검증은 작성이 끝난 상태에서만 시작하게 고치고 회귀 테스트를 더했다.
- 세 번째 검토: 44f8a54는 PASS_WITH_FINDINGS다. P3(멈춘 검증을 정리하면 다시 검증할 수 없던 것)는 고쳤고 테스트로만 확인했다. P2는 이 변경 전부터
  있던 것으로 남긴다. 작성하다 멈춘 Task를 다시 실행했는데 작성자를 부르기 전에 막히면(BLOCKED) `validate`가 받아들인다. 사람이 손으로 마저
  고칠 수 있게 둔 상태라 막지 않는다. 실제 `validate --stage checkpoint`부터 승인까지는 사용자 PC의 첫 작업에서 확인한다.
  검토자는 작성에 참여하지 않은 하위 에이전트이며 작성자와 같은 Claude 계열이다.

## 남은 일

Windows CI와 첫 실제 실행은 2026-12-29에 통과했다. `e1ebfcf` 뒤에 고친 코드의 Windows CI는 PR 33의 최종 HEAD에서 확인한다. 고친 승인 흐름을 사용자가 직접 써 보는 일이 남았고, 그전에는 verified로 올리지 않는다.
