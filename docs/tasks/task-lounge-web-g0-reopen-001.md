# TASK-LOUNGE-WEB-G0-REOPEN-001 · 라운지 G0 재개 보완 (세션 유효성·단계별 알림·정지 결과·복구 진단)

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-G0-REOPEN-001"
status = "in_progress"
owner = "라운지 코디네이터 / 계약 작성: Claude Code 워커(claude-opus-5-5)"
level = 3
specs = ["docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
plan = "docs/plans/multi-agent-flow.md"
adr = "docs/adr/ADR-FLOW-001.md"
scope = ["docs/specs/lounge-web-001.md", "docs/plans/lounge-web-mvp.md", "docs/adr/adr-lounge-web-001.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/task-lounge-web-g0-boundary-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json", "docs/tasks/task-lounge-web-g0-reopen-001.md"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
base = "e1d0615692d7a13f49455e867a09683623953961"
parent_task = "docs/tasks/task-lounge-web-mvp-001.md"
previous_task = "docs/tasks/task-lounge-web-g0-boundary-001.md"
next_task = "docs/tasks/task-lounge-web-g0-command-001.md"

[design_contract]
spec = "docs/specs/lounge-web-001.md"
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
status = "draft / draft / proposed"
spec_revision = 6
prior_candidates = ["ae29bc48213a1a62dee4d0bfbec2bd70f455085d", "7f24d5842af1cc4a84e65bd61536b0e1fff9904f", "de55fdd77f88aae332cf6f60fb735807c7d1e79d", "e1d0615692d7a13f49455e867a09683623953961", "9060f4e305dd5d4516e3066ec03755eef5176bbc"]
review_receipt = "msg_998c87111584"
review_receipts = ["msg_998c87111584", "msg_19ab2e88e1ef", "msg_3e7ddbfe1e96"]
```

## 목적과 연결

[TASK-LOUNGE-WEB-MVP-001](task-lounge-web-mvp-001.md)(부모)의 G0 계약 설계를 다시 여는 영구 후속 Task다. 직전 후속 Task [TASK-LOUNGE-WEB-G0-BOUNDARY-001](task-lounge-web-g0-boundary-001.md)의 2회차 후보 `e1d06156`(Spec revision 4)이 독립 검토에서 차단 2건으로 FAIL이었다. 이 Task는 그 두 차단과 직접 관련된 정지·재시작 결과의 모호성을 고친다. 두 Task의 이력은 각 파일에 그대로 둔다.

이 Task 1회차 후보 `9060f4e3`(Spec revision 5)의 독립 검토도 FAIL이었다(`msg_19ab2e88e1ef`). R1에는 차단 지적이 없었다. 2회차는 같은 Task의 남은 작성 1회로 두 지적을 R4·R5로 revision 6에 반영한다. 1회차 기록은 아래에 그대로 둔다.

**revision 6 최종 인계.** 고정 후보 `7fb381202766bb1ee8e42938b4afb9675dcfd2cc`의 독립 Codex 판정은 FAIL(`msg_3e7ddbfe1e96`, `ctx_ab574f195877`)이다. 재개 Task의 관리 상태는 `REVIEW_REQUIRED`, 작성 2/2다. 아래는 revision 5·6 당시 기록이다. revision 7·8의 다섯 반례·정본 행·추가 검토 세 건·승인 게이트는 [명령 계약 Task](task-lounge-web-g0-command-001.md)가 소유한다.

| 항목 | 값 |
| --- | --- |
| 이 Task의 base | `e1d0615692d7a13f49455e867a09683623953961`(tree `f1063b0f673d57165e55c9cc7ec2777770440794`, 부모 `de55fdd7`). 경계 Task 2회차 후보 |
| 검토 영수증 | `msg_998c87111584`. Orca Task `task_d1b20214636d`, 배정 `ctx_1b266426a34b`. 판정 FAIL, 차단 2건. 코디네이터가 읽기 전용 조회로 Run·Task·dispatch·base·후보·판정을 대조했다. 일상 수신은 `orca_response_too_large`로 정산됐다 |
| 같은 후보의 오프라인 V3 | 전용 checkout `lounge-web-boundary-r2-offline-verification`, Codex `task_c97d985dc776` / `ctx_b79b47b478a4`. 결과는 코디네이터 기록 대상이며 이 Task는 그 결과를 주장하지 않는다 |
| 이 Task 배정 | Orca Task `task_e651a32bc143`, dispatch `ctx_6d0072eee66a`, Run `run_9a05cd35eeea`. 코디네이터 checkout `lounge-web-g0-reopen-coordinator` |
| 1회차 후보 | `9060f4e305dd5d4516e3066ec03755eef5176bbc`(tree `dc724d3362c948d65978d9b524090bc1bb8cdf75`, 부모 `e1d06156`). Spec revision 5. 코디네이터가 로컬 커밋으로 고정 |
| 1회차 후보 검토 영수증 | `msg_19ab2e88e1ef`. 판정 FAIL. 코디네이터가 Run·Task·dispatch·후보·판정을 읽기 전용으로 대조했다. 일반 수신은 `orca_response_too_large`로 정산됐다. 같은 SHA의 기존 V3는 계속 진행한다(결과는 코디네이터 기록 대상) |
| 2회차 배정 | Orca Task `task_1db0cfb709cf`, dispatch `ctx_dfd3e577fc93`. 범위 지시 `msg_732a4864ddf6` |
| 제품 계약 | [Spec](../specs/lounge-web-001.md) draft revision 6, [Plan](../plans/lounge-web-mvp.md) draft, [ADR](../adr/adr-lounge-web-001.md) proposed. 사용자 Spec 승인 대기 |

TOML의 `specs`·`plan`·`adr`는 부모·경계 Task와 같이 설계 착수 근거인 기존 승인 계약을 가리킨다. 라운지 문서는 승인 전이라 `design_contract`에만 둔다. 이 Task는 문서 8개만 바꾼다. 제품 코드, 시험 코드, 설치, 실행, 실제 모델 검증, Git 쓰기는 하지 않는다.

## 사용자 결정 (2026-12-06, 코디네이터 기록)

출처는 코디네이터 초안 "재개 정책 사용자 결정과 후속 설계 배정" 절이다(아래 "근거 자료").

- 유효한 증명이 남은 복원 탭은 계속 쓴다. 세션 끝내기·만료·서버 재시작 뒤에는 다시 입장한다.
- 개인용 도구의 바로가기는 별도 라운지 가입·로그인 화면·비밀번호 없이 연다. 로컬 세션 권한 확인은 실행기와 서버가 한다.
- 구독 CLI 연결 상태와 공급자 로그인의 주체를 첫 설정과 연결 화면에 밝힌다.
- 첫 알림과 최종 결과 알림의 버튼·문구·다음 행동을 같은 후속 설계에서 정리한다.
- 네 작업 단위 전체를 유지한다. 기존 금고와 운영 보호(특권 확인 토큰, 금고 분리)를 유지한다.

## 수락 기준

| ID | 기준 |
| --- | --- |
| G0R-AC-01 | R1을 Spec AC-04, AC-11 4단계, ADR D3, Plan에서 추적한다. 같은 서버에서 유효한 세션과 필요한 증명을 제시한 복원 탭은 계속 쓴다. 탭 닫기나 다른 세션 열기는 세션을 끝내지 않는다. 쿠키만으로는 접근을 허가하거나 증명을 발급하지 않는다. 증명 없음, 복원 탭 유효, 만료, 명시적으로 끝남, 이전 인스턴스, 여러 살아 있는 세션을 오프라인 설계 사례로 다룬다. 바로가기로 다시 열면 자동 입장한다. 사용자에게 보이는 공급자 로그인, 관련된 Windows 로그아웃, 로컬 세션 끝내기를 구분한다. |
| G0R-AC-02 | R2를 Spec AC-13, ADR D11, Plan N2/N3/N6, L21에서 추적한다. 도달 가능한 모든 코드에 대해 첫 알림과 결과 알림의 문구, 실제 버튼, 다음 행동을 정한다. 다시 시도가 사용 중·응답 불능·브라우저 실패로 끝나는 경우와 복구가 종료 중·시작 중·사용 불가로 끝나는 경우를 다룬다. 정해진 결과 뒤에 끝나고, 정본은 하나이며 불가능한 조작이 없다. |
| G0R-AC-03 | 네 단위 MVP와 이전 결정을 유지하고, 직접 관련된 정지·재시작 결과 설명을 바로잡는다. 후속 Task를 등록하고 남은 승인 게이트를 적는다. 설계 사례 교차 대조와 오프라인 정적·문서 회귀를 쓴다. 제품 동작은 검증되지 않은 상태로 남는다. |

## 수락 기준과 반영 위치

| 수락 기준 | Spec | ADR | Plan 사례 | 이 후보의 증거 | G1 증거(예정) |
| --- | --- | --- | --- | --- | --- |
| G0R-AC-01 | AC-04 "용어 구분"·쿠키 이름·"수명과 무효화"·"세션 상태표"·"다시 열기"·음성 사례·오류 코드, AC-11 4·5단계, AC-05·AC-01의 공급자 로그인 문장 | D3 상세의 구성 요소 표·발급 순서·판정 순서 4단계·무효화·다시 열기·남는 위험, O7, A5 R1 | A7, A11, A14, A18, A19, A20, 시험 조건의 공유 쿠키 저장소, 단위 4 | 세션 상태표와 아래 교차 대조 1 | `tests.test_lounge_session`, `tests.test_lounge_server`, 단위 4 O4 브라우저 관측 |
| G0R-AC-02 | AC-02 "판정 1회"·상태표 응답 불능 행·복구 2·3·7단계와 결과 집합, AC-13 동작 정의·첫 알림 표·결과 알림 표·반환값 해석·콘솔 | D11 상세의 `Outcome(code, stage)`·제한·FileNotifier, D2 복구 2단계, A5 R2 | N2, N3, N4, N6, N9, N10, N12, N13, L17, L21, L27, M1 | 두 알림 표와 아래 교차 대조 2 | `tests.test_lounge_notify`, `tests.test_lounge_launcher`, M1 관측 |
| G0R-AC-03 | 목적과 상태의 revision 5 문단, AC-02 stop 결과표·restart·recover | D2 "정상 종료와 재시작", O7, A5 R3 | L24, L26, L28 | stop 결과표, 아래 교차 대조 3, 승인 게이트 표, 검증 기록 | `tests.test_lounge_launcher` |

2회차(revision 6)의 두 지적은 같은 수락 기준 안의 보완이다. 새 수락 기준을 만들지 않는다.

| 지적 | 관련 수락 기준 | Spec | ADR | Plan 사례 | 이 후보의 증거 | G1 증거(예정) |
| --- | --- | --- | --- | --- | --- | --- |
| R4 창 없는 CLI의 최종 표시 | G0R-AC-02(정해진 결과 뒤 끝, 단일 정본, 불가능한 조작 없음), G0R-AC-03(정지·재시작 결과) | 목적과 상태의 revision 6 문단, AC-13 첫 문단·"표시 대상"·"명령 결과" 표·호출별 표시 코드 집합·다음 행동 문장·알림 계약 제한·필수 사례, AC-02 stop 결과표 응답 불능 행·restart 항목 | D11 상세 `Outcome` 문단·`StderrNotifier`·`FileNotifier`·제한, D2 복구 1단계, A6 R4 | L24, N2, N10, N13, N14 | 아래 교차 대조 4 | `tests.test_lounge_notify`, `tests.test_lounge_launcher` |
| R5 복구 진단의 부작용 | G0R-AC-02(복구 경로의 결과), G0R-AC-03(recover 결과) | 목적과 상태의 revision 6 문단, AC-02 "판정 1회" 문단·"복구 진단" 표와 진단 식별자 문단·복구 1단계·복구 절 끝의 동의 전·뒤 효과 | D2 복구 0·1단계, A6 R5 | L26(a)–(n), N13 | 아래 교차 대조 5 | `tests.test_lounge_launcher` |

R1(G0R-AC-01)은 2회차에서 바꾸지 않았다. AC-04 세션 상태표, AC-11 4·5단계, D3, A7·A11·A14·A18–A20은 revision 5 그대로이며 로그인 없는 재입장과 유효 세션 보존을 유지한다.

## 차단·관련 항목 대응

검토 원문은 직접 읽지 않았다. 입력은 코디네이터 초안 "재계획 판단 — 개정 4 독립 검토"의 원인·제안과 이 Task의 수락 기준이다.

| 항목 | revision 4의 문제 | 바꾼 계약 |
| --- | --- | --- |
| R1 세션 유효성과 탭 상태(차단 1) | 살아 있는 세션의 유효성과 탭 상태를 같게 다뤘다. AC-04·D3은 탭을 닫거나 복원하면 증명이 없다고 하고, AC-11 4단계는 닫기 전 증명의 거절을 요구했다. 서버는 탭 닫기를 관측할 수 없으므로 그 거절은 구현할 수 없고 A7·A14와도 어긋났다. 쿠키 이름이 하나라 실제 브라우저에서는 새 탭의 교환이 다른 탭의 세션 쿠키를 덮어썼다. | 유효성은 증명의 상태로만 정한다. 세션 상태표 6행, 세션별 쿠키 이름 `baton_lounge_sid_<세션 표지>`, `session_ended`, 끝난 세션 기록 32개, 상한 초과는 가장 오래 쓰지 않은 세션 하나. 자동 입장·세션 끝내기·라운지 종료·공급자 로그인·Windows 로그아웃 용어 구분 |
| R2 첫 알림과 결과 알림(차단 2) | 같은 코드가 첫 알림과 결과 알림에서 다른 조작을 주는데도 코드 하나로 표시 규칙을 정했다. 다시 시도 뒤 `lounge_unresponsive`가 나오면 코드표는 예·아니요를, 결과 알림 규칙은 확인만을 요구했다. L21의 결과 `lounge_stopping`과 복구 중 시작 중·시작 실패·브라우저 실패의 결과가 코드표의 실패 결과 목록에 없었다. | (코드, 단계) 키의 첫 알림 표 7개와 결과 알림 표 9개. 두 동작의 닫힌 결과 집합. 결과 알림은 확인 하나 뒤 끝 |
| R3 정지·재시작 결과(관련 모호성) | stop 결과를 "셋"이라 하고 네 개를 적었다. 시작 중 서버와 응답 불능 서버에 대한 stop·restart, 확인 없는 `recover`의 정상 서버 결과가 없었다. | stop 결과표 8개. 종료 요청은 정상 서버에만 1회, 강제 종료 0. restart는 stop 성공 뒤 판정 1회, 새 서버 최대 1. `recover`의 정상 서버는 `lounge_recovery_skipped` |
| R4 창 없는 CLI의 최종 표시(2회차, `msg_19ab2e88e1ef`) | 콘솔 없는 `stop`·`restart`·`recover`의 실패는 "결과 알림 형식"으로 보인다고만 했고 `lounge_stop_timeout`은 결과 알림 표에 행이 없었다. 콘솔 문구는 결과 알림 본문을 바꿔 쓰는 규칙이라 정본이 둘이었다. N13은 판정 1회·복구·stop의 손으로 쓴 목록만 비교했다. 진단 식별자를 만드는 명령이 문서마다 달랐다. | Spec AC-13 표시 대상 표(호출 × 콘솔 유무 × 성공·그 밖)와 명령 결과 표(`command` 단계, 11개 코드, `lounge_stop_timeout`의 제목·본문·확인·다음 행동 포함). 무알림은 표의 성공 코드(`opened`, stop의 `lounge_stopped`·`lounge_not_running`)에만. 호출별 표시 코드 집합. 진단 식별자는 확인 없는 `recover`의 응답 불능 결과에서만 만들고 콘솔에만 출력 |
| R5 복구 진단의 부작용(2회차, `msg_19ab2e88e1ef`) | 확인 없는 `recover`가 판정 1회를 해서, 판정 1회에 들어 있는 서버 시작·입장 토큰·브라우저 열기가 동의 전 진단에서 일어날 수 있었다. | Spec AC-02 "복구 진단" 표. 상태 조회만, 서버 시작·입장 토큰·브라우저·종료 요청·핸들 열기·강제 종료·상태 기록 쓰기 0. 서버 없음·정상·시작 지연·종료 중·대기 중 잠금 해제·소유권 미확인·응답 불능·잠금 사용 중·데이터 홈 사용 불가의 결과와 다음 행동. 동의 전과 동의 뒤의 효과 분리(AC-02 복구 절 끝, ADR D2 복구 0·1단계) |

## 설계 사례 교차 대조

G1 시험이 생기기 전 문서 사이의 의미 충돌을 확인하는 대조다. 제품 동작의 증거가 아니다.

### 1. 세션 상태표 ↔ 판정 순서 ↔ 사례 (R1)

| 세션 상태표 행 | ADR D3 판정 순서 4단계에서 결정되는 곳 | 기대 코드 | Plan 사례 | AC-11 |
| --- | --- | --- | --- | --- |
| 증명 없음 | 증명 헤더 없음 | 401 `proof_required` | A1–A4, A13, A14 | 4단계 쿠키만 거절 |
| 복원 탭 유효 | 살아 있는 세션 일치, 만료 전, 세션 쿠키 일치 | 허가, 유휴 갱신 | A14, A19 | 4단계 S1 계속 허가 |
| 만료 | 일치한 세션이 유휴·절대 만료를 넘음, 또는 끝난 세션 기록(만료) | 401 `proof_expired` | A6, A19 (b)(c) | 해당 없음 |
| 명시적으로 끝남 | 끝난 세션 기록(세션 끝내기·상한 초과) | 401 `session_ended` | A7, A18, A19 (d) | 4단계 S1 끝내기 |
| 이전 인스턴스 | 인스턴스 표지 불일치 | 401 `instance_changed` | A8, A19 (e), L11 | 5단계 S2 거절 |
| 여러 살아 있는 세션 | 세션별 쿠키 이름으로 각자 일치 | 각자 허가 | A7, A18, A20 | 4단계 S1·S2 공존 |

자동 입장은 A14의 S2 교환과 AC-11 4·5단계의 바로가기 재실행이 확인한다. 쿠키만으로 발급·연장이 없음은 A13, A14, A19가 확인한다. 끝난 세션 기록이 넘쳐 `proof_required`가 되는 경우는 A19 (f)다. 공급자 로그인과 세션 끝내기의 분리는 A7의 공급자 조회 0과 AC-05 문장이 정한다.

### 2. 동작 ↔ 결과 코드 ↔ 알림 표 (R2)

| 동작 | 결과 코드 집합(정본) | 결과 알림 표에 행이 있는가 | Plan 사례 |
| --- | --- | --- | --- |
| 판정 1회(첫 알림) | `lounge_launch_busy`, `lounge_unavailable`, `lounge_starting`, `lounge_stopping`, `lounge_unresponsive`, `lounge_owner_unverified`, `lounge_browser_failed` (AC-02) | 첫 알림 표 7행 | N2, N10, L17, L19, L23 |
| 다시 시도 | `opened` 또는 위 7개 (AC-13) | 7개 모두 있음. `lounge_unresponsive`는 확인만이고 복구를 묻지 않음 | N3, N12, M1 |
| 복구 | `opened` 또는 `lounge_launch_busy`, `lounge_unavailable`, `lounge_owner_unverified`, `lounge_stopping`, `lounge_starting`, `lounge_browser_failed`, `lounge_recovery_skipped`, `lounge_recovery_failed` (AC-02 복구 절) | 8개 모두 있음 | N6, L12, L14, L16, L20, L21, L22, L27 |

수락 기준이 지정한 경로: 다시 시도 → 사용 중·응답 불능·브라우저 실패는 N12, 복구 → 종료 중은 L21 (c), 시작 중은 L27 (c), 사용 불가는 L27 (b)(f)다. 첫 알림에 없는 두 코드(`lounge_recovery_skipped`, `lounge_recovery_failed`)는 결과 알림 제목을 따로 정했다. 결과 알림의 다음 행동은 아이콘, SETUP.md 라운지 절, Windows 로그아웃·PC 재시작, 존재하는 CLI 명령만 가리킨다(N13).

### 3. stop 결과표 ↔ 상태표 ↔ 사례 (R3)

| stop의 판정 | 상태표 행 | stop 결과 | restart | Plan 사례 |
| --- | --- | --- | --- | --- |
| 데이터 홈 사용 불가 | 데이터 홈 사용 불가 | `lounge_unavailable` | 같은 코드, 새 서버 0 | L28 |
| 잠금 대기 초과 | (판정 전) | `lounge_launch_busy` | 같은 코드, 새 서버 0 | L28 |
| 서버 없음 | 서버 없음 | `lounge_not_running` | 판정 1회, 새 서버 최대 1 | L9, L28 |
| 기록 없음·손상 | 기록 없음·손상 | `lounge_owner_unverified` | 같은 코드, 새 서버 0 | L19, L28 |
| 시작 지연 | 시작 지연 | 20초 안에 `ready`면 정상 행, 아니면 `lounge_starting` | 성공 때만 판정 1회 | L28 |
| 정상 | 정상 | `lounge_stopped` 또는 `lounge_stop_timeout` | 성공 때만 판정 1회 | L9, L24, L28 |
| 종료 중 | 종료 중 | `lounge_stopped` 또는 `lounge_stop_timeout` | 성공 때만 판정 1회 | L24, L28 |
| 응답 불능 | 응답 불능 | `lounge_unresponsive`, 종료 요청 0 | 같은 코드, 새 서버 0 | L28 |

### 4. 호출 ↔ 표시 대상 ↔ 명령 결과 표 (R4, 2회차)

| 호출 | 결과 출처(AC-02) | 성공 코드(무알림) | 표시 코드 | 명령 결과 표에 행 | Plan 사례 |
| --- | --- | --- | --- | --- | --- |
| 아이콘 실행기 | 판정 1회, 다시 시도, 복구 | `opened` | 첫 알림 7, 결과 알림 9(revision 5 그대로) | 해당 없음(`first`·`final`) | N2, N3, N6, N12, N13 |
| 콘솔 `baton lounge` | 판정 1회 | `opened` | 7 | 7개 모두 | N13, N14 |
| `stop` | stop 결과표 8행 | `lounge_stopped`, `lounge_not_running` | 6(`lounge_unavailable`, `lounge_launch_busy`, `lounge_owner_unverified`, `lounge_starting`, `lounge_stop_timeout`, `lounge_unresponsive`) | 6개 모두 | L24, L28, N14 |
| `restart` | stop 실패 또는 stop 성공 뒤 판정 1회 | `opened` | 8(판정 1회 7과 `lounge_stop_timeout`) | 8개 모두 | L24, L28, N14 |
| `recover` | 복구 진단 표 8행 | 없음 | 8(`lounge_unavailable`, `lounge_launch_busy`, `lounge_not_running`, `lounge_owner_unverified`, `lounge_starting`, `lounge_recovery_skipped`, `lounge_stopping`, `lounge_unresponsive`) | 8개 모두 | L26, N14 |
| `recover --confirm` | 복구 2–7단계 | `opened` | 8(복구의 실패 8) | 8개 모두 | L26 (b)(c), N14 |

명령 결과 표의 행은 위 표시 코드의 합집합 11개와 같다. revision 5에서 빠졌던 `lounge_stop_timeout`은 `stop`·`restart` 두 호출에서 도달하고 제목 "라운지 종료 대기 시간 초과", 확인 하나, 다음 행동 "`stop` 다시 실행, 60초 뒤 `recover`"를 가진다. 콘솔 없는 `stop`의 `lounge_stop_timeout`은 L24와 N14가 명령 결과 1개로 확인한다. 성공 코드의 무알림은 표시 대상 표의 성공 열에 적힌 코드에만 적용되며, 같은 `lounge_not_running`도 `recover`에서는 진단 결과라 표시한다. 진단 식별자는 `recover`의 응답 불능 + 콘솔에서만 1개다(L26 (a), N14). stop 결과표 응답 불능 행과 명령 결과 표 `lounge_unresponsive` 본문은 모두 그 명령(`recover`)을 가리킨다. 결과 알림 표(아이콘 경로)의 `lounge_unresponsive`는 아이콘을 가리키며 revision 5 그대로다.

### 5. 복구 진단 표 ↔ L26 ↔ 동의 전 0건 (R5, 2회차)

| 복구 진단 행 | 결과 | 진단 식별자 | L26 사례 |
| --- | --- | --- | --- |
| 데이터 홈 사용 불가 | `lounge_unavailable`(`home_unusable`), 파일 쓰기 0 | 없음 | (m) |
| `launch.lock` 대기 상한 초과 | `lounge_launch_busy` | 없음 | (l) |
| 서버 없음(처음부터) | `lounge_not_running` | 없음 | (e) |
| 서버 없음(기다리는 동안 잠금 해제) | `lounge_not_running` | 없음 | (h) 종료 중 대기, (k) 기록 없음 대기 |
| 기록 없음·손상 | `lounge_owner_unverified` | 없음 | (j) |
| 시작 지연 | 20초 안 `ready`면 `lounge_recovery_skipped`, 아니면 `lounge_starting` | 없음 | (f), (g) |
| 정상 | `lounge_recovery_skipped` | 없음 | (d) |
| 종료 중 | 15초 안 해제면 `lounge_not_running`, 아니면 `lounge_stopping` | 없음 | (h), (i) |
| 응답 불능 | `lounge_unresponsive` | 콘솔만 | (a), (n) |

모든 행에서 서버 시작·입장 토큰 발급·브라우저 열기·종료 요청·핸들 열기·종료 호출이 0이고 `instance.json`·`startup-error.json`·원장이 바이트 동일이다(L26의 공통 기대). ADR D2 복구 0단계는 진단 함수가 시작·브라우저·종료·프로세스 어댑터를 인자로 받지 않게 해 이 0건을 구조로 둔다. 동의 뒤 효과(종료 요청·검증한 핸들 종료·새 서버·브라우저, 각 최대 1)는 `--confirm`과 아이콘의 `IDYES`에서만 생기며 L12, L26 (b), L27, N6이 확인한다. 확인 없는 `recover`는 판정 1회를 부르지 않으므로 아이콘의 첫 알림·결과 알림 표와 판정 1회 결과 집합(교차 대조 2)은 바뀌지 않았다.

## Route

L3 Route A. 부모·경계 Task와 같은 위험 경계(로컬 실행 권한·세션 권한·프로세스 종료·중복 실행)를 다룬다. 기존 승인 Plan/ADR(SETUP·FLOW)은 라운지 세션과 서버 수명을 덮지 않는다. Route 선택과 재계획은 코디네이터가 했고 작성 워커는 바꾸지 않았다.

### 재계획 판단

2026-12-06 코디네이터가 재계획을 적용했다. 출처는 코디네이터 초안 "재계획 판단 — 개정 4 독립 검토"와 "재개 정책 사용자 결정과 후속 설계 배정"이다. 원인은 같은 서버에서 살아 있는 세션의 유효성과 탭 상태를 같게 다룬 것, 그리고 같은 결과 코드가 첫 알림과 결과 알림에서 다른 조작을 주는데도 코드 하나로 표시 규칙을 정한 것이다. 정적 검사나 V3는 문서 사이의 의미 충돌을 해소하지 않는다는 판단도 같은 절에 있다. 범위·위험 등급·Route는 그대로이며, 새 작성 배정 전에 재개 시 세션 정책에 대한 사용자 결정을 받았다. 작성 워커는 이 판단을 바꾸지 않았다. 코디네이터가 원문 보존을 지시하지 않았으므로 원문은 옮기지 않고 해시로 고정한다.

2회차(2026-12-06): 코디네이터가 같은 초안의 "재계획 판단 — REOPEN-001 두 번째 작성 회차" 절로 다시 판단했다. 1회차 후보 `9060f4e3`의 독립 판정은 FAIL(`msg_19ab2e88e1ef`)이고 R1에는 차단 지적이 없었다. 원인은 아이콘의 판정 1회(서버 시작·브라우저 열기 포함)를 읽기 전용 진단도 참조한 것, 그리고 최종 알림 코드의 출처를 아이콘·다시 시도 경로로만 계산해 창 없는 CLI의 실패 하나를 놓친 것이다. 이 Task의 남은 작성 1회를 쓰며 네 단위, 사용자의 세션 결정, 범위·위험 등급·Route는 그대로다. 작성 워커는 이 판단을 바꾸지 않았고 원문은 해시로 고정한다.

## revision 6 작성 당시의 결정과 승인 게이트

| 항목 | 결정자 | 상태 |
| --- | --- | --- |
| 재개 세션 정책(복원 탭 계속 사용, 자동 입장, 라운지 계정 없음) | 사용자 | 2026-12-06 결정됨(코디네이터 기록). 이 Task가 Spec revision 5에 반영했고 revision 6에서 바꾸지 않음 |
| Spec revision 6 승인, ADR D1·D2(복구의 프로세스 종료 허용과 동의 전 진단의 0건 포함)·D3(revision 5의 세션 상태표와 수용 위험 포함)·D7·D11(세 단계 알림 형태와 창 없는 CLI의 명령 결과 대화 상자), O1 | 사용자 | 대기 |
| ADR D4·D5·D6·D8·D9·D10, Plan 사례(A19·A20·N12·N13·N14·L24·L26·L27·L28 포함) | 코디네이터 설계 검토 | 대기 |
| O7 시간 상한과 개수 | 코디네이터 | revision 3 값과 revision 4의 종료 대기 15초·종료 정체 60초는 2026-12-06 초기값으로 채택됨. revision 5가 더한 쿠키 Max-Age 12시간, 끝난 세션 기록 32개, 모르는 쿠키 정리 16개, 상한 초과 기준(가장 오래 쓰지 않은 세션)은 2026-12-06 단위 1 초기값으로 채택됨(코디네이터 초안 "개정 5 설계 검토와 O7 초기값"). revision 6은 새 값을 더하지 않음 |
| O4 M1 대화 상자 관측 수단과 단위 4 브라우저 증거 | 코디네이터 | 2026-12-06 설계 검토용으로 결정됨(ADR O4). M1은 다시 시도 뒤 결과 알림까지 기록한다. 실제 탭 복원은 단위 4 브라우저 관측이다 |
| O2·O3·O5 | 사용자(단위 2·3 전) | 대기 |
| 1회차 후보 `9060f4e3`(revision 5)의 고정·독립 검토 | 코디네이터 / 분리된 검토 워커(`ctx_28afc22e68db`, `task_b0b3bf66ac8e`) | 고정됨. 판정 FAIL(`msg_19ab2e88e1ef`). 2회차가 R4·R5로 반영 |
| 1회차 후보의 Windows 오프라인 V3(`ctx_64d8ecded746`, `task_d5f66d73f45f`) | 코디네이터 | 같은 SHA에서 진행 중으로 기록됨. 이 Task는 결과를 주장하지 않으며 revision 6 후보의 증거가 아님 |
| 2회차 후보(revision 6)의 고정(로컬 커밋 SHA) | 코디네이터 | 대기. 작성 배정은 Git 쓰기를 하지 않았다 |
| 2회차 후보의 독립 검토(F1–F5, B1–B3, C1–C6, R1–R5 재확인) | 작성자와 분리된 검토 워커. 다른 모델 우선 | 미배정 |
| 2회차 후보의 Windows 오프라인 V3 | 코디네이터 배정 | 미배정 |

G0 통과 조건은 부모 Task의 "다음 구현 게이트"와 같다. 추가로 2회차 후보의 고정 SHA, 그 SHA의 독립 검토 PASS, `check_sdd.py`의 `d6fbfda2`·`7f24d584`·`e1d06156` 세 base PASS가 필요하다. G0 통과 시 이 Task와 경계 Task는 코디네이터가 닫는다. 부모 Task의 연결 교체는 부모 Task 절차를 따른다. 원격 게시·PR·병합, 실제 모델 호출, Windows 등록·전원 제어는 이 Task의 승인 범위가 아니다.

## 근거 자료

| 자료 | 위치 | 확인 |
| --- | --- | --- |
| 코디네이터 초안 | `../lounge-web-mvp-coordinator/docs/tasks/TASK-LOUNGE-WEB-MVP-001.md`(미추적) | SHA-256 `40269d1c82f7999dbcf4bcf4783be1191c6af1620d6ee5b6ca452c7ea821f9d5`. "개정 4 코디네이터 설계 검토 및 O7 결정", "재계획 판단 — 개정 4 독립 검토", "재개 정책 사용자 결정과 후속 설계 배정" 세 절을 읽음 |
| 관리 요청 | `../lounge-web-g0-reopen-coordinator/.local_runtime/reopen-request.json` | SHA-256 `2916b94d6d4cf3402aa3d736911b943b8f5d9c095f9f6d0200f7f1356abd7723`. 목표·수락 기준·허용 8경로·검증 argv가 배정 지시와 같음 |
| 검토 원문 `msg_998c87111584` | Orca 메시지 | 직접 읽지 않음. 같은 후보의 검토 checkout(`TASK-LOUNGE-WEB-G0-BOUNDARY-001-review-2`, `lounge-web-boundary-r2`)은 HEAD `e1d06156`, 보고 파일 없음 |
| 기준 후보 | 이 worktree HEAD | `e1d0615692d7a13f49455e867a09683623953961`, clean에서 시작 |
| 코디네이터 초안(2회차 시점) | 위와 같은 경로 | SHA-256 `df3e6f65e45345def0c813f24143ef78cc4873a46471413baeb52e11704190db`. "개정 5 설계 검토와 O7 초기값", "재계획 판단 — REOPEN-001 두 번째 작성 회차" 두 절을 읽음 |
| 2회차 범위 지시 | Orca 메시지 `msg_732a4864ddf6` | 직접 수신. 9060f4e와 같은 작성 스냅숏에서 시작, 두 지적을 함께 반영, 로그인 없는 재입장 유지, 커밋하지 않음 |
| 검토 원문 `msg_19ab2e88e1ef` | Orca 메시지 | 직접 읽지 않음. 검토 checkout `TASK-LOUNGE-WEB-G0-REOPEN-001-review`와 후보 checkout `lounge-web-g0-reopen-r1`은 HEAD `9060f4e3`, 보고 파일 없음. 코디네이터 `.local_runtime/reopen-r1-review-notification.json`(SHA-256 `450322ac…d50d3`)은 이 메시지가 검토 배정 `ctx_28afc22e68db`의 결과임을 기록 |
| 2회차 시작 상태 | 이 worktree | HEAD `e1d06156`, 작업 트리의 허용 7경로 수정과 새 Task 1개가 `git diff 9060f4e`로 9060f4e와 같음(새 Task 파일은 `git show 9060f4e:<경로>`와 바이트 비교 동일) |

## 실제 배정된 작성자

### 2회차 (2026-12-06)

- Orca: 코디네이터 세션 `1679343d-c51b-47c7-8dc5-a94a8ad13bb8`, Task `task_1db0cfb709cf`, dispatch `ctx_dfd3e577fc93`, 범위 지시 `msg_732a4864ddf6`. worktree·branch는 1회차와 같은 `TASK-LOUNGE-WEB-G0-REOPEN-001-author`, `keulreobeu/TASK-LOUNGE-WEB-G0-REOPEN-001-author`. HEAD `e1d06156`이며 작업 트리는 1회차 후보 `9060f4e3`과 같은 미커밋 상태에서 시작했다.
- 요청 조합: 코디네이터 브리프에 모델·effort 지정이 없어 `unknown`. Provider 세션 관측: Claude Code가 보고한 모델은 `claude-opus-5-5`다. effort와 speed는 세션 안에서 확인할 수 없어 `unknown`이다. 확인된 모델 불일치는 없다.
- 입력: 코디네이터 초안의 두 절, `msg_732a4864ddf6`, 현 후보의 Spec AC-02·AC-13, ADR D2·D11, Plan N13·L26. 검토 원문은 직접 읽지 않았다.
- 실제 모델·GMS 테스트 호출 0회, 원격 Git 0회, Git 쓰기(커밋·stage) 0회, 하위 워커 0명. 제품 코드·시험 코드·설치·사용자 바탕 화면 쓰기 0회. 경계 Task 파일과 `traceability.json`은 2회차에 바꾸지 않았다.

### 1회차 (2026-12-06)

- Orca: 코디네이터 세션 `1679343d-c51b-47c7-8dc5-a94a8ad13bb8`, Task `task_e651a32bc143`, dispatch `ctx_6d0072eee66a`. worktree `TASK-LOUNGE-WEB-G0-REOPEN-001-author`, branch `keulreobeu/TASK-LOUNGE-WEB-G0-REOPEN-001-author`, HEAD `e1d06156`(clean에서 시작).
- 요청 조합(관리 요청): Claude `claude-opus-5-5`, effort high, speed normal, 역할 `design-state`.
- Provider 세션 관측: Claude Code가 보고한 모델은 `claude-opus-5-5`다. effort와 speed는 세션 안에서 확인할 수 없어 `unknown`이다. 모델 불일치는 관측되지 않았다.
- 실제 모델·GMS 테스트 호출 0회, 원격 Git 0회, Git 쓰기(커밋·stage) 0회, 하위 워커 0명. 제품 코드·시험 코드·설치·브라우저 공격 재현·사용자 바탕 화면 쓰기 0회.

## 검증 기록

### 2회차 (2026-12-06)

환경은 1회차와 같다. `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=src`, PATH의 Python 3.12.16(`E:/baton_ai/.venv`, 다른 checkout의 환경, 바꾸지 않음). 작성자가 도움말 확인을 위해 이 변수 없이 `python -m scripts.spec_kit_map --help`를 한 번 실행해 `scripts/__pycache__/`(무시 대상, 그 실행이 만든 `.pyc` 2개)가 생겼고, 생성 시각을 확인한 뒤 지웠다. 최종 `git status --short --ignored`에는 허용 8경로만 남는다.

| 명령 | 결과 |
| --- | --- |
| 시작 상태: `git rev-parse HEAD`, `git diff --stat 9060f4e`, `git show 9060f4e:docs/tasks/task-lounge-web-g0-reopen-001.md`와 작업 파일 비교 | HEAD `e1d06156`. 추적 7경로는 `9060f4e`와 차이 없음, 새 Task 파일은 바이트 동일 |
| 근거 자료 `sha256sum` | 코디네이터 초안 `df3e6f65…90db`, 관리 요청 `2916b94d…7723`(1회차와 같음), 검토 알림 기록 `450322ac…d50d3` |
| 변경량: `git diff --numstat 9060f4e`(이 표 작성 전) | Spec +75/−14, ADR +18/−5, Plan +10/−9, 부모 Task +22/−6, `current.md` +1/−1. 경계 Task·`traceability.json` 0. 재개 Task는 미추적이라 numstat에 없음(181줄 → 242줄, 이 절 작성 전) |
| `check_sdd.py --base` `e1d0615…`, `7f24d584…`, `d6fbfda2…`, 그리고 `--base` 없이 | 넷 다 PASS: documents 73, features 16, acs 94, tasks 26, changed_paths 8, provider_calls 0 |
| `check_sdd.py --base 9060f4e305dd5d4516e3066ec03755eef5176bbc`(1회차 후보 대비) | PASS, changed_paths 6, 나머지 수치 같음 |
| `python -X utf8 -m unittest tests.test_sdd tests.test_ci_plan tests.test_setup_docs` | Ran 134, OK, 실패·오류·skip 0(157초) |
| 교차 대조 스크립트(scratchpad `xcheck_r6.py`, `python -I`): Spec 표를 읽어 첫 알림·결과 알림·명령 결과·stop 결과·복구 진단·표시 대상 행과 코드 집합, 호출별 도달 집합과 "도달하는 호출" 열, 성공 코드와 표시 코드의 분리, 제목 40자·본문 300자, Plan에 정의된 사례 ID와 Spec·Plan·ADR·세 Task의 참조 비교 | PASS. 첫 알림 7 = 판정 1회 실패 7, 결과 알림 9, 명령 결과 11 = 호출별 도달 집합(콘솔 `baton lounge` 7, `stop` 6, `restart` 8, `recover` 8, `recover --confirm` 8)의 합집합, `lounge_stop_timeout` 행 있음, stop 결과 8행, 복구 진단 8행, 표시 대상 6행. stop 성공 코드 둘은 표시 대상 표 성공 열에만 있고 `recover`의 성공 열은 비어 있음. 사례 정의 93개(N14 추가), 정의되지 않은 참조 0, Plan의 낡은 `N1–N13` 0 |
| 낡은 표현 검색(`두 표`, `결과 알림 형식`, `콘솔 전용`, `판정 1회만 하고`, `진단 스냅숏을 남기고`, 현재 게이트의 `R1–R3 재확인`) | 남은 언급은 revision 5 이전 이력(Spec revision 5 문단, ADR A6 표의 "revision 5" 열, 이 Task 대응표 원인 열과 1회차 기록, 부모 Task의 1회차 후보 검토 행)뿐 |
| `PYTHONPATH="src;." python -X utf8 -m scripts.spec_kit_map create <scratchpad 새 폴더>` 뒤 `check` | 이 절을 채운 최종 파일에서 실행: 결과는 코디네이터에게 보내는 완료 보고에 적는다(아래 메모) |

이 검사는 문서 계약의 정적 검사, 설계 사례 교차 대조, 설계 회귀다. Spec AC나 G0R-AC의 제품 동작 증거가 아니며 라운지 제품 동작은 검증되지 않았다. 공식 V2/V3 증거로 쓰려면 checkout 전용 환경에서 다시 실행해야 한다. 실제 모델·GMS 호출, 원격 Git, Git 쓰기, 설치, 브라우저 공격 재현은 0회다.

메모: `spec_kit_map`의 보기는 원본 파일과 바이트로 대조하므로, 결과를 이 파일에 적으면 다시 어긋난다(1회차의 `SPEC_KIT_DRIFT` 원인). 그래서 최종 결과는 이 파일이 아니라 완료 보고에 남긴다.

### 1회차 (2026-12-06)

환경 변수는 `PYTHONDONTWRITEBYTECODE=1`이며 새 `__pycache__`는 생기지 않았다. 이 worktree에는 checkout 전용 `.venv`가 없어 PATH의 Python 3.12.16(`E:/baton_ai/.venv`, 다른 checkout의 환경)을 바꾸지 않고 `PYTHONPATH=src`로 이 checkout의 소스를 앞에 두었다.

| 명령 | 결과 |
| --- | --- |
| 시작 상태: `git log -1`, `git status --short` | `e1d0615…`, clean |
| 근거 자료 `sha256sum` 두 건 | 코디네이터 초안 `40269d1c…f9d5`, 관리 요청 `2916b94d…7723` |
| 변경량: `git diff --numstat e1d0615`(검증 절 작성 전) | Spec +110/−37, Plan +31/−23, ADR +30/−15, 부모 Task +28/−6, 경계 Task +5/−1, `current.md` +1/−1, `traceability.json` +2/−1(문서 1개 등록). 새 Task 1개 |
| `PYTHONPATH=src python -X utf8 scripts/check_sdd.py --base e1d0615692d7a13f49455e867a09683623953961` | PASS: documents 73, features 16, acs 94, tasks 26, changed_paths 8, provider_calls 0 |
| 같은 검사, `--base 7f24d5842af1cc4a84e65bd61536b0e1fff9904f` | PASS, 같은 수치 |
| 같은 검사, `--base d6fbfda26540cd2533031a7882c8aa56545c26b5` | PASS, 같은 수치 |
| 같은 검사, `--base` 없이 | PASS(유효 base `e1d06156`), 같은 수치 |
| `PYTHONPATH=src python -X utf8 -m unittest tests.test_sdd tests.test_setup_docs`(관리 요청의 검증 argv) | Ran 42, OK, 실패·오류·skip 0 |
| `PYTHONPATH=src python -X utf8 -m unittest tests.test_sdd tests.test_ci_plan tests.test_setup_docs` | Ran 134, OK, 실패·오류·skip 0 |
| `PYTHONPATH="src;." python -X utf8 -m scripts.spec_kit_map create <scratchpad>` 뒤 `check` | 첫 실행: create PASS, check FAIL `SPEC_KIT_DRIFT`. create와 check 사이에 작성자가 이 Task 파일(검증 절)을 고쳐 보기와 원본이 달라졌다. 편집 없이 새 폴더에서 다시 실행: 둘 다 PASS(files 166, documents 73, tasks 26, provider_calls 0). 이 표를 채운 뒤 최종 파일로 한 번 더 실행: 둘 다 PASS |
| 교차 대조 스크립트(scratchpad, `python -I`): Plan 표에 정의된 사례 ID와 Spec·Plan·ADR·세 Task가 참조한 K·L·A·P·S·N·I 범위 비교. Spec AC-13 두 표의 코드와 AC-02의 판정 1회·복구·stop 결과 목록 비교. 문구 길이 | 정의 92개(A1–A20, L1–L28·L18b, N1–N13 포함), 정의되지 않은 참조 0. 첫 알림 7개 = 판정 1회 결과 7개. 결과 알림 9개 = 판정 1회 ∪ 복구 결과 8개. 첫 알림에 `lounge_recovery_*` 없음. stop 결과 8개. 제목 40자·본문 300자 이하. Plan·ADR의 `lounge_already_running`은 서버 쪽 기존 코드(L7, D2)로 실행기 알림 대상이 아님 |
| 낡은 표현 검색(`결과는 셋`, 단일 쿠키 이름, `N1–N11`, `A1–A18`, `L1–L26`, `코드표`, `로그아웃은`, `탭을 복원해 낡은`, `닫기 전 증명`) | 남은 언급은 revision 4 이전을 설명하는 이력(Spec 목적과 상태 C3·C4, ADR A3·A4·A5 표, 경계 Task 대응표, 부모 Task revision 3 → 4 표)뿐 |

이 검사는 문서 계약의 정적 검사, 설계 사례 교차 대조, 설계 회귀다. Spec AC나 G0R-AC의 제품 동작 증거가 아니며 라운지 제품 동작은 검증되지 않았다. 공식 V2/V3 증거로 쓰려면 checkout 전용 환경에서 다시 실행해야 한다. 실제 모델·GMS 호출, 원격 Git, Git 쓰기, 설치, 브라우저 공격 재현은 0회다.
