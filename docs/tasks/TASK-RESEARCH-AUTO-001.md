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

## 실제 AI로 처음 돌린 결과 (2027-01-03, 사용자 PC)

사용자가 실행과 질문을 승인했다.

- `ask`: 52초, 출력 5,990토큰. 질문 3개를 받았고 막힌 말은 없었다.
- `go`: 웹 조사가 181초 뒤 오류 없이 끝났지만 `report.md`와 `evidence.md`가 없어 `report_missing`으로 멈췄다. 마지막 답을 남기지 않아 원인을 확정하지 못했다.
- 가짜 서버에 진짜 CLI를 붙인 시험(Linux와 그 PC)에서는 같은 옵션으로 파일이 써졌다. 하위 에이전트를 기다린 뒤에도 같았다. AI가 파일을 쓰지 않고 답만 했을 가능성이 가장 크지만 추측이다.
- 고친 것: 보고서가 없으면 마지막 답과 거부된 도구를 남긴다. 파일을 일찍 쓰고 끝내기 전에 확인하라고 지시한다. 이것으로 해결됐는지는 실제 AI로 다시 돌려야 안다.

## 검증

PR 79: Windows CI run 53326898175(8f19ca5) 통과, 3023d08로 병합.

시험은 가짜 CLI로 하고 모델을 부르지 않는다. 실제 AI로 `go`를 끝까지 마치는 확인이 남았다.
