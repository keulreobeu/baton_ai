# PLAN-SKILL-GUARD-001 — 승인한 스킬만 AI가 읽게 하는 계획

```toml
kind = "plan"
id = "PLAN-SKILL-GUARD-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/SKILL-GUARD-001.md"]
```

1. `src/baton/skills.py`: 찾는 곳, 해시, 승인 기록, 받기, 설치. `src/baton/skill_rules.py`: 검사 규칙.
2. 모든 AI 시작이 지나는 `providers.check_provider`와 Orca의 `runtime.dispatch`에 확인을 붙인다.
3. `baton skills` 명령과 라운지의 스킬 화면, 보고함과 승인함의 표시.
4. 알려진 수법을 흉내 낸 해 없는 파일로 시험한다. 실제 악성 스킬은 내려받지 않는다.
5. 작성에 참여하지 않은 쪽의 독립 검토와 Windows 전체 테스트. 병합은 사용자에게 따로 묻는다.

되돌리기: 구현 커밋을 되돌린다. BATON 홈의 `skills` 폴더는 이전 코드가 읽지 않는다. 설치한 스킬은 그대로 남는다.
