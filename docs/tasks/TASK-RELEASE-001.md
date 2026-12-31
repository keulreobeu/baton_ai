# TASK-RELEASE-001 — 라운지를 뺀 배포본

```toml
kind = "task"
id = "TASK-RELEASE-001"
status = "in_progress"
owner = "Claude Code"
level = 2
specs = ["docs/specs/RELEASE-001.md"]
scope = ["setup.py", "pyproject.toml", "scripts/qualify_flow_package.py", "src/baton/__init__.py", "src/baton/__main__.py", "src/baton/cli.py", "src/baton/skills.py", "tests/test_release.py", "tests/test_error_help.py", "README.md", "SETUP.md", "docs/lounge-setup.md", "docs/specs/RELEASE-001.md", "docs/tasks/TASK-RELEASE-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["RELEASE-001-AC-01", "RELEASE-001-AC-02", "RELEASE-001-AC-03"]

[[verification]]
command = "GitHub Actions windows-latest Python 3.11/3.12"
result = "not_run"
evidence = "docs/tasks/TASK-RELEASE-001.md"
acs = ["RELEASE-001-AC-01", "RELEASE-001-AC-02", "RELEASE-001-AC-03"]
```

착수 base는 `13250c3`이다. 전체 테스트를 한 번만 돌리려고 채팅기록 전용 대시보드(PR 67, TASK-LOUNGE-CHATS-002)와 리서치 스킬(PR 66, TASK-RESEARCH-002)을 이 브랜치에 합쳤다. 세 가지를 함께 병합한 뒤 0.2.0을 배포한다.

## Route

Route B. 빌드 단계 하나와 라운지를 빌려 쓰던 한 곳을 고치는 L2 작업이다. 스킬 승인 규칙은 바꾸지 않는다. BATON에 들어 있는 스킬을 찾는 위치는 그대로이고 찾는 코드만 라운지 밖으로 옮겼다.

## 검증

`scripts/qualify_flow_package.py`로 실제 wheel을 만들어 일반 가상환경과 `--target` 두 방식으로 설치해 확인했다(Linux, Python 3.13). 라운지 파일 0개, 나머지 파일 모두 포함, `baton lounge` 안내, 내장 스킬 인식, `baton chats` 화면이 열리는 것을 확인한다. 모델 호출은 없다.
Windows 전체 테스트와 Windows에서 만든 wheel 확인은 남았다.

세 작업을 합치자 CI 계획의 크기가 경고 기준 25,000자를 88자 넘었다(실제 한도 30,000자). TASK-SKILL-GUARD-001 때처럼 추적표에는 AC마다 핵심 시험만 남겨 6개를 뺐다. 뺀 시험도 전체 테스트에서 그대로 돈다. 다음 작업에서 다시 넘지 않게 계획을 줄이는 방법은 따로 정해야 한다.
