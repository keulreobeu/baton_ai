# TASK-RESEARCH-002 — 라운지 없이 쓰는 리서치 스킬

```toml
kind = "task"
id = "TASK-RESEARCH-002"
status = "verified"
owner = "Claude Code"
level = 2
specs = ["docs/specs/RESEARCH-001.md"]
scope = ["src/baton/research.py", "src/baton/research_skills", "src/baton/bundled/baton-research", "src/baton/cli.py", "tests/test_lounge_open.py", "pyproject.toml", ".gitattributes", "README.md", "docs/specs/RESEARCH-001.md", "docs/tasks/TASK-RESEARCH-002.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["RESEARCH-001-AC-01", "RESEARCH-001-AC-02", "RESEARCH-001-AC-03", "RESEARCH-001-AC-04"]

[[verification]]
command = "GitHub Actions verify.yml run 53026577349 (pull_request, headSha 2ac9faf): plan, offline windows-latest 3.11/3.12 x 3, gate"
result = "passed"
tests_run = 1749
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/tasks/TASK-RESEARCH-002.md"
acs = ["RESEARCH-001-AC-01", "RESEARCH-001-AC-02", "RESEARCH-001-AC-03", "RESEARCH-001-AC-04"]
```

base는 `13250c3`이다. 사용자가 2027-01-01 04:07 KST에 "그러면 그 설명을 해주면 될듯?"이라고 했다. 새 명령을 만들지 않고 스킬 하나로 묶어 설명에 적으라는 뜻으로 읽었다.

- 인계 파일에 있던 규칙을 `SKILL.md`로 옮겨 라운지와 스킬이 같은 규칙을 쓴다.
- 설치는 이미 있는 `baton skills fetch`와 `approve`를 쓴다. 검사에서 막는 항목은 없고 알리는 항목은 3개(주소 2개, 원문에 나오는 `GEMINI_API_KEY`)다.
- 스킬 파일은 패키지 안에 한 벌만 둔다. 라운지도 이 파일을 쓴다.
- 라운지는 배포에서 빠지므로 README의 리서치와 모델 카드 설명, 모델 카드 초안이 없을 때의 안내를 라운지 없이도 맞는 말로 고쳤다.

Route B. 이미 있는 스킬 파일과 규칙을 한 폴더로 묶고 설명을 고치는 L2 작업이다. 인증, 과금, 권한, 복구를 바꾸지 않는다.

## 검증

가짜 AI로만 시험하며 모델 호출과 인터넷 접속은 없다. 실제 AI가 이 스킬로 조사하는 것은 아직 해 보지 않았다.

## 완료

2027-01-01(KST) PR 65로 main에 병합했다(`932f2c7`). Windows Python 3.11과 3.12에서 각각 1749개가 통과했다(run 53026577349).
