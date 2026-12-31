# TASK-LOUNGE-WEB-UNIT1-FIX-004 · 단위 1 독립 검토 지적 5건

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT1-FIX-004"
status = "in_progress"
owner = "라운지 코디네이터 / 작성 Codex 1명 / 별도 검토 Codex"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
parent = "docs/tasks/task-lounge-web-unit1-fix-003.md"
base = "875eecd06e69a14d22adf46b03d6e1f6177e1289"
scope = ["src/baton/lounge_launcher.py", "src/baton/lounge_server.py", "src/baton/lounge_projects.py", "tests/test_lounge_launcher.py", "tests/test_lounge_server.py", "tests/test_lounge_projects.py", "docs/tasks/task-lounge-web-unit1-fix-003.md", "docs/tasks/task-lounge-web-unit1-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json", "docs/tasks/task-lounge-web-unit1-fix-004.md"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
implementation_acs = ["LOUNGE-WEB-001-AC-01", "LOUNGE-WEB-001-AC-02", "LOUNGE-WEB-001-AC-03", "LOUNGE-WEB-001-AC-04", "LOUNGE-WEB-001-AC-13"]
```

## Route

L3 Route A. [FIX-003](task-lounge-web-unit1-fix-003.md) 후보 `875eecd0`의 독립 Codex 검토 `msg_eefe9cc10b1d`는 FAIL이다. [단위 1](task-lounge-web-unit1-001.md)의 다섯 AC와 Spec 개정 8을 유지한다. 작성 배정은 `task_1b6f2a4f1ab3`이다.

### 재계획 판단

AC-02의 구형 잠금 프로토콜과 시험 디렉터리 수명을 먼저 재현한다. 후보 고정·별도 Codex 검토·후보별 Windows V3와 M1은 코디네이터가 맡는다.

### 구형 byte 0 경합

Windows에서 로컬 Git 객체 `e813973a`의 실제 `server_lock_free`, `ByteLock`, `serve`를 로드해 별도 임시 홈과 소유한 스레드로 비교했다. 구형 probe를 byte 0 획득 직후 멈춘 경우, 구형 서버가 ready인 경우, 서버가 잠금을 잡고 최초 starting 게시 전에 멈춘 경우 모두 새 서버의 첫 byte 0 획득은 거절됐다. 각각 그 시점에서 기존 주체를 재개하고 종료를 기다린 뒤 관측하면 세 경우 모두 `instance.json`이 없고 byte 0은 비어 있다. 기준 후보의 (종료 코드, 바인딩 횟수, 게시 횟수)는 세 경우 모두 (21, 0, 0)이다. probe는 True를 반환했고 실제 구형 서버 두 개는 각각 0으로 끝났다. ready 소유자에게는 전부터 레코드가 있지만 최초 게시 전 서버에는 없다. 과거 DB나 파일 존재 여부도 동일 홈의 이전 정상 종료에서 남을 수 있다.

구형 probe는 `rb`, 서버는 `a+b`로 잠금 파일을 연다. 이 차이는 핸들이 살아 있는 동안의 OS 수준 증거다. 거절 뒤 레코드를 읽거나 시간을 재는 것만으로는 잠금 소유 이력을 복원할 수 없다.

정상 첫 실행도 별도로 검사했다. 빈 임시 홈에서 실제 `e813973a`의 `Lounge.admission()`이 현행 서버를 시작하고, 그 실행기의 실제 `server_lock_free`가 byte 0을 쥔 상태에서 서버가 첫 획득을 시도하도록 이벤트 순서를 고정했다. 실행기 결과는 `lounge_unavailable / server_exited`, 자식 종료 21, 바인딩·게시·브라우저 열기 각 0회였다. 이 혼합 버전 검사는 로컬 Git 객체를 메모리에서 읽은 별도 재현이다.

같은 실제 구형 코드로 Windows `CreateFileW`의 읽기 전용 공유(FILE_SHARE_READ)를 대조했다. 구형 probe 실행 중에는 성공하고, 최초 게시 전과 ready 소유자에게는 모두 공유 위반 32가 발생했다. 판별 핸들을 먼저 열고 첫 byte 0 획득까지 유지하면 해당 구간에서 구형 서버가 끼어들 수 없다. 그러나 이 구간에 반대 방향에서 실제 구형 서버가 시작하면 구형 서버는 파일 열기 단계에서 종료 10과 `startup-error.json`을 남긴다. 기존 경합 종료 21과 달라진다. 핸들을 먼저 놓으면 판별과 획득 사이에 새 소유자가 들어올 수 있다. 한쪽 동작을 바꾸는 결정은 코디네이터에게 요청한다.

## 수정 및 검사

아래 판정과 검사 수치는 FIX-004 작성 시점의 기록이다. 이후 `d2eb00ce` 위의 [별도 사용자 결정](task-lounge-web-unit1-version-001.md)에서 지원 범위와 최종 후보의 검토 항목을 정했다. 이 결정으로 원래 다섯 지적의 FAIL이나 작성 V2를 재판정하지 않는다.

**미해결 1건.** 결정 요청 `msg_69d033463057`에 대해 코디네이터는 `msg_fe18d769b6c9`에서 사용자 결정까지 승인된 종료 21 동작을 유지하도록 했다. 구형 probe가 진짜 첫 실행과 겹치면 그 실행도 21로 종료한다. 새 버전끼리의 대조 `StartupRaceTests.test_r2_1_probe_overlapping_the_server_lock_attempt_keeps_the_only_server`, `test_r2_1_control_probe_released_before_the_server_attempt`, `test_losing_contender_cannot_bind_when_owner_stops_during_probe_window`는 통과했다. 이 결과는 구형 probe 사례를 해소하지 않는다.

| 지적 | 수정 전 | 수정 후와 증거 |
| --- | --- | --- |
| AC-02 시험 소유권 | 실제 20초 join이 끝난 뒤 unittest가 살아 있는 스레드의 임시 경로를 제거했다. | 케이스와 각 serve 호출이 디렉터리를 함께 소유한다. 시작 실패, serve 예외, 정상 종료, 정리 제한 시간 경과 후 늦게 도착한 ready를 검사했다. `ServerFixtureTests.test_cleanup_is_armed_before_delayed_server_readiness`는 unittest 정리가 돌아온 후 독립 이벤트를 열고 소유 스레드의 마지막 경로 접근과 정리를 확인한다. `test_fixture_releases_directory_on_start_failure_and_normal_exit`는 세 종료 경로를 대조한다. 소유권·현행 경합 검사 18/18 통과 후 실제 `LauncherProcessTests` 8개, `RelativeHomeProcessTests` 1개, `ShortcutTests` 11개, `LoungeServerTests` L10·L11의 22/22가 통과했다. |
| AC-03 이력 | A 제출 후 B를 Y에 확인 연결하고 Y의 B를 A로 바꾸자 A의 이력이 observed로 표시됐다. | 제출 경로 외 후보는 프로젝트의 확인된 세 물리 ID가 제출 때의 세 ID와 일치해야 한다. 실제 경로를 다시 확인한 뒤 판독한다. `LoungeServerTests.test_history_requires_verified_identity_at_the_reconnected_location`에서 확인 전에는 저장값·원래 ID를 유지하고 판독 0회, 확인 후에는 Y를 한 번 판독한다. `test_historical_request_resolves_only_after_verified_move_and_reconnect`도 통과했다. |
| AC-03 이관 | 이전 스키마에서 원본을 옮긴 뒤 처음 등록하니 한 후보·두 후보 모두 새 활성 행을 만들었다. | `ProjectRegistryTests.test_registration_of_moved_previous_schema_project_requires_confirmation`은 FIX-002의 네 테이블과 기존 설정·요청을 만든 후 원본을 옮기고 새 Registry를 연다. 루트 ID가 일치하며 알려진 Git 디렉터리 ID에 모순이 없는 행은 후보로 제시하고, 근거가 불완전하면 명시적 확인을 요구한다. 복수 후보 자동 선택·신규 행 생성 0, 다른 물리 저장소에는 새 ID를 부여한다. 이관 전 요청의 부족한 제출 근거는 유지한다. |
| AC-03 register 단독 장애 | 동일 경로의 ID 판독이 회복되자 다음 register가 즉시 existing을 반환했다. | 판독 실패를 관측한 등록 트랜잭션이 해당 활성 행의 identity_unknown을 저장한다. `ProjectRegistryTests.test_register_only_identity_outage_requires_reconnection_after_recovery`는 list 없이 DB 재개방·재등록·쓰기 거절·원래 행 확인 연결·쓰기 복구를 검사한다. `test_p10_unreadable_identity_is_never_merged`는 기존 ID와 식별 필드 보존을 대조한다. 프로젝트 모듈과 HTTP 이력 두 경우를 합친 24/24 통과. |

## 최종 작성 검증

이 작업 트리에는 전용 venv가 없어 FIX-003과 같은 Windows 인터프리터 `E:/baton_ai/.venv/Scripts/python.exe`(3.12.16)를 사용했다. `PYTHONPATH`는 이 checkout의 `src`로 지정했고 모든 Python 실행에 `PYTHONDONTWRITEBYTECODE=1`과 `-B -X utf8`을 적용했다. V2는 임시 `BATON_HOME`에서 지정 모듈의 unittest를 순차 실행했다.

| 검증 | 결과 |
| --- | --- |
| 10모듈 V2 | `tests.test_lounge_launcher` 66, `tests.test_lounge_notify` 16, `tests.test_lounge_session` 21, `tests.test_lounge_projects` 22, `tests.test_lounge_server` 25, `tests.test_credential_server` 9, `tests.test_credential_regressions` 11, `tests.test_managed_harness` 58, `tests.test_setup_docs` 3, `tests.test_sdd` 39. 270/270 통과, 199.200초, 실패·오류·skip·예상 실패 0, 종료 0. |
| Task-base SDD | `scripts/check_sdd.py --base 875eecd06e69a14d22adf46b03d6e1f6177e1289` PASS, 변경 경로 8, 문서 80, Task 33, feature 16, AC 94. 모델 호출 0. |

단위 1의 다섯 AC는 [원 Task의 검증표](task-lounge-web-unit1-001.md)에 연결한다. AC-01 바로가기, AC-04 세션, AC-13 알림도 V2에 포함됐다. AC-02는 구형 probe 경합 1건이 열려 있고, AC-03의 등록·이력 회귀는 통과했다. 검증 대상은 지정 base 위의 미커밋 작업 트리다. 후보 SHA·독립 Codex 검토·후보별 Windows V3·M1은 코디네이터 담당이며 단위 1 완료 판정은 대기 중이다.
