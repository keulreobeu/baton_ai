# REVIEW-001 검증 — 2026-12-29

실제 모델, GMS, 계정 로그인, 예약 등록, 전원 기능은 사용하지 않았다. 공급자 시험은 모두 가짜 공급자와 가짜 CLI다.

## 검증

환경은 Linux다. 공식 검증 환경인 Windows Python 3.11/3.12가 아니므로 V3 증거가 아니다.

| 범위 | 결과 |
|---|---|
| `tests.test_auto_review` | 23개 통과, skip 0. 최종 코드에서 Python 3.11·3.12·3.13으로 실행 |
| 전체 오프라인 회귀 (`84dc66f`, Python 3.13, 모듈별 병렬 실행) | 969개 실행, 42개 모듈 중 38개 통과. `test_credentials` skip 1 |
| 나머지 4개 모듈 (`test_verification_shadow`, `test_readset`, `test_handoff_flow_cli`, `test_ci_plan`) | PROVIDER-001 착수 base `f2882f1`에서도 실패하는 25개 시험과 정확히 같은 시험이 실패 |
| `scripts/check_sdd.py --base f2882f1` | PASS |
| GitHub Actions Windows 3.11/3.12 | run 52498511126 (`e1ebfcf`): plan, 3.11과 3.12 각 1,042개(실패 0, skip 0), gate 모두 success |
| 사용자 PC의 실제 교차 검토 | 통과. [첫 실제 실행](policy-dashboard.md#첫-실제-실행) |

`84dc66f` 뒤의 코드 변경은 아래 3차 검토의 P3 두 건뿐이며 `test_auto_review`로 확인했다.

## Review

구현과 분리된 컨텍스트의 읽기 전용 검토를 세 번 받았다.

| 대상 | 판정 | 처리 |
|---|---|---|
| `4866c07` | FAIL | P1 1건: 비밀값 가림이 변경 내용을 잘라도 통과할 수 있었다. P2 3건, P3 7건. `f032d20`에서 반영 |
| `f032d20` | FAIL | P1은 줄었으나 P2 3건: 가림·Git 필터로 빠진 내용, 뒤에 거절이 붙은 `PASS`. P3 4건. `84dc66f`에서 반영 |
| `84dc66f` | PASS_WITH_FINDINGS | P1·P2 없음. P3 2건(가려진 목표, base 변경 때 왕복 횟수)은 반영했고 이 수정은 재검토하지 않았다 |

남겨 둔 것: 검토자의 답에 `password="abc"` 같은 글자가 있으면 가림 때문에 형식이 깨져 사람에게 넘어간다. 통과로 바뀌지는 않는다.
가림이 있으면 멈추는 규칙 때문에 로그인 관련 변경은 자동 검토가 자주 멈춘다. 이 저장소의 최근 커밋으로 어림하면 27개 중 5개다.

남은 확인: 사용자가 승인한 것은 2단계 계약 7개 항목이다. AC-04의 추가 중지 조건과 AC-08의 `stale` 조건은 그 계약을 더 엄격하게
구체화한 문구이며 사용자에게 보고한다.
