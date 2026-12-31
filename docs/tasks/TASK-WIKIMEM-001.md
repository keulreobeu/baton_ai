# TASK-WIKIMEM-001 — 위키 공유 메모리 W1~W3

```toml
kind = "task"
id = "TASK-WIKIMEM-001"
status = "in_progress"
owner = "Claude Code"
level = 3
specs = ["docs/specs/SDD-001.md", "docs/specs/WIKIMEM-001.md"]
plan = "docs/plans/swap-ports.md"
adr = "docs/adr/ADR-SWAP-001.md"
scope = ["README.md", "docs/designs/user-decisions.md", "docs/plans/swap-ports.md", "docs/sdd/traceability.json", "docs/specs/WIKIMEM-001.md", "docs/tasks/TASK-WIKIMEM-001.md", "docs/tasks/current.md", "docs/validation/wiki-memory.md", "docs/wiki-drafts/BATON-ARCHITECTURE.md", "docs/wiki-drafts/BATON-DECISIONS.md", "docs/wiki-drafts/BATON-GOAL.md", "docs/wiki-drafts/BATON-SDD.md", "docs/wiki/pages/.gitattributes", "docs/wiki/pages/WIKI-023BD50185C0688E.md", "docs/wiki/pages/WIKI-3FB53C0851E7BFA1.md", "docs/wiki/pages/WIKI-8E91442F159C0476.md", "docs/wiki/pages/WIKI-A6D8025A58AE5004.md", "src/baton/knowledge.py", "src/baton/knowledge_use.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/orchestrator.py", "src/baton/wiki.py", "src/baton/wiki_cli.py", "src/baton/wiki_contracts.py", "src/baton/wiki_home.py", "src/baton/wiki_promote.py", "tests/test_adapter_contract.py", "tests/test_wiki_memory.py"]
acs = ["WIKIMEM-001-AC-01", "WIKIMEM-001-AC-02", "WIKIMEM-001-AC-03", "WIKIMEM-001-AC-04", "WIKIMEM-001-AC-05", "WIKIMEM-001-AC-06", "WIKIMEM-001-AC-07", "WIKIMEM-001-AC-08", "WIKIMEM-001-AC-09", "WIKIMEM-001-AC-10", "WIKIMEM-001-AC-11", "WIKIMEM-001-AC-12"]
```

## 사용자 결정

- 2026-12-29: WIKIMEM-001의 구현을 요청하고, 저장해 둔 대화 기록, 코드, 설계, 구현 현황, 목표, SDD 문서를 위키를 만들 때 미리 넣을 수 있는지 물었다.
- 2026-12-29: 결정 카드 "기존 문서를 위키 공유 메모리에 어떻게 넣을까요?"에서 "원본은 검색, 요약만 위키 문서로"를 골랐다. 계약 개정 2의 REQ-05는 이 선택을 옮긴 것이다.
- 2026-12-30 (KST): 결정 카드 "요약 초안 4개를 위키에 올릴까요?"에서 "4개 모두 올리기"를 골랐다. 소유자는 `keulreobeu`다.
- 2026-12-30 (KST): 검증 경량화 병합으로 `docs/sdd.md`가 바뀌어 SDD 요약이 자료에서 빠졌다. 결정 카드 "고친 SDD 절차 요약을 위키에 다시 올릴까요?"에서 "다시 올리기"를 골라 고친 요약을 게시했다.
- 2026-12-30 (KST): VAULT-001 병합으로 `docs/sdd.md`의 GMS 문장이 바뀌어 SDD 요약이 다시 빠졌다. 결정 카드에서 "다시 올리기"를 골라 같은 내용을 현재 원본 근거로 게시했다.
- 2026-12-30 (KST): 결정 카드 "위키 공유 메모리(PR 37)를 언제 main에 병합할까요?"에서 "Codex 검토 뒤 병합"을 골랐다. 지적이 있으면 고치고 Windows 테스트를 다시 통과한 뒤 병합한다.
- 2026-12-30 (KST): 결정 카드 "Codex 지적대로 고친 목표 요약과 SDD 요약을 위키에 올릴까요?"에서 "둘 다 올리기"를 골라 게시했다.
- 2026-12-30 (KST): PR 40 병합으로 `docs/specs/POLICY-001.md`가 바뀌어 목표와 주요 결정 요약이 빠졌다. 결정 카드에서 "둘 다 올리기"를 골라 고친 주요 결정과 같은 내용의 목표를 게시했다.
- 2026-12-31 (KST): POLICY-001 개정 4와 `docs/sdd.md` 변경으로 요약 3개가 빠졌다. 결정 카드 "고친 위키 요약 3개(목표, 주요 결정, SDD 절차)를 올릴까요?"에서 "3개 모두 올리기"를 골라 게시했다. 채팅에서 정한 결정 2건도 주요 결정에 들어갔다.

## Route

Route A. 승인된 계약, 계획(PLAN-SWAP-001), ADR-SWAP-001이 설계를 덮으므로 착수 전 설계 검토를 다시 하지 않는다. 착수 base는 PR 35의 `6704229`다.
AI 자동 선택(SELECT-001)과 `orchestrator.py`, `managed.py`, `managed_cli.py`가 겹쳐 병합은 하나씩 한다. 새 내용은 새 파일 두 개에 두고 `_run`에는 호출만 넣었다.

## 결정

- 관련 있는 위키 문서는 최대 5개이고, 가장 잘 맞는 문서의 절반보다 점수가 낮으면 넣지 않는다. 긴 목표 문장은 거의 모든 문서와 단어 하나쯤 겹치기 때문이다.
- 검색 순서는 드문 단어를 더 쳐 주고 글 길이와 제목을 고려한다. 문서 출처를 더하자 흔한 단어만 겹친 긴 글이 앞에 나왔기 때문이다. 단어와 두 글자 조각을 쓰는 것은 그대로다.
- 지식을 읽지 못해도 Task는 계속하고 이유를 남긴다. 메모를 정리하는 Task만 자료가 없으면 멈춘다.
- 정리 Task는 등록한 revision의 글을 이력에서 읽는다. 그 뒤 바뀐 메모는 보관하지 않는다.
- 초안의 "충돌"이 "없음"이 아니면 게시할 수 없다. 사람이 하나를 고르고 초안을 고친 뒤 다시 확인한다. "열린 질문"은 문서의 "원인과 미확인 사항"에 남긴다.
- 게시 승인은 승인함과 같은 방식이다. 초안을 보여 주며 token을 주고, 그 뒤 초안, 근거, 위키가 바뀌었으면 거부한다. 이미 있는 문서는 그 소유자만 바꾼다.
- 위키 문서와 위키 초안은 위키의 근거가 될 수 없다.
- 새 위키 문서는 줄 끝을 LF로 맞춘 근거 해시를 남기고, 위키 문서 폴더에는 줄 끝을 바꾸지 않게 하는 `.gitattributes`를 둔다. Windows의 Git이 줄 끝을 바꿔도 다른 PC에서 만료되지 않게 하기 위해서다. 예전 해시도 그대로 인정한다.
- 정리 Task를 직접 적어 등록해도 그 주제의 지금 메모 전체와 같아야 한다. 승격할 때 다른 초안을 지정할 수 없다.
- 게시한 승인으로 남은 메모 보관까지 끝낼 수 있다. 다만 그 뒤 위키 문서가 바뀌었으면 다시 확인받는다.
- 위키 문서의 소유자를 바꾸려면 지금 소유자의 승인이 있어야 한다. 위키의 기존 `wiki event` 명령에도 적용한다.
- 작업 자료는 시작할 때 고정하고, 같은 실행의 다음 차례에도 그대로 쓴다. 검토 지적이나 인계 내용이 길어 32,000바이트를 넘으면 지식을 뺀다.
- 여러 출처의 검색 결과는 함께 점수를 매긴다. 드문 단어의 기준이 출처마다 달랐기 때문이다.
- `docs` 출처의 갱신 시각은 `null`이다. 파일 시각은 내려받은 때를 뜻하고, Git 이력은 문서마다 조회해야 해서 느리다.
- GMS 유료 실행은 VAULT-001로 없어졌다. 요약 초안에도 GMS를 적지 않는다.

## 남은 일

- (끝남, 2026-12-31 KST) 사용자 PC의 연습용 복제본에서 main `e60c4d5`로 `baton wiki catalog`를 실행했다. 종료 코드 0, 요약 4개 모두 작업에 넣을 수 있는 상태다
- 실제 AI 작업(NIGHT-WIKI-1, 2026-12-31 KST, `75a8d16`)을 맡은 스레드의 보고: 위키 문서 2건(SDD 개정 5, 주요 결정 개정 3, 합쳐 5,221바이트)이 작성 AI(Claude Opus)에 전달됐고 빠진 문서는 없었다. 테스트는 통과했으나 Codex 지적 1건이 남아 작업은 완료되지 않았다. 앞선 지적 6건 중 4건은 안내문의 틀리거나 빠진 내용이었다. 요약만으로는 세부 조건이 부족할 수 있으나 한 건뿐이라 추정이다. 지식을 넣은 작업이 끝까지 통과하는지는 아직 확인하지 못했다

## 검증

[검증 기록](../validation/wiki-memory.md)
