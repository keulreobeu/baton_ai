# TASK-LOUNGE-WEB-G0-BOUNDARY-001 · 라운지 G0 경계 보완 (권한·수명·실행 오류 표시)

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-G0-BOUNDARY-001"
status = "in_progress"
owner = "라운지 코디네이터 / 계약 작성: Claude Code 워커(claude-opus-5-5)"
level = 3
specs = ["docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
plan = "docs/plans/multi-agent-flow.md"
adr = "docs/adr/ADR-FLOW-001.md"
scope = ["docs/specs/lounge-web-001.md", "docs/plans/lounge-web-mvp.md", "docs/adr/adr-lounge-web-001.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/task-lounge-web-g0-boundary-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
base = "7f24d5842af1cc4a84e65bd61536b0e1fff9904f"
parent_task = "docs/tasks/task-lounge-web-mvp-001.md"

[design_contract]
spec = "docs/specs/lounge-web-001.md"
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
status = "draft / draft / proposed"
spec_revision = 4
prior_candidates = ["ae29bc48213a1a62dee4d0bfbec2bd70f455085d", "7f24d5842af1cc4a84e65bd61536b0e1fff9904f", "de55fdd77f88aae332cf6f60fb735807c7d1e79d"]
review_receipt = "msg_20e47ca56ce4"
candidate_review_receipt = "msg_27130a28d1c5"
```

## 목적과 연결

[TASK-LOUNGE-WEB-MVP-001](task-lounge-web-mvp-001.md)의 G0 2회차 독립 검토가 남긴 차단 세 건을 고치는 영구 후속 Task다. 2026-12-06 사용자는 라운지 MVP 네 작업 단위를 모두 유지하고, 세 차단은 이 별도 Task에서 다루기로 승인했다. 읽기 전용 1차 출시로 범위를 줄이는 선택은 하지 않았다.

| 항목 | 값 |
| --- | --- |
| 이전 G0 부모 후보 | `7f24d5842af1cc4a84e65bd61536b0e1fff9904f` (tree `1ee794266589c056a325096757d80eec935c404d`, 부모 `ae29bc48`). 이 Task의 base다 |
| 1회차 후보 | `ae29bc48213a1a62dee4d0bfbec2bd70f455085d`, 독립 검토 FAIL F1–F5(`msg_9bab85746846`) |
| 2회차 검토 영수증 | `msg_20e47ca56ce4`, 배정 `ctx_e072e47825c8`, Orca Task `task_686ea4d4e178`. 판정 FAIL. F1–F5 반영 인정, 새 차단 3건 |
| 이 Task 1회차 후보 | `de55fdd77f88aae332cf6f60fb735807c7d1e79d`(tree `fd2f09e3c6610983b0d04957b66bc7c6104857b0`, 부모 `7f24d584`). Spec revision 3. 독립 검토 `ctx_c4e78e43d495` FAIL, 지적 6건 C1–C6(`msg_27130a28d1c5`). 같은 후보의 Codex Windows 오프라인 V3 배정 `ctx_474d81392475` |
| 코디네이터 판단 | 아래 "코디네이터 A2와 재계획 원문" 절(1회차)과 "2회차 작성 지시" 절. 두 번 모두 L3 Route A 안의 재계획 |
| 원 Task 상태 | `in_progress`(설계 작업). 관리 Task 작성 시도 2/2, Unit 1 구현 보류 |
| 제품 계약 | [Spec](../specs/lounge-web-001.md) draft revision 4(1회차 후보는 revision 3), [Plan](../plans/lounge-web-mvp.md) draft, [ADR](../adr/adr-lounge-web-001.md) proposed. 사용자 Spec 승인 대기 |

TOML의 `specs`·`plan`·`adr`는 원 Task와 같이 설계 착수 근거인 기존 승인 계약을 가리킨다. 라운지 문서는 승인 전이라 `design_contract`에만 둔다. 이 Task는 문서 7개만 바꾼다. 제품 코드, 시험 코드, 설치, 실행은 하지 않는다.

## 수락 기준

| ID | 기준 |
| --- | --- |
| G0B-AC-01 | 네 단위 MVP 전체와 이전 수정(F1–F5)을 유지한다. 수정한 세 계약을 Spec·Plan·ADR·이 Task에서 같은 이름으로 추적하고, 이전 후보와 남은 승인 게이트까지 연결한다. |
| G0B-AC-02 | 출처 결속 세션 권한을 정의한다. 쿠키만 있음, 증명 없음·만료, 다시 열기를 포함한 음성 오프라인 판정 사례를 정의한다. |
| G0B-AC-03 | 소유권을 확인하는 정상 종료, 응답 불능 복구, 재시작을 정의한다. 무관한 프로세스와 실행 중인 프로젝트 Task를 보존하고, 소유한 서버 PID와 실행기 PID를 구분한다. |
| G0B-AC-04 | 창 없는 실행의 실패를 보이고 조작할 수 있게 한다. 제한된 알림 계약, 오프라인 검사, 실제 Windows 바로가기 관측을 정의한다. |

## 수락 기준과 증거 대응

증거는 현재 후보의 문서 절과 G1에서 생길 시험이다. 이 Task가 끝나도 시험은 없으며, 시험 통과는 G1의 증거다.

| 수락 기준 | Spec | ADR | Plan 사례 | 이 후보의 증거 | G1 증거(예정) |
| --- | --- | --- | --- | --- | --- |
| G0B-AC-01 | "목적과 상태"의 revision 3·4 문단. AC-01~12 유지, AC-13 추가 | A1 표 유지, A2, A3·A4 표 | G0 게이트 행, 단위 1–4, 검토 초점 ①–⑦ | 아래 차단 대응표와 C1–C6 대응표, [원 Task](task-lounge-web-mvp-001.md)의 revision 2 → 3 → 4 대응표, 검증 기록의 `check_sdd.py` 두 base PASS | 해당 없음(계약 일관성) |
| G0B-AC-02 | AC-04(보호 동작 분류표, 수명과 무효화의 세션 하나·서버 전체, 다시 열기, 음성 사례 목록) | D3 행, "D3 상세"의 판정 순서·무효화 | A1–A18(A7 두 세션), S2, S3, L10, L11(두 세션), L25 | 보호 동작 분류표, 수명·무효화, 판정 순서, 다시 열기 규칙 | `tests.test_lounge_session`, `tests.test_lounge_server` |
| G0B-AC-03 | AC-02의 "서버 PID"·상태표·정상 종료와 재시작·응답 불능 복구 1–7·시작 실패, AC-09 마지막 두 문단 | D2 행, "D2 상세"의 서버 PID·시작 지연과 시작 실패·정상 종료와 재시작·응답 불능 복구, D7 분리 시작 | K7, L9–L26, L18b, 단위 3의 복구 argv·`submitting`·복구 뒤 관찰, AC-11 5단계 | 상태표, 진단 스냅숏과 동의 뒤 재판정, 핸들 단위 종료 대상 제한 | `tests.test_lounge_launcher`, `tests.test_lounge_requests` |
| G0B-AC-04 | AC-13 코드표(버튼·반환값·선택 결과·실패 결과)와 알림 계약, AC-02 "시작 실패" | D11 행, "D11 상세", O4 | N1–N11, I0–I4, M1, L17–L21, L23 | 코드표, 표시 경로 선택, 개수·길이 제한, 노출 금지, `.lnk` 관측 순서 | `tests.test_lounge_notify`, `tests.test_lounge_launcher`(I), M1 관측 기록 |

### 차단·부수 항목 대응

| 검토 항목 | 바꾼 계약 | 위치 |
| --- | --- | --- |
| B1 라운지 권한 | 쿠키는 세션 위치만. 권한은 출처별 `sessionStorage`의 증명 헤더로만. 발급은 입장 토큰 교환 하나 | Spec AC-04, ADR D3, Plan A1–A18 |
| B2 종료와 복구 | 정상 종료·재시작·응답 지연·응답 불능의 조작과 결과. 생성 시각·이미지로 소유권 확인 뒤 서버 PID 하나만 종료 | Spec AC-02, ADR D2·D7, Plan L9–L18 |
| B3 실행 오류 표시 | 알림 계층과 `MessageBoxW`, 최대 2개, 고정 문구, 실제 `.lnk` 관측 | Spec AC-13, ADR D11, Plan N·I·M1 |
| 부수: `--recover-running` | `resume`에만 있음. `retry`에는 없음 | Spec AC-09, ADR 맥락 표, Plan 단위 3 |
| 부수: 재복제 뒤 이력 | 행별 읽기 전용 이력, 암묵 병합 없음 | Spec AC-03, ADR D4 상세, Plan P11·P12 |
| 부수: 리디렉터 PID | `server_pid`는 서버가 기록, `launcher_child_pid`는 진단용 | Spec AC-02, ADR D2 상세, Plan K7·L13 |

### 2회차 작성: C1–C6 대응

1회차 후보 `de55fdd7`의 독립 검토 지적 여섯 건이다. 이름은 이 Task에서 붙였다. 상세 변경은 [ADR A4](../adr/adr-lounge-web-001.md)에 있다.

| 지적 | 수락 기준(코디네이터) | 바꾼 절 | 사례 |
| --- | --- | --- | --- |
| C1 복구 동의의 대상 | 동의 뒤 진단 인스턴스 재대조와 건강 재확인. 바뀌었거나 회복됐으면 종료 요청·강제 종료 0. 검증한 핸들만 사용. 대화 상자 중 교체·회복 두 사례 | Spec AC-02 복구 1–7, ADR D2 "응답 불능 복구" 1–6, D3 판정 3단계 | L12, L20, L21, L22, L25, L26 |
| C2 종료 중 상태 | 화면 종료와 아이콘 재실행 겹침, 정상 종료·재시작 유예 초과의 결과와 다음 행동. 종료 중 복구 제안 금지. 기록 누락·손상 | Spec AC-02 상태표("종료 중", "기록 없음·손상")와 "정상 종료와 재시작", ADR D2 "정상 종료와 재시작", O7 | L9, L19, L23, L24 |
| C3 창 없는 실행기의 조작 | 코드별 실제 버튼·선택 결과·실패 시 동작을 세 문서에서 하나로. 입장 토큰 주소를 클립보드로 보내지 않음. 동작하지 않는 선택지 제거. 다중 버튼 반환값 명시 | Spec AC-13 코드표(정본)와 반환값 해석, ADR D11 버튼 플래그·반환값 상수와 노출 금지 | N3, N6, N9, N10, N11, L17, M1 |
| C4 로그아웃 범위 | 세션 하나의 로그아웃과 서버 종료·재시작의 전체 무효화 구분. 두 독립 세션으로 확인 | Spec AC-04 "수명과 무효화", ADR D3 "무효화" | A7, L11 |
| C5 시작 실패 관측 | 데이터 홈이 파일이라 잠금도 못 잡는 경우(서버 시작 0)와 서버 시작 뒤 실패(1)를 나눔. 쓸 수 없는 위치에 오류 파일 요구 금지 | Spec AC-02 "시작 실패"와 상태표 첫 행, AC-13 알림 계약, ADR D2 "시작 지연과 시작 실패", D11 제한 | L18, L18b, N7, I3 |
| C6 추적 문서 | 부모 Task의 현재 revision이 실제 Spec·TOML과 일치. 과거 revision 기록 보존 | 원 Task "현재 단계와 연결"·TOML, 이 Task TOML·연결 표, `current.md` | 해당 없음(문서 대조) |

추가 정합 두 건: `launcher_child_pid`는 서버가 알 수 없어 `instance.json` 필드에서 뺐다(K7, L13). `Sec-Fetch-Site` 불일치와 실행기 전용 거절의 고정 코드를 정했다(A10, A16, L25).

## Route

L3 Route A. 원 Task와 같은 위험 경계(로컬 실행 권한·프로세스 종료·중복 실행)를 다룬다. 기존 승인 Plan/ADR(SETUP·FLOW)은 라운지 권한 증명과 서버 수명을 덮지 않는다. 그래서 코디네이터 `plan-eng-review`와 분리된 독립 검토가 필요하다. Route 선택과 재계획은 코디네이터가 했고 작성 워커는 바꾸지 않았다.

### 재계획 판단

2026-12-06 코디네이터가 재계획을 적용했다. 원문은 아래에 보존한다. 같은 근본 원인(실행기·서버 수명)이 두 회차 연속 차단으로 나왔다. 사용자 결정으로 범위는 줄이지 않고, 세 계약의 보완과 독립 검토를 이 Task로 분리했다. 작성 워커는 이 판단을 바꾸지 않았다.

갱신(2026-12-06, 1회차 후보 검토 뒤): `de55fdd7`의 독립 판정은 FAIL(지적 6건)이다. 코디네이터는 원인을 "진단 시점, 사용자 선택 시점, 실행 직전 상태가 달라지는 경우와 각 동작의 실제 결과를 한 기준으로 대조하지 않음"으로 정리했다. 네 제품 단위와 기존 승인 범위, L3 Route A, 허용 7경로를 유지하고 여섯 건을 2회차에서 한꺼번에 반영하게 했다. 작성 워커는 이 판단을 바꾸지 않았다. 출처는 아래 "2회차 작성 지시" 절이다.

## 남은 결정과 승인 게이트

| 항목 | 결정자 | 상태 |
| --- | --- | --- |
| Spec revision 4 승인, ADR D1·D2(복구의 프로세스 종료 허용 포함)·D3·D7·D11(알림 형태), O1 | 사용자 | 대기 |
| ADR D4·D5·D6·D8·D9·D10, Plan 사례 | 코디네이터 설계 검토 | 대기 |
| O7 시간 상한 초기값 | 코디네이터 | revision 3의 값은 2026-12-06 구현 착수 초기값으로 채택. revision 4가 더한 종료 대기 15초·종료 정체 60초는 대기 |
| O4 M1 대화 상자 관측 수단과 단위 4 브라우저 증거 | 코디네이터 | 2026-12-06 설계 검토용으로 결정됨(ADR O4). 실제 관측은 G1·단위 4에서 |
| O2·O3·O5 | 사용자(단위 2·3 전) | 대기 |
| 1회차 후보 `de55fdd7` 독립 검토 | 작성자와 분리된 검토 워커 | 완료: FAIL(`msg_27130a28d1c5`, 배정 `ctx_c4e78e43d495`) |
| 2회차 후보의 독립 검토(F1–F5, B1–B3, C1–C6 재확인) | 작성자와 분리된 검토 워커. 다른 모델 우선 | 완료: 후보 `e1d0615692d7a13f49455e867a09683623953961`, FAIL(`msg_998c87111584`, Orca Task `task_d1b20214636d`, 배정 `ctx_1b266426a34b`, 차단 2건). 아래 "후속: G0 재개" 절 |

G0 통과 조건은 원 Task의 "다음 구현 게이트"와 같다. 추가로 이 후보의 고정 SHA, 그 SHA의 독립 검토 PASS, `check_sdd.py`의 `d6fbfda2`·`7f24d584` 두 base PASS가 필요하다. G0 통과 시 이 Task는 코디네이터가 닫고, 원 Task의 연결 교체는 원 Task 절차를 따른다.

## 후속: G0 재개 (2026-12-06)

이 Task 2회차 후보 `e1d06156`(Spec revision 4)의 독립 검토는 FAIL, 차단 2건이다. 코디네이터가 재계획을 적용하고 사용자 재개 정책 결정을 받은 뒤 영구 후속 Task [TASK-LOUNGE-WEB-G0-REOPEN-001](task-lounge-web-g0-reopen-001.md)(base `e1d06156`, 부모 [TASK-LOUNGE-WEB-MVP-001](task-lounge-web-mvp-001.md))을 등록했다. 두 차단(R1 세션 유효성과 탭 상태, R2 첫 알림과 결과 알림)과 관련 정지·재시작 결과(R3)는 그 Task가 Spec revision 5로 반영한다. 이 Task의 B1–B3·C1–C6 기록과 위 게이트는 이력으로 그대로 둔다. 이 Task의 G0 종료는 재개 Task 후보의 G0 통과와 함께 코디네이터가 한다. 상태(`in_progress`)는 작성 워커가 바꾸지 않았다.

## 코디네이터 A2와 재계획 원문 (2026-12-06, 원문 보존)

아래는 코디네이터 checkout `lounge-web-mvp-coordinator`의 미커밋 초안 `docs/tasks/TASK-LOUNGE-WEB-MVP-001.md`에서 해당 절을 문장 그대로 옮긴 것이다. 읽은 시점의 파일 SHA-256은 `de66a35beb67e8fee97d99146f09bbe3366b11f3dade76bb5b9d1d1d5a908351`이다. 절 수준만 한 단계 낮췄다.

#### A2 · 2회차 코디네이터 검토

Claude 작성 배정 `ctx_dfac51715f2d`가 1차 후보의 여섯 경로 안에서 수정했다. D4의 UUID와 P9·P10은 경로 재사용과 식별 실패를 다룬다. D2의 두 OS 잠금과 L2–L7은 지연·시작 경쟁·강제 종료를 구분한다. AC-01과 K1–K6은 최초 SETUP, 한글·공백 경로의 실제 바로가기 생성, 기존 파일 보존 및 전용 인터프리터 재실행을 명시한다. D7·D8의 진입점은 기준 CLI와 일치한다. G0는 독립 워커를 요구하고 다른 모델을 우선한다. 설계 내용에서 1차 지적 5건의 반영을 확인했다.

K2는 바로가기에서 읽은 대상과 인자를 실행한다. 사용자가 누르는 아이콘 동작은 Windows 통합 단계에서 임시 사용자 폴더의 `.lnk` 자체를 열어 별도 관측한다. 실제 제품 동작과 사용자 Spec 승인은 대기 중이다. 2회차 고정 후보의 독립 판정은 별도로 기록한다.

2회차 BATON 체크포인트는 `validation_passed=true`다. 기존 후보 `ae29bc48`의 자식인 로컬 커밋 `7f24d5842af1cc4a84e65bd61536b0e1fff9904f`를 후보로 등록했다. 6개 허용 경로의 Task-base 해시가 작성본과 같고 후보 tree는 `1ee794266589c056a325096757d80eec935c404d`다.

독립 재검토 배정 `ctx_e072e47825c8`(Orca Task `task_686ea4d4e178`)은 전용 review-2 checkout의 HEAD `7f24d584`에서 시작했다. Orca가 `input_accepted / working`을 보고했다.

#### 재계획 판단

2회차 고정 후보의 독립 검토는 **FAIL**이다. 읽기 전용 조회로 확인한 메시지는 `msg_20e47ca56ce4`, 후보는 `7f24d5842af1cc4a84e65bd61536b0e1fff9904f`다. 검토자는 첫 회차 5건의 반영을 인정했다. 새 지적은 3건이다. 별도 BATON ingest는 `orca_response_too_large`로 실패했고 검토 binding은 정산됐다.

원인: 실행기·브라우저·서버 사이 권한과 수명을 시작 시점 위주로 설계해, 다른 로컬 서비스와의 권한 분리 및 실패 후 사용자가 할 수 있는 동작이 빠졌다. 특히 실행기와 서버의 수명 문제가 두 회차 연속 나타났다. L3 Route A 재계획을 적용한다. 관리 Task의 작성 시도는 2/2이며 Unit 1 구현은 보류다.

| 차단 항목 | 다음 설계의 수락 기준 |
| --- | --- |
| 라운지 권한 | 쿠키는 같은 호스트의 포트를 구별하지 않는다. 읽기·등록·설치·실행에 필요한 권한과 발급·만료 규칙을 표로 정의한다. 쿠키만 제시하는 합성 입력으로는 보호 API나 추가 권한을 얻지 못해야 한다. [RFC 6265 §8.5](https://www.rfc-editor.org/rfc/rfc6265.html#section-8.5) |
| 종료와 복구 | 정상 종료, 재실행, 응답 지연, 응답 불능 각각의 사용자 조작과 결과를 정의한다. 복구 때 해당 라운지의 소유권을 확인하고 독립적으로 실행 중인 BATON Task와 다른 프로세스를 보존한다. |
| 실행 오류 표시 | 콘솔이 없는 바로가기에서도 시작 지연·잠금 사용 중·복구 필요를 구별해 안내한다. 오프라인 검사에서 실제로 선택된 표시 경로와 안내 내용을 확인한다. [Python 표준 스트림](https://docs.python.org/3/library/sys.html#sys.__stdout__) |

부수 항목은 `--recover-running`을 받는 명령을 `resume`으로 한정하고, 동일 경로 재복제 뒤 옛 이력 조회와 Windows venv 실행기·실제 서버 PID 구분을 기록하는 것이다. 전체 제품 범위를 유지하고 위 세 계약의 보완·독립 검토를 별도 작업 단위로 두는 방안을 권한다. 읽기 전용 1차 출시로 범위를 줄이는 선택은 사용자 결정이다.

#### 승인 및 후속 배정

2026-12-06 사용자는 네 작업 단위를 모두 유지하고 세 차단 항목을 후속 설계 Task에서 보완하기로 결정했다. `TASK-LOUNGE-WEB-G0-BOUNDARY-001`을 기준 후보 `7f24d5842af1cc4a84e65bd61536b0e1fff9904f`의 전용 코디네이터 checkout `../lounge-web-boundary-coordinator`에서 등록했다. 이 Task의 관리 상태는 해당 checkout의 기본 관리 디렉터리에서 조회한다.

기존 Run `run_9a05cd35eeea`에서 Claude Pro 표준 `design-state`와 `review-final` 미리보기 및 등록값을 확인했다. 작성 배정 `ctx_732a2da9d8c3`(Orca Task `task_408e48b74a6e`)은 해당 기준 SHA의 전용 checkout에서 실행 중이다. Orca는 Claude Opus 5.5, 작업 지시 수락 및 작업 중 상태를 보고했다. 요청 effort는 high다. 후속 후보의 독립 검토와 제품 Spec 승인은 대기 중이다.

## 2회차 작성 지시 (2026-12-06, 출처 기록)

2회차 입력은 같은 코디네이터 초안의 두 절 "후속 설계 문서 검토와 운영 결정"과 "후속 Task 2회차 작성 지시 및 재계획 판단"이다. 이 작업이 읽은 시점의 파일 SHA-256은 `2c7f18fb9d2fdf53da7df96de3e1b9c7f144a01f428019c29eed4203635a7292`이다. 위 1회차 원문 보존 절의 해시 `de66a35b…`는 그 앞 판이다. 코디네이터가 운영 사실과 과거 인계 본문을 반복 복사하지 말라고 했으므로 원문은 옮기지 않는다. 여섯 수락 기준은 위 "2회차 작성: C1–C6 대응" 표에 요약했다. O4·O7 결정은 ADR 열린 결정 표에 기록했다.

## 실제 배정된 작성자

### 4회차 (2026-12-06, 이 Task의 2회차 작성)

- Orca: 코디네이터 세션 `1679343d-c51b-47c7-8dc5-a94a8ad13bb8`, Task `task_ebaccb668439`, dispatch `ctx_980b57c9055a`. worktree·branch는 3회차와 같다. HEAD `7f24d584`에 1회차 미커밋 문서 7개가 남아 있었고, 그 내용은 후보 `de55fdd7`과 같았다(`git diff de55fdd7 -- docs/`는 미추적 새 Task만 차이로 보였고 그 파일은 `git show`와 동일).
- 배정 지시문은 1회차와 같은 원 지시였다. 지시가 읽게 한 코디네이터 초안에 "후속 Task 2회차 작성 지시"가 있어, 원 수락 기준을 유지한 채 그 여섯 건을 반영했다.
- 요청 조합: 이 배정의 지시문에 없어 `unknown`. Provider 세션 관측: Claude Code가 보고한 모델은 `claude-opus-5-5`, effort·speed는 세션 안에서 확인할 수 없어 `unknown`. 모델 불일치는 관측되지 않았다.
- 검토 원문 `msg_27130a28d1c5`는 직접 읽지 않았다. 코디네이터 초안의 여섯 행 요약을 입력으로 썼다. 검토 checkout `TASK-LOUNGE-WEB-G0-BOUNDARY-001-review`에는 별도 보고 파일이 없었다.
- 실제 모델·GMS 테스트 호출 0회, 원격 Git 0회, 커밋 0회, 하위 워커 0명. 제품 코드·시험 코드·설치·브라우저 공격 재현·사용자 바탕 화면 쓰기 0회.
- 이전 후보 대비 변경량(`git diff --numstat de55fdd7`, 검증 절 작성 전): Spec +73/−39, Plan +34/−22, ADR +45/−27, 원 Task +26/−9, `current.md` +1/−1, 이 Task +37/−12, `traceability.json` 변경 없음.

### 3회차 (2026-12-06, 이 Task의 첫 작성)

- Orca: 코디네이터 세션 `1679343d-c51b-47c7-8dc5-a94a8ad13bb8`, Task `task_408e48b74a6e`, dispatch `ctx_732a2da9d8c3`. worktree `TASK-LOUNGE-WEB-G0-BOUNDARY-001-author`, branch `keulreobeu/TASK-LOUNGE-WEB-G0-BOUNDARY-001-author`, HEAD `7f24d584`(clean에서 시작).
- 요청 조합(코디네이터 기록): Claude Pro 표준 `design-state`, Claude Opus 5.5, effort high.
- Orca 보고 모델(코디네이터 원문): Claude Opus 5.5. 이 터미널은 Orca 보고값을 직접 받지 않았다.
- Provider 세션 관측: Claude Code가 보고한 모델은 `claude-opus-5-5`다. effort와 speed는 세션 안에서 확인할 수 없어 `unknown`이다. 모델 불일치는 없다.
- 실제 모델·GMS 테스트 호출 0회, 원격 Git 0회, 커밋 0회, 하위 워커 0명. 제품 코드·시험 코드·설치·브라우저 공격 재현·사용자 바탕 화면 쓰기 0회.
- 검토 영수증 `msg_20e47ca56ce4`의 원문은 직접 읽지 않았다. 코디네이터 초안의 요약(위 원문)을 입력으로 썼다.
- 기준 코드 대조: `src/baton/managed_cli.py`의 parser에서 `--recover-running`이 `resume`에만 있음을 확인했다. `credential_server.py`의 CSRF는 프로세스당 하나이며 `GET /` HTML에 삽입된다. `isolation.process_alive`는 접근 거부를 생존으로 본다.

## 검증 기록

### 4회차 (2026-12-06)

환경 변수는 `PYTHONDONTWRITEBYTECODE=1`이며 새 `__pycache__`는 생기지 않았다. 인터프리터 제약은 3회차와 같다(PATH의 Python 3.12.16, `E:/baton_ai/.venv`, checkout 전용 `.venv` 없음).

| 명령 | 결과 |
| --- | --- |
| 시작 상태: `git rev-parse HEAD`, `git status --short`, `git diff de55fdd7 -- docs/` | `7f24d584…`, 문서 7개 미커밋. 내용은 `de55fdd7`과 같음 |
| 코디네이터 초안 `sha256sum` | `2c7f18fb…7292`. 2회차 작성 지시의 출처 |
| `PYTHONPATH=src python -X utf8 scripts/check_sdd.py --base 7f24d5842af1cc4a84e65bd61536b0e1fff9904f` | PASS: documents 72, features 16, acs 94, tasks 25, changed_paths 7, provider_calls 0 |
| 같은 검사, `--base d6fbfda26540cd2533031a7882c8aa56545c26b5` | PASS, 같은 수치 |
| 같은 검사, `--base` 없이 | PASS(유효 base `7f24d584`), 같은 수치 |
| `PYTHONPATH="src;." python -X utf8 -m scripts.spec_kit_map create <scratchpad>` 뒤 `check` | 둘 다 PASS(files 165, provider_calls 0) |
| `PYTHONPATH=src python -X utf8 -m unittest tests.test_sdd tests.test_ci_plan tests.test_setup_docs` | Ran 134, OK, 실패·오류·skip 0 |
| 사례 ID 대조 스크립트(Spec·Plan·ADR·두 Task에서 참조한 K·L·A·P·S·N·I 범위를 Plan 표 정의와 비교) | 정의되지 않은 ID 0. 새 ID L18b, L19–L26, N10, N11 정의됨 |
| 낡은 표현 검색(`로그 위치 열기`, `주소 복사`, `N1–N9`, `L1–L18`, `조작 최대 3`) | 남은 언급은 revision 3을 설명하는 ADR A4·이 Task 이력뿐 |

이 검사는 문서 계약의 정적 검사와 설계 회귀이며 Spec AC나 G0B-AC의 시험 통과 증거가 아니다. 공식 V2/V3 증거로 쓰려면 checkout 전용 환경에서 다시 실행해야 한다.

### 3회차 (2026-12-06)

환경 변수는 `PYTHONDONTWRITEBYTECODE=1`이며 새 `__pycache__`는 생기지 않았다.

| 명령 | 결과 |
| --- | --- |
| 시작 상태: `git rev-parse HEAD`, `git status --short` | `7f24d584…`, clean |
| 코디네이터 초안 `sha256sum` | `de66a35b…908351`. 원문 보존 절의 출처 |
| 기준 대조: `managed_cli.py` parser, `managed.py`의 `ready`, `credential_server.py`, `isolation.process_alive` 읽기 | `--recover-running`은 `resume`에만. `retry`는 `recover=False`. CSRF는 프로세스당 하나이고 `GET /`에 삽입. 접근 거부는 생존 |
| 변경량: `git diff --numstat 7f24d58`(검증 절 작성 전) | Spec +100/−12, Plan +74/−16, ADR +99/−8, MVP Task +34/−10, `current.md` +1/−1, `traceability.json` +2/−1(문서 1개 등록). 새 Task 1개 |
| `PYTHONPATH=src python -X utf8 scripts/check_sdd.py --base 7f24d5842af1cc4a84e65bd61536b0e1fff9904f` | PASS: documents 72, features 16, acs 94, tasks 25, changed_paths 7, provider_calls 0 |
| 같은 검사, `--base d6fbfda26540cd2533031a7882c8aa56545c26b5` | PASS, 같은 수치 |
| 같은 검사, `--base` 없이 | PASS(유효 base `7f24d584`), 같은 수치 |
| `PYTHONPATH="src;." python -X utf8 -m scripts.spec_kit_map create <scratchpad>` 뒤 `check` | 둘 다 PASS(files 165, provider_calls 0) |
| `PYTHONPATH=src python -X utf8 -m unittest tests.test_sdd tests.test_ci_plan tests.test_setup_docs` | Ran 134, OK, 실패·오류·skip 0 |
| `rg "CSRF\|retry --task \["`와 Plan 사례 ID 존재 확인 | 남은 CSRF·`retry` 플래그 언급은 이전 설계를 설명하는 ADR 맥락·A3 표와 Plan 음성 기대값뿐. Spec·ADR·이 Task가 가리키는 K7, L9–L18, A1–A18, N1–N9, I0–I4, P11, P12, M1이 Plan에 모두 정의됨 |

인터프리터 제약은 원 Task 2회차와 같다. 이 worktree에는 checkout 전용 `.venv`가 없어 PATH의 Python 3.12.16(`E:/baton_ai/.venv`)을 바꾸지 않고 썼다. 이 검사는 문서 계약의 정적 검사와 설계 회귀이며 Spec AC나 G0B-AC의 시험 통과 증거가 아니다. 공식 V2/V3 증거로 쓰려면 checkout 전용 환경에서 다시 실행해야 한다. 실제 모델·GMS 호출, 원격 Git, 커밋, 설치, 브라우저 공격 재현은 0회다.
