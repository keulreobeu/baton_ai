# TASK-SWAP-001 — 교체 규격 S1~S5

```toml
kind = "task"
id = "TASK-SWAP-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SDD-001.md", "docs/specs/SWAP-001.md", "docs/specs/WIKIMEM-001.md"]
plan = "docs/plans/swap-ports.md"
adr = "docs/adr/ADR-SWAP-001.md"
scope = ["docs/plans/swap-ports.md", "docs/sdd/traceability.json", "docs/tasks/TASK-SWAP-001.md", "docs/tasks/current.md", "docs/validation/swap-ports.md", "src/baton/adapter_settings.py", "src/baton/author_report.py", "src/baton/auto_review.py", "src/baton/cli_providers.py", "src/baton/evidence.py", "src/baton/execution.py", "src/baton/knowledge.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/memory.py", "src/baton/memory_cli.py", "src/baton/memory_mcp.py", "src/baton/observability.py", "src/baton/orchestrator.py", "src/baton/providers.py", "src/baton/quota_window.py", "src/baton/rd.py", "src/baton/subscription.py", "src/baton/wiki.py", "src/baton/wiki_cli.py", "src/baton/wiki_contracts.py", "src/baton/wiki_home.py", "tests/__init__.py", "tests/fourth_ai.py", "tests/test_adapter_contract.py", "tests/test_assurance.py", "tests/test_auto_review.py", "tests/test_flow_evidence.py", "tests/test_flow_runtime.py", "tests/test_gms_optional.py", "tests/test_handoff.py", "tests/test_harness_operations.py", "tests/test_knowledge.py", "tests/test_managed_harness.py", "tests/test_managed_providers.py", "tests/test_observability.py", "tests/test_provider_chain.py", "tests/test_quota_window.py", "tests/test_rd.py", "tests/test_run_contract.py", "tests/test_verification_shadow.py", "tests/test_wiki_lifecycle.py"]
acs = ["SWAP-001-AC-01", "SWAP-001-AC-02", "SWAP-001-AC-03", "SWAP-001-AC-04", "SWAP-001-AC-05", "SWAP-001-AC-06", "SWAP-001-AC-07", "SWAP-001-AC-08", "SWAP-001-AC-09", "SWAP-001-AC-10", "SWAP-001-AC-11"]
```

2026-12-29 사용자가 PR 33의 병합 검증을 기다리는 동안 미리 할 작업을 요청했고, 이어서 진행 중인 것까지만 마무리하라고 했다.
Spec의 "PR 33 병합 전에는 구현하지 않는다"는 이 요청에 따라 S1과 S4에만 예외로 뒀다. PR 33은 같은 날 `fc1a364`로 병합됐고 main과 맞췄다. 
같은 날 사용자가 결정 카드에서 "실제 작업 10건부터"를 골랐고, 그 선택에 교체 규격의 나머지 구현이 들어 있다. 이에 따라 S2, S3, S5를 이어서 구현했다.
AI 자동 선택(A)과 위키 공유 메모리(W)는 이 선택에 들어 있지 않아 시작하지 않는다. 다섯 묶음은 PR 하나로 올린다.

착수 base는 PR 33의 `068efb1`을 합친 커밋이다. `e1ebfcf` 이후 변경(작업 그룹 시작 순서, Git 파일 이름, 색인)은 계약과 충돌하지 않는다.

## AC 현황

SWAP-001의 AC 11개는 모두 구현했고 시험은 `traceability.json`에 있다. WIKIMEM-001의 AC-03, 04, 05, 10은 S4에서 구현했으며 W 묶음이 끝날 때 등록한다
(`test_knowledge`, `test_wiki_lifecycle`).

## 결정

- 점검을 통과한 결과(`Checked`)로만 실행할 수 있고 한 번만 쓸 수 있다. 점검과 실행 사이에 `uncertain_dispatch`와 측정 기록을 남겨야 하므로 함수 하나로 합치지 않았다.
- GMS가 꺼져 있으면 이제 실행 전에 멈춘다. 상태와 이유는 전과 같고, 작성에 참여한 AI로 기록하지 않는다. 실행 안의 같은 확인도 남겼다.
- 꺼진 AI는 다음 AI로 넘기지 않고 `provider_disabled_by_settings`로 멈춘다. 설정을 읽을 수 없을 때도 멈춘다. 꺼진 것을 놓칠 수 있기 때문이다.
- 설정의 "저장소 루트"는 원본 작업 폴더다. 다른 작업 폴더(worktree)에서 실행해도 원본 폴더의 설정을 읽는다.
- 끄는 설정은 BATON이 직접 실행하는 작성, 검토, R&D에 적용된다. Orca와 예약 핑은 Spec의 범위 밖이라 적용되지 않는다.
- 검토기의 판정은 핵심이 다시 확인한다. AI를 한 번도 실행하지 않은 통과는 받지 않는다.
- 작성자 보고는 `execution.author_report = true`로 켠다. 지금은 저장만 하며, 질문으로 멈추는 것은 A3, 메모로 옮기는 것은 W1이다.
- 이름으로 남겨 둔 곳: Orca의 AI 목록, 배정표의 요금제(`routing.py`), 메모리 MCP 설정 예시, Skill 설치 경로, `codex/` 접두사. 직접 실행에는 필요하지 않다.
- R&D 이력에는 revision이 없어 `null`로 둔다.
- 새 프로젝트의 위키 근거 폴더는 `context_roots`뿐이므로 `README.md`는 포함하지 않는다. 필요하면 `evidence_roots`에 폴더를 적는다.
- 다른 작업 폴더(worktree)에서는 위키를 쓰지 않고 `wiki_original_folder_required`로 멈춘다. 위키 정책을 켠 프로젝트만 영향을 받는다.

## 검증

[검증 기록](../validation/swap-ports.md)
