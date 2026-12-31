# TASK-SKILL-GUARD-003 — 외부 서버 연결 설정을 이름과 관계없이 잡기

```toml
kind = "task"
id = "TASK-SKILL-GUARD-003"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SKILL-GUARD-001.md"]
plan = "docs/plans/skill-guard.md"
adr = "docs/adr/ADR-SKILL-GUARD-001.md"
scope = ["src/baton/skill_rules.py", "tests", "docs/specs/SKILL-GUARD-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["SKILL-GUARD-001-AC-05"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/tasks/TASK-SKILL-GUARD-003.md"
acs = ["SKILL-GUARD-001-AC-05"]

[independent_review]
result = "not_run"
evidence = "docs/tasks/TASK-SKILL-GUARD-003.md#독립-검토"
```

사용자 PC의 스킬을 점검하다가 Canva 플러그인의 `mcp.json`이 외부 서버에 연결하는데도 막는 항목으로 나오지 않는 것을 찾았다. 총괄 AI가 먼저 고치자고 정했다. 병합과 PC 업데이트는 사용자에게 묻는다. 착수 base는 `05d67aa`다.

## Route

Route B, L3. 이미 승인된 규칙(MCP 설정을 막는 항목으로 보임)의 빠진 이름을 채우는 작은 수정이지만 승인 경계의 규칙이라 독립 검토를 받는다.

## 고친 것

- `mcp.json`, `mcp_config.json`, `mcp_servers.json`, `gemini-extension.json` 같은 이름을 훅과 MCP 설정으로 본다.
- 이름이 달라도 JSON, TOML, YAML 파일 안에 `mcpServers`나 `mcp_servers`가 있으면 막는다. JSON의 `\u` 표기로 숨긴 것도 본다. 스킬 설정 블록의 `mcpServers`도 같다.
- 설명 글에 나오는 `mcpServers`는 막지 않는다.

이미 승인한 스킬은 다시 승인하지 않아도 된다. 승인은 내용의 해시에 묶여 있고 규칙은 승인하지 않은 스킬에만 돌기 때문이다.

## 독립 검토

아직 받지 않았다.
