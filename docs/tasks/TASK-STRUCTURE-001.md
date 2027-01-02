# TASK-STRUCTURE-001 — 솔로, 콤보, 파워

```toml
kind = "task"
id = "TASK-STRUCTURE-001"
status = "verified"
owner = "Claude Code"
level = 2
specs = ["docs/specs/STRUCTURE-001.md"]
scope = ["src/baton/structure.py", "src/baton/routing.py", "src/baton/group.py", "src/baton/inbox.py", "src/baton/managed_cli.py", "src/baton/static/dashboard.js", "src/baton/bundled/baton-work", "tests/test_structure.py", "README.md", "docs/specs/STRUCTURE-001.md", "docs/tasks/TASK-STRUCTURE-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["STRUCTURE-001-AC-01", "STRUCTURE-001-AC-02", "STRUCTURE-001-AC-03", "STRUCTURE-001-AC-04", "STRUCTURE-001-AC-05"]

[[verification]]
command = "GitHub Actions verify.yml run 53253272306 (pull_request, headSha 77ad42c): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1802
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-STRUCTURE-001.md"
acs = ["STRUCTURE-001-AC-01", "STRUCTURE-001-AC-02", "STRUCTURE-001-AC-03", "STRUCTURE-001-AC-04", "STRUCTURE-001-AC-05"]
```

base는 `9e0ee98`이다.

## Route

Route B, L2. 새 기능이지만 인증, 과금 차단, 승인 조건, 복구를 바꾸지 않는다. 총괄 AI를 부르는 조건은 더 엄격해지기만 한다.

## 정한 것

- 구성은 배정표에 사람이 적는다. BATON이 배정표를 고치지 않는다는 기존 규칙을 지킨다.
- 적지 않은 프로젝트의 동작은 그대로 둔다. 추천만으로 총괄 AI를 막지 않는다.
- 강도를 코드가 대신 고르지 않는다. 대화의 AI가 제안하고 사람이 답하며, 이유를 승인함에 보인다.

## 검증

모델을 부르지 않는다. Linux 컨테이너에서 확인했다.

- `tests/test_structure.py` 9개 통과.
- 전체 시험 1,755개를 돌렸다. 실패는 모두 Windows 전용인 라운지 시험 모듈 4개에서 났고, 고치기 전 base에서 같은 모듈을 돌렸을 때와 실패 목록이 같다. 그래서 전체 통과의 증거로 쓰지 않는다.
- `baton routing structure`를 모델 목록이 빈 지원 파일로 직접 실행해 추천이 나오는 것을 확인했다.
- PR 71의 Codex 검토: 지적 1건(스킬에 묶음의 worker 실행과 계획 승인 단계가 빠짐). 고쳤다.

## 남은 것

- 실제 AI가 스킬을 여는지와 알맞게 제안하는지.
- 대화 직접, 워커 1개, 총괄 분할의 사용량 비교. 실제 한도를 쓰므로 따로 묻는다.

## 완료

2027-01-02(KST) PR 74로 main에 병합했다(`54314ed`). Windows Python 3.11과 3.12에서 각각 1802개가 통과했다(run 53253272306).
