# TASK-LOUNGE-WEB-UNIT1-001 · Windows 바로가기와 로컬 라운지

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT1-001"
status = "in_progress"
owner = "라운지 코디네이터 / 작성 및 독립 검토 워커"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
scope = ["SETUP.md", "src/baton/__main__.py", "src/baton/lounge_launcher.py", "src/baton/lounge_notify.py", "src/baton/lounge_session.py", "src/baton/lounge_server.py", "src/baton/lounge_projects.py", "src/baton/static/lounge.html", "src/baton/static/lounge.js", "src/baton/static/lounge.css", "tests/test_lounge_launcher.py", "tests/test_lounge_notify.py", "tests/test_lounge_session.py", "tests/test_lounge_server.py", "tests/test_lounge_projects.py", "docs/tasks/task-lounge-web-unit1-001.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
design_base = "d346ccd9125f7218aa937738bce9057de286e8fa"
base = "6293f560d2870cf39221ce3141f8b5cdabf7fbb2"
implementation_acs = ["LOUNGE-WEB-001-AC-01", "LOUNGE-WEB-001-AC-02", "LOUNGE-WEB-001-AC-03", "LOUNGE-WEB-001-AC-04", "LOUNGE-WEB-001-AC-13"]
```

## G0 근거

사용자는 개정 8을 승인하고 K2/K3 정정·Codex 재검토 후 단위 1 착수를 지시했다. 개정 8 후보 cff836c8의 마지막 지적 8건에 대한 검토는 PASS(msg_ee4634181f34)였다. 누적 검토(msg_0fda0fb4a652)의 남은 F3/B2 한 건은 정정 후보 d346ccd9에서 Codex PASS(msg_90d72520ed24, 차단 0건)를 받았다. 같은 정정 후보의 공식 Windows V3는 897건 실행, 실패·오류·건너뜀 0건이다. 영수증 SHA256 D0E76D3136CE79DF59CCF66FBD1273B4002C4E7C95AC3614BF52F7AC963E7273. 기존 기본 수신의 크기 오류로 정정 Task의 관리 상태는 REVIEW_REQUIRED이며 원본 검토 영수증은 별도로 보존했다.

## 구현과 검증

L3 Route A. [Plan 단위 1](../plans/lounge-web-mvp.md)의 K/L/A/P/S/N/I 사례와 M1을 따른다. 시작 base는 G0 전환 커밋 `6293f560`이다. Windows 바로가기 시험은 임시 사용자 폴더에서만 했다.

### G1 1회차 작성 (2026-12-06, Claude 작성 워커, Orca `task_99d9c915be1d`)

배정 지시에 따라 작업 트리 변경만 남기고 **커밋하지 않았다**. 후보 SHA는 코디네이터가 고정한다. 독립 검토와 G1 판정은 대기다.

| 경로 | 내용 |
| --- | --- |
| `src/baton/lounge_launcher.py` | 실행기와 `stop`·`restart`·`recover`·`recover --confirm`. `launch.lock`·`server.lock` OS 바이트 잠금, `instance.json` 판독, O/S/D/C 행 판정, 진단 식별자, 소유권 검증 핸들 종료, 아이콘·콘솔·창 없는 관리 열 표시, `launcher.log`, `shortcut`·`--print-launcher`(PowerShell `WScript.Shell`, 값은 환경 변수로만 전달). 시계·서버 클라이언트·시작기·브라우저·프로세스 표는 어댑터 |
| `src/baton/lounge_notify.py` | AC-13 첫 알림 7·결과 알림 9·명령 결과 11 사전, 원인 자리, 버튼·반환값 해석, `MessageBoxW`·표준 오류·`BATON_LOUNGE_NOTIFY=file:` 기록, 이름 있는 뮤텍스 중복 억제, `launcher-last.json`, 코드별 종료 코드 |
| `src/baton/lounge_session.py` | 입장 토큰(60초·1회·미사용 4개), 세션별 쿠키 이름, 인스턴스 표지 증명(해시만 보관), D3 판정 순서, 유휴 30분·절대 12시간, 세션 8개 LRU, 끝난 기록 32개, 모르는 쿠키 16개 만료, 확인 토큰(5분·1회) |
| `src/baton/lounge_server.py` | `--serve` 서버. 바인딩 전 `server.lock`, `starting`→`ready`→`stopping` 기록, `startup-error.json` 고정 코드, 정확한 Host(421)·보안 헤더·16 KiB 상한·무반사, 실행기 전용·세션 교환·읽기·쓰기 경로, 금고 경로 404, 화면 `라운지 종료`와 nonce 결속 `/api/shutdown` |
| `src/baton/lounge_projects.py` | `lounge.sqlite3`(BEGIN IMMEDIATE, 행 revision). 무작위 영구 ID, 정규화 경로·파일 시스템 식별자·`--git-dir`/`--git-common-dir`, 경로 재사용·이동·식별 불가, 재연결, `project_not_active`, 설정·마지막 선택, 요청 이력(읽기 전용), 폴더 찾아보기 |
| `src/baton/static/lounge.*` | 주소의 입장 토큰 제거 후 교환, 증명은 `sessionStorage`, 401이면 "아이콘으로 다시 열기"만 표시. 프로젝트 목록·등록·찾아보기·기본 폴더·선택(상단 이름과 실제 경로)·재연결·`이 탭 연결 끝내기`·`라운지 종료` |
| `src/baton/__main__.py` | `lounge` 분기와 도움말 한 줄 |
| `SETUP.md` | 7절 "라운지 준비"(Python·BATON 위치, 구독 CLI 하나, 공급자 로그인은 사용자, 바로가기, 열림 확인, 자동 입장). 1–6절 불변 |

### AC와 실제 시험 심볼

모든 시험은 `tests/` 아래 다섯 파일에 있다. 클래스 이름은 파일별로 `LauncherFakeTests`·`LauncherProcessTests`·`ShortcutTests`(launcher), `NotifyDictionaryTests`·`NotifyFlowTests`(notify), `SessionDecisionTests`(session), `ProjectRegistryTests`(projects), `LoungeServerTests`(server)다.

| AC | 사례 | 시험 심볼 |
| --- | --- | --- |
| AC-01 | K1, K4, K5, K6 | `ShortcutTests.test_k1_shortcut_targets_dedicated_pythonw_with_lounge_arguments`, `test_k4_existing_shortcut_is_preserved_unless_replaced`, `test_k5_interpreter_without_baton_creates_nothing`, `test_k6_print_launcher_outputs_the_same_target_without_writing` |
| AC-01·02 | K2(정정본), K3(정정본), K7 | `ShortcutTests.test_k2_k7_shortcut_target_runs_one_server_from_the_dedicated_venv`, `test_k3_active_competing_venv_does_not_change_the_interpreter` |
| AC-01·13 | I0–I4 | `ShortcutTests.test_i0_shortcut_inherits_the_test_environment`, `test_i1_real_shortcut_while_launch_lock_is_busy`, `test_i2_real_shortcut_while_server_is_starting`, `test_i3_real_shortcut_with_unusable_data_home`, `test_i4_real_shortcut_opens_one_ready_server` |
| AC-02 | L1–L3, L6, L7, L9, L12 (실제 프로세스) | `LauncherProcessTests.test_l1_…`, `test_l2_…`, `test_l3_…`, `test_l6_…`, `test_l7_…`, `test_l9_…`, `test_l12_unresponsive_recovery_terminates_only_the_verified_server` |
| AC-02 | L4, L5, L13–L24, L26(a·n·b·c·d–m), L27(a–g), L27(h), L28, L28b (가짜 어댑터) | `LauncherFakeTests.test_l4_…` ~ `test_l28b_replacement_still_starting_after_restart` (위 목록의 22개 메서드) |
| AC-02·04 | L8, L10, L11, L25 | `SessionDecisionTests.test_a12_l8_launch_tokens_are_single_use_and_short_lived`, `LoungeServerTests.test_l10_screen_stop_needs_proof_and_keeps_tasks`, `test_l11_restart_invalidates_every_session_and_keeps_tasks_and_ledger`, `test_l25_shutdown_is_bound_to_the_current_nonce` |
| AC-03 | P1–P12, 찾아보기 | `ProjectRegistryTests.test_p1_…` ~ `test_p12_missing_source_repository_is_shown_not_resent`, `test_browse_lists_names_only_and_never_follows_links`, `LoungeServerTests.test_minimum_flow_register_select_and_restore` |
| AC-04 | A1–A20 (판정 함수) | `SessionDecisionTests.test_a1_a2_a4_…`, `test_a5_…` ~ `test_a20_…`, `test_proofs_have_the_instance_tag_and_are_stored_only_as_hashes` |
| AC-04 | A3, A12·A16(HTTP), A14(HTTP), A17, A20(HTTP), S1–S5 | `LoungeServerTests.test_a3_…`, `test_a12_a16_tokens_and_launcher_only_routes_over_http`, `test_a14_cookie_only_calls_never_return_a_proof`, `test_a17_options_never_grants_cors`, `test_a20_exchange_cookie_names_and_cleanup_over_http`, `test_s1_…` ~ `test_s5_…` |
| AC-13 | N1–N14, N13b | `NotifyDictionaryTests.test_n1_…`, `test_n2_phrases_match_the_spec_tables_exactly`(Spec 세 표와 문자 단위 대조), `test_n4_…`, `test_n9_…`, `test_n11_…`, `NotifyFlowTests.test_n3_…`, `test_n5_…`, `test_n6_…`, `test_n7_…`, `test_n8_…`, `test_n10_…`, `test_n12_…`, `test_n13_matrix_rows_cover_every_phrase_both_ways`, `test_n13b_…`, `test_n14_command_display_columns` |

N13·N14는 O01–O09·S01–S08·D01–D06·C01–C06을 가짜 상태 어댑터로 모두 실행해 실제로 나온 (호출, 코드, 단계)를 세 사전과 양방향 대조한다. 손으로 쓴 코드 목록과 비교하지 않는다.

### 검증 결과

환경: 이 checkout에는 `.venv`가 없어 Python 3.12.16(`E:/baton_ai/.venv` 인터프리터)으로 `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`을 두고 실행했다. 실제 프로세스 사례의 실행기·서버는 기본 인터프리터(`sys._base_executable`)로 띄운다. 모델·GMS·네트워크(루프백 제외)·설치 호출 0회, 원격 Git 0회, 커밋 0회.

| 단계 | 명령 | 결과 |
| --- | --- | --- |
| V1 | `python -X utf8 -m unittest tests.test_lounge_launcher tests.test_lounge_notify tests.test_lounge_session tests.test_lounge_projects tests.test_lounge_server` | 99건 실행, 실패·오류·건너뜀·expected failure 0 (81.5초) |
| V2 | V1 + `tests.test_credential_server tests.test_credential_regressions tests.test_managed_harness tests.test_setup_docs tests.test_sdd` | 두 번 나눠 실행: V1 + credential·managed·setup_docs 묶음 180건(130.2초), `tests.test_sdd` 39건. 모두 실패·오류·건너뜀·expected failure 0 |
| V2 | `python -X utf8 scripts/check_sdd.py --base 6293f560d2870cf39221ce3141f8b5cdabf7fbb2` | PASS (changed_paths 18, documents 76, features 16, provider_calls 0) |
| V1 부분 재실행 | V2 뒤 `check_baton_import`에 `-B`를 더함(`-I`가 `PYTHONDONTWRITEBYTECODE`를 무시해 `src/baton/__pycache__`를 쓰던 문제). `tests.test_lounge_launcher.ShortcutTests` | 11건 통과, 작업 트리에 바이트코드 없음 |
| V3 | `scripts/verify_environment.py` | 미실행(G4 대상) |

### K7 관측값 (K2 실행, 2026-12-06)

K1이 COM으로 다시 읽은 대상은 임시 폴더 `…\전용 환경 폴더\라운지 venv\Scripts\pythonw.exe`, 인자 `-m baton lounge`였다. 실행기 `Popen().pid`(launcher.log의 `launcher_child_pid`)는 5104, `instance.json`의 `server_pid`는 13284로 **서로 달랐다**(venv 리디렉터). 서버의 OS 보고 이미지는 기본 인터프리터 `…\cpython-3.12.16-windows-x86_64-none\pythonw.exe`이고 `server_image`·`server_created`와 일치했다. `.pth` 관측기의 두 실행기와 서버 PID 기록은 모두 K1 venv 루트를 `sys.prefix`로 보고했다.

### M1 별도 관측 (오프라인 suite 밖)

2026-12-06, 임시 폴더 `lounge-m1-*\임시 사용자\바탕 화면\BATON 라운지.lnk`(전용 임시 venv `pythonw.exe`, `-m baton lounge`, COM 재조회 일치)를 `BATON_LOUNGE_NOTIFY` 없이 `os.startfile`로 열었다. 관측자는 `launch.lock`을 쥔 채 Win32(`FindWindowW`·`EnumChildWindows`·`BM_CLICK`)로 실제 대화 상자를 읽고 눌렀다. 사람의 눈으로 본 확인이 아니라 Win32 자동 관측이다. 관측 뒤 임시 폴더를 지웠다.

| 단계 | 관측 |
| --- | --- |
| 첫 알림 | 10.2초 뒤 `#32770` 창. 제목 `BATON 라운지를 여는 중`, 본문 `다시 시도는 한 번 더 확인하고, 취소는 닫습니다. 다른 실행 창이 라운지를 여는 중입니다.` 버튼 `다시 시도(&R)`(4)·`취소`(2) |
| 취소 | 실행기 종료(종료 코드 11 = `lounge_launch_busy`), 추가 대화 상자 없음 |
| 다시 시도(잠금 유지) | 같은 실행기 PID에서 결과 알림. 제목 동일, 본문 `아직 다른 실행 창이 라운지를 여는 중입니다. 잠시 뒤 아이콘을 다시 누르세요.` 버튼 `확인` 하나. 확인 뒤 종료 코드 11 |
| 기록 | `launcher.log`에 `first`, `first`, `final` 세 줄(`launcher_child_pid` null). 서버 시작 0 |

### 미해결 관찰과 편차

1. **traceability 미등록.** G1 게이트는 features에 AC-01~04·13과 실제 symbol 등록을 요구한다. 그러나 `scripts/check_sdd.py`는 feature의 Spec 제목(REQ-01~04, AC-01~13) 전체 등록과 AC마다 시험 1개 이상을 요구한다(`UNREGISTERED_REQUIREMENT_OR_AC`). 단위 2–4의 AC-05~12에는 시험이 없어 LOUNGE-WEB-001 feature를 지금 등록할 수 없다. `docs/sdd/traceability.json`은 바꾸지 않았고 AC↔시험 대응은 이 문서의 표가 정본이다. 부분 등록 허용은 검사기·정책 변경이라 이 Task 범위 밖이며 코디네이터 결정이 필요하다.
2. **`BATON_HOME/lounge/` ACL.** ADR D2의 "현재 사용자만 읽도록"은 별도 ACL을 설정하지 않고 사용자 프로필(`%LOCALAPPDATA%`)의 상속 ACL에 맡겼다. 표준 라이브러리만으로 ACL을 좁히는 구현과 시험은 없다.
3. **시험 연결점 추가.** `BATON_LOUNGE_BROWSER=file:<절대 경로>`(K2·I4·L1·L3에서 같은 포트·새 토큰 관측)는 URL 접두사·토큰 길이·토큰 SHA-256 앞 8자만 기록하며 토큰 자체는 쓰지 않는다. `fail`은 브라우저 실패를 흉내 낸다. Spec은 `none`만 명시한다.
4. **정하지 않았던 값.** `launch.lock` 대기 상한은 O7에 없어 10초로 두었다(I1·M1의 첫 알림이 약 10초 뒤). 종료 코드: `opened`·`lounge_stopped` 0, `lounge_unavailable` 10, `lounge_launch_busy` 11, `lounge_owner_unverified` 12, `lounge_starting` 13, `lounge_stopping` 14, `lounge_unresponsive` 15, `lounge_browser_failed` 16, `lounge_not_running` 17, `lounge_stop_timeout` 18, `lounge_recovery_skipped` 19, `lounge_recovery_failed` 20, `lounge_already_running` 21, 바로가기 오류 30–34. `lounge_not_running`은 stop에서 성공 출력이지만 코드별 고정값 원칙에 따라 17이다.
5. **`--print-launcher`의 파이프 출력**은 Python 기본 규칙대로 콘솔 코드 페이지로 인코딩된다. K6은 `PYTHONIOENCODING=utf-8`로 읽는다.
6. **C02 판정.** 동의 뒤 대상이 바뀌었거나 회복된 경우의 "판정 1회"는 다시 얻은 `launch.lock` 아래에서 같은 O행 판정을 한 번 한다. `opened`가 아니면 모두 `lounge_recovery_skipped`다.
7. **아직 하지 않은 것.** 분리된 독립 검토, 후보 SHA 고정과 로컬 커밋, V3, 실제 브라우저 관측(O4, 단위 4). 단위 2–4 범위(라운지 AI·요청 실행)는 구현하지 않았다.

### G1 1회차 후보 결과와 후속 정정 (2026-12-06)

1회차 작성분은 후보 `cac2064912ee410f0c821a111fe83c25468bd51b`로 고정되었다. 그 후보의 공식 Windows V3(996건)는 L1 첫 실행기 종료 코드 10으로 실패 1건이었고, 관리 검증은 L2·L7 실패였다. 원래 V3의 정확한 원인은 미확정이다. 별도 Codex 정정 검토는 지적 10건을 냈고, R1 진단은 첫 실행 겹침 두 가지(잠금 관측, 기록 판독)를 제어 재현했다. 위 기록과 표는 당시 그대로 보존한다. 지적·경합별 수정, 더한 시험 심볼, G1 추적 결정은 [TASK-LOUNGE-WEB-UNIT1-FIX-001](task-lounge-web-unit1-fix-001.md)에 있다.

## 후보 e813973a 독립 검토와 후속 정정

Claude가 작성한 첫 정정 후보 `e813973aff6c068efdd9a4f12d80588f3954f1df`의 공식 Windows V3는 1022/1022, M1은 PASS였다. 같은 후보의 Codex 독립 검토 `msg_3d9b3f908389`는 FAIL이었다. 지적 10은 이 기준점에서 해소되었으며 남은 1–9의 재현, Codex 작성분과 후보별 검증 대기는 [단위 1 재정정 Task](task-lounge-web-unit1-fix-002.md)에 기록한다.

## 후보 89e5f869의 독립 검토와 후속 정정

기준 후보 `89e5f8694573db8704c5fb06034bd98ee1a8ed8c`의 공식 Windows V3 1031건과 M1은 통과했다. 같은 후보의 독립 Codex 검토 `msg_c50e04a94837`은 FAIL이었다. 이 실행 결과는 해당 SHA의 증거다. [후속 정정 Task](task-lounge-web-unit1-fix-003.md)에 지적 7건의 재현·수정·검증을 기록한다.

## 후보 875eecd0의 독립 검토와 후속 정정

독립 검토 `msg_eefe9cc10b1d`는 FAIL이다. [FIX-004](task-lounge-web-unit1-fix-004.md)는 다섯 지적 중 네 건을 정정하고 구형 probe 경합에 대한 결정을 요청했다. 작성 V2는 270/270 통과했다.

후속 [버전 결정 Task](task-lounge-web-unit1-version-001.md)는 `d2eb00ce` 위에 같은 버전의 실행기·서버만 지원하는 개정 9를 기록한다. 네 정정의 독립 Codex 검토, 해당 최종 후보의 같은 버전 대조·Windows V3·실제 바로가기 M1이 남아 있어 G1은 판정 대기다.
