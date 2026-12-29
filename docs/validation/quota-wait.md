# LIMIT-001 검증 — 2026-12-29

실제 모델, GMS, 계정 로그인, 예약 등록, 전원 기능은 사용하지 않았다. 공급자 시험은 가짜 CLI, 시간은 가짜 시계다.

## 검증

환경은 Linux다. 공식 검증 환경인 Windows Python 3.11/3.12가 아니므로 V3 증거가 아니다.

| 범위 | 결과 |
|---|---|
| `tests.test_quota_wait` | 21개 통과, skip 0. 최종 코드에서 Python 3.11·3.12·3.13으로 실행 |
| 전체 오프라인 회귀 (`7412ee1`, Python 3.13, 모듈별 병렬 실행) | 990개 실행, 43개 모듈 중 39개 통과. `test_credentials` skip 1 |
| 나머지 4개 모듈 (`test_verification_shadow`, `test_readset`, `test_handoff_flow_cli`, `test_ci_plan`) | PROVIDER-001 착수 base `f2882f1`에서도 실패하는 25개 시험과 정확히 같은 시험이 실패 |
| `scripts/check_sdd.py --base f2882f1` | PASS |
| GitHub Actions Windows 3.11/3.12 | run 52498511126 (`e1ebfcf`): plan, 3.11과 3.12 각 1,042개(실패 0, skip 0), gate 모두 success |
| 사용자 PC의 실제 한도 오류와 재개 | NOT_RUN |

첫 전체 회귀(`cd124b2`)에서 `test_flow_evidence` 1개가 새로 실패했다. `approve`의 내부 호출 형식이 바뀐 탓이며 `7412ee1`에서
고쳤다. `7412ee1` 뒤의 코드 변경은 아래 2차 검토의 P3뿐이며 `test_quota_wait`, `test_provider_chain`, `test_managed_harness`로 확인했다.

초기화 시각의 문구는 Codex 공개 소스와 Claude Code·Antigravity의 공개된 오류 사례에서 확인했다. 실제 오류로는 확인하지 않았다.

## Review

구현과 분리된 컨텍스트의 읽기 전용 검토를 두 번 받았다.

| 대상 | 판정 | 처리 |
|---|---|---|
| `cd124b2` | FAIL | P1 없음. P2 3건: 24시간 뒤에 시작되는 재개, 승인함에 안 보이는 만료된 대기, 사라지는 취소 요청. P3 6건. `7412ee1`에서 반영 |
| `7412ee1` | PASS_WITH_FINDINGS | P1·P2 없음. P3 3건(거부된 재개가 쓰는 실행 횟수, 너무 짧은 대기, 시간대 이름)은 반영했고 이 수정은 재검토하지 않았다 |

남겨 둔 것: 대기를 저장하는 순간에 일시 정지나 취소가 들어오면 `quota_wait`에 `waiting`이 남는다. Task 상태가 우선하므로 재개되지는 않는다.

남은 확인: 사용자가 승인한 것은 3단계 계약 8개 항목이다. AC-03의 최소 15분 대기와 AC-07의 추가 표시 대상은 구현 중 구체화한
문구이며 사용자에게 보고한다.
