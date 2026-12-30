# V1을 1분 안으로 줄이는 계획

```toml
kind = "plan"
id = "PLAN-V1-MINUTE-001"
status = "active"
owner = "Claude Code"
specs = ["docs/specs/VERIFY-LITE-001.md"]
```

1. Windows에서 V1의 시간이 어디에 드는지 테스트별로 잰다.
2. SQLite의 디스크 확정과 테스트용 저장소 만들기, 테스트 파일 해석의 되풀이를 없앤다(AC-08).
3. V1에서만 git의 읽기 질문에 파일로 답하고 되풀이되는 작업 폴더를 복사한다(AC-07). 진짜 git과 비교하는 시험을 함께 넣는다.
4. GitHub Windows와 사용자 PC에서 방법별로 잰다. 측정용 임시 파일은 병합 전에 지운다.
5. 독립 검토를 받고, 쓸지 버릴지는 사용자가 정한다.

되돌리기: AC-07은 `orchestrator.py`에서 `BATON_V1_QUICK_GIT`를 넣는 한 줄을 빼면 꺼진다. 나머지는 커밋을 되돌린다. 저장된 자료의 형식은 바뀌지 않는다.
