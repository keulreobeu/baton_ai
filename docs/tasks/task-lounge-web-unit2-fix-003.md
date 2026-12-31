# TASK-LOUNGE-WEB-UNIT2-FIX-003 · 단위 2 승인 화면과 설정 문서 보존 정정

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT2-FIX-003"
status = "in_progress"
owner = "라운지 코디네이터 / Codex 작성 워커 / 별도 Codex 검토 워커"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
spec_revision = 13
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
parent = "docs/tasks/task-lounge-web-unit2-001.md"
previous_fix = "docs/tasks/task-lounge-web-unit2-fix-002.md"
base = "a99bd3e95f35211efb4c1a948168ebec0996ee12"
scope = ["src/baton/lounge_setup.py", "src/baton/quota_window.py", "src/baton/static/lounge.js", "tests/test_lounge_setup.py", "tests/test_quota_window.py", "SETUP.md", "docs/specs/lounge-web-001.md", "docs/plans/lounge-web-mvp.md", "docs/adr/adr-lounge-web-001.md", "docs/tasks/current.md", "docs/tasks/task-lounge-web-unit2-fix-003.md", "docs/tasks/task-lounge-web-unit2-fix-002.md", "docs/tasks/task-lounge-web-unit2-001.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
implementation_acs = ["LOUNGE-WEB-001-AC-05", "LOUNGE-WEB-001-AC-06", "LOUNGE-WEB-001-AC-07"]
```

## 기준과 사용자 확인

L3 Route A. 배정 `task_481819bf6d9d` / `ctx_efa92a632c21`. [FIX-002](task-lounge-web-unit2-fix-002.md) 고정 후보의 tree는 `9efeeed80fe94662c852ce554f71d2000057aaa0`이다. 해당 후보의 독립 검토 `ctx_fb8d57336f0d`는 **FAIL**이었다. 검토 당시 시험 70건과 Task-base SDD는 통과했다. 이 판정과 수치는 이전 후보에 속한다.

개정 9 AC-05~07과 G2에서 정한 두 구독 CLI의 독립 상태 확인, 프로젝트별 정책 정본 한 곳과 `baton-routing.md`, 호스트별 승인 설치를 유지한다. 후속 사용자 확인은 **현재 파일 접근을 유지하는 별도 Codex 격리 평가**다. 격리가 입증되기 전에는 Codex AI 설정 요청에 확인 토큰을 발급하거나 프로세스를 시작하지 않는다. 두 호스트의 상태 확인·설치는 지원한다.

### 재계획 판단

기존 경로와 승인 모델로 다섯 지적을 정정한다. 격리 평가는 이번 배정과 분리했다. Spec 개정 13은 AC-05~07 본문을 유지하고 구현 선택을 갱신한다.

## 지적과 국소 증거

| 번호 | 영향과 정정 | 확인 위치 |
| --- | --- | --- |
| 1 | UTF-8 BOM 다음에 TOML 펜스가 오면 비표준 경로의 Task가 정본 후보가 됐다. SDD와 같은 디코딩과 첫 TOML 블록 규칙으로 종류를 판정한다. | `TaskProtectionTests`에서 지침이 가리키는 BOM·CRLF Task의 발견, 지정, 저장된 지정, 일반 저장, AI 승인·적용, 최종 바이트 검사를 거친다. 같은 프로젝트의 일반 하위 정본에서만 승인한 값이 바뀐다. |
| 2 | Claude 승인 화면의 일괄 비활성 표기를 사용자 hook·plugin·skill로 한정하고 관리자 정책과 관리 플러그인 hook의 적용 가능성을 표시한다. | `SetupPageTests.test_page_ai_request_conveys_target_and_permissions_and_reads_state_only_when_done`에서 배포 JS와 DOM·응답 stub으로 승인 버튼과 실제 미리보기 문구를 읽는다. 서버 시험은 같은 권한 필드와 실행 인자를 확인한다. |
| 3 | 한 줄이 허용 값으로 끝나도 다음 줄이 문장을 이으면 읽기 전용이다. 누락된 키를 추가할 때 문장 중간에 끼워 넣지 않는다. | `PolicySourceTests.test_only_unambiguous_assignments_are_values_and_prose_is_never_rewritten` 및 `TaskProtectionTests`에서 목록·일반 문단·CRLF, 빈 값·굵게·인라인 코드·표, 일반 저장과 AI 허용 키를 확인한다. |
| 4 | Claude 인증 방식이 목록이나 객체일 때 집합 조회가 예외를 냈다. 공유 판정은 자료형을 먼저 검사하고 미확인 값에 고정 사유 `auth_not_confirmed`를 반환한다. | `QuotaWindowTests.test_malformed_claude_auth_method_refuses_before_ping`, `AiRequestServerTests.test_pre_delivery_check_refuses_billing_auth_change_and_unknowns_without_sending`의 합성 상태, 토큰·전달·핑 0 검사. |
| 5 | 정책 원문·자유 값·라우팅 역할 설명·모델 pin에 든 절대 경로가 요청문에 포함될 수 있었다. 프로젝트 ID, 허용 키·값, 인식된 값, 활성 라우팅과 역할별 provider·family·effort·speed로 요청문을 만든다. 실제 파일명과 승인 revision은 로컬에 결속하며 라우팅 원본 내용 해시도 적용 때 비교한다. | `AiRequestServerTests.test_prompts_use_structured_policy_and_routing_inputs_bound_to_the_approved_source`에서 합성 경로 생략, 값과 역할 유지, 미리보기와 전달 본문 일치, 참조 파일 변경 뒤 쓰기 거절을 확인한다. |

## 작성자 검증과 남은 게이트

Windows 전용 checkout의 Python 3.12.16 환경에서 가짜 CLI·임시 프로젝트·임시 데이터 홈을 사용한다. 실제 모델·hook·인증 조회·GMS·유료 API·관리자 작업·원격 Git은 실행하지 않는다.

- V1. `scripts.ci_plan.plan`에 Task base, `stage=in_progress`, `event=local`을 전달했다. `CBM_WRONG_ROOT` 결과는 버리고 직접 파일 검사 13개와 선택된 unittest 100건을 실행했다. 100/100 통과(88.918초), 실패·오류·skip 0. 그래프 freshness·coverage는 unknown이며 전이 영향은 미확인이다. 직접 검사에서 제외된 배포 JS와 traceability JSON은 각각 `node --check`와 JSON 파싱으로 추가 검사했다.
- 편집 중 두 모듈 국소 검사는 72/72였다. 추가한 앞줄 문장 사례에서 같은 값을 쓰면 읽기 전용 검사보다 먼저 반환하는 문제를 발견했다(중간 161건 중 실패 1건). 순서를 수정한 뒤 두 모듈 73/73(30.608초)이 통과했다. 위 V1은 승인 후 인증 자료형 변경 사례도 포함한다.
- V2 범위는 `test_lounge_setup`, `test_quota_window`, `test_quota_window_status`, `test_lounge_server`, `test_lounge_projects`, `test_lounge_session`, `test_lounge_notify`, `test_lounge_launcher`, `test_routing`, `test_flow_skill`, `test_flow_runtime`, `test_setup_docs`, `test_sdd`의 13개 전체 모듈이다. 공유 인증은 quota-window의 사전 확인부터 가짜 핑 직전, 라운지의 상태·미리보기·승인 후 전달 직전까지 포함한다.
- 실행 결과는 **370/370 통과**(426.738초), 실패·오류·skip 0이다. 위 순서로 `tests.` 모듈 이름을 붙여 `.venv/Scripts/python.exe -B -X utf8 -m unittest`로 실행했다.
- Task base에 대한 `scripts/check_sdd.py --base a99bd3e95f35211efb4c1a948168ebec0996ee12` PASS(변경 경로 15, 문서 85, Task 38, feature 16, AC 94, provider_calls 0). `git diff --check` 및 미추적 신규 Task의 공백 검사 통과. scope 15개와 실제 변경 파일이 일치하고 index는 비어 있다.
- 검증 예외. 자동 checkpoint 플래너는 그래프 root 불일치와 `REGRESSION_UNMAPPED`(`SETUP.md`, `src/baton/static/lounge.js`)로 V3를 선택했다. 위 13개 모듈은 이번 배정의 명시적 영향 범위다. 공식 V3는 코디네이터의 고정 후보에서 실행해야 한다.

작성 범위는 위 scope의 15개 파일이다. 고정 후보 생성과 로컬 커밋은 코디네이터 담당이며, 별도 Codex 독립 검토와 공식 순차 Windows V3, 원격 CI, 별도 격리 평가가 남아 있다. G2 판정과 Task 상태 승격은 대기 중이다.

## 2회차 · 고정 후보 독립 검토 반영

코디네이터가 고정한 1회차 후보는 `706c4f2dbd7a6c604caa8d132f344064cb6b89f5`(tree `a9745256fa2460fe6c37b65cbeee78a79b1d9700`)이다. Codex 독립 검토 `ctx_e3b49276fd2e`의 판정은 **FAIL**이다. 기존 시험 73/73과 Task-base SDD는 통과했고, 추가 합성 사례는 1건 통과·4건 실패였다. 2회차 배정은 `task_eac8e14fc79d` / `ctx_afb3333658e9`이다. Task base는 계속 `a99bd3e9`다.

| 번호 | 독립 검토 지적 | 담당 경로 |
| --- | --- | --- |
| 1 | 목록 값 다음의 들여쓴 파이프 문장이 표로 취급되어 편집 가능 | `lounge_setup.py` 정책 판정, 배포 HTTP 승인·저장 회귀 |
| 2 | 종료 코드 1, `loggedIn=false`, 인증 방식 생략 시 상태가 unknown | `lounge_setup.py` 상태 해석과 공급자 새로고침 시험 |
| 3 | 승인한 파일 해시 앞 12자가 모델 요청문과 stdin에 포함됨 | `lounge_setup.py` 요청문, 두 설정 목적의 가짜 전달 시험 |
| 4 | 첫 라우팅 저장에서 읽은 프로젝트 참조가 바뀌어도 `absent`만 보고 생성 | `lounge_setup.py` 일반 라우팅 조회·저장, `static/lounge.js` 저장, `test_lounge_setup.py` HTTP·DOM 회귀 |

### 재계획 판단

2회차는 기존 scope 안의 일반 라우팅 저장 경로까지 포함한다. HTTP 핸들러는 요청 본문을 기존 서비스로 전달한다. 별도 경로 추가나 Codex 격리 평가 실행은 필요하지 않다.

### 2회차 구현과 증거

1. 표 머리글은 같은 열 수의 구분 행으로 식별한다. 목록 값 다음의 `  | Independent depending on the change.`는 문장으로 읽는다. `TaskProtectionTests.test_pipe_continuation_is_read_only_through_setup_save_and_ai`는 CRLF 원본을 HTTP로 읽고 저장을 거절한 뒤 AI의 해당 키 제안도 거절하는지 확인한다. 이웃 목록 값과 실제 표의 값은 변경할 수 있고 문장 바이트는 보존된다.
2. Claude 상태 해석은 Boolean `loggedIn=false`를 먼저 처리한다. `ProviderServerTests.test_both_hosts_side_by_side_mixed_states_independent_refresh_and_reconnect`는 종료 코드 1·방식 필드 없는 응답으로 새로고침할 때 `logged_out/not_logged_in`을 확인한다. 양성 응답의 비정상 자료형과 승인 후 인증 변경은 기존 거절 시험을 유지한다.
3. 모델 요청문에는 파일 revision을 넣지 않는다. `AiRequestServerTests.test_prompts_use_structured_policy_and_routing_inputs_bound_to_the_approved_source`에서 정책·프로젝트 라우팅 참조·기존 라우팅 파일의 해시가 로컬 승인에 묶이고 미리보기 본문과 가짜 전달 stdin 양쪽에 앞 12자가 없는지 확인한다.
4. 프로젝트 참조의 읽기 revision은 `reference:<전체 SHA-256>`이다. 로컬 파일이 생기면 해당 파일 해시로 바뀐다. 기본 제공 문서의 기존 직접 호출은 `absent`를 유지한다. 배포 UI는 읽은 revision과 프로필 해시를 함께 전송한다. 서버는 읽은 원본 바이트와 저장 직전의 출처·해시를 비교한다. `SettingsServerTests.test_first_routing_save_requires_the_displayed_project_reference`에서 외부 주석 변경 후 409·파일 바이트 불변, 새로고침 후 생성, 기존 파일 저장·충돌을 확인한다. `SetupPageTests.test_page_routing_conflict_reloads_the_reference_before_retry`는 배포 JS의 저장 → 409 → 다시 읽기 → 재시도에서 실제 요청 본문을 검사한다.

2회차에서 바꾼 파일은 `src/baton/lounge_setup.py`, `src/baton/static/lounge.js`, `tests/test_lounge_setup.py`와 이 Task다. 검토 지점별 5개 국소 시험은 5/5 통과(2.853초)했다. 개발 중 참조 시험에 서로 다른 줄바꿈을 섞어 기존 입력 검사가 422를 반환한 사례는 CRLF 합성 원본으로 교정했다.

### 2회차 작성자 검증

- 최종 소스의 V1은 원래 Task base에서 직접 파일 검사 13개와 선택된 unittest 103/103 통과(90.095초), 실패·오류·skip 0이다. `CBM_WRONG_ROOT`로 그래프 결과를 폐기했고 전이 범위는 미확인이다. 배포 JS의 `node --check`와 traceability JSON 파싱도 통과했다.
- checkpoint 플래너는 같은 잘못된 그래프와 `REGRESSION_UNMAPPED`로 V3를 선택했다. 이 배정의 V2는 앞에 명시한 영향 모듈 13개 전체를 실행한다. 고정 후보의 공식 Windows V3와 별도 Codex 독립 검토는 코디네이터가 진행한다. Codex AI 실행은 Windows 읽기 격리가 입증되기 전까지 닫혀 있다.
- 최종 V2 범위 실행은 **373/373 통과**(383.961초), 실패·오류·skip 0이다. 작성자 시험은 임시 프로젝트·가짜 호스트에서만 실행했다.
- `check_sdd.py --base`는 원래 Task base `a99bd3e9`에서 변경 경로 15개, 검토한 부모 `706c4f2d`에서 4개로 모두 PASS였다. 두 검사 모두 문서 85개, Task 38개, feature 16개, AC 94개, provider_calls 0이다. 양 기준의 `git diff --check` 통과, index 비어 있음, 작성자 커밋 없음.

후속 고정 후보 `bf98e770`의 독립 검토는 FAIL이다. 일반 목록 문단의 정책 예시와 역할 변경 충돌 표시는 [FIX-004](task-lounge-web-unit2-fix-004.md)의 재계획과 수락 사례에서 추적한다.
