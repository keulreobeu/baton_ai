# TASK-SKILL-GUARD-003 — 외부 서버 연결 설정을 이름과 관계없이 잡기

```toml
kind = "task"
id = "TASK-SKILL-GUARD-003"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SKILL-GUARD-001.md"]
plan = "docs/plans/skill-guard.md"
adr = "docs/adr/ADR-SKILL-GUARD-001.md"
scope = ["src/baton/skill_rules.py", "tests", "docs/specs/SKILL-GUARD-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["SKILL-GUARD-001-AC-05"]

[[verification]]
command = "GitHub Actions verify.yml run 53026577349 (pull_request, headSha 2ac9faf): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1749
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-SKILL-GUARD-003.md"
acs = ["SKILL-GUARD-001-AC-05"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-SKILL-GUARD-003.md#독립-검토"
```

사용자 PC의 스킬을 점검하다가 Canva 플러그인의 `mcp.json`이 외부 서버에 연결하는데도 막는 항목으로 나오지 않는 것을 찾았다. 총괄 AI가 먼저 고치자고 정했다. 병합과 PC 업데이트는 사용자에게 묻는다. 착수 base는 `05d67aa`다.

## Route

Route B, L3. 이미 승인된 규칙(MCP 설정을 막는 항목으로 보임)의 빠진 이름을 채우는 작은 수정이지만 승인 경계의 규칙이라 독립 검토를 받는다.

## 고친 것

- 이름에 `mcp`가 따로 들어간 설정 파일(`mcp.json`, `mcp_config.json`, `dev.mcp.json` 등)과 `gemini-extension.json`, `.app.json`을 훅과 MCP 설정으로 본다.
- 이름이 달라도 JSON, TOML, YAML 파일 안에 `mcpServers`나 `mcp_servers` 설정, Codex가 쓰는 `type: mcp`가 있으면 막는다. `\u` 같은 표기로 숨긴 것도 본다. 무엇을 가리키는지 줄과 함께 보인다. 스킬 설정 블록의 `mcpServers`도 같다.
- 설명 글이나 데이터의 값에 나오는 `mcpServers`는 막지 않는다.

이미 승인한 스킬은 다시 승인하지 않아도 된다. 승인은 내용의 해시에 묶여 있고 규칙은 승인하지 않은 스킬에만 돌기 때문이다.

## 독립 검토

작성에 참여하지 않은 하위 에이전트(작성자와 같은 Claude 계열)가 `8b7bccb`를 검토해 PASS_WITH_FINDINGS로 판정했다. 사라진 항목은 없었고, 승인한 스킬이 그대로 승인으로 남는 것을 확인했다.
Codex의 `agents/openai.yaml` 연결을 놓침(Medium-High), `mcp`가 든 다른 파일 이름, 숨긴 표기, 평범한 데이터까지 막음, 시험이 빠짐을 지적했고 고쳤다. 같은 파일이 이름과 내용으로 두 번 나오는 것은 다른 훅을 가리지 않도록 그대로 두었다.
고친 `d107551`의 두 번째 검토도 PASS_WITH_FINDINGS였다. 앞줄 끝의 역슬래시로 설정을 숨길 수 있던 것(Medium)을 고쳤고, 드문 표기는 Spec의 "못 막는 것"에 적었다. 이 마지막 수정은 다시 검토하지 않았다.
플러그인 설정이 가리키는 다른 이름의 파일은 따라가지 않고 그 경로를 보인다.

## 완료

PR 64로 main에 병합했다(`13250c3`). Windows 전체 테스트는 이 커밋을 담은 PR 65에서 확인했다. Windows Python 3.11과 3.12에서 각각 1749개가 통과했다(run 53026577349).
