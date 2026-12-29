# TASK-REVIEW-001 — 자동 교차 검토

```toml
kind = "task"
id = "TASK-REVIEW-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/REVIEW-001.md"]
plan = "docs/plans/auto-review.md"
adr = "docs/adr/ADR-REVIEW-001.md"
scope = ["src/baton/auto_review.py", "src/baton/cli_providers.py", "src/baton/orchestrator.py", "src/baton/managed.py", "src/baton/observability.py", "tests/test_auto_review.py", "docs/specs/REVIEW-001.md", "docs/plans/auto-review.md", "docs/adr/ADR-REVIEW-001.md", "docs/tasks/TASK-REVIEW-001.md", "docs/validation/auto-review.md", "docs/sdd/traceability.json", "docs/tasks/current.md", "docs/HANDOFF.md", "README.md"]
acs = ["REVIEW-001-AC-01", "REVIEW-001-AC-02", "REVIEW-001-AC-03", "REVIEW-001-AC-04", "REVIEW-001-AC-05", "REVIEW-001-AC-06", "REVIEW-001-AC-07", "REVIEW-001-AC-08"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/validation/auto-review.md"
acs = ["REVIEW-001-AC-01", "REVIEW-001-AC-02", "REVIEW-001-AC-03", "REVIEW-001-AC-04", "REVIEW-001-AC-05", "REVIEW-001-AC-06", "REVIEW-001-AC-07", "REVIEW-001-AC-08"]

[independent_review]
result = "not_run"
evidence = "docs/validation/auto-review.md#review"
```

착수 base는 `feeca7facf764b2eafe8ef3ad5b91ee6635d078a`이다. TASK-PROVIDER-001 위에 쌓는다.

## Route

Route A. 외부 실행과 완료 상태 전이를 함께 바꾸는 L3 작업이라 Spec·Plan·ADR과 독립 검토를 둔다.

## 남은 일

Windows CI(사용자 결정으로 보류)와 사용자 PC의 첫 실제 실행 확인. 둘 다 끝나기 전에는 verified로 올리지 않는다.
