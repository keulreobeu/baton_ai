# VAULT-001 구현 계획

```toml
kind = "plan"
id = "PLAN-VAULT-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/VAULT-001.md"]
```

1. 보관함 화면과 목록 조회(REQ-01, REQ-03): `credential_registry.py`(새 파일), `credential_server.py`, `static/credentials.*`, `isolation.py`, CLI와 MCP 연결.
2. GMS 실행 제거(REQ-02): `gms*.py`, `codex_gms.py`, `static/gms.*`, 공급자 등록, 실행 옵션, 관련 시험, AGENTS.md와 README.
3. 가짜 키와 임시 보관함으로 시험한다. 실제 키, OS 키 저장소, 외부 API, 모델 호출은 0이다. 독립 검토와 Windows CI를 거친다.

PR 35가 `providers.py`, `execution.py`, `orchestrator.py`, `managed.py`, `managed_cli.py`, `memory_mcp.py`를 고친다. GMS 공급자 등록도 그 PR에서 옮겨졌으므로
PR 35 위에서 구현한다. PR 34와는 `orchestrator.py`가 겹친다. PR 36은 병합됐다.
되돌리기: 커밋을 되돌리면 된다. 보관함과 사용 기록 파일의 형식을 바꾸지 않아 데이터 이전이 없다.
