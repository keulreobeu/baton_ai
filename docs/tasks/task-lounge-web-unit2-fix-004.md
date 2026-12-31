# TASK-LOUNGE-WEB-UNIT2-FIX-004 · 정책 예시 원문 보존과 라우팅 충돌 표시

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT2-FIX-004"
status = "in_progress"
owner = "라운지 코디네이터 / Codex 작성 워커 / 별도 검토 워커"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
spec_revision = 13
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
parent = "docs/tasks/task-lounge-web-unit2-001.md"
previous_fix = "docs/tasks/task-lounge-web-unit2-fix-003.md"
base = "bf98e77005e921c3f675893b5bc27001e7146de9"
scope = ["src/baton/lounge_setup.py", "src/baton/static/lounge.js", "tests/test_lounge_setup.py", "docs/tasks/task-lounge-web-unit2-fix-004.md", "docs/tasks/task-lounge-web-unit2-fix-003.md", "docs/tasks/task-lounge-web-unit2-001.md", "docs/tasks/current.md", "docs/plans/lounge-web-mvp.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
implementation_acs = ["LOUNGE-WEB-001-AC-05", "LOUNGE-WEB-001-AC-06", "LOUNGE-WEB-001-AC-07"]
```

## 이전 독립 판정

L3 Route A. [FIX-003](task-lounge-web-unit2-fix-003.md) 2회차 후보 `bf98e770`(tree `9f7223933f426c392d1463410337712729fa908f`)의 독립 판정은 **FAIL**이다. 검토자의 기존 두 모듈은 76/76 통과했고 추가 검사 여섯 건 중 세 건이 실패했다. 일반 저장과 승인된 가짜 AI가 각각 목록 문단의 예시 값을 바꿨고, 역할만 바뀐 라우팅 참조의 충돌 화면에는 다시 읽기 버튼만 남았다. 409와 파일 불변, 새로고침 후 재시도는 이미 통과했다.

### 재계획 판단

코디네이터의 재계획 배정 `task_cf1e4e8f8d84` / `ctx_7510e02fee79`를 따른다. 두 차례의 정정은 정책 키로 시작하는 목록에서만 문맥을 추적했다. 일반 글머리로 시작하면 같은 표 모양 텍스트가 값으로 분류됐다. 이번에는 먼저 펜스·표·목록 시작과 이어지는 문단을 정책 이름과 독립적으로 판정하고, 그 문맥에서 수정할 값의 위치를 선택한다. 발견·일반 저장·AI 적용은 같은 판정을 사용한다. 기존의 독립된 목록·표·단순 값 형식과 단위 범위를 유지한다.

라우팅 충돌은 활성 공급자와 프리셋만 비교해서 역할 선택의 변화를 보여주지 못했다. 읽었을 때와 충돌 시점의 선택을 대조할 수 있으면 역할과 두 선택을 표시한다. 이전 상세가 없으면 revision 변경을 명시하고 재조회할 수 있게 한다. 추정한 이전 값을 표시하지 않는다.

## 구현 전 수락 사례

| AC | 합성 입력과 기대 결과 |
| --- | --- |
| AC-06·07 | 일반 글머리 다음에 들여쓴 `\| Review \| Self \|`와 후속 설명이 있고 별도 SDD 값이 있는 문서를 읽는다. 일반 저장과 승인된 가짜 Claude가 예시 안의 Self를 바꿀 수 없고, 실제 이웃 설정을 바꿀 때도 문단 전체 바이트가 같다. LF와 CRLF를 검사한다. |
| AC-06 | 글머리·번호 목록의 단일 값, 독립된 기존 표 행·구분 행이 있는 표, 단순 키·값과 명시 블록은 계속 쓴다. 펜스 속 예시는 그대로 두고, 같은 키의 실제 설정과 목록 문단 속 예시를 구별한다. |
| AC-06 | 첫 파일을 만들기 전 프로젝트 참조의 implement-local 역할만 medium에서 high로 바뀐다. 일반 저장은 409이며 파일 변화가 없다. 배포 JS로 역할 선택의 변경 또는 상세가 없는 revision 변경을 확인하고, 다시 읽은 뒤 재시도하면 새 참조에서 생성한다. |
| AC-05·07 | 두 호스트의 상태·설치와 승인 결속은 유지한다. Codex AI는 Windows 격리 평가에서 입증될 때까지 확인 토큰 발급과 프로세스 시작 전에 거절한다. 실제 모델·계정 조회는 하지 않는다. |

## 반영 및 국소 검증

- 정책. `_policy_blocks`는 키·값을 읽기 전에 빈 줄, 펜스, 글머리·번호 목록, 표 머리글과 구분 행으로 문맥을 정한다. `_scan_policy`는 그 결과로 실제 설정 위치와 읽기 전용 예시를 판별한다. 같은 키에 별도의 실제 선언이 있으면 그 위치만 편집한다. 일반 저장과 AI 적용은 기존 공유 검사·쓰기 경로를 사용한다.
- 라우팅. 409 응답은 충돌 시 읽은 역할별 선택을 포함한다. 배포 화면은 사용자가 읽었던 선택과 새 선택이 모두 있을 때 두 값을 표시한다. 필드 비교 자료가 없으면 라우팅 문서의 리비전이 바뀌었다고 알린다. 저장과 다시 읽기·재시도는 기존 revision·프로필 해시를 사용한다.
- HTTP·가짜 CLI·DOM 회귀는 `TaskProtectionTests.test_example_in_an_ordinary_list_paragraph_survives_save_and_approved_ai`, `SettingsServerTests.test_first_routing_save_requires_the_displayed_project_reference`, `SetupPageTests.test_page_routing_conflict_reloads_the_reference_before_retry`에 있다. 수정 전에는 첫 시험의 LF·CRLF 두 하위 사례와 라우팅 응답·화면 검사가 각각 실패했다. 수정 뒤 이 세 시험, 기존 파이프 문장 및 기존 정책 형식 시험은 **8/8 통과**했다. 최신 두 모듈(`test_lounge_setup`, `test_quota_window`)은 **77/77 통과**(34.057초), 실패·오류·skip 0이다.
- 사용한 환경은 이 checkout의 Windows Python 3.12.16, 임시 BATON_HOME과 합성 프로젝트, 기록 fake 또는 시험 소유 stub이다. 실제 구독 CLI·계정·모델·GMS 및 원격 Git은 실행하지 않았다.

## 검증 범위와 남은 게이트

- 편집 중 V1은 `stage=in_progress`에서 직접 파일 검사 7개와 선택된 unittest 72/72를 통과했다. CBM의 `CBM_WRONG_ROOT` 결과는 폐기했다. 그래프의 freshness·coverage와 전이 영향은 미확인이다. 배포 JS는 `node --check`, 추적 JSON은 별도 파싱으로 검사했다.
- 최종 소스의 국소 시험 8/8(4.273초)에는 바깥 파이프가 없는 표 머리글, 빈 줄 뒤 같은 목록 안에서 이어지는 들여쓴 예시도 포함한다. 별도 선언이 있는 키, 펜스, 줄바꿈과 이웃 값의 바이트를 대조했다.
- 명시적 V2 범위는 `test_lounge_setup`, `test_quota_window`, `test_quota_window_status`, `test_lounge_server`, `test_lounge_projects`, `test_lounge_session`, `test_lounge_notify`, `test_lounge_launcher`, `test_routing`, `test_flow_skill`, `test_flow_runtime`, `test_setup_docs`, `test_sdd`의 13개 전체 모듈이다. 자동 checkpoint는 잘못된 그래프 root와 `REGRESSION_UNMAPPED` 때문에 V3를 선택했다. 이 작성자 회귀 결과와 고정 후보의 공식 V3는 별도로 추적한다.
- 최종 소스에서 `.venv/Scripts/python.exe -B -X utf8 -m unittest`로 위 모듈을 중복 없이 세 묶음으로 실행했다. `test_flow_runtime`은 76/76(212.782초), `test_sdd`는 39/39(26.905초), 나머지 11개 모듈은 259/259(191.655초)였다. **합계 374/374 통과, 실패·오류·skip 0**이다.
- Task base에 대한 `scripts/check_sdd.py --base bf98e77005e921c3f675893b5bc27001e7146de9`는 PASS(변경 경로 9, 문서 86, Task 39, feature 16, AC 94, provider_calls 0)다. 동일 base의 `git diff --check`와 신규 Task의 공백 검사가 통과했다. 실제 변경은 위 scope 9개 경로와 일치하고 index는 비어 있다.
- 코디네이터가 새 후보를 고정한 뒤 별도 독립 검토와 공식 Windows V3를 진행한다. 원격 CI 및 별도 Codex Windows 격리 평가는 미실행이며 Unit 2·G2는 열려 있다. 코디네이터가 Git을 담당한다.

## 1회차 독립 FAIL 및 2회차 수정 범위

독립 검토 `ctx_c5ce3697f5f2`는 후보 `1fbea0f31cf77d55b1bfb4ed9b07035281550a1e`에서 두 모듈 77/77, 추가 검사 4/5를 기록했다. 목록 속 예시의 일반 저장·AI 적용, 역할만 바뀐 라우팅 충돌 및 다시 읽기 후 저장은 통과했다. 실패한 AC-06·07 사례는 SETUP 5절의 평문 정본에서 공급자 한 줄과 다섯 정책값이 연속하는 경우다. 후보는 공급자 줄을 설명문으로 분류해 GET에서 정본을 인식하지 못했고, 일반 저장과 AI 미리보기 모두 409였다. 같은 HTTP 입력을 Task base에 적용한 대조 시험은 Review 저장과 가짜 Claude 승인 적용에 성공했고 공급자 등 나머지 바이트가 같았다. 당시 Roadmap을 제외한 네 필드가 편집 가능했다.

### 재계획 판단

코디네이터 배정 `task_7f647f60318b` / `ctx_8cf74f7fdab5`에 따라 기존 블록 판정과 파일·승인 결속을 유지한다. 평문 문단에서 SETUP의 공급자 선택으로 확인할 수 있는 메타데이터를 구별하고, 실제 편집 위치는 기존 다섯 정책 키의 값에서만 구한다. 임의의 메모나 설명을 담은 필드까지 일반 설정으로 간주하면 예시가 수정될 수 있다. 이번 회차의 파일은 `src/baton/lounge_setup.py`, `tests/test_lounge_setup.py`, 이 Task다.

수락 사례는 공급자 줄이 처음·중간·끝에 있는 평문 정본의 GET, 일반 저장, 승인된 가짜 AI 적용이다. 다섯 값과 편집 키를 확인하고 각 저장 뒤 선택한 값만 바뀌었는지 파일 전체를 비교한다. 사용자 메모 또는 설명이 붙은 공급자 표기와 함께 등장하는 예시는 두 경로 모두 거절하고, 별도 문단의 실제 값은 계속 편집한다.

### 2회차 반영 및 수락 결과

- `_scan_policy`에서 평문 문단의 공급자 줄 전체가 SETUP의 단일·복수 선택 형식에 맞는지 확인한다. 공급자 줄은 값 편집 위치를 만들지 않는다. 목록·표·펜스의 블록 판정과 Task 보호, 일반 저장·AI 적용의 공통 파일 및 revision 검사는 그대로 사용한다.
- 검토자의 부모 대조 시험을 Task base 모듈로 다시 실행해 **1/1 통과**를 확인했다. 수정 전 이번 회귀 시험에서 앞·중간·끝 세 하위 사례가 모두 GET의 `unsupported`에서 실패했다. 수정 뒤 새 HTTP 시험 **2/2 통과**(각각 세 하위 사례). 영문·한글 공급자 키, 복수 선택, LF·CRLF와 마지막 개행 없는 정본에서 일반 저장은 Review만, 승인된 가짜 Claude 적용은 Review와 SDD만 변경했다. 공급자 줄·이웃 값·줄바꿈을 포함한 전체 파일 바이트가 예상과 일치했다. 사용자 메모·공급자 뒤 설명·앞선 설명문 속 Review는 일반 저장 409, 가짜 AI 적용 `proposal_invalid`였고 별도 SDD는 저장됐다.
- 고정된 1회차 독립 검토 스크립트를 이번 소스에서 재실행한 결과는 **5/5 통과**다. 공급자 혼합 정본에서 다섯 값이 모두 편집 가능했고 일반 저장 200, 승인된 가짜 전달 1회 및 적용을 확인했다. 기존 여섯 정책 형식과, 실제 선언 유무 × 두 목록 형식의 예시 보존을 재검사했다. 역할만 바뀐 경우 및 활성 역할 값이 같은 경우 모두 배포 UI에서 409·파일 불변 후 다시 읽기와 재시도 200을 확인했다.

### 2회차 검증 및 남은 게이트

- Task base 기준 V1 직접 파일 7개와 선택된 unittest **74/74 통과**. 잘못된 CBM root로 전이 영향은 미확인이다. V1 파일 검사에서 빠진 JS와 추적 JSON은 각각 Node 구문 검사와 JSON 파싱을 통과했다. 자동 checkpoint는 `CBM_WRONG_ROOT`와 `REGRESSION_UNMAPPED` 등으로 V3를 선택했다.
- 명시적 영향 범위 V2는 위와 같은 전체 13개 모듈 **376/376 통과**, 실패·오류·skip 0이다. `test_flow_runtime` 76개, `test_sdd` 39개, 나머지 11개 모듈 261개다. 두 호스트 상태·설치와 Codex AI 확인 토큰·프로세스 이전 거절도 포함했다. 임시 프로젝트, 로컬 HTTP, 가짜 공급자와 시험 소유 stub을 사용했다.
- `scripts/check_sdd.py --base`와 `git diff --check`는 Task base `bf98e770` 및 2회차 부모 `1fbea0f3` 모두 통과했다. SDD 변경 경로는 각각 9개와 3개, 문서 86, Task 39, feature 16, AC 94, provider_calls 0이다.
- 코디네이터가 커밋 후보를 고정한 뒤 다른 Codex 검토자의 판정과 해당 후보의 공식 Windows V3가 필요하다. 원격 CI, Unit 2·G2 최종 수락 및 별도 Windows 격리 입증은 열려 있다.

2회차 후보 `c6bdd714`의 독립 판정 `ctx_4e40810aebbc`는 **FAIL**이다. 기존 공급자 사례와 라우팅 충돌은 통과했고 BOM 또는 Orca 선택이 추가된 평문 정본에서 편집이 막혔다. 후속 수락 행렬과 증거는 [FIX-005](task-lounge-web-unit2-fix-005.md)에 기록한다.
