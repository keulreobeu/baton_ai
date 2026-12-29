# POLICY-001 검증 — 2026-12-29

자동 시험은 모두 가짜 공급자로 했다. 실제 모델은 아래 "첫 실제 실행"에서 사용자 승인으로 3번 불렀다.

## 검증

| 검사 | 환경 | 결과 |
|---|---|---|
| `tests.test_assurance` 30개, `tests.test_provider_chain` 35개 | Linux, Python 3.11, 3.12, 3.13 (23c77e5) | 통과 |
| 전체 회귀 1,039개, 모듈 45개 | Linux, Python 3.13 (23c77e5) | 41개 모듈 통과(`test_credentials` 1개 skip), 4개 모듈의 실패 25개는 base f2882f1의 Linux 실패와 같은 목록 |
| 화면 직접 확인 | Linux Chromium, 폭 1200과 390 (e946a34) | 콘솔 오류 없음, 가로 넘침 없음, 취소 답 적용. 이후 바뀐 안내 문구는 문법 검사만 했다 |
| `check_sdd.py --base f2882f1` | Linux | PASS |
| GitHub Actions windows-latest 3.11/3.12 | Windows | run 52498511126 (`e1ebfcf`): plan, 3.11과 3.12 각 1,042개(실패 0, skip 0), gate 모두 success |
| 실제 구독 계정의 첫 실행 | 사용자 PC (1dbd412) | 아래 표 |

Linux에서 원래 실패하는 4개 모듈은 `test_verification_shadow`, `test_readset`, `test_handoff_flow_cli`, `test_ci_plan`이다.

## 첫 실제 실행

2026-12-29, Windows 11, Python 3.12, Claude Code 2.1.358, codex-cli 0.180.0, agy 1.6.4. 연습 저장소에서 작은 버그를 고치게 했다.

| Task | 결과 |
|---|---|
| Claude 작성, Codex 검토, `strict` | 테스트, 검토(PASS), 새 폴더 확인 통과. 540.8초 중 524.1초가 Codex 검토 |
| Antigravity 작성, `fast` | 테스트 통과, 35.7초 |
| Claude 작성, Claude 데스크톱 앱 안에서 실행 | 모델 호출 전에 `ANTHROPIC_BASE_URL`로 차단. 값은 공식 주소였으나 규칙대로 막았다 |

나온 문제와 처리(개정 2):

- Codex는 37초 만에 끝났으나 샌드박스 도우미가 출력을 붙잡아 약 8분을 더 기다렸다. 도우미 종료와 호출 종료가 24ms 차이였다. AC-10으로 고쳤다.
- 조건을 모두 통과해도 승인할 수 없었다. AC-09로 고쳤다.
- Antigravity의 캐시 읽기가 입력보다 커서 토큰이 불명확으로 집계됐다. 캐시를 입력에 더하도록 고쳤다.
- 측정 기록의 프로젝트 이름이 늘 `jipdam`이었다. 저장소 경로의 해시로 바꿨다.
- 고친 코드(d398fb1)의 오프라인 시험을 PC에서 돌리니 1개가 실패했다. venv의 `python.exe`처럼 곧바로 자식을 띄우는 프로그램은 작업 그룹에 들어가기
  전에 띄운 자식이 그룹 밖에 남았다. GitHub의 Windows 시험은 venv가 아니라 드러나지 않았다. 프로그램을 멈춘 상태로 만들어 그룹에 넣은 뒤
  시작하도록 고쳤다. 5749bb8을 같은 PC에서 확인했다: 실패하던 시험 3회, `test_provider_chain` 35개, `test_harness_operations` 10개,
  `test_managed_providers` 20개 통과, 남은 프로세스 없음, 연습 Task 두 개의 승인 가능 표시.
- PR 33의 자동 검토(Codex)가 찾았다. Windows의 변경 목록은 소문자 이름이라, `README.md`처럼 대문자가 든 파일을 바꾸면 교차 검토가
  `review_material_incomplete`로 멈췄다. 새 파일의 대문자도 사라질 수 있었고 승인 커밋도 같은 이름을 썼다. Git이 쓰는 이름을 그대로 쓰도록 고쳤다.
  같은 PC에서 새 시험이 926f990에서는 이 사유로 실패하고 215ebb2에서는 통과했다(관련 시험 82개 통과).

Codex를 작성자로 쓰는 실제 실행과 고친 뒤의 재실행은 아직 하지 않았다.

## 알려진 한계

- Windows에서는 허용 경로가 소문자로 저장돼 AI에게도 소문자로 보인다. 아직 없는 파일을 `docs/NewGuide.md`처럼 적으면 AI가 소문자 이름으로 만들 수 있다.
- 바로 승인한 Task의 커밋이 병합 뒤 브랜치째 지워지고 Git에서도 정리되면, 거기에 의존하는 Task는 시작하지 못한다. 취소하고 의존 관계 없이 다시 등록한다.
- 승인이 커밋 직후 중단된 뒤 누군가 그 브랜치를 메시지는 그대로 두고 내용만 고치면(`--amend`) 승인이 `changes_since_validation`으로
  계속 거부된다. 잘못된 내용이 승인되지는 않는다. 그 브랜치의 이름을 바꾸면 다시 승인할 수 있다.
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
| aa8d451 (개정 2) | PASS_WITH_FINDINGS | P2 4건, P3 5건. 5865ace에서 고쳤다 |
| 5865ace | PASS_WITH_FINDINGS | P1 없음. 지적 6건을 79e142b에서 고쳤고 다음 검토에서 해소를 확인했다 |
| 79e142b | PASS_WITH_FINDINGS | P2 1건: 두 번 중단된 승인이 계속 막혔다. P3 4건 |
| 23c77e5 | PASS_WITH_FINDINGS | P2 해소 재현 확인. P3 1건은 위 "알려진 한계"에 적었다 |
| 5d0fd77 (CI 계획 전달) | PASS_WITH_FINDINGS | 약해진 검사 없음. P3 3건을 고쳤다 |
| 03326e1 (Windows 작업 그룹) | PASS_WITH_FINDINGS | 코드 P1·P2 없음. P2 1건은 최종 HEAD의 Windows CI가 필요하다는 증거 지적. P3 3건을 고쳤다 |
| 215ebb2 (Windows 파일 이름) | PASS_WITH_FINDINGS | P2 2건: 최종 HEAD의 Windows CI 필요, 이름별 색인 갱신이 중단된 승인을 막을 수 있음. 뒤의 것과 P3 1건을 고쳤고, P3 1건은 "알려진 한계"에 적었다 |
| e4f068b (색인과 겹치는 이름) | PASS_WITH_FINDINGS | P2 1건: 겹치는 이름이 R&D 실험을 멈춘 채로 뒀다. P3 1건: 희소 체크아웃의 색인 표시. 둘 다 고쳐 시험으로 확인했다 |

fe33576의 마지막 P3은 36f2242에서 고쳤다. 이 수정은 테스트로 확인했으며 따로 다시 검토받지는 않았다.
