# PLAN-CHANGE-CHECK-001 — 변경 검사 강화 계획

```toml
kind = "plan"
id = "PLAN-CHANGE-CHECK-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/CHANGE-CHECK-001.md"]
```

1. `src/baton/untouched.py`: 파일 기록, 비교, Git 설정 비교, 깨끗한 폴더.
2. `orchestrator.py`의 실행과 검증, `runtime.py`의 Orca 확인에 붙인다.
3. 숨기는 방법을 모두 `tests/test_untouched.py`에 넣고 관련 회귀를 돌린다.
4. 작성에 참여하지 않은 쪽의 독립 검토, Windows 전체 테스트, 사용자 PC에서 V1·V2·V3 시간 전후 비교.
5. PC에서 쓰기 제한 실행을 모델 호출 없이 시험하고 Spec을 개정한다. 별도 PR이다.
6. 쓰기 제한 실행(REQ-03): `src/baton/confine.py`를 `Orchestrator.validate`, `rd.py`, `git_lifecycle.py`에 붙이고, PC에서 전체 테스트를 제한 안에서 돌려 `tests/left_to_ci.txt`를 만든다. TASK-CHANGE-CHECK-002로 한다.

되돌리기: 구현 커밋을 되돌린다. Task 결과에 더한 `file_record`와 `file-records` 폴더는 이전 코드가 읽지 않는다.
