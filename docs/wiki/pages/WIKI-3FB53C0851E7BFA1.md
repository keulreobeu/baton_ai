# BATON 소스를 바꾸는 절차(SDD)

```json
{"approval_ref":"promotion:2724b55f7ce81910","content_hash":"744329263975b80ae77cc8bdc1d7fd854902e347a777f13033f427d36586027d","created_at":"2026-12-29T16:59:36+00:00","environment":"all","id":"WIKI-3FB53C0851E7BFA1","key":"BATON-SDD","kind":"guide","module":"sdd","owner":"keulreobeu","project":"baton_ai","publication_approved":true,"publication_approved_by":"keulreobeu","replacement":null,"review_at":"2027-06-28T17:05:20+00:00","reviewer":"keulreobeu","revision":5,"risk":"low","sources":[{"path":"docs/sdd.md","sha256":"a0a06077d0c271809934ae70c76b0c09304f106edff6beef4e1b9249a84d24dd"},{"path":"docs/adr/ADR-001-policy-ownership.md","sha256":"a2b535f30afd5f37df4ab05860e771b236f524be98bf5db8627f3a05c2ab6eda"},{"path":"docs/specs/SDD-001.md","sha256":"fc44e7d4898340fde1a4f16bfc08594b17058eed34ec41891307e871005cbd37"}],"status":"ACTIVE","task_id":null,"title":"BATON 소스를 바꾸는 절차(SDD)","updated_at":"2026-12-30T17:05:20+00:00","verified_at":"2026-12-30T17:05:20+00:00","version":"1"}
```

## 목적 및 적용 범위

BATON 저장소의 코드, 규칙, 문서를 바꿀 때 지키는 순서를 짧게 정리했다. 연결한 다른 프로젝트에는 그 프로젝트의 규칙을 쓴다.

## 증상 또는 사용 상황

BATON 저장소에서 작업을 시작할 때 읽는다.

## 원인과 미확인 사항

작은 변경도 과금, 비밀값, 데이터 손실, 승인 경계에 닿으면 위험하다. 그래서 줄 수가 아니라 위험으로 등급을 정한다.

## 실행 절차

1. `docs/HANDOFF.md`의 재개 카드와 `docs/tasks/current.md`에서 현재 작업을 확인한다.
2. 등급을 정한다. L0는 계약과 무관한 README 설명, L1은 기존 계약 안의 수정, L2는 새 기능이나 개발 정책, L3는 인증, 권한, 과금, 전원, 복구, 중요한 구조다.
3. 문서를 준비한다. L1은 기존 Spec과 Task, L2는 Spec과 Task, L3는 Spec, Plan, ADR, Task다. L2와 L3는 승인된 Spec이 있어야 시작한다. 구현 전 문서 검토는 Task마다 최대 2회이고, 두 번째는 첫 검토 뒤 실패하는 시험이나 시제품을 실제로 실행했을 때만 한다.
4. Task에 적은 파일 범위 안에서만 바꾸고 `docs/sdd/traceability.json`에 요구, 완료 기준, 시험을 연결한다.
5. 고치는 동안은 관련 시험(V1, 느린 git 시험은 대표만), 작업 단위가 끝나면 영향받는 모듈 전체와 `scripts/check_sdd.py --base`(V2), 마지막 후보는 `scripts/verify_environment.py` 전체(V3)를 실행한다.
6. L3는 독립 검토를 받는다. 완료하려면 마지막 후보가 V3 전체 검증, 필요한 독립 검토, Windows CI를 모두 통과해야 한다.
7. 허용 목록 안의 작은 변경은 V2를 통과하면 사람이 승인 한 번으로 완료할 수 있다. 전체 테스트는 여러 변경을 모은 PR의 Windows CI가 맡는다.

## 주의사항 및 예외

- V1~V3는 검증 단계이고 L0~L3는 위험 등급이다. 서로 다른 구분이다.
- 실행하지 않았거나 건너뛴 검증은 통과로 적지 않는다.
- 시험과 검증을 위해 실제 모델을 부르지 않는다.
- AGENTS, SDD, Skill 변경은 L0가 아니다.

## 검증 방법 및 결과

`docs/sdd.md`의 현재 본문과 대조해 요약했다. 원본이 바뀌면 이 문서는 검색과 자료에서 빠지며, 다시 확인하고 승인해야 돌아온다.

## 관련 원본

- `docs/sdd.md`
- `docs/adr/ADR-001-policy-ownership.md`
- `docs/specs/SDD-001.md`
