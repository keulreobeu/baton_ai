# TASK-SKILL-GUARD-002 — 스킬 화면을 빨리 열고 플러그인을 이름으로 보이기

```toml
kind = "task"
id = "TASK-SKILL-GUARD-002"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SKILL-GUARD-001.md"]
plan = "docs/plans/skill-guard.md"
adr = "docs/adr/ADR-SKILL-GUARD-001.md"
scope = ["src/baton/skills.py", "src/baton/skill_rules.py", "src/baton/static", "tests", "docs/specs/SKILL-GUARD-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["SKILL-GUARD-001-AC-05", "SKILL-GUARD-001-AC-08"]

[[verification]]
command = "GitHub Actions verify.yml run 52974944203 (pull_request, headSha 415dde0): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1728
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-SKILL-GUARD-002.md"
acs = ["SKILL-GUARD-001-AC-05", "SKILL-GUARD-001-AC-08"]

[independent_review]
result = "passed"
evidence = "docs/tasks/TASK-SKILL-GUARD-002.md#독립-검토"
```

사용자 PC에서 스킬 98개의 목록을 만드는 데 약 35초가 걸렸고, Codex 플러그인이 `1.0.0` 같은 버전으로만 보였다. 되돌리기 쉬운 일이라 총괄 AI가 먼저 고치자고 정했다. 병합과 PC 업데이트는 사용자에게 묻는다. 착수 base는 `6efff03`이다.

## Route

Route A, L3. 승인 경계의 검사 규칙을 만지므로 독립 검토를 받는다. 규칙이 찾는 것과 승인 조건은 바꾸지 않는다.

## 고친 것

- 규칙 세 개(설치 명령, 코드 실행, 비밀값 위치)는 나올 수 있는 첫 글자를 먼저 찾고 그 자리에서만 정규식을 맞춘다. 영문만 있는 글에서는 비슷한 글자 검사를 건너뛴다. 인코딩 검사는 다섯 식으로 나눴다.
- 검사 결과를 내용의 해시마다 프로그램이 켜져 있는 동안 기억한다. 읽은 파일의 해시가 모두 같을 때만 기억한다. 승인을 누를 때 같은 검사를 두 번 더 하던 것도 없어진다.
- 플러그인은 `browser 1.0.0`처럼 이름과 버전으로 보인다. 화면, 명령, 막힌 이유에 모두 같다.

## 확인한 것

- 바꾸기 전 규칙과 새 규칙이 파일 2,175개와 무작위로 만든 글 약 5만 개에서 똑같은 결과를 냈다(모델 호출 없음).
- 같은 파일에서 검사 시간은 25.0초에서 8.0초로 줄었다(Linux). 다시 볼 때는 0.1초다.
- 2026-12-31 23:11(KST) 사용자가 카드에서 고른 대로 PR 62를 main에 병합하고(`15b401f`) PC의 라운지를 업데이트했다. PC에서 목록은 35.4초에서 13.7초, 다시 볼 때는 0.6초였다.

## 독립 검토

작성에 참여하지 않은 하위 에이전트(작성자와 같은 Claude 계열)가 `a7bdc73`을 검토했다. 판정은 FAIL이었다. 규칙이 덜 찾는 경우는 없었다.

| 지적 | 조치 |
|---|---|
| 잠깐 읽지 못한 파일의 결과, 읽는 동안만 바뀐 내용, 시각을 뺀 `manifest.json`의 결과가 기억되어 다른 내용에 쓰임 | 검사가 실제로 읽은 바이트의 해시가 모두 같을 때만 기억 |
| 검사 중에 스킬이 사라지면 목록 전체가 실패, 기억을 비우는 순간의 오류 | 다시 훑는 단계를 없애고 한 번만 읽음 |
| 규칙의 낱말이 빠져도 시험이 모름 | 표와 따로 적은 낱말 시험을 더하고, 일부러 고장 낸 12가지를 모두 잡는지 확인 |
| 꾸며 낸 숫자 목록 하나가 전보다 느림 | 같은 것을 찾는 두 식 중 하나만 돌림 |
| 다른 마켓의 같은 플러그인과 버전은 이름이 같음 | 그대로 둠. 목록에 위치가 보이고 전에도 같았다 |

고친 `96e34ab`를 같은 검토자가 다시 보고 PASS_WITH_FINDINGS로 판정했다. 남은 것은 낮은 등급 두 가지였다. 2 MB가 넘는 파일이 든 스킬은 결과를 기억하지 못해 매번 다시 검사하던 것은 끝까지 해시해 고쳤고, 빠진 시험도 더했다. 이 마지막 수정은 다시 검토하지 않았다.
