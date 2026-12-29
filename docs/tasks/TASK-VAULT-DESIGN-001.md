# TASK-VAULT-DESIGN-001 — API 보관함 일원화와 키 등록 알림의 계약 초안

```toml
kind = "task"
id = "TASK-VAULT-DESIGN-001"
status = "in_progress"
owner = "Claude Code"
level = 2
specs = ["docs/specs/SDD-001.md"]
scope = ["docs/tasks/TASK-VAULT-DESIGN-001.md", "docs/sdd/traceability.json", "docs/specs/VAULT-001.md", "docs/adr/ADR-VAULT-001.md", "docs/plans/vault-unify.md"]
acs = ["SDD-001-AC-01"]
```

2026-12-29 사용자가 보관함의 GMS 흔적을 없애 똑같이 API로 관리하고, 등록한 키를 에이전트가 알 수 있게 하라고 요청했다.
이 Task는 설계 문서만 만든다. 과금 안전장치인 GMS-001 AC-03~05를 없애는 내용이 있어 사용자 승인 전에는 구현하지 않는다.
승인되면 구현 Task를 L3로 따로 만든다. 문서 base는 main `86a5b03`이다.

## Route

Route A. 자격 증명과 과금 경로에 닿는다.
