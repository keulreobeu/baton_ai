# V3-SPLIT-001 구현 계획

```toml
kind = "plan"
id = "PLAN-V3-SPLIT-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/V3-SPLIT-001.md"]
```

1. 지난 실행 기록 85개와 시험 실행으로 어디서 오래 걸리는지 잰다.
2. `scripts/suite_groups.py`에 나누는 방법과 합친 결과의 확인을 두고 `verify_environment.py`가 쓴다.
3. `ci_plan.py`가 기계 수와 각 기계의 몫을 확인하고 `verify.yml`이 기계를 늘린다.
4. GitHub Windows와 사용자 PC에서 방법마다 잰다. 결과는 Task에 적는다.
5. 독립 검토와 실제 CI를 거쳐 사용자가 쓸지 정한다.

되돌리기: 구현 커밋을 되돌린다. 저장하는 자료의 형식은 바뀌지 않는다.
