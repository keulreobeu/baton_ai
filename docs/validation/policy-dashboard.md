# POLICY-001 검증 — 2026-12-29

모든 시험은 가짜 공급자로 했다. 실제 모델 호출은 0회다.

## 검증

| 검사 | 환경 | 결과 |
|---|---|---|
| `tests.test_assurance` 22개 | Linux, Python 3.11, 3.12, 3.13 (36f2242) | 통과 |
| 전체 회귀 1,030개, 모듈 45개 | Linux, Python 3.13 (36f2242) | 41개 모듈 통과(`test_credentials` 1개 skip), 4개 모듈의 실패 25개는 base f2882f1의 Linux 실패와 같은 목록 |
| 화면 직접 확인 | Linux Chromium, 폭 1200과 390 (e946a34) | 콘솔 오류 없음, 가로 넘침 없음, 취소 답 적용. 이후 바뀐 안내 문구는 문법 검사만 했다 |
| `check_sdd.py --base f2882f1` | Linux | PASS |
| GitHub Actions windows-latest 3.11/3.12 | Windows | NOT_RUN: 2026-12-29 사용자 결정으로 첫 실제 실행 뒤, PR 33 병합 전에 한 번 돌린다 |
| 실제 구독 계정의 첫 실행 | 사용자 PC | NOT_RUN |

Linux에서 원래 실패하는 4개 모듈은 `test_verification_shadow`, `test_readset`, `test_handoff_flow_cli`, `test_ci_plan`이다.

## 알려진 한계

- 비밀 주소는 브라우저를 여는 명령줄에 잠깐 보인다. 여러 사람이 쓰는 PC에서는 `--no-browser`를 쓴다.
- AC-02의 "검토 기록이 없으면 표준도 승인할 수 없다"와 AC-04의 "올릴 수 없으면 표시한다"는 검토에서 나온 보완이다. 승인된 계약의 뜻
  안에 있다고 보고 넣었으며 사용자 확인을 기다린다.

## Review

구현과 분리된 컨텍스트의 읽기 전용 검토다. 원격 CI나 사용자 승인을 대신하지 않는다.

| 후보 | 판정 | 내용 |
|---|---|---|
| e946a34 | PASS_WITH_FINDINGS | P1 없음. P2 4건: 검토 없는 표준 승인, 부정확한 권고 등. P3 5건 |
| 0203043 | FAIL | P1 1건: 검토 전에 `strict`로 올리면 승인함과 화면 전체가 열리지 않았다. P3 4건 |
| 2e9814c | PASS_WITH_FINDINGS | P1 해소 재현 확인. P2 1건: 고치지 않은 지적을 같은 파일로 다시 물어 통과할 수 있었다. P3 1건은 사용자 확인 기록 |
| fe33576 | PASS_WITH_FINDINGS | P2 해소 재현 확인. P3 1건: 되돌린 파일이 다시 검토되지 않았다 |

36f2242에서 마지막 P3을 고쳤다. 이 수정은 테스트로 확인했으며 다시 검토받지는 않았다.
