# PROVIDER-001 검증 — 2026-12-29

실제 모델, GMS, 계정 로그인, 예약 등록, 전원 기능은 사용하지 않았다. 공급자 시험은 모두 가짜 CLI다.

## 검증

환경은 Linux, Python 3.13이다. 공식 검증 환경인 Windows Python 3.11/3.12가 아니므로 V3 증거가 아니다.

| 범위 | 결과 |
|---|---|
| `tests.test_provider_chain` | 34개 통과, skip 0. 최종 수정 뒤 Python 3.11·3.12·3.13에서 실행 |
| 전체 오프라인 회귀 (`aeb9833`, 모듈별 병렬 실행) | 946개 실행, 41개 모듈 중 37개 통과. `test_credentials` skip 1 |
| 나머지 4개 모듈 (`test_verification_shadow`, `test_readset`, `test_handoff_flow_cli`, `test_ci_plan`) | 25개 시험 실패. 착수 base `f2882f1`에서도 같은 25개가 실패하므로 이번 변경의 회귀가 아니다 |
| `scripts/check_sdd.py --base f2882f1` | PASS |
| GitHub Actions Windows 3.11/3.12 (`2c89067`, run 52437696706) | plan, offline 두 개, gate 모두 success. 보류 결정 전에 시작된 실행이다 |
| 사용자 PC의 실제 `claude`·`codex`·`agy` 실행 | 세 CLI 모두 동작. [첫 실제 실행](policy-dashboard.md#첫-실제-실행) |

`aeb9833` 뒤의 코드 변경은 Antigravity 정규식 허용 규칙 판정 한 곳뿐이며 `test_provider_chain`으로 확인했다.

## Review

구현과 분리된 컨텍스트의 읽기 전용 검토를 세 번 받았다.

| 대상 | 판정 | 처리 |
|---|---|---|
| `a44d652` | FAIL | P1 1건: stderr 경고나 모델 답변을 로그인 만료로 읽어 공급자를 바꿨다. P2 4건, P3 6건. 모두 `10d3cc6`, `aeb9833`에서 반영 |
| `10d3cc6` | PASS_WITH_FINDINGS | P2 1건: Spec AC-09가 완화됐다. 원래 문구로 되돌리고 코드를 고쳤다. P3도 반영 |
| `aeb9833` | PASS_WITH_FINDINGS | P1·P2 없음. P3 1건(정규식 허용 규칙)은 반영했고 이 수정은 재검토하지 않았다 |

남은 확인: 사용자가 승인한 것은 1단계 계약 8개 항목이다. AC-04의 추가 차단 설정과 AC-07의 유료 크레딧·지출 한도 중지는
그 계약을 더 엄격하게 구체화한 문구이며 사용자에게 보고한다.
