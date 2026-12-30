# TASK-REALWORK-002 — 새 파일 이름의 대소문자와 Linux에서만 실패하던 테스트

```toml
kind = "task"
id = "TASK-REALWORK-002"
status = "verified"
owner = "Claude Code"
level = 1
specs = ["docs/specs/SDD-001.md"]
scope = ["src/baton/contracts.py", "src/baton/managed.py", "src/baton/rd.py", "src/baton/verification_shadow.py", "src/baton/wiki_promote.py", "scripts/readset.py", "tests", "docs/tasks/TASK-REALWORK-002.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SDD-001-AC-06", "SDD-001-AC-08"]

[[verification]]
command = "GitHub Actions verify.yml run 52733302760 (pull_request, headSha 25c2ae2): plan, offline windows-latest 3.11/3.12 official V3, gate"
result = "passed"
tests_run = 1202
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-REALWORK-002.md"
acs = ["SDD-001-AC-06", "SDD-001-AC-08"]
```

실제 작업 10건([TASK-REALWORK-001](TASK-REALWORK-001.md)) 가운데 승인 한 번으로 끝낼 수 있는 파일 범위를 벗어난 7번과 8번이다.
Route C, 시작 base는 `72ef763`이다. 검증 단계와 승인 규칙은 바꾸지 않는다.

## 7번: 새 파일 이름

Windows에서 Task의 허용 경로를 소문자로 저장하고 그대로 작성 AI에게 보여 주어, `TASK-New.md`를 만들라는 요청이 `task-new.md`가 될 수
있었다. 이제 적은 그대로(이미 있는 파일은 디스크의 이름으로) 저장하고, 비교할 때만 대소문자를 무시한다. R&D 실험도 같다. 예전에 소문자로
저장한 Task를 같은 요청으로 다시 등록해도 충돌로 보지 않는다. 위키 정리 Task의 초안 경로도 같다. 관리형 Task 이전의 옛 실행기(`state.py`)는
그대로 소문자로 저장한다.

## 8번: Linux에서만 실패하던 테스트 26개

| 묶음 | 원인 | 고친 것 |
|---|---|---|
| 검증 비교(20개) | Git 2.43은 `--no-lazy-fetch`를 모른다 | 옵션을 지원하는지 한 번 확인한다. 지원하지 않으면 부분 복제가 아닌 저장소에서만 옵션 없이 읽고, 부분 복제는 `UNKNOWN`(`lazy_fetch_unconfirmed`)으로 남긴다 |
| 입력 관측(3개) | Linux의 Python은 파일이 만들어진 시각을 주지 않는다. 그래서 자식이 읽은 입력을 부모가 지우고 다시 만들면 바뀐 사실을 놓쳤다 | 만들어진 시각이 없을 때만 읽은 순서와 파일 번호로 판단한다. Windows에서만 맞는 기대값은 플랫폼별로 나눴다 |
| 결과 재사용(2개) | 시험의 `C:/` 경로가 Linux에서는 절대 경로가 아니다 | 시험만 고침 |
| 인계(1개) | 대소문자만 다른 두 이름이 Linux에서는 다른 파일이다 | 시험만 고침 |

건너뛰거나 지운 테스트는 없다. 입력 관측은 기본으로 꺼진 결과 재사용 기능에서만 쓴다.

## 알려진 한계

인계 준비는 파일 없이 색인에만 올린 이름을 보지 못한다. 이 변경 전부터 있던 것이며 시험의 주석에 적었다.

## 기록

- 독립 검토(e80d5a6): PASS_WITH_FINDINGS, P3 4건. Linux에서 폴더 번호가 재사용될 때 입력을 놓치는 틈과 위키 초안 경로를 고쳤고, 나머지 둘은
  한계로 적었다. 고친 내용은 테스트로만 확인했다. 검토자는 작성에 참여하지 않은 하위 에이전트이며 같은 Claude 계열이다.
- Linux 전체 테스트(e80d5a6): 1,132개 통과, 실패 0. 1개는 Windows 전용이라 건너뛰었다.

- Linux에서 네 모듈(185개)과 `test_scope_path`, `test_managed_harness`, `test_rd`, `test_wiki_memory`, `test_handoff`, `test_harness`가 통과했다.
- PR 44(`dc66793`)로 병합했고 Windows CI를 통과했다(`25c2ae2`, 3.11과 3.12 각 1,202개, 실패와 건너뜀 0).
