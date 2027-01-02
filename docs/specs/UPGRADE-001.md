# UPGRADE-001 — 업데이트해도 이어서 쓰기

```toml
kind = "spec"
id = "UPGRADE-001"
status = "approved"
owner = "Claude Code"
revision = 1
approved_by = "사용자"
approved_at = "2027-01-02"
approval_ref = "2027-01-02 13:36 KST '라운지는 아직 넣지말고 진행해봐': 1.0 전에 필요한 일로 제안한 'Windows 설치와 업데이트 확인'을 진행하라는 지시. 아래 세부는 Claude가 정했다"
```

게시된 버전을 쓰던 사람이 새 버전으로 올려도 설정, 작업 기록, 승인 기록이 남고 하던 일을 이어서 할 수 있어야 한다.

## UPGRADE-001-REQ-01 업데이트 뒤에도 이어서 쓴다

### UPGRADE-001-AC-01

게시된 wheel로 만든 기록은 새 버전으로 올린 뒤 모두 그대로다. 승인을 기다리던 작업은 새 버전에서 승인되고, 준비, 일시 정지, 실패한 작업은 이어진다. 이전 버전에만 있던 파일은 설치 폴더에 남지 않는다.
배포 전에 `scripts/qualify_upgrade.py`에 게시된 wheel을 주어 Windows에서 확인한다.

### UPGRADE-001-AC-02

BATON이 이전 버전에서 설치한 `baton-flow` 스킬은 설치한 뒤 바뀌지 않았으면 새 버전의 스킬로 바꿀 수 있다. `baton skills update`가 이 프로젝트와 사용자 폴더에서 찾아 바꾼다.
사람이 고친 스킬과 BATON이 설치하지 않은 스킬은 바꾸지 않고 `skill_conflict`로 알린다. 바꾸다가 실패하면 이전 스킬이 그대로 남는다. 그 사이 다른 프로그램이 같은 자리를 차지했으면 둘 다 지우지 않고 이전 스킬이 있는 곳을 알린다.
시작 전 확인(SKILL-GUARD-001)은 그대로다. 이전 버전의 스킬이 있으면 바꾸기 전까지 AI를 시작하지 않고, 안내에 이 명령을 적는다.

### UPGRADE-001-AC-03

출력의 글자 표(코드 페이지)에 없는 문자가 답에 있어도 명령은 실패로 끝나지 않는다. 그 문자만 `\uXXXX`로 적어 JSON의 뜻은 같다. JSON이 아닌 출력(`memory export`의 Markdown 등)에는 그 표기가 그대로 남으므로, 원래 문자가 필요하면 `PYTHONIOENCODING=utf-8`을 쓴다.

### UPGRADE-001-AC-04

Git 저장소에 스킬을 설치할 때 `.claude/.gitattributes`나 `.agents/.gitattributes`가 없으면 `skills/** -text`를 적어 만든다. Git for Windows의 기본 설정이 줄바꿈을 바꿔도 작업 폴더의 스킬이 승인한 내용과 같게 남는다.
이미 있는 파일은 고치지 않는다. 이전 버전에서 설치한 프로젝트에는 `baton skills update`가 만든다.

## 범위 밖

이전 버전으로 되돌리기, 새 버전 내려받기와 설치를 자동으로 하는 일은 넣지 않는다.
