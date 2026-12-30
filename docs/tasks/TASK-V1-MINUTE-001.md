# TASK-V1-MINUTE-001 — V1을 1분 안으로 줄이기

```toml
kind = "task"
id = "TASK-V1-MINUTE-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/VERIFY-LITE-001.md"]
plan = "docs/plans/v1-minute.md"
adr = "docs/adr/ADR-V1-MINUTE-001.md"
scope = ["measure", ".github/workflows/measure-v1.yml", "src/baton/orchestrator.py", "scripts/check_sdd.py", "tests/__init__.py", "tests/quick_git.py", "tests/repository.py", "tests/test_quick_git.py", "tests/test_adapter_contract.py", "tests/test_managed_harness.py", "tests/test_parallel.py", "tests/test_provider_chain.py", "tests/test_rd.py", "tests/test_sdd.py", "tests/test_scope_path.py", "tests/test_verify_environment.py", "docs/specs/VERIFY-LITE-001.md", "docs/plans/v1-minute.md", "docs/adr/ADR-V1-MINUTE-001.md", "docs/tasks/TASK-V1-MINUTE-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["VERIFY-LITE-001-AC-07", "VERIFY-LITE-001-AC-08"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/tasks/TASK-V1-MINUTE-001.md"
acs = ["VERIFY-LITE-001-AC-07", "VERIFY-LITE-001-AC-08"]
```

착수 base는 `e4c5059ff26aaf956953ec346a42d177cbb32e66`이다.

## Route

Route A. 검증 실행 경로와 `check_sdd.py`를 바꾸는 L3 작업이다. 시험판으로 시간을 잰 뒤 문서를 썼다.
