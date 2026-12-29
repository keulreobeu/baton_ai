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
scope = ["src/baton/assurance.py", "src/baton/dashboard.py", "src/baton/static/dashboard.html", "src/baton/static/dashboard.css", "src/baton/static/dashboard.js", "src/baton/static/common.js", "src/baton/http_helpers.py", "src/baton/credential_server.py", "src/baton/managed.py", "src/baton/inbox.py", "src/baton/orchestrator.py", "src/baton/managed_cli.py", "src/baton/observability.py", "src/baton/rd.py", "src/baton/auto_review.py", "tests/test_rd.py", "src/baton/execution.py", "src/baton/cli_providers.py", "src/baton/evidence.py", "src/baton/autocommit.py", "src/baton/isolation.py", "tests/test_assurance.py", "tests/test_provider_chain.py", "scripts/ci_plan.py", "tests/test_ci_plan.py", "docs/tasks/TASK-CI-OPT-001.md", "docs/specs/POLICY-001.md", "docs/plans/policy-dashboard.md", "docs/adr/ADR-POLICY-001.md", "docs/tasks/TASK-POLICY-001.md", "docs/validation/policy-dashboard.md", "docs/specs/RD-001.md", "docs/validation/rd-mode.md", "docs/sdd/traceability.json", "docs/tasks/current.md", "docs/HANDOFF.md", "README.md"]
acs = ["POLICY-001-AC-01", "POLICY-001-AC-02", "POLICY-001-AC-03", "POLICY-001-AC-04", "POLICY-001-AC-05", "POLICY-001-AC-06", "POLICY-001-AC-07", "POLICY-001-AC-08", "POLICY-001-AC-09", "POLICY-001-AC-10"]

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

## 남은 일

Windows CI와 첫 실제 실행은 2026-12-29에 통과했다. `e1ebfcf` 뒤에 고친 코드의 Windows CI는 PR 33의 최종 HEAD에서 확인한다. 고친 승인 흐름을 사용자가 직접 써 보는 일이 남았고, 그전에는 verified로 올리지 않는다.
