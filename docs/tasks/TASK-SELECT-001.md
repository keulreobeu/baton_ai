# TASK-SELECT-001 — 배정표 기반 AI 자동 선택과 단계 조정 (A1~A4)

```toml
kind = "task"
id = "TASK-SELECT-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SDD-001.md", "docs/specs/SELECT-001.md"]
plan = "docs/plans/swap-ports.md"
adr = "docs/adr/ADR-SWAP-001.md"
scope = ["README.md", "docs/plans/swap-ports.md", "docs/sdd/traceability.json", "docs/tasks/TASK-SELECT-001.md", "docs/tasks/current.md", "docs/validation/ai-select.md", "skills/baton-flow/references/model-routing.md", "skills/baton-flow/references/source-lock.json", "src/baton/assurance.py", "src/baton/dashboard.py", "src/baton/inbox.py", "src/baton/ladder.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/orchestrator.py", "src/baton/quota_wait.py", "src/baton/routing.py", "src/baton/static/dashboard.css", "src/baton/static/dashboard.js", "tests/test_adapter_contract.py", "tests/test_assurance.py", "tests/test_ladder.py", "tests/test_managed_harness.py", "tooling/pstack-source.json"]
acs = ["SELECT-001-AC-01", "SELECT-001-AC-02", "SELECT-001-AC-03", "SELECT-001-AC-04", "SELECT-001-AC-05", "SELECT-001-AC-06", "SELECT-001-AC-07", "SELECT-001-AC-08", "SELECT-001-AC-09"]
```

2026-12-29 사용자가 "추천대로 구현 진행하고", "AI 자동선택은 미리 만들어둔 배정표를 참고해서 진행하고"라고 지시했다. 계약은 같은 날 승인됐다.
A1~A4는 같은 상태 값을 함께 쓰므로 계획의 "한 줄이 PR 하나" 대신 PR 하나로 올린다. PR 35(S1~S5) 위에서 구현했고, PR 40까지 병합된 main(`1dacad0`)과 맞췄다.

## 구현

| 묶음 | 내용 | 위치 |
|---|---|---|
| A1 | 역할에서 단계, 전환 순서, 검토자를 정해 등록할 때 고정하고 실행 직전에 다시 확인 | `routing.py`, `managed.py` |
| A2 | 실패 원인 판정, 단계 올리기, 확정 단계에서 한도 대기와 재개 | `ladder.py`, `orchestrator.py`, `quota_wait.py` |
| A3 | 작성 AI의 질문으로 멈추고 승인함에서 글로 답하기 | `managed.py`, `inbox.py`, 관제 화면 |
| A4 | 역할별 결과와 시작 단계 제안 | `ladder.py`, `baton routing report` |

## 결정

- 단계 목록이 있는 역할에 `preset`이나 다른 시작 AI를 함께 요청하면 거부한다. 어느 쪽을 따를지 모르기 때문이다.
- 단계 목록이 없는 역할은 배정표가 고른 한 단계만 가진다. 이때도 원인별 규칙은 적용된다.
- 실패한 검사 가운데 하나라도 시험 이름을 모두 읽을 수 없으면 되풀이로 보지 않는다. 이름 수가 실패 수와 다를 때도 같다.
- 실패한 시험 이름이 너무 길거나 비밀값처럼 보이면 이름 대신 지문을 저장한다. 되풀이는 지문으로도 알아본다. 이름과 실패 수는 단계 목록이 있는 Task에만 저장한다.
- 질문을 저장할 때 답을 적을 자리를 남긴다. 자리가 없으면 질문을 받지 않고 `result_unrecordable`로 멈춘다.
- 답한 뒤 사람이 AI를 바꾸면 질문한 AI가 아니라 바꾼 AI가 이어 간다.
- 단계를 올리면 이전 모델의 세션을 이어 쓰지 않는다.
- `baton validate`에서 확인된 실패도 다음 작성에서 한 단계 올린다. 그 뒤 사람이 고쳐 통과하면 올리지 않지만, 한 번에 통과한 기록으로 세지 않는다.
- 새 폴더 재확인(`clean_check`) 실패는 올리지 않는다.
- 검토자의 지원 확인이 실패하면 검토를 멈추고 그 이유를 남긴다. 다른 검토자로 넘기지 않는다.
- 질문과 일시 정지가 겹치면 상태는 `PAUSED`지만 질문이 승인함에 남고, 답하면 이어 간다. 작성 AI가 정상으로 끝난 뒤라면 일시 정지가 언제 들어와도 같다.
- 일시 정지가 겹쳐도 탐색으로 도달한 단계, 확인된 시험 실패, 검토 지적은 남는다. 재개하면 그 원인으로 한 번만 올린다.
- 공식 V3가 결과 요약을 남기지 못하면 다른 시험이 실패했어도 올리지 않고 사람에게 보낸다.
- 답을 저장할 때 파일과 HEAD를 저장 직전에 확인한다. 답한 뒤 사람이 작업 폴더를 고치는 것은 막지 않는다.
- 시작 단계 제안은 그 역할의 최근 5건 가운데 지금과 시작 단계가 같은 기록만 센다. 배정표를 고친 직후 예전 기록으로 다시 제안하지 않기 위해서다.
- 질문에 답한 뒤 통과한 Task는 한 번에 통과한 기록으로 세지 않는다.
- 낮추는 제안은 방향만 알린다. 어떤 단계가 더 약한지 BATON이 모르기 때문이다.
- 배포하는 배정표에는 단계 예시를 주석으로만 넣었다. 사용자가 `baton-routing.md`에서 켠다.

## 검증

[검증 기록](../validation/ai-select.md)
