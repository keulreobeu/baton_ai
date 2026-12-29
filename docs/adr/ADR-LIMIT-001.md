# ADR-LIMIT-001 — 대기는 새 상태가 아니라 기록이다

```toml
kind = "adr"
id = "ADR-LIMIT-001"
status = "accepted"
owner = "Claude Code"
specs = ["docs/specs/LIMIT-001.md"]
```

- 문서의 `PAUSED_QUOTA`, `AWAITING_HUMAN` 상태와 새 테이블을 만들지 않는다. 기존 `WAITING_FOR_PROVIDER`에 `quota_wait` 기록을 더한다.
  상태를 늘리면 Orca, 지표, 인계가 모두 새 상태를 알아야 한다.
- `quota-window`의 예상 시각을 쓰지 않는다. 그 장부는 사용자가 켠 예약 호출을 추정한 값이며 실제 실행의 한도 오류보다 부정확하다.
- 초기화 시각은 알려진 문구만 읽는다. 읽지 못하면 5시간을 쓴다. 괄호 안의 시간대는 CLI가 쓰는 PC의 시간대로 보고
  UTC만 구분한다. 괄호 없이 다른 시간대가 붙은 시각은 읽지 않는다.
- 재개하면 목록의 처음부터 시작한다. 아직 한도인 공급자는 바로 한도 오류를 돌려주고 다음으로 넘어간다.
- 승인함의 답은 새 완료 경로가 아니다. 기존 `approve`, `resume`, `cancel`을 상태 지문과 함께 부른다.

알려진 한계: 실제 CLI가 문구를 바꾸면 5시간 기본값으로 돌아간다. PC의 시계나 시간대를 대기 중에 바꾸면 재개 시각도 어긋난다.
Orca Task는 목록에 나오지만 답은 기존 Orca 명령으로 해야 한다. 검토 대기 중인 Task를 승인함에서 다시 고치게 하는 답은 없다.
