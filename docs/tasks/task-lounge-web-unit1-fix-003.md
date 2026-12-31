# TASK-LOUNGE-WEB-UNIT1-FIX-003 · 단위 1 독립 검토 지적 7건 정정

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT1-FIX-003"
status = "in_progress"
owner = "라운지 코디네이터 / 작성 Codex 1명 / 별도 최종 검토 Codex"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
parent = "docs/tasks/task-lounge-web-unit1-fix-002.md"
base = "89e5f8694573db8704c5fb06034bd98ee1a8ed8c"
scope = ["src/baton/lounge_launcher.py", "src/baton/lounge_server.py", "src/baton/lounge_projects.py", "src/baton/lounge_session.py", "tests/test_lounge_launcher.py", "tests/test_lounge_server.py", "tests/test_lounge_projects.py", "tests/test_lounge_session.py", "docs/tasks/task-lounge-web-unit1-fix-003.md", "docs/tasks/task-lounge-web-unit1-fix-002.md", "docs/tasks/task-lounge-web-unit1-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
implementation_acs = ["LOUNGE-WEB-001-AC-01", "LOUNGE-WEB-001-AC-02", "LOUNGE-WEB-001-AC-03", "LOUNGE-WEB-001-AC-04", "LOUNGE-WEB-001-AC-13"]
```

## 근거와 범위

L3 Route A. [승인된 Spec 개정 8](../specs/lounge-web-001.md), [Plan 단위 1](../plans/lounge-web-mvp.md), [원래 단위 1 Task](task-lounge-web-unit1-001.md), [직전 정정](task-lounge-web-unit1-fix-002.md)을 따른다. 작성 배정 `task_36f24ab9ddd6`, Codex 1회·3시간 한도. 수정 범위는 제품 4개, 시험 4개, Task·등록 5개 경로다.

| 이전 후보 | 그 후보에서 관측한 결과 |
| --- | --- |
| `cac20649` | 공식 Windows V3 996건 중 L1 실패, 관리 검증 L2·L7 실패. 당시 원인 미확정. |
| `e813973a` | 공식 Windows V3 1022건·M1 통과. 독립 검토 `msg_3d9b3f908389` FAIL과 잔여 9건은 직전 Task에 남겼다. |
| `89e5f869` | 작성 V2 254건 통과. 영수증 `msg_013a177ab40c`, `.local_runtime/fix2-v3/`. 공식 Windows V3 1031건 전부 통과, 실패·오류·skip 0, 종료 0, 재사용 미설정. 비승격 Windows의 실제 바로가기 M1은 취소 1회, 재시도→확인 2회 대화상자 뒤 각 종료 11. 독립 검토 `msg_c50e04a94837`은 선택 232건 통과 후 아래 7건으로 FAIL. 검토에서 소유권 문제로 제외한 실제 실행은 22건이다. 이 영수증들은 이 행의 후보에만 적용한다. |

### 재계획 판단

검토 당시의 시작 순서를 바꿔 6·7번부터 검증했다. 기준 동작과 같은 L11 정리 코드를 함수로 꺼내고, 가짜 핸들과 동기화 장벽으로 정리 실패를 확인했다. Windows Job Object 소유와 준비 전 스레드 정리를 검증한 뒤에 실제 프로세스 검사를 열었다. 나머지 다섯 지적은 각각 해당 제품 수정 전에 회귀를 재현했다. 작성분은 미커밋이며 후보 고정과 최종 판정은 코디네이터가 담당한다.

## 지적별 실패, 정정, 대조

| 지적 · AC | 수정 전 관측 | 수정 후 정상 진입점과 대조 |
| --- | --- | --- |
| 6 · 02 | 가짜 CreateProcess에서 인터프리터가 실행 가능하게 생성됐다(정지 플래그 0). 직전 검토는 정리 후 임시 등록 모듈만 사라지고 지속 설치의 `--serve`는 여전히 로드되는 것을 확인했다. | RealProcessCase가 테스트 스레드의 CreateProcess 반환 핸들로 정지된 프로세스를 전용 Job에 넣은 뒤 재개한다. 리디렉터와 분리 자식도 Job에 속한다. 등록 실패 때 정지된 원래 핸들만 끝내고 대기한 뒤 닫는다. 정리에서 Job 종료와 활성 수 0을 확인한 뒤 임시 홈을 제거한다. `CleanupOwnershipTests.test_delayed_fixture_interpreter_is_owned_before_its_first_instruction`, `test_failed_enrollment_ends_only_suspended_handles_before_any_resume`, `test_fixture_cleanup_ends_redirected_child_after_launcher_exit`. 마지막 시험은 실제 venv 리디렉터의 자식이 아직 살아 있고 부모가 끝난 시점에서 정리를 호출하고 같은 자식 핸들의 종료를 확인한다. |
| 7 · 02 | 공유 서버 스레드 시작 때 정리 등록이 없었다. L11에서 stop이 빈 홈을 보자 시작 중인 자식을 기다리기만 했고, stop 예외 때는 자식 종료 호출도 0회였다. | 준비 대기와 스레드 시작 전에 정리를 등록한다. 준비와 종료 요청을 잠금 안에서 인계하므로 늦게 도착한 서버도 정지한다. L11은 restart 전에 Job과 정리를 준비하고 stop 결과·예외 뒤에 소유한 자식 핸들을 정리한다. `ServerFixtureTests.test_cleanup_is_armed_before_delayed_server_readiness`, `test_restart_cleanup_reaps_starting_child_when_stop_misses_or_fails`, 실제 `LoungeServerTests.test_l11_restart_invalidates_every_session_and_keeps_tasks_and_ledger`. |
| 1 · 02 | 이전 프로토콜의 byte 0 소유자가 경합 도중 정지하자 새 서버가 종료 0, 바인딩 1회, 게시 3회를 기록했다. | 새 실행기 관측과 서버의 첫 획득을 byte 2에서 직렬화한다. 서버끼리 byte 1에서 한 번 선출하고, 원래 소유 바이트 0에서 진 경합자는 재시도 없이 종료 21, 바인딩·게시 0회다. `StartupRaceTests.test_legacy_byte_zero_owner_exits_during_contender_startup`은 구형 바이트 범위, 역방향 구형 경합, 이후 독립 실행을 확인한다. 별도 시험 소유 스레드에 로컬 Git 객체 `e813973a`의 실제 serve와 ByteLock을 올려 첫 거절 직후 기존 서버를 정지시켜도 (21, 0, 0), 이후 새 실행 0이었다. `test_r2_1_probe_overlapping_the_server_lock_attempt_keeps_the_only_server` 및 직렬 대조, `test_losing_contender_cannot_bind_when_owner_stops_during_probe_window`도 통과했다. |
| 2 · 03 | 루트 파일 ID를 유지한 채 다른 실제 저장소의 Git dir·common dir로 바꾸자 원래 요청이 HTTP 이력에서 observed였다. FIX-002의 루트 ID만 있는 기존 행도 observed였다. | 제출 거래에서 worktree·Git dir·common dir 각각의 볼륨·파일 ID를 고정하고 이력에서 세 ID를 모두 대조한다. 기존 요청의 비어 있는 근거는 소급 채우지 않는다. `LoungeServerTests.test_history_pins_git_directories_even_when_worktree_inode_is_unchanged`는 실제 Git과 이전 요청 스키마를 열어 변경 전 새 요청만 observed, 교체 후 두 요청 모두 repository_missing과 각 저장 결과 보존을 확인한다. `test_history_keeps_submission_identity_after_confirmed_same_path_reconnect`는 식별자가 전혀 없는 더 이전 스키마도 검사한다. |
| 3 · 03 | 원본을 옮기고 확인 재연결해도 기존 요청은 repository_missing이었다. | 제출 경로와 해당 프로젝트 ID의 명시적 재연결 경로에서 제출 시점의 세 ID를 확인한다. `LoungeServerTests.test_historical_request_resolves_only_after_verified_move_and_reconnect`가 HTTP 등록 → 원장 제출 → 이동 → 다른 저장소의 경로 재사용 → 다른 저장소 확인 재연결 → 진짜 원본 재연결 → HTTP 이력을 실행한다. 원본 부재·교체·무관한 재연결 때는 고정 필드·저장 결과를 유지한다. 원본 재연결 뒤 이력은 observed이고 판독기는 검증한 새 경로로 단 한 번 호출된다. |
| 4 · 03 | 일시 경로 부재, 일시 ID 판독 불가, 최초 ID 미상 세 경우 모두 회복 후 같은 경로 등록이 두 번째 활성 ID를 만들었다. | 일치하거나 근거가 부족한 기존 행은 읽기 전용으로 유지하고 재연결 대상을 돌려준다. `ProjectRegistryTests.test_same_path_registration_defers_to_original_row_when_identity_recovers`는 위 세 경우와 구형 프로젝트 테이블 이관을 검사한다. 근거가 없으면 확인 없는 재연결은 거절한다. 확인 후 원래 ID 하나가 활성화된다. `test_returned_original_can_reconnect_after_replacement_leaves_its_path`와 P9·P11은 실제로 바뀐 저장소의 별도 ID·설정·이력을 대조한다. |
| 5 · 04 | 정확히 43200초에 최근 사용한 탭을 허가했고 교환 때 유효 탭을 퇴출했다. 1800초에도 유휴 탭을 허가했고 교환은 이를 LRU 종료로 분류했다. | 공통 만료 판정이 기한에 도달하면 authorize와 exchange 모두 만료를 적용한다. `SessionDecisionTests.test_authorize_and_exchange_at_exact_idle_and_absolute_deadlines`는 가짜 시계, 다른 유효 탭 7개, 두 기한 각각 −1·0·+1초에서 독립적으로 두 진입점을 확인한다(12개 조합). 정확한 기한과 직후에는 proof_expired이고 기존 7개 탭과 새 탭은 유효하다. 직전에는 허가와 정상 LRU 정책을 대조한다. |

## G1 추적과 검증

[기존 전체 매핑](task-lounge-web-unit1-001.md)과 직전 정정의 구체적 심볼을 유지한다. AC-01은 `ShortcutTests.test_k1_shortcut_targets_dedicated_pythonw_with_lounge_arguments`, K2/K3·I4, AC-02는 1·6·7번, AC-03은 2·3·4번, AC-04는 5번, AC-13은 `NotifyFlowTests.test_n14_command_display_columns` 및 후보별 M1에 대응한다.

- 6·7번 기준 동작 3개 시험에서 단언 실패 4건. 정지·등록 순서, 등록 실패 핸들 회수, 준비 지연, stop 누락·오류와 기존 PID 재사용 대조를 포함한 가짜 검사 6건 통과 후 실제 실행을 시작했다.
- 초기 실제 22건 묶음 두 번에는 L10 대신 빈 홈 명령 검사가 들어갔다. 첫 실행은 Job 종료 후 중복 원장 정리에서 L2·L6·L12의 이미지 조회 오류 3건, 다음 실행은 I4에서 종료 중인 등록 프로세스의 이미지 조회 오류 1건이었다. RealProcessCase의 중복 원장을 제거했다. 바로가기 원장에서 이미지 조회가 실패하면 같은 핸들의 자연 종료를 제한 시간 안에 확인한다. 재사용되거나 확인되지 않은 PID에 종료를 보내지 않는다.
- 독립 검토에서 제외한 정확한 묶음 `LauncherProcessTests` 8개, `RelativeHomeProcessTests` 1개, `ShortcutTests` 11개, `LoungeServerTests`의 L10·L11 2개가 임시 홈에서 22/22 통과했다.
- 첫 10모듈 V2는 265건 중 L1 임시 폴더 정리에서 오류 1건이었다. Job 활성 수가 0인 뒤에도 `server.lock` 삭제가 일시적으로 Windows 공유 위반(32)을 반환했다. 해당 시험 경로의 잠금 해제를 후속 확인했다. 그 실행이 남긴 `%TEMP%/lounge-real-vu5qwoka`는 수동 삭제하지 않았다. Job 종료 신호를 기다리고, 시험이 만든 폴더에 한해 공유 위반만 최대 5초 재시도하도록 보강했다. L1은 실제 분리 서버의 소속을 같은 프로세스 핸들에서 확인한다. `CleanupOwnershipTests.test_directory_cleanup_retries_only_transient_windows_sharing_errors` 등 소유권·L1·L11 검사 8건 통과.
- 작성 환경은 Windows, 이 checkout의 `src`를 우선한 `E:/baton_ai/.venv/Scripts/python.exe`(3.12.16)이다. 이 작업 트리에 전용 venv가 없어 직전 정정과 같은 인터프리터를 사용했다. 모든 Python 검사에 `PYTHONDONTWRITEBYTECODE=1`을 적용했다.

### 최종 검증과 남은 범위

| 작성 검증 | 범위와 결과 |
| --- | --- |
| 작업 트리 V2 | 시험 전용 임시 `BATON_HOME`에서 `python -B -X utf8 -m unittest`로 지정한 10개 모듈 전부 실행. `tests.test_lounge_launcher` 66, `tests.test_lounge_notify` 16, `tests.test_lounge_session` 21, `tests.test_lounge_projects` 20, `tests.test_lounge_server` 23, `tests.test_credential_server` 9, `tests.test_credential_regressions` 11, `tests.test_managed_harness` 58, `tests.test_setup_docs` 3, `tests.test_sdd` 39. 합계 266/266 통과, 실패·오류·skip·예상 실패 0. 공유 스레드 정리는 소유한 serve 루프의 종료 이벤트를 직접 깨운다. 정상 종료 게시가 실패하는 가짜 서버와 실제 L10·L11 대조도 통과했다. |
| Task base SDD | `python -B -X utf8 scripts/check_sdd.py --base 89e5f8694573db8704c5fb06034bd98ee1a8ed8c` PASS. 변경 경로 13, 문서 79, Task 32, feature 16, AC 94, provider_calls 0. |
| 검사 경계 | 검증 대상은 이 SHA 위의 미커밋 변경이다. 로컬 Git 객체·임시 저장소·소유한 루프백 서버·가짜 시계·프로세스만 사용했다. 모델 호출 0. |

후보 SHA, 분리된 Codex 최종 검토, 해당 후보의 공식 순차 Windows V3와 비승격 Windows M1은 코디네이터 대기다. 이전 후보의 수치를 승계하지 않는다. 원격 CI·승격 Windows·단위 4 브라우저 O4는 이번 증거 범위 밖이다. 구형 바이트 0만 잡는 주체와 경합하면 보수적으로 종료한다. 관측과 첫 서버가 겹쳐도 인계되는 대조는 새 실행기 프로토콜에서 확인했다.

### 후속 후보 검토

코디네이터가 고정한 후보 `875eecd06e69a14d22adf46b03d6e1f6177e1289`의 독립 검토 `msg_eefe9cc10b1d`는 FAIL이다. [FIX-004](task-lounge-web-unit1-fix-004.md)에 지적 5건과 후보별 검증 범위를 이어 기록한다.
