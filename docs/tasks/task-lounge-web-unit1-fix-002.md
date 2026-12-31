# TASK-LOUNGE-WEB-UNIT1-FIX-002 · 단위 1 독립 검토 후속 정정

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT1-FIX-002"
status = "in_progress"
owner = "라운지 코디네이터 / 이번 작성 Codex · 별도 독립 검토 Codex"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
parent = "docs/tasks/task-lounge-web-unit1-fix-001.md"
base = "e813973aff6c068efdd9a4f12d80588f3954f1df"
scope = ["src/baton/lounge_launcher.py", "src/baton/lounge_notify.py", "src/baton/lounge_projects.py", "src/baton/lounge_server.py", "src/baton/lounge_session.py", "src/baton/static/lounge.js", "tests/test_lounge_launcher.py", "tests/test_lounge_projects.py", "tests/test_lounge_server.py", "tests/test_lounge_session.py", "docs/tasks/current.md", "docs/tasks/task-lounge-web-unit1-001.md", "docs/tasks/task-lounge-web-unit1-fix-001.md", "docs/tasks/task-lounge-web-unit1-fix-002.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
implementation_acs = ["LOUNGE-WEB-001-AC-01", "LOUNGE-WEB-001-AC-02", "LOUNGE-WEB-001-AC-03", "LOUNGE-WEB-001-AC-04", "LOUNGE-WEB-001-AC-13"]
```

## Route

L3 Route A. 승인된 [Spec 개정 8](../specs/lounge-web-001.md), [Plan](../plans/lounge-web-mvp.md), [ADR](../adr/adr-lounge-web-001.md)에 따른다. 사용자가 승인한 단위 1 정정의 작성 1회, 누적 3시간 한도이며 작성 배정은 `task_1c6c83182e49`이다.

[첫 정정](task-lounge-web-unit1-fix-001.md)은 Claude 작성분이다. 그 고정 후보 `e813973a`(tree `3802a4ef`)의 공식 Windows V3는 1022/1022, 같은 후보의 M1은 PASS였다. M1 영수증은 인접 검증 checkout의 `.local_runtime/fix-v3/m1.json`이다. 독립 Codex 검토 `msg_3d9b3f908389`는 FAIL이며 이번 작성 범위는 잔여 지적 1–9이다. 지적 10은 기준 후보에서 해소됐다. 앞선 후보 `cac20649`의 L1 종료 코드 10과 관리 검증 L2·L7 실패의 원래 원인은 미확정이다.

### 재계획 판단

코디네이터가 배정한 정정 범위에서 파일 접근, 선출, 식별, 세션 및 시험 소유권을 정상 진입점으로 재확인했다. 네 단위와 승인된 계약을 유지한다. 작성 결과로 독립 검토의 FAIL을 덮어쓰지 않는다.

## 지적별 회귀

아래 아홉 시험은 각 수정 전 원래 동작에서 실패했고 수정 후 개별 또는 모듈 실행에서 통과했다. 6번의 타임아웃은 가짜 프로세스로 먼저 확인했고, fixture 정리를 고친 뒤에만 실제 분리 프로세스 시험을 실행했다.

| 지적 · AC | 수정 전 관측 → 적용한 변경 | 회귀 시험 · 작성 검증 결과 |
| --- | --- | --- |
| 1 · 04 | 공유 가능한 기존 기록을 둔 실행기가 홈을 허용했다. 유지된 기록·DB와 부속 파일·임시본을 검사한다. Windows 소유자, 허용 대상, 유효 전체 권한과 폴더의 파일·하위 폴더 상속을 확인한다. 서버와 알림은 새 전용 임시 파일을 확인한 뒤에만 쓰고 게시한다. 불합격 ACL은 메모리의 합성 보안 설명자로 검사했다. | `PrivateHomeTests.test_existing_and_replacement_files_require_effective_private_access` |
| 2 · 02 | 다른 서버가 짧은 재시도 창 안에서 정지하면 패자가 바인딩하고 0으로 끝났다. Windows 서버끼리는 같은 server.lock의 별도 바이트에서 단 한 번 선출한다. 승자만 실행기가 관측하는 바이트를 기다린다. | `StartupRaceTests.test_losing_contender_cannot_bind_when_owner_stops_during_probe_window`, 같은 클래스의 겹침·직렬 대조, 실제 L7 |
| 3 · 03 | 같은 경로에 다른 저장소를 확인 재연결하면 과거 요청과 구형 행까지 새 저장소에서 관측된 것으로 표시했다. 제출 거래에서 파일 시스템 식별자를 고정하고 이력에서 요청별 경로·식별자를 대조한다. 이전 스키마 이관은 식별자를 비워 두고 마지막 관측값을 보존한다. | `LoungeServerTests.test_history_keeps_submission_identity_after_confirmed_same_path_reconnect` |
| 4 · 03 | 동일한 미확인 식별로 재연결하자 행이 active가 됐다. 미확인 행은 읽기 전용으로 유지하고 새로 읽힌 식별자의 연결은 확인을 거친다. 보관은 쓰기 거래 안에서 현재 경로를 먼저 관측한다. | `ProjectRegistryTests.test_unresolved_reconnect_and_archive_without_refresh` |
| 5 · 04 | 절대 만료 탭의 마지막 사용 시각이 더 최근이면 유효 탭을 퇴출했다. 교환 잠금 안에서 유휴·절대 만료를 먼저 적용하고 남은 유효 세션에만 LRU를 적용한다. | `SessionDecisionTests.test_exchange_prunes_absolutely_expired_recently_used_tab_before_lru`, 기존 A6·A18 동시 교환 |
| 6 · 02 | K2/K3 타임아웃 뒤 소유한 실행기 핸들의 정리가 호출되지 않았다. 시험이 실행 전에 임시 등록소와 정리를 준비한다. 각 fixture 인터프리터가 제품 코드 전에 자기 생성 시각·이미지를 등록한다. 정리가 등록을 닫고 이미 등록한 프로세스만 같은 핸들에서 검증·종료한다. 늦게 뜬 I4나 L12 자식은 등록이 닫혔으면 즉시 끝난다. | `CleanupOwnershipTests.test_timeout_retains_shortcut_launcher_before_wait_and_seals_late_arrivals`, 같은 클래스의 식별 변경 대조, 실제 K2/K3·I4·L12 |
| 7 · 03 | 확인 화면에 대상 ID·경로가 없었다. 확인에 행 ID·이름·기존 경로·목적지를 표시하고 입력 변경, 행 전환, 취소 때 이전 대상과 늦은 응답을 무효화한다. | `LoungePageTests.test_confirmation_tracks_visible_project_destination_edit_selection_and_cancel` |
| 8 · 04 | 복원 탭에서 401 본문 읽기에 들어간 채 연결이 유지됐다. 401 또는 명시적 세션 끝내기·라운지 종료의 성공 헤더에서 바로 종료하고 진행 중인 응답의 본문 처리 후에도 종료 여부를 확인한다. 보호 값·증명을 비우고 다음 보호 요청을 차단한다. | `LoungePageTests.test_restored_tab_stops_on_401_headers_and_discards_delayed_bodies` |
| 9 · 02 | 정상 one-shot 실행기 반환 때 살아 있는 하위 서버의 Popen 소멸 경고가 발생했다. 분리 프로세스의 wait 소유권은 데몬 스레드가 갖는다. 실행기는 서버를 계속 실행한 채 독립적으로 끝나고, 장수 프로세스에서는 스레드가 종료 상태를 회수한다. | `LauncherProcessTests.test_one_shot_main_releases_live_child_without_resource_warning` |

## G1 AC 추적

[단위 1의 기존 시험 대응](task-lounge-web-unit1-001.md)과 [첫 정정의 추가 대응](task-lounge-web-unit1-fix-001.md)을 보존한다. AC-01은 `ShortcutTests.test_k1_shortcut_targets_dedicated_pythonw_with_lounge_arguments`·K2/K3·I4, AC-02는 2·6·9, AC-03은 3·4·7, AC-04는 1·5·8, AC-13은 `NotifyFlowTests.test_n14_command_display_columns`·M1으로 추적한다. 후보별 M1은 별도 증거다.

## 검증 및 인계

로컬 작성 검사는 이 checkout의 `src`를 PYTHONPATH 선두에 두고 PYTHONDONTWRITEBYTECODE=1로 수행했다. 전용 .venv가 없어 첫 정정과 같은 E:/baton_ai/.venv의 Python을 사용했다. UI 시험은 Node에서 배포 JS를 읽고 실제 HTML ID, 시험 DOM과 지연 가능한 합성 fetch 응답으로 핸들러를 실행한다.

| 단계 | 범위와 결과 |
| --- | --- |
| 수정 전 | 1·2·5·6·7·8 합성/로컬 시험 6건에서 각각 단언 실패. 6 정정 뒤 실제 one-shot의 9, HTTP 이력의 3, 미확인 재연결의 4에서도 단언 실패. 8의 추가 대조에서는 명시적 종료의 성공 헤더 뒤에도 본문을 기다렸다. |
| V2 | `python -B -X utf8 -m unittest tests.test_lounge_launcher tests.test_lounge_notify tests.test_lounge_session tests.test_lounge_projects tests.test_lounge_server tests.test_credential_server tests.test_credential_regressions tests.test_managed_harness tests.test_setup_docs tests.test_sdd`. 첫 정정과 같은 10개 영향 모듈 전체. 254건 통과, 실패·오류·건너뜀·예상 실패 0. UI 두 건은 Node v26.13.0에서 실행했다. |
| SDD | `python -B -X utf8 -m unittest tests.test_sdd` 39건 통과. `python -B -X utf8 scripts/check_sdd.py --base e813973aff6c068efdd9a4f12d80588f3954f1df` PASS. 변경 경로 15, 문서 78, Task 31, feature 16, AC 94, provider_calls 0. |
| 범위 | 이 Task의 scope 15개 경로(제품 6, 시험 4, Task·등록 5). 후보 고정 전 작업 트리에서 수행한 로컬 영향 검증이다. CBM이나 원격 CI 증거를 재사용하지 않았다. |

중간 134건 모듈 실행에서 보관 거래 시험의 경쟁 연결이 열려 임시 폴더 정리 오류 1건이 있었다. 연결을 명시적으로 닫은 뒤 같은 시험과 V2가 통과했다. 당시 생성된 `%TEMP%/lounge-projects-2yq1vqvq`의 수동 정리는 명령 정책에서 차단되어 잔여 시험 폴더로 남겼다.

고정 후보와 별도 Codex 독립 검토, 후보별 M1 및 공식 순차 Windows V3는 코디네이터가 담당한다. 현재 작성 검증은 일반 사용자 Windows와 합성 ACL 메타데이터를 대상으로 했다. 관리자 토큰에서의 실행, 원격 CI, 실제 브라우저 O4(단위 4)는 이번 증거 범위 밖이다. G1 출시·통합 판정은 대기 중이다.

## 후보 89e5f869의 독립 검토와 후속 정정

기준 후보 `89e5f8694573db8704c5fb06034bd98ee1a8ed8c`의 공식 Windows V3 1031건과 M1은 통과했다. 같은 후보의 독립 Codex 검토 `msg_c50e04a94837`은 FAIL이었다. 이 실행 결과는 해당 SHA의 증거다. [후속 정정 Task](task-lounge-web-unit1-fix-003.md)에 지적 7건의 재현·수정·검증을 기록한다.
