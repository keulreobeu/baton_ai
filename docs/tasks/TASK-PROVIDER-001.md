# TASK-PROVIDER-001 — 세 공급자 직접 실행과 순차 전환

```toml
kind = "task"
id = "TASK-PROVIDER-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/PROVIDER-001.md"]
plan = "docs/plans/provider-chain.md"
adr = "docs/adr/ADR-PROVIDER-001.md"
scope = ["src/baton/subscription.py", "src/baton/cli_providers.py", "src/baton/execution.py", "src/baton/quota_window.py", "src/baton/orchestrator.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/observability.py", "tests/test_provider_chain.py", "docs/specs/PROVIDER-001.md", "docs/plans/provider-chain.md", "docs/adr/ADR-PROVIDER-001.md", "docs/tasks/TASK-PROVIDER-001.md", "docs/validation/provider-chain.md", "docs/sdd/traceability.json", "docs/tasks/current.md", "docs/HANDOFF.md", "README.md"]
acs = ["PROVIDER-001-AC-01", "PROVIDER-001-AC-02", "PROVIDER-001-AC-03", "PROVIDER-001-AC-04", "PROVIDER-001-AC-05", "PROVIDER-001-AC-06", "PROVIDER-001-AC-07", "PROVIDER-001-AC-08", "PROVIDER-001-AC-09", "PROVIDER-001-AC-10"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/validation/provider-chain.md"
acs = ["PROVIDER-001-AC-01", "PROVIDER-001-AC-02", "PROVIDER-001-AC-03", "PROVIDER-001-AC-04", "PROVIDER-001-AC-05", "PROVIDER-001-AC-06", "PROVIDER-001-AC-07", "PROVIDER-001-AC-08", "PROVIDER-001-AC-09", "PROVIDER-001-AC-10"]

[independent_review]
result = "not_run"
evidence = "docs/validation/provider-chain.md#review"
```

착수 base는 `f2882f119be6d4de0fc56e754da988bb947f13e0`이다.

## Route

Route A. 새 외부 실행 경로, 과금 차단, 전환 규칙을 함께 바꾸는 L3 작업이라 Spec·Plan·ADR과 독립 검토를 둔다.

## 남은 일

원격 Windows CI, 사용자 PC에서의 첫 실제 실행 확인. 둘 다 끝나기 전에는 verified로 올리지 않는다.
