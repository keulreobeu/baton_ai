# TASK-SELECT-RUN-001 — AI 자동 선택으로 하는 첫 실제 작업

```toml
kind = "task"
id = "TASK-SELECT-RUN-001"
status = "in_progress"
owner = "Claude Code"
level = 1
specs = ["docs/specs/SDD-001.md"]
scope = ["src/baton/execution.py", "tests/test_run_contract.py", "tests/test_contracts.py", "docs/tasks/TASK-SELECT-RUN-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SDD-001-AC-06", "SDD-001-AC-08"]

[[verification]]
command = "사용자 PC에서 첫 실제 실행"
result = "passed"
evidence = "docs/tasks/TASK-SELECT-RUN-001.md"
acs = ["SDD-001-AC-06", "SDD-001-AC-08"]
```

## Route

Route C, L1. 배정표의 역할 `unit-fixtures`로 작은 단위 테스트 하나를 BATON 자신에게 맡긴다. AI와 단계는 BATON이 배정표에서 고른다.
2026-12-30 사용자가 결정 카드 "자동 선택으로 첫 실제 작업을 실행할까요?"에서 "작은 작업 1건 실행"을 골랐다. 이 승인은 이 작업 한 건에만 쓴다.

## 작업

`src/baton/contracts.py`의 경로와 이름 검사 함수에 직접 확인하는 테스트 `tests/test_contracts.py`를 더한다. 맡긴 작업은 제품 코드를 고치지 않는다.
실행하며 찾은 BATON의 결함은 이 Task에서 사람 쪽 작업으로 고친다.

## 관리 기록

| 실행 | 결과 |
|---|---|
| SELECT-RUN-1, 2026-12-30 | AI를 부르기 전에 `unsafe_payload`로 멈춤. 첨부한 `contracts.py`에서 비밀값을 찾는 규칙을 정의한 줄을 비밀값으로 잘못 봄. 미리보기와 등록은 이를 알리지 않음. 첨부를 빼고 다시 등록 |
| SELECT-RUN-1B, 같은 날 | 배정표대로 `gpt-6.1-terra` medium이 실행돼 2분 5초에 테스트 54줄을 씀(입력 520,725토큰 중 캐시 483,994, 출력 2,088). Codex가 작업 폴더에 직접 커밋해 `worktree_head_changed`로 멈췄고 검토는 시작하지 않음. Windows에서 Codex가 파일을 쓸 수 있음은 확인 |
| SELECT-RUN-1D, 같은 날 | 커밋 금지 지시를 넣은 `fe11c39`에서 실행. `gpt-6.1-terra` medium이 57초에 작성하고 커밋하지 않음(입력 215,815토큰 중 캐시 183,760, 출력 1,397). V1 24개(23초)와 checkpoint 82개(1분 38초) 통과. 검토는 `review_material_redacted`로 시작하지 못함. 이 문서의 위 첫 줄에 옮겨 적은 코드 조각이 비밀값 모양이었고, 검토 자료에 바뀐 줄의 앞뒤 10줄이 함께 들어가기 때문. 문구를 풀어 씀. 같은 까닭으로 막힐 SELECT-RUN-1C는 AI를 부르기 전에 취소 |
| SELECT-RUN-1E, 2026-12-31 | 문구를 고친 `3044570`에서 실행해 1분 17초에 끝까지 통과. `gpt-6.1-terra` medium이 46초에 작성(입력 143,078토큰 중 캐시 124,385, 출력 1,270), V1 24개(20초) 통과, `claude-opus-5-6` high로 지정한 검토가 6초에 지적 없이 통과(입력 24,088, 출력 435). checkpoint 82개를 1분 24초에 통과. 단계는 올리지 않음. 이 결과를 저장소에 옮겨 넣음 |

Codex가 커밋한 까닭은 저장소 `AGENTS.md`의 자동 커밋 규칙으로 보인다. Claude와 Antigravity에는 git을 쓰지 말라는 지시가 이미 있었지만 Codex에는 없었다.
작성자로 실행하는 Codex에도 변경을 커밋하지 말라는 지시를 더했다(`execution.py`). HEAD가 바뀌면 멈추는 검사는 그대로다.

아직 확인하지 않은 것: 단계 올리기와 `gpt-6.2-sol` 단계, Antigravity 검토, 어려운 작업에서의 검토 품질. checkpoint는 코드 그래프를 쓰지 못해 간접 영향을 보지 않았다.

다음에 고칠 만한 것: 첨부 파일이나 검토 자료가 비밀값 검사에 걸리면 등록할 때 파일과 줄 번호를 알린다. 지금은 실행한 뒤에 이유 코드만 나온다.

## 기록

작업을 맡은 AI가 한 줄을 더한다.
- 작업 1: 계약 함수 네 개의 단위 테스트를 추가했다.
