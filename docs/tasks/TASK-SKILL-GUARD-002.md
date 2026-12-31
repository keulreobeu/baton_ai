# TASK-SKILL-GUARD-002 — 스킬 화면을 빨리 열고 플러그인을 이름으로 보이기

```toml
kind = "task"
id = "TASK-SKILL-GUARD-002"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SKILL-GUARD-001.md"]
plan = "docs/plans/skill-guard.md"
adr = "docs/adr/ADR-SKILL-GUARD-001.md"
scope = ["src/baton/skills.py", "src/baton/skill_rules.py", "src/baton/static", "tests", "docs/specs/SKILL-GUARD-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["SKILL-GUARD-001-AC-05", "SKILL-GUARD-001-AC-08"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/tasks/TASK-SKILL-GUARD-002.md"
acs = ["SKILL-GUARD-001-AC-05", "SKILL-GUARD-001-AC-08"]

[independent_review]
result = "not_run"
evidence = "docs/tasks/TASK-SKILL-GUARD-002.md#독립-검토"
```

사용자 PC에서 스킬 98개의 목록을 만드는 데 약 35초가 걸렸고, Codex 플러그인이 `1.0.0` 같은 버전으로만 보였다. 되돌리기 쉬운 일이라 총괄 AI가 먼저 고치자고 정했다. 병합과 PC 업데이트는 사용자에게 묻는다. 착수 base는 `6efff03`이다.

## Route

Route A, L3. 승인 경계의 검사 규칙을 만지므로 독립 검토를 받는다. 규칙이 찾는 것과 승인 조건은 바꾸지 않는다.

## 고친 것

- 규칙 세 개(설치 명령, 코드 실행, 비밀값 위치)는 나올 수 있는 첫 글자를 먼저 찾고 그 자리에서만 정규식을 맞춘다. 영문만 있는 글에서는 비슷한 글자 검사를 건너뛴다. 인코딩 검사는 다섯 식으로 나눴다.
- 검사 결과를 내용의 해시마다 프로그램이 켜져 있는 동안 기억한다. 링크가 든 스킬과 검사하는 사이에 바뀐 스킬은 기억하지 않는다. 승인을 누를 때 같은 검사를 두 번 더 하던 것도 없어진다.
- 플러그인은 `browser 1.0.0`처럼 이름과 버전으로 보인다. 화면, 명령, 막힌 이유에 모두 같다.

## 확인한 것

- 바꾸기 전 규칙과 새 규칙이 파일 2,175개와 무작위로 만든 글 약 5만 개에서 똑같은 결과를 냈다(모델 호출 없음).
- 같은 파일에서 검사 시간은 25.0초에서 8.0초로 줄었다(Linux). 다시 볼 때는 0.1초다. 사용자 PC에서는 아직 재지 않았다.

## 독립 검토

아직 받지 않았다.
