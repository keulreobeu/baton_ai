# ADR-PROVIDER-001 — 로컬 순차 전환은 Task 목록으로만

```toml
kind = "adr"
id = "ADR-PROVIDER-001"
status = "accepted"
owner = "Claude Code"
specs = ["docs/specs/PROVIDER-001.md"]
```

기존 로컬 실행기에 어댑터 두 개를 더하고 Task의 `execution.providers` 목록을 유일한 전환 규칙으로 삼는다.
Orca 경로는 바꾸지 않는다. Orca Task는 계속 공급자를 직접 지정하며 묵시적으로 전환하지 않는다.

- 기존 `fallback_provider`를 넓히지 않았다. 한 번만 전환하고 GMS를 포함하는 별도 의미라서 기존 Task의 동작이 바뀐다.
- 과금 판정은 한 모듈에 둔다. 예약 핑과 Task 실행이 서로 다른 기준을 쓰지 않게 한다.
- Claude는 `--setting-sources user`로 실행한다. `--bare`는 구독 로그인을 쓰지 않는다. `-p`의 기본값이 `--bare`로
  바뀔 예정이므로 CLI를 올릴 때 이 어댑터를 다시 확인한다.
- Antigravity는 stream-json 표준 입력을 쓴다. Windows 명령줄 길이 제한과 프로세스 목록 노출을 피한다.
- 세션은 공급자마다 다르므로 전환 뒤에는 이어 쓰지 않는다. 다음 공급자는 Task와 현재 파일만 받는다.

알려진 한계: 계정에서 켠 추가 사용량(유료 크레딧)은 로컬에서 확인할 수 없다. Claude 사용자 설정의 훅은 사용자의
것이므로 그대로 실행된다. Claude Code 자체의 안전상 모델 대체는 막지 못한다. `agy` 샌드박스가 없는 PC에서는 명령이
승인 없이 실행되지 않고 거부된다. 이 항목들은 첫 실제 실행 때 확인한다.
