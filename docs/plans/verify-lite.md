# VERIFY-LITE-001 구현 계획

```toml
kind = "plan"
id = "PLAN-VERIFY-LITE-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/VERIFY-LITE-001.md"]
```

1. `orchestrator.py`: `fast_batches`로 V1 테스트를 나누고 `validate`에서 동시에 실행한다. 판정 코드는 기존 것을 쓴다.
2. `check_sdd.py`: Task의 `[[design_review]]` 횟수와 형식을 검사한다. `docs/sdd.md`와 Task 템플릿에 규칙을 적는다.
3. 대상 시험, 같은 선택의 한 줄 실행과 나눈 실행 비교, 구현 결과 독립 검토를 수행한다.
4. PR 33 병합 뒤 Windows CI를 돌리고, 사용자 PC에서 V1만 따로 재측정한다.
5. V1의 느린 테스트에서 반복되는 git 호출을 없애고 PC에서 다시 잰다(AC-05).
6. V1에서 느린 git 테스트는 대표 14개만 돌리고 나머지는 승인 전 V2나 V3에 넘긴다(AC-06).

되돌리기: 구현 커밋을 되돌린다. Task 결과에 더한 `deferred_modules`는 이전 코드가 읽지 않는다.
