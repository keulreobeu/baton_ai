# PLAN-LOUNGE-WEB-001 · Windows 로컬 웹 라운지 MVP

```toml
kind = "plan"
id = "PLAN-LOUNGE-WEB-001"
status = "active"
owner = "라운지 계약 작성 워커 (회차별 담당은 Task)"
specs = ["docs/specs/lounge-web-001.md"]
adr = "docs/adr/adr-lounge-web-001.md"
task = "docs/tasks/task-lounge-web-mvp-001.md"
amendment_task = "docs/tasks/task-lounge-web-g0-boundary-001.md"
reopen_task = "docs/tasks/task-lounge-web-g0-reopen-001.md"
command_task = "docs/tasks/task-lounge-web-g0-command-001.md"
unit2_task = "docs/tasks/task-lounge-web-unit2-001.md"
unit2_fix_task = "docs/tasks/task-lounge-web-unit2-fix-001.md"
g3_design_task = "docs/tasks/task-lounge-web-g3-design-001.md"
base = "d6fbfda26540cd2533031a7882c8aa56545c26b5"
```

[LOUNGE-WEB-001](../specs/lounge-web-001.md)을 네 작업 단위로 나눈다. 각 단위는 다음 순서로 진행한다.

1. 가장 작은 실패 시험을 작성한다.
2. 구현한다.
3. 같은 검사를 다시 실행한다.
4. Task 증거를 갱신하고 검증한 범위를 로컬 커밋한다.

이 Plan은 G0 승인 뒤 active다. Spec revision 3·4의 경계 보완(B1–B3과 그 후보 검토 지적 C1–C6)은 [TASK-LOUNGE-WEB-G0-BOUNDARY-001](../tasks/task-lounge-web-g0-boundary-001.md)이 소유한다. revision 5·6의 재개 보완(R1 세션 유효성과 탭 상태, R2 첫 알림과 결과 알림, R3 정지·재시작 결과, R4 창 없는 CLI의 최종 표시, R5 복구 진단의 부작용)은 [TASK-LOUNGE-WEB-G0-REOPEN-001](../tasks/task-lounge-web-g0-reopen-001.md)이 소유한다. G0에서 시험 사례를 정의하고 G1에서 시험 코드를 작성한다. revision 7·8의 행별 반례와 정적 대조는 [명령 계약 Task](../tasks/task-lounge-web-g0-command-001.md)에 있다.

## 게이트와 결정자

독립 검토는 FLOW-001-AC-04를 따른다. 작성자와 분리된 검토 워커가 필수다. 다른 모델을 우선하고, 모델 identity를 확인할 수 없으면 cross-model 근거로 세지 않는다. provider가 다른 것은 선호이며 필수 조건이 아니다. 대상 프로젝트 정책에 Cross 조건이 명시된 경우에만 그 조건을 더한다. 작성자의 자기 검토, 검토자의 수정, 후보·base·설정 변경은 검토 증거를 무효로 만든다.

| 게이트 | 통과 조건 | 담당·결정자 | 다음 상태 |
| --- | --- | --- | --- |
| G0 계약 설계 | Spec·Plan·ADR·Task·traceability 문서 후보를 고정한다. 오프라인 `check_sdd.py`가 부모·경계·재개·명령 Task base(`d6fbfda2`, `7f24d584`, `e1d06156`, `7fb38120`) 각각에서 PASS다. 코디네이터 설계 검토(`plan-eng-review`)와 분리된 검토 워커의 독립 검토가 PASS다. 독립 검토는 F1–F5, B1–B3, C1–C6, R1–R5와 명령 계약의 다섯 반례와 revision 7 독립 검토 지적 세 건을 다시 확인한다. 설계 검토는 기존 승인 Plan/ADR이 이 설계를 덮지 못한다는 판단에 근거한다. 사용자는 Spec 승인, ADR D1·D2·D3·D7·D11과 O1을 결정한다. | 작성: 작성 워커. 검토: 코디네이터, 독립 검토 워커. 승인: 사용자 | Spec approved, Plan active, ADR accepted, Task가 Lounge Spec을 연결 |
| G1 단위 1 구현 | 아래 단위 1 시험을 작성하고 V1을 통과한다. 작업 단위 V2와 Task base 기준 SDD 검사를 통과한다. AC-01~04·13과 실제 시험 symbol의 대응을 단위 1 영구 Task(정정 Task 포함)에 기록한다. LOUNGE-WEB-001 feature의 traceability 전체 등록은 이후 단위가 나머지 AC-05~12 8개의 실제 시험을 제공한 뒤 한 번 한다(2026-12-06 사용자 결정). 고정 후보의 독립 검토와 로컬 커밋 SHA를 남긴다. | 구현: 작성 워커 1명. 검토: 분리된 검토 워커 | 단위 2 착수 가능 |
| G2 단위 2 착수 | ADR O2(로그인 조회 명령)와 O3(첫 설치 항목)에 대한 사용자 결정이 있다. 프로젝트 파일 쓰기 범위도 승인되어 있다. **결정됨(사용자 G2, Spec 개정 11에서 범위 정정)**: Codex와 Claude 둘 다, 기존 설치기로 baton-flow 두 호스트, 쓰기는 선택한 프로젝트의 SETUP 5절 정책 정본 한 곳·`baton-routing.md`·승인한 호스트 스킬 폴더. 상태 명령·버전은 배정 지시 값, 나머지 방법은 작성자 구현 선택이다. 기준 `d33f9b3b` | 사용자 | 단위 2 구현 |
| G3 단위 3 착수 | ADR D6–D8에 대한 코디네이터 재검토와 O5 결정이 있다. 이중 실행 사례 중심의 독립 검토 계획도 있다. **진행(2026-12-07)**: O5는 사용자 결정으로 닫혔다(ADR O5). 단위 3 구현은 사용자가 승인했고, 조건은 [G3 설계 Task](../tasks/task-lounge-web-g3-design-001.md)의 복구 설계(ADR A15, 승인 조건 G3-1…G3-9, 정상·반례 사례)가 작성자와 분리된 독립 검토에서 PASS를 받는 것이다. 1회차 후보 `dc6b22db`(ADR A14)는 FAIL(지적 6건)이었다. 2회차 설계의 사용자 결정 대상은 D7 정밀화(실행 대리자), 선행 managed 계약 채택, O8 방법이다. G2 수락 후보 `7cb4190`, 로컬 증거 `fe38a68`. 원격 CI는 미실행이다. | 작성: 작성 워커(설계 전용). 검토: 코디네이터, 독립 Codex 검토 워커. 착수 조건: 사용자 | 단위 3 구현 |
| G4 통합·완료 | 단위 4 시험, 정확한 최종 후보의 공식 순차 V3, 필수 독립 검토를 마친다. 실제 원격 CI 상태는 별도로 기록한다. 실제 브라우저 증거(O4)도 별도 기록이다. | 코디네이터. push·PR·병합은 별도 사용자 승인 | Task verified 후보 |

모델·effort 배정은 기존 `routing preview` → 관리 등록 → 설정 재조회 경로를 따른다. 실제 배정 기록과 모델 불일치는 Task에 남긴다. 검증 목적의 실제 모델·GMS 호출은 모든 게이트에서 0회다.

## 단위 1 · 실행 아이콘, 루프백 화면, 프로젝트 선택 (처음 실행 가능한 단위)

개정 9에서는 한 사용자가 같은 버전의 실행기·서버로 첫 시작, 반복 입장(L1), 동시 실행(L3·L7), 종료(L9·L10)를 수행한다. 업데이트 때는 기존 설치의 종료 명령이 성공한 뒤 같은 데이터 홈에서 새 설치의 바로가기를 연다. 구형 probe와 새 서버가 동시에 시작할 때 입장을 요구하는 사례는 제외한다. 실제 소유자에게 진 서버는 종료 21, 바인딩·게시 0이며 기존 소유자를 자동 종료하지 않는다.

G1 검토자는 `875eecd0..d2eb00ce`의 시험 디렉터리 수명과 레지스트리 세 경로를 [정정별 시험표](../tasks/task-lounge-web-unit1-version-001.md)에서 각각 확인한다. 코디네이터가 고정한 문서 반영 후보에서 같은 버전의 실행·종료·경합 대조, Windows V3와 실제 바로가기 M1을 확인한다. 이전 후보의 검증은 그 후보의 기록으로 유지한다.

**변경 예정 경로**는 G0 승인 시 Task scope에 추가한다.

- `src/baton/__main__.py`: `lounge` 분기와 도움말 한 줄
- `src/baton/lounge_launcher.py`: 실행기, 잠금, 바로가기, 정상 종료·재시작·복구, 프로세스 조회 어댑터
- `src/baton/lounge_notify.py`: 알림 계층(D11)
- `src/baton/lounge_session.py`: 입장 토큰·세션·권한 증명 판정 순수 함수(D3)
- `src/baton/lounge_server.py`, `src/baton/lounge_projects.py`
- `src/baton/static/lounge.html`, `src/baton/static/lounge.js`, `src/baton/static/lounge.css`
- `SETUP.md`: 라운지 준비 절. SETUP-001 계약 파일이므로 `tests.test_setup_docs` 회귀를 함께 실행한다.
- `tests/test_lounge_launcher.py`, `tests/test_lounge_notify.py`, `tests/test_lounge_session.py`, `tests/test_lounge_projects.py`, `tests/test_lounge_server.py`
- Task와 traceability

`pyproject.toml`, `credential_server.py`, `managed*.py`, `runtime.py`, `routing.py`는 바꾸지 않는다.

**최소 동작**은 다음 흐름이다.

1. SETUP 라운지 절에서 임시 폴더에 바로가기를 만든다.
2. 바로가기 대상을 실행하면 단일 인스턴스 서버가 뜬다.
3. 일회용 입장 토큰을 페이지가 `POST /api/session`으로 교환해 세션 쿠키와 권한 증명을 받고 빈 프로젝트 목록을 본다.
4. 기본 작업 폴더를 정하고 경로 입력이나 폴더 찾아보기로 등록한다.
5. 프로젝트를 전환하면 상단에 이름과 실제 경로가 보인다.
6. 서버를 재시작하면 설정이 복원되고 이전 증명은 거절된다.
7. 실패한 실행은 창이 없어도 알림으로 보인다.

**오프라인 수락 사례**는 `tests/test_lounge_launcher.py`(K·L·I), `tests/test_lounge_notify.py`(N), `tests/test_lounge_session.py`(A), `tests/test_lounge_projects.py`(P), `tests/test_lounge_server.py`(S)에 둔다. M1만 오프라인 suite 밖의 관측 증거다. 아래 사례의 O·S·D·C 행 번호는 [Spec AC-13의 행렬](../specs/lounge-web-001.md#lounge-command-matrix)을 가리킨다. 행의 호출·상태로 fixture를 만들고 어댑터 호출 순서, 횟수, 표시 경로와 실제 본문을 대조한다.

| 사례 | 입력 | 기대 | AC |
| --- | --- | --- | --- |
| K1 바로가기 생성 | 임시 사용자 폴더 `임시/바탕 화면`, 한글·공백 경로에 만든 전용 venv(`python -m venv --without-pip`, `.pth`로 이 checkout의 `src`를 연결) | `.lnk` 1개. COM으로 다시 읽은 대상이 그 venv의 `pythonw.exe` 절대 경로이고 인자가 `-m baton lounge`. 동일 fixture에서 이 `.lnk`의 절대 경로·SHA-256과 COM 대상·인자 실측값을 I1에 전달한다. | 01 |
| K2 다시 실행 | K1이 COM으로 다시 읽은 절대 대상과 인자 `-m baton lounge`를 그대로 두 번 실행한다. 임시 `BATON_HOME`과 `BATON_LOUNGE_BROWSER=none`을 쓴다. 시험 venv의 `.pth` 관측기가 시작 시 호출별 임시 폴더에 PID별로 `os.getpid()`, 역할(실행기 / `--serve`), `sys.prefix`를 기록한다. | 첫 실행에서 서버 하나가 `ready`가 되고 두 번째는 같은 포트에서 새 토큰을 받는다. 두 실행기 기록과 첫 호출의 `instance.json.server_pid`에 해당하는 서버 기록이 모두 있어야 하며, 각 `sys.prefix`는 K1 전용 venv 루트와 같은 디렉터리여야 한다. 서버의 OS 이미지·생성 시각은 K7에서 별도로 대조하며 이미지는 venv 밖일 수 있다. | 01, 02 |
| K3 활성 venv 무관 | 별도의 임시 venv에도 같은 관측기와 checkout의 `src` 연결을 둔다. 그 venv의 `Scripts`를 `PATH` 맨 앞에 두고 `VIRTUAL_ENV`를 그 루트로 설정한다. 빈 임시 `BATON_HOME`과 새 관측 폴더에서 같은 K1 대상·인자로 K2를 반복한다. | 두 실행기와 실제 서버 PID의 기록에 K2와 같은 K1 루트가 관측되어야 한다. 어느 하나라도 경쟁 venv의 `sys.prefix`를 기록하거나 필수 기록이 빠지면 실패다. 같은 기본 Python 이미지를 쓰는 두 venv도 이 검사로 구별한다. | 01 |
| K4 기존 바로가기 보존 | 같은 이름의 다른 대상 `.lnk`가 있음 | `shortcut_exists`, 기존 파일 바이트 동일. 같은 대상이면 `unchanged`, `--replace`이면 교체 | 01 |
| K5 잘못된 인터프리터 | `baton`을 import할 수 없는 `--python` | 생성 0, 고정 오류 코드 | 01 |
| K6 출력 전용 | `--print-launcher` | K1과 같은 대상·인자를 출력하고 파일 생성 0 | 01 |
| K7 서버 PID 기록 | K2의 첫 실행 | `instance.json`의 `server_pid`에 대해 OS가 보고한 이미지·생성 시각이 `server_image`·`server_created`와 같음. `instance.json`에 `launcher_child_pid` 필드 없음. 실행기의 `Popen` PID는 `launcher.log`에만 있음. 두 PID가 같은지 다른지와 각 이미지 경로를 관측값으로 기록 | 02 |
| L1 중복 실행 | 살아 있는 서버에서 실행기 재실행 | 새 바인딩 0, stub 브라우저에 같은 포트·새 토큰 | 02 |
| L2 서버 강제 종료 | 서버 하위 프로세스를 `Popen.kill` | 다음 실행기가 수동 정리 없이 새 서버 1개를 띄우고 `instance.json` 교체 | 02 |
| L3 동시 시작 | 실행기 하위 프로세스 2개를 동시에 시작 | 바인딩된 서버 정확히 1개, `instance.json` 작성자 1명 | 02 |
| L4 느린 서버 | `server.lock`을 보유한 fake 서버가 `hello`를 상한보다 늦게 응답 | `lounge_unresponsive`, 새 바인딩 0, `instance.json` 바이트 동일 | 02 |
| L5 시작 중 | `server.lock` 보유, `state=starting`, 상한 안에 `ready` 전환 | 기존 서버에 연결, 새 바인딩 0 | 02 |
| L6 실행기 강제 종료 | `launch.lock`을 잡은 실행기를 `Popen.kill` | 다음 실행기가 상한 안에 진행, 서버 1개 | 02 |
| L7 서버 경쟁 | `--serve` 두 개를 직접 시작 | 진 쪽은 바인딩·쓰기 없이 `lounge_already_running` | 02 |
| L8 토큰 재사용 | 같은 입장 토큰 두 번, 만료 토큰, 모르는 nonce | 두 번째·만료·nonce 불일치는 세션 없음 | 02 |
| L9 CLI 정상 종료 | `ready` 서버와, 시험이 분리 시작한 가짜 `baton run` sentinel 프로세스. 그리고 서버 없음 | 앞의 것은 `lounge_stopped`, 15초 안에 `server.lock` 해제, `instance.json` 없음, sentinel 생존, 종료 호출 0. 뒤의 것은 `lounge_not_running`, 쓰기 0 | 02 |
| L10 화면 종료 | 정상 세션의 증명·Origin으로 `라운지 종료`, 그리고 증명 없는 같은 요청 | 앞의 것은 L9와 같은 결과. 뒤의 것은 401이고 서버 계속 동작 | 02, 04 |
| L11 재시작과 세션 범위 | 독립 세션 S1·S2를 교환한 뒤 `baton lounge restart` | 새 nonce의 서버 1개. S1·S2의 이전 증명 모두 `instance_changed`. sentinel 생존, 원장 바이트 동일 | 02, 04 |
| L12 응답 불능 복구 | `server.lock`을 쥐고 `hello`·종료 요청에 응답하지 않는 시험 시작 프로세스, 그 프로세스가 분리 시작한 sentinel, 무관한 sentinel. 알림 stub이 `IDYES` 반환 | 동의 뒤 재판정에서 스냅숏과 같음 확인, 스냅숏 nonce를 담은 종료 요청 1회, 검증한 핸들로 그 프로세스만 종료, sentinel 둘 생존, 새 서버 1개 `ready`, 결과 알림 0 | 02, 13 |
| L13 리디렉터와 서버 PID | 가짜 프로세스 표: 리디렉터 100(venv `Scripts` 이미지, 부모 실행기), 서버 200(기본 인터프리터 이미지, 부모 100), 프로젝트 Task 300(부모 200), 무관한 python 400. `instance.json`은 `server_pid=200`, 실행기 메모리의 `launcher_child_pid=100` | 핸들 열기와 종료 호출 목록이 정확히 `[200]` | 02 |
| L14 소유권 불일치 | 가짜 표에서 생성 시각 다름(PID 재사용), 이미지 다름, 프로세스 없음, 접근 거부, 조회 실패 각각 | `lounge_owner_unverified`, 종료 호출 0, `instance.json` 바이트 동일 | 02, 13 |
| L15 복구 미확인 | O07에서 첫 알림까지와 `IDNO` 뒤를 각각 기록 | 조회의 여섯 계수는 양쪽 모두 0, 서버 기록과 원장 보존. 취소 후 추가 알림 0 | 02, 13 |
| L16 종료 뒤 잠금 남음 | 가짜 종료는 성공했지만 `server.lock`이 계속 점유 | `lounge_recovery_failed`, 새 서버 0 | 02, 13 |
| L17 시작 지연 | `server.lock` 보유, `starting`, `started_at`이 30초 전 또는 150초 전 | 30초 전은 주입 상한 뒤 첫 알림 `lounge_starting`, 버튼 `MB_OK`. 150초 전은 첫 알림 `lounge_unresponsive`, 버튼 `MB_YESNO`. stub이 `IDNO`면 둘 다 새 서버 0, 종료 요청·종료 호출 0 | 02, 13 |
| L18 데이터 홈 사용 불가 | `BATON_HOME`이 기존 파일, 또는 `BATON_HOME/lounge/`를 만들 수 없음(주입) | `lounge_unavailable`(`home_unusable`), 서버 시작 0회, `BATON_HOME` 아래 쓰기 0(`startup-error.json`·`launcher-last.json`·`launcher.log` 없음), 코드별 종료 코드 | 02, 13 |
| L18b 서버 시작 뒤 실패 | 시작된 가짜 서버가 `ready` 전에 끝남. (a) `startup-error.json`에 고정 코드를 씀 (b) 파일 없이 끝남 | 둘 다 `lounge_unavailable`(`server_exited`), 서버 시작 1회, 같은 호출의 재시작 0. (a)의 파일 내용은 고정 코드 외 반사 없음 | 02, 13 |
| L19 기록 없음·손상 | `server.lock` 보유, `instance.json`이 (a) 없음 (b) 잘린 JSON (c) `server_created` 누락. 주입한 시작 대기 상한이 지남 | `lounge_owner_unverified`, 버튼 `MB_OK`. 종료 요청·핸들 열기·종료 호출 0, 기록 바이트 동일. `baton lounge stop`도 같은 코드이고 종료 0 | 02, 13 |
| L20 대화 상자 중 교체 | 응답 불능 진단(스냅숏 S) 뒤 stub이 대화 상자를 연 채로, 시험이 옛 프로세스를 끝내고 새 가짜 서버가 잠금과 새 nonce 기록을 얻음. 그 뒤 stub이 `IDYES` | 종료 요청 0, 핸들 열기·종료 호출 0. 새 서버가 건강하면 연결하고 결과 알림 0, 아니면 결과 알림 `lounge_recovery_skipped` 1개 | 02, 13 |
| L21 대화 상자 중 회복·종료 시작 | 응답 불능 진단(스냅숏 S) 뒤 stub이 대화 상자를 연 채로 (a) 가짜 서버가 같은 nonce로 `hello`에 응답하기 시작 (b) 같은 서버가 `stopping`을 쓰고 5초 뒤 잠금 해제 (c) (b)와 같지만 15초 안에 해제하지 않음. 그 뒤 `IDYES` | 셋 다 종료 요청·핸들 열기·종료 호출 0. (a) 같은 서버에 연결, 결과 알림 0. (b) 새 서버 1개 `ready`, 결과 알림 0. (c) 새 서버 0, 결과 알림 1개: 단계 `final`, 코드 `lounge_stopping`, 버튼 `MB_OK`, 본문은 Spec AC-13 결과 알림 표의 문구. 어느 경우에도 복구 제안 알림 추가 0 | 02, 13 |
| L22 핸들 동일성 | 가짜 프로세스 어댑터. (a) 정상 (b) 핸들로 읽은 생성 시각이 스냅숏과 다름(PID 재사용) (c) 핸들 검증 뒤 다시 읽은 기록이 스냅숏과 다름 | (a) `OpenProcess` 1회, `TerminateProcess`는 그 핸들 값으로 1회, PID로 다시 열기 0. (b)(c) `lounge_owner_unverified`, 종료 호출 0, 핸들 닫힘 | 02 |
| L23 종료 중 겹침 | 화면 `라운지 종료`로 `stopping`이 된 가짜 서버와 실행기. (a) 5초 뒤 잠금 해제 (b) 15초 안에 해제 안 됨(`stopping_since` 20초 전) (c) `stopping_since` 70초 전 | (a) 새 서버 1개, 복구 제안 0, 알림 0. (b) `lounge_stopping`, 버튼 `MB_OK`, 종료 요청 추가 0. (c) `lounge_unresponsive`, 버튼 `MB_YESNO` | 02, 13 |
| L24 종료 유예 초과 | 가짜 시계로 stop·restart 각각에 S05(정상에서 요청), S07(호출 전부터 stopping)을 주입한다. 각 이력을 콘솔과 창 없는 관리에서 반복한다. | 요청 횟수 1 / 0, 강제 종료·새 서버 0. 두 이력이 같은 `lounge_stop_timeout` 명령 본문과 다음 행동을 보이는지, 해당 열의 표시와 ID 개수가 맞는지 확인한다. | 02, 13 |
| L25 nonce 결속 종료 | 올바른 `launch_key`와 (a) 현재 nonce (b) 이전 nonce (c) nonce 없음으로 `POST /api/shutdown` | (a)만 `stopping`. (b)(c)는 403 `launcher_only`, 서버 계속 `ready` | 02, 04 |
| L26 CLI 복구 진단 | 콘솔과 창 없는 관리 각각에 (a) ready hello 무응답, (n) starting 150초 전과 stopping 70초 전을 독립 입력으로 준다. | (a) 한 이력과 (n) 두 이력은 각각 D06. 콘솔에서는 본문 다음 줄의 식별자 **각 1개**, 창 없는 관리에서는 확인 한 번과 식별자 **각 0개**를 검사한다. 세 이력 모두 조회의 여섯 계수와 서버 기록·원장 바이트를 대조한다. | 02, 13 |
| L26(d–m) 기타 진단 | (d) 정상, (e) 서버 없음, (f) starting에서 10초 뒤 ready, (g) 시작 대기 초과, (h) stopping에서 5초 뒤 잠금 해제, (i) 종료 대기 초과, (j) 기록 손상 지속, (k) 기록 대기 중 잠금 해제, (l) 실행기 잠금 사용 중, (m) 홈 사용 불가를 양쪽 채널에 주입한다. | (d)(f) D04, (e)(h)(k) D02, (g) D03, (i) D05, (j)(l)(m) D01. 각 결과 코드·조회 효과·표시 열과 ID 0/0을 대조한다. 양쪽에서 진단 뒤 실행기 잠금이 풀리고, 서버 기록·원장 바이트 보존, (m)은 홈 아래 쓰기 0. | 02, 13 |
| L26(b,c) 동의 뒤 | (b) (a)의 콘솔 식별자로 `recover --confirm`, (c) 이전 서버 식별자로 같은 명령, 새 대상은 시작 대기 중 | (b) L12와 같은 소유권 검증 뒤 C06, (c) C02에서 복구 생략. 두 채널 모두 새 식별자 출력 0. | 02, 13 |
| L27 복구 동의 뒤 다른 결과 | 응답 불능 진단 뒤 stub이 대화 상자를 연 채로 시험이 상태를 바꾸고 `IDYES`. (a) 옛 프로세스가 끝나 잠금이 비고 새 서버가 `ready`, hello nonce 일치, 브라우저 성공 (b) 잠금이 비고 새 가짜 서버가 `ready` 전에 끝남 (c) 잠금이 비고 새 서버가 주입 상한까지 `starting` (d) 다른 실행기가 `launch.lock`을 대기 상한보다 오래 보유 (e) 대상이 새 nonce의 `starting` 서버로 바뀜 (f) `BATON_HOME`을 쓸 수 없게 됨 (g) 4–6단계로 옛 서버를 끝내고 잠금이 빈 뒤 새 서버가 `ready`, hello nonce 일치 뒤 브라우저 stub이 실패 | 모두 결과 알림은 최대 1개, 단계 `final`, `MB_OK`. (a) 서버 시작 1, 결과 알림 0. (b) `lounge_unavailable`(`server_exited`), 서버 시작 1, 같은 호출의 재시작 0. (c) `lounge_starting`. (d) `lounge_launch_busy`, 종료 요청·종료 호출 0. (e) 판정 1회 뒤 `lounge_recovery_skipped`, 종료 요청·종료 호출 0. (f) `lounge_unavailable`(`home_unusable`), 서버 시작 0, 쓰기 0. (g) `lounge_browser_failed`, 추가 브라우저 열기 0. 어느 경우에도 `lounge_unresponsive` 결과 알림 0. 교체 서버 자체의 무응답은 L27(h)에서 확인한다. | 02, 13 |
| L27(h) 교체 서버의 ready 뒤 무응답 | C06. (a) 동의 뒤 잠금을 다시 얻었을 때 이미 비어 있음 (b) 옛 서버에 종료 요청 1회 뒤 잠금 해제. 두 이력 모두 교체 서버가 `ready`를 기록하고 `hello` 3회 모두 무응답. 아이콘 `IDYES`와 양쪽 채널의 `recover --confirm`으로 각각 실행한다. | 하나의 최종 코드 `lounge_recovery_failed`. 교체 서버 시작 1, hello 3, 토큰·브라우저 0, 교체 서버 종료 요청·핸들 열기·강제 종료 0, 추가 시작·재동의·재복구 0. 아이콘은 `final` / `MB_OK` 1개, 콘솔은 `command` 오류 1건, 창 없는 관리는 `command` / `MB_OK` 1개, ID 0/0. L16(C05)과 각각 같은 단계의 복구 실패 본문 전체를 대조한다. | 02, 13 |
| L28 정지·재시작 결과표 | 가짜 서버 상태별 `baton lounge stop`과 `restart`: 서버 없음, `ready`, `starting`(10초 뒤 `ready`), `starting`(주입 상한까지), `stopping` 20초 전, `stopping` 70초 전, `ready`인데 `hello` 무응답, `starting` 150초 전, 기록 손상, `launch.lock` 사용 중, 데이터 홈 사용 불가. 그리고 stop과 restart 사이에 다른 실행기가 서버를 연 경우 | stop 결과가 S01–S08에서 나온 결과와 같음. 종료 요청은 `ready`(지연 뒤 `ready` 포함)에서만 1회. 응답 불능 세 경우는 `lounge_unresponsive`이고 종료 요청·핸들 열기·종료 호출 0. 모든 행에서 강제 종료 0. restart는 stop 결과가 `lounge_stopped`·`lounge_not_running`일 때만 판정 1회를 하고 새 서버 최대 1개. 그 밖에는 같은 stop 코드와 새 서버 0. 사이에 서버가 열린 경우는 그 서버에 연결하고 새 서버 0 | 02, 13 |
| L28b 교체 서버 시작 지연 | 콘솔 및 창 없는 관리에서 restart. 정상 서버가 종료 요청 뒤 잠금을 놓고, 새 서버가 20초 뒤에도 starting | S04 → O05. 이전 서버 종료 요청 1, 교체 서버 시작 1, 입장 토큰·브라우저 시도 0. 중간 성공 표시 0. `lounge_starting` 명령 본문이 실제 이력에 맞는지 두 채널에서 대조한다. | 02, 13 |
| A1 쿠키만 읽기 | 유효 세션 쿠키, 증명 없음, 보호 GET | 401 `proof_required`, 상태 무변경 | 04 |
| A2 쿠키만 쓰기 | 유효 세션 쿠키, 정확한 Origin, 증명 없음, 보호 POST | 401, 상태 무변경 | 04 |
| A3 쿠키만 껍데기 | 유효 세션 쿠키로 `GET /` | 정적 껍데기. 본문·헤더에 증명·CSRF·프로젝트 정보 없음 | 04 |
| A4 증명만 | 유효 증명, 쿠키 없음 | 401 | 04 |
| A5 세션 불일치 | 세션 S1 증명과 S2 쿠키 | 401 | 04 |
| A6 만료 | 주입 시계로 마지막 사용 뒤 30분+1초, 발급 뒤 12시간+1초. 그리고 30분−1초 사용 | 앞의 둘은 401 `proof_expired`. 뒤의 것은 허가되고 유휴 기준 갱신 | 04 |
| A7 세션 끝내기 범위 | 독립 세션 S1·S2를 교환한 뒤 S1의 `이 탭 연결 끝내기` | S1 증명은 401 `session_ended`, 응답은 S1 쿠키만 만료. S2 증명은 계속 허가되고 서버 계속 `ready`. 공급자 상태 조회 어댑터 호출 0. 이어서 정상 종료 뒤 재시작하면 S2도 `instance_changed`(L11) | 04 |
| A8 이전 인스턴스 | 다른 nonce에 묶인 증명 | 401 `instance_changed` | 04 |
| A9 쓰기 Origin | `Origin` 없음, `http://127.0.0.1:<다른 포트>`, `http://localhost:<port>` | 403 `origin_rejected`, 상태 무변경 | 04 |
| A10 Fetch 메타데이터 | 유효 쿠키·증명과 `Sec-Fetch-Site: same-site` 또는 `cross-site`, 읽기와 쓰기 각각 | 403, 상태 무변경 | 04 |
| A11 심은 쿠키 | 그 세션 표지 이름의 쿠키 둘(모르는 값과 올바른 세션 ID)과 올바른 증명, 그리고 모르는 값 하나만 | 앞의 것은 허가. 뒤의 것은 401 | 04 |
| A12 입장 토큰 | 쓴 토큰, 61초 지난 토큰, 다른 인스턴스 토큰, 모르는 값, `Origin` 없음·다른 포트 | 세션·증명 0 | 02, 04 |
| A13 쿠키만으로 교환 | 유효 쿠키만 있고 입장 토큰 없이 `POST /api/session` | 세션·증명 0, 기존 세션의 만료 시각 불변 | 04 |
| A14 다시 열기 | 한 쿠키 저장소에서 S1 교환 → 같은 증명으로 새로고침 → 증명 없는 새 탭 → 모든 경로를 쿠키만으로 호출 → 실행기로 새 입장 토큰을 받아 S2 교환 → S1 증명으로 다시 요청 | 새로고침은 허가. 새 탭은 401 `proof_required`. 모든 응답 본문·헤더에 증명 형식 값 0개. S2 교환은 사용자 입력 없이 새 증명으로 허가. S2 교환 뒤에도 S1은 허가 | 04 |
| A15 특권 확인 | 확인 토큰 없음, 다른 세션 것, 내용 해시 다름, 재사용, 5분 지남 | 403 `confirmation_required`, fake 설치·실행 호출 0 | 04 |
| A16 실행기 전용 | 올바른 `launch_key`와 `Origin` 헤더, 틀린 `launch_key`, 세션 증명만 | 모두 403 `launcher_only`, 토큰 발급·종료 0 | 02, 04 |
| A17 사전 요청 | 다른 출처의 `OPTIONS` | CORS 허용 헤더 없음 | 04 |
| A18 세션 상한 | 세션 8개 교환 뒤 S1을 제외한 7개를 사용, 그다음 9번째 교환. 그리고 8개 이하에서 새 교환 | 9번째 교환 때 가장 오래 쓰지 않은 S1만 401 `session_ended`, 나머지 8개 허가. 8개 이하의 새 교환은 어떤 세션도 끝내지 않음 | 04 |
| A19 세션 상태표 | 한 세션 S1을 교환한 뒤 시험 클라이언트가 탭 닫기를 흉내(클라이언트 상태만 버리고 서버 요청 0) → 같은 S1 증명·쿠키를 다시 제시(탭 복원). 이어서 같은 증명으로 (a) 유휴 30분−1초 (b) 유휴 30분+1초 (c) 발급 12시간+1초 (d) S1 세션 끝내기 뒤 (e) 정상 종료·재시작 뒤 (f) S1을 끝낸 뒤 다른 세션 32개를 더 끝내 S1 기록이 밀려남 | 복원 제시는 허가되고 유휴 기준 갱신. (a) 허가 (b)(c) 401 `proof_expired` (d) 401 `session_ended` (e) 401 `instance_changed` (f) 401 `proof_required`. 어느 경우도 새 증명 발급·연장 0. 결과가 Spec AC-04 세션 상태표의 행과 같음 | 04 |
| A20 여러 세션의 쿠키 | 브라우저처럼 한 쿠키 저장소를 공유하는 클라이언트로 S1·S2 교환. 저장소에 이전 인스턴스의 `baton_lounge_sid_*` 쿠키 20개와 다른 포트가 넣은 같은 접두사 쿠키 | 쿠키 이름 둘이 다르고 S2 교환이 S1 쿠키 값을 바꾸지 않음. S1·S2 증명 모두 허가. S1 끝내기 응답은 S1 쿠키만 만료. 교환 응답은 서버가 모르는 표지의 쿠키를 최대 16개만 만료시키고 살아 있는 세션 쿠키는 만료시키지 않음. 다른 이름의 쿠키는 판정에 쓰이지 않음 | 04 |
| N1 표시 경로 선택 | `sys.stderr`가 `None`, 콘솔 아님, 콘솔 | `messagebox`, `messagebox`, `stderr` | 13 |
| N2 단계별 문구 | Spec AC-13 첫 알림 표의 7개, 결과 알림 표의 9개, 명령 결과 표의 11개 (코드, 단계) 조합. 합성 토큰·이메일·경로·예외 문자열을 원인에 주입 | 제목·본문이 그 표의 (코드, 단계) 문구와 문자 단위로 같음(원인 코드 자리 제외). 제목 40자·본문 300자 이하. 버튼 집합이 표와 같음. 다중 버튼 첫 알림은 본문 첫 문장이 버튼의 뜻. 주입 값 미포함 | 13 |
| N3 단계와 개수 | 각 첫 알림 코드. 그리고 `IDRETRY`·`IDYES`를 고른 뒤 결과가 `opened`인 경우와 실패 코드인 경우 | 첫 알림 1개는 단계 `first`. `opened`이면 결과 알림 0. 실패면 결과 알림 1개이며 단계 `final`, `MB_OK`, 결과 알림 표 문구. 결과 알림의 반환값(1, 0, 그 밖)과 무관하게 실행기는 끝나고 추가 판정·복구·브라우저 열기 0. 합계 2개 이하 | 13 |
| N4 중복 억제 | 같은 (코드, 단계)의 알림 뮤텍스가 이미 있음(stub). 그리고 같은 코드의 다른 단계 뮤텍스만 있음 | 앞의 것은 표시 0, 기록 1. 뒤의 것은 표시 1 | 13 |
| N5 잠금 밖 표시 | 알림 호출 시점의 `launch.lock` 보유 여부 | 보유하지 않음 | 13 |
| N6 복구 결과 | 응답 불능 첫 알림에서 stub이 `IDYES`. 가짜 판정·프로세스 어댑터로 C01–C06의 각 결과를 만듦. 같은 실패 코드에 이르는 L16(C05)과 L27(h)(C06)을 각각 실행 | 복구 순서 1회 실행. C행의 실제 결과 집합은 성공 1개·실패 8개이며 L27(h)는 `lounge_recovery_failed`다. `opened`이면 브라우저 열림, 결과 알림 0. 나머지는 그 코드의 결과 알림 1개(단계 `final`, `MB_OK`, 결과 알림 표 문구). 복구 결과로 `lounge_unresponsive`가 나오는 경로 0 | 02, 13 |
| N7 표시 실패 | stub이 0을 반환하거나 예외. (a) `BATON_HOME/lounge/` 쓰기 가능 (b) 데이터 홈 사용 불가 | (a) `launcher-last.json`에 코드·시각. (b) 파일 쓰기 0. 둘 다 코드별 고정 종료 코드 | 13 |
| N8 시작 실패 전달 | `startup-error.json`에 고정 코드 | `lounge_unavailable` 알림. 파일의 다른 내용은 반사하지 않음 | 13 |
| N9 시험용 기록 경로 | `BATON_LOUNGE_NOTIFY=file:<절대 경로>`, 상대 경로, 다른 형식 | 앞의 것은 JSON 한 줄(코드, 단계, 선택 경로, 제목, 본문, 버튼 플래그, 돌려준 값, `stderr_none`)이고 돌려준 값은 그 버튼 집합의 닫기 값. 나머지는 무시하고 기본 선택 | 13 |
| N10 버튼과 반환값 | Spec AC-13 세 표의 모든 (코드, 단계). 다중 버튼 첫 알림에는 stub 반환값 `IDOK`(1)·`IDCANCEL`(2)·`IDRETRY`(4)·`IDYES`(6)·`IDNO`(7)·0·3을 각각 | 첫 알림의 버튼 플래그가 표와 같음(`MB_OK`, `MB_RETRYCANCEL`, `MB_YESNO`와 `MB_DEFBUTTON2`). 결과 알림과 명령 결과는 모두 `MB_OK`이고 반환값(1, 0, 그 밖)과 무관하게 끝. 첫 알림은 표의 반환값만 해당 선택을 실행하고 0은 표시 실패(N7), 나머지는 닫기이며 상태·파일 무변경. 정상 서버에서 `lounge_browser_failed`의 `IDRETRY`는 판정 1회로 새 입장 토큰 1개, 브라우저 stub 1회 | 13 |
| N12 다시 시도 결과 | `lounge_launch_busy`와 `lounge_browser_failed` 첫 알림에서 stub이 `IDRETRY`. 가짜 판정이 O01–O09의 각 결과를 냄 | 판정 1회가 정확히 한 번 더 실행. `opened`이면 결과 알림 0. 나머지는 그 코드의 결과 알림 1개(단계 `final`, `MB_OK`). `lounge_unresponsive` 결과 알림은 `MB_YESNO`가 아니고 복구·진단 스냅숏 사용 0이며 본문이 "아이콘을 다시 누르면 복구를 고를 수 있습니다"를 포함. `lounge_browser_failed` 결과 알림 뒤 추가 브라우저 열기 0 | 02, 13 |
| N13 표시 사전과 다음 행동 | O01–O09·S01–S08·D01–D06·C01–C06의 상태를 어댑터로 만들어 실제 (호출, 결과, 단계)를 수집한다. O09의 첫 시도와 재시도 실패, 콘솔 무인자·창 없는 restart의 브라우저 실패를 포함한다. | 해당 행과 문구 사전에 기대값이 있는지 양방향 대조(첫 7, 결과 9, 명령 11). O09의 결과·명령 본문에서 **기본 브라우저 설정 확인**은 허용된 수동 행동이다. 다음 행동 전체를 AC-13 수동 행동 목록과 대조한다. 설정 열기·클립보드 버튼은 0개다. | 13 |
| N13b 첫 브라우저 실패까지의 효과 | 서버 없음과 이미 ready인 서버 각각에서 실제 입장 절차를 fake 서버·브라우저로 진행하고 첫 브라우저 호출이 실패하게 한다. 알림 stub은 취소를 반환한다. | O09. 서버 시작 1 / 0, 두 경우 모두 토큰 1 → 브라우저 시도 1 → 첫 알림 순서다. 취소 후 추가 시도 0. O07·D06의 조회 계수는 해당 진단 구간에서만 검사한다. | 02, 13 |
| N14 명령 결과 표시 대상 | 하위 명령 없는 `baton lounge`는 **콘솔에서만** 포함한다. stop·restart·recover·recover --confirm은 콘솔과 창 없는 관리 각각에서 행렬상 도달하는 모든 결과를 주입한다. | O·S·D·C 해당 열의 성공 출력, 무표시 또는 명령 결과 1개, 문구·버튼·ID 횟수 대조. restart의 중간 성공 표시 0. O02·S01·D01·C01의 잠금 대기 초과에서 콘솔은 오류, 창 없는 관리 명령은 확인이다. 하위 명령 없는 창 없는 실행의 첫 알림은 I1에서 검사한다. | 02, 13 |
| N11 노출 금지 | 모든 코드의 제목·본문·`launcher.log`·`launcher-last.json`. 실행기·알림 모듈 소스 | 입장 토큰·`launch=`·증명·주입한 사용자 경로 0개. 클립보드 API(`OpenClipboard`, `SetClipboardData`)와 탐색기·파일 열기 호출 0 | 13 |
| I0 바로가기 환경 상속 | 같은 venv `pythonw.exe`와 고정 `-c` 스크립트를 가리키는 확인용 `.lnk`를 `os.startfile`로 열기. 스크립트는 환경 변수가 가리키는 임시 파일에만 씀 | 상한 안에 확인 파일 생성. 없으면 `lnk_env_not_inherited`로 실패하고 I1–I4를 실행하지 않음 | 13 |
| I1 실제 바로가기 사용 중 | K1의 COM 증거(전용 venv `pythonw.exe` 절대 경로, 인자 `-m baton lounge`)를 사용한다. I0 통과 뒤 K1과 절대 경로·SHA-256이 같은지 확인하고 `launch.lock`을 잡은 채 그 `.lnk` 자체를 `os.startfile`로 연다. I1의 COM 호출은 0회다. | O02 아이콘 열. `lounge_launch_busy`, `first`, `messagebox`, `MB_RETRYCANCEL`(다시 시도·취소), `stderr_none=true`. 취소 뒤 추가 판정·서버 시작 0. N14의 같은 코드 명령 결과와 구별된다. | 01, 13 |
| I2 실제 바로가기: 시작 지연 | `server.lock`을 쥔 `starting` 가짜 서버(`started_at` 현재) | 초기 상한 20초 뒤 기록 `lounge_starting`, 서버 시작 0 | 02, 13 |
| I3 실제 바로가기: 사용할 수 없음 | `BATON_HOME`을 기존 파일로 지정 | 기록 `lounge_unavailable`(`home_unusable`), 서버 시작 0, `BATON_HOME` 아래 쓰기 0 | 13 |
| I4 실제 바로가기: 정상 | 장애 없음 | 서버 1개 `ready`, 브라우저 stub에 `?launch=` 주소, 알림 기록 0. 뒤에 `baton lounge stop` | 01, 02 |
| P1 빈 목록 | 새 임시 `BATON_HOME` | `[]`, 모델·설치 subprocess 0회 | 03, 04 |
| P2 한글·공백 | `임시/작업 폴더/내 프로젝트` worktree | 등록·조회·표시 왕복이 같음 | 03 |
| P3 같은 이름 | 서로 다른 부모 아래 `app` 두 개 | ID 두 개, 두 경로 모두 표시 | 03 |
| P4 같은 경로 중복 | 대소문자 변형·끝 `\`·하위 폴더·junction 별칭 | 같은 ID, 행 하나 | 03 |
| P5 worktree 두 개 | `git worktree add`로 만든 같은 저장소의 두 worktree | 서로 다른 ID | 03 |
| P6 설정 복원 | 기본 폴더 변경 뒤 서버 재생성 | 기본 폴더·마지막 선택 복원, 기존 경로 불변 | 03 |
| P7 이동·삭제 | 등록 뒤 폴더 이름 변경 | `reconnect_required`, 행 보존. 확인한 새 경로로만 재연결하고 ID 유지 | 03 |
| P8 거절 | 비 Git 폴더, 파일, 존재하지 않는 경로, NUL 포함 | 고정 오류 코드, 레지스트리 무변경 | 03 |
| P9 경로 재사용 | A를 X에 등록하고 설정 저장 → A를 Y로 이동 → 다른 저장소 B를 X에 생성 → X 등록 → A를 Y로 재연결 | B는 새 ID. A는 원래 ID와 설정을 유지하며 재연결 전 `reconnect_required`. A와 B의 설정 행이 섞이지 않음 | 03 |
| P10 식별 불가 | 주입한 stat가 `st_ino=0`을 반환 | `identity_unknown`, 기존 행과 겹치면 자동 병합 0 | 03 |
| P11 재복제 뒤 이력 | A를 X에 등록하고 원장에 요청 행 저장 → X 삭제 → 같은 저장소를 X에 다시 복제 → X 등록 | 새 ID. A는 `reconnect_required`로 남고 A의 이력은 A의 ID로 읽기 전용 조회. A 대상 실행·설치·설정 저장은 `project_not_active`. 두 행의 이력이 섞이거나 합쳐지지 않음 | 03 |
| P12 원본 없음 | P11의 A 요청에서 fake `baton status`가 저장소 없음 | 원장의 고정 필드와 마지막 관측 상태, `원본 Task 저장소 없음` 표시. 다시 보내기 0 | 03 |
| S1 Host | `Host: localhost:<port>`, 다른 포트 | 421, 상태 무변경 | 04 |
| S2 세션 없음 | 쿠키·증명 없는 API GET/POST | 401, `GET /`에 증명·CSRF 값 없음 | 04 |
| S3 외부 출처 | 정상 쿠키·증명과 `Origin: http://example.invalid`, 또는 다른 세션의 증명 | 403 또는 401, 레지스트리 무변경 | 04 |
| S4 금고 분리 | `/api/credentials`, `/api/gms/state` | 404. 새 하위 프로세스에서 `baton.lounge_server`를 import해도 `baton.credential_vault`가 `sys.modules`에 없음 | 04 |
| S5 헤더·크기 | 정상 응답, 상한을 넘는 본문 | 기존 보안 헤더 집합, 400/413, 값 반사 없음 | 04 |

시험 조건은 다음과 같다.

- `port=0`, 임시 디렉터리, 주입한 시계와 대기 상한을 쓴다. 브라우저는 stub `webbrowser.open` 또는 `BATON_LOUNGE_BROWSER=none`이다.
- 허용하는 subprocess는 로컬 임시 저장소의 Git, 임시 venv 생성, K1–K5·I0의 `powershell.exe` COM 생성·재조회, 시험이 시작한 라운지 실행기·서버·가짜 서버·sentinel이다. 그 밖의 호출은 실패하도록 감싼다.
- `os.startfile`은 I0–I4에서 임시 사용자 폴더의 `.lnk`에만 쓴다. I0이 실패하면 I1–I4를 열지 않는다.
- 프로세스 조회·종료는 L13–L16, L19–L22, L26–L28에서 가짜 프로세스 표 어댑터로만 한다. L12는 시험이 시작한 프로세스만, 그 프로세스에서 연 핸들로만 실제로 종료할 수 있다.
- 알림 stub은 대화 상자를 연 동안 시험 콜백을 실행할 수 있다(L20, L21, L27). 반환값은 시험이 지정한다.
- A14·A19·A20의 시험 클라이언트는 브라우저처럼 한 호스트의 쿠키 저장소 하나를 모든 "탭"이 공유하고, 탭마다 증명을 따로 둔다. 탭 닫기는 그 탭의 증명만 버리고 서버에 요청하지 않는다. 실제 브라우저의 탭 복원 동작은 단위 4의 O4 관측이다.
- 실제 브라우저 공격 재현은 하지 않는다. A 사례는 합성 요청으로 판정 함수와 로컬 HTTP 서버를 확인한다.
- 네트워크·모델·설치 호출은 0이다. 사용자 실제 바탕 화면, 시작 메뉴, `%LOCALAPPDATA%\baton`에는 쓰지 않는다.
- 모든 하위 프로세스는 시험 정리 단계에서 종료를 확인한다.

**검증 명령**은 `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=src`에서 실행한다.

- V1: `.venv/Scripts/python.exe -X utf8 -m unittest tests.test_lounge_launcher tests.test_lounge_notify tests.test_lounge_session tests.test_lounge_projects tests.test_lounge_server`
- V2: V1에 `tests.test_credential_server tests.test_credential_regressions tests.test_managed_harness tests.test_setup_docs tests.test_sdd`를 더한다. 그리고 `python -X utf8 scripts/check_sdd.py --base <Task 시작 base>`를 실행한다.
- V3(G4): `python -X utf8 scripts/verify_environment.py` 공식 순차 1회
- 기대값: 실행 수 양수, 실패·오류·skip·expected failure 0, 실제 모델 호출 0

**설계 검토·독립 검증 조건**은 다음과 같다.

- 코디네이터는 G0에서 D2·D3(실행기·세션)를 K2·K7·L1–L28b·A1–A20·S1–S5와 대조한다. D4(식별)는 P3–P5·P9–P12와, D9(아이콘)는 K1–K6과, D11(알림)은 Spec AC-13의 행렬와 첫 알림·결과 알림·명령 결과 표를 N1–N14·I0–I4·M1과 대조한다.
- **별도 관측 M1(오프라인 suite 밖).** I1 조건에서 `BATON_LOUNGE_NOTIFY` 없이 임시 폴더의 `.lnk`를 연다. 실제 대화 상자가 보이고, 제목·본문이 `lounge_launch_busy` 첫 알림 고정 문구와 같고, 버튼이 다시 시도·취소인지 기록한다. 취소를 고르면 실행기 프로세스가 끝나는지 기록한다. 잠금을 계속 쥔 채 다시 시도를 고르면 같은 호출에서 판정이 한 번 더 일어나 확인 버튼 하나의 결과 알림(결과 알림 문구)이 보이고, 확인 뒤 실행기가 끝나는지도 기록한다. 수단은 O4 결정(격리된 Windows 사용자 테스트 폴더의 실제 바로가기)을 따른다. 사용자 실제 바탕 화면에는 설치하지 않는다.
- 독립 검토자는 고정 후보 SHA에서 같은 사례를 다시 실행하고 검토 초점 ①⑤⑥⑦을 확인한다. 검토자 요건은 위 게이트 절과 같다.
- 단위 1의 착수 조건은 G0 통과다. 단위 1 작성 워커의 입력은 이 절의 경로·사례·V1/V2 명령으로 제한한다.

## 단위 2 · 라운지 AI와 프로젝트 설정

G2 사용자 결정(Spec REQ-02, ADR O2·O3)으로 Codex와 Claude를 둘 다 지원한다. 후보 `f172ed3a`의 독립 검토 FAIL 정정은 [정정 Task](../tasks/task-lounge-web-unit2-fix-001.md)와 ADR A11에 있다. 기준은 G1 대상 후보 `d33f9b3b15f2fb56cb02c3a36d0da585bc3a2045`이고 [단위 2 Task](../tasks/task-lounge-web-unit2-001.md)가 추적한다. 새 경로는 `src/baton/lounge_setup.py`, `tests/test_lounge_setup.py`이고 `lounge_server.py`의 경로, `lounge_projects.py`의 라운지 설정 두 메서드, 정적 자료를 고친다. 상태 조회 어댑터와 설치 실행기는 주입한 fake로 시험하고, 신뢰 설치기 자체는 임시 저장소 하나에만 별도 프로세스로 실행한다. 사례는 다음과 같다.

- 두 호스트의 해석표 전 행과 모순·빈 출력, 설치 안 됨·시간 초과·실패, 혼합 상태, 한 호스트만 재확인, 로그인 뒤 재확인
- 응답·DB·라운지 기록에 이메일·조직·키가 없고 라운지 계정 경로가 없음, 세션 끝내기 뒤 같은 관측
- SETUP 5절 정본: 지침이 가리키는 하위 문서, `.baton/project.md`의 목록·표·굵은 키, 블록 문서, 펜스 예시 무시, 여럿·자유 서술·파일 없음의 구별, 라운지 지정 한 곳, 지침 파일 읽기 전용. 인식 못한 값 보존, 바꾼 값 범위만 바뀜(CRLF 포함), 라우팅 `[active]`만 바뀜과 프로젝트 참조 출처 표시
- 외부 편집 409와 차이, 같은 revision 동시 저장, 교체 실패 뒤 원본 보존, 다음 신규 Task 미리보기
- A 설정을 바꾼 뒤 B의 파일과 A의 기존 Task 기록이 바이트 단위로 같음, 비활성 프로젝트 거절
- 두 호스트 미리보기의 두 대상, 호스트별 승인, 부분 실패와 실패 호스트만 재시도, 다시 읽은 상태
- 같은 승인의 재전송·처리 중 재전송·미리보기 뒤 대상 변경·다른 호스트·다른 프로젝트·다른 세션의 승인, 사용자 수정본 보존
- AI 설정 요청 보내기 직전 확인(FIX-002): 두 호스트의 과금 변수와 비밀 이름이 하위 프로세스·확인 명령에 없음(기록 fake와 실제 실행기 위의 stub 실행 파일), 공유 과금 규칙·실시간 인증·제어 옵션·버전 거절, 승인 뒤 설정·실행 파일·버전·로그인 변경 거절, 거절 시 전달·파일 변화 0, Codex 실행 전 거절, 상태와 실행의 같은 실행 파일
- FIX-003에서는 지침에 링크된 BOM Task 원바이트와 일반 하위 정본, 줄바꿈 문장과 단일 값, 잘못된 인증 자료형의 전달 0, 배포 JS의 관리자 정책 표시, 실제 전달 인자의 구조화된 요청문과 파일 revision 충돌을 합성 fixture로 확인한다. Codex 읽기 격리 평가는 별도이며 입증 전 토큰 발급과 프로세스 시작을 차단한다.
- [FIX-004 재계획](../tasks/task-lounge-web-unit2-fix-004.md)에서는 정책 키를 찾기 전에 Markdown 문맥을 나눈다. 일반 목록의 예시와 실제 설정이 섞인 문서를 일반 저장·승인된 AI로 각각 검사한다. 참조의 역할만 바뀐 경우 배포 화면에 충돌 내용이 보이고 재조회 후 생성되는지 확인한다.
- Task 문서 보호(FIX-002): `tasks` 폴더·`kind = "task"`·재개 카드 문서의 발견·지정·저장된 지정·미리보기·저장·AI 쓰기·최종 적용 거절, 지침이 가리키는 일반 하위 문서의 정상 저장, 문장·예시 줄 불변과 바이트 비교
- AI 설정 요청: 배포 서버의 `AiDelivery`가 두 호스트 CLI에 보내는 인자·빈 임시 폴더·과금 환경 변수 제거(프로세스 경계만 fake), 제안 검사 뒤 승인한 문서·revision에만 적용, 끝난 뒤 다시 읽기, CLI 없음·시간 초과·실패·잘못된 제안·작업 중 외부 편집, 처리 중 재전송 409와 재생, 실패 뒤 새 승인으로 재시도, 정본 없음·읽기 전용 거절, 토큰 소모와 기록 사이 중복 제출
- 배포 화면(`lounge.js`)의 두 호스트 표시와 한 호스트 재확인, 호스트별 승인 버튼과 중복 클릭, 실패 호스트만 다시 미리보기, AI 요청 대상·권한 표시와 작업 추적 뒤 다시 읽기, 정본 여럿·자유 서술·없음의 안내와 지정, 409 차이 표시, 세션 끝내기 뒤 새 패널 값 제거

정책 표시는 SETUP.md 5절이 정한 프로젝트 정본을 읽는다. 쓰기는 읽은 SHA-256에 결속한다. 모델 표시는 `routing.show`, 미리보기는 `routing.resolve`를 쓴다. 대상 AC는 AC-05~07이다. 작업 단위 검증은 라운지 여섯 모듈과 `tests.test_routing`·`tests.test_flow_skill`·`tests.test_setup_docs`·`tests.test_sdd`의 V2, Task base `d33f9b3b` 기준 `check_sdd.py`다. 공식 Windows V3·독립 검토·Git 저장은 코디네이터가 맡는다.

## 단위 3 · 요청 실행과 결과 되찾기

새 경로는 `src/baton/lounge_requests.py`, `tests/test_lounge_requests.py`와 조회 예시 템플릿 1개다. 실행·복구는 ADR D7·D8의 CLI 진입점만 쓴다. G3 2회차 설계(ADR A15)에 따라 원장은 데이터 일치·현재 시도 관측·라운지 실행 소유를 나누고, 실행은 단일 사용 세대의 실행 대리자가 `baton run --task`를 시작한다(D7 정밀화, 사용자 확인 대상). 선택한 AI 조합을 유지하며 Orca 조합은 O8 입력 검증 전 차단한다. 승인 조건과 사례별 기대 원장 단계, create·대리자 생성·claim·복구 호출 수, managed 행 수는 [G3 설계 Task](../tasks/task-lounge-web-g3-design-001.md)가 정본이다. 아래 목록은 그 요약이다. 시험은 fake `baton` 진입점 기록기와 `MockProvider`로 다음 사례를 검증한다.

- 템플릿 변경과 경로 이탈
- 이중 클릭·응답 유실에서 같은 ID 반환
- 사용자 입력 대기, 부분 실패
- 요청 직후 서버 종료
- `submitting` 상태에서 재시작(다시 보내지 않음)
- `uncertain_dispatch_requires_review`·`worker_still_alive`를 `확인 필요`로 표시하고, 사용자 확인 전 `resume --recover-running` 호출 0회
- 복구 argv: `--recover-running`은 `resume`에만 붙는다. `retry` argv에는 이 플래그가 없다(fake 기록기로 argv 대조)
- 라운지 정상 종료 시점의 `submitting` 행: 재시작 뒤 결정적 `task_id`로 대조하고 `create`·`run` 재호출 0회
- 라운지 복구 뒤 실행 중인 `baton run` fake 프로세스가 살아 있고 상태를 다시 관찰
- A 실행 중 B로 전환
- 시작 불명 세대의 취소와 새 세대, 취소된 지연 대리자의 claim 0, 진행 중 세대의 재시작 409(시간으로 허가하지 않음)
- 같은 ID 다른 본문·같은 본문의 외부 등록, 외부 설정 변경, 다른 프로젝트의 같은 요청 ID, 늦은 `create` 커밋(행 1개)
- 외부 터미널·`baton worker`의 claim과 managed 내부 재시도의 구분
- breakaway를 확인할 수 없는 서버에서 등록·실행 전 차단, 서버 job 종료 뒤 대리자 생존
- 선행 계약 없는 `resume`·`retry`의 안내 전용, Orca 역할별 `ingest`·`reconcile` 입력의 읽기 전용 대조와 과거·불일치 영수증 호출 0
- AC-10 모델 없는 조회, 승인한 읽기 전용 AI 조회의 근거 대조, 구독·격리 불확실 시 호출 0
- 라운지 서버·대리자의 managed DB·모듈 직접 접근 0

대상 AC는 AC-08~10이다.

## 단위 4 · Windows 통합

임시 `BATON_HOME`, 임시 사용자 폴더, 프로젝트 두 개에서 Spec AC-11 동선을 검증한다. 시작은 K1 방식으로 만든 바로가기 대상이다. 탭을 닫은 뒤 바로가기의 자동 재입장, 복원한 탭의 유효 세션 지속, 쿠키만 있는 요청의 거절, 세션 끝내기의 범위, 실행 중 정상 종료와 재열기를 포함한다(Spec AC-11 4·5단계). 실제 루프백 서버, 쿠키를 다루는 HTTP 클라이언트, fake 설치기·구독 어댑터를 쓴다. 구독 CLI 부재 경로와 기존 금고·CLI 도움말·Task 경로 회귀를 포함한다(AC-12). 실제 브라우저 확인은 O4 결정에 따라 별도 증거로 둔다.

## 검토 초점과 시험의 대응

| 초점 | 단위 | 시험 |
| --- | --- | --- |
| ① 같은 이름의 프로젝트·worktree 혼동 | 1·3 | P3, P4, P5, P9, P10, 단위 3의 A/B 전환 |
| ② 구독 연결 만료·지원 미확인 | 2 | 단위 2 로그인 만료·`unknown` 사례 |
| ③ 미리보기 뒤 대상·권한·파일 변경 | 2·3 | 외부 편집 409, 템플릿 해시 변경·경로 이탈 |
| ④ 탭 종료·재전송·재시작 시 이중 실행 | 1·3·4 | L2–L7, 응답 유실, `submitting` 재시작, AC-11 동선 |
| ⑤ 로컬 페이지 승인 범위, 결과·로그의 민감정보, 세션 유효성과 탭 상태 | 1–4 | S1–S5, L8, L25, A1–A20, N2, N11, ADR D10 반사 금지 |
| ⑥ 종료·재시작·복구의 소유권과 무관한 프로세스 보존 | 1·3·4 | K7, L9–L28, 단위 3 복구 argv·`submitting`·복구 뒤 관찰, AC-11 5단계 |
| ⑦ 창 없는 실행의 실패 표시 | 1 | Spec AC-13 행렬와 첫 알림·결과 알림·명령 결과 표, N1–N14, I0–I4, M1, L17, L19–L21, L23, L27 |

## 후속

다음은 후속이다: 상시 모니터링, AI 요약, 다중 프로젝트 대시보드, 트레이, 배포 브랜치 전략, `gui-scripts` 실행 파일, 비 Windows 실행기.

기존 정산 보고함·인계·완료 알림 후보는 원 Task의 계약과 이력을 유지한다. 해당 후보는 Task 기록의 `3b9ed264`, `791d3c90`, `41260564`다. 실제 연결 지점이 확인된 뒤 단위 3의 결과 열기에 연결한다.
