# TASK-LOUNGE-WEB-UNIT1-VERSION-001 · 한 사용자의 라운지 버전 교체

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT1-VERSION-001"
status = "in_progress"
owner = "라운지 코디네이터 / 문서 작성 Codex / 별도 검토 Codex"
level = 3
base = "d2eb00ce5978e0372554cc53bde8b6fbe4c918a0"
parent = "docs/tasks/task-lounge-web-unit1-fix-004.md"
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
spec_revision = 9
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
scope = ["SETUP.md", "docs/specs/lounge-web-001.md", "docs/plans/lounge-web-mvp.md", "docs/adr/adr-lounge-web-001.md", "docs/tasks/current.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/task-lounge-web-unit1-001.md", "docs/tasks/task-lounge-web-unit1-fix-004.md", "docs/tasks/task-lounge-web-unit1-version-001.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
implementation_acs = ["LOUNGE-WEB-001-AC-01", "LOUNGE-WEB-001-AC-02", "LOUNGE-WEB-001-AC-03"]
```

## Route

L3 Route A. 2026-12-06 사용자가 FIX-004 후 단일 사용자·새 버전 단독 운용을 선택했다. 승인 Spec 개정 9, active Plan, accepted ADR A9와 [SETUP](../../SETUP.md)에 기록한다. 작성 범위는 문서이며 단위 1의 다섯 AC 및 G1 검토는 [단위 1 Task](task-lounge-web-unit1-001.md)에서 추적한다.

### 재계획 판단

원인: 구형 실행기의 잠금 조회와 실제 구형 서버가 모두 byte 0을 사용한다. `875eecd0`의 Codex 독립 검토 `msg_eefe9cc10b1d`는 다섯 지적으로 FAIL이었다. [FIX-004 작성 기록](task-lounge-web-unit1-fix-004.md)은 네 건을 정정하고 V2 10모듈 270/270, 실패·오류·skip 0을 기록했다. 남은 구형 probe 겹침은 개정 8 당시 미해결이었다. 개정 9는 혼합 버전 동시 시작을 지원 범위에서 제외한다. 사용자 결정은 과거 동작에 대한 PASS 판정이 아니다.

이전 설치의 실행기로 같은 데이터 홈의 이전 서버를 종료한 후 새 설치의 바로가기를 연다. 종료를 확인할 수 없으면 업데이트를 멈춘다. 자동 종료·잠금 인계·새 버전 가드 없이 기존 경합 결과를 유지한다. 데이터 홈을 그대로 쓰며 등록 ID·설정·요청 이력과 이관 때 부족한 제출 근거를 보존한다.

## 독립 Codex 검토용 증거

별도 검토자는 원래 지적과 `git diff 875eecd0..d2eb00ce`의 네 정정을 대조한 뒤, `d2eb00ce`부터 최종 후보까지의 문서 변경 및 아래 실행 대조를 **같은 최종 후보**에서 확인한다. 정정 파일은 [프로젝트 레지스트리](../../src/baton/lounge_projects.py), [프로젝트 시험](../../tests/test_lounge_projects.py), [서버·fixture 시험](../../tests/test_lounge_server.py)이다. 표의 시험은 FIX-004 작성 V2에 포함된 기존 심볼이다.

| FIX-004 지적 | 변경 경로와 확인할 결과 | 회귀 시험 |
| --- | --- | --- |
| AC-02 시험 디렉터리 수명 | `tests/test_lounge_server.py`의 `ServerCase`. 정리 제한 시간이 지나도 serve 스레드가 끝날 때까지 임시 경로가 남는다. 시작 실패·serve 예외·정상 종료에서도 마지막 소유자가 놓으면 정리된다. | `ServerFixtureTests.test_cleanup_is_armed_before_delayed_server_readiness`, `ServerFixtureTests.test_fixture_releases_directory_on_start_failure_and_normal_exit` |
| AC-03 재연결 위치의 이력 | `src/baton/lounge_projects.py`의 `Registry.history`. 제출 경로 외 위치는 확인한 세 식별자가 제출값과 일치하고 실제 위치의 식별자도 맞을 때만 상태를 읽는다. 확인 전 판독 0회, 확인 후 1회다. | `tests/test_lounge_server.py`의 `LoungeServerTests.test_history_requires_verified_identity_at_the_reconnected_location` |
| AC-03 이전 스키마에서 이동 후 등록 | 같은 모듈의 `Registry.register`. 기존 행 한 개는 재연결을 제안하고 후보가 여러 개면 선택을 보류한다. 명시적 확인 후 기존 ID·설정·요청이 이어지고 다른 저장소에는 새 ID를 준다. | `tests/test_lounge_projects.py`의 `ProjectRegistryTests.test_registration_of_moved_previous_schema_project_requires_confirmation` |
| AC-03 register만 거친 식별 장애 | `Registry.register`가 동일 경로의 활성 행에 `identity_unknown`을 저장한다. 목록 조회 없이 DB를 다시 열어도 확인 전 쓰기가 거절되고 원래 ID로 재연결하면 쓰기가 복구된다. | `tests/test_lounge_projects.py`의 `ProjectRegistryTests.test_register_only_identity_outage_requires_reconnection_after_recovery` |

### 최종 후보의 실행 대조

모두 `tests/test_lounge_launcher.py`의 기존 시험이다.

| 경우 | 시험과 기대 결과 |
| --- | --- |
| 같은 버전의 첫 시작과 반복 입장 | `StartupRaceTests.test_r2_1_probe_overlapping_the_server_lock_attempt_keeps_the_only_server`와 `StartupRaceTests.test_r2_1_control_probe_released_before_the_server_attempt`. 조회가 겹칠 때와 먼저 끝날 때 모두 서버 하나, 두 입장 성공, 같은 포트와 서로 다른 토큰. |
| 실제 실행기 동시 시작·재실행·정상 종료 | `LauncherProcessTests.test_l3_concurrent_launchers_bind_exactly_one_server`, `LauncherProcessTests.test_l1_second_launcher_reuses_server_with_new_token`, `LauncherProcessTests.test_l9_cli_stop_keeps_project_tasks_and_is_idempotent`. 서버 하나, 재실행 때 새 토큰, 정상 종료 뒤 재차 stop은 서버 없음이며 프로젝트 작업은 계속된다. |
| 실제 기존 소유자에게 진 경합 | `StartupRaceTests.test_losing_contender_cannot_bind_when_owner_stops_during_probe_window`, `StartupRaceTests.test_r2_real_second_server_is_still_excluded_after_the_retry_window`. 소유자가 종료 도중이거나 계속 살아 있어도 패자는 종료 21. 새 호출만 종료 후 시작할 수 있다. |
| 구형 잠금 소유자 대조 | `StartupRaceTests.test_legacy_byte_zero_owner_exits_during_contender_startup`. 구형 byte 0 소유자가 첫 거절 직후 떠나도 해당 시도는 (종료 21, 바인딩 0, 게시 0)이다. 구형 probe가 첫 시작을 이기거나 그 뒤 입장할 것을 요구하지 않는다. |

## 검증 상태

아래는 base `d2eb00ce5978e0372554cc53bde8b6fbe4c918a0` 위 미커밋 문서 작업 트리의 Windows 작성 검사다. 이 checkout에는 전용 venv가 없어 FIX-004에서 사용한 `E:/baton_ai/.venv/Scripts/python.exe`로 실행했다. 현행 코드 검사에는 이 checkout의 `src`를 지정했고 모든 Python 실행에 `PYTHONDONTWRITEBYTECODE=1`과 `-B -X utf8`을 적용했다.

| 실행한 검사 | 관측 결과 |
| --- | --- |
| `scripts/check_sdd.py --base d2eb00ce5978e0372554cc53bde8b6fbe4c918a0` | PASS. 변경 경로 10개, 문서 81개, Task 34개, feature 16개, AC 94개, 모델 호출 0. |
| `-m unittest tests.test_setup_docs tests.test_sdd` | SETUP 3건과 SDD 39건, 42/42 통과. 실패·오류·skip 0. |
| 위 표의 네 정정 5개 시험과 실행 대조 8개 시험을 명시한 `-m unittest -v` | 13/13 통과. 실패·오류·skip 0. 실제 바로가기 M1은 이 실행에 포함되지 않았다. |
| 구형 설치의 종료 경로 | 로컬 Git 객체 `e813973a`의 패키지를 임시 폴더에서 읽어 같은 구형 코드로 ready 서버를 띄웠다. 같은 임시 데이터 홈의 구형 Python 모듈 경로로 `-m baton lounge stop`을 실행했다. 명령 종료 0, 서버 정상 종료 0, 종료 뒤 두 번째 명령 종료 0. 사용자 라운지에는 접근하지 않았다. |

코디네이터가 최종 후보를 고정한 뒤 별도 Codex가 네 정정과 개정 9의 실행 대조를 검토한다. 해당 후보의 공식 순차 Windows V3와 실제 바로가기 M1도 대기 중이다. 이전 후보의 V3·M1 및 작성자의 검사는 이 세 판정을 대신하지 않는다.
