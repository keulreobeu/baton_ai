# TASK-VAULT-001 — API 보관함 일원화와 키 등록 알림

```toml
kind = "task"
id = "TASK-VAULT-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/VAULT-001.md", "docs/specs/GMS-001.md"]
plan = "docs/plans/vault-unify.md"
adr = "docs/adr/ADR-VAULT-001.md"
scope = ["tests/test_adapter_contract.py", "src/baton/adapter_settings.py", "tests/test_flow_runtime.py", ".github/workflows/verify.yml", "AGENTS.md", "README.md", "docs/adr/ADR-GMS-001.md", "docs/adr/ADR-VAULT-001.md", "docs/plans/vault-unify.md", "docs/sdd.md", "docs/sdd/traceability.json", "docs/specs/GMS-001.md", "docs/specs/HANDOFF-001.md", "docs/specs/VAULT-001.md", "docs/tasks/TASK-GMS-001.md", "docs/tasks/TASK-VAULT-001.md", "docs/tasks/TASK-VAULT-DESIGN-001.md", "docs/tasks/current.md", "docs/validation/vault-unify.md", "pyproject.toml", "scripts/setup-environment.ps1", "src/baton/cli.py", "src/baton/codex_gms.py", "src/baton/credential_import.py", "src/baton/credential_registry.py", "src/baton/credential_server.py", "src/baton/credential_vault.py", "src/baton/execution.py", "src/baton/gateway.py", "src/baton/gms.py", "src/baton/gms_budget.py", "src/baton/gms_models.py", "src/baton/gms_work.py", "src/baton/isolation.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/memory_mcp.py", "src/baton/orchestrator.py", "src/baton/planning.py", "src/baton/providers.py", "src/baton/runtime.py", "src/baton/static/common.js", "src/baton/static/credentials.css", "src/baton/static/credentials.html", "src/baton/static/credentials.js", "src/baton/static/gms.html", "src/baton/static/gms.js", "tests/__init__.py", "tests/test_ci_workflow.py", "tests/test_codex_gms_probe.py", "tests/test_credential_import.py", "tests/test_credential_registry.py", "tests/test_credential_regressions.py", "tests/test_credential_server.py", "tests/test_credentials.py", "tests/test_credentials_optional.py", "tests/test_gms.py", "tests/test_gms_budget.py", "tests/test_gms_optional.py", "tests/test_gms_switch.py", "tests/test_handoff.py", "tests/test_harness_gateway.py", "tests/test_harness_operations.py", "tests/test_input_check.py", "tests/test_lean_metrics.py", "tests/test_managed_harness.py", "tests/test_managed_providers.py", "tests/test_memory.py", "tests/test_observability.py", "tests/test_run_contract.py"]
acs = ["VAULT-001-AC-01", "VAULT-001-AC-02", "VAULT-001-AC-03", "VAULT-001-AC-04", "VAULT-001-AC-05", "VAULT-001-AC-06", "VAULT-001-AC-07", "VAULT-001-AC-08", "VAULT-001-AC-09", "GMS-001-AC-06", "GMS-001-AC-07"]

[[verification]]
command = "GitHub Actions verify.yml run 52582965524 (pull_request, headSha f47dbbc): plan, offline windows-latest 3.11/3.12 official V3, gate"
result = "passed"
tests_run = 1039
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/validation/vault-unify.md"
acs = ["VAULT-001-AC-01", "VAULT-001-AC-02", "VAULT-001-AC-03", "VAULT-001-AC-04", "VAULT-001-AC-05", "VAULT-001-AC-06", "VAULT-001-AC-07", "VAULT-001-AC-08", "VAULT-001-AC-09", "GMS-001-AC-06", "GMS-001-AC-07"]

[independent_review]
result = "passed"
evidence = "docs/validation/vault-unify.md#독립-검토"
```

2026-12-29 사용자가 보관함의 GMS 흔적을 없애 똑같이 API로 관리하고, 등록한 키를 에이전트가 알 수 있게 하라고 요청했다.
같은 날 결정 카드에서 "승인하고 GMS 실행도 제거"를 골랐다. 착수 base는 main `86a5b03`에 PR 35의 `20deba1`을 합친 것이며, 이후 PR 35의 `31c0bba`, `62912af`, `7c920c3`에 맞췄다.

## Route

Route A, L3. 자격 증명과 과금 경로를 바꾼다. 설계는 승인된 VAULT-001과 ADR-VAULT-001이 덮는다.

## 다른 작업과 겹치는 파일

PR 35가 공급자 등록과 실행 규격을 바꾸므로 그 위에서 구현했다. PR 35는 main `229037d`로 병합됐다. PR 34와는 `orchestrator.py`가 겹친다.

## 남은 일

확인할 일은 끝났다. 다만 AC-01, 02, 08의 시험(`RealVaultTests`)은 `cryptography`가 없으면 건너뛰는 표시가 붙어 있고, SDD 검사기는 그런 시험을
verified의 증거로 받지 않는다. Windows CI에서는 건너뛰지 않고 통과했다. 시험을 나누거나 규칙을 바꾸기 전에는 in_progress로 둔다.

main과 맞춘 `f47dbbc`가 Windows 전체 회귀를 통과했고 PR 38(`f297567`)로 병합했다. 2026-12-31(KST) 사용자 PC에서 main `e4c5059`의
`baton credentials-list`가 보관함과 같은 9개를 보여 줬다. 자세한 결과와 확인하지 못한 것은 [검증 기록](../validation/vault-unify.md)에 있다.
