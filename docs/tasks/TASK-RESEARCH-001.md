# TASK-RESEARCH-001 — 라운지의 리서치 모드

```toml
kind = "task"
id = "TASK-RESEARCH-001"
status = "verified"
owner = "Claude Code"
level = 2
specs = ["docs/specs/RESEARCH-001.md"]
scope = ["src/baton/research.py", "src/baton/research_skills", "src/baton/lounge_open.py", "src/baton/static/lounge-session.js", "src/baton/static/lounge.html", "tests/test_lounge_open.py", "tests/test_lounge_work.py", "pyproject.toml", ".gitattributes", "README.md", "docs/specs/RESEARCH-001.md", "docs/tasks/TASK-RESEARCH-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["RESEARCH-001-AC-01", "RESEARCH-001-AC-02", "RESEARCH-001-AC-03"]

[[verification]]
command = "GitHub Actions verify.yml run 52934567361 (pull_request, headSha a9d1dae): plan, offline windows-latest 3.11/3.12, gate"
result = "passed"
tests_run = 1639
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-RESEARCH-001.md"
acs = ["RESEARCH-001-AC-01", "RESEARCH-001-AC-02", "RESEARCH-001-AC-03"]
```

착수 base는 `a8f563b`다. 사용자가 2026-12-31 17:47 KST에 demolab 스킬을 리서치할 때 쓸 수 있게 하고 설명에도 적으라고 했다. main 병합은 따로 묻는다.

## Route

Route B. 라운지 새 세션의 목적 하나와 설명을 더하는 L2 작업이다. 인증, 과금, 권한, 복구를 바꾸지 않는다.

## 정한 것

- "리서치할 때"를 웹 자료 조사로 읽었다. demolab의 `deep-research`는 숫자 지표로 실험하는 R&D 모드와 맞지 않아 라운지의 새 세션 목적으로 넣었다.
- 스킬 원문은 고치지 않고, BATON의 규칙과 다른 부분은 인계 파일에서 막는다.
- 사용자가 스킬을 따로 설치하지 않아도 세 AI 모두 쓰도록, 열 때 프로젝트의 인계 폴더에 스킬을 둔다.
- `nano-banana-parallax`와 이미지 생성 스크립트는 유료 API 키가 필요해 뺐다.

## 검증

가짜 AI로만 시험하며 모델 호출과 인터넷 접속은 없다. 실제 AI의 리서치 세션은 아직 해 보지 않았다.
