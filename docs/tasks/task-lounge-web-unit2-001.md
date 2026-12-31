# TASK-LOUNGE-WEB-UNIT2-001 · 라운지 AI 연결·프로젝트 설정·baton-flow 설치 (Codex·Claude)

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT2-001"
status = "in_progress"
owner = "라운지 코디네이터 / 작성 워커 (Claude) / 별도 검토 워커"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
spec_revision = 12
fix_task = "docs/tasks/task-lounge-web-unit2-fix-001.md"
fix2_task = "docs/tasks/task-lounge-web-unit2-fix-002.md"
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
parent = "docs/tasks/task-lounge-web-mvp-001.md"
base = "d33f9b3b15f2fb56cb02c3a36d0da585bc3a2045"
scope = ["src/baton/lounge_setup.py", "src/baton/lounge_projects.py", "src/baton/lounge_server.py", "src/baton/static/lounge.html", "src/baton/static/lounge.css", "src/baton/static/lounge.js", "tests/test_lounge_setup.py", "tests/test_lounge_server.py", "tests/test_lounge_projects.py", "SETUP.md", "docs/specs/lounge-web-001.md", "docs/plans/lounge-web-mvp.md", "docs/adr/adr-lounge-web-001.md", "docs/tasks/task-lounge-web-unit2-001.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
implementation_acs = ["LOUNGE-WEB-001-AC-05", "LOUNGE-WEB-001-AC-06", "LOUNGE-WEB-001-AC-07"]
```

## Route와 G2 결정

L3 Route A. 시작 기준은 G1 대상 후보 `d33f9b3b15f2fb56cb02c3a36d0da585bc3a2045`(단위 1 버전 교체 문서 반영)다. G1 판정과 그 후보의 독립 검토·공식 Windows V3·M1은 [단위 1 Task](task-lounge-web-unit1-001.md)와 [버전 결정 Task](task-lounge-web-unit1-version-001.md)에서 추적하며 이 Task가 대신하지 않는다.

G2(단위 2 착수)에서 사용자는 라운지 AI를 **Codex와 Claude 둘 다** 지원하기로 정했다. 코디네이터가 Orca 배정 `task_4faa9daea85c`(dispatch `ctx_2f4fbf4fe854`)로 이 결정을 전달했다. 결정 원문 시각은 배정 시점(2026-12-07)으로 기록한다. 반영 위치는 Spec 개정 10 AC-05~07과 REQ-02의 "G2 다섯 정책", ADR O2·O3(닫힘)과 A10, Plan G2 행과 단위 2 절, SETUP 7절이다. 네 작업 단위 범위는 그대로다.

| 결정 | 정확한 값 |
| --- | --- |
| O2 상태 명령 | Codex CLI 0.174.0 `codex login status`, Claude Code 2.1.332 `claude auth status --json`. 고정 argv, 셸 없음, 10초 상한, 각 `--version`의 `N.N.N`만 기록 |
| O3 설치 항목 | `scripts/install_flow_skill.py`(배포본 `share/baton/scripts/`)를 `<python> install_flow_skill.py --host <codex 또는 claude> --destination <선택한 프로젝트 루트>`로만 실행. 대상 `.agents/skills/baton-flow`·`.claude/skills/baton-flow` |
| 프로젝트 쓰기 범위 | 선택한 활성 프로젝트의 정책 Markdown 한 개(`baton-policy` 블록이 있는 루트·`.baton/`·`docs/` 바로 아래 `*.md`), `baton-routing.md`, 승인한 호스트의 스킬 폴더 |
| 라운지 저장 | 정규화 관측만 `BATON_HOME/lounge/lounge.sqlite3`의 `provider_status`. 프로젝트 라우팅 설정과 분리 |

G2 다섯 정책(Spec REQ-02): ① 구독 전용, ② 원문 비보관, ③ 선택한 프로젝트의 두 문서만, ④ 호스트별 개별 승인과 1회 실행, ⑤ 실행 기계 분리(단위 3 미사용, 실행기 주입).

**정정(개정 11, [FIX-001](task-lounge-web-unit2-fix-001.md) F4):** 위 표와 "G2 다섯 정책" 가운데 사용자 G2 결정은 Codex·Claude 둘 다, 쓰기 범위(선택한 프로젝트의 정책 정본 한 곳·`baton-routing.md`·승인한 호스트 스킬 폴더), 기존 설치기와 두 대상뿐이다. 상태 명령·버전은 G2 배정 지시 값이고, 정책 블록 형식·찾는 위치·"다섯 정책" 묶음·`not_available` 대체·메모리 재생은 이 작성 1회차의 구현 선택이었다. 아래 1회차 기록은 당시 그대로 둔다.

### 재계획 판단

재계획 트리거 없음. 범위·AC·Route는 배정과 같고 새 의존성·검증 진입점 변경이 없다. 배정 지시의 다섯 정책 이름 "Roadmap/SDD/Review/Validator/Autopilot"은 SETUP 정본(`docs/setup-policies.md`, `tests.test_setup_docs`)의 Roadmap·SDD·Review·Validation·Checker와 다르다. 정본 이름으로 구현했고 코디네이터 확인 항목으로 남긴다.

## 구현 (작성 1회차, 2026-12-07, Claude 작성 워커)

배정 지시대로 작업 트리 변경만 남기고 커밋하지 않았다. 후보 고정·독립 검토·공식 V3·Git은 코디네이터 몫이다.

| 경로 | 내용 |
| --- | --- |
| `src/baton/lounge_setup.py` (신규) | 두 호스트 상태 해석(`parse_codex_status`·`parse_claude_status`)과 `observe_provider`. 정책 블록 탐색·해석·편집, 라우팅 `[active]` 편집과 임시 폴더 `routing.show` 검사, 원자적 쓰기. 신뢰 설치기 위치 확인·미리보기(`install_plan`, 설치기 자체의 `verify_source`)·고정 argv 실행·다시 읽기. AI 설정 요청 미리보기·실행기 주입. 승인 1회 실행 기록(`begin`·`finish`·`replay`) |
| `src/baton/lounge_server.py` | `GET /api/providers`, `POST /api/providers/<host>/refresh`, 프로젝트별 `setup`·`policy`·`routing`·`routing-preview`·`install-preview`·`ai-preview`(쓰기)와 `install`·`ai-request`(특권). 특권 판정에 확인 튜플 전달, 이미 쓴 승인의 결과 재생, `SetupError` 고정 코드 |
| `src/baton/lounge_projects.py` | `Registry.provider_status`·`record_provider_status`(라운지 설정 한 키) |
| `src/baton/static/lounge.{html,css,js}` | AI 연결 두 카드와 개별 다시 확인, 프로젝트 설정(정책 선택·라우팅·역할·다음 Task 미리보기·409 차이), 호스트별 설치 미리보기·승인 버튼(한 번 누르면 제거)·부분 결과·다시 미리보기, AI 설정 요청. 세션 끝·401이면 새 패널 값도 모두 지움 |
| `tests/test_lounge_setup.py` (신규) | 아래 AC 대응 21개 |
| `tests/test_lounge_server.py` | 시작 요청 목록에 `/api/providers` 추가(기존 사례 한 줄) |
| 문서 | Spec 개정 10, ADR O2·O3·A10, Plan G2·단위 2, SETUP 7절, 이 Task, [원 Task](task-lounge-web-mvp-001.md), [current](current.md), traceability 문서 목록 |

## AC ↔ 시험 대응 (두 호스트)

모두 `tests/test_lounge_setup.py`다. 서버 사례는 실제 루프백 서버(`port=0`)와 쿠키·Origin·증명을 보내는 HTTP 클라이언트, 임시 Git 저장소 두 개 이상을 쓴다. 화면 사례는 배포 `lounge.js`를 오프라인 DOM에서 실행한다.

| AC | 시험 symbol | Codex | Claude |
| --- | --- | --- | --- |
| AC-05 | `ProviderStatusTests.test_codex_and_claude_outputs_normalise_to_four_states` | 8행 | 11행 |
| AC-05 | `ProviderStatusTests.test_missing_timeout_and_failed_commands_never_report_subscription` | ✓ | ✓ |
| AC-05 | `ProviderStatusTests.test_observation_keeps_only_codes_time_command_and_version` | ✓ | ✓(버전 불일치) |
| AC-05 | `ProviderServerTests.test_both_hosts_side_by_side_mixed_states_independent_refresh_and_reconnect` | ✓ | ✓(재연결) |
| AC-05 | `ProviderServerTests.test_no_lounge_account_session_end_and_storage_keep_provider_login_separate` | ✓(API 키) | ✓ |
| AC-05·06 | `SetupPageTests.test_page_shows_both_hosts_and_refreshes_only_the_chosen_one` | ✓ | ✓ |
| AC-06 | `DocumentEditTests.test_policy_edit_changes_only_edited_values_and_keeps_unknown_values` | — | — |
| AC-06 | `DocumentEditTests.test_routing_active_edit_preserves_text_and_validates_with_routing_show` | ✓ | ✓ |
| AC-06 | `SettingsServerTests.test_policy_and_routing_save_only_two_documents_of_the_selected_project` | — | ✓(active) |
| AC-06 | `SettingsServerTests.test_missing_and_ambiguous_policy_sources_are_explicit_and_never_written` | — | — |
| AC-06 | `SettingsServerTests.test_external_edit_conflict_returns_409_differences_and_writes_nothing` | ✓ | ✓ |
| AC-06 | `SettingsServerTests.test_concurrent_saves_and_a_failed_replace_leave_one_consistent_document` | — | ✓ |
| AC-06 | `SettingsServerTests.test_inactive_and_other_projects_refuse_settings_and_routing_preview_uses_resolve` | ✓(resolve) | — |
| AC-06 | `SetupPageTests.test_page_policy_save_sends_only_changes_and_shows_conflict_differences` | — | — |
| AC-07 | `InstallServerTests.test_both_hosts_show_both_targets_approve_individually_with_partial_outcome_and_retry` | 성공 | 실패 뒤 재시도 성공 |
| AC-07 | `InstallServerTests.test_duplicate_stale_crossed_and_foreign_submissions_never_run_again` | 재전송 | 대상 변경·다른 호스트·프로젝트·세션 |
| AC-07 | `InstallServerTests.test_in_flight_duplicate_reports_in_progress_and_runs_once` | ✓ | — |
| AC-07 | `InstallServerTests.test_protected_install_needs_origin_proof_and_an_available_installer` | ✓ | ✓(설치기 없음) |
| AC-07 | `InstallServerTests.test_trusted_installer_subprocess_writes_only_each_host_target_of_a_disposable_repo` | 실제 설치기 | 실제 설치기 |
| AC-07 | `AiRequestServerTests.test_ai_request_needs_subscription_explicit_approval_fixed_permissions_and_reads_back` | 승인·실행 | 비구독 거절 |
| AC-07 | `SetupPageTests.test_page_installs_both_hosts_with_separate_approvals_and_partial_results` | 중복 클릭 1회 | 409 부분 결과 |

LOUNGE-WEB-001 feature의 traceability 등록은 G1 사용자 결정대로 미룬다. 이 Task는 문서 목록에만 추가했다. AC-08~12의 실제 시험(단위 3·4)이 생긴 뒤 AC-01~13 전체를 한 번 등록한다. 단위 1 AC의 대응은 단위 1 Task들에 그대로 있다.

## 독립 검토와 정정

작성 1회차 후보 `f172ed3a0f2fa8ae6b77b81aaa3754f5111c50b8`(tree `0d40063b`)의 Claude 독립 검토 `ctx_4d29bf0ec7b9`(`msg_fa024337db7e`)는 **FAIL**이다. 지적은 F1·F2(High), F3·F4(Medium), F5–F7(Low), F8·F9(Nit)이다. 검토자는 선택 시험 89건 통과와 SDD PASS를 함께 기록했다. 정정·지적별 처리·시험·증거는 [TASK-LOUNGE-WEB-UNIT2-FIX-001](task-lounge-web-unit2-fix-001.md)에 있다. 아래 AC↔시험 표와 검증은 1회차 기록이다. 정정 뒤 대응은 FIX-001 표를 따른다(`AiRequestServerTests`는 세 사례로 바뀌었다).

## 검증 (작성자)

이 checkout에는 전용 `.venv`가 없어 이전 단위와 같이 `E:/baton_ai/.venv/Scripts/python.exe`(Python 3.12.16)에 `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`, `-B -X utf8`로 실행했다. 실제 모델·provider·네트워크 호출과 실제 사용자 설치는 0이다. 실제 `codex`·`claude` CLI는 실행하지 않았다.

| 단계 | 명령 | 결과 |
| --- | --- | --- |
| V1 | `-m unittest tests.test_lounge_setup` | 21/21 통과, 실패·오류·skip 0 |
| V2 | `-m unittest tests.test_lounge_setup tests.test_lounge_server tests.test_lounge_projects tests.test_lounge_session tests.test_lounge_notify tests.test_lounge_launcher tests.test_routing tests.test_flow_skill tests.test_setup_docs tests.test_sdd` | 231/231 통과(150.8초), 실패·오류·skip 0. 최종 작업 트리 기준 |
| SDD | `scripts/check_sdd.py --base d33f9b3b15f2fb56cb02c3a36d0da585bc3a2045` | PASS. 변경 경로 16개(모두 scope 안), 문서 82개, Task 35개, feature 16개, AC 94개, 모델 호출 0 |

공식 순차 V3, 별도 검토자의 독립 검토, 원격 CI, 실제 브라우저·실제 CLI 관측은 실행하지 않았다(코디네이터 몫, 미실행이며 통과가 아니다).

## 가정과 남은 일

- 상태 명령 출력 형식은 G2에서 사용자가 정한 버전을 기준으로 한 해석이다. Codex는 상태 문장을 표준 오류에 쓰고, Claude는 `loggedIn`·`authMethod`·`apiProvider` 필드를 낸다고 가정했다. 에이전트는 실제 CLI를 실행해 대조하지 않았다(자격 상태 접근 금지). 사용자가 확인한 버전에서 실제 관측 증거가 필요하다. `authMethod: "oauth_token"` 같은 다른 구독 경로는 보수적으로 `unknown`이다.
- 정책 정본 블록 형식(`baton-policy` 주석과 `- Key: Value` 줄)은 이번 개정에서 정한 새 규약이다. 기존 프로젝트는 블록이 없어 "정책 정본 없음"으로 보인다. 블록 생성은 SETUP의 AI나 AI 설정 요청이 한다.
- AI 설정 요청의 실제 실행기는 구성하지 않았다. 기본은 `not_available`과 요청문 전달이며 실제 실행 연결은 단위 3 이후 사용자 결정이다.
- 승인 1회 실행 기록은 서버 메모리(최근 64개)다. 서버가 다시 시작되면 확인 토큰과 함께 사라져 새 미리보기가 필요하다. 미리보기마다 단위 1 `SessionStore`에 확인 토큰이 쌓이며 소모·만료 전에는 정리되지 않는다(단위 1 동작, 범위 밖).
- 설치 실행은 활성 확인 뒤 별도 프로세스로 하며, 그 사이 프로젝트를 옮기는 경합은 설치기의 링크·위치 검사에 기댄다. 외부 편집기의 해시 확인·교체 사이 쓰기는 막을 수 없고 교체 뒤 다시 읽은 해시가 다르면 `changed_after_write`로 보인다.

다음 행동: 코디네이터가 작업 트리를 고정하고 별도 검토자 독립 검토, 공식 Windows V3, 로컬 커밋을 진행한다. 실제 CLI 상태 관측과 실제 브라우저 확인은 별도 증거로 남긴다.

정정 후보 `a5076e68`의 Claude 독립 검토 `msg_f5729894fa86`는 **FAIL**(High 1, Medium 2, Low 2, Nit 2)이다. [FIX-002](task-lounge-web-unit2-fix-002.md)가 Spec 개정 12로 다룬다. 그 후속 후보 `a99bd3e9`는 독립 검토 FAIL이다. [FIX-003](task-lounge-web-unit2-fix-003.md)가 다섯 지적을 잇는다. 사용자는 기존 파일 접근 범위를 유지하는 별도 Codex 격리 평가를 승인했다. 격리가 입증될 때까지 Codex AI 설정 요청은 확인 토큰 발급과 프로세스 시작 전에 거절한다. 두 호스트의 상태 확인과 설치는 계속 지원한다.

후속 고정 후보 `bf98e770`의 독립 검토는 FAIL이다. 일반 목록 문단의 정책 예시와 역할 변경 충돌 표시는 [FIX-004](task-lounge-web-unit2-fix-004.md)의 재계획과 수락 사례에서 추적한다.

FIX-004 후보 `c6bdd714`의 독립 검토에서 BOM과 Orca 선택을 포함한 평문 정본의 편집 회귀가 남았다. [FIX-005](task-lounge-web-unit2-fix-005.md)에서 AC-06·07을 확인한다.

[FIX-005](task-lounge-web-unit2-fix-005.md) 2회차 후보 7cb41905가 독립 검토와 Windows 오프라인 V3를 통과했다. Codex·Claude 상태 및 설치, 정책 편집, 모의 Claude 설정 요청을 확인했다. Codex AI 설정 요청은 읽기 격리가 입증될 때까지 승인 토큰 발급 전에 거절한다. 단위 2 전체 수락과 원격 CI는 대기 중이다.

## G2 사용자 범위 수락 (2026-12-07)

코디네이터가 [G3 설계 Task](task-lounge-web-g3-design-001.md) 배정(`task_d57c04eb1823`)으로 전달한 사용자 발언 "승인"은 단위 2를 다음 범위로 수락한다. 대상 제품 후보는 FIX-005 2회차 `7cb4190591588ed21cf1c6ebcdda9f8b560c4735`이고 로컬 증거 기록 커밋은 `fe38a68`이다.

- 수락 범위: Codex·Claude 두 호스트의 상태 확인과 호스트별 개별 설치, 정책 편집, 모의 CLI로 검증한 Claude AI 설정 요청과 관리 정책 고지. Windows Codex AI 설정 요청은 격리 입증 전까지 확인 토큰·프로세스 이전에 거절한다(AC-07의 이 항목은 열린 채 둔다).
- 근거는 로컬 독립 검토 PASS와 공식 순차 Windows V3 1100/1100, 배포 화면 headless Chromium 18/18, 검토 fixture 재실행 21/21이다. [FIX-005](task-lounge-web-unit2-fix-005.md)에서 추적한다.
- 수락 범위가 아닌 것: 원격 CI(windows × 3.11/3.12, 미실행·증거 없음), 실제 구독 CLI 상태 관측, 실제 Claude 전달, 실모델, 제품 검증 완료, Codex 격리 해제. 그래서 이 Task는 `in_progress`로 두고 verified로 올리지 않는다.
- 같은 발언의 단위 3 부분(O5 기본안, 단위 3 구현의 조건부 승인)은 G3 설계 Task와 ADR O5·A15에 있다. 이 수락은 단위 3의 권한을 넓히지 않는다.
