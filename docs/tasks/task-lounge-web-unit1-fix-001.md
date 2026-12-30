# TASK-LOUNGE-WEB-UNIT1-FIX-001 · 단위 1 정정(지적 10건과 첫 실행 경합 2건)

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT1-FIX-001"
status = "in_progress"
owner = "라운지 코디네이터 / 정정 작성 워커(Claude) · 독립 검토 워커(Codex)"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
parent = "docs/tasks/task-lounge-web-unit1-001.md"
scope = ["SETUP.md", "src/baton/__main__.py", "src/baton/lounge_launcher.py", "src/baton/lounge_notify.py", "src/baton/lounge_session.py", "src/baton/lounge_server.py", "src/baton/lounge_projects.py", "src/baton/static/lounge.html", "src/baton/static/lounge.js", "src/baton/static/lounge.css", "tests/test_lounge_launcher.py", "tests/test_lounge_notify.py", "tests/test_lounge_session.py", "tests/test_lounge_server.py", "tests/test_lounge_projects.py", "docs/tasks/task-lounge-web-unit1-001.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json", "docs/plans/lounge-web-mvp.md", "docs/tasks/task-lounge-web-unit1-fix-001.md"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
base = "cac2064912ee410f0c821a111fe83c25468bd51b"
implementation_acs = ["LOUNGE-WEB-001-AC-01", "LOUNGE-WEB-001-AC-02", "LOUNGE-WEB-001-AC-03", "LOUNGE-WEB-001-AC-04", "LOUNGE-WEB-001-AC-13"]
```

## 범위와 근거

[부모 Task](task-lounge-web-unit1-001.md)의 1회차 후보 `cac2064912ee410f0c821a111fe83c25468bd51b`(tree `8ad51c08`)만 고친다. 네 단위 설계는 유지하며 이 Task는 단위 1만 다룬다. 사용자는 이 별도 정정 Task(3시간, 작성 1회)를 승인했다. 후보 고정, Codex 최종 독립 검토, 공식 Windows V3는 코디네이터 몫이다. 이 작성 워커는 커밋·원격 Git·하위 워커를 쓰지 않았다.

**원래 실패 이력(보존).** 공식 Windows V3는 996건 실행, 실패 1건이었다. `LauncherProcessTests.test_l1_second_launcher_reuses_server_with_new_token`의 첫 실행기가 종료 코드 10을 냈다(`tests/test_lounge_launcher.py:1098`, 영수증 SHA256 `8CA4FAB0…0CCE`, 검증 증거 부적격). 관리 검증(V3)은 L2·L7이 `_wait(_ready)` 거짓으로 실패했다. R1 진단은 제어된 겹침 두 가지(아래 R2-1, R2-2)가 증상을 재현함을 확인했지만, 원래 V3는 실행기 종료 코드만 남겨 **원래 실패의 정확한 원인은 미확정**이다. 홈 준비, 하위 프로세스 생성, 그 밖의 서버 초기화 실패를 배제하지 못했다. 이 Task는 그 판정을 바꾸지 않는다.

입력: 별도 Codex 정정 검토의 지적 1–10, 짝지은 Windows 진단(R2 기준 1–4). 원문은 코디네이터 실행 폴더의 `unit1-r1-corrective-review.md`, `unit1-r2-startup-criteria.txt`이며 저장소에 복사하지 않았다.

## 지적·경합별 변경과 시험

| 번호 | 변경 | 시험 증거(모두 `tests/`) |
| --- | --- | --- |
| 1 현재 사용자 전용 상태 폴더 | `lounge_launcher.secure_dir`·`private_state`: `BATON_HOME/lounge`의 소유자를 토큰 사용자로, DACL을 보호(상속 차단)하고 사용자 하나의 상속 가능 전체 권한 ACE만 둔다. 읽어 다시 검증한다. 소유자가 사용자도 이 토큰의 기본 소유자(관리자 권한 실행 시 Administrators)도 아니면 넘겨받지 않고 거절한다. 재분석 지점이면 거절한다. 실행기 `_prepare_home`은 잠금·기록 읽기 전에, 직접 서버 진입 `serve()`는 잠금·`launch_key` 기록 전에 적용한다. 실패하면 실행기는 `home_unusable`, 서버는 아무것도 쓰지 않고 10. 폴더 안의 파일과 임시 교체본은 그 ACE만 상속한다 | `PrivateHomeTests.test_fresh_overridden_home_is_private_before_state_is_written`(시작 시점에 이미 보호), `test_existing_restricted_home_is_kept_and_permissive_home_is_restricted`(Everyone `WD` 허용 폴더가 사용자 전용으로 바뀜, 기존 제한 폴더는 SDDL 동일), `test_unsafe_home_fails_before_authority_lock_or_binding`(잠금·토큰·바인딩 0, 파일 0), `test_direct_server_entry_protects_before_the_launch_key_and_replacements`(첫 기록 직전 보호 확인, `instance.json`·`server.lock`·`lounge.sqlite3` ACE 사용자뿐). SDDL은 시험 쪽 ctypes로 따로 읽는다 |
| 2 식별·읽기 전용 보존 | `Registry._observe`/`_active_write`: 설정 저장·요청 기록은 같은 `BEGIN IMMEDIATE` 거래 안에서 디스크의 worktree를 다시 관측한 뒤에만 쓴다. 교체·없음은 `reconnect_required`, 알던 식별자를 읽을 수 없으면 `identity_unknown`으로 커밋하고 `project_not_active`. 알던 식별자가 사라지면 Git 경로 문자열로 대체 일치하지 않는다. `history()`는 목록 호출 없이 행을 관측하고, 요청이 기록한 경로가 지금 같은 저장소인지(식별자) 확인해 아니면 `원본 Task 저장소 없음`. 결과는 원래 ID 아래 보존 | `ProjectRegistryTests.test_p13_write_entry_points_observe_replacement_missing_and_unknown_without_list`(교체·없음·식별 불가 세 경우), `test_p14_state_check_and_write_share_one_transaction`(검사 중 다른 연결의 쓰기 거절), `test_p15_history_after_path_reuse_shows_missing_source_for_the_old_id`(B가 X를 차지해도 A는 없음 표시, 상태 판독기는 B만 호출), 기존 P9·P11·P12 |
| 3 화면의 읽기 전용·재연결 흐름 | 페이지: 행마다 짧은 ID와 한글 상태. 활성은 `선택`·`기록 보기`, 재연결 필요·식별 확인 필요는 `기록 보기`·`다시 연결`·`보관`, 보관됨은 `기록 보기`. 기록 패널은 설정·요청·원본 없음 표시와 `읽기 전용` 문구. `identity_mismatch`이면 확인 상자(`다른 저장소로 다시 연결`/`취소`), 확인만 `confirm: true`를 보낸다. 서버 이력 응답은 `project`·`read_only`·`requests` | `LoungeServerTests.test_p_read_only_rows_history_settings_archive_and_reconnect_confirmation_over_http`(실제 HTTP 경로: 목록 없이 이력, 설정 읽기, 쓰기 409, 경로 재사용 두 행, 불일치 409, 확인 200·설정 유지, 활성 보관 409, 원본 삭제 뒤 보관과 보관 행 이력). 화면 동작은 아래 "페이지 별도 확인" |
| 4 세션 저장소 직렬화 | `SessionStore`의 공개 전이(토큰 발급, 교환·1회 소비·8개 상한, 인가·만료, 끝내기, 확인 토큰)를 재진입 잠금 하나로 감쌌다 | `SessionDecisionTests.test_a18b_concurrent_admission_is_serialized_at_the_last_slot`(명시 동기점; 잠금을 없애면 실패함을 확인), `test_a18c_one_use_token_and_end_session_under_concurrency`, `LoungeServerTests.test_a18_http_concurrent_tabs_keep_one_use_tokens_and_eight_sessions`(실제 스레드 서버, 3회×4탭, 재사용 토큰 200/401 한 번씩, 세션 8, 끝남 4) |
| 5 시험 정리의 소유권 | `terminate_verified`: 기록한 생성 시각·이미지가 핸들로 읽은 값과 같을 때만 그 핸들로 종료한다. PID만으로 끝내지 않는다. L12의 하위 sentinel은 생성 직후 핸들로 읽은 식별을 기록해 쓴다. K2·K3·I4는 실행 전에 정리를 등록하고, 정리는 서버가 없어도 안전하다. K2·K3은 파일 알림으로 모달 대신 기록한다 | `CleanupOwnershipTests.test_cleanup_ends_only_a_process_whose_recorded_identity_still_matches`(가짜: 같음·생성 시각 변경·이미지 변경·없음·거부), K2·K3·I4·L12 실행 |
| 6 세션 종료·실패 교환 뒤 화면 | `showReopen()`이 상단 이름·경로, 목록, 찾아보기, 기록 패널, 입력값, 메시지를 지우고 증명을 버린다. 401도 같다. 주소에 입장 토큰이 있는데 교환이 실패하면 예전 증명이 있어도 보호 요청 없이 끝낸다. 진행 중 응답은 종료 뒤 그리지 않는다. 토큰 없는 같은 탭 복원은 유지 | 아래 "페이지 별도 확인" 1–4 |
| 7 시험 훅·진단 ID | 제품 `Browser`는 승인된 `none`만 특별 취급하고 `file:`·`fail`을 없앴다. K2·K3·I4·L1·L3은 `none`과 시험 소유 관측기(venv `.pth` 또는 시험 래퍼가 `Browser.__call__`을 감싸 URL 접두사와 토큰 SHA-256 앞 8자만 기록)를 쓴다. 파일 알림 기록은 D06 식별자를 어떤 모드에서도 저장하지 않고, 콘솔이면 식별자 줄을 표준 오류에 정확히 한 번 쓴다 | `CommandContractTests.test_production_browser_has_only_the_approved_none_mode`, `NotifyDictionaryTests.test_n9b_file_record_never_stores_the_diagnostic_id`, 기존 `test_n9_…`(기록 필드 9개 그대로), `LauncherFakeTests.test_l26_unresponsive_diagnosis_prints_identifier_only_on_console`(콘솔 1개·창 없음 0개) |
| 8 확인 형식과 S02/D02 상태 | `recover --confirm`은 소문자 16진 12자(`[0-9a-f]{12}`, `diagnostic_id` 출력 형식)만 받아들이고 그 밖은 Lounge 생성 전 사용법 오류 2다. `Lounge.recover`도 잠금·폴더·프로세스 효과 전에 `ValueError`. 종료 상태는 `command_exit_code`: 호출의 성공 열이면 0, 아니면 코드별 고정값. 그래서 S02(stop, 실행 중 아님)는 `lounge_not_running` 출력과 0, D02(recover, 실행 중 아님)는 명령 결과와 17. 결과 이름과 코드별 고정 종료 코드표는 그대로다 | `CommandContractTests.test_malformed_confirmation_is_rejected_before_any_effect`(9개 형식, 홈 생성 0, 효과 0, 올바른 형식은 복구에 도달), `test_s02_and_d02_exit_status_through_the_real_entry_point`(`python -m baton lounge stop`=0·알림 0, `recover`=17·명령 결과 1, 콘솔 열 0/17), `NotifyFlowTests.test_n14_command_display_columns`에 O·S·D·C 전 행의 종료 상태 대조 추가 |
| 9 상대 `BATON_HOME` | `lounge_home`은 실행기 작업 폴더 기준으로 한 번 절대 경로로 바꾸고, `ProcessStarter`는 하위 서버 환경의 `BATON_HOME`을 그 절대 경로로 넘긴다. `Lounge`·`serve`도 절대화한다 | `PrivateHomeTests.test_relative_home_resolves_once_for_launcher_and_detached_server`(가짜 Popen: argv·cwd·env를 잡아 하위 프로세스 기준 해석이 같음), `RelativeHomeProcessTests.test_relative_home_real_launcher_and_server_share_one_home`(실제 실행기·서버) |
| 10 찾아보기·기본 폴더의 상위 재분석 지점 | `has_link`: 경로와 모든 상위 폴더가 링크·재분석 지점이 아닐 때만 찾아보기·기본 폴더를 허용한다. 등록의 junction 별칭 중복 처리(P4)는 Git 해석이라 그대로다 | `ProjectRegistryTests.test_browse_and_default_folder_refuse_any_reparse_ancestor`(junction 아래 두 깊이 거절, 실제 경로 허용, 별칭 등록은 같은 ID), 기존 `test_browse_lists_names_only_and_never_follows_links` |
| R2-1 잠금 관측 겹침 | 서버가 `server.lock`을 한 번만 시도하지 않고 2초 범위에서 20ms 간격으로 다시 시도한다. 실행기 관측은 잠금을 잠깐만 쥐므로 유일한 서버가 21로 끝나지 않는다. 진짜 보유자는 창을 넘겨 쥐므로 두 번째 서버는 여전히 21이다 | `StartupRaceTests.test_r2_1_probe_overlapping_the_server_lock_attempt_keeps_the_only_server`(실행기 관측이 잠금을 쥔 채 서버 시도를 기다리는 명시 동기점), `test_r2_1_control_probe_released_before_the_server_attempt`(직렬 대조), `test_r2_real_second_server_is_still_excluded_after_the_retry_window`, 실제 프로세스 L7 |
| R2-2 기록 읽기 겹침 | `instance.json` 게시(`_write_json`)가 `PermissionError`면 2초 범위에서 다시 시도한다. Windows는 공유 삭제를 허용한 읽기 핸들이 열려 있어도 `os.replace`를 거부함을 이번 시험에서 확인했다. 실행기 판독은 `open_shared`(읽기·쓰기·삭제 공유)로 종료 시 삭제를 막지 않는다. 읽는 쪽은 언제나 완전한 이전 또는 새 기록을 본다. 창을 넘기는 판독자는 기존대로 `record_failed`·10·`server_exited` | `test_r2_2_launcher_shared_reader_overlap_is_retried_until_released`, `test_r2_2_ordinary_reader_overlap_is_retried_until_released`(겹침 중 완전한 `starting` 기록 판독), `test_r2_2_control_reader_closed_before_publication`(직렬 대조), `test_r2_2_reader_outlasting_the_window_is_still_a_startup_error` |
| ResourceWarning | 원인: 제품 실행기는 분리한 서버의 `Popen`을 기다리지 않는다. 같은 프로세스에서 실제 `ProcessStarter`를 쓰는 시험(L11, L12)이 그 객체를 실행 중에 버려 경고가 났다. 실행기는 `Lounge.child`로 객체를 남기고, 시험이 서버 정지 뒤 회수한다. 제품 실행기 프로세스에서는 기본 경고 필터가 ResourceWarning을 숨긴다 | `LoungeServerTests.test_l11_…`이 시험 내내 ResourceWarning을 기록해 `subprocess` 경고 0을 단언, L12는 정리에서 회수. 수정 뒤 해당 모듈 실행 출력에 경고 없음 |

경합 사례의 각 겹침과 대조는 서버 1개, 첫 실행 `opened`, 두 번째 실행이 같은 포트·새 토큰(SHA-256 앞 8자 다름)·새 시작 0을 함께 확인한다. 실패 메시지는 단계 코드(최근 24개)와 하위 결과만 담고 기록 원문·토큰·키는 담지 않는다. 음성 대조: 재시도 창을 0으로 두면 두 겹침 사례가 진단과 같은 순서(`server.exit_21`, `server.ready_replace_denied`→`server.exit_10`)로 실패하고 대조 사례는 통과했다. 실제 프로세스 L1·L3의 실패 메시지도 실행기 종료 코드, 고정 시작 오류 코드, 로그 코드, 기록 상태만 남긴다(`startup_diagnostics`).

## 단위 1 AC와 실제 시험 심볼 (G1 추적)

2026-12-06 사용자 결정에 따라 단위 1의 AC-01·02·03·04·13은 영구 Task에 실제 시험 심볼로 대응한다. 기존 대응표는 [부모 Task](task-lounge-web-unit1-001.md#ac와-실제-시험-심볼)이며 아래는 이 정정이 더한 심볼이다. LOUNGE-WEB-001 feature의 `docs/sdd/traceability.json` 전체 등록은 나머지 AC-05~12(8개)를 단위 2–4가 실제 시험으로 채운 뒤 한 번에 한다. 검사기는 바꾸지 않았고 가짜 시험도 만들지 않았다.

| AC | 이 Task가 더한 실제 시험 심볼 |
| --- | --- |
| AC-01 | `ShortcutTests.test_k2_k7_…`·`test_k3_…`·`test_i4_…`(승인 `none` 모드와 시험 소유 관측), `CommandContractTests.test_production_browser_has_only_the_approved_none_mode` |
| AC-02 | `StartupRaceTests.test_r2_1_…` 2건, `test_r2_2_…` 4건, `test_r2_real_second_server_is_still_excluded_after_the_retry_window`, `PrivateHomeTests.test_relative_home_resolves_once_for_launcher_and_detached_server`, `RelativeHomeProcessTests.test_relative_home_real_launcher_and_server_share_one_home`, `CleanupOwnershipTests.test_cleanup_ends_only_a_process_whose_recorded_identity_still_matches`, `CommandContractTests.test_malformed_confirmation_is_rejected_before_any_effect` |
| AC-02·04 | `PrivateHomeTests.test_fresh_overridden_home_is_private_before_state_is_written`, `test_existing_restricted_home_is_kept_and_permissive_home_is_restricted`, `test_unsafe_home_fails_before_authority_lock_or_binding`, `test_direct_server_entry_protects_before_the_launch_key_and_replacements`, `SessionDecisionTests.test_a18b_…`, `test_a18c_…`, `LoungeServerTests.test_a18_http_concurrent_tabs_keep_one_use_tokens_and_eight_sessions` |
| AC-03 | `ProjectRegistryTests.test_p13_…`, `test_p14_…`, `test_p15_…`, `test_browse_and_default_folder_refuse_any_reparse_ancestor`, `LoungeServerTests.test_p_read_only_rows_history_settings_archive_and_reconnect_confirmation_over_http` |
| AC-13·02 | `CommandContractTests.test_s02_and_d02_exit_status_through_the_real_entry_point`, `NotifyFlowTests.test_n14_command_display_columns`(종료 상태 대조 추가), `NotifyDictionaryTests.test_n9b_file_record_never_stores_the_diagnostic_id` |

## 페이지 별도 확인 (오프라인 suite 밖)

2026-12-06, Node v26.13.0에서 실제 `src/baton/static/lounge.js`를 `lounge.html`의 id로 만든 최소 DOM과 시험이 정한 fetch 응답(합성 프로젝트 3행)으로 실행했다. 실행 도구는 작업 워커 임시 폴더에 두었고 저장소에 넣지 않았다. 15개 확인 모두 통과: 입장 뒤 상단 이름·경로, 행별 버튼(재연결 필요 `기록 보기·다시 연결·보관`, 활성 `선택·기록 보기`, 보관됨 `기록 보기`)과 짧은 ID 구별, 읽기 전용 기록 패널(설정·원본 없음), 보관 행 기록, 불일치 확인 상자 표시, 취소 시 요청 0, 확인 시 `confirm: true`, 보관 요청, `이 탭 연결 끝내기` 뒤 보호 값 0·증명 삭제·추가 요청 0, 401 뒤 같은 정리, 실패한 교환 뒤 `/api/session` 외 요청 0, 토큰 없는 같은 탭 복원 동작. 실제 브라우저 관측(O4)은 단위 4 별도 증거로 남는다.

## 검증 결과

환경: 이 checkout에는 `.venv`가 없어 `E:/baton_ai/.venv` 인터프리터(Python 3.12.16)로 `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`을 두고 실행했다. 모델·GMS·외부 네트워크(루프백 제외)·설치 호출 0회, 원격 Git 0회, 커밋 0회. Windows 권한 시험은 시험이 만든 임시 폴더에만 했다.

| 단계 | 명령 | 결과 |
| --- | --- | --- |
| V1 | `python -X utf8 -m unittest tests.test_lounge_launcher tests.test_lounge_notify tests.test_lounge_session tests.test_lounge_projects tests.test_lounge_server` | V2 실행에 포함된 5개 라운지 모듈 125건(1회차 99건 + 26건). 실패·오류·건너뜀·expected failure 0. 개별 모듈 실행에서도 ResourceWarning 출력 없음 |
| V2 | V1 + `tests.test_credential_server tests.test_credential_regressions tests.test_managed_harness tests.test_setup_docs tests.test_sdd` | 최종 파일에서 한 번에 245건 실행(2026-12-06T10:56:27Z–10:59:06Z, 158.6초), OK. 실패·오류·건너뜀·expected failure 0, ResourceWarning 출력 없음 |
| V2 | `python -X utf8 scripts/check_sdd.py --base cac2064912ee410f0c821a111fe83c25468bd51b` | PASS (changed_paths 19, documents 77, features 16, tasks 30, acs 94, provider_calls 0) |
| 반복 | `StartupRaceTests` 10회, `LauncherProcessTests`+`RelativeHomeProcessTests` 3회 | 경합 8건 묶음 10회 모두 OK, 실제 프로세스 8건 묶음 3회 모두 OK. 재시도 창 0의 음성 대조에서 겹침 2건만 진단과 같은 순서로 실패 |
| V3 | `scripts/verify_environment.py` | 미실행(코디네이터 몫) |

## 남은 사항

1. **원래 V3 원인 미확정**은 그대로다. 이번 수정은 진단으로 확인한 두 겹침을 막고 실패 증거를 남기게 할 뿐이다.
2. **M1 재관측 안 함.** 실행기 변경(폴더 보호, 명령 종료 상태)이 M1 경로(`launch.lock` 사용 중 첫 알림·다시 시도·취소)의 알림·버튼·종료 코드 11은 바꾸지 않는다. 같은 경로를 I1이 파일 알림으로 다시 확인했다. 실제 대화 상자 관측은 사용자 바탕 화면에 창을 띄우므로 이 워커는 하지 않았다.
3. **권한의 남은 한계.** 이미 있던 파일에 명시 ACE가 있으면 폴더 보호 뒤에도 그 ACE는 남는다(상속 ACE만 정리). 상위 `BATON_HOME` 폴더 권한은 바꾸지 않으므로 상위 폴더에 쓸 수 있는 다른 사용자가 `lounge` 폴더를 바꿔치기하는 경우는 다음 시작의 검증에서 거절된다(소유자 불일치). 관리자·SYSTEM은 위협 범위 밖이다. 관리자 권한(Administrators 기본 소유자) 실행에서는 폴더 소유자를 사용자로 바꾼다. 이 경로는 실제 GitHub Windows 실행기 V3에서 확인해야 한다.
4. **실제 브라우저 관측(O4)**, 고정 후보의 Codex 독립 검토, 공식 순차 V3, 단위 2–4 범위는 이 Task 밖이다.
5. 부모 Task 미해결 4의 `lounge_not_running` 종료 코드 17 설명은 이 Task의 지적 8 결정(stop=0, recover=17)으로 대체된다.

## 후보 e813973a 독립 검토와 후속 정정

Claude가 작성한 첫 정정 후보 `e813973aff6c068efdd9a4f12d80588f3954f1df`의 공식 Windows V3는 1022/1022, M1은 PASS였다. 같은 후보의 Codex 독립 검토 `msg_3d9b3f908389`는 FAIL이었다. 지적 10은 이 기준점에서 해소되었으며 남은 1–9의 재현, Codex 작성분과 후보별 검증 대기는 [단위 1 재정정 Task](task-lounge-web-unit1-fix-002.md)에 기록한다.
