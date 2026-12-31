# RELEASE-001 — 배포본에 넣는 것과 빼는 것

```toml
kind = "spec"
id = "RELEASE-001"
status = "approved"
owner = "Claude Code"
revision = 1
approved_by = "사용자"
approved_at = "2027-01-01"
approval_ref = "2027-01-01 04:04 KST '라운지는 UI 개선 되기 전까지는 일단 베포에는 안올리도록', 04:08 KST '지금 결정된걸로만 배포를 우선 업데이트 해줘'. 아래 세부는 Claude가 정했다"
```

사용자가 UI 개선이 끝났다고 확인할 때까지 라운지를 배포본(wheel)에 넣지 않는다. 다른 기능은 그대로 넣는다.

## RELEASE-001-REQ-01 라운지를 뺀 배포본

### RELEASE-001-AC-01

wheel에는 이름이 `lounge`로 시작하는 모듈과 화면 파일이 없고, `src/baton`의 나머지 파일은 모두 있다. 이전 빌드가 남긴 폴더에 라운지가 있어도 들어가지 않는다.
`pip install -e`로 설치한 checkout에서는 라운지를 그대로 쓴다. 라운지를 다시 넣을 때는 `setup.py`를 지운다.

### RELEASE-001-AC-02

배포되는 모듈은 `lounge*` 모듈을 가져다 쓰지 않는다. 라운지 없이도 모든 모듈을 읽을 수 있고, `baton --help`에 라운지가 나오지 않으며, `baton lounge`는 배포본에 없다는 안내를 보이고 종료 코드 2로 끝난다.

### RELEASE-001-AC-03

배포본에 함께 들어가는 `SETUP.md`는 라운지가 배포본에 없고 checkout에서만 쓸 수 있다고 적는다. 준비 절차는 저장소의 `docs/lounge-setup.md`에 둔다.

## 범위 밖

GitHub가 태그마다 붙이는 소스 압축 파일과 `sdist`에는 저장소의 파일이 그대로 있어 라운지 코드도 들어 있다. 배포는 wheel로만 한다.
