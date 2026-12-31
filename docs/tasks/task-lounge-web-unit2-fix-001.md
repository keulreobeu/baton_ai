# TASK-LOUNGE-WEB-UNIT2-FIX-001 · 단위 2 독립 검토 FAIL 정정 (F1–F9)

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT2-FIX-001"
status = "in_progress"
owner = "라운지 코디네이터 / 작성 워커 (Claude) / 별도 검토 워커"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
spec_revision = 11
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
parent = "docs/tasks/task-lounge-web-unit2-001.md"
base = "f172ed3a0f2fa8ae6b77b81aaa3754f5111c50b8"
scope = ["src/baton/lounge_setup.py", "src/baton/lounge_projects.py", "src/baton/lounge_server.py", "src/baton/lounge_session.py", "src/baton/static/lounge.html", "src/baton/static/lounge.css", "src/baton/static/lounge.js", "tests/test_lounge_setup.py", "tests/test_lounge_server.py", "tests/test_lounge_projects.py", "tests/test_lounge_session.py", "SETUP.md", "docs/specs/lounge-web-001.md", "docs/plans/lounge-web-mvp.md", "docs/adr/adr-lounge-web-001.md", "docs/tasks/task-lounge-web-unit2-001.md", "docs/tasks/task-lounge-web-unit2-fix-001.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
implementation_acs = ["LOUNGE-WEB-001-AC-05", "LOUNGE-WEB-001-AC-06", "LOUNGE-WEB-001-AC-07"]
```

## Route와 이전 후보

L3 Route A. 정정 배정은 `task_727099c38797`(dispatch `ctx_2527d15c79e4`)이다. 기준은 변경하지 않는 이전 후보 `f172ed3a0f2fa8ae6b77b81aaa3754f5111c50b8`(tree `0d40063bcdf2b768a11fe663d8bb8399af53414a`, [단위 2 Task](task-lounge-web-unit2-001.md) 작성 1회차)다. 계약 기준은 개정 9 AC-05~07과 G2 사용자 결정(Codex·Claude 둘 다, 프로젝트마다 정책 정본 한 곳과 `baton-routing.md`, 호스트별 승인 스킬 설치)이며 SETUP 5절과 개정 9 원문이 정본이다.

이전 기록은 그대로 둔다.

- **독립 검토 FAIL (Claude 검토 워커):** 배정 `task_c6890ffcedb7`/`ctx_4d29bf0ec7b9`, Run 메시지 `msg_fa024337db7e`. 판정 FAIL(High 2: F1·F2, Medium 2: F3·F4, Low 3: F5·F6·F7, Nit 2: F8·F9). 검토자는 `f172ed3a` 읽기 전용으로 6개 모듈 선택 시험 **89건 통과**와 `check_sdd --base d33f9b3b` PASS를 기록했다. 공식 V3·실제 브라우저·실제 CLI 대조·AI 요청 화면 시험은 하지 않았다.
- **작성자 V2:** 이전 작성 1회차의 V2 **231/231 통과**(150.8초)와 SDD PASS(변경 16경로)는 `f172ed3a` 작업 트리 기준 기록이며 이 정정의 증거가 아니다.

### 재계획 판단

재계획 트리거 없음. 범위는 배정의 허용 경로 안이고 새 외부 의존성·검증 진입점이 없다. 새 HTTP 경로 두 개(`POST …/policy-source`, `GET …/operations/<id>`)와 `SessionStore.authorize`의 선택 인자 하나를 더했다. 배정 지시가 허용 경로에 `lounge_session.py`와 그 시험, 이 Task를 넣었다. AI 요청 실행은 기존 `quota_window._resolve`·`BILLING_ENV`와 `execution.run_process`를 재사용하며 새 실행 기계를 만들지 않는다.

## 지적별 처리

| 지적 | 처리 | 회귀 시험 |
| --- | --- | --- |
| F1 High · 기존 정책 문서가 `missing` | `read_policy`가 SETUP 5절 정본을 찾는다. 지침 파일(`AGENTS.md`·`AGENTS.override.md`·`CLAUDE.md`·`.claude/CLAUDE.md`·`GEMINI.md`)의 링크·백틱·`@` import가 가리키는 하위 Markdown, `.baton/project.md`, 세 폴더의 블록 문서, 지침 파일 자체를 후보로 둔다. 블록이 없는 목록·표 문서를 읽는다. 값 줄이 없고 정책을 서술만 한 문서는 `unsupported`, 정본이 없으면 `missing`이다 | `PolicySourceTests.test_setup_section5_documents_without_block_are_read_and_edited_in_place`, `…test_instruction_pointers_nested_documents_fences_and_block_documents`, `…test_several_sources_free_text_missing_files_and_designation`, `PolicyServerTests.test_old_and_new_documents_and_explicit_designation_over_the_shipped_api` |
| F2 High · 승인된 AI 요청 미전달 | 배포 `serve()`의 기본 `LoungeSetup`이 `AiDelivery`를 만든다. 승인하면 선택한 CLI에 요청문을 표준 입력으로 한 번 보낸다(Codex `exec --ephemeral --skip-git-repo-check --sandbox read-only --cd <빈 임시 폴더> --color never --json -`, Claude `-p --output-format json --tools "" --strict-mcp-config --no-session-persistence --setting-sources user`). 과금 환경 변수를 지우고 300초 상한을 둔다. 모델은 쓰기 없이 JSON 제안만 낸다. BATON이 허용 키·값을 검사하고 미리보기의 문서·revision에만 기존 저장 경로로 적용한다. 202와 작업 ID를 돌려주고 화면이 결과를 따라가며, 끝난 뒤에만 정책·라우팅을 다시 읽는다. CLI 없음·시간 초과·실패·오류 보고·해석 불가·잘못된 제안·작업 중 외부 편집·중복 승인·실패 뒤 재시도를 다룬다 | `AiRequestServerTests.test_production_server_delivers_to_each_host_cli_without_tools_and_applies_validated_change`, `…test_failures_timeouts_missing_cli_stale_target_duplicates_and_retry`, `SetupPageTests.test_page_ai_request_conveys_target_and_permissions_and_reads_state_only_when_done` |
| F3 Medium · AI 요청이 경쟁 정본 생성 | 정책 요청의 대상은 확인된 같은 정본 하나뿐이다. `missing`·`ambiguous`·`unsupported`·`invalid`·읽기 전용이면 미리보기를 409로 거절한다. 여럿이면 사용자가 라운지에서 한 곳을 지정한다. 지정은 라운지 레지스트리 `project_settings.policy_source`에만 두며 프로젝트 파일을 만들지 않는다. 지침 파일은 지정·쓰기 모두 거절한다 | `AiRequestServerTests.test_subscription_gate_missing_source_and_no_competing_or_instruction_writes`, `PolicyServerTests…`, `SetupPageTests.test_page_policy_states_offer_one_explicit_source_without_guessing` |
| F4 Medium · 작성자 선택을 사용자 승인으로 기록 | Spec 개정 11: AC-05~07 본문을 개정 9 원문과 G2 결정으로 되돌리고 구현 선택을 REQ-02 "단위 2 구현 선택(작성자, 사용자 승인 아님)"으로 옮겼다. 상태 명령·버전은 "G2 배정 지시 값"으로 표시했다. ADR O2·O3의 결정자를 나누고 A10은 당시 기록과 정정 문단으로 남겼으며 A11을 더했다. 다섯 정책 이름은 SETUP·`docs/setup-policies.md`·개정 9 AC-06의 Roadmap·SDD·Review·Validation·Checker로 확인했다. 배정 지시의 "Validator/Autopilot"은 오기다 | 문서 검토(`check_sdd`) |
| F5 Low · 토큰 소모와 기록 사이 중복 403 | `SessionStore.authorize(..., on_consume=)`가 토큰을 소모한 같은 잠금 전이에서 `LoungeSetup.begin`을 부른다. 중복 제출은 언제 와도 409 `operation_in_progress`나 기록한 결과를 받는다 | `ConfirmationWindowTests.test_duplicate_arriving_right_after_token_use_sees_in_progress_not_403`, `test_lounge_session…test_consumed_confirmation_is_recorded_inside_the_same_store_transition` |
| F6 Low · 재시도가 모든 호스트 재미리보기 | "다시 미리보기 (호스트)"는 그 카드의 호스트만 다시 미리보기 하고 그 카드만 바꾼다. 다른 호스트의 대기 승인·결과는 그대로다 | `SetupPageTests.test_page_install_retry_re_previews_only_the_failed_host` |
| F7 Low · 굵은 키·펜스 예시·대소문자 | 굵은 키(`**Roadmap**:`·`**SDD:**`), `=` 구분, 표 행, 소문자 키·값을 읽고 정본 표기로 보인다. 펜스(```/~~~) 안의 블록·값은 무시한다. 바꿀 때는 값의 글자 범위만 바꿔 두 번째 줄을 더하지 않는다. 없는 키는 마지막 값 줄과 같은 모양으로 더한다. 선택지 나열(`Auto / Basic`)은 인식하지 않는다 | `PolicySourceTests` 세 사례 |
| F8 Nit · 미리보기의 바이트코드 | `Installer.module()`이 해시한 바이트를 `compile`·`exec`로 적재해 `__pycache__`를 쓰지 않는다. 실행된 코드와 해시가 같은 바이트다 | `CorrectionTests.test_installer_preview_writes_no_bytecode_and_routing_reference_is_labelled_as_the_project_file`(`sys.dont_write_bytecode=False`로 확인) |
| F9 Nit · 라우팅 출처 표시 | 프로젝트의 `skills/baton-flow/references/model-routing.md`가 쓰이면 `project_reference`와 그 경로로 표시한다. 저장은 그 내용을 `baton-routing.md`로 복사한다고 화면에 밝힌다 | 같은 `CorrectionTests` 사례 |

긍정 범위 유지: 로그인 상태 해석·혼합·재확인, 호스트별 설치·부분 결과·재시도, 해시 결속·409 차이·동시 저장·교체 실패, 설치 재읽기, 다른 프로젝트 격리 시험은 그대로 통과한다(아래 V2).

## 변경 파일

| 경로 | 내용 |
| --- | --- |
| `src/baton/lounge_setup.py` | SETUP 5절 정본 탐색·해석·편집, 지정 검사, `project_reference`, 바이트코드 없는 설치기 적재, `AiDelivery`·제안 검사·작업 추적, 승인 기록 정리 |
| `src/baton/lounge_server.py` | `policy-source`(쓰기)·`operations/<id>`(읽기) 경로, 토큰 소모 전이 안의 `begin`, 지연 작업의 결과 기록 |
| `src/baton/lounge_session.py` | `authorize(on_consume=)` |
| `src/baton/lounge_projects.py` | `Registry.update_project_setting`(활성 행 한 키) |
| `src/baton/static/lounge.{html,js}` | 정본 상태별 안내·후보 지정·경로 지정, AI 요청 대상·권한·요청문 표시와 작업 추적 뒤 다시 읽기, 호스트별 재미리보기, 라우팅 출처 표시 |
| `tests/test_lounge_setup.py` | 21건 → 32건(아래) |
| `tests/test_lounge_session.py` | 1건 추가 |
| 문서 | `SETUP.md` 7절 정책 문단, Spec 개정 11, Plan, ADR O2·O3·A10 정정 문단·A11, [단위 2 Task](task-lounge-web-unit2-001.md), [원 Task](task-lounge-web-mvp-001.md), [current](current.md), traceability 문서 목록, 이 Task |

`lounge.css`, `tests/test_lounge_server.py`, `tests/test_lounge_projects.py`는 바꾸지 않았다.

## 검증 (작성자)

이 checkout에는 전용 `.venv`가 없어 이전 단위와 같이 `E:/baton_ai/.venv/Scripts/python.exe`(Python 3.12.16)에 `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`, `-B -X utf8`로 실행했다. 실제 모델·provider·네트워크 호출, 실제 `codex`·`claude` 실행, 실제 사용자 설치, 원격 Git은 0이다. AI 요청 시험은 배포 `AiDelivery`의 프로세스 실행·CLI 해석 경계만 기록용 fake로 바꿨다.

| 단계 | 명령 | 결과 |
| --- | --- | --- |
| V1 | `-m unittest tests.test_lounge_setup tests.test_lounge_session` | 54/54 통과(`test_lounge_setup` 32, `test_lounge_session` 22), 실패·오류·skip 0 |
| V2 | `-m unittest tests.test_lounge_setup tests.test_lounge_server tests.test_lounge_projects tests.test_lounge_session tests.test_lounge_notify tests.test_lounge_launcher tests.test_routing tests.test_flow_skill tests.test_setup_docs tests.test_sdd` | 243/243 통과(154.7초), 실패·오류·skip 0. 최종 작업 트리 기준 |
| SDD | `scripts/check_sdd.py --base f172ed3a0f2fa8ae6b77b81aaa3754f5111c50b8` | PASS. 변경 경로 17개(모두 scope 안), 문서 83개, Task 36개, feature 16개, AC 94개, 모델 호출 0 |

공식 순차 V3, 별도 검토자의 독립 검토, 원격 CI, 실제 브라우저, 실제 CLI 관측은 실행하지 않았다(코디네이터 몫, 미실행이며 통과가 아니다).

## 한계와 남은 일

- 두 CLI의 비대화 인자(`codex exec …`, `claude -p … --tools ""`)와 출력 형식(`--json` 이벤트, `result` JSON)은 기존 `quota_window`·`execution` 어댑터 경로의 재사용이다. 실제 CLI로 관측하지 않았다. Claude `-p`가 표준 입력의 요청문을 읽는 동작도 미관측이다.
- Codex는 도구를 끄는 인자가 확인되지 않아 읽기 전용 sandbox와 빈 임시 폴더로 한정한다. 모델이 그 안에서 읽기 명령을 쓸 수는 있으나 쓰기는 BATON만 한다.
- AI 작업 기록과 확인 토큰은 서버 메모리다. 작업 중 라운지가 종료되면 기록이 사라지고 하위 프로세스 정리는 `run_process`의 작업 객체에 기댄다.
- 지침 파일 포인터는 지침 파일 한 단계만 따른다. 지침이 가리키지 않은 하위 폴더 문서는 사용자가 라운지에서 지정해야 한다. 자유 서술 판정은 정책 이름 셋 이상 언급이라는 경험 규칙이다.
- 정책 정본 자동 이전·생성은 하지 않는다. 승인 범위 밖 비공개 원본은 읽지 않았다.

다음 행동: 코디네이터가 작업 트리를 불변 후보로 고정하고 별도 Claude 독립 검토, 공식 Windows V3, 로컬 커밋을 진행한다.

## 후속 (2026-12-07)

이 정정의 후보 `a5076e68`(tree `3d624743`)은 Claude 독립 검토 `msg_f5729894fa86`에서 **FAIL**(High 1, Medium 2, Low 2, Nit 2)이다. 검토자는 4개 라운지 모듈 101건 통과, `check_sdd` PASS, F1–F9 반영을 기록했다. 새 지적은 [FIX-002](task-lounge-web-unit2-fix-002.md)가 다룬다. 위 기록은 당시 기록으로 그대로 둔다.
