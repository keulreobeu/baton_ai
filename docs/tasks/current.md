# BATON 현재 개발

## 저장소를 읽고 매주 조사하기

[TASK-RESEARCH-AUTO-001](TASK-RESEARCH-AUTO-001.md) in_progress. AI가 저장소를 읽고 질문을 제안하고, 사람이 고른 질문만 웹에서 조사한다. PR 79로 병합했다. 실제 AI로 돌리니 질문은 받았지만 보고서를 쓰는 권한이 거부돼 고치고 있다.

## 리서치의 근거 기록과 재확인

[TASK-RESEARCH-003](TASK-RESEARCH-003.md) verified. 리서치 스킬이 주장마다 원문 문장을 남기고, 새로 연 AI가 원문과 다시 맞추고, 조사 크기를 구독 구성에 맞추게 한다. 바꾼 스킬로 하는 실제 조사 1건을 마쳤고 PR 78로 병합했다.

## 시작 전에 검토 권하기

[TASK-ADVICE-001](TASK-ADVICE-001.md) in_progress. 검토가 필요한 작업을 `fast`로 등록하려 하면 시작하기 전에 알린다. Windows CI와 병합 결정이 남았다.

## Claude 앱의 대화에서 Claude 쓰기

[TASK-PROVIDER-002](TASK-PROVIDER-002.md) in_progress. Claude 앱이 넘기는 기본 주소 때문에 BATON이 Claude를 막지 않게 한다. Windows CI와 병합 결정이 남았다.

## 0.3.0 배포 준비

[TASK-RELEASE-002](TASK-RELEASE-002.md) verified. 라운지를 뺀 0.3.0의 버전과 안내를 맞추고 설치와 업데이트를 시험한다. PR 76으로 병합했고 0.3.0을 게시했다.

## 검토 결과의 표시와 검토만 다시 하기

[TASK-REVIEW-AGAIN-001](TASK-REVIEW-AGAIN-001.md) verified. 묶음의 전체 검토에 지적이 남으면 통과로 표시하지 않고, 작성이 끝난 작업의 검토만 다시 시킬 수 있게 한다. PR 76으로 병합했다. 실제 AI 확인이 남았다.

## Windows 설치와 업데이트 확인

[TASK-UPGRADE-001](TASK-UPGRADE-001.md) verified. 게시된 0.1.0과 0.2.0에서 새 버전으로 올려도 기록이 남고 작업이 이어지는지 확인하고, 막히던 곳을 고쳤다. PR 74로 병합했다.

## CI 계획의 크기 줄이기

[TASK-CI-PLAN-SIZE-001](TASK-CI-PLAN-SIZE-001.md) verified. 압축 방식을 바꿔 계획을 약 17% 줄였다. PR 74로 병합했다.

## 구독 구성에 맞춘 작업 구조

[TASK-STRUCTURE-001](TASK-STRUCTURE-001.md) verified. 구독 구성(솔로, 콤보, 파워)을 추천하고, 대화가 직접 할지 워커에게 맡길지 정하는 스킬(`baton-work`)을 더한다. PR 74로 병합했다. 실제 AI 확인이 남았다.

## 지워진 테스트 경고

[TASK-LOST-TESTS-001](TASK-LOST-TESTS-001.md) verified. 변경이 테스트나 그 안의 검사를 지우거나 줄이면 승인함에서 경고한다. 승인을 막지는 않는다. PR 74로 병합했다.

## 첫 설정 한 번에 끝내기

[TASK-FIRST-SETUP-001](TASK-FIRST-SETUP-001.md) in_progress. 설치 스크립트 하나와 `baton setup`으로 파일 확인, 설치, 로그인 확인, 스킬 승인, 구독 정보 입력을 이어서 끝낸다. PR 74로 병합했다. 실제 PC 확인이 남았다.

## 대화 나누기 추천

[TASK-SPLIT-001](TASK-SPLIT-001.md) verified. 주제가 바뀌면 AI가 새 대화로 인계하거나 포크하기를 추천하는 스킬(`baton-split`)과, 추천을 알림과 버튼으로 보여 주는 Orca 플러그인이다. PR 68과 69로 병합했다. Windows의 Orca에서 실제로 쓰는 확인이 남았다.

## 라운지를 뺀 배포

[TASK-RELEASE-001](TASK-RELEASE-001.md) verified. UI를 고치기 전까지 배포본에서 라운지를 빼고 나머지 기능만 넣는다. PR 65로 병합했고 0.2.0을 게시했다.

## 악성 스킬 막기

[TASK-SKILL-GUARD-001](TASK-SKILL-GUARD-001.md) verified. 사람이 승인한 내용 그대로인 스킬만 있을 때 AI를 시작하고, 새 스킬은 실행하지 않고 받아 검사한 뒤 승인하면 설치한다. PR 61로 병합했다.

[TASK-SKILL-GUARD-002](TASK-SKILL-GUARD-002.md) verified. 스킬 화면을 빨리 열고 플러그인을 이름으로 보인다. PR 62로 병합했다.

[TASK-SKILL-GUARD-003](TASK-SKILL-GUARD-003.md) verified. 외부 서버 연결 설정을 파일 이름과 관계없이 막는 항목으로 보인다. PR 64로 병합했다.

[TASK-SKILL-GUARD-005](TASK-SKILL-GUARD-005.md) verified. Claude Code의 플러그인 동기화 기록 때문에 작업이 멈추지 않게 한다. PR 75로 병합했다.

[TASK-REVIEW-002](TASK-REVIEW-002.md) verified. 값을 읽는 평범한 코드와 가짜 값을 비밀값으로 보지 않게 한다. PR 75로 병합했다.

[TASK-REALWORK-004](TASK-REALWORK-004.md) verified. AI가 작업 목록을 보기만 해도 범위 밖 변경으로 멈추지 않게 한다. PR 75로 병합했다.

[TASK-SKILL-GUARD-004](TASK-SKILL-GUARD-004.md) verified. Claude 앱이 스킬을 맞추는 동안 쓰는 폴더 때문에 작업이 멈추지 않게 한다. PR 74로 병합했다.

## 라운지 없이 쓰는 리서치 스킬

[TASK-RESEARCH-002](TASK-RESEARCH-002.md) verified. 조사 방법과 규칙을 스킬 하나(`baton-research`)로 묶어 Claude Code, Codex, Antigravity에서 바로 쓴다. PR 65로 병합했다.

## 라운지의 리서치 모드

[TASK-RESEARCH-001](TASK-RESEARCH-001.md) verified. 새 세션에서 `리서치`를 고르면 AI가 demolab의 조사 스킬을 읽고 출처가 달린 보고서를 쓴다. PR 60으로 병합했다.

## 공개 리뷰를 조사해 배정에 반영하기

[TASK-NOTES-001](TASK-NOTES-001.md) in_progress. AI가 조사한 모델 카드를 사람이 받아들이면 배정표에 넣을 줄을 제안하고, 총괄 AI에게 모델의 단점을 알려 준다. Windows CI와 병합 결정이 남았다.

## 변경 검사 강화

[TASK-CHANGE-CHECK-001](TASK-CHANGE-CHECK-001.md) verified. AI가 시작하기 전의 파일을 적어 두고 직접 비교하며, 테스트는 허용한 변경만 담은 새 폴더에서 돌린다.

[TASK-CHANGE-CHECK-002](TASK-CHANGE-CHECK-002.md) verified. 테스트가 작업 폴더 밖에 쓰지 못하게 막는다. 제한 안에서 못 도는 테스트는 GitHub가 돌린다.

## 전체 테스트 나눠 돌리기

[TASK-V3-SPLIT-001](TASK-V3-SPLIT-001.md) verified. 전체 테스트를 기계와 프로세스에 나눠 GitHub에서 약 8분, 사용자 PC에서 약 15분에 끝낸다. PR 52로 병합했다.

## 로컬 웹 라운지

[TASK-LOUNGE-WEB-PORT-001](task-lounge-web-port-001.md) in_progress. 12월 초에 만든 라운지 단위 1·2(실행 아이콘, 프로젝트 연결, AI 연결과 정책 설정)를 현재 main 위로 옮겼다. 단위 3은 사용자가 승인한 LOUNGE-WORK-001(보고함, 작업 맡기기, 새 세션, AI 요약)로 바꿔 구현했고 2026-12-31 main에 병합했다. PC 확인이 남았다.

## 라운지의 채팅 기록

[TASK-LOUNGE-CHATS-001](TASK-LOUNGE-CHATS-001.md) in_progress. AI 대화를 모아 날짜별로 문제, 해결, 결정을 보인다. 2026-12-31 사용자가 설계와 병합을 승인했다. Windows 전체 시험이 남았다.

[TASK-LOUNGE-CHATS-002](TASK-LOUNGE-CHATS-002.md) verified. 라운지를 뺀 배포본에서도 `baton chats`로 채팅 기록만 있는 화면을 연다. PR 65로 병합했다.

## V1을 1분 안으로 줄이기

[TASK-V1-MINUTE-001](TASK-V1-MINUTE-001.md) verified. 편집 중 빠른 검사 V1을 사용자 PC에서 154초에서 57초로 줄였다. 사용자가 2026-12-31 11:27 KST에 쓰기로 정했다. PR 52로 병합했다.

## 동시 실행

[TASK-PARALLEL-001](TASK-PARALLEL-001.md) verified. `baton worker --parallel N`으로 서로 상관없는 Task를 최대 4건까지 함께 실행한다(P1). Windows CI를 통과해 병합했고 사용자 PC에서 실제 AI 두 건을 함께 돌려 확인했다.

[TASK-PARALLEL-002](TASK-PARALLEL-002.md) verified. 목표를 여러 Task로 나눠 계획을 한 번 승인하고, 통과한 변경을 묶음 브랜치에 모아 한 번 승인한다(P2~P5). 독립 검토와 Windows CI를 통과했다. 2027-01-02 사용자 PC에서 실제 AI로 첫 묶음(작업 3개)을 끝까지 돌려 확인했다.

## BATON으로 해 보는 작은 작업 10건

[TASK-REALWORK-001](TASK-REALWORK-001.md) verified. 작은 개선을 BATON 자신에게 맡겨 걸린 시간과 불편한 점을 적었다. PR 44로 병합했다.

7번과 8번은 파일 범위가 달라 [TASK-REALWORK-002](TASK-REALWORK-002.md)에서 따로 고쳤다(verified).

## 실제 작업에서 나온 불편 고치기

[TASK-REALWORK-003](TASK-REALWORK-003.md) verified. 실행할 수 없는 요청을 등록할 때 거절하고, 관련 테스트만으로 교차 검토를 다시 받고, worker가 막힌 작업을 종료 코드로 알린다. PR 49로 병합했다.

## AI 자동 선택의 첫 실제 작업

[TASK-SELECT-RUN-001](TASK-SELECT-RUN-001.md) in_progress. 배정표의 단계로 고른 AI에게 작은 단위 테스트 하나를 맡긴다.

## API 보관함 일원화

[TASK-VAULT-001](TASK-VAULT-001.md) in_progress. GMS 유료 실행을 없애 모든 키를 똑같이 보관하고, 등록된 키의 이름만 에이전트에게 알린다. Windows 전체 회귀와 사용자 PC의 실제 보관함 확인을 마쳤고, 건너뛸 수 있는 시험 때문에 verified로 올리지 못했다.

## 위키 공유 메모리

[TASK-WIKIMEM-001](TASK-WIKIMEM-001.md) in_progress. 작업에 지식을 넣고 메모를 돌려받으며, 메모와 요약 초안을 사람이 승인하면 위키에 올린다. 저장소 문서 원본도 검색된다. Windows CI를 통과해 PR 37로 병합했다. 실제 AI 작업에 지식이 전달되는 것은 확인했고, 그 작업이 끝까지 통과하는 것은 아직 확인하지 못했다.

## 교체 규격

[TASK-SWAP-001](TASK-SWAP-001.md) in_progress. AI 실행, 검토, 지식 검색의 교체 규격(S1~S5)을 구현했고 Windows CI(`7c920c3`)를 통과해 PR 35로 병합했다. AI 자동 선택은 아래 Task에서 이어 간다.

## AI 자동 선택

[TASK-SELECT-001](TASK-SELECT-001.md) in_progress. 배정표에서 AI와 사고 수준을 고르고 실패 원인에 따라 단계를 올린다(A1~A4). PR 41로 병합했다. 첫 실제 실행은 위의 TASK-SELECT-RUN-001에 있다.

## 승인함 알림

[TASK-NOTIFY-001](TASK-NOTIFY-001.md) verified. 새로 결정할 일을 Windows 알림으로 한 번 알린다. 기본은 꺼짐이며 `baton notify --enable`로 켠다. Windows CI와 사용자 PC 확인을 마쳤다.

## 세 공급자 직접 실행과 순차 전환

[TASK-PROVIDER-001](TASK-PROVIDER-001.md) in_progress. Claude·Codex·Antigravity를 구독 로그인으로 실행하고 Task에 적힌 순서로만 전환한다. Windows CI와 첫 실제 실행을 통과했다.

## 자동 교차 검토

[TASK-REVIEW-001](TASK-REVIEW-001.md) verified. 작성에 참여하지 않은 공급자가 읽기 전용으로 검토하고 수정은 최대 2회 왕복한다. Windows CI와 실제 교차 검토, 지적을 고치는 왕복을 통과했다.

## 한도 대기와 재개, 승인함

[TASK-LIMIT-001](TASK-LIMIT-001.md) in_progress. 모두 한도에 걸리면 최대 3회, 24시간 안에서 기다렸다 재개하고 결정할 일은 `baton inbox`에 모은다. Windows CI를 통과했다.

## R&D 모드

[TASK-RD-001](TASK-RD-001.md) in_progress. 숫자 지표 하나로 최대 30회 실험하고 한 공급자가 제안하면 다른 공급자가 반박한다. 반영은 사람이 고른다. Windows CI를 통과했다.

## 검증 강도 선택과 관제 화면

[TASK-POLICY-001](TASK-POLICY-001.md) in_progress. Task마다 빠름, 표준, 엄격을 고르고 `baton dashboard`로 진행 상황과 승인함을 본다. Windows CI를 통과했다.

## 구현 전 문서 검토 상한과 V1 나눠 돌리기

[TASK-VERIFY-LITE-001](TASK-VERIFY-LITE-001.md) verified. 구현 전 문서 검토를 2회로 제한하고 V1 테스트를 최대 4개 묶음으로 동시에 돌린다. PC에서 5분을 넘어 반복되는 git 호출을 없앴고 느린 git 테스트는 검토 전에 대표 14개만 돌린다(나머지는 승인 전). PC에서 V1이 2분 29초~3분 28초로 5분 안에 들어왔고 Windows CI를 통과해 main에 병합했다.

## 다음 Task 모델 라우팅

[TASK-FLOW-MODEL-ROUTING-001](TASK-FLOW-MODEL-ROUTING-001.md) · 활성 프리셋과 상세 역할을 [모델 라우팅](../../skills/baton-flow/references/model-routing.md)에서 확인한다. 새 Orca Task 등록 전에 지원과 승인 tuple을 대조한다. 독립 검토와 게시 상태는 Task에서 추적한다.

## 프로젝트 Setup MVP

[TASK-SETUP-001](TASK-SETUP-001.md) · 프로젝트용 AI 초기 환경 구성과 독립 운영 정책. 2026-11-26 최종안을 바탕으로 Markdown과 배포본을 준비한다. 소유 범위·후보·검증은 Task에 기록한다.

## 기존 SDD 이관 대조

[TASK-META-INVENTORY-001](TASK-META-INVENTORY-001.md)에서 등록 외 문서와 분기별 차이를 확인한다. git-r1 계약은 d19900f에서 다시 대조했으며 별도 draft 보기로 보존한다.

## Spec Kit 오프라인 계약 매핑

[TASK-META-MAP-001](TASK-META-MAP-001.md) in_progress. Phase 2 계약 매핑과 로컬 검증 착수 승인.

## 2026-11-24 통합 자동화 전환 조사

[TASK-META-ASSESS-001](TASK-META-ASSESS-001.md) in_progress. 고정된 기준점의 기존 계약·후보 대조와 신규 설계 초안을 관리한다. G2 fast-forward·ADAPT 수정은 계속 보류다.

## ADAPT-001 RULES 통합 준비

[RULES Task](TASK-ADAPT-RULES-001.md) rev3 승인 및 검증 대기 상태를 확인한다.

지난 작업 기록은 [지난 작업 기록](history.md)에 있다.

## SDD 재개 우선 확인 — 2026-11-04

이번 재개 인계는 TASK-SDD-001의 최종1줄 독립 재검토·실제CI·증거 연결/완료 판정까지다.
실제 지시/체크리스트는 [SDD Task](TASK-SDD-001.md#2026-11-04-sdd-잔여-작업-재개-체크리스트),
첫 입력은 [HANDOFF 상단 요약](../HANDOFF.md). POWER 구현은 SDD 잔여와 섞지 않는다.
