# BATON 대화 나누기 (Orca 플러그인)

AI가 대화를 나누자고 추천하면 PC 알림을 띄우고, 오른쪽 패널에서 넘길 내용을 고친 뒤 버튼으로 시작하게 한다. 추천은 `baton-split` 스킬을 쓰는 AI가 올린다. 설치와 사용법은 [BATON README](../../README.md)에 있다.

## 동작

1. AI가 작업 폴더의 `.local_runtime/split/offer.json`에 추천을 쓰고 답을 멈춘다.
2. Orca가 그 AI의 상태가 바뀌었다고 알리면 플러그인이 파일을 읽고 지운 뒤 알림을 띄운다. 파일을 계속 지켜보지 않는다.
3. 사람이 버튼을 누를 때만 무언가 시작한다.

| 버튼 | 하는 일 |
| --- | --- |
| 새 대화로 인계 | 고른 AI를 새 탭에서 열고 고친 글을 첫 메시지로 보낸다 |
| 포크 | `claude --resume ... --fork-session`이나 `codex fork ...`를 새 탭에서 돌린다. 고친 글은 파일로 넘긴다 |
| 여기서 계속 | 원래 대화에 계속하라고 적는다 |

넘긴 글은 `.local_runtime/split/next-<id>.md`에도 남는다. 새 AI가 로그인이나 폴더 확인 화면에서 멈춰 글을 받지 못하면 이 파일을 쓴다.

## 제한

- Orca 1.4.260 이상과 Orca의 에이전트 상태 훅이 필요하다(`orca agent hooks status`). 꺼져 있으면 알림이 오지 않는다.
- 이 PC의 작업 폴더에서만 된다. WSL과 SSH는 건너뛴다.
- Antigravity 대화는 버튼으로 포크할 수 없다. 대화창에 `/fork`를 입력한다.
- 포크한 대화와 새 대화는 같은 작업 폴더를 쓴다.
- 포크는 그 AI의 기본 권한 설정으로 열린다.

## 시험

`orca plugin test .`는 패널과 워커를, 저장소의 `tests/test_split_skill.py`는 Orca 없이 워커만 시험한다. 둘 다 AI를 부르지 않는다.
