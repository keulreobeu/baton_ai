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
scope = ["src/baton/research_weekly.py", "src/baton/managed_cli.py", "src/baton/cli.py", "tests/test_research_weekly.py", "tests/test_error_help.py", "tests/test_provider_chain.py", "README.md", "docs/specs/RESEARCH-AUTO-001.md", "docs/plans/research-auto.md", "docs/adr/ADR-RESEARCH-AUTO-001.md", "docs/tasks/TASK-RESEARCH-AUTO-001.md", "docs/tasks/TASK-RESEARCH-003.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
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
- 고친 것: 보고서가 없으면 마지막 답과 거부된 도구를 남긴다. 파일을 일찍 쓰고 끝내기 전에 확인하라고 지시한다. PR 80(2d44f8f, Windows CI run 53330493092)으로 병합했다.

두 번째 `go`(2d44f8f, 106초)는 남긴 답 덕분에 원인이 나왔다. Write가 권한 문제로 거부됐다. 위의 "답만 했을 가능성"은 틀린 추측이었다.

- PC에서 가짜 서버로 재현했다. Claude 앱 안에서 시작해 `CLAUDE*` 환경 변수를 물려받으면 `acceptEdits`만으로는 쓰기가 거부된다. 앞의 시험은 이 변수를 뺐기 때문에 놓쳤다. 어느 변수 때문인지는 가리지 않았다.
- 고친 것: `--allowedTools`에 `Write,Edit`를 적는다. 같은 조건에서 작업 폴더 안에는 써지고, 밖과 `.claude/settings.json`은 `--restricted`로 계속 막힌다.
- 변수를 지우지는 않는다. `CLAUDE_CODE_BRIDGE_CHILD_HELD_TO_AUTO`처럼 권한을 묶는 장치로 보이는 것이 있다.

PR 81의 354543f는 Windows 3.12에서 `test_provider_chain`의 한 테스트가 실패했다. 끝난 프로그램이 폴더를 잠깐 더 잡고 있어 정리가 실패한 것이다. 7665e55가 더한 기다림 뒤에도 프로그램을 더 띄우고 있어, 모든 프로그램이 끝난 뒤 기다리게 옮겼다. 확인하는 내용은 그대로다.

## 검증

PR 79: Windows CI run 53326898175(8f19ca5) 통과, 3023d08로 병합.

시험은 가짜 CLI로 하고 모델을 부르지 않는다. 실제 AI로 `go`를 끝까지 마치는 확인이 남았다.
