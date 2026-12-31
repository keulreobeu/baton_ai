# TASK-LOUNGE-WEB-PORT-001 · 라운지 단위 1·2를 현재 main 위로 옮기고 단위 3을 다시 설계

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-PORT-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/LOUNGE-WORK-001.md", "docs/specs/SETUP-001.md"]
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
base = "e4c5059"
source = "5fa818ee21f9f8d9057896f51bd617b6d77d7762"
scope = ["SETUP.md", "src/baton/__main__.py", "src/baton/lounge_launcher.py", "src/baton/lounge_notify.py", "src/baton/lounge_projects.py", "src/baton/lounge_server.py", "src/baton/lounge_session.py", "src/baton/lounge_setup.py", "src/baton/static/lounge.css", "src/baton/static/lounge.html", "src/baton/static/lounge.js", "tests/test_lounge_launcher.py", "tests/test_lounge_notify.py", "tests/test_lounge_projects.py", "tests/test_lounge_server.py", "tests/test_lounge_session.py", "tests/test_lounge_setup.py", "docs/specs/lounge-web-001.md", "docs/specs/LOUNGE-WORK-001.md", "docs/plans/lounge-web-mvp.md", "docs/adr/adr-lounge-web-001.md", "docs/tasks/task-lounge-web-g0-boundary-001.md", "docs/tasks/task-lounge-web-g0-command-001.md", "docs/tasks/task-lounge-web-g0-reopen-001.md", "docs/tasks/task-lounge-web-g0-shortcut-test-001.md", "docs/tasks/task-lounge-web-g3-design-001.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/task-lounge-web-port-001.md", "docs/tasks/task-lounge-web-unit1-001.md", "docs/tasks/task-lounge-web-unit1-fix-001.md", "docs/tasks/task-lounge-web-unit1-fix-002.md", "docs/tasks/task-lounge-web-unit1-fix-003.md", "docs/tasks/task-lounge-web-unit1-fix-004.md", "docs/tasks/task-lounge-web-unit1-version-001.md", "docs/tasks/task-lounge-web-unit2-001.md", "docs/tasks/task-lounge-web-unit2-fix-001.md", "docs/tasks/task-lounge-web-unit2-fix-002.md", "docs/tasks/task-lounge-web-unit2-fix-003.md", "docs/tasks/task-lounge-web-unit2-fix-004.md", "docs/tasks/task-lounge-web-unit2-fix-005.md", "docs/tasks/current.md", "docs/sdd/traceability.json", "src/baton/runtime.py", "src/baton/lounge_console.py", "src/baton/lounge_work.py", "src/baton/static/lounge-work.js", "src/baton/static/words.js", "tests/test_lounge_work.py", "src/baton/lounge_open.py", "src/baton/static/lounge-session.js", "tests/test_lounge_open.py", "src/baton/lounge_tasks.py", "src/baton/static/lounge-tasks.js", "tests/test_lounge_tasks.py", "src/baton/lounge_summary.py", "src/baton/static/lounge-summary.js", "tests/test_lounge_summary.py", "src/baton/subscription.py", "src/baton/contracts.py", "src/baton/evidence.py", "tests/git_sites.py", "src/baton/lounge_folder.py", "src/baton/lounge_keys.py", "src/baton/credential_server.py", "src/baton/static/credentials.css", "src/baton/static/credentials.html", "src/baton/static/credentials.js", "tests/test_credential_server.py", "src/baton/lounge_home.py", "src/baton/static/lounge-home.js"]
acs = ["SETUP-001-AC-01"]
implementation_acs = ["LOUNGE-WEB-001-AC-01", "LOUNGE-WEB-001-AC-02", "LOUNGE-WEB-001-AC-03", "LOUNGE-WEB-001-AC-04", "LOUNGE-WEB-001-AC-05", "LOUNGE-WEB-001-AC-06", "LOUNGE-WEB-001-AC-07", "LOUNGE-WEB-001-AC-13", "LOUNGE-WORK-001-AC-01", "LOUNGE-WORK-001-AC-02", "LOUNGE-WORK-001-AC-03", "LOUNGE-WORK-001-AC-04", "LOUNGE-WORK-001-AC-05", "LOUNGE-WORK-001-AC-06", "LOUNGE-WORK-001-AC-07", "LOUNGE-WORK-001-AC-08"]
```

## Route

Route A. 새 기능을 넣지 않고 12월 7일에 사용자가 범위를 수락한 단위 1·2를 옮긴다. 단위 3은 구현하지 않는다.
2026-12-31(KST) 사용자는 라운지 작업을 이어 가라고 했다. main 병합은 사용자가 정한다.

## 한 일

- 한 번도 원격에 올리지 않은 로컬 브랜치의 최종 상태를 한 커밋으로 가져왔다. 커밋 이력은 PC의 원본 브랜치에 그대로 있다.
- 결제 설정과 로그인 검사는 라운지가 따로 만든 함수 대신 main의 `subscription.py`를 쓴다. `quota_window.py`와 그 시험은 main 그대로다. main의 규칙이 막는 환경 변수와 설정이 더 많다.
- `SETUP.md`의 라운지 절은 현재 문서의 A/B/C 구성에 맞췄다.
- Linux의 Chromium에서 옮긴 화면을 열어 프로젝트 등록, 선택, 설정 표시가 동작하는 것을 확인했다. 화면 오류는 없었다.
- 단위 3의 예전 설계(단위 3 설계 Task, ADR A15)는 독립 검토 FAIL 기록으로 남긴다. 새 초안은 [LOUNGE-WORK-001](../specs/LOUNGE-WORK-001.md)이다.

## 승인 전에 먼저 구현한 부분

2026-12-31(KST) 새벽, 사용자는 아침까지 할 수 있는 일을 전부 진행하고 어지간한 것은 스스로 판단하라고 했다. 그 말에 따라 Claude가 [LOUNGE-WORK-001](../specs/LOUNGE-WORK-001.md)의 구현을 먼저 시작했다.
구현할 때는 Spec이 승인되지 않은 초안이었고, 사용자가 범위를 줄이면 되돌릴 수 있게 단계마다 커밋을 나눴다.

- L2(AC-01, 02, 03): 상단 메뉴, 홈의 프로젝트별 요약, 보고함. 답은 `inbox.respond`로만 한다. worker가 켜져 있는지는 잠금을 가져가지 않고 본다(`runtime.lock_held`). `baton worker`를 `--parallel` 없이 켠 경우는 잠금이 없어 `꺼짐`으로 보인다.
- 화면의 한국어 문구는 `dashboard.js`의 것을 `words.js`에 복사했고 시험이 둘을 같게 유지한다. 관제 화면이 `words.js`를 함께 쓰게 하는 정리는 동시 실행 브랜치가 `dashboard.js`를 고치고 있어 미뤘다.
- L3(AC-06, 07): 새 세션과 보고에서 여는 세션, AI 연결의 Antigravity. 확인 화면이 보인 내용 그대로 한 번만 연다. 열기 직전에 `check_provider`로 구독과 과금 설정을 검사한다. 창은 `lounge_console.py`가 열고, CLI가 실패로 끝날 때만 창을 남긴다.
- 시험으로 알게 된 것: 작업 폴더에 파일을 두면 Git이 무시하는 파일이라도 변경으로 세어 검증 결과가 무효가 된다. 그래서 인계 파일은 언제나 프로젝트의 `.local_runtime/lounge-handoff`에 두고, `이어서 작업`에는 전체 경로를 알려 준다.
- L4(AC-04, 05): 작업 맡기기와 작업 실행 켜기. 등록 내용은 기존 `managed.validate`로 검사하고, 미리보기는 아무 파일도 만들지 않는다. 배정표의 역할로 맡기면 지금 고르는 모델만 승인 목록에 적어 보인다. 라운지에서 켜는 worker는 잠금으로 확인할 수 있도록 2건 이상만 고를 수 있다.
- L5(AC-08): 보고함의 `AI로 요약`. 화면에 보이는 값만 담은 글을 먼저 보이고, 누르면 설정 요청과 같은 길(빈 폴더, 도구 없음, Claude만)로 한 번 보낸다. 가짜 답으로만 시험했고 실제 AI는 부르지 않았다.

### L2~L5의 독립 검토와 확인

작성에 참여하지 않은 별도 Claude 에이전트가 읽기 전용으로 검토해 9건을 지적했다(높음 1, 중간 5, 낮음 3). 모두 고쳤고, 고친 내용을 다시 검토받지는 않았다.

| 지적 | 고친 방법 |
| --- | --- |
| 프로젝트의 `.claude` 설정이 구독 밖 과금을 켜도 대화형 Claude가 열림 | 두 설정 파일을 열기 직전에 검사하고 과금 설정, 권한 확인을 끄는 설정, 읽을 수 없는 파일이면 열지 않음 |
| 자동 새로 고침이 쓰던 답을 지움 | 답을 쓰는 동안 도착한 응답을 버림 |
| `--parallel` 없이 켠 worker가 꺼짐으로 보임 | 화면과 Spec에 볼 수 있는 범위를 적음 |
| Orca 작업이 실행 중으로 세어지지 않음 | 관제 화면과 같은 규칙을 씀 |
| worker 창을 연달아 두 개 열 수 있음 | 연 뒤 20초 동안 다시 열지 않음 |
| 프로젝트 선택에 실패하면 앞 프로젝트의 보고함이 열림 | 선택한 프로젝트와 같을 때만 엶 |
| 꺼 둔 Claude로 요약을 보냄 | 설정을 확인해 거부함 |
| 프로젝트 안의 링크를 허용 경로로 받음 | 거부함 |
| 로그인 확인 중에 시작된 작업을 이어서 열 수 있음 | 열기 직전에 다시 비교함 |

2026-12-31(KST) Linux, Python 3.11에서 라운지와 관련 시험 142건이 통과했고 1건은 Windows 전용이라 건너뛰었다. Chromium에서 가짜 프로젝트로 모든 메뉴를 열어 보았다. 모델 호출은 0이다.
Windows에서 새 창이 실제로 열리는지는 시험(`test_a_window_outlives_the_process_that_opened_it`)이 CI에서 확인한다. 실제 세 CLI가 시작 문장을 받는지는 확인하지 않았다.

### 첫 Windows 전체 시험과 고친 것

2026-12-31(KST) `74f1b39`의 Windows 시험은 Python 3.11과 3.12에서 모두 실패했다. 3.12는 1,449건 가운데 실패 205건, 오류 12건이다. L2~L5에서 새로 더한 시험은 새 창 시험을 포함해 모두 통과했다. 원인은 네 가지다.

| 원인 | 고친 방법 |
| --- | --- |
| 관리자 권한으로 실행하면 새 파일의 소유자가 Administrators가 되어, 접근 권한이 사용자 하나뿐인데도 라운지가 열리지 않음 | 접근 권한이 사용자 하나뿐이고 소유자가 이 실행의 기본 소유자면 받아들임. 폴더 규칙은 그대로다 |
| 한글 경로에 바로가기를 저장하지 못함(시스템 언어가 영어인 Windows로 추정) | `WScript.Shell` 대신 `IShellLinkW`를 직접 씀(ADR D9) |
| 시험 이름이 늘어 BATON 자신의 검토 증거가 128,000바이트를 넘음 | 증거를 저장할 때만 상한을 256,000바이트로 올림. 다른 입력의 상한은 그대로다 |
| `runtime.py`에서 함수를 나눠 Git 호출 위치 이름이 바뀜 | `tests/git_sites.py`의 전달 함수 목록에 `_lock_path`를 더함 |

Linux에서 관련 시험을 다시 통과했다. `5ce3249`의 Windows CI는 Python 3.11과 3.12에서 각각 1,460건 모두 통과했고 건너뛴 시험은 없다(PR 49, 약 46분). 이 결과는 PR 50, 51을 합치기 전의 것이다.

### PR 50, 51과 합침

PR 51의 `b662a71`(PR 50 포함)을 합쳤다. 합치기 전의 라운지 상태는 `5ce3249`에 있다. PR 50과 51에는 라운지 코드가 없다.
묶음의 결정을 보고함과 홈의 건수, AI 요약에 넣고 화면 문구를 `dashboard.js`와 다시 맞췄다.
Linux에서 관련 시험이 통과했다. `test_lounge_projects`의 4건은 Windows에서만 통과하며, 옮기기 전에도 같았다.

### 사용자 승인

2026-12-31 10시 1분(KST) 사용자가 확인 카드에서 "모두 승인하고 병합"을 골라 LOUNGE-WORK-001 전체를 승인했다. 10시 3분에는 "v1, v3빼고 병합시켜 지금 병합허용한것도 있는데 한번에 할 수 있으면 중단시키고 한번에해"라고 했다.
합친 상태 `3f8c97f`는 Windows CI에서 Python 3.11과 3.12 각각 1,513건을 모두 통과했고(건너뜀 없음), PR 49 하나로 main에 병합했다(`e60c4d5`, PR 46, 47, 48, 50, 51 포함).

### 사용자 PC 확인

2026-12-31(KST) 사용자의 Windows PC에 `e60c4d5`를 새로 복제하고 전용 가상환경(Python 3.12.16)에 설치했다. 시험용 데이터 홈으로 첫 실행, 두 번째 실행, 바로가기 실행이 모두 같은 서버로 열렸고 `lounge stop` 뒤에 남은 프로세스는 없었다. 라운지 새 시험 50건도 통과했다. 모델 호출은 0이다.
기본 데이터 홈으로 여는 것, 브라우저에 그려진 화면, 실제 AI 세션 창과 AI 요약은 확인하지 않았다.

### 첫 사용 의견 반영

2026-12-31 12시 21~23분(KST) 사용자가 라운지를 써 보고 말한 것을 고쳤다.

| 사용자의 말 | 고친 것 |
| --- | --- |
| "실행파일 박스 밖으로 나가는 문제" | 긴 경로가 상자 안에서 줄을 바꾼다. 폭 1160과 390에서 모든 화면에 넘침이 없음을 Chromium으로 확인했다 |
| "키관리로 가면 종료코드 뜨면서 안열리는듯" | PC의 라운지 환경에 `[credentials]`가 빠졌었다. SETUP에 적고, 없으면 화면에서 알린다 |
| "폴더 찾아보기 하면 탐색기 떠서 폴더 선택하도록" | `lounge_folder.py`가 별도 프로세스로 Windows 폴더 선택 창을 띄운다. 창을 띄울 수 없는 PC에서만 예전 목록을 쓴다 |
| "키관리도 같은 페이지 쓰도록 해 다른 창이면 불편해" | `lounge_keys.py`가 키 화면을 창 없는 별도 프로세스로 띄우고 같은 탭에서 연다. 금고와 라운지의 프로세스 분리(ADR D1)는 그대로다 |
| "UI디자인도 통일해 일단은 키관리 UI스타일로" | 라운지가 `credentials.css`를 그대로 쓰고 `lounge.css`에는 라운지에만 있는 것만 남겼다. 키 화면처럼 밝은 색만 쓴다 |

PR 55로 main에 병합했다(`f06eaca`, 2026-12-31 13시 33분 KST 사용자 승인). `def700b`의 Windows CI는 Python 3.11과 3.12에서 각각 1,557건을 건너뜀 없이 통과했다. 사용자 PC에서 폴더 선택 창과 키 화면의 시작과 종료를 확인했다.

### 홈 화면

2026-12-31 14시 0분(KST) 사용자가 "라운지는 홈 화면에 다양한 정보가 한눈에 보기 좋게 들어왔으면 좋겠어"라고 하며 최신 알림, 스케줄, 새 대화, 프로젝트 설정을 들었다. `lounge_home.py`가 기존 기록에서 알림과 예정된 일을 읽고 `lounge-home.js`가 보인다(AC-02).
"스케줄"이 무엇인지는 말하지 않아 BATON이 앞으로 할 일의 시각으로 읽었다.
14시 1분에 "라운지가 켜지면 API도 같이 켜지도록 굳이 독립으로 만들 필요 없을것같은데"라고 했다. 화면이 열릴 때 키 화면도 켜고 30분 뒤에 끄던 것을 없앴다. 프로세스까지 합칠지는 ADR D1을 바꾸는 일이라 사용자에게 물었다.
PR 56으로 main에 병합했다(`087decd`, 2026-12-31 15시 14분 KST 사용자 승인). 키 화면은 사용자가 "함께 켜지게만 하기"를 골라 별도 프로세스로 둔다.

### 프로젝트 여러 개 등록과 CMD 창

2026-12-31 23시 12분(KST) 사용자가 "프로젝트 등록하면 어러개 등록할 수 있도록 해야지", 이어서 홈에 들어갈 때마다 CMD 창이 떴다가 사라진다고 했다.

- 여러 개 등록은 전부터 됐지만 화면에서 알 수 없었다. 등록 칸을 프로젝트 목록 바로 아래로 옮기고, 등록한 수와 결과를 그 옆에 보인다. 추가하면 칸을 비워 다음 폴더를 받는다. `기본 작업 폴더`는 폴더 찾아보기의 시작 위치라고 적고 접어 둔다.
- 라운지 서버가 콘솔 없는 `pythonw.exe`라서, 홈이 프로젝트마다 부르는 Git이 매번 새 콘솔 창을 만들었다. 서버를 보이지 않는 콘솔을 가진 `python.exe`로 시작해 서버가 부르는 모든 명령이 그 콘솔을 쓰게 했다.

## 확인

2026-12-31(KST) Linux, Python 3.11에서 실행했다. 모델 호출은 0이다.

| 시험 | 옮긴 뒤 | 옮기기 전 `5fa818e` |
| --- | --- | --- |
| `test_lounge_setup` | 50건 통과 | 50건 통과 |
| `test_lounge_session` | 22건 통과 | 22건 통과 |
| `test_lounge_projects`, `_server`, `_notify`, `_launcher` | 118건 가운데 일부 실패 | 같은 시험이 똑같이 실패 |
| `test_quota_window` | 30건 통과 | 해당 없음 |

실패는 Windows 전용 실행기와 알림을 Linux에서 돌려서 난다. 처음 비교에서 `test_p11`과 `test_p13`이 옮긴 쪽에서만 한 번 더 실패했고, 두 번 다시 돌리자 양쪽이 같았다.
그래서 옮기면서 새로 깨진 것은 이 범위에서 찾지 못했다. Windows에서 통과한다는 증거는 아직 없다.

## 남은 일

- Windows 전체 회귀(원격 CI)와 옮긴 후보의 독립 검토
- 사용자 PC에서 바로가기와 화면 확인
- LOUNGE-WORK-001 사용자 승인

## 원격에 올리기 전 점검

- 첫 게시는 이 Task의 커밋 하나, 그다음 게시는 L2~L5와 검토 반영 커밋이다. 비밀값, 이메일, 개인 폴더 경로가 없음을 확인했다. `sk-ant-synthetic` 문구는 시험용 가짜 값이다.
- PC에만 있는 다른 라운지 브랜치와 정산 설계 초안은 올리지 않는다.
