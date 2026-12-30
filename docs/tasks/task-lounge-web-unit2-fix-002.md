# TASK-LOUNGE-WEB-UNIT2-FIX-002 · 단위 2 정정 후보 독립 검토 FAIL 정정 (R1–R6)

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT2-FIX-002"
status = "in_progress"
owner = "라운지 코디네이터 / 작성 워커 (Claude) / 별도 검토 워커"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
spec_revision = 12
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
parent = "docs/tasks/task-lounge-web-unit2-001.md"
previous_fix = "docs/tasks/task-lounge-web-unit2-fix-001.md"
base = "a5076e68d54b34b9f74d69820b1e3c281fceaf57"
scope = ["src/baton/lounge_setup.py", "src/baton/lounge_projects.py", "src/baton/lounge_server.py", "src/baton/lounge_session.py", "src/baton/quota_window.py", "src/baton/static/lounge.html", "src/baton/static/lounge.css", "src/baton/static/lounge.js", "tests/test_lounge_setup.py", "tests/test_lounge_server.py", "tests/test_lounge_projects.py", "tests/test_lounge_session.py", "tests/test_quota_window.py", "SETUP.md", "docs/specs/lounge-web-001.md", "docs/plans/lounge-web-mvp.md", "docs/adr/adr-lounge-web-001.md", "docs/tasks/task-lounge-web-unit2-001.md", "docs/tasks/task-lounge-web-unit2-fix-001.md", "docs/tasks/task-lounge-web-unit2-fix-002.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
implementation_acs = ["LOUNGE-WEB-001-AC-05", "LOUNGE-WEB-001-AC-06", "LOUNGE-WEB-001-AC-07"]
open_items = ["LOUNGE-WEB-001-AC-07 Codex AI 설정 요청: 별도 격리 평가 승인, 입증까지 실행 전 거절 유지"]
```

## Route와 이전 후보

L3 Route A. 정정 배정은 `task_7df66e5ba956`(dispatch `ctx_42af2c0500ec`)이다. 기준은 변경하지 않는 이전 후보 `a5076e68d54b34b9f74d69820b1e3c281fceaf57`(tree `3d62474328e196571fcc17d3877e35066e48c0be`, [FIX-001](task-lounge-web-unit2-fix-001.md) 정정 후보)다. 계약 기준은 개정 9 AC-05~07, G2 사용자 결정(Codex·Claude 둘 다, 프로젝트마다 정책 정본 한 곳과 `baton-routing.md`, 호스트별 승인 설치), SETUP 5절이다. 이 정정은 Spec 개정 12로 REQ-02 "단위 2 구현 선택"만 고친다. AC 본문·G2 결정·F1–F9 정정은 바꾸지 않는다.

이전 기록은 그대로 두고 따로 적는다.

- **이전 검토 FAIL (Claude 검토 워커):** 배정 `task_5b9963cc73ee`/`ctx_5b7d2c56c033`, Run 메시지 `msg_f5729894fa86`. 판정 FAIL(High 1, Medium 2, Low 2, Nit 2). 검토자는 `a5076e68` 읽기 전용으로 4개 라운지 모듈(`test_lounge_setup`·`test_lounge_session`·`test_lounge_server`·`test_lounge_projects`) **101건 통과**, `check_sdd --base f172ed3a` PASS, 깨끗한 트리, 모델·CLI·원격 호출 0을 기록했다. 합성 값만 쓴 fake CLI 탐침으로 Claude 하위 프로세스에 `OPENAI_*`, Codex 하위 프로세스에 `ANTHROPIC_*`가 남는 것을 확인했다. F1–F9 반영은 확인했다.
- **이전 후보의 별도 증거:** 검토 보고서가 같은 SHA의 기존 증거로 인용한 공식 Windows V3 **1080/1080**과 fake CLI를 쓴 headless Edge 12단계 기록은 `a5076e68` 기준이며 이 정정의 증거가 아니다. 이 정정에서 다시 실행하지 않았다.

### 재계획 판단

재계획 트리거 없음. 범위는 배정의 허용 경로 안이다. 새 외부 의존성·검증 진입점·HTTP 경로는 없다. `quota_window`의 과금 규칙과 인증 판정을 같은 동작의 모듈 함수(`billing_findings`·`subscription_auth`)로 꺼내 `QuotaWindow` 메서드가 그것을 부르게 했다(동작 변화는 Claude `settings.json`이 객체가 아닐 때 예외 대신 `claude_settings_unreadable`로 막는 것 하나). 한 가지 제품 결정이 필요해 진행 중 코디네이터에 알렸다(아래 "Codex 결정").

## Codex 결정 경과

설치된 Codex CLI 0.174.0의 문서화된 제어로는 "구독 로그인 유지 + 모델이 빈 임시 폴더 밖 로컬 파일을 읽지 않음"을 강제할 수 없다. 2026-12-07 코디네이터에 에스컬레이션(`msg_0403f77331a4`)했고 회신(`msg_2f7680b0f4cf`)은 "사용자 결정 전까지 Codex AI 요청의 실행 전 차단과 확인 토큰 없음을 유지하고 그 AC는 열어 둔다. 읽기 권한을 넓히거나 실제 모델을 호출하지 않는다"이다.

- 구현: Codex AI 요청은 미리보기에서 확인 토큰을 내지 않고(`host_check.error = host_isolation_unsupported`), 요청·전달 함수도 거절하며, 어떤 프로세스도 시작하지 않는다. Codex 전달 인자는 코드에 두지 않는다. **Codex AI 설정 요청은 구현되지 않았다.** Codex 상태 확인(AC-05)과 baton-flow 설치(AC-07)는 그대로 지원한다.
- 당시 제시한 선택지: (a) 검증된 읽기 격리가 생길 때까지 차단 유지, (b) "모델이 사용자가 읽을 수 있는 파일을 읽을 수 있음(쓰기·사용자 설정·MCP·hook·rules 없음)"을 밝힌 넓은 권한을 사용자가 승인, (c) 특정 수단(예: `deny_read` 권한 프로필)과 그 실측 검증을 사용자가 승인.
- 후속 사용자 확인([FIX-003](task-lounge-web-unit2-fix-003.md)). 사용자는 기존 파일 접근 범위를 유지하는 별도 Codex 격리 평가를 승인했다. 격리가 입증될 때까지 Codex AI 설정 요청은 확인 토큰 발급과 프로세스 시작 전에 거절한다. 두 호스트의 상태 확인과 설치는 계속 지원한다.
- 미래 격리 프로필이 검증할 것: 모델이 실제로 실행되는 조건에서 빈 임시 폴더 밖의 테스트 소유 표식 파일을 읽지 못함, 프로필 문법과 Windows sandbox에서의 실제 효과(바이너리 문자열의 "probes disabled on Windows" 문구 확인 필요), Windows sandbox 준비가 사용자 계정·시스템에 남기는 부작용, `codex features list`의 실효 상태, 구독 로그인 유지. 이는 사용자가 승인한 실측이 필요하며 이 Task에서 하지 않았다.

## CLI 제어: 확인한 것과 확인하지 않은 것

확인 방법은 설치된 CLI의 오프라인 도움말과 설정 조회다. 테스트 소유 빈 `CODEX_HOME`·`CLAUDE_CONFIG_DIR`, 과금 변수 제거, 자동 업데이트 끔 상태로 `codex --version`·`codex --help`·`codex exec --help`·`codex features list`·`claude --version`·`claude --help`만 실행했다. 로그인·모델·네트워크 요청은 없었다. 가짜 홈에는 파일이 생기지 않았다. Codex 실행 바이너리(`codex.exe`)는 문자열만 읽었다.

| 호스트 | 확인한 사실 (도움말·설정 조회) | 확인하지 않은 주장 |
| --- | --- | --- |
| Claude Code 2.1.332 | `--tools ""`는 내장 도구 없음. `--strict-mcp-config`는 `--mcp-config`의 서버만 쓴다(주지 않으므로 없음). `--safe-mode`는 CLAUDE.md·skills·설치 plugin·hook·MCP·사용자 명령·agent를 끄고 인증·모델 선택은 정상이라고 적혀 있다. 관리자 정책과 관리 plugin의 hook은 계속 적용된다. `--restricted`는 사용자·프로젝트·로컬 설정 파일을 무시하고 코드 실행 도구와 WebFetch를 뺀다. `--disable-slash-commands`, `--permission-prompts none`, `--no-session-persistence`, `-p --output-format json`이 있다. `--bare`는 OAuth를 읽지 않아 구독 로그인을 잃으므로 쓰지 않는다 | 실제 실행에서 hook·MCP·plugin이 하나도 실리지 않는지, `--safe-mode`와 `--restricted`를 함께 쓸 때 구독 로그인이 유지되는지, 표준 입력 요청문과 JSON 출력 모양, 관리자 정책 파일의 존재와 내용. 실제 CLI·모델 관측 없음 |
| Codex CLI 0.174.0 | `exec`에 `--ignore-user-config`(`$CODEX_HOME/config.toml`을 읽지 않고 인증은 `CODEX_HOME` 사용), `--ignore-rules`, `--sandbox read-only|workspace-write|danger-full-access`("모델이 만든 셸 명령의 sandbox"), `--disable <FEATURE>`가 있다. `features list`는 `shell_tool`·`unified_exec`·`view_image`·`hooks`·`plugins`·`apps`·`browser_use`·`computer_use` 등의 단계와 실효 상태를 보인다. 바이너리 문자열에 `default_permissions`, `permissions.filesystem.deny_read`가 있다 | 읽기 전용 sandbox가 읽기를 막는다는 주장(도움말은 쓰기 정책만 말한다), 기능 플래그를 끄면 해당 도구가 사라진다는 주장(도구 의미가 문서화되지 않았고 목록 밖 도구가 있을 수 있다), `deny_read` 프로필의 문법과 Windows에서의 효과. 그래서 Codex는 차단한다 |

## 지적별 처리

| 지적 | 처리 | 회귀 시험 |
| --- | --- | --- |
| R1 High · AI 전달이 구독 전용 경계를 강제하지 않음(다른 호스트 과금 변수 상속, 과금 설정 미확인, 나이 제한 없는 저장 상태 신뢰) | `quota_window.billing_findings`·`subscription_auth`를 공유한다. `AiDelivery.check`가 미리보기와 실제 실행 직전에 같은 실행 해석·환경·설정으로 과금 설정 → `--version` → 도움말의 제어 옵션 → `auth status --json`(공유 판정과 라운지 해석 둘 다)을 확인한다. 하나라도 모르면 보내지 않는다. 확인 토큰의 revision은 요청과 확인 지문(실행 파일·버전·설정 해시)에 묶이고, 실행 직전 지문이 다르면 `host_changed`다. 저장된 상태 관측은 나이와 무관하게 승인 근거가 아니다. 하위 프로세스와 확인 명령은 `STRIP_ENV`(두 호스트)와 비밀처럼 보이는 이름을 물려받지 않고 `CLAUDE_CONFIG_DIR`·`CODEX_HOME`은 유지한다. 오류와 기록에는 이름과 고정 코드만 남는다 | `AiRequestServerTests.test_pre_delivery_check_refuses_billing_auth_change_and_unknowns_without_sending`, `…test_production_server_delivers_to_claude_with_enforced_isolation_and_refuses_codex_before_launch`, `StubExecutableTests.test_child_and_checks_never_inherit_billing_or_secret_variables_of_either_host`(실제 `run_process`와 stub 실행 파일), `QuotaWindowTests.test_shared_subscription_rule_is_the_one_the_lounge_reuses` |
| R2 Medium · `AGENTS.md`가 가리키는 Task 문서를 정본으로 찾아 고침, 지정도 허용 | Task 문서와 Task 이력은 후보에서 빼고(`protected` 표시) 지정·저장된 지정·미리보기·일반 저장·AI 쓰기·최종 적용에서 `policy_source_protected`로 거절한다. 판정은 앞쪽 TOML 메타데이터의 `kind = "task"`, 경로의 `tasks` 폴더, 재개 카드 표지 `BATON_RESUME_START`다. 최종 적용은 바꿀 바이트를 다시 판정한다. 지침이 가리키는 일반 하위 정책 문서는 그대로 정본이며 다른 글은 보존한다 | `TaskProtectionTests` 세 사례(긍정·차단 fixture의 Task·이웃 문장·무관 파일 바이트 비교), `SetupPageTests.test_page_policy_states_offer_one_explicit_source_without_guessing` |
| R3 Medium · Codex 권한이 실제보다 강하게 표시됨(디스크 전체 읽기, 사용자 MCP), Claude 사용자 hook 로드 | Claude 인자에서 `--setting-sources user`를 빼고 `--safe-mode --restricted --disable-slash-commands --permission-prompts none`을 더했다. 권한 표시(`mcp_servers`·`hooks_plugins_skills`·`user_settings_files`·`model_reads`·`managed_policy`)가 이 제어와 같다. Codex는 위 "Codex 결정"대로 실행 전 거절하며 표시를 약하게 바꾸지 않았다 | 위 production 사례(정확한 argv와 권한), `SetupPageTests.test_page_ai_request_conveys_target_and_permissions_and_reads_state_only_when_done` |
| R4 Low · 시험이 선택 호스트의 `env_remove`만 확인, 과금·만료·변경 미확인 | 두 호스트 변수·비밀 이름이 전달과 확인 모두에 없음을 기록 fake와 실제 실행기로 확인한다. 과금(부모 환경·settings env·apiKeyHelper·읽을 수 없는 설정·실시간 api_key·bedrock), 로그아웃·oauth_token·해석 불가·시간 초과, 제어 옵션 누락·도움말 실패·버전 불명·CLI 없음, 승인 뒤 설정·과금·실행 파일·버전·로그인·CLI 제거를 다룬다. 저장 상태가 `logged_in`이어도 실시간 확인이 우선한다. 거절마다 전달 0, 대상·프로젝트 바이트 불변, 가짜 홈 파일 0, 저장소·DB에 합성 값 없음을 확인한다 | R1 시험과 같은 사례 |
| R5 Low · 문장 정책 줄을 문장 중간에서 고침 | 키 뒤가 값 하나(굵게·백틱, 끝 문장부호 하나, 괄호 메모 하나, HTML 주석 허용)이거나 비었을 때만 값 줄이다. 그 밖은 문장으로 보이기만 하고 바꾸지 않는다(`policy_value_not_editable`, 화면 비활성). 같은 키의 문장 줄이 값 줄과 함께 있으면 그 키는 읽기 전용이고, 값 줄 두 개만 중복 오류다. AI 요청의 `write_keys`도 바꿀 수 있는 키만 담는다 | `PolicySourceTests.test_only_unambiguous_assignments_are_values_and_prose_is_never_rewritten`, `TaskProtectionTests.test_task_documents_are_never_discovered_designated_approved_or_written` |
| R6 Nit · 상태가 본 CLI와 전달한 CLI가 다름, 요청문의 로컬 절대 경로 | 상태 확인이 AI 요청과 같은 해석(`quota_window._resolve`, Codex는 node + `codex.js`)을 쓰고 `executable`을 보인다. 미리보기는 확인한 실행 파일·버전·검증 버전과의 차이를 보인다. 요청문에는 프로젝트 이름만 넣는다 | `ProviderStatusTests.test_status_observes_the_program_an_ai_request_launches`, production 사례(상태·미리보기·실행의 실행 파일 일치, 요청문에 경로 없음) |

F1–F9 정정, 두 호스트의 상태·설치 범위, 해시 결속·409·중복 승인·재시도·바이트코드·라우팅 출처는 그대로 통과한다(아래 V2).

## 현재 버전의 사실과 미확인

- 사실: 2026-12-07 이 PC의 Codex CLI는 0.174.0(npm 전역, `node` + `codex.js`가 `codex.exe`를 실행), Claude Code는 2.1.332(`~/.local/bin/claude`)다. 둘 다 `VERIFIED_VERSIONS`와 같다. 라운지는 실행 직전 버전을 다시 읽고 승인 때와 다르면 보내지 않는다. 버전이 검증 버전과 달라도 도움말에 필요한 제어가 모두 있으면 보낼 수 있고, 화면은 차이를 표시한다.
- 미확인: 실제 로그인 상태 출력과 `auth status --json` 형식의 현재 대조, Claude 실행 시 실제 로드 목록, 관리자 정책, 실제 브라우저 화면, 실제 설치. 모두 실행하지 않았으며 통과가 아니다.

## 변경 파일 (커밋하지 않음)

| 경로 | 내용 |
| --- | --- |
| `src/baton/quota_window.py` | `billing_findings`·`subscription_auth`·`AUTH_STATUS_ARGS` 모듈 함수, 메서드는 위임 |
| `src/baton/lounge_setup.py` | `AiDelivery.check`·`deliver(approved=)`·`child_env_remove`·확인 지문, Claude 격리 인자와 도움말 확인, Codex 실행 전 거절, 미리보기 지문 결속, 상태 확인의 실행 해석 통일과 `executable`, Task 문서 보호(`protected_reason`), 값 줄·문장 구분과 `editable_keys`, 요청문의 경로 제거 |
| `src/baton/static/lounge.js` | 새 오류 코드 문구, 권한·실행 파일·버전 표시, 확인 실패 이유와 미전달 표시, 문장 정책 줄 비활성, Task 문서 제외 표시 |
| `tests/test_lounge_setup.py` | 32건 → 39건(위 사례, 기존 사례의 Claude 기준 갱신) |
| `tests/test_quota_window.py` | 30건 → 31건 |
| 문서 | Spec 개정 12(REQ-02 구현 선택 행), Plan 검증 목록, ADR A12, `SETUP.md` 7절 정책 문단, [단위 2 Task](task-lounge-web-unit2-001.md)·[원 Task](task-lounge-web-mvp-001.md)·[FIX-001](task-lounge-web-unit2-fix-001.md) 후속 문단, [current](current.md), traceability 문서 목록, 이 Task |

`lounge_projects.py`, `lounge_server.py`, `lounge_session.py`, `lounge.html`, `lounge.css`와 그 시험은 바꾸지 않았다.

## 검증 (작성자)

이 checkout에는 전용 `.venv`가 없어 이전 단위와 같이 `E:/baton_ai/.venv/Scripts/python.exe`(Python 3.12.16)에 `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`, `-B -X utf8`, 임시 `BATON_HOME`으로 실행했다. 실제 모델·provider·네트워크 호출, 실제 `codex exec`·`claude -p`, 실제 계정·자격 증명·plugin 접근, 원격 Git은 0이다. AI 시험은 테스트 소유 가짜 홈·더미 설정·합성 환경 값과 기록 fake 또는 stub 실행 파일만 쓴다.

| 단계 | 명령 | 결과 |
| --- | --- | --- |
| V1 | `-m unittest tests.test_lounge_setup tests.test_lounge_server tests.test_lounge_projects tests.test_lounge_session tests.test_quota_window` | 139/139 통과(68.9초), 실패·오류·skip 0. 모듈 docstring 수정 전 작업 트리 |
| V2 | 위 다섯 모듈 + `test_lounge_notify`·`test_lounge_launcher`·`test_quota_window_status`·`test_routing`·`test_flow_skill`·`test_setup_docs`·`test_sdd` | 291/291 통과(185.3초), 실패·오류·skip 0. 실행 시작 뒤 `lounge_setup.py` 모듈 docstring만 바뀌었으므로 최종 작업 트리 기준 재실행이 필요하다 |
| SDD | `scripts/check_sdd.py --base a5076e68d54b34b9f74d69820b1e3c281fceaf57` | PASS. 변경 경로 15개, 문서 84개, Task 37개, feature 16개, AC 94개, 모델 호출 0 |

공식 순차 V3, 별도 검토자의 독립 검토, 원격 CI, 실제 브라우저, 실제 CLI 관측은 실행하지 않았다(코디네이터 몫, 미실행이며 통과가 아니다).

## 한계와 남은 일

- Codex AI 설정 요청은 별도 평가에서 격리를 입증할 때까지 열린 항목이다(위 "Codex 결정").
- 비밀 변수 제거는 이름 규칙(KEY·TOKEN·SECRET·PASSW·CREDENTIAL·COOKIE·AUTH·SESSION)이다. 다른 이름에 든 비밀과 프록시 주소에 든 자격은 막지 못한다. Claude 하위 프로세스에는 도구가 없어 모델이 환경을 읽을 경로는 확인된 범위에서 없다.
- 관리자 정책(조직 관리 설정·관리 plugin hook)은 Claude 도움말상 계속 적용되며 라운지가 끄지 못한다.
- 상태 카드의 관측은 전체 환경으로 실행한 표시용이다. 승인과 전달은 언제나 같은 환경으로 실행 직전에 다시 확인한다.
- Task 판정은 `tasks` 폴더·`kind = "task"`·재개 카드 표지다. 다른 이름의 Task 이력은 사용자가 지정하지 않는 한 문장 판정과 기존 규칙을 따른다.
- AI 작업 기록·미리보기 지문·확인 토큰은 서버 메모리다.

후속 고정 후보 `a99bd3e9`의 독립 검토 `ctx_fb8d57336f0d`는 FAIL이다(70건 통과, SDD PASS). 다섯 지적과 이번 후보의 남은 검증은 [FIX-003](task-lounge-web-unit2-fix-003.md)에서 추적한다.
