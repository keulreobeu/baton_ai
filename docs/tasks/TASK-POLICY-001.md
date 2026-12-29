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
scope = ["src/baton/assurance.py", "src/baton/dashboard.py", "src/baton/static/dashboard.html", "src/baton/static/dashboard.css", "src/baton/static/dashboard.js", "src/baton/static/common.js", "src/baton/http_helpers.py", "src/baton/credential_server.py", "src/baton/managed.py", "src/baton/inbox.py", "src/baton/orchestrator.py", "src/baton/managed_cli.py", "src/baton/observability.py", "src/baton/rd.py", "src/baton/execution.py", "src/baton/cli_providers.py", "src/baton/evidence.py", "src/baton/autocommit.py", "src/baton/isolation.py", "tests/test_assurance.py", "tests/test_provider_chain.py", "docs/specs/POLICY-001.md", "docs/plans/policy-dashboard.md", "docs/adr/ADR-POLICY-001.md", "docs/tasks/TASK-POLICY-001.md", "docs/validation/policy-dashboard.md", "docs/specs/RD-001.md", "docs/validation/rd-mode.md", "docs/sdd/traceability.json", "docs/tasks/current.md", "docs/HANDOFF.md", "README.md"]
acs = ["POLICY-001-AC-01", "POLICY-001-AC-02", "POLICY-001-AC-03", "POLICY-001-AC-04", "POLICY-001-AC-05", "POLICY-001-AC-06", "POLICY-001-AC-07", "POLICY-001-AC-08", "POLICY-001-AC-09", "POLICY-001-AC-10"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/validation/policy-dashboard.md"
acs = ["POLICY-001-AC-01", "POLICY-001-AC-02", "POLICY-001-AC-03", "POLICY-001-AC-04", "POLICY-001-AC-05", "POLICY-001-AC-06", "POLICY-001-AC-07", "POLICY-001-AC-08", "POLICY-001-AC-09", "POLICY-001-AC-10"]

[independent_review]
result = "passed"
evidence = "docs/validation/policy-dashboard.md#review"
```

착수 base는 `78151d4320d80be95f8fea0ad47ae49e866e2dd4`이다. TASK-RD-001 위에 쌓는다. RD-001 문서는 사용자 확인을 기록하려고 함께 고친다.

## Route

Route A. 승인 조건과 로컬 HTTP 경계를 바꾸는 L3 작업이라 Spec·Plan·ADR과 독립 검토를 둔다.

## 남은 일

첫 실제 실행은 2026-12-29에 끝났다. PR 병합 전의 Windows CI와, 고친 내용의 사용자 PC 확인이 남았다. 끝나기 전에는 verified로 올리지 않는다.
