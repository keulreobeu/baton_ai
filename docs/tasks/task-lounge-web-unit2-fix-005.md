# TASK-LOUNGE-WEB-UNIT2-FIX-005 · SETUP 정본의 인코딩과 메타데이터 보존

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-UNIT2-FIX-005"
status = "in_progress"
owner = "라운지 코디네이터 / Codex 작성 워커 / 별도 검토 워커"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
spec_revision = 13
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
parent = "docs/tasks/task-lounge-web-unit2-001.md"
previous_fix = "docs/tasks/task-lounge-web-unit2-fix-004.md"
base = "c6bdd714611ec9e0892130a1c2894b6528ca076c"
scope = ["src/baton/lounge_setup.py", "tests/test_lounge_setup.py", "docs/tasks/task-lounge-web-unit2-fix-005.md", "docs/tasks/task-lounge-web-unit2-fix-004.md", "docs/tasks/task-lounge-web-unit2-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
implementation_acs = ["LOUNGE-WEB-001-AC-05", "LOUNGE-WEB-001-AC-06", "LOUNGE-WEB-001-AC-07"]
```

## 이전 독립 판정

[FIX-004](task-lounge-web-unit2-fix-004.md) 2회차 후보 `c6bdd714`(tree `50f8127e14a7bb337b11733d2e4dcec14f27d47d`)의 독립 판정 `ctx_4e40810aebbc`는 **FAIL**이다. 앞선 예시·라우팅·공급자 회귀 5/5, 기존 두 모듈 79/79, 임시 Chromium 2/2는 통과했다. 추가 HTTP 검사 4/6 중 통과하지 못한 두 사례는 첫 필드 앞에 UTF-8 BOM을 붙인 경우와 같은 문단에 `Orca: enabled`를 넣은 경우다. 각각 GET에서 다섯 값을 모두 잃고 일반 저장·AI 미리보기가 409였다. FIX-004의 시작 base `bf98e770`에서 같은 HTTP 대조 시험 3/3은 Review를 저장·승인 적용했고 네 키를 편집 가능으로 표시했다.

### 재계획 판단

L3 Route A. 코디네이터 배정 `task_6136f848a9bc` / `ctx_1a5915a49f14`에 따라 문서 해석과 값 교체의 기준을 분리한다. [SETUP 5절](../../SETUP.md)은 한 파일에 공급자, Orca, 스킬, 기능 의도, 고정 revision, 정본 경로와 다섯 정책값을 기록한다. 메타데이터의 일괄 직렬화 형식은 정하지 않는다. 식별할 수 있는 설정 표기는 같은 문단의 정책값과 공존할 수 있다. 자유 서술과 예시는 기존 Markdown 문맥으로 보존한다. 편집할 수 있는 값은 [정책 정본](../setup-policies.md)의 Roadmap·SDD·Review·Validation·Checker다. 인코딩 표식은 첫 글자의 열 위치와 분리하고, 원본 바이트의 revision과 경로로 승인을 확인한다.

## 구현 전 수락 행렬

| 계약 | 합성 입력 | 확인할 결과 |
| --- | --- | --- |
| AC-06·07 | 공급자 첫 줄의 BOM 단독, Orca 선택 단독, 둘 모두. BOM 바로 뒤에 실제 정책 키가 있는 경우와 메타데이터의 앞·중간·뒤 배치, LF·CRLF 및 마지막 개행 유무 | GET에 실제 다섯 값이 모두 표시되고 편집 가능하다. 일반 저장과 승인된 가짜 Claude가 각각 요청한 값 하나만 바꾼다. 파일 전체와 주변 파일을 바이트 단위로 대조한다. |
| AC-06·07 | 한 문단의 공급자 선택·Orca 사용 여부·스킬 목록·기능 선택·고정 revision·상대 정본 경로 | 메타데이터는 자체 편집 위치를 만들지 않는다. 공급자·Orca 변경 요청은 두 경로 모두 거절하고 파일을 보존한다. |
| AC-06·07 | 임의 메모, 설명이 붙은 선택, 목록 속 예시, 코드 펜스와 BOM Task. 별도 문단에 실제 이웃 값이 있는 경우 | 설명 속 설정은 거절하고 독립된 실제 값은 바꿀 수 있다. Task와 펜스 본문이 유지된다. 기존 표·목록·단순 값·명시 블록의 정상 저장을 재확인한다. |
| AC-05·06·07 | 기존 두 호스트 상태·설치, 역할만 바뀐 라우팅 충돌 및 재조회 | 호스트별 승인과 409·원문 불변·재시도를 보존한다. 기존 파일 접근을 유지하는 Windows 격리가 입증될 때까지 Codex AI는 확인 토큰·프로세스 전에 거절한다. |

## 반영 및 국소 증거

- `_scan_policy`는 바이트 시작에서 UTF-8 서명을 판별한다. BOM을 제외한 텍스트에서 펜스·블록과 값 위치를 구하고 `_edit_policy`는 입력과 같은 인코딩으로 돌려준다. 첫 줄의 값 수정과 그 줄의 형식을 사용한 새 키 추가에서도 BOM은 한 번만 남는다. 원본 바이트에 대한 경로·revision·Task 검사는 기존 경로를 사용한다.
- 평문 문단에서 문서화된 설정 이름에 맞는 공급자 선택, Orca 상태, 스킬·기능 목록, revision 및 정본 경로를 읽기 전용 메타데이터로 인식한다. 내용을 실행하거나 경로를 열지 않는다. 설명이 붙은 선택과 임의 키는 문단의 예시 판정을 유지한다. 일반 저장과 AI 적용이 쓰기 위치를 정할 때는 기존 다섯 정책 키의 편집 규칙을 사용한다.
- 수정 전 HTTP 회귀에서 BOM 단독·Orca 단독·조합·BOM 첫 줄 정책값의 네 사례가 모두 GET `unsupported`였다. 수정 후 해당 네 사례에서 GET은 다섯 값을 정확히 표시했다. 일반 저장은 Review를 Self에서 Cross로, 승인된 가짜 Claude는 Cross에서 Auto로 바꿨다. 각 단계의 기대 파일 트리와 실제 트리가 일치했다. 공급자와 Orca를 직접 바꾸는 요청은 일반 저장 400, 승인된 가짜 응답은 `proposal_invalid`였고 원문은 같았다.
- 관련 다섯 시험 **5/5 통과**. 이 범위에는 메타데이터 앞뒤의 자유 서술, 펜스로 시작하는 BOM 문서와 승인 후 BOM Task로 바뀐 파일도 들어 있다. 예시·메타데이터·Task 바이트와 별도 실제 설정의 결과를 확인했다.
- 기존 검토 fixture를 같은 checkout의 Python과 합성 프로젝트로 다시 실행했다. FIX-004 시작 base 대조 **3/3**, 1회차 HTTP·배포 JS **5/5**, 2회차 HTTP **6/6**, 실제 headless Chromium **2/2**가 통과했다. 목록 두 종류·별도 실제 선언 유무, 기존 여섯 정책 형식, 역할 변경과 revision 전용 충돌을 포함한다. 브라우저에서 409 뒤 파일 불변, 다시 읽기 후 200과 라우팅 파일 한 개 생성까지 확인했다. 이 재실행은 작성자 증거다.

## 검증 범위와 남은 게이트

- 이 checkout의 Windows Python으로 Task base 기준 V1 직접 파일 검사 6개와 선택된 unittest **77/77**을 통과했다. 추적 JSON은 따로 파싱했다. CBM의 잘못된 root로 전이 영향은 미확인이다.
- 자동 checkpoint의 V2는 `PARTIAL_IMPACT_SCOPE`로 5개 모듈을 선택했다. 전체 모듈 단위로 `tests.test_flow_runtime`, `test_flow_skill`, `test_lounge_setup`, `test_sdd`, `test_setup_docs`를 실행하고 공유 호출자 확인을 위해 같은 `tests` 패키지의 `test_quota_window`, `test_quota_window_status`, `test_lounge_server`, `test_lounge_projects`, `test_lounge_session`, `test_lounge_notify`, `test_lounge_launcher`, `test_routing`을 포함했다.
- V2에서 이 13개 모듈 **379/379 통과**, 실패·오류·skip 0이다. 세 실행 묶음은 `test_flow_runtime` 76개, `test_sdd` 39개, 나머지 11개 모듈 264개다.
- `scripts/check_sdd.py --base c6bdd714611ec9e0892130a1c2894b6528ca076c` PASS(변경 7개, 문서 87개, Task 40개, feature 16개, AC 94개, provider_calls 0). 같은 base의 `git diff --check`, index 및 신규 Task의 공백 검사도 통과했다. 실제 변경 경로는 위 scope와 같다.
- 검증 대상은 임시 BATON_HOME, 합성 프로젝트, 가짜 CLI 및 브라우저의 루프백 페이지다. 고정 후보의 별도 Codex 검토와 공식 Windows V3, 원격 CI, Unit 2·G2 최종 수락 및 별도 Windows 격리 입증이 남았다. 후보 Git 저장은 코디네이터가 담당한다.

## 1회차 독립 판정 및 2회차 재계획

독립 검토 `ctx_120d86b0ed28`은 후보 `c3800e1c85bbff38422ff11e211147638db3f3f3`(tree `0eb1f77ae63e22c1fad644c6fcf5b18b3e6330dd`)에서 **FAIL**이었다. BOM·Orca·여섯 정책 형식은 통과했다. 같은 평문 정본에서 `Feature intent: Agent Teams=on`은 다섯 키, 일반 저장 200, 가짜 Claude 승인 적용에 성공했다. 이름만 `Claude Agent Teams`로 바꾸면 다섯 키가 모두 사라지고 일반 저장·미리보기가 409였다.

### 재계획 판단

코디네이터 배정 `task_031b91b18b17`에 따라 기존 Task의 AC-06·07 안에서 바로잡는다. 한 단어 식별자와 축약명 하나만 기능 이름으로 인식해서 SETUP 3절의 정식 이름을 일반 설명으로 분류한 것이 원인이다. 문서에 나오는 복합 이름, 기존 단일 식별자, 이름에 붙는 상태를 구분한다. 실제 파일을 읽을 때 SETUP 문서에 접근할 필요는 없다. 설명문·임의 설정에는 편집 위치를 열지 않는다. 회차 변경은 `src/baton/lounge_setup.py`, `tests/test_lounge_setup.py`, 이 Task에 한정한다.

수락 검사는 검토자의 정식명·축약명 쌍과 기능 목록이 든 혼합 정본에서 다섯 값의 GET, 일반 저장, 승인된 가짜 Claude 적용을 대조한다. SETUP의 Codex 표시명과 CLI 식별자, Claude의 숫자 상태, 한국어 기능 이름을 포함한다. 설명이 붙거나 기능 이름·상태가 모호한 문단에 대해서는 두 쓰기 경로가 예시와 원문을 보존하는지 확인한다.

### 2회차 수락 결과

| 검사 | 확인한 계약 |
| --- | --- |
| `TaskProtectionTests.test_bom_and_setup_metadata_survive_single_value_saves` | 정식명·축약명 단독과 BOM이 붙은 혼합 정본을 GET으로 읽어 다섯 값을 확인했다. 혼합 목록에는 Codex 한글 표시명, `multi_agent_v2`, `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`, 세션 재개, 스킬 등록, Subagent/팀이 들어 있다. 일반 저장과 승인된 가짜 Claude 적용마다 기대한 값 한 개만 바뀌었고 두 프로젝트의 파일 트리가 기대 바이트와 같았다. |
| `TaskProtectionTests.test_flat_provider_metadata_does_not_make_illustrative_assignments_writable` | 상태 뒤 설명, 미정의 복합 이름, 서술형 상태, 사용자 임의 키를 검사했다. 문단 속 Review는 일반 저장 409, 가짜 응답 적용은 `proposal_invalid`였으며 각 거절 뒤 원문이 같았다. 별도 SDD 값은 저장됐다. |
| `TaskProtectionTests.test_provider_and_orca_are_never_editable_policy_values` | 기능 의도 필드 자체에 대한 일반 저장은 400이었다. 해당 키는 승인 대상에서 제외되고 가짜 응답은 `proposal_invalid`였으며 프로젝트 바이트가 같았다. |

위 세 시험은 **3/3 통과**했다. 검토자의 정식명·축약명 쌍은 수정 전 **1/2**였고 수정 후 두 사례 모두 일반 저장 200, 미리보기 200, 승인된 가짜 전달 1회와 적용을 확인했다. BOM·Orca·여섯 기존 형식을 포함한 동일 검토 스크립트 전체가 **8/8 통과**했다. FIX-004의 HTTP·배포 JS 재실행은 **5/5**, 후속 HTTP는 **6/6**, 역할 충돌·재조회·재시도의 실제 Chromium 검사는 **2/2**였다.

### 2회차 검증과 남은 게이트

- **V1**. Task base 기준 직접 파일 6개, 추적 JSON 파싱, 선택된 unittest **77/77 통과**. CBM의 잘못된 root로 전이 영향은 미확인이다.
- **V2**. 증거 문서 갱신과 겹친 최초 checkpoint 계획은 `STATE_CHANGED`였다. 안정된 상태에서 재계산한 계획은 위와 같은 5개 모듈의 `V2 / PARTIAL_IMPACT_SCOPE`였다. 공유 호출자를 포함한 위 13개 전체 모듈 **379/379 통과**(76 + 39 + 264, 실패·오류·skip 0). 두 호스트 상태·별도 설치 승인, Codex AI의 토큰·프로세스 이전 거절을 포함했다.
- **SDD와 diff**. `check_sdd.py --base` 및 `git diff --check`는 Task base `c6bdd714`와 검토 부모 `c3800e1c` 양쪽 모두 통과했다. 변경 경로는 각각 7개와 3개이고 SDD 문서 87개, Task 40개, feature 16개, AC 94개, provider_calls 0이다.
- 작성자 변경은 미커밋이다. 코디네이터의 후보 고정 뒤 별도 Codex 독립 검토와 공식 Windows V3가 필요하다. 원격 CI, Unit 2·G2 수락과 별도 Codex Windows 격리 입증도 열려 있다.


### 2회차 고정 후보의 최종 로컬 증거

후보 `7cb4190591588ed21cf1c6ebcdda9f8b560c4735`, tree `c01b0498e8fabb70c82dc7b1fb4501d008dd4f84`, 부모 `c3800e1c`, Task base `c6bdd714`를 확인했다.

| 검사 | 결과 | 로컬 보관소 내 증거 |
| --- | --- | --- |
| 별도 Codex 검토 | AC-05~07 검토 범위 PASS, 회귀 82/82 | `reports/lounge-web-unit2-fix5-r2-review/fix5-review/review.md` |
| Windows 오프라인 V3 | 1회, 종료 0, SDD 통과, 1100/1100, 실패·오류·skip 0 | `reports/lounge-web-unit2-fix5-r2-v3/fix5-v3/receipt.json` |
| 배포 Chromium 화면과 이전 검토 사례 | 합성 환경 18/18, 이전 사례 21/21 | 같은 폴더의 `ui-receipt.json`, `review-replays.json` |

보관소는 사용자 프로필의 `orca/archives/baton-lounge/20261207-192819/`이다. 독립 검토 배정은 `ctx_24c911f58b74`, V3 배정은 `ctx_2157f2657405`다. 인수 검토 `ctx_2c0bb9b811dd`의 메모는 `reports/g2-readiness/decision.md`에 있다. FIX-005의 로컬 정정 검증을 마쳤다. Windows에서 Codex AI 설정 요청의 파일 읽기 격리, 원격 CI 및 단위 2 전체 수락은 대기 중이다.
