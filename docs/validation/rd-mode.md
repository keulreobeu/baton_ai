# RD-001 검증 — 2026-12-29

모든 시험은 가짜 공급자와 작은 실제 평가 스크립트로 했다. 실제 모델 호출은 0회다.

## 검증

| 검사 | 환경 | 결과 |
|---|---|---|
| `tests.test_rd` 18개 | Linux, Python 3.11, 3.12, 3.13 (72a40b5) | 통과 |
| `tests.test_auto_review` 23개, `tests.test_quota_wait` 21개 | Linux, Python 3.11, 3.13 (72a40b5) | 통과 |
| 전체 회귀 1,008개, 모듈 44개 | Linux, Python 3.13 (72a40b5) | 40개 모듈 통과(`test_credentials` 1개 skip), 4개 모듈의 실패 25개는 base f2882f1의 Linux 실패와 같은 목록 |
| `check_sdd.py --base f2882f1` | Linux | PASS |
| GitHub Actions windows-latest 3.11/3.12 | Windows | run 52498511126 (`e1ebfcf`): plan, 3.11과 3.12 각 1,042개(실패 0, skip 0), gate 모두 success |
| 실제 구독 계정의 첫 실험 | 사용자 PC | NOT_RUN |

Linux에서 원래 실패하는 4개 모듈은 `test_verification_shadow`, `test_readset`, `test_handoff_flow_cli`, `test_ci_plan`이다.

## 알려진 한계

- 평가되는 코드는 사용자 권한으로 돌며 실행 중 점수를 꾸며 낼 수 있다. 반박자의 측정 의심과 사람의 최종 선택으로 줄일 뿐 막지는 못한다.
- Git 필터가 내용을 바꾸는 파일은 `promote`가 거부한다. 작업 폴더에서 직접 가져와야 한다.
- Spec 개정 2의 보완(`discard` 등)은 2026-12-29 사용자가 5단계 결정 카드에서 승인했다.

## Review

구현과 분리된 컨텍스트의 읽기 전용 검토다. 원격 CI나 사용자 승인을 대신하지 않는다.

| 후보 | 판정 | 내용 |
|---|---|---|
| 1cf99f2 | FAIL | P1 1건: 제안자 폴더에 숨긴 `.pyc`나 Git에서 가린 파일로 점수를 올릴 수 있었다. P2 6건, P3 9건 |
| 86ef142 | PASS_WITH_FINDINGS | P1 해소 재현 확인. P2 1건은 Spec 개정 기록, P3 5건 |

72a40b5에서 P2와 P3 N2, N3, N4, N6을 고치고 N5는 한계로 기록했다. 이 마지막 수정은 테스트로 확인했으며 다시 검토받지는 않았다.
