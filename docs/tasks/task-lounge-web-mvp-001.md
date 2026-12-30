# TASK-LOUNGE-WEB-MVP-001 · Windows 로컬 웹 라운지

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-MVP-001"
status = "in_progress"
owner = "라운지 코디네이터 / 계약 작성 워커 (회차별 기록 참조)"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
scope = ["docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/current.md", "docs/specs/lounge-web-001.md", "docs/plans/lounge-web-mvp.md", "docs/adr/adr-lounge-web-001.md", "docs/sdd/traceability.json", "SETUP.md", "src/baton/__main__.py", "src/baton/lounge_launcher.py", "src/baton/lounge_notify.py", "src/baton/lounge_session.py", "src/baton/lounge_server.py", "src/baton/lounge_projects.py", "src/baton/static/lounge.html", "src/baton/static/lounge.js", "src/baton/static/lounge.css", "tests/test_lounge_launcher.py", "tests/test_lounge_notify.py", "tests/test_lounge_session.py", "tests/test_lounge_server.py", "tests/test_lounge_projects.py", "docs/tasks/task-lounge-web-unit1-001.md"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
base = "d6fbfda26540cd2533031a7882c8aa56545c26b5"

[design_contract]
spec = "docs/specs/lounge-web-001.md"
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
status = "approved / active / accepted"
unit1_task = "docs/tasks/task-lounge-web-unit1-001.md"
unit1_acs = ["LOUNGE-WEB-001-AC-01", "LOUNGE-WEB-001-AC-02", "LOUNGE-WEB-001-AC-03", "LOUNGE-WEB-001-AC-04", "LOUNGE-WEB-001-AC-13"]
spec_revision = 14
unit2_task = "docs/tasks/task-lounge-web-unit2-001.md"
g3_design_task = "docs/tasks/task-lounge-web-g3-design-001.md"
unit3_acs = ["LOUNGE-WEB-001-AC-08", "LOUNGE-WEB-001-AC-09", "LOUNGE-WEB-001-AC-10"]
unit2_fix_task = "docs/tasks/task-lounge-web-unit2-fix-001.md"
unit2_fix2_task = "docs/tasks/task-lounge-web-unit2-fix-002.md"
unit2_acs = ["LOUNGE-WEB-001-AC-05", "LOUNGE-WEB-001-AC-06", "LOUNGE-WEB-001-AC-07"]
amendment_task = "docs/tasks/task-lounge-web-g0-boundary-001.md"
reopen_task = "docs/tasks/task-lounge-web-g0-reopen-001.md"
command_task = "docs/tasks/task-lounge-web-g0-command-001.md"
```

## 현재 단계와 연결

**G2·G3 (2026-12-07).** 사용자는 단위 2를 범위 수락했다. 범위는 두 호스트 상태·개별 설치, 정책 편집, 모의 Claude AI 설정 요청과 관리 정책 고지이며, Codex AI 설정 요청은 격리 입증 전 거절한다. 대상 후보는 `7cb4190`, 로컬 증거는 `fe38a68`이고 원격 CI는 미실행이다([단위 2 Task](task-lounge-web-unit2-001.md)). 같은 승인으로 O5 기본안을 정했다. 단위 3 구현은 [G3 설계 Task](task-lounge-web-g3-design-001.md)의 복구 설계(Spec 개정 14, 1회차 ADR A14는 FAIL, 2회차 ADR A15)가 독립 검토 PASS를 받는 조건으로 승인했다.

G0 승인 뒤 [단위 1](task-lounge-web-unit1-001.md)은 G1 검증 중이다. 개정 9에서 사용자가 정한 같은 버전의 실행·종료와 저장 데이터 보존, FIX-004 후속 검토 범위는 [버전 결정 Task](task-lounge-web-unit1-version-001.md)에 있다. 아래 회차별 기록은 당시 결정과 근거다.

2026-12-07 G2에서 사용자는 라운지 AI를 Codex와 Claude 둘 다 지원하기로 정했다(ADR O2·O3 닫힘, Spec 개정 10). [단위 2 Task](task-lounge-web-unit2-001.md)는 G1 대상 후보 `d33f9b3b`에서 AC-05~07을 구현하고 AC↔시험 대응을 둔다. 그 후보 `f172ed3a`의 Claude 독립 검토 `msg_fa024337db7e`는 FAIL(F1–F9)이었다. [정정 Task](task-lounge-web-unit2-fix-001.md)가 Spec 개정 11로 G2 사용자 결정과 작성자 구현 선택을 나누고 아홉 지적을 정정했다. 새 후보 고정·독립 검토·공식 V3는 대기다. 후속 후보 `a99bd3e9`의 독립 검토 FAIL과 다섯 정정은 [FIX-003](task-lounge-web-unit2-fix-003.md)에서 추적한다. 사용자는 기존 파일 접근 범위를 유지하는 별도 Codex 격리 평가를 승인했다. 격리가 입증될 때까지 Codex AI 설정 요청은 확인 토큰 발급과 프로세스 시작 전에 거절한다. 두 호스트의 상태 확인과 설치는 계속 지원한다. LOUNGE-WEB-001 feature의 traceability 전체 등록은 계획대로 AC-08~12의 실제 시험(단위 3·4) 뒤 한 번 한다.

2026-12-06 단위 1 G1 1회차 작성 워커가 base `6293f560`에서 구현과 오프라인 시험(K/L/A/P/S/N/I 전 사례, V1 99건 통과)을 작업 트리에 남겼다. 커밋·독립 검토·G1 판정은 대기이며 AC↔시험 대응과 미해결 관찰(traceability 부분 등록 불가 등)은 [단위 1 Task](task-lounge-web-unit1-001.md)에 있다. 그 후보 `cac20649`의 V3·관리 검증 실패와 정정 검토 지적 10건은 [단위 1 정정 Task](task-lounge-web-unit1-fix-001.md)가 다룬다. G1 추적은 사용자 결정대로 단위 1 AC의 실제 시험 대응을 영구 Task에 두고, LOUNGE-WEB-001 feature 전체 등록은 단위 2–4가 AC-05~12의 실제 시험을 낸 뒤 한 번 한다.

1회차 고정 후보는 `ae29bc48213a1a62dee4d0bfbec2bd70f455085d`다. 독립 검토 판정은 **FAIL**이며 지적은 F1–F5 5건이다. 검토 배정은 `ctx_4727db3d7e29`, Run 원본 메시지는 `msg_9bab85746846`이다. 2회차는 다섯 지적을 여섯 문서에 일괄 반영했다. 반영 내역은 [ADR Eng Review Amendments A1](../adr/adr-lounge-web-001.md)에 있다.

2회차 고정 후보는 `7f24d5842af1cc4a84e65bd61536b0e1fff9904f`다. 독립 검토(`msg_20e47ca56ce4`)는 F1–F5 반영을 인정했지만 **FAIL**이며 새 차단은 B1 라운지 권한, B2 종료와 복구, B3 실행 오류 표시다. 2026-12-06 사용자는 네 단위를 모두 유지하고 세 차단을 별도 Task로 다루기로 했다. 그 반영(revision 3)은 ADR A2·A3과 [후속 Task](task-lounge-web-g0-boundary-001.md)의 대응표에 있다.

revision 3의 고정 후보는 `de55fdd77f88aae332cf6f60fb735807c7d1e79d`다. 독립 검토(`msg_27130a28d1c5`, 배정 `ctx_c4e78e43d495`)는 **FAIL**이며 지적은 6건(C1–C6)이다. 후속 Task 2회차가 같은 7개 경로에서 revision 4로 반영했다. 반영 내역은 ADR A4와 후속 Task의 C1–C6 대응표에 있다.

revision 4의 고정 후보는 `e1d0615692d7a13f49455e867a09683623953961`이다. 독립 검토(`msg_998c87111584`, 배정 `ctx_1b266426a34b`)는 **FAIL**이며 차단은 2건(세션 유효성과 탭 상태, 첫 알림과 결과 알림)이다. 사용자는 유효한 증명이 남은 복원 탭을 계속 쓰고 네 단위를 유지하기로 했다. 바로가기는 라운지 계정·로그인 화면·비밀번호 없이 자동 입장한다. 재개 Task [TASK-LOUNGE-WEB-G0-REOPEN-001](task-lounge-web-g0-reopen-001.md)이 두 차단과 관련 정지·재시작 결과를 R1–R3으로 revision 5에 반영했다. 반영 내역은 ADR A5와 재개 Task의 대응표에 있다.

revision 5의 고정 후보는 `9060f4e305dd5d4516e3066ec03755eef5176bbc`이다. 독립 검토(`msg_19ab2e88e1ef`, 배정 `ctx_28afc22e68db`)는 **FAIL**이며 로그인 없는 재입장·유효 세션 보존(R1)에는 차단이 없었다. 지적은 창 없는 CLI의 최종 표시(`lounge_stop_timeout` 누락, 성공 무알림 범위, N13의 도달 집합, 진단 식별자 출처)와 확인 없는 `recover`가 판정 1회의 서버 시작·브라우저 열기를 참조한 것이다. 재개 Task 2회차가 R4·R5로 revision 6에 반영했다. 반영 내역은 ADR A6과 재개 Task의 대응표에 있다.

revision 6 고정 후보 `7fb381202766bb1ee8e42938b4afb9675dcfd2cc`의 Codex 독립 검토는 FAIL(`msg_3e7ddbfe1e96`, `ctx_ab574f195877`)이었다. 재개 Task는 `REVIEW_REQUIRED`(작성 2/2)다. 사용자는 창 없는 관리 명령을 포함한 기존 네 단위를 유지하고 고정 후보를 별도 Codex 워커가 재검토하기로 했다.

승인된 Lounge Spec·Plan·ADR과 단위 1 범위를 TOML에 연결했다. `design_contract.unit1_acs`는 제품 수락 기준이다. 현재 SDD 레지스트리는 feature 전체에 실제 테스트 심볼을 요구하므로 기존 SETUP·FLOW 근거를 유지하고 제품 시험은 단위 Task에서 AC별로 추적한다.

| 작업 단위 | Spec AC | 확인할 사용자 동작과 증거 | 게이트 |
| --- | --- | --- | --- |
| 1. 실행 아이콘과 프로젝트 선택 | AC-01~04·13 | 최초 AI SETUP 절에서 전용 venv를 가리키는 바로가기를 임시 사용자 폴더에 만들고, 실제로 다시 실행한다. 다시 누르면 같은 라운지에 연결한다. 느린 서버·시작 중·강제 종료에서도 서버는 하나다. 모델 없이 빈 목록을 연다. 한글·공백 경로, 같은 이름의 서로 다른 worktree, 경로 재사용을 구별한다. Plan 사례 K1–K6, L1–L8, P1–P10, S1–S5. | G0 → G1 |
| 2. AI와 프로젝트 설정 | AC-05~07 | 구독 CLI 하나의 연결 상태와 프로젝트별 다섯 정책·모델 선택을 표시한다. 기존 routing preview를 쓴다. 저장하거나 승인한 설치 뒤에는 실제 상태를 재조회한다. | G2 |
| 3. 요청과 결과 | AC-08~10 | 프롬프트 파일의 입력·대상·권한을 미리 보여 준다. 요청 ID와 버전을 고정한다. 실행·복구는 기준 CLI 진입점으로 한다. 이중 클릭·탭 종료·프로젝트 전환·응답 유실 뒤에도 원래 프로젝트에서 결과를 찾는다. | G3 |
| 4. Windows 통합 | AC-11~12 | 임시 사용자 데이터와 두 프로젝트에서 바로가기부터 결과 재열기까지 검증한다. 설치기·구독 실행기는 fake, 로컬 서버와 HTTP 클라이언트는 실제다. | G4 |

### revision 1 → 2 AC 대응

| revision 1 | revision 2 | 변경 이유 |
| --- | --- | --- |
| (없음) | AC-01 최초 AI SETUP과 실제 바로가기 | F3 |
| AC-01 실행기·단일 인스턴스 | AC-02 실행기·서버 소유권 | F2 |
| AC-02 프로젝트 레지스트리 | AC-03 영구 ID·경로 재사용 | F1 |
| AC-03 HTTP 경계 | AC-04 | 번호만 이동 |
| AC-04~06 | AC-05~07 | 번호만 이동 |
| AC-07 | AC-08 | 번호만 이동 |
| AC-08 실행 수명 | AC-09 실행·복구 진입점 | F4 |
| AC-09~11 | AC-10~12 | 번호 이동. AC-11에 바로가기 시작 추가, AC-12에 launcher 시험 모듈 추가 |

### revision 2 → 3 AC 대응

AC 번호는 바꾸지 않았다. 새 계약은 끝 번호 AC-13으로 더했다.

| AC | revision 3 변경 | 검토 항목 |
| --- | --- | --- |
| AC-02 | 서버 PID 기록, 수명 상태별 조작·결과, 소유권 확인 복구, 프로젝트 Task 보존 | B2, 리디렉터 PID |
| AC-03 | 경로 재사용·재복제 뒤 행별 읽기 전용 이력, 암묵 병합 없음 | 재복제 뒤 이력 |
| AC-04 | 출처 결속 권한 증명, 보호 동작 분류, 수명·무효화, 다시 열기, 음성 판정 사례 | B1 |
| AC-09 | `--recover-running`은 `resume`에만. 라운지 수명과 실행 프로세스 분리 | `resume`/`retry` 플래그, B2 |
| AC-11 | 탭 재열기의 증명 거절, 실행 중 정상 종료와 재열기 | B1, B2 |
| AC-12 | 시험 모듈 `tests.test_lounge_notify`, `tests.test_lounge_session` 추가 | B1, B3 |
| AC-13(신규) | 창 없는 실행의 실패 표시와 알림 계약, 실제 `.lnk` 관측 | B3 |

### revision 3 → 4 AC 대응

AC 번호는 바꾸지 않았다. 지적 C1–C6의 상세는 [후속 Task](task-lounge-web-g0-boundary-001.md)와 ADR A4에 있다.

| AC | revision 4 변경 | 지적 |
| --- | --- | --- |
| AC-02 | 상태표(데이터 홈 사용 불가·종료 중·기록 없음·손상), stop·restart 결과, 진단 스냅숏에 묶인 복구와 핸들 단위 종료, 시작 실패 두 경우 | C1, C2, C5 |
| AC-04 | 무효화를 세션 하나와 서버 전체로 구분, 실행기 전용 종료의 nonce, 거절 고정 코드 | C4, C1 |
| AC-13 | 코드표를 버튼·반환값·선택 결과의 정본으로, 클립보드·로그 열기 제거, 쓸 수 없는 위치의 파일 요구 제거 | C3, C5 |

### revision 4 → 5 AC 대응

AC 번호는 바꾸지 않았다. 상세는 [재개 Task](task-lounge-web-g0-reopen-001.md)와 ADR A5에 있다.

| AC | revision 5 변경 | 항목 |
| --- | --- | --- |
| AC-01 | SETUP 절에서 공급자 CLI 로그인과 라운지 자동 입장을 구분해 안내 | R1 |
| AC-02 | 판정 1회 정의, 복구 2·3·7단계의 닫힌 결과 집합, stop 결과표(8개), restart·recover 결과 | R2, R3 |
| AC-04 | 용어 구분, 세션별 쿠키 이름, 세션 상태표, 복원 탭 유효, `session_ended`, 상한 초과는 가장 오래 쓰지 않은 세션 | R1 |
| AC-05 | 공급자 로그인은 라운지 입장과 별개 | R1 |
| AC-11 | 4단계를 자동 재입장·복원 탭 지속·쿠키만 거절·세션 끝내기 범위로, 5단계에 이전 인스턴스 거절 | R1 |
| AC-13 | (코드, 단계) 키의 첫 알림 표와 결과 알림 표, 다시 시도·복구의 결과 집합, 콘솔 문구 | R2 |

### revision 5 → 6 AC 대응

AC 번호는 바꾸지 않았다. 상세는 [재개 Task](task-lounge-web-g0-reopen-001.md)와 ADR A6에 있다.

| AC | revision 6 변경 | 항목 |
| --- | --- | --- |
| AC-02 | 판정 1회에 서버 시작·브라우저 열기가 포함됨을 명시, 확인 없는 `recover`의 복구 진단 표(상태 조회만, 시작·브라우저·종료 0), 진단 식별자 발급 조건, 동의 전·뒤 효과 분리, stop 응답 불능 행의 다음 행동 | R5, R4 |
| AC-13 | 세 단계(`first`·`final`·`command`), 표시 대상 표, 명령 결과 표(11개 코드, `lounge_stop_timeout` 포함), 호출별 표시 코드 집합, 성공 무알림 범위 | R4 |

### revision 6 → 7 AC 대응

| AC | 반영 | 근거 |
| --- | --- | --- |
| AC-01·02·13 | 호출·상태·효과·표시 행렬과 사례의 행 번호, 단계별 고정 문구 | [후속 Task의 다섯 반례와 독립 대조 절차](task-lounge-web-g0-command-001.md), ADR A7 |

### revision 7 → 8 AC 대응

AC-01은 K1의 COM 증거와 I1의 실행 파일을 연결한다. AC-02·13은 C06의 교체 서버 무응답 결과와 D06·S05·S07의 반례를 [명령 계약 Task](task-lounge-web-g0-command-001.md)와 ADR A8에 연결한다.

## Route

L3 Route A. 브라우저의 프로젝트 선택이 로컬 설치·설정·실행 권한으로 이어지고, 재시작 뒤 같은 요청을 중복 실행할 수 있다. 기존 승인 Plan/ADR(SETUP·FLOW)은 루프백 세션, 프로젝트 레지스트리, 라운지 요청 원장을 덮지 않는다. 따라서 코디네이터 세션의 `plan-eng-review`가 필요하다. 2026-12-06 Route 선택은 코디네이터가 했다. 계약 작성 워커는 1·2회차 모두 Route를 바꾸지 않았다.

### 재계획 판단

해당 없음(2026-12-06, 2회차 갱신). 1회차 독립 검토 FAIL은 같은 Route A 안의 계약 수정 회차다. 코디네이터가 같은 Run에서 작성 2회차로 인계했다. 범위·위험 등급·Route가 바뀌는 재계획 트리거는 발생하지 않았다.

갱신(2026-12-06, 2회차 검토 뒤): 코디네이터가 재계획을 적용했다. 실행기·서버 수명의 같은 근본 원인이 두 회차 연속 차단으로 나왔기 때문이다. 사용자는 범위를 줄이지 않고 세 차단을 [TASK-LOUNGE-WEB-G0-BOUNDARY-001](task-lounge-web-g0-boundary-001.md)로 분리했다. 판단 원문은 그 Task에 보존한다. 위 2회차 판단은 당시 기록으로 남긴다.

revision 6에서 정본과 시험 사이의 차이가 다시 발견됐다. 사용자는 창 없는 관리 명령을 유지하고 [명령 계약 Task](task-lounge-web-g0-command-001.md)에서 호출별 반례를 검토하기로 했다.

## 결정자와 열린 결정

| 항목 | 결정자 | 상태 |
| --- | --- | --- |
| Spec 승인, ADR D1(금고 분리)·D2(실행기·서버 소유권과 수명, 복구의 프로세스 종료 허용)·D3(세션과 출처 결속 권한 증명)·D7(실행 수명·진입점)·D11(창 없는 실행의 알림 형태), O1(새 폴더) | 사용자 | 대기 |
| 전용 실행 아이콘에서 여는 로컬 웹 라운지 | 사용자 | 2026-12-06 결정됨. 재승인 대상 아님 |
| ADR D4·D5·D6·D8·D9(바로가기 생성 방식)·D10, O7(시간 상한 초기값), Plan 게이트·순서, Task 상태 | 코디네이터 설계 검토 | 대기. O7은 revision 3·4·5 값이 2026-12-06 단위 1 초기값으로 채택됨(ADR O7). revision 6은 새 값 없음 |
| O2 로그인 조회 명령, O3 첫 설치 항목(`install_flow_skill.py` 제안), O5 프롬프트 위치 | 사용자(단위 2·3 전) | 대기 |
| O4 실제 브라우저 증거 수단과 단위 1 M1 대화 상자 관측 수단 | 코디네이터(M1은 G1 전, 브라우저는 단위 4 전) | 2026-12-06 설계 검토용으로 결정됨(ADR O4) |
| O6 파일 이름 대소문자 | 코디네이터 | 2026-12-06 결정됨: 소문자 정본 |
| 2회차 고정 후보 독립 검토 | 작성자와 분리된 검토 워커. FLOW-001-AC-04에 따라 다른 모델을 우선한다. provider가 다른 것은 선호이며, 프로젝트 정책의 명시 Cross 조건만 필수다. | 완료: FAIL(`msg_20e47ca56ce4`, 배정 `ctx_e072e47825c8`) |
| 후속 Task 1회차 후보 `de55fdd7`(revision 3) 독립 검토 | 위와 같은 검토자 요건 | 완료: FAIL(`msg_27130a28d1c5`, 배정 `ctx_c4e78e43d495`, 지적 C1–C6) |
| 후속 Task 2회차 후보(revision 4) 독립 검토(F1–F5, B1–B3, C1–C6 재확인) | 위와 같은 검토자 요건 | 완료: FAIL(`msg_998c87111584`, 배정 `ctx_1b266426a34b`, 차단 2건). 재개 Task로 반영 |
| 재개 정책(복원 탭 계속 사용, 자동 입장, 라운지 계정 없음) | 사용자 | 2026-12-06 결정됨(코디네이터 기록) |
| 재개 Task 1회차 후보(revision 5) 독립 검토(F1–F5, B1–B3, C1–C6, R1–R3 재확인) | 위와 같은 검토자 요건 | 완료: FAIL(`msg_19ab2e88e1ef`, 배정 `ctx_28afc22e68db`). R1 차단 없음. 재개 Task 2회차가 R4·R5로 반영 |
| 재개 Task 2회차 후보(revision 6) 독립 검토(F1–F5, B1–B3, C1–C6, R1–R5 재확인) | 위와 같은 검토자 요건 | 완료: FAIL(`msg_3e7ddbfe1e96`). 명령 계약 Task로 인계 |
| 명령 계약 Task 1회차 후보 `0f80733e`(revision 7) | 독립 Codex `ctx_7799f6e472c4` | FAIL(`msg_38f3f6f06518`, 3건) |
| 명령 계약 Task 2회차 후보(revision 8) | 고정 뒤 별도 Codex 검토 워커 | 대기 |

## 다음 구현 게이트

G0에서 다음 조건을 모두 만족해야 단위 1을 배정한다.

1. revision 8 문서 후보를 고정하고 명령 계약 Task base `7fb38120` 기준 SDD와 행별 대조 결과를 기록한다.
2. 코디네이터가 `plan-eng-review`를 하고 결과를 ADR "Eng Review Amendments"에 추가한다. 2회차 코디네이터 검토는 A2로 기록되어 있다.
3. 분리된 검토 워커의 독립 검토가 PASS다. F1–F5, B1–B3, C1–C6, R1–R5 및 명령 계약 Task의 다섯 반례 및 2회차 추가 지적 세 건 재확인을 포함한다.
4. 사용자가 Spec 승인과 위 사용자 결정을 내린다.
5. Spec approved, Plan active, ADR accepted로 바꾸고 Task 연결을 교체한다. 그 뒤 `check_sdd.py --base d6fbfda2`가 PASS다. 후속 Task(경계·재개·명령)은 같은 변경 묶음에서 코디네이터가 닫는다.

단위 1 작성 워커의 입력은 Plan 단위 1의 경로·사례·V1/V2 명령으로 제한한다.

## 코디네이터 인계 기록 (2026-12-06, 원문 보존)

아래는 코디네이터 checkout `lounge-web-mvp-coordinator`의 미커밋 초안 `docs/tasks/TASK-LOUNGE-WEB-MVP-001.md` 본문이다. 작성 워커가 문장을 바꾸지 않고 옮겼다. 형식만 세 가지 바꿨다. 그 초안의 TOML(`status = "draft"`, owner, specs, scope, acs)은 위 TOML로 대체했다. 절 수준은 한 단계 낮추고 초안의 Route 절에 "(코디네이터 초안)"을 붙였다. 이 checkout에 없는 Pro Lite Task 파일 링크는 ID 표기로 바꿨다. 작업 단위 표는 위 표가 Spec AC를 연결해 대체한다.

### 인수와 현재 단계

2026-12-06. 사용자 선택은 전용 실행 아이콘에서 여는 로컬 웹 라운지다. 계획 원본은 `E:/docs/BATON/research/2026-12-06-lounge-local-web-mvp-plan.md`이며 SHA256은 `674112CDD9BDE594DF2F9F56188D693C148351C93308AE89FAF373692883CD37`이다. 코디네이터는 원본 해시, 원격 main과 실행 checkout의 기준 `d6fbfda26540cd2533031a7882c8aa56545c26b5`를 확인했다. 로컬 main은 `772e6621`로 원격보다 31커밋 뒤에 있다.

새 설계 Run은 `run_9a05cd35eeea`다. 기존 인계 `791d3c90`, 정산 설계 `3b9ed264`, 읽기 전용 알림 조회 `41260564`의 관리 Task는 REVIEW_REQUIRED이며 활성 lease가 없다. 이 후보들은 기준 main에 병합되지 않았다. 프로젝트별 최근 요청은 새 계약에서 정의하고, 기존 정산·인계·읽기 전용 조회는 실제 연결 지점이 확인될 때 재사용한다.

### Route (코디네이터 초안)

L3 Route A. 브라우저의 프로젝트 선택이 로컬 설치·설정·실행 권한으로 이어지며, 재시작 후 같은 요청을 중복 실행할 수 있다. 위의 기존 Spec·AC는 착수 근거다. 작성 워커는 LOUNGE-WEB-001의 전용 AC, Plan, ADR과 SDD 추적 관계를 작성한다. 첫 배정은 계약 문서 범위이며 구현은 고정 설계 검토 뒤 별도 단위로 연결한다.

### 착수 전 설계 검토 항목

- `credential_server.py`의 루프백 바인딩, Host·Origin·CSRF 검사를 검토한다. 라운지 요청과 금고의 자격 증명 접근 권한은 별도로 다룬다.
- 프로젝트는 실제 worktree 루트로 식별한다. 기본 작업 폴더 변경, 이동·재연결, 같은 이름의 두 프로젝트에서 저장 대상이 어떻게 결정되는지 검증한다.
- 설치·설정·템플릿 실행은 승인한 대상과 버전에 묶는다. 응답이 유실되거나 백엔드가 재시작하면 기존 실행 근거부터 대조한다.
- 코드·설정·설치의 첫 구현 전 Spec·Plan·ADR, 코디네이터 엔지니어링 검토와 독립 검토를 연결한다. 상시 모니터링·트레이·배포는 후속이다. 원격 게시·PR·병합은 별도 승인 대상이다.

### 배정 기록

기존 `design-state`·`review-final` 라우팅으로 미리보기를 실행했다. 작성·검토 모두 `host_confirmation_missing_or_expired`였고 관리 Task 등록은 `routing_author_blocked:host_confirmation_missing_or_expired`로 거절됐다. 오늘 읽기 전용 호스트 조회에서 ChatGPT 로그인과 Astra high 노출을 확인했다. 계정 플랜 `prolite`는 기준 코드의 Codex 허용 목록 `plus/pro`에 없다. 기존 당일 지원표는 11월 27일 만료됐다. 실제 dispatch는 0건이다.

Pro Lite 지원 Task(`TASK-FLOW-ROUTING-PROLITE-001`)는 별도 Run에서 Codex 작성자가 담당한다. 12월 6일 사용자가 Claude 워커도 쓰도록 지시했다. 그날 Claude Code에서 Pro 구독 로그인, 현재 세션 0%·주간 76% 사용과 추가 크레딧 꺼짐을 확인했다. 웹 설계는 기존 표준 역할에 따라 `claude-opus-5-5 high normal`로 미리보기, 관리 등록, 설정 재조회를 통과했다. 고정 후보의 검토는 다른 워커가 담당한다.

첫 실행 요청은 저장소의 두 배정 슬롯이 사용 중이라 `orca_concurrency_limit`로 대기했다. 하나는 Codex 호환성 작성자, 다른 하나는 Orca에서 종료됐지만 BATON 정산이 남은 기존 정산 설계 검토자다. 현재 웹 설계 Task는 `READY`, 시도 0회이며 슬롯이 반환되면 기존 Run에서 실행한다.

## 코디네이터 인계 기록 갱신분 (2026-12-06, 작성 2회차 배정 시점, 원문 보존)

아래는 같은 코디네이터 초안의 2회차 배정 시점 본문 중 위 원문과 달라진 부분이다. 작성 워커가 문장을 바꾸지 않고 옮겼다. 형식은 두 가지만 바꿨다. 절 수준을 낮췄고, 바뀐 배정 기록 셋째 문단만 따로 표시했다. 1회차 원문의 셋째 문단은 위에 그대로 남겨 두 이력을 보존한다.

### 배정 기록 셋째 문단 (갱신)

첫 실행 요청은 저장소의 두 배정 슬롯이 사용 중이라 `orca_concurrency_limit`로 대기했다. Codex 작성 배정 정산 후 같은 웹 설계 Run에서 첫 작성 워커를 실행했다. BATON 재조회에서 `ctx_02c696afa632`의 단계는 `running`이었다. Orca Task `task_f97a16f81d77`은 실제 모델을 `claude/claude-opus-5-5`로 보고했고 작업 지시 수락과 작업 중 상태를 확인했다. effort는 등록된 요청값 `high`다.

### G0 코디네이터 설계 검토

Claude 작성 결과의 여섯 경로를 기준 커밋과 대조했고 검토용 복사본의 파일 해시를 원본과 비교했다. Task의 `in_progress`는 설계 작업 상태이며 Spec 승인은 별도다. 새 문서의 정본 파일명은 작성본의 소문자를 채택한다. 기존 코디네이터 초안은 별도 checkout에 보관한다.

| 항목 | 작성 후보에서 확인한 내용 | 다음 작성 회차의 수락 조건 |
| --- | --- | --- |
| 실행 아이콘 | 원 계획 1단위는 AI가 Windows 바로가기를 준비하고 여는 데까지다. 제안 D9·L5는 실행 명령 출력만 검증한다. AGENTS.md의 출력 한정은 작업 스케줄러에 적용된다. | 임시 사용자 폴더에서 바로가기 생성·재실행과 대상 전용 인터프리터, 한글·공백 경로, 기존 바로가기 보존을 검증한다. 사용자 PC에 실제 설치하는 단계는 구분한다. |
| 프로젝트 ID | D4는 첫 ID를 경로 해시로 만들고 이동 후에도 유지한다. A가 이동한 뒤 다른 worktree B가 원래 경로를 사용하면 같은 첫 ID가 계산된다. | A/B가 각자의 이력과 설정을 보존하도록 별도 영구 ID와 중복 확인 규칙을 명시하고 경로 재사용 사례를 추가한다. |
| 재시작 | D2는 응답이 없으면 기존 인스턴스 정보를 교체하지만 L2·L3는 느린 응답 또는 시작 직후의 두 번째 실행기를 다루지 않는다. | 일시 지연·시작 중·종료를 구별할 수 있는 소유권 기준과 두 실행기가 서로의 상태를 덮어쓰지 않는 오프라인 검사를 추가한다. |
| 실행 경로와 검토 요건 | D7이 예시로 든 `baton runtime dispatch`는 기준 CLI에 없다. G0 표는 다른 provider를 의무로 쓰지만 FLOW-001-AC-04는 별도 검토자를 요구하고 다른 모델을 우선한다. | 기존 `baton run --task` 경로를 사용한다. 별도 검토자와 provider 선호를 구분하고 프로젝트에 명시된 Cross 조건만 추가한다. |

#### 작성 2회차 인계

고정 후보 `ae29bc48213a1a62dee4d0bfbec2bd70f455085d`에 대한 독립 검토는 FAIL이다. Run의 원본 메시지 `msg_9bab85746846`에서 검토 배정 `ctx_4727db3d7e29`, 후보, 지적 5건을 대조했다. 기존 BATON의 전체 받은편지함 조회는 `orca_response_too_large`로 별도 실패했다.

다음 작성 워커는 기존 여섯 문서에서 위 표를 일괄 수정한다. F1은 경로 재사용 시 A/B 이력 보존, F2는 느린 서버·시작 중과 실행기 강제 종료 후 잠금 복구, F3은 최초 AI SETUP부터 임시 사용자 폴더에서 만든 실제 바로가기 재실행까지의 AC, F4는 실제 실행·복구 진입점, F5는 독립 검토 요건의 잘못된 인용이다. G0 초안과 현재 Task에서 첫 후보 및 판정을 짧게 기록하고 O6는 소문자 정본으로 결정한다. 현재 작업 상태 `in_progress`를 유지하고 Spec은 사용자 결정 전까지 초안으로 둔다. 이미 정해진 실행 아이콘을 사용자에게 재승인시키지 않는다. 고정 전후 비교, Task-base SDD와 설계 회귀 검사를 남긴다. 제품 구현은 G0 검토 뒤에 다룬다.

## 실제 배정된 작성자 (2026-12-06)

### 6회차(재개 Task 2회차)

Orca Task `task_1db0cfb709cf`, dispatch `ctx_dfd3e577fc93`. 작성 기록·모델 관측·검증은 [재개 Task](task-lounge-web-g0-reopen-001.md)에 있다.

### 5회차(재개 Task 1회차)

Orca Task `task_e651a32bc143`, dispatch `ctx_6d0072eee66a`. 작성 기록·모델 관측·검증은 [재개 Task](task-lounge-web-g0-reopen-001.md)에 있다.

### 4회차(후속 Task 2회차)

Orca Task `task_ebaccb668439`, dispatch `ctx_980b57c9055a`. 작성 기록·모델 관측·검증은 [후속 Task](task-lounge-web-g0-boundary-001.md)에 있다.

### 3회차(후속 Task 1회차)

Orca Task `task_408e48b74a6e`, dispatch `ctx_732a2da9d8c3`. 작성 기록·모델 관측·검증은 [후속 Task](task-lounge-web-g0-boundary-001.md)에 있다.

### 2회차

- Orca: 코디네이터 세션 `1679343d-c51b-47c7-8dc5-a94a8ad13bb8`, Task `task_0b423f018fa7`, dispatch `ctx_dfac51715f2d`. worktree와 branch는 1회차와 같은 `TASK-LOUNGE-WEB-MVP-001-author`, `keulreobeu/TASK-LOUNGE-WEB-MVP-001-author`다. HEAD는 `d6fbfda2`이며 1회차 미커밋 문서 6개가 남아 있었다. 그 내용은 고정 후보 `ae29bc48`과 같았다(`git diff ae29bc48 -- docs/` 빈 출력, 미추적 파일 해시 일치).
- 1회차 후보 커밋 `ae29bc48`은 이 worktree의 branch가 아니라 `codex/lounge-web-g0-candidate`와 `keulreobeu/TASK-LOUNGE-WEB-MVP-001-review`에 있다. 2회차는 그 branch를 바꾸지 않았다.
- Provider 세션 관측: Claude Code가 보고한 모델은 `claude-opus-5-5`다. effort와 speed는 세션 안에서 확인할 수 없어 `unknown`이다. Orca가 보고한 모델 값은 이 터미널에서 받지 못해 `unknown`이다. 확인된 불일치는 없다.
- 실제 모델·GMS 테스트 호출 0회, 원격 Git 0회, 커밋 0회, 하위 워커 0명. 독립 검토 원본 메시지 `msg_9bab85746846`은 직접 읽지 않았고, 코디네이터 초안에 요약된 F1–F5를 입력으로 썼다.
- Pro Lite 지원 Task(`TASK-FLOW-ROUTING-PROLITE-001`)는 다른 checkout의 소유다. 2회차도 그 파일과 이력을 만들거나 바꾸지 않았다.

### 1회차

- Orca: 코디네이터 세션 `1679343d-c51b-47c7-8dc5-a94a8ad13bb8`, Task `task_f97a16f81d77`, dispatch `ctx_02c696afa632`, worktree `TASK-LOUNGE-WEB-MVP-001-author`, branch `keulreobeu/TASK-LOUNGE-WEB-MVP-001-author`, HEAD `d6fbfda2`(clean에서 시작).
- 요청 조합(코디네이터 기록): Claude `claude-opus-5-5`, effort high, speed normal.
- Provider 세션 관측: Claude Code가 보고한 모델은 `claude-opus-5-5`다. effort와 speed는 세션 안에서 확인할 수 없어 `unknown`이다. Orca가 보고한 모델 값은 이 터미널에서 받지 못해 `unknown`이다. 확인된 불일치는 없다.
- 실제 모델·GMS 테스트 호출 0회, 원격 Git 0회, 커밋 0회, 하위 워커 0명.
- Pro Lite 지원 Task는 다른 checkout(`lounge-web-mvp-coordinator`)의 소유이며 이 checkout은 그 파일과 이력을 만들거나 바꾸지 않았다. 두 Task의 이력은 각자의 파일에 보존된다.

## 검증 기록

### 2회차 (2026-12-06)

환경 변수는 `PYTHONDONTWRITEBYTECODE=1`이며, 새 `__pycache__`는 생성되지 않았다.

| 명령 | 결과 |
| --- | --- |
| `sha256sum E:/docs/BATON/research/2026-12-06-lounge-local-web-mvp-plan.md` | `674112CD…83CD37`, 브리프와 일치 |
| 시작 상태 대조: `git diff ae29bc48 -- docs/`와 미추적 4개 파일의 해시 비교 | 1회차 고정 후보와 같음 |
| 고정 전후 비교: `ae29bc48`에서 작업 파일로 `git diff --no-index --numstat` | Spec +95/−28, Plan +111/−44, ADR +95/−28, Task +60/−18(작성자 기록·검증 절 추가 전 측정). `current.md`는 Lounge 문단 1줄 교체. `traceability.json`은 변경 없음(문서 4개 등록 유지, features 미등록) |
| `PYTHONPATH=src python -X utf8 scripts/check_sdd.py --base d6fbfda26540cd2533031a7882c8aa56545c26b5` (최종 파일 기준) | PASS: documents 71, features 16, acs 94, tasks 24, changed_paths 6, provider_calls 0 |
| `PYTHONPATH="src;." python -X utf8 -m scripts.spec_kit_map create <scratchpad>` 뒤 `check` | 둘 다 PASS(files 164, provider_calls 0) |
| `PYTHONPATH=src python -X utf8 -m unittest tests.test_sdd tests.test_ci_plan tests.test_setup_docs` | Ran 134, OK, 실패·오류·skip 0 |
| `rg "다른 provider\|runtime dispatch"`로 새 문서 검색 | 이전 지적을 설명하는 ADR 맥락·A1 표에만 남음. 게이트·결정 본문에는 없음 |

인터프리터 제약은 1회차와 같다. 이 worktree에는 checkout 전용 `.venv`가 없어 PATH의 Python 3.12.16(`E:/baton_ai/.venv`)을 바꾸지 않고 썼다. 이 검사는 문서 계약의 정적 검사와 설계 회귀이며 Spec AC 통과 증거가 아니다. 공식 V2/V3 증거로 쓰려면 checkout 전용 환경에서 다시 실행해야 한다.

### 1회차

| 시점 | 명령 | 결과 |
| --- | --- | --- |
| 2026-12-06 | `sha256sum E:/docs/BATON/research/2026-12-06-lounge-local-web-mvp-plan.md` | 브리프의 해시와 일치 |
| 2026-12-06 | `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -X utf8 scripts/check_sdd.py --base d6fbfda26540cd2533031a7882c8aa56545c26b5` | PASS: documents 71, features 16, acs 94, tasks 24, changed_paths 6, provider_calls 0 |
| 2026-12-06 | 같은 검사, `--base` 없이(HEAD와 작업 파일) | PASS, 위와 같은 수치 |
| 2026-12-06 | 같은 검사, 이 Task 상태만 `draft`로 바꾼 메모리 내 대조 | FAIL `CHANGE_WITHOUT_UPDATED_TASK`. 문서 변경에도 진행 상태의 소유 Task가 필요해 `in_progress`를 썼다. |
| 2026-12-06 | `PYTHONPATH="src;." python -X utf8 -m scripts.spec_kit_map create <scratchpad>` 뒤 `check` | 둘 다 PASS(files 164). 이 Task는 SETUP-001·FLOW-001 보기에만 나타남 |
| 2026-12-06 | `PYTHONPATH=src python -X utf8 -m unittest tests.test_sdd tests.test_ci_plan` | Ran 131, OK, skip 0 |

### 작성 워커 검증

- 인터프리터: 이 worktree에는 checkout 전용 `.venv`가 없다. PATH의 Python 3.12.16(`E:/baton_ai/.venv`, 다른 checkout의 환경)으로 표준 라이브러리 검사만 실행했다. `PYTHONPATH`로 이 checkout의 소스를 앞에 두었고, 그 환경은 바꾸지 않았다. 공식 V2/V3 증거로 쓰려면 이 checkout 전용 환경에서 다시 실행해야 한다.
- 이 기록은 문서 계약의 정적 검사다. 라운지 코드·시험은 아직 없으므로 Spec AC의 통과 증거가 아니다. 모델·GMS 호출, 원격 Git, 설치, 커밋은 0회다.
