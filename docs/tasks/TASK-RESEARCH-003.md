# TASK-RESEARCH-003 — 리서치의 근거 기록, 재확인, 크기

```toml
kind = "task"
id = "TASK-RESEARCH-003"
status = "in_progress"
owner = "Claude Code"
level = 2
specs = ["docs/specs/RESEARCH-001.md"]
scope = ["src/baton/research.py", "src/baton/bundled/baton-research/SKILL.md", "tests/test_lounge_open.py", "README.md", "docs/specs/RESEARCH-001.md", "docs/tasks/TASK-RESEARCH-003.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["RESEARCH-001-AC-05", "RESEARCH-001-AC-06"]
```

base는 `e7c18df`이다. 사용자가 2027-01-02 20:58 KST 카드에서 "기준 재기와 품질부터"를 골랐다. 설계안: https://claude.ai/artifact/UD3EVdDzfUcVLvfhj8yQSh

- 여러 갈래로 찾고 교차 확인하는 기능은 Claude Code의 `/deep-research`에 있어 새로 만들지 않는다. 세 AI에서 똑같이 남는 근거 표와 재확인만 더한다.
- 새 명령이나 검사기를 만들지 않는다. demolab 원문 3개는 고치지 않고 `SKILL.md`의 규칙으로만 바꾼다.
- 크기의 숫자는 처음 쓸 값이다. 실제 조사 결과를 보고 고친다.

## Route

B. 이미 있는 스킬의 지시문을 늘리는 L2 작업이다. 인증, 과금, 권한, 복구를 바꾸지 않는다.

## 검증

가짜 AI로만 시험하며 모델 호출은 없다. 지금 스킬(`e7c18df`)로 하는 실제 조사 3건은 사용자 PC에서 따로 재고 결과를 여기에 적는다.
