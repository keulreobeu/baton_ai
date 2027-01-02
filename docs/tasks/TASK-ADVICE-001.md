# TASK-ADVICE-001 — 검토가 필요한 작업을 시작하기 전에 알리기

```toml
kind = "task"
id = "TASK-ADVICE-001"
status = "in_progress"
owner = "Claude Code"
level = 2
specs = ["docs/specs/POLICY-001.md", "docs/specs/STRUCTURE-001.md"]
scope = ["src/baton/assurance.py", "src/baton/managed_cli.py", "src/baton/bundled/baton-work", "tests/test_assurance.py", "tests/test_ladder.py", "tests/test_structure.py", "README.md", "docs/specs/POLICY-001.md", "docs/specs/STRUCTURE-001.md", "docs/tasks", "docs/sdd/traceability.json"]
acs = ["POLICY-001-AC-04", "STRUCTURE-001-AC-04"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/tasks/TASK-ADVICE-001.md"
acs = ["POLICY-001-AC-04", "STRUCTURE-001-AC-04"]
```

2027-01-02(KST) 사용자 PC에서 콤보를 처음 연습할 때, 새 테스트 파일을 만드는 작업이 `fast`로 등록됐다. BATON은 실행이 끝난 뒤에야 `standard`를 권했고, 배정표로 등록한 작업이라 강도를 올릴 수도 없었다.
사용자가 21:09(KST)에 이 수정을 권한 글에 "너가 해서 진행해"라고 답했다. 병합은 따로 묻는다. 착수 base는 `3f8b770`이다.

## Route

Route B, L2. 승인 조건과 강도의 뜻은 바뀌지 않는다. 기존 계약 두 항목에 시작 전 안내를 더한다.

## 고친 것

- `baton routing preview`와 `baton new-task`(`create`)의 결과에 `assurance_advice`를 더했다. `fast` 작업의 경로가 테스트, 인증, DB, CI로 보이거나 3개 이상일 때만 나온다. 등록과 실행을 막지 않고 강도도 바꾸지 않는다.
- `possible`은 요청에 적은 AI로 검토할 수 있는지다. 등록한 뒤의 `next_step`은 `assurance`(강도를 올리면 됨)나 `new_task`(새로 등록해야 함)다.
- 스킬 `baton-work`는 이 안내가 나오면 등록하기 전에 `standard`로 바꾼다. 테스트 파일을 새로 만드는 것도 기준에 넣었고, 로그인 코드를 `fast`로 등록하던 예시를 `standard`로 고쳤다.

## 확인

Linux에서 관련 테스트(강도, 배정표, 구성, 관리 실행, CI 계획) 272개와 SDD 검사를 통과했다. 모델은 부르지 않았다. Windows 전체 테스트는 PR의 CI가 맡는다.

## 남는 것

- 폴더를 통째로 적은 요청과 줄 수는 시작 전에 알 수 없다. 끝난 뒤의 안내가 그대로 맡는다.
- 이미 설치한 `baton-work`는 README의 `baton skills fetch`와 `approve`를 다시 해야 바뀐다. `baton skills update`는 `baton-flow`만 바꾼다.
- 실제 AI가 이 안내를 따르는지는 확인하지 않았다.
