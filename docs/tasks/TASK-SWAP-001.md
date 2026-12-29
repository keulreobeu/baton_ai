# TASK-SWAP-001 — 교체 규격 S1(실행 규격과 등록표)과 S4(지식 검색)

```toml
kind = "task"
id = "TASK-SWAP-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SDD-001.md", "docs/specs/SWAP-001.md", "docs/specs/WIKIMEM-001.md"]
plan = "docs/plans/swap-ports.md"
adr = "docs/adr/ADR-SWAP-001.md"
scope = ["docs/plans/swap-ports.md", "docs/sdd/traceability.json", "docs/tasks/TASK-SWAP-001.md", "docs/tasks/current.md", "docs/validation/swap-ports.md", "src/baton/auto_review.py", "src/baton/cli_providers.py", "src/baton/evidence.py", "src/baton/execution.py", "src/baton/knowledge.py", "src/baton/managed_cli.py", "src/baton/memory.py", "src/baton/orchestrator.py", "src/baton/providers.py", "src/baton/rd.py", "src/baton/wiki.py", "src/baton/wiki_cli.py", "src/baton/wiki_contracts.py", "src/baton/wiki_home.py", "tests/test_assurance.py", "tests/test_auto_review.py", "tests/test_flow_evidence.py", "tests/test_flow_runtime.py", "tests/test_gms_optional.py", "tests/test_handoff.py", "tests/test_harness_operations.py", "tests/test_knowledge.py", "tests/test_managed_harness.py", "tests/test_managed_providers.py", "tests/test_observability.py", "tests/test_provider_chain.py", "tests/test_rd.py", "tests/test_run_contract.py", "tests/test_verification_shadow.py", "tests/test_wiki_lifecycle.py"]
acs = ["SDD-001-AC-01"]
```

2026-12-29 사용자가 PR 33의 병합 검증을 기다리는 동안 미리 할 작업을 요청했고, 이어서 진행 중인 것까지만 마무리하라고 했다.
Spec의 "PR 33 병합 전에는 구현하지 않는다"는 이 요청에 따라 S1과 S4에만 예외로 뒀다. PR 33은 같은 날 `fc1a364`로 병합됐고 main과 맞췄다. S2 이후는 시작하지 않는다.

착수 base는 PR 33의 `068efb1`을 합친 커밋이다. `e1ebfcf` 이후 변경(작업 그룹 시작 순서, Git 파일 이름, 색인)은 계약과 충돌하지 않는다.

## AC 현황

등록표(`traceability.json`)는 Spec의 AC 전체에 시험을 요구하므로 SWAP-001과 WIKIMEM-001의 AC는 S5와 W 묶음이 끝날 때 등록한다. 지금은 아래 표로 추적한다.

| AC | 상태 | 시험 |
|---|---|---|
| SWAP AC-01 | 생성 목록 2벌만 등록표로 옮겼다. 나머지 이름 목록과 능력은 S2 | `test_run_contract.CheckedRuns` |
| SWAP AC-02, 03 | 구현 | `test_run_contract.CheckedRuns`, `test_gms_optional`. 새 AI의 과금 변수 제거는 S2 |
| SWAP AC-04 | 이관 전 코드에서 먼저 통과시킨 고정 시험이 이관 뒤에도 통과 | `test_run_contract.Launches` |
| SWAP AC-07, 08 | 구현 | `test_knowledge` |
| WIKIMEM AC-03, 04, 05, 10 | 구현 | `test_knowledge`, `test_wiki_lifecycle` |

## 결정

- 점검을 통과한 결과(`Checked`)로만 실행할 수 있고 한 번만 쓸 수 있다. 점검과 실행 사이에 `uncertain_dispatch`와 측정 기록을 남겨야 하므로 함수 하나로 합치지 않았다.
- GMS가 꺼져 있으면 이제 실행 전에 멈춘다. 상태와 이유는 전과 같고, 작성에 참여한 AI로 기록하지 않는다. 실행 안의 같은 확인도 남겼다.
- `tooling/baton-adapters.json`은 `wiki_dir`과 `evidence_roots`만 읽는다. 나머지 항목은 S5에서 더한다.
- R&D 이력에는 revision이 없어 `null`로 둔다.
- 새 프로젝트의 위키 근거 폴더는 `context_roots`뿐이므로 `README.md`는 포함하지 않는다. 필요하면 `evidence_roots`에 폴더를 적는다.
- 다른 작업 폴더(worktree)에서는 위키를 쓰지 않고 `wiki_original_folder_required`로 멈춘다. 위키 정책을 켠 프로젝트만 영향을 받는다.

## 검증

[검증 기록](../validation/swap-ports.md)
