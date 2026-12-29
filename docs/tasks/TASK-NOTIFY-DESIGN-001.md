# TASK-NOTIFY-DESIGN-001 — 승인함 알림의 계약 초안

```toml
kind = "task"
id = "TASK-NOTIFY-DESIGN-001"
status = "in_progress"
owner = "Claude Code"
level = 2
specs = ["docs/specs/SDD-001.md"]
scope = ["docs/tasks/TASK-NOTIFY-DESIGN-001.md", "docs/specs/NOTIFY-001.md", "docs/sdd/traceability.json"]
acs = ["SDD-001-AC-01"]
```

2026-12-29 사용자가 "실제 작업 10건부터"를 골랐고, 그 선택지에 그동안 승인함 알림을 구현한다는 내용이 있었다. NOTIFY-001의 세부 계약을
승인한 것은 아니다. 이 Task는 문서만 만든다. 구현은 사용자가 계약을 승인한 뒤 별도 Task로 시작한다. 착수 base는 `fc1a364`이다.

## Route

Route B. 기존 승인함을 읽어 알리는 L2 기능이다. 승인 조건, 권한, 인증, 복구 동작을 바꾸지 않아 간략 계획을 아래에 둔다.

## 구현 계획

1. `src/baton/notify.py`(새 파일): 확인 반복, 중복 방지, Windows 알림 요청. 보낸 기록은 기존 `managed_settings`에 항목으로 더하고 DB 구조는 바꾸지 않는다.
2. `src/baton/inbox.py`: 파일을 읽지 않고 결정할 일의 이름, 상태, 이유만 돌려주는 함수.
3. `src/baton/managed_cli.py`: `baton notify`와, 네 명령을 확인 반복으로 감싸는 연결.
4. 가짜 시계와 가짜 알림으로 시험한다. 시험에서는 실제 알림을 보내지 않고 모델 호출은 0이다. Windows CI 뒤 사용자 PC에서 `--test`로 확인한다.

되돌리기: `baton notify --disable`로 끄면 새 경로는 실행되지 않는다.

## 다른 작업과 겹치는 파일

2026-12-29 기준 PR 34는 `orchestrator.py`, PR 35는 `managed_cli.py`와 `rd.py`를 고친다. 이 계획은 `orchestrator.py`와 `rd.py`를 고치지 않는다.
`managed_cli.py`는 PR 35와 겹치므로 먼저 병합된 쪽에 맞춘다. 승인된 PARALLEL-001은 승인함에 묶음을 더하므로 그 구현 때 같은 알림에 연결한다.
