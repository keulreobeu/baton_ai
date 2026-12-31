# TASK-LOUNGE-WEB-G3-DESIGN-001 · 단위 3 중복 실행 방지·복구 설계(G3)

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-G3-DESIGN-001"
status = "in_progress"
owner = "라운지 코디네이터 / Claude 작성 워커(설계 전용) / 별도 Codex 검토 워커"
level = 3
specs = ["docs/specs/lounge-web-001.md", "docs/specs/FLOW-001.md"]
spec_revision = 14
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
parent = "docs/tasks/task-lounge-web-mvp-001.md"
unit2_task = "docs/tasks/task-lounge-web-unit2-001.md"
base = "fe38a68fd99deb4ef17c1badd295fd813b0a2f4a"
round1_candidate = "dc6b22dbf1e523d53cdeeeec1d712bf598961edd"
scope = ["docs/specs/lounge-web-001.md", "docs/plans/lounge-web-mvp.md", "docs/adr/adr-lounge-web-001.md", "docs/tasks/task-lounge-web-g3-design-001.md", "docs/tasks/task-lounge-web-unit2-001.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["FLOW-001-AC-03"]
design_acs = ["LOUNGE-WEB-001-AC-08", "LOUNGE-WEB-001-AC-09", "LOUNGE-WEB-001-AC-10"]
```

## 배정과 범위

Orca 배정 `task_d57c04eb1823` / `ctx_d1bef1971975`(2026-12-07). 고정 base `fe38a68`(G2 수락 제품 후보 `7cb4190591588ed21cf1c6ebcdda9f8b560c4735`의 로컬 증거 기록 커밋)에서 문서만 고친다. 이번 회차는 **설계 전용**이다. 작성자는 제품 코드·시험을 만들지 않는다. 후보 고정, 독립 검토 배정, Git 저장은 코디네이터가 맡는다. 새 워크트리·서브워커·원격 Git·실자격·실모델 시험은 0회다.

### 사용자 발언 "승인"의 정확한 대상 (2026-12-07, 코디네이터 전달)

| 대상 | 정확한 범위 | 이 승인이 아닌 것 |
| --- | --- | --- |
| 단위 2 범위 수락(G2) | 두 호스트 상태와 호스트별 개별 설치, 정책 편집, 모의 CLI로 검증한 Claude AI 설정 요청과 관리 정책 고지. Windows Codex AI 설정 요청은 격리 입증 전 확인 토큰·프로세스 이전에 거절한다 | 원격 CI 통과, 실모델·실제 CLI 관측, 제품 검증 완료, Codex 격리 해제 |
| 단위 3 기본안(O5) | 활성 프로젝트 루트 `.baton/prompts/` 바로 아래 `*.md`만 목록에 올리고, 패키지에 읽기 전용 예시 1개를 싣는다. 폴더 생성과 예시 복사는 사용자가 직접 한다. 쓰기 요청은 대상·범위를 미리보기에서 확인한다 | 라운지의 폴더 생성·복사, 하위 폴더 재귀, G2 쓰기 범위 확장 |
| 단위 3 구현 | 이 Task의 복구 설계가 독립 검토 PASS를 받는 조건으로만 착수할 수 있다 | 이 설계의 자동 승인, 별도 승인 범위를 넘는 자동 복구 |

G2 수락 대상 제품 후보는 `7cb4190`, 로컬 증거 기록은 `fe38a68`이다. 원격 CI는 실행되지 않았고 증거가 없다. 이 Task는 미래 단위 3의 권한을 넓히지 않는다. 아래 설계 선택은 작성자 설계이며 사용자 결정으로 기록하지 않는다.

### 재계획 판단 (1회차)

L3 Route A. 입력은 `.local_runtime/g2-readiness/decision.md`(추적 안 됨)의 4절 9개 기준과 5절 O5다. 4절 4번(`create`와 `run` 사이 공백)은 "명시가 없으면 FAIL"이라 기존 D8을 보완해야 한다. 그래서 D6–D8을 실제 코드와 다시 대조하고 ADR A14로 고친다. Spec은 AC 본문을 바꾸지 않고 REQ-03에 설계 절을 더하는 개정 14다. 계약 변경 위험이 있는 판단은 아래 "코디네이터 확인 항목"으로 넘긴다.

## 2회차 (배정 `task_93ad9ef95a59` / `ctx_6fbbbc1313b2`)

### 1회차 독립 판정

1회차 문서 후보 `dc6b22dbf1e523d53cdeeeec1d712bf598961edd`(tree `2a65bd77c9a3265e759152ae550ce40928d8d52b`, 부모 `fe38a68`)의 독립 설계 검토는 **FAIL**이다. 지적은 6건이고 보고서는 검토 checkout의 `.local_runtime/g3-design-r1/review.md`(추적 안 됨)에 있다. 검토자는 `check_sdd --base fe38a68` PASS, 문서 회귀 4/4, 소스 인용 대조를 함께 기록했다. 아홉 기준 판정은 다음과 같다.

- 충족: G3-2, G3-9
- 부분 충족: G3-1, G3-8
- 미충족: G3-3~7

### 재계획 판단 (2회차)

L3 Route A를 유지한다. 코디네이터 결정은 기존 AC-08~10과 사용자가 고른 모델·역할 조합을 유지하는 것이다. local 전용으로 축소하지 않고 다른 모델로 대체하지 않는다. O8은 신뢰 가능한 입력·권한의 출처 문제로 다룬다. 같은 Task·같은 허용 8경로·같은 base에서 여섯 지적을 한 후보에 묶는다. 구현은 하지 않는다.

기존 CLI로 막을 수 없는 경합은 확실한 사실만 관찰하고 사용자 경로를 안내한다. 시도별 복구 보장에 managed 변경이 꼭 필요한 곳에는 최소 선행 계약과 선택지를 적고 사용자·코디네이터 결정으로 넘긴다. 정본은 [ADR A15](../adr/adr-lounge-web-001.md)이며 A14는 이력이다.

### 출처 구분

| 출처 | 이 Task에서의 항목 |
| --- | --- |
| 사용자 결정(기존) | AC-08~10 본문, D7, O5, G2 범위 수락, 단위 3 구현의 조건(이 설계의 독립 PASS) |
| 코디네이터 결정(2회차) | AC-08~10과 모델·역할 선택 유지, local 전용·대체 금지, O8을 입력·권한 출처 문제로 다룸, O8 1안 방향(사용자 답 전 제안) |
| 입력 자료 | 결정 메모 4절 9개 기준, 1회차 검토 지적 6건 |
| 작성자 설계 | A15-1~A15-10의 방법. 그중 사용자 결정이 필요한 것은 아래 "제품 결정" 1–4 |

### 2회차 코드 대조 (base `fe38a68`, 1회차 표의 정정)

| 사실 | 위치 | 설계 반영 |
| --- | --- | --- |
| `claim`은 READY·lease·예산만 본다. `run`은 Task ID만 받으며 기대 시도가 없다 | `managed.py:323`–`346`, `managed_cli.py:96`–`104`·`231` | 지연된 자식을 시간으로 막을 수 없다. A15-3 단일 사용 세대, A15-6 P1 |
| 같은 `run` 프로세스 안의 자동 재시도는 lease를 놓고 READY로 돌린 뒤 다시 claim한다 | `orchestrator.py:462`–`467`, `490`–`496` | 내부 재시도는 같은 세대의 소유로 본다. 사이에 다른 주체가 끼면 자식의 다음 claim이 `task_not_ready`가 된다 |
| `baton worker`는 local READY 행을 실행한다 | `orchestrator.py:925`–`944` | 외부 claim은 막지 못하므로 "다른 실행 주체"로 관찰한다 |
| `create`는 기존 행이 있으면 INSERT 없이 비교한다. 외부 `provider`·`priority`는 저장 본문과 hash를 바꾼다 | `managed.py:290`–`311`, `450`–`482` | 원시 요청 해시와 `managed_hash`를 나눈다. 재시작 대조는 `status`의 필드 비교로 하고 `create` 재호출은 0이다 |
| `status`는 FAILED 등에서 행 JSON과 종료 3을 낸다 | `managed_cli.py:219`–`220`, `249`–`252` | 종료 3도 유효 관측이다(A15-5) |
| `report`는 `reports/`·`events.jsonl`을 쓴다 | `managed.py:531`–`552` | 사용자가 "결과 열기"를 할 때만 부르고 부수 효과를 표시한다 |
| `ready`(`resume`·`retry`)는 기대 attempt·lease 인자가 없다 | `managed.py:420`–`448`, `managed_cli.py:239` | 시도 결속이 없다. A15-6 (b) 안내 전용, (a) P2·P3 |
| `run_process` job 할당 실패는 조용히 job 없이 진행한다. 시간 초과 때 자식 트리를 끝낸다 | `execution.py:59`–`113`, `126`–`141` | 대리자는 일시 정지 자식에 job 할당을 성공한 뒤에만 재개한다(A15-3) |
| launcher는 breakaway를 거부당하면 플래그 없이 다시 시도한다 | `lounge_launcher.py:633`–`648` | 제품 Task 수명의 증거가 아니다. breakaway를 확인할 수 없으면 등록 전 차단한다(A15-4) |
| Orca binding 단계 `intent`→`workspace`→`submitting`→`submitted`→`running`. 소유권 재확인은 `submitted` 뒤에 한다 | `runtime.py:425`–`605`(567–583) | 역할별 표(A15-7) |
| `ingest`는 역할·D·event_id·sequence와 Orca 재조회(orca task·run·workspace·owner·종료)를 요구한다. 재생·충돌·과거를 구별한다 | `runtime.py:608`–`660` | 영수증 대조와 호출 0 조건 |
| `reconcile`은 채택과 비시작 확인 중 하나만 받는다. 채택은 D·run·workspace·과거 ID·저장소·base·owned/released를 확인한다. 비시작 확인은 D가 없을 때만, 역할별로 정산한다 | `runtime.py:98`–`109`, `870`–`921`, `tests/test_flow_runtime.py:799`–`811` | 운영자가 찾은 D' 채택 경로를 포함한다 |
| `intent`·`workspace` 단계나 binding 없는 lease는 `ready`·`reconcile` 모두 거절한다 | `managed.py:434`–`436`, `runtime.py:877`–`878`, `903`–`904` | 기존 CLI에 적법 정산 경로가 없다. 관찰·안내와 P4 |
| Orca 필수 ID는 `run_id`·`repo_id`·`coordinator_id`다. `coordinator_id`는 검증하지 않고 기록만 한다 | `managed.py:113`–`118`, `runtime.py:451`, `496`, `913` | O8 1안의 식별자 출처(A15-7) |
| local Codex에는 Task별 모델 주입이 없다. routing은 Orca 전용이다 | `managed_cli.py:176`–`179`, `execution.py:239`–`241`, `285`–`292`, `routing.py:338`–`374` | 특정 모델·Claude 선택은 Orca 조합만 가능하다. 대체하지 않는다(A15-8) |
| local 실행은 HEAD worktree와 context 제한을 쓴다 | `orchestrator.py:385`–`399`, `managed.py:147`–`156` | 미리보기에 "커밋된 HEAD 기준"을 표시한다. AI 조회는 별도 경로다(A15-9) |
| 기존 이력은 출처 식별이 같은 현재 루트도 쓴다 | `lounge_projects.py:478`–`494` | A15-10 |

Orca CLI 1.4.286의 `repo show`·`orchestration run-list`·`run-show` 명령 존재는 `--help`로만 확인했다. 실제 조회·계정 접근은 0회다.

### 여섯 지적 → 설계 대응

| 지적 | 반례 요지 | 대응(A15) | 사례 |
| --- | --- | --- | --- |
| 1 지연 자식의 claim | P 생성 뒤 pid 기록 전 서버 종료, 120초 뒤 Q, P가 시도 1·2를 가져감 | 단일 사용 세대: 대리자가 claim 전에 `launching(g)→runner_started(g)`를 스스로 기록한다. 재시작은 `revoked(g)`로만 성공한다. 시간 조건 없음(A15-3) | L01–L14, N02 |
| 2 데이터 일치 ≠ 실행 소유 | 외부 같은 ID 다른·같은 본문, 외부 설정 변경, `attempt` 증가만으로 소유 추정 | 원시 요청 해시와 `managed_hash`, 세 증거 분리, 필드 비교 재시작 대조, 실행 직전 hash 확인(A15-1·2) | A03–A04, B03–B08, L10, L14 |
| 3 복구 확인의 효과 | 확인과 CLI 전이 사이 다른 운영자 개입, 재전송 호출 수 | `resume`·`retry`는 선행 계약 전까지 안내만 한다(b). 계약은 P1–P3(a). 재전송 확인은 `create` 1회만, 실행은 별도 확인(A15-2·6) | R01–R07, B01·B02, P05 |
| 4 breakaway 거부 | 거부 뒤 재시도한 자식이 부모 job과 함께 종료 | 확인할 수 없으면 등록 전 차단. 생성 거부 뒤 플래그 없는 재시도 0. 라운지가 끝내는 대상 명시(A15-4) | D01–D06 |
| 5 Orca 소유권·입력 | `submitted` 단계, 리뷰 binding, 운영자가 찾은 D' 채택, 영수증 재생·과거 | 역할별 적법 입력·입력 주체 표, 읽기 전용 `worker-show` 대조, 과거·불일치 호출 0, 정산 경로 없는 단계는 안내(A15-7) | O01–O10 |
| 6 O8·AI 조회 | local 고정으로 선택 조합 상실, AC-10 근거·권한 | 선택 조합 유지, O8 입력 검증 전 차단·대체 0, 도구 없는 AI 조회와 인용 대조(A15-7·8·9) | N03, N05, A07–A10, Q01–Q05 |

### 승인 조건 (9개 기준)

| 조건 | 내용 | 정상 | 반례 |
| --- | --- | --- | --- |
| G3-1 ID·데이터 결속 | UUID→`LOUNGE-<uuid>`. 같은 키·같은 `request_sha256`은 기존 행 반환. 다른 고정 필드(프로젝트·루트 포함)는 409, managed 충돌은 `create_rejected`, 새 ID 0 | N01, A01, A02 | A03, A04, B04, B07 |
| G3-2 원장 선기록 | 단계 기록 커밋 전 다음 외부 호출 0 | N01 | A05, A06 |
| G3-3 `submitting` 재시작 | `status`만 호출하고 `create` 재호출 0. 행이 있으면 필드 비교, 없으면 `not_submitted`. 재전송은 확인 뒤 `create` 1회. 늦은 커밋에도 행 1개 | B01, B03, B06, B09 | B02, B05, B08, B10, B11 |
| G3-4 등록 뒤 실행 공백 | `submitted`·`launching(g)`·`runner_started(g)`를 구분한다. 시작 불명은 세대 취소 뒤에만 다시 시작한다. 시간 조건 없음 | L01, L02, L07 | L03, L04, L08 |
| G3-5 실행 중복 | 세대당 `baton run` 최대 1회. 취소된 세대의 claim 0. 외부·내부 claim 구분 | N02, L12 | L05, L06, L09, L10, L11, L13, L14 |
| G3-6 복구 입력·시도 결속 | 네 거절 코드는 `확인 필요`. 시도 결속 없는 `resume`·`retry`는 선행 계약 전 라운지 호출 0. Orca는 역할별 적법 입력을 대조한 뒤 확인 1회에 1회, 과거·불일치는 0 | N03, O01, O04, O05 | R01–R07, O02, O03, O06–O10 |
| G3-7 분리 수명 | 서버·job 종료 뒤 대리자 생존, 확인 불가면 등록·실행 전 차단 | D01, D02, D05 | D03, D04, D06 |
| G3-8 A/B·미리보기·조합 | A 결과는 A 요청 하나에. 템플릿·대상·권한·조합 변경과 경로 이탈은 실행 0과 재확인. 선택 조합의 대체 0 | P01, N03 | P02–P05, A07–A10 |
| G3-9 managed 직접 접근 0 | 라운지 서버·대리자는 managed DB·모듈을 열지 않음 | S01 | S01(정적 위반 주입) |
| AC-10 조회 | 모델 없는 조회, 승인한 읽기 전용 AI 조회, 인용 대조, 불확실 시 호출 0 | N04, N05, Q01 | Q02–Q05 |
| 지속성 | 재시작 뒤 각 행을 자기 루트에서 관찰, 보관은 읽기 전용 | S02 | S03 |

### 합성 시험 사례

공통 장치는 다음과 같다.

- fake `baton` 진입점 기록기: argv·cwd·순서·종료 코드·출력
- fake managed 저장소: 행 수·상태·`attempt`·lease·pid·hash·binding
- 대리자 생성 기록기, 일시 정지와 job 할당 주입, OS 프로세스 생존 조회 주입
- fake `orca` 읽기 전용 조회(`repo show`·`run-show`·`worker-show`)
- 실제 분리 fake 프로세스(D01·D02·D05)

서버 종료는 원장 커밋 직후 핸들러를 끊고 같은 `BATON_HOME`으로 새 서버를 여는 것으로 만든다. 실모델·실제 Codex·Claude·Orca·자격 호출은 0이다. 시간은 어떤 사례에서도 실행 허가 조건이 아니다.

열 정의:

- **create**: `baton create` 호출 수
- **대리자**: 실행 대리자 생성 시도/성공
- **claim**: 라운지 세대 자식의 claim(L)과 외부 claim(E)
- **복구**: 라운지가 실행한 `resume`·`retry`·`runtime reconcile`·`runtime ingest` 수
- **행**: 그 Task의 managed 행 수

값은 사례 끝 누적치다. "→"는 사용자 확인 뒤 값이다. `status`는 제한하지 않고 `report`는 N04에서만 부른다. (a)/(b)는 A15-6의 선행 계약 채택/미채택이다.

| ID | 상황 | 기대 원장 → 화면 | create | 대리자 | claim | 복구 | 행 | 재전송·복구 조건 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| N01 | 정상 local Codex 기본 모델 제출 | `submitting`→`submitted`→`launching(1)`→`runner_started(1)`→`run_finished(1)` → 결과 상태 | 1 | 1/1 | L1 | 0 | 1 | — |
| N02 | N01 중 rate_limit·검증 실패로 managed 내부 재시도 | 같은 세대, `run_finished`에 마지막 attempt 2 | 1 | 1/1 | L2(내부) | 0 | 1 | 새 확인 없음 |
| N03 | 정상 Orca 조합(O8 입력 검증, 등록 tuple = 미리보기) → 실행 → 운영자 영수증 | 대리자의 `run`이 dispatch 1 → 실행 중 → 영수증 대조 → 확인 → 정산 | 1 | 1/1 | L1(dispatch 1) | ingest 1 | 1 | 영수증 일치 + 확인 |
| N04 | 결과 열기 | `report` 1회, 파생 파일 쓰기 표시, 모델 0 | 1 | 1/1 | L1 | 0 | 1 | — |
| N05 | 읽기 전용 AI 조회(Claude logged_in, 사용자 확인 자료 2개) | AI 1회(fake). 인용 중 보낸 목록 밖 1건은 "근거 미확인" | 0 | 0 | 0 | 0 | — | 명시 승인 1회 |
| A01 | 같은 UUID 동시 POST 2개 | INSERT 1건, 다른 쪽은 처리 중 | 1 | 1/1 | L1 | 0 | 1 | — |
| A02 | N01 뒤 응답 유실 재전송 | 기존 행·관측 반환 | 1 | 1/1 | L1 | 0 | 1 | — |
| A03 | 같은 UUID, 고정 필드 다름 | 409 `request_id_conflict` | 1 | 1/1 | L1 | 0 | 1 | 새 미리보기·새 UUID |
| A04 | 다른 프로젝트·루트에서 같은 UUID·같은 managed 본문 | 409 `request_id_conflict` | 0 | 0 | 0 | 0 | 0 | 없음 |
| A05 | 원장 INSERT 실패 | 오류 `ledger_unavailable` | 0 | 0 | 0 | 0 | 0 | 다시 확정 가능 |
| A06 | `create` 성공 뒤 `submitted` 기록 실패 | `submitting` 유지, 실행 중단 → 재관측 B03 | 1 | 0 | 0 | 0 | 1 | B03 |
| A07 | 등록된 `routing_selection`이 미리보기 tuple과 다름 | 확인 필요 `selection_changed` | 1 | 0 | 0 | 0 | 1 | 새 미리보기 |
| A08 | Orca 조합인데 O8 입력 없음·`repo show` 경로 불일치·Run 없음·종료됨 | 미리보기 차단, 필요한 입력 표시 | 0 | 0 | 0 | 0 | 0 | 입력 검증 뒤 |
| A09 | 특정 모델·Claude 선택에 Orca 조합 불가 | 차단. local 기본 모델로 대체 0 | 0 | 0 | 0 | 0 | 0 | 조합 입력 뒤 |
| A10 | 선택 호스트의 구독 판정이 `logged_in` 아님·과금 변수 | 미리보기 차단 | 0 | 0 | 0 | 0 | 0 | 로그인 뒤 재확인 |
| B01 | `submitting` 뒤 `create` 전 서버 종료 | `status` `unknown_task` → `not_submitted` | 0 → 1 | 0 → 1/1 | → L1 | 0 | 0 → 1 | 다시 보내기 확인(`create`만) + 실행 확인 |
| B02 | `create` 자식 실행 중 종료, job이 자식 종료(미커밋) | B01과 같음 | 1 → 2 | 0 → 1/1 | → L1 | 0 | 0 → 1 | B01과 같음 |
| B03 | `create` 커밋 뒤 기록 전 종료 | `status` 행 → 필드 비교 일치 → `submitted`, `managed_hash` 기록 | 1 | 0 → 1/1 | → L1 | 0 | 1 | 실행 확인 |
| B04 | 외부가 같은 ID 다른 본문을 먼저 등록 | 라운지 `create` `task_id_conflict` → `create_rejected` | 1 | 0 | 0 | 0 | 1(외부) | 없음. 결과 연결 0 |
| B05 | B04를 재시작 대조에서 발견 | 필드 비교 불일치 → `create_rejected(managed_body_mismatch)` | 1 | 0 | 0 | 0 | 1 | 없음 |
| B06 | 외부가 같은 ID 같은 본문 등록(또는 늦은 라운지 커밋) | 데이터 일치, "등록 주체 미확인". 실행은 READY·attempt 0일 때만 | 1 | 0 → 1/1 | → L1 | 0 | 1 | 실행 확인 |
| B07 | 외부 `provider`·`priority` 변경 뒤 실행 확인 | hash ≠ `managed_hash` → 확인 필요 | 1 | 0 | 0 | 0 | 1 | 없음(새 요청) |
| B08 | 늦은 `create` 커밋(job 할당 실패 주입) 뒤 재전송 | 재전송 `create`가 기존 행 반환 | 2 | → 1/1 | → L1 | 0 | **1** | 같은 원시 본문 |
| B09 | `status` 종료 3 + FAILED 행 | 유효 관측 → 실패 | 1 | 1/1 | L1 | 0 | 1 | R02 |
| B10 | `status` 종료 2(저장소)·시간 초과 | `observation_failed` | 0 | 0 | 0 | 0 | — | 다시 관찰만 |
| B11 | 출처 식별 불일치 | 원본 Task 저장소 없음. 같은 원본을 재연결했으면 현재 루트로 관찰 | 0 | 0 | 0 | 0 | — | CLI 0 |
| L01 | `submitted` 뒤 `launching` 전 종료 | 재시작: READY·attempt 0 → 실행 확인 필요 | 1 | 0 → 1/1 | → L1 | 0 | 1 | 실행 확인 |
| L02 | `launching(1)` 뒤 생성 전 종료 | 재시작 확인 → `revoked(1)`, `launching(2)` | 1 | 0 → 1/1 | → L1 | 0 | 1 | 재시작 확인(시간 무관) |
| L03 | 대리자 P(1) 생성 직후 종료, P는 전이 전 | 재시작 확인 → `revoked(1)` → Q(2). P는 깨어나 전이 실패로 종료 | 1 | 1/1 → 2/2 | P 0, Q L1 | 0 | 1 | 재시작 확인 |
| L04 | P가 먼저 `runner_started(1)` | 재시작 확인 409 `generation_active` | 1 | 1/1 | P L1 | 0 | 1 | 없음 |
| L05 | Q(2) 시도 1 재시도 가능 실패 → 외부 `retry`로 READY → 지연 P(1, 취소됨) | P claim 0. 사용자가 실행 확인하면 세대 3이 시도 2 | 1 | 2/2 → 3/3 | L1 → L2, P 0 | 0 | 1 | 실행 확인 |
| L06 | `runner_started(g)` 대리자 생존 중 재시작·복구 요청 | 409, 관찰만 | 1 | 1/1 | L1 | 0 | 1 | 없음 |
| L07 | 대리자 종료 확인(pid·생성 시각) + READY·attempt 그대로 | 실행 확인 → 세대 2 | 1 | 1/1 → 2/2 | → L1 | 0 | 1 | 실행 확인 |
| L08 | 대리자 종료 확인 불가(접근 거부) | 생존 간주, 관찰 | 1 | 1/1 | — | 0 | 1 | 없음 |
| L09 | 대리자 사전 확인 실패(attempt ≠ a, lease, hash, 미정산 binding, 예산) | `run_finished(precheck_failed)` | 1 | 1/1 | 0 | 0 | 1 | 관측별 |
| L10 | 외부 `baton worker`·터미널 `run`이 먼저 claim | 대리자 자식 `worker_busy`·`task_not_ready` → "다른 실행 주체" | 1 | 1/1 | L0, E1 | 0 | 1 | 없음 |
| L11 | 자식 job 할당 실패 | 실행 전 자식 종료, `child_job_unavailable` | 1 | 1/1 | 0 | 0 | 1 | 원인 해소 뒤 실행 확인 |
| L12 | 실행 확인 동시 2회 | 조건부 갱신 1건 | 1 | 1/1 | L1 | 0 | 1 | — |
| L13 | 결과 기록 전 대리자 강제 종료 | job이 자식 종료, "소유 미확인", lease 남음 → R01 | 1 | 1/1 | L1 | 0 | 1 | R01 |
| L14 | 관찰 전에 끝난 시도 | `run_finished` 있으면 "라운지 시도 N", 없으면 "소유 미확인" | 1 | 1/1 | L1 | 0 | 1 | — |
| D01 | 서버 job 없음 | 대리자 생존(서버 종료 뒤) | 1 | 1/1 | L1 | 0 | 1 | — |
| D02 | 서버 `KILL_ON_JOB_CLOSE` job, breakaway 허용 | job 닫은 뒤 대리자·자식 생존 | 1 | 1/1 | L1 | 0 | 1 | — |
| D03 | breakaway 불허 확인 | 미리보기·등록 전 차단 | 0 | 0 | 0 | 0 | 0 | 바로가기 실행·터미널 안내 |
| D04 | 미리보기 통과 뒤 생성 거부(`OSError`) | `launch_blocked(detached_lifetime_unproven)`. 플래그 없는 재시도 0 | 1 | 1/0 | 0 | 0 | 1 | 원인 해소 뒤 실행 확인 |
| D05 | 라운지 stop·restart·recover(AC-02) | 대리자·자식 생존, 라운지가 끝낸 것은 서버 PID뿐 | 1 | 1/1 | L1 | 0 | 1 | — |
| D06 | 짧은 명령 60초 초과 | 그 자식만 job 종료, 결과 불명 → `status` | — | — | — | 0 | — | 자동 재호출 0 |
| R01 | local lease, 라운지 세대 종료 확인 | 확인 필요. (b) 정확한 `resume --task T --recover-running`·cwd 안내. (a) 확인 → P2 | 1 | 1/1 | L1 | (b) 0 / (a) 1 | 1 | (a)만 확인 1회 |
| R02 | FAILED·BLOCKED·INTERRUPTED, lease 없음 | (b) `retry --task T` 안내, 외부 복구 뒤 READY면 실행 확인. (a) P3 | 1 | 1/1 → 2/2 | → L2 | (b) 0 / (a) 1 | 1 | 복구와 실행 확인 분리 |
| R03 | 복구 확인 뒤 다른 운영자가 N 복구·N+1 시작·사망 | (b) 호출 0, 현재 N+1 표시. (a) 기대값 불일치 거절, 효과 0 | 1 | 1/1 | L1, E1 | 0 / 1(거절) | 1 | 새 관측으로 재확인 |
| R04 | 외부 `uncertain_dispatch` | 확인 필요, 안내만 | — | 0 | — | 0 | 1 | — |
| R05 | `worker_still_alive`(lease pid 생존) | 관찰 | 1 | 1/1 | L1 | 0 | 1 | — |
| R06 | REVIEW_REQUIRED·WAITING_FOR_APPROVAL·COMPLETED·CANCELLED | 복구 제안 0 | 1 | 1/1 | L1 | 0 | 1 | — |
| R07 | Orca 행에 `resume` 강제 POST | 409 `action_not_offered` | 1 | 1/1 | L1 | 0 | 1 | — |
| O01 | author `running` D, 새 영수증(n > 저장) | `worker-show` 대조 일치 → 확인 → ingest | 1 | 1/1 | L1 | 1 | 1 | 영수증 + 확인 |
| O02 | 같은 event·같은 내용 재생 | `settlement_pending`이면 확인 뒤 ingest 1, 아니면 0 | 1 | 1/1 | L1 | 0 또는 1 | 1 | — |
| O03 | 다른 내용의 같은 event, sequence ≤ 저장, 과거 D, 역할·run·workspace·orca task 불일치, Orca 미종료 | 호출 0, 불일치 항목 표시 | 1 | 1/1 | L1 | 0 | 1 | 올바른 영수증 |
| O04 | `submitted`(D 저장) | 채택 F(D) 대조 → 확인 → `reconcile` 1 | 1 | 1/1 | L1 | 1 | 1 | — |
| O05 | `unknown`·`submitting`+workspace, 저장 D 없음, 운영자가 실제 작업자 D' 제공 | D' 과거 아님·run·workspace 일치 → 채택 1 | 1 | 1/1 | L1 | 1 | 1 | D' 입력 + 확인 |
| O06 | `unknown`·`submitting`, D 없음, 운영자 부재 증언 | (b) 명령·operator·역할 안내만 | 1 | 1/1 | L1 | 0 | 1 | P4 또는 운영자 직접 |
| O07 | `intent`·`workspace` lease 또는 binding 없는 lease | 적법 경로 없음, 관찰·안내 | 1 | 1/1 | L1 | 0 | 1 | P4 |
| O08 | reviewer binding 미정산(author lease 없음) | `role: "reviewer"`로 O01–O06 규칙. `runtime review` 0 | 1 | 1/1 | L1 | 규칙별 | 1 | — |
| O09 | 미정산 binding이 있는 Task에 실행 확인 | 대리자 사전 확인 실패, dispatch 0 | 1 | 1/1 | 0 | 0 | 1 | — |
| O10 | 영수증 대조 뒤 확인 전에 다른 운영자가 정산 | 실행 직전 재관측 불일치 409 | 1 | 1/1 | L1 | 0 | 1 | 새 관측 |
| P01 | A 실행 중 B로 전환 후 B 제출 | A 행 불변, A는 A 루트에서 관찰 | A1·B1 | 각 1/1 | 각 L1 | 0 | 각 1 | — |
| P02 | 미리보기 뒤 템플릿 내용 변경 | 409 `preview_changed`, 원장 0 | 0 | 0 | 0 | 0 | 0 | 새 미리보기 |
| P03 | `..`·링크·reparse·하위 폴더·루트 밖 템플릿 | 목록·미리보기·제출 거절 | 0 | 0 | 0 | 0 | 0 | 없음 |
| P04 | 제출의 종류·범위·대상·조합 변조, 대상 비활성·보관 | 409 | 0 | 0 | 0 | 0 | 0 | 새 미리보기 |
| P05 | `not_submitted` 재전송 시 템플릿·권한·활성 프로젝트가 바뀜 | 저장된 원래 내용·대상과 현재 차이를 보이고 재확인. 저장 본문만 보냄. 대상 식별 불일치·비활성이면 0 | 0 → 1 | 0 | 0 | 0 | 0 → 1 | 원래 대상이 활성 + 확인 |
| Q01 | 모델 없는 이력 | 원장·`status`, AI 0 | — | — | — | 0 | — | — |
| Q02 | AI 조회에서 Codex 선택 | G2 격리 미입증 차단. Claude 대체 0 | 0 | 0 | 0 | 0 | — | 없음 |
| Q03 | 구독·버전·제어·과금 불확실 | AI 0 | 0 | 0 | 0 | 0 | — | 상태 확인 뒤 |
| Q04 | 프로젝트 밖·홈·링크 파일 선택 | 거절, AI 0 | 0 | 0 | 0 | 0 | — | 없음 |
| Q05 | AI 답의 인용이 보낸 목록 밖·확인 불가 | "근거 미확인" 표시 | 0 | 0 | 0 | 0 | — | — |
| S01 | 정적·런타임 접근 검사 | 라운지 서버·대리자 모듈에 `baton.managed`·`baton.runtime` import 0, `harness-managed`·`managed_tasks` 0, `sqlite3.connect`는 `lounge.sqlite3`만. CLI 자식은 별개 | — | — | — | — | — | — |
| S02 | 두 프로젝트 진행 행이 있는 채 재시작 | 각자 루트에서 `status`, 한쪽 실패가 다른 쪽에 영향 없음 | 각 1 | 각 1/1 | 각 L1 | 0 | 각 1 | — |
| S03 | 보관 프로젝트 이력 | 읽기 전용, 제안 0 | — | — | — | 0 | — | 없음 |

### 제품 결정 (사용자 답 필요, 작성자 제안 표시)

1. **D7 정밀화(실행 대리자).** 라운지 서버가 `baton run`을 직접 띄우지 않고, 단일 사용 세대를 스스로 기록하는 대리자가 띄운다. managed 진입점·argv는 같다. 거부하면 시작 불명 세대의 Task는 라운지에서 영구히 관찰만 하고 터미널 경로를 안내한다. 그렇지 않으면 2번의 P1이 필요하다.
2. **선행 managed 계약.** (b) 기본안: `resume`·`retry`와 Orca 비시작 확인은 안내 전용이다. (a) P1–P4를 별도 L3 Task로 구현하면 라운지 안에서 시도별 복구를 확인 뒤 실행한다. AC-09의 "각각 사용자 확인 뒤 실행"을 라운지 안의 실행으로 요구하면 (a)를 골라야 한다.
3. **O8 방법(1안, 제안).** `repo_id`는 `orca repo show --repo path:<루트>`, `run_id`는 사용자가 고른 기존 Run(`run-list`·`run-show`)이다. `coordinator_id`는 Run의 조정자 표시값이고 없으면 미검증 기록값이다. 영수증은 그 Run 조정자가 받은 실제 알림을 운영자가 붙여 넣는다. 결정 전에는 Orca 조합이 차단된다. 그래서 특정 모델·Claude 실행도 차단된다(대체 0).
4. **AC-10 AI 조회 경로(작성자 설계).** 도구 없는 Claude 경로와 라운지가 읽은 자료만 쓴다. Codex AI 조회는 G2 격리가 입증될 때까지 0이다.

코디네이터 확인 항목은 두 가지다. 하나는 D6 결정자를 코디네이터 채택으로 충분히 볼지다. 다른 하나는 초기값 짧은 명령 상한 60초의 채택이다. 관측 창 120초는 폐기했다.

### 2회차 검증 (작성자, 모델 0)

이 checkout의 `.venv/Scripts/python.exe`로 `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`, `-B -X utf8`을 주고 실행했다. 실모델·Codex·Claude·Orca 조회, 실자격, 원격 Git, 새 워크트리, 추가 워커는 모두 0이다. Orca CLI는 `--help`만 읽었다.

| 검사 | 결과 |
| --- | --- |
| `check_sdd.py --base fe38a68…`(Task base) | PASS, changed_paths 8, documents 88, tasks 41, features 16, AC 94, provider_calls 0 |
| `check_sdd.py --base dc6b22db…`(부모, 1회차 후보) | PASS, changed_paths 7, 같은 수치 |
| `tests.test_sdd tests.test_lounge_notify tests.test_adapt_docs tests.test_setup_docs` | 87/87 OK, 실패·오류·skip 0 |
| 소스 인용 대조 | 2회차 절과 ADR A15의 `파일:줄` 인용 39/39가 `git show fe38a68:<path>`의 실제 범위 안에 있다. 핵심 토큰 20/20이 그 범위에 있다(정적 스크립트) |
| 사례 구조 | 사례 76개, 중복 0, 행마다 9열. 승인 조건 표와 지적 대응 표가 가리키는 사례는 모두 있고, 모든 사례는 한 조건 이상에 매핑된다 |
| diff·범위 | `git diff --check`는 Task base와 부모 기준 모두 통과. 부모 대비 수정 7개, Task base 대비 8경로(허용 범위 그대로, `traceability.json`은 1회차 등록 유지). 제품 코드·시험 변경 0, 미커밋 |

**여섯 지적의 독립 재현 경로.** 검토자는 각 지적의 반례 일정을 아래 사례의 열로 대조하면 된다.

1. 지연 자식 → L02–L05·L13: 세대 취소 뒤 P claim 0, 시간 조건 없음
2. 소유 증거 → A04·B04–B08·L10·L14: 데이터 일치·관측·소유가 각각 다른 열과 화면 값으로 나온다
3. 복구 경합 → R01–R03, 재전송 → B01·B02·P05: (b)에서 라운지 복구 0, 재전송 확인은 `create`만
4. breakaway → D03·D04: 등록 전 차단 또는 생성 0
5. Orca → O01–O10: 역할·D·event·sequence·과거 ID별 호출 0/1
6. 조합·AC-10 → A07–A10·N03·N05·Q01–Q05: 대체 0, 인용 대조

## 1회차 이력

아래는 1회차 문서 후보 `dc6b22db`의 작성자 기록이다. 1회차의 설계 요약, G3-1…G3-9 표, 합성 사례 C01–C45, 코디네이터 확인 항목은 FAIL로 대체되어 이 파일에서 뺐다. 원문은 `dc6b22db`의 같은 경로에 있다. 코드 대조와 검증 결과는 이력으로 남긴다. 그중 `status` 해석, 관측 창, local 한정, `breakaway=false` 실행은 2회차 표가 정정한다.

### 1회차 D6–D8 코드 대조 (base `fe38a68`, 이력)

| 문서 주장 | 실제 코드 | 판정·G3 반영 |
| --- | --- | --- |
| D6 같은 요청 재전송은 기존 행 반환, 다른 내용은 `task_id_conflict` | `ManagedStore.create`(`src/baton/managed.py:290`–`311`)는 같은 `task_id`의 저장 hash 또는 다시 검증한 본문이 같으면 행을 유지하고, 다르면 `task_id_conflict`다. 모든 갱신은 `BEGIN IMMEDIATE`(`managed.py:264`–`278`)라 동시 `create` 두 개도 행 하나다 | 일치. 재전송 본문은 원장에 저장한 바이트를 그대로 쓴다(A14-1) |
| 결정 메모 4-3: routing이 바뀌면 재전송이 `task_id_conflict` | `routing.prepare`(`src/baton/routing.py:349`–`353`)는 이전 행과 routing 의도가 같으면 저장된 선택을 재사용한다. 같은 본문 재전송은 충돌하지 않는다 | 메모 정정. 충돌은 본문이 다를 때만 난다. 단위 3 라운지 본문은 routing을 쓰지 않는다(A14-7) |
| D6 `LOUNGE-<id>`가 managed ID 형식을 통과 | `identifier`는 `[A-Za-z0-9_-]{1,100}`(`src/baton/contracts.py:68`–`71`). `LOUNGE-` + UUID 36자 = 43자 | 일치 |
| D6·D8 관찰은 `status --task` | `status --task`는 `store.get`(`managed_cli.py:219`–`220`). 행이 없으면 `HarnessError("unknown_task")`(`managed.py:284`–`288`) → 종료 2와 `{"status":"error","error":"unknown_task"}`. 저장소 오류는 `storage_unavailable`·`invalid_input_or_storage`(`managed_cli.py:253`–`260`) | 일치. `unknown_task`만 "행 없음"으로 읽고 나머지 오류는 관측 실패다(A14-3) |
| 관찰이 순수 읽기 | `ManagedStore.__init__`(`managed.py:226`–`234`)는 상태 폴더를 만들고 `CREATE TABLE IF NOT EXISTS`를 실행한다 | 부수 효과 기록. `status`는 대상의 `.local_runtime/harness-managed`에 빈 저장소를 만들 수 있다. managed 행은 만들지 않는다(사례 C14·C42) |
| D8 `submitting`만 정의 | 기존 D8에는 `create` 성공 뒤 `run` 시작 전 상태가 없다 | **공백(메모 4-4).** A14-2가 `launching`·`launched`·`launch_unknown`·`launch_failed`를 더한다 |
| D7 local `run`의 수명 | `Orchestrator.run`(`src/baton/orchestrator.py:354`–`366`)은 task·worktree 실행 잠금을 끝까지 잡는다. 두 번째 `run`은 `worker_busy`. `claim`(`managed.py:323`–`346`)은 `READY`가 아니면 `task_not_ready`, 시도·시간 예산 초과면 `execution_budget_exhausted`이고 `PLANNING`에 `lease`·`pid=os.getpid()`를 남긴다 | 일치. 중복 `run`은 store가 막는다. 라운지는 이를 우회하지 않는다 |
| D7 Orca `run` | `runtime.dispatch`(`src/baton/runtime.py:425`)는 task 잠금 안에서 기존 binding이 `settled`가 아니면 아무것도 하지 않고 반환한다(`runtime.py:445`–`446`). binding 단계는 `intent`→`workspace`→`submitting`→`submitted`→`running`이고 실패하면 `settled`(시작 전) 또는 `unknown`이다(`runtime.py:587`–`597`). `run` 프로세스는 dispatch 뒤 끝나며 Task는 lease를 유지한다 | 일치. Orca `run` 프로세스 종료는 Task 종료가 아니다(A14-5) |
| D7 분리 시작 | `execution.run_process`(`src/baton/execution.py:126`–`141`)는 `_WindowsJob`(`execution.py:59`–`96`, `KILL_ON_JOB_CLOSE`)을 건다. job 할당 실패는 조용히 job 없이 진행한다. 라운지 서버 시작만 `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | BREAKAWAY` 후 거부 시 재시도한다(`src/baton/lounge_launcher.py:633`–`648`) | `run`은 launcher와 같은 분리 방식, 짧은 명령(`create`·`status`·`report`·복구)은 `run_process`(A14-4) |
| D7 pid | ADR 맥락: venv `Scripts\pythonw.exe`는 기본 인터프리터를 자식으로 띄우는 리디렉터일 수 있다. `server_interpreter`(`lounge_launcher.py:615`–`619`)는 리디렉터를 풀지 않는다 | **보완.** 라운지가 기록한 `Popen` pid는 lease pid와 다를 수 있다. 표시·제안에만 쓰고 lease와 비교하거나 종료하지 않는다(A14-4) |
| D8 복구 진입점 | `--recover-running`은 `resume`에만 있다(`managed_cli.py:104`). `resume`·`retry`는 둘 다 `store.ready`이고 `retry`는 항상 `recover=False`다(`managed_cli.py:239`). `ready`(`managed.py:420`–`448`)는 `READY`로만 바꾸며 실행을 시작하지 않는다. Orca lease는 `recover`여도 `orca_settlement_required`다 | 일치. 복구 뒤 실행은 별도 확인의 `run`이다(A14-6) |
| D8 `runtime reconcile` 입력 | `reconcile`(`runtime.py:890`–`921`)은 `confirmed_not_started: true`와 `adopt_unknown: true` 중 정확히 하나를 요구한다. 비시작 확인은 binding이 `unknown`·`submitting`이고 `dispatch_id`가 없을 때만이며 결과는 `BLOCKED`다(`runtime.py:870`–`887`, `operator`는 identifier). 채택은 `unknown`·`submitting`·`submitted`와 `workspace_id`가 있고 요청 `dispatch_id`를 Orca에서 읽은 값이 binding과 같아야 한다 | 입력을 A14-5에 고정. 라운지는 실행하지 않고 안내만 한다 |
| D8 `runtime ingest` 입력 | `ingest`(`runtime.py:608`–`660`)는 영수증 `dispatch_id`(binding과 같음), `event_id`, 1 이상 정수 `sequence`, 선택 `role`을 받고 Orca를 다시 읽어 종료 상태일 때만 정산한다 | 영수증 출처는 Orca 알림이다. 라운지는 영수증을 만들지 않고 실행하지 않는다(A14-5) |
| D8 거절 코드 | ADR은 네 코드, Spec AC-09는 `recovery_confirmation_required`를 빠뜨렸다 | Spec REQ-03 설계 절에서 네 코드를 모두 `확인 필요`로 둔다(AC 본문 불변) |
| 원장 테이블 | 단위 1 `requests`(`src/baton/lounge_projects.py:50`–`62`)는 `request_id` 기본키, 프로젝트·루트·`task_id`·종류·상태·출처 식별을 갖고 `history`(`lounge_projects.py:462`–`499`)가 다시 보내지 않고 관찰한다 | 단위 3이 열을 더한다. 기존 행·출처 식별 규칙은 유지(A14-1) |

### 1회차 검증 (작성자, 모델 0, 이력)

아래 결과는 이 checkout의 `.venv/Scripts/python.exe`로 실행한 최종 작업 트리 기준이다.

| 검사 | 명령 | 결과 |
| --- | --- | --- |
| Task-base SDD | `scripts/check_sdd.py --base fe38a68fd99deb4ef17c1badd295fd813b0a2f4a` | 아래 "실행 결과" |
| 문서 회귀 | `-m unittest tests.test_sdd tests.test_lounge_notify tests.test_adapt_docs tests.test_setup_docs` | 아래 "실행 결과" |
| 코드-문서 대조 | 위 표의 파일·줄을 base에서 직접 읽음(정적, 모델 0) | 일치 7, 보완 4(공백·pid·관찰 부수 효과·거절 코드 누락), 메모 정정 1 |
| diff·범위 | `git diff --stat fe38a68`, `git status --short`, `git diff --check` | 아래 "실행 결과" |

#### 1회차 실행 결과

환경 변수는 `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`이고 `-B -X utf8`로 실행했다. 실모델·Codex·Orca·네트워크 호출, 실자격 접근, 원격 Git은 모두 0회다.

- **SDD.** `check_sdd.py --base fe38a68…` PASS(`changed_paths` 8, documents 88, tasks 41, features 16, AC 94, `provider_calls` 0, `static_contract_check_only`).
- **문서 회귀.** `tests.test_sdd tests.test_lounge_notify tests.test_adapt_docs tests.test_setup_docs` 87/87 OK, 실패·오류·skip 0. `test_lounge_notify`는 Spec AC-13 표를 읽는 회귀다. 개정 14의 REQ-03 절 추가 뒤에도 통과했다.
- **코드-문서 대조.** 위 대조표와 A14가 인용한 26개 위치를 `git show fe38a68:<path>`의 해당 줄 범위에서 핵심 문자열로 다시 확인해 26/26 일치했다(정적 스크립트, 실행 코드 없음).
- **diff·범위.** `git diff --check fe38a68` 통과, 신규 Task 줄 끝 공백 0. 변경은 수정 7개(`adr-lounge-web-001.md` +76/−1, `lounge-web-mvp.md` +8/−2, `traceability.json` +1, `lounge-web-001.md` +12/−2, `current.md` +3/−1, `task-lounge-web-mvp-001.md` +5/−1, `task-lounge-web-unit2-001.md` +9)와 신규 1개(이 Task)다. 모두 배정 허용 범위 8개 안이다. 제품 코드·시험 변경은 0이다. 작업 트리는 LF로 썼고 Git `core.autocrlf=true`가 정규화한다.
- 이 검사는 문서 계약의 정적 검사와 설계 대조다. 단위 3 AC의 통과 증거가 아니다. 공식 V3는 문서 전용 후보라 코디네이터가 필요 여부를 정한다.

## 남은 일

- 코디네이터: 2회차 문서 후보를 고정하고 작성자와 분리된 Codex 독립 검토를 배정한다. 검토 초점은 여섯 지적의 대응, G3-1…G3-9의 정상·반례, A15의 세대·증거·역할별 입력이다.
- 사용자: 위 "제품 결정" 1–4.
- 독립 PASS와 결정 뒤 단위 3 구현(`src/baton/lounge_requests.py`, 실행 대리자, `tests/test_lounge_requests.py`, 예시 템플릿 1개)을 별도 Task로 배정한다. 선행 계약 (a)를 고르면 managed 변경 Task가 먼저다.
- 원격 CI, 실제 Orca·CLI 관측은 열려 있다.
