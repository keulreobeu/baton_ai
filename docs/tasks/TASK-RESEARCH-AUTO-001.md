# TASK-RESEARCH-AUTO-001 — 저장소를 읽고 매주 조사하기

```toml
kind = "task"
id = "TASK-RESEARCH-AUTO-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/RESEARCH-AUTO-001.md"]
plan = "docs/plans/research-auto.md"
adr = "docs/adr/ADR-RESEARCH-AUTO-001.md"
base = "97cd54a"
scope = ["src/baton/research_weekly.py", "src/baton/managed_cli.py", "src/baton/cli.py", "tests/test_research_weekly.py", "tests/test_error_help.py", "README.md", "docs/specs/RESEARCH-AUTO-001.md", "docs/plans/research-auto.md", "docs/adr/ADR-RESEARCH-AUTO-001.md", "docs/tasks/TASK-RESEARCH-AUTO-001.md", "docs/tasks/TASK-RESEARCH-003.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["RESEARCH-AUTO-001-AC-01", "RESEARCH-AUTO-001-AC-02", "RESEARCH-AUTO-001-AC-03", "RESEARCH-AUTO-001-AC-04", "RESEARCH-AUTO-001-AC-05", "RESEARCH-AUTO-001-AC-06", "RESEARCH-AUTO-001-AC-07"]
```

## Route

A. 저장소 내용에서 나온 글을 웹 검색으로 내보내므로 L3다. 설계안(https://claude.ai/artifact/UD3EVdDzfUcVLvfhj8yQSh 5단계)을 먼저 보였고, 사용자가 2027-01-03 01:21 KST 카드에서 "만들기, 질문은 먼저 확인"을 골랐다.

## 설계안과 다른 점

- 저장소 폴더를 그대로 읽히지 않고 추적하는 파일의 사본을 읽힌다. 비밀값 파일을 읽지 말라는 지시 대신 아예 주지 않는다.
- 4주 뒤에 자동으로 넘기는 설정은 만들지 않았다.

## 검토에서 고친 것

Codex가 PR 79의 edf8287에서 두 가지를 찾았고 둘 다 맞았다.

- 한글이나 빈칸이 든 파일 이름이 질문에 있어도 막지 못했다. 글자를 정규화해 이름이 그대로 들어 있는지 본다.
- 웹 조사가 끝난 뒤 한도에 걸리면 끝난 것으로 적혀 남은 단계를 할 수 없었다. 마지막 단계까지 끝나야 `done`이 된다.

## 검증

가짜 CLI로만 시험했고 모델 호출은 없다. 실제 AI로는 아직 돌리지 않았다. 독립 검토, Windows CI, 병합 결정이 남았다.
