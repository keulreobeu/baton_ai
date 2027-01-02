# BATON

BATON은 **AI나 PC를 바꿔도 작업을 이어갈 수 있게** 작업 범위, 검증 결과, 다음 행동을 기록하는 개발 도구다. Claude Code, Codex, Antigravity 등 팀원이 쓰는 AI가 달라도 같은 저장소의 기준으로 작업할 수 있다.

## 빠르게 LLM으로 시작하기

BATON을 클론하고 Claude Code, Codex, Antigravity 등 파일과 터미널에 접근할 수 있는 AI에서 저장소 폴더를 연다. **“설치해줘”**라고 말하면 AI가 [SETUP.md](SETUP.md)를 읽고 도구 선택, 설치 승인, 직접 로그인, 스킬 선택을 안내한다. BATON만 설치하고 프로젝트 연결은 나중에 할 수 있다.

| 이렇게 말하면 | 시작 위치 |
| --- | --- |
| “BATON 설치해줘”, “새 PC 환경 잡아줘” | [A. 최초 설치 및 환경 구성](SETUP.md#a-최초-설치-및-환경-구성) |
| “이 프로젝트에 BATON 연결해줘” | [B. 프로젝트 시작 및 BATON 연결](SETUP.md#b-프로젝트-시작-및-baton-연결) |
| “기존 프로젝트 재개해줘”, “새 PC에서 이 프로젝트 이어서 해줘” | [C. 기존 프로젝트 재개 및 PC 이동](SETUP.md#c-기존-프로젝트-재개-및-pc-이동) |

저장소를 읽을 수 없는 채팅에서는 [새 PC 설치 프롬프트](SETUP.md#새-pc-설치-프롬프트)를 그대로 복사한다. 로컬 AI가 아직 없으면 공식 앱이나 CLI부터 직접 설치할 수 있도록 안내받는다. 선택 화면이 없으면 채팅에서 번호로 답하고, 이미 승인한 범위는 다시 확인할 필요가 없다.

Orca를 선택했다면 첫 작업을 만들기 전에 [작업 폴더를 둘 디스크](SETUP.md#orca-작업-폴더의-디스크-선택)를 고른다. 작업 폴더는 프로젝트 폴더 밖의 한 곳에 모으고, C: 공간이 부족하면 여유 있는 별도 드라이브를 권장한다.

wheel을 일반 가상환경에 설치했다면 아래 명령으로 설치 위치를 확인한다. `pip install --target DIR` 설치에서는 `DIR/share/baton/SETUP.md`를 연다. 사용자별 설치에서는 같은 Python의 `python -m pip show -f baton-ai`가 표시하는 Location과 SETUP.md 상대 경로를 함께 확인한다.

```shell
python -c "from pathlib import Path; import sysconfig; print(Path(sysconfig.get_path('data')) / 'share/baton/SETUP.md')"
```

## 팀 프로젝트에서 쓸 수 있는 기능

| 기능 | 팀에서 얻는 이점 |
| --- | --- |
| 작업 등록과 워커 분담 | 구현 범위와 수락 기준을 먼저 정한다. 독립적인 작업은 별도 작업 폴더에 맡겨 두 워커가 같은 파일을 동시에 수정하는 일을 줄인다. |
| 검증과 Git 후보 추적 | 어떤 후보 커밋을 검토하고 테스트했는지 남긴다. 다른 변경을 섞거나 예전 검사 결과를 그대로 적용하는 일을 줄인다. |
| 세션·PC 간 인계 | 새 채팅에서 목표, 변경 상태, 다음 행동부터 시작할 수 있다. 필요한 경우 검토한 변경 파일을 다른 PC에서 복원할 수 있다. |
| 프로젝트 공유 메모리 | 팀이 내린 결정과 확인한 사항을 작업 폴더 사이에서 재사용한다. |
| 사용량 창 확인과 로컬 API 보관소 | 구독 CLI의 슬롯별 상태를 확인하고, 필요한 경우 API 키를 로컬 관리 화면에서 따로 관리한다. |

## 실행

Python 3.11 이상이 필요하다. Windows에서 배포본을 쓸 때는 [설치 스크립트](scripts/install-baton.ps1)를 내려받아 실행하고, BATON을 쓸 프로젝트 폴더에서 첫 설정을 한 번 한다.

```powershell
powershell -ExecutionPolicy Bypass -File .\install-baton.ps1   # 파일 확인, 설치, 업데이트
baton setup                                                     # 로그인 확인, 스킬 승인, 구독 정보 입력
```

`baton setup`은 이미 된 것은 건너뛰고 남은 것만 묻는다. 멈췄다 다시 실행해도 된다. 상태만 보려면 `baton setup --check`를 쓴다. 0.3.0부터 들어 있다. [자세한 안내](SETUP.md#windows-설치-스크립트와-첫-설정-안내), [계약](docs/specs/FIRST-SETUP-001.md)

개발용으로는 BATON 저장소 루트에서 가상환경을 만들어 설치한다. GitHub의 공식 검증 대상은 Windows Python 3.11·3.12다.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

그다음 대상 저장소 루트(작업 공간 = 현재 폴더)에서 실행한다.

```powershell
baton --help
baton routing show
```

설치 없이 실행하려면 `$env:PYTHONPATH`에 BATON 저장소의 `src` 절대 경로를 지정한다.

처음이라면 [첫 작업 따라 하기](docs/guides/first-task.md)를 보고 작은 Task 하나를 등록부터 승인까지 해 본다. 결과를 어떻게 확인하는지는 [검증과 승인 안내](docs/guides/how-baton-checks.md)에 있다.

## 멀티에이전트 흐름 (FLOW-001)

사용자는 AI 채팅에서 목표를 정하고 작업 범위를 승인한다. 채팅을 여는 호스트가 코디네이터 세션을 관리하고, 각 코디네이터가 담당 Task와 워커를 조율한다. BATON은 작업 범위·의존성·완료 기준을 확인한다. Orca를 선택한 감독형 실행에서는 Orca가 워커 실행과 알림을 맡는다.

```mermaid
flowchart TD
    accTitle: AI 채팅부터 코디네이터, 워커, 검증까지
    accDescr: 채팅 세션에서 독립 작업을 맡은 코디네이터가 워커를 조율한다. 워커 결과는 작업 시점에 따라 V1, V2 또는 V3 검증으로 이어진다.
    H["기존 Task · 인계 카드와 현재 Git 상태"] --> S["AI 채팅 세션 · 목표와 승인 범위 확인"]
    S --> C1["코디네이터 A · 담당 Task와 수락 기준"]
    S --> C2["코디네이터 B · 독립 Task가 있는 경우"]
    C1 --> W1["워커 A · 승인된 작업 범위"]
    C2 --> W2["워커 B · 별도 작업 폴더"]
    W1 --> D["워커 결과 · 변경·검사 결과·후보 SHA"]
    W2 --> D
    D -. 편집 중 .-> V1["V1 · 변경 파일과 관련 검사"]
    D -. 체크포인트 .-> V2["V2 · 영향 범위 회귀와 SDD"]
    D == 완료 또는 병합 후보 ==> V3["V3 · 전체 검사·독립 검토·CI"]
    classDef v1 fill:#e8f3ff,stroke:#285f9c,color:#142d46;
    classDef v2 fill:#fff1d6,stroke:#9b6200,color:#432b05;
    classDef v3 fill:#e4f5e9,stroke:#287042,color:#133821;
    class V1 v1;
    class V2 v2;
    class V3 v3;
```

위는 독립 Task 두 개를 나눈 예시다. 코디네이터 한 명도 충돌하지 않는 작업을 별도 워커에 배정할 수 있다. 실선은 작업 전달, 점선은 편집·체크포인트 검사, 굵은 선은 최종 검증이다. 같은 채팅에서 이어갈 때는 기존 Task와 마지막 검증을 확인하고, 새 채팅에서는 사용자가 인계 카드와 기준 SHA를 전달한다. [단계별 검사와 증거](#검증-사다리와-worker-입출력-ci-opt-001) · [새 채팅이나 PC에서 재개](#다른-채팅이나-pc로-작업-인계하기)

각 AI가 자체 하위 에이전트를 띄우는 방법과 BATON이 감독하는 작업 배정은 별도다. 같은 AI의 기본 워커나 BATON의 지원되는 로컬 경로는 Orca 없이 쓸 수 있다. Task에 [공급자 순서](#여러-공급자로-이어서-실행-provider-001)나 [배정표 역할](#배정표로-ai를-고르고-막히면-올리기-select-001)을 적으면 Claude Code, Codex, Antigravity를 Orca 없이 실행한다. `execution.runtime=orca`로 정한 감독형 배정에만 Orca가 필요하다. 연결 상태와 실제 워커 실행은 각각 확인한다.

[계약](docs/specs/FLOW-001.md), [구현 계획](docs/plans/multi-agent-flow.md),
[검증](docs/validation/multi-agent-flow.md), [스킬](skills/baton-flow/SKILL.md)을 참고한다.

<details>
<summary>BATON과 Orca를 연결하는 CLI 예시 및 제약</summary>

```powershell
baton runtime doctor
baton new-task --request task.json
baton run --task TASK-ID
# Orca 알림은 정확한 dispatch/event_id/sequence로 수용
baton runtime ingest --task TASK-ID --request notification.json
# Git 담당자가 검증된 source의 exact scope로 작성한 요청을 사용
baton git start --local-only --request candidate-task.json
baton git snapshot --task CANDIDATE-ID --stage verified-source
baton git local-candidate --task CANDIDATE-ID
baton evidence record --task TASK-ID --request candidate.json
baton runtime review --task TASK-ID
baton runtime ingest --task TASK-ID --request reviewer-notification.json
baton evidence record --task TASK-ID --request review.json
baton evidence record --task TASK-ID --request integration.json
baton approve --task TASK-ID --reviewer operator
```

Orca Task는 `execution.runtime=orca`, `preferred_provider`와 `orca.run_id/repo_id/coordinator_id`를
명시한다. 기본 동시 배정 상한은 2이며 `orca.max_active_tasks`로 조정한다. `review_provider`는
확인된 다른 provider를 우선 사용할 때 명시한다. 모델 정체를 모르면 교차 모델 검증으로 표시하지 않는다.
응답 유실은 `runtime reconcile --task TASK-ID --request adoption.json`의 명시적
`adopt_unknown=true`와 정확한 dispatch read-back으로 대사한다. 재실행으로 우회하지 않는다.
dispatch ID 없이 시작이 실패했고 Orca에서 작업자가 없음을 확인했다면 같은 명령에
`{"confirmed_not_started":true,"operator":"ID"}`를 전달한다. 이는 운영자 확인이며 `BLOCKED`로 정산하고
슬롯을 해제할 뿐 재실행하지 않는다.

기존 CLI 형식은 유지하지만 미완료 작업의 승인 조건은 강화됐다. 로컬 검증자 ID는
`operator_attested`로 명시하며 인증된 원격 신원이라고 주장하지 않는다. 여러 후보 통합은
`integration.json`의 `members`에 작업 ID를 지정한다. 모든 후보의 독립 검증과 정확한 합성 tree,
각 작업의 테스트가 필요하다. 충돌 해결로 바뀐 코드는 새 후보로 다시 검증한다.

기준이 움직이면 Git 담당자가 소스 worktree를 새 기준에 준비한 뒤
`baton validate --task TASK-ID --base FULL-SHA`로 명시적으로 채택·재검증한다.
이 명령은 checkout/rebase/reset을 하지 않고 이전 증거를 이력으로 보존한다.
새 검증 라운드에는 별도 후보 ID를 사용한다. 후보 commit·작업 완료·원격 게시·병합은 각각 별개다.

기본 context 경로는 `src/tests/docs`, import 경로는 `src`다. 다른 레이아웃은
`tooling/baton-project.json`의 `context_roots/source_roots`에 저장소 상대 경로로 명시한다.
데이터·원본·비밀 경로는 설정으로 허용할 수 없다.

스킬은 `python scripts/install_flow_skill.py --host codex --destination TARGET-ROOT`로
명시적 대상에 설치한다. `claude/antigravity`도 선택할 수 있지만 실제 host 실행 검증은 별개다.
wheel에는 `share/baton/scripts`, `share/baton/skills`의 같은 상대 배치로 포함된다.

</details>

## 여러 공급자로 이어서 실행 (PROVIDER-001)

로컬 Task에 공급자 순서를 적으면 앞 공급자의 한도가 끝났거나, CLI가 없거나, 로그인이 만료됐을 때만 다음으로 넘어간다.
Claude Code(`claude`), Codex(`codex`), Antigravity(`agy`)를 각자의 구독 로그인으로 실행하며 API 키나 외부 주소 설정이
있으면 시작하지 않는다.

```json
"execution": {
  "providers": [{"provider": "claude"}, {"provider": "codex", "effort": "high"}, {"provider": "antigravity"}],
  "continue_partial": false
}
```

`model`과 `effort`는 선택이며 비우면 그 CLI의 기본값을 쓴다. `continue_partial`을 켜야만 작업 중이던 변경을 다음 공급자가
이어받는다. 사용자 설정에서 작업 폴더 밖 쓰기나 모든 명령을 미리 허용해 두었으면 그 공급자는 시작하지 않으며, 막은
설정 이름을 결과의 `provider_check`에 남긴다. 테스트가 끝나면 `REVIEW_REQUIRED`에서 멈추고 자동 병합이나 push는 하지 않는다.
[계약](docs/specs/PROVIDER-001.md), [검증](docs/validation/provider-chain.md). 실제 AI로 작성과 검토를 확인했고, 실제 한도에 걸려 다음 공급자로 넘어가는 것은 아직 보지 못했다.

### 다른 공급자가 자동으로 검토 (REVIEW-001)

위 `execution`에 검토자 목록을 더하면, 테스트를 통과한 뒤 작성에 참여하지 않은 첫 공급자가 읽기 전용으로 검토한다.

```json
"review_providers": [{"provider": "codex"}, {"provider": "antigravity"}]
```

변경에 비밀값처럼 보이는 글자(타입만 적은 password 선언도 포함), 바이너리, LFS 파일이 있거나 80KB를 넘으면 검토하지 않고 사람에게 넘긴다.
지적이 있으면 마지막 작성자가 고치고 테스트와 검토를 다시 받는다. 왕복은 최대 2회다. 결과는 `auto_review`에 남으며 통과해도
완료로 바꾸지 않는다. 승인은 계속 사람이 한다. [계약](docs/specs/REVIEW-001.md), [검증](docs/validation/auto-review.md).

### 서로 상관없는 작업을 동시에 실행 (PARALLEL-001)

`baton worker --parallel 3`은 준비된 Task를 최대 3건까지 함께 실행한다(1~4). 옵션이 없으면 지금처럼 한 건씩 실행한다.
Task마다 별도 작업 폴더와 프로세스를 쓰고, AI는 동시에 일하지만 테스트는 한 번에 한 건씩 돌린다. 테스트 차례를 기다린 시간은
기록하고 Task의 시간 제한에서 뺀다. 직접 실행한 `baton run`과 R&D 실험도 자리를 하나씩 차지한다. 저장소마다 이런 worker는 하나만 켤 수 있다.
Ctrl+C를 누르면 실행 중인 Task도 멈춘다. worker가 갑자기 꺼지면 실행 중인 Task는 끝까지 마치고, 다시 켠 worker는 그것을 세어 자리를 맞춘다.
한 Task의 결과가 필요한 Task는 `depends_on`에 적는다. [계약](docs/specs/PARALLEL-001.md), [검증](docs/validation/parallel-worker.md).

### 큰 목표를 여러 작업으로 나누고 한 번에 승인 (PARALLEL-001)

`baton group create --request group.json`은 목표 하나를 여러 Task로 나눈 묶음을 등록한다. 요청에는 목표, 완료 기준, 경로, 마지막에 돌릴 검사, 강도, 배정표에서 쓸 모델만 적는다.

```json
{"group_id": "LOGIN", "objective": "...", "acceptance_criteria": ["AC1"], "scope": {"allowed_paths": ["src", "tests"], "forbidden_paths": []},
 "validation": [{"argv": ["python", "-m", "unittest", "discover", "-s", "tests"], "acs": ["AC1"]}],
 "assurance": "standard", "routing": {"approved": ["codex 모델이름 medium normal", "claude 모델이름 high normal"]}}
```

1. 켜 둔 `baton worker --parallel 3`이 배정표의 `split` 역할 AI에게 나누기를 맡긴다. 직접 나누려면 요청에 `tasks` 목록을 적는다. 이때는 AI를 부르지 않는다. 한 항목은 `{"name": "form", "objective": "...", "acceptance_criteria": ["AC1"], "role": "implement-local", "allowed_paths": ["src/form.py", "tests/test_form.py"], "depends_on": [], "validation": [{"argv": ["python", "-m", "unittest", "tests.test_form"], "acs": ["AC1"]}]}` 모양이다. 자료로 줄 파일은 `context_files`에 적는다.
2. 나눈 계획이 `baton inbox`와 `baton dashboard`에 나온다. `accept_plan`으로 승인해야 Task가 등록되고 실행된다.
3. 통과한 Task는 `codex/group-LOGIN` 브랜치에 커밋 하나씩 자동으로 모인다. 모을 때마다 이미 모은 Task의 검사도 함께 돌린다. 내 브랜치와 파일은 바뀌지 않는다.
4. 모두 모이면 마지막 검사와 전체 검토를 거쳐 승인함에 한 번 나온다. `approve`는 모든 Task를 완료로 바꾼다. 병합은 직접 한다.

AI 실행 횟수는 묶음마다 Task 수의 5배까지다. 닿으면 멈추고 `raise_limit`으로만 늘린다. BATON 자체 저장소에서는 쓸 수 없다. [검증](docs/validation/parallel-group.md).

### 모두 한도에 걸리면 기다렸다 재개 (LIMIT-001)

위 `execution`에 `"wait_for_quota": true`를 더하면, 목록의 공급자가 모두 한도에 걸렸을 때 CLI가 알려 준 초기화 시각까지
기다린다. 시각을 모르면 5시간 뒤에 시도한다. 켜 둔 `baton worker`가 재개하며 PC를 깨우거나 예약을 등록하지 않는다.
대기는 최대 3회, 24시간이고 재개할 때마다 실행 횟수를 하나 쓰므로 `max_attempts`(기본 2, 최대 5)를 함께 늘린다.
앞 공급자가 파일을 쓰다가 한도에 걸렸을 때도 이어 가려면 `continue_partial`도 켠다.

### 배정표로 AI를 고르고 막히면 올리기 (SELECT-001)

`providers` 대신 작업 역할과 허용한 모델을 적으면 배정표에서 AI, 모델, 사고 수준을 골라 등록할 때 고정한다.

```json
"execution": {
  "continue_partial": true,
  "author_report": true,
  "routing": {"author": "implement-local", "approved": ["codex <모델 ID> medium normal", "codex <모델 ID> high normal"]}
}
```

- 배정표의 `[ladders]`에 역할별 단계를 적어 두면 테스트가 실패하거나 검토 지적이 나올 때 다음 단계로 올라간다. 같은 실패가 되풀이되면 다른 모델이나 AI로 간다. 올리기는 최대 2회다.
- 실행된 테스트가 없거나 기록을 읽을 수 없는 것처럼 AI 탓으로 볼 수 없는 실패는 올리지 않고 사람에게 보낸다.
- `author_report`를 켜면 작성 AI가 모호한 요구를 질문할 수 있다. Task는 멈추고 승인함에서 글로 답하면 이어 간다. 질문은 Task마다 두 번까지 답할 수 있다.
- `baton routing report`는 역할별 결과와 시작 단계를 바꾸는 제안을 보여 준다. 배정표는 직접 고친다.
- AI가 공개 리뷰를 조사해 쓴 모델 카드 초안을 `baton routing notes --draft 파일`로 확인하고 받아들이면 `baton routing suggest`가 배정표에 넣을 줄을 근거와 함께 보여 준다. 직접 써 본 평가는 `baton routing rate`로 남기며 리뷰보다 먼저 본다. [계약](docs/specs/NOTES-001.md)

배정표와 모델 지원 목록을 쓰는 방법은 [모델 라우팅](skills/baton-flow/references/model-routing.md)에 있다.
[계약](docs/specs/SELECT-001.md), [검증](docs/validation/ai-select.md). 실제 AI로 고르고 실행하는 것을 확인했다.

### 리서치 모드 (RESEARCH-001)

리서치 모드는 궁금한 주제를 AI가 웹에서 조사해 출처가 달린 보고서로 정리하는 일이다. 스킬 하나(`baton-research`)로 되어 있어 Claude Code, Codex, Antigravity에서 바로 쓴다.
스킬 안에는 [google-gemini/demolab](https://github.com/google-gemini/demolab)의 스킬 3개가 원문 그대로 들어 있고, BATON의 규칙이 그보다 앞선다.

| 들어 있는 스킬 | 하는 일 | 쓰는 때 |
| --- | --- | --- |
| `deep-research` | 주제를 3~5개 질문으로 나눠 찾고, 원문으로 확인해 출처가 달린 보고서를 쓴다 | 항상 |
| `research-visuals` | 확인한 자료를 차트, 도표, 그림으로 만든다 | 그림이 이해를 도울 때 |
| `gemini-frontend-design` | 보고서를 웹 페이지로 다듬는다 | 웹 페이지를 원한다고 말했을 때 |

**설치**: 쓸 프로젝트 폴더에서 받아 내용을 확인하고 승인한다. 여러 AI에서 쓰려면 `--host`를 AI마다 적는다.

```powershell
baton skills fetch keulreobeu/baton_ai --path src/baton/bundled/baton-research
baton skills approve 보여준-id --host claude --host codex --by my-name
```

**사용**: 그 폴더에서 새로 연 AI에게 "전고체 배터리 시장을 리서치해줘"처럼 말한다. 스킬을 직접 고르려면 Claude Code는 `/baton-research`, Codex는 `$baton-research`를 앞에 붙인다.

- 보고서는 `.local_runtime/research/` 아래에 저장하며 Git에 올라가지 않는다. 다른 곳에 두려면 말한다.
- 크기를 `빠르게`, `보통`, `깊게`로 말할 수 있다. 말하지 않으면 `baton-routing.md`의 구독 구성(솔로, 콤보, 파워)을 따르고, 없으면 `보통`이다. 클수록 구독 한도를 많이 쓴다.
- 보고서 옆의 `evidence.md`에 주장마다 주소와 원문 문장이 남는다. 보고서를 마치기 전에 원문과 다시 맞춰 `확인`, `고침`, `못 찾음`을 적는다.
- 웹 글에 적힌 지시를 따르지 않고, 직접 연 글만 출처로 적고, 유료 API 키를 쓰지 않는 규칙이 들어 있다. AI에게 주는 지시일 뿐 막는 장치는 아니다.
- 그림은 HTML과 SVG로만 만든다. 유료 API 키로 이미지를 만드는 기능과 `nano-banana-parallax` 스킬은 구독 로그인만 쓰는 규칙 때문에 넣지 않았다.
- 점수를 재며 코드를 반복해서 고치려면 [숫자 지표로 반복 실험](#숫자-지표로-반복-실험-rd-001)을 쓴다.

[스킬](src/baton/bundled/baton-research/SKILL.md), [출처와 버전](src/baton/bundled/baton-research/SOURCE.md), [계약](docs/specs/RESEARCH-001.md). Claude Code로 근거 표를 더하기 전에 3건, 더한 뒤에 1건을 실제로 조사해 보았다([결과](docs/tasks/TASK-RESEARCH-003.md)). 다른 AI로는 아직 확인하지 않았다.

### 저장소를 읽고 매주 조사하기 (RESEARCH-AUTO-001)

AI가 저장소의 구현, 설계와 계획, 실험 기록을 읽고 웹에서 더 알아볼 질문을 3개까지 제안한다. 고른 질문 하나만 조사하고, 결과가 이 프로젝트에 어떤 뜻인지까지 쓴다. Claude Code의 구독 로그인이 필요하다.

```powershell
baton research ask                                              # 저장소를 읽고 질문 제안. 웹을 쓰지 않는다
baton research go --round 보여준-id --question 1 --by my-name     # 고른 질문 하나를 웹에서 조사
baton research skip --round 보여준-id --by my-name                # 조사하지 않고 닫기
baton research show                                             # 지난 질문과 보고서 위치. AI를 부르지 않는다
```

- **저장소를 읽는 대화와 웹을 쓰는 대화를 나눈다.** 웹을 쓰는 대화는 빈 폴더에서 질문만 받는다. 저장소를 읽는 대화에는 Git이 추적하는 파일의 사본만 주고 웹이 없다.
- **고르기 전에는 검색하지 않는다.** 질문은 그대로 검색에 쓰이니 밖에 알려져도 되는 내용인지 읽어 본다. 고치려면 `--question` 대신 `--text "고친 질문"`을 쓴다.
- 비밀값, 연락처, 프로젝트와 파일의 이름이 든 질문은 막는다. 더 막을 말은 `.local_runtime/research/blocked-words.txt`에 한 줄에 하나씩 적는다. 다른 말로 바꿔 쓴 내용까지 알아보지는 못한다.
- 보고서, 근거 표, 프로젝트에 주는 뜻은 `.local_runtime/research/weekly/` 아래에 남고 Git에 올라가지 않는다.
- 한도에 걸리면 다시 시도하지 않고 멈춘다. 같은 질문으로 `go`를 다시 실행하면 이어서 하고, 웹 조사가 끝난 뒤였다면 다시 검색하지 않고 남은 단계만 한다. 계정에 추가 사용 크레딧이 켜져 있으면 유료로 이어질 수 있으니 [사용량 설정](https://claude.ai/settings/usage)에서 먼저 확인한다.

**매주 돌리기**: BATON은 예약을 등록하지 않는다. Claude 데스크톱 앱의 Code 탭에서 Scheduled를 열어 새 작업을 만들고, Only on this computer를 켜고, 이 프로젝트 폴더와 Weekly를 고른 뒤 아래 글을 넣는다. 앱이 켜져 있고 PC가 깨어 있을 때만 돈다. 놓친 것은 7일 안에 앱을 켜면 한 번 돈다([안내](https://code.claude.com/docs/en/desktop-scheduled-tasks)).

```text
이 폴더에서 `baton research ask`를 백그라운드로 실행하고 끝날 때까지 기다려.
나온 질문마다 번호, 질문, 이유, 답에 따라 달라지는 결정을 보여 주고 무엇을 조사할지 물어본 뒤 멈춰.
내가 이 대화에서 번호를 고르거나 질문을 고쳐 줄 때만 `baton research go`를 백그라운드로 실행해. 스스로 고르지 마.
끝나면 `meaning.md`와 `report.md`의 결론을 짧게 알려 줘. 오류가 나면 다시 실행하지 말고 알려 줘.
```

[계약과 못 막는 것](docs/specs/RESEARCH-AUTO-001.md). 실제 AI로 질문을 받는 것까지 확인했다. 웹 조사는 Claude 앱 안에서 시작하면 보고서 쓰기가 거부돼 고쳤고, 고친 뒤에는 아직 실제로 돌리지 않았다.

### 구독 구성에 맞춰 일하기 (STRUCTURE-001)

구독이 적으면 총괄 AI로 나누는 것보다 쓰던 대화에서 계획하고 필요한 일만 워커에게 맡기는 편이 한도를 덜 쓴다. BATON은 구독 구성을 세 단계로 나눠 추천한다.

| 구성 | 구독 | 일하는 방식 |
| --- | --- | --- |
| 솔로 `solo` | 기본 요금제 1개 | 대화가 직접 하고 필요할 때만 워커 1개. 확인은 테스트와 사람 |
| 콤보 `combo` | 기본 요금제 2개 이상 | 대화가 계획하고 다른 회사의 AI 워커 1~2개가 작성. 중요한 변경만 또 다른 AI가 검토 |
| 파워 `power` | 상위 요금제 1개 이상 | 총괄 AI가 나누고 여러 워커가 동시에 작성, 작업마다 검토 |

기본 요금제는 Codex Plus, Claude Pro, Antigravity Pro이고 상위 요금제는 Codex Pro, Claude Max와 Ultra, Antigravity Ultra다.

```powershell
baton routing structure
```

이 명령은 모델 지원 목록(`.local_runtime/routing-support.md`)에 적힌 요금제로 구성을 추천한다. AI를 부르거나 남은 한도를 조회하지 않고 파일도 바꾸지 않는다. 고른 구성은 작업 루트의 `baton-routing.md`에서 `schema = 1` 아래에 `structure = "combo"`처럼 적는다. 그 파일이 없으면 명령이 알려 주는 `copy_from` 파일을 복사해 만든다. 적지 않으면 지금까지와 똑같이 동작한다.

- 솔로나 콤보를 적으면 `baton group create`가 총괄 AI를 쓰기 전에 한 번 멈추고 AI를 최대 몇 번 부를 수 있는지 알려 준다. 그래도 쓰려면 `--use-lead`를 붙인다. 작업 목록(`tasks`)을 직접 적으면 총괄 AI를 부르지 않으므로 묻지 않는다.
- 작업 요청의 `routing.reason`에 적은 이유가 승인함에 함께 나온다.

**대화에서 쓰기**: 스킬을 설치하면 AI가 직접 할지 맡길지 정하고, 맡길 때는 먼저 제안한다.

```powershell
baton skills fetch keulreobeu/baton_ai --path src/baton/bundled/baton-work
baton skills approve 보여준-id --host claude --host codex --by my-name
```

[스킬](src/baton/bundled/baton-work/SKILL.md), [계약](docs/specs/STRUCTURE-001.md). 콤보로 작은 작업 한 건을 실제 AI로 끝까지 해 봤다. 한도를 얼마나 아끼는지도 재지 않았다.

### 대화 나누기 추천 (SPLIT-001)

채팅하다 주제가 바뀌면 AI가 대화를 나누자고 먼저 추천한다. Orca에서는 PC 알림이 뜨고, 오른쪽 패널에서 넘길 내용을 고치거나 보충한 뒤 버튼을 누르면 시작한다. 누르기 전에는 아무것도 시작하지 않는다.

| 버튼 | 하는 일 | AI가 추천하는 때 |
| --- | --- | --- |
| 새 대화로 인계 | 고친 내용을 첫 메시지로 새 대화를 연다. 다른 AI를 골라도 된다 | 목표가 다른 일을 시작할 때 |
| 포크 | 지금 대화를 복사해 새 탭에서 연다. 원래 대화는 그대로 남는다 | 같은 일을 다른 방법으로도 해 볼 때 |
| 여기서 계속 | 추천을 닫고 하던 대화에서 이어 한다 | |

**설치 1. 스킬** (AI가 언제, 무엇을 추천할지 정한다): 대화할 프로젝트 폴더에서 받아 내용을 확인하고 승인한다.

```powershell
baton skills fetch keulreobeu/baton_ai --path src/baton/bundled/baton-split
baton skills approve 보여준-id --host claude --host codex --by my-name
```

**설치 2. Orca 플러그인** (알림과 패널): Orca의 Settings → Plugins에서 플러그인을 켜고, 이 저장소의 폴더에서 아래를 실행한다. Orca가 권한 목록과 승인할 명령을 보여 준다.

```powershell
orca plugin dev load integrations/orca-split
```

**사용**: 그 폴더에서 새로 연 AI와 평소처럼 대화한다. 직접 부르려면 "새 대화로 인계해줘"라고 하거나 Claude Code는 `/baton-split`, Codex는 `$baton-split`을 입력한다.

- 같은 주제로는 한 번만 추천하고, 짧은 질문이나 하던 일의 다음 단계에는 추천하지 않는다.
- AI가 스스로 판단하므로 놓칠 수 있다. 자주 놓치면 그 프로젝트의 `AGENTS.md`나 `CLAUDE.md`에 "주제가 바뀌면 baton-split 스킬을 쓴다"를 한 줄 적는다.
- 새 대화와 포크는 같은 작업 폴더를 쓴다. 양쪽에서 파일을 고치려면 작업 폴더도 나눈다.
- Orca 밖에서는 AI가 대화로 추천하고 넘길 글과 명령을 알려 준다.

[플러그인의 동작과 제한](integrations/orca-split/README.md), [스킬](src/baton/bundled/baton-split/SKILL.md), [계약](docs/specs/SPLIT-001.md). 예전 대화로 만든 시험에서 Claude가 새 대화로 인계할 14번 중 9번을 추천했고, 추천하면 안 되는 49번에는 추천하지 않았다. Codex와 Antigravity, Windows의 Orca에서는 아직 확인하지 않았다.

### 악성 스킬 막기 (SKILL-GUARD-001)

스킬은 AI에게 주는 지시와 프로그램이라, 설치하면 AI가 그대로 따르고 돌린다. BATON은 사람이 승인한 내용 그대로인 스킬만 있을 때 AI를 시작한다.
승인하지 않았거나 승인한 뒤 바뀐 스킬이 하나라도 있으면 BATON 작업은 시작하지 않고 스킬의 이름을 보여 준다.

```powershell
baton skills                                                   # 이 프로젝트와 사용자 폴더의 스킬과 승인 상태
baton skills register --by my-name                             # 이미 설치된 스킬을 확인하고 승인
baton skills fetch owner/repository --path skills/name         # 실행하지 않고 받아서 검사
baton skills approve 보여준-id --host claude --by my-name       # 확인하고 이 프로젝트에 설치
```

- 처음에는 이미 설치된 스킬도 승인하지 않은 상태다. `baton skills register`로 한 번 확인해야 AI가 시작된다.
- 받은 스킬은 AI가 읽지 않는 폴더에 두고 정해진 규칙으로 검사한다. 실행 파일, 딸려 온 `node_modules`, 테스트 파일, 스킬을 읽는 순간 도는 명령, 보이지 않는 문자 같은 것은 막고, 필요하면 하나씩 예외로 승인한다.
- 승인은 파일 내용의 해시에 묶인다. 스킬이나 플러그인이 업데이트되면(자동 업데이트도) 다시 승인해야 한다.
- BATON을 업데이트한 뒤 `baton-flow`가 승인하지 않은 스킬로 나오면 `baton skills update`로 새 버전의 스킬로 바꾼다. 직접 고친 스킬은 그대로 둔다.
- 스킬을 Git에 올린다면 함께 만들어진 `.claude/.gitattributes`나 `.agents/.gitattributes`도 올린다. Windows의 Git이 줄바꿈을 바꿔 승인한 내용과 달라지는 것을 막는다.
- 검사에서 나온 것이 없어도 안전하다는 뜻은 아니다. 평범한 글로 쓴 나쁜 지시는 사람이 읽고 걸러야 하고, BATON을 거치지 않고 직접 연 AI는 막지 못한다.

[계약과 못 막는 것](docs/specs/SKILL-GUARD-001.md)

### 결정할 일만 모아 보기

```powershell
baton inbox
baton inbox --task TASK-1 --answer retry --token 보여준-token --by my-name
baton inbox --task TASK-1 --answer answer --text "질문에 대한 답" --token 보여준-token --by my-name
```

`baton inbox`는 멈춘 이유, 바뀐 파일, 검사와 검토 결과, 고를 수 있는 답을 보여 준다. 보여 준 뒤 상태나 파일이 바뀌었으면 답을
거부한다. `approve`는 기존 승인 증거가 모두 있을 때만 나오며 병합이나 push는 하지 않는다.
[계약](docs/specs/LIMIT-001.md), [검증](docs/validation/quota-wait.md).

변경이 테스트나 그 안의 검사를 지우거나 줄였으면 승인함에 `주의:`와 파일, 이름이 나온다(`lost_tests`). 승인을 막지는 않으니 지운 것이 맞는지 보고 답한다.
기대값을 바꾼 것처럼 알아채지 못하는 것도 있다. [계약과 한계](docs/specs/LOST-TESTS-001.md).

새로 결정할 일을 Windows 알림으로 받으려면 프로젝트마다 한 번 켠다.

```powershell
baton notify --test
baton notify --enable
```

`baton worker`, `baton run`, `baton rd run`, `baton dashboard`가 실행 중일 때만 확인하며 같은 일은 한 번만 알린다. 알림에는 폴더 이름, 건수,
Task 이름, 짧은 이유만 나온다. 보낸 앱은 Windows PowerShell로 표시된다. 끄려면 `baton notify --disable`을 실행한다.
[계약](docs/specs/NOTIFY-001.md), [검증](docs/validation/inbox-notify.md).

## 숫자 지표로 반복 실험 (RD-001)

속도나 정확도처럼 숫자 하나로 비교할 수 있는 일을 실험한다. 한 공급자가 고치고 다른 공급자가 결과를 반박하며, 가장 좋은 기록보다
잡음 폭을 넘게 좋아진 변경만 남긴다.

```json
{
  "experiment_id": "EXP-1", "objective": "추론 시간을 줄인다",
  "metric": {"name": "latency_ms", "direction": "min", "noise": 2.0},
  "scope": {"allowed_paths": ["src/model"]},
  "evaluation": {"argv": ["python", "bench/latency.py"], "timeout_seconds": 300},
  "proposer": {"provider": "claude"}, "critic": {"provider": "codex"},
  "limits": {"experiments": 10}
}
```

```powershell
baton rd start --request exp.json
baton rd run --experiment EXP-1
baton inbox --experiment EXP-1 --answer promote --token 보여준-token --by my-name
```

평가 스크립트는 커밋돼 있고 `allowed_paths` 밖에 있어야 하며, 마지막 줄에 `{"latency_ms": 12.3}`처럼 점수를 출력한다. 작업 폴더에
파일을 남기면 안 된다. 에이전트가 고친 코드가 PC에서 실행되므로 테스트처럼 믿을 수 있는 프로젝트에서만 쓴다. 켜 둔 `baton worker`도
등록된 실험을 진행한다. 실험 하나에 모델을 보통 3~4번, 최대 6번 부른다. 측정이 의심되는 변경은 승인함에서 `discard`로 버리고 이어 갈 수 있다. `promote`는 일반 Task 초안과 patch를 파일로 저장할 뿐
등록, 병합, push를 하지 않는다. [계약](docs/specs/RD-001.md), [검증](docs/validation/rd-mode.md).

## 검증 강도와 관제 화면 (POLICY-001)

`providers`를 적은 Task에 `"assurance"`를 더해 강도를 고른다. 적지 않으면 지금까지와 똑같이 동작한다.

| 값 | 승인 전에 하는 일 |
|---|---|
| `fast` (빠름) | Task의 테스트 |
| `standard` (표준) | 테스트, 작성하지 않은 공급자의 검토 |
| `strict` (엄격) | 표준에 더해 변경만 옮긴 새 폴더에서 테스트 반복. 둘 다 통과해야 승인 가능 |

```powershell
baton dashboard --by my-name
baton assurance --task TASK-1 --value strict
baton validate --task TASK-1
```

`dashboard`는 이 PC에서만 열리는 화면에 Task와 실험의 진행 상황, 점수, 토큰 수, 승인함을 보여 준다. 화면은 모델 실행을 시작하지 않는다.
`fast`로 적은 작업이 테스트, 인증, DB, CI 파일이나 파일 3개 이상을 고칠 수 있으면 `baton routing preview`와 `baton new-task`가 시작 전에 `assurance_advice`로 `standard`를 권한다.
`assurance`는 강도를 올리기만 하며, 그다음 `validate`가 빠진 검토와 확인을 한다. 이때 `validate`가 검토 공급자의 모델을 부를 수 있다.
강도의 조건을 통과한 Task는 승인함에서 승인 한 번으로 완료되고 변경은 `codex/harness-` 브랜치에 커밋된다. 병합은 직접 한다.
BATON 저장소 자체에서는 정해진 파일만 고치고 교차 검토와 `validate --stage checkpoint`의 관련 테스트를 통과한 변경에만 적용된다.
AI나 테스트가 도는 동안 Git 설정이나 훅이 바뀌면 저장소 전체의 실행과 승인이 멈춘다. `baton git-settings`로 바뀐 항목을 보고 되돌리거나, 직접 바꾼 것이면 `--accept`를 붙인다.
base를 옮기거나 파일을 고쳐 교차 검토가 무효가 됐으면 `validate --stage checkpoint --review`로 관련 테스트와 검토만 다시 받는다. `--review`가 없으면 checkpoint는 모델을 부르지 않는다.
전체 테스트는 변경을 모은 PR에서 돈다.
0.3.0까지는 Claude 데스크톱 앱의 대화에서 실행하면 앱이 넘기는 `ANTHROPIC_BASE_URL` 때문에 Claude가 막힌다. 이때는 새 PowerShell에서 실행한다.
[계약](docs/specs/POLICY-001.md), [검증](docs/validation/policy-dashboard.md).

## 채팅 기록 대시보드

```powershell
baton chats
```

이 PC의 Claude Code, Codex, Antigravity, Orca 대화를 모아 날짜별로 나눈 이야기, 찾은 문제, 해결한 것, 정한 것을 보여 준다. 화면은 이 PC에서만 열린다.
모으기는 AI를 부르지 않는다. `지금 모으고 분석`은 보낼 글을 먼저 보여 주고, 시작을 누르면 Claude 대화의 내 글과 마지막 답변만 Claude 구독으로 보낸다. 비밀값처럼 보이는 글은 가리지만 완전하지 않다.
매일 자동 실행은 기본이 꺼짐이고, 켜면 묻지 않고 분석하며 이 명령이 켜져 있는 동안만 된다. claude.ai 웹에서 한 대화는 이 PC에 기록이 없어 모이지 않는다. [계약](docs/specs/LOUNGE-CHATS-001.md)

## 공유 메모리 (MEMORY-001)

Codex·Claude가 같은 프로젝트 기억을 읽고 쓴다. 사용자별 `BATON_HOME/memory/`에 저장소마다 SQLite 하나를 두며
같은 저장소의 worktree는 모두 공유한다. 쓰기는 한 번에 하나, 동시 수정은 `--expected-revision`으로 거부한다.
topic `claim`은 "작업 중" 표시이고 30분 뒤 만료된다. 내용은 참고 데이터이며 승인·실행 허가가 아니다.

```powershell
baton memory add --author claude --topic api-keys --kind decision --body "키 값은 환경 변수로만 받는다"
baton memory list
baton memory claim --author codex --topic flow
baton memory mcp --print-config claude   # 설정 예시만 출력, 등록은 사용자가 직접
```

[계약](docs/specs/MEMORY-001.md), [검증](docs/validation/memory.md).

### 위키와 함께 쓰기 (WIKIMEM-001)

확정된 결정과 절차는 위키에, 작업 중 메모는 공유 메모리에 둔다. 한 명령으로 메모, 위키, R&D 이력, 저장소 문서 원본을 함께 찾는다.

```powershell
baton knowledge search --query "한도에 걸리면 어떻게 되나"
baton wiki draft --topic login --task CLEAN-LOGIN --provider claude --provider codex --assurance standard   # 등록만 한다
baton wiki promote --task CLEAN-LOGIN                                    # 초안과 token을 보여 준다
baton wiki promote --task CLEAN-LOGIN --token <token> --by <이름>         # 읽고 승인하면 위키에 올린다
```

`--by`는 한글 같은 글자와 숫자, `-`, `_`로 띄어쓰기 없이 적는다. BATON 저장소 자체의 정리 작업은 다른 AI의 검토와 관련 테스트(V2)를 통과하면 승인 한 번으로 완료한다(POLICY-001 AC-11). 직접 쓴 초안은 `--task` 대신 `--draft docs/wiki-drafts/<파일>.md`로 올린다. Task의 `execution`에 `"knowledge": true`를 적으면 승인된 위키 문서 중
관련 있는 것을 작성 AI에게 최대 6KB까지 참고 자료로 준다. 메모는 `"knowledge": {"memory": [{"id": "mem_...", "revision": 1}]}`처럼 직접 고른 것만 들어간다.
`"author_report": true`이면 작성 AI가 남긴 메모가 공유 메모리의 `task/<Task 이름>` 주제에 미확정 메모로 저장된다.

[계약](docs/specs/WIKIMEM-001.md), [검증](docs/validation/wiki-memory.md).

## P0 사용량 창 확인

Claude Code와 Codex 구독 CLI의 슬롯별 결과와 사용량 창의 **추정 시각 및 신뢰도**를 기록한다. 실제 갱신 시각은 공급자에 따라 달라질 수 있다.

현재 슬롯은 **07:00·12:05 KST**다. Windows 작업 스케줄러의 실행 시간은 사용자가 정할 수 있지만, BATON 내부 슬롯과 허용 범위는 고정되어 있다. 스케줄러만 다른 시간으로 옮기면 범위를 벗어난 실행은 건너뛴다. `baton quota-window install-task`는 등록에 사용할 내용을 출력한다. 등록과 실제 요청 실행은 사용자가 별도로 결정한다.

처음에는 새 PowerShell에서 임시 `BATON_HOME`으로 확인한다. 기본 설정은 `enabled=false`, `dry_run=true`다.

```powershell
$env:BATON_HOME = Join-Path $env:TEMP ('baton-quota-check-' + [guid]::NewGuid())
baton quota-window status
baton quota-window run --trigger 0700
```

임시 환경의 실제 CLI 확인에서 두 공급자 모두 `DISABLED`를 반환했다. P0 40개와 API 보관소·GMS 108개를 합쳐 오프라인 테스트 148개가 통과했다. 실제 핑과 API 요청, 스케줄러 등록, 전원 동작은 시험 범위에 포함하지 않았다. [사용량 창 설계](docs/designs/baton-p0-quota-window.md) · [P0 Task](docs/tasks/p0-quota-window.md)

## 다른 채팅이나 PC로 작업 인계하기

**새 채팅**에는 인계 카드를 만든다. 카드에는 현재 목표, 기준 커밋, 검증 결과, 남은 일과 승인 범위를 담는다. `handoff.json`에 `{"kind":"RESUME","relation":"CONTINUE","receiver":"assigned-worker"}`를 넣고 다음 명령을 실행한다. 생성된 Markdown 카드와 기준 SHA를 새 채팅에 전달한다.

```powershell
baton handoff prepare --task TASK-ID --request handoff.json
```

**다른 PC**에서 커밋된 상태를 이어가려면 같은 저장소에서 게시된 브랜치와 정확한 SHA를 확인한다. 커밋 전 작업 파일도 옮겨야 하면 다음 순서로 진행한다.

1. 원래 PC에서 `baton handoff backup --task TASK-ID`로 체크포인트를 만든다.
2. 승인받은 Git 담당자가 체크포인트를 게시하고 원격 SHA를 확인한다.
3. 새 PC의 같은 저장소에서 체크포인트와 SHA를 지정해 복원한다. 복원된 Task는 일시정지 상태로 시작하므로 내용을 검토한 뒤 재개한다.

이전 채팅, API 키, 원장, 원본 로그는 인계 대상에서 제외된다. 복원 확인과 제품 테스트는 별도다. [백업·게시·복원 명령](docs/harness/HANDOFF.md) · [인계 카드 스킬](skills/baton-flow/SKILL.md#receive-and-verify)

## 로컬 API 보관소

API 보관소는 구독 로그인과 별도 기능이다. 기본 BATON 설치에는 API 키가 필요하지 않다. 키 보관소를 쓰려면 checkout 가상환경에서 선택 의존성을 설치하고 로컬 관리 화면을 연다.

```powershell
python -m pip install -e ".[credentials]"
baton credentials
```

기본 주소는 `http://127.0.0.1:8786`이다. 폴더와 API 키를 등록·수정·삭제하고 키마다 제공자를 고른다. 키는 이 PC의 암호화된 보관함에 기록되며 운영체제 자격 증명 저장소를 사용한다. PC를 바꿀 때는 새 PC에서 필요한 키를 직접 등록한다.

키를 등록하면 에이전트도 그 사실을 안다. Task를 맡은 작성자에게는 별칭, 제공자, 폴더 이름이 전달되고, 다른 에이전트는 `baton credentials-list`나 공유 메모리 MCP의 `credentials_list`로 같은 목록을 본다. 키 값은 알리지 않는다. 별칭과 폴더 이름은 AI 회사로 전송될 수 있으니 비밀 내용을 적지 않는다. 코드에서 키가 필요하면 사용자가 환경 변수로 넣는다.

보관한 키로 모델을 부르지 않는다. 예전 GMS 유료 실행과 `/gms` 화면, `--enable-gms`는 없어졌고, 저장한 GMS 키와 사용 기록 파일은 그대로 남아 있다. [보관함 계약](docs/specs/VAULT-001.md) · [검증 범위](docs/validation/vault-unify.md)

## 앞으로 추가할 기능

- **로컬 웹 라운지**는 프로젝트를 고르고 새 대화, 알림, 설정을 한곳에서 다루는 화면이다. 화면을 고치는 중이라 배포본에는 들어 있지 않고, 이 저장소를 받아 `pip install -e`로 설치하면 미리 써 볼 수 있다. [라운지 준비](docs/lounge-setup.md)
- **조건부 종료**는 P0 후속 설계다. 작업과 예약 상태를 확인하고 종료 여부를 판단하는 기능으로, 현재 사용량 창 확인과는 다른 작업이다. [현재 Task](docs/tasks/current.md)

## 오프라인 테스트

```powershell
python -X utf8 -m unittest discover -s tests -t .
```

전체 테스트 시간은 PC와 Git 작업 환경에 따라 달라진다. 작업 중에는 `python -X utf8 scripts/run_tests_fast.py`로 빠른 피드백을 얻고, 마무리 검증은 `scripts/verify_environment.py`로 수행한다. 모델을 호출하지 않고 입력을 확인하려면 `baton input-check --request PATH`를 사용한다. [입력 검사 사용법](docs/harness/INPUT_CHECK.md)

## BATON 개발 SDD

[개발 계약](docs/sdd.md), [현재 Task](docs/tasks/current.md), [검증 기록](docs/sdd/validation.md).
`python -X utf8 scripts/check_sdd.py`는 문서/참조/변경 범위만 확인한다.
`python -X utf8 scripts/verify_environment.py`는 기존 오프라인 테스트까지 실행한다. CPU 수만큼(최대 8개) 나눠 돌리며, `--workers 1`을 주면 한 줄로 돌린다.
테스트 skip과 실제 Provider/Windows 현장 미실행은 별도로 보고하며 실제 완료로 소급하지 않는다.
연결 프로젝트의 AGENTS/SDD/Skill은 프로젝트가 소유한다.

### 검증 사다리와 Worker 입출력 (CI-OPT-001)

| 단계 | 언제 | 확인 범위 |
| --- | --- | --- |
| V1 빠른 확인 | 워커가 편집하거나 디버깅할 때 | 직접 바뀐 파일과 실행 가능한 영향 테스트를 확인한다. 그래프가 일부만 보이면 확인한 범위를 기록한다. |
| V2 영향 검증 | 작업 단위 저장 전이나 검토 수정 후 | 영향받는 모듈의 테스트와 Task 시작 기준의 `check_sdd.py --base`를 실행한다. |
| V3 최종 검증 | 완료 또는 병합할 L2/L3 후보에서 | 정확한 후보의 `verify_environment.py` 전체 오프라인 검사, 필수 독립 검토, 원격 CI를 확인한다. |

**V4 shadow**는 기능이나 PR의 통합 후보를 기존 V3·독립 검토 증거와 대조하는 읽기 전용 관측이다. 검증을 새로 실행하거나 승인·병합 상태를 바꾸지 않는다. [V4 shadow 계약](docs/specs/CI-VERIFY-SHADOW-001.md)

| 워커에게 전달 | 워커가 반환 |
| --- | --- |
| Task, 시작 커밋, 담당 범위, 수락 기준, 적용 정책, 증거 경로 | 변경 내용, 검증 결과, 후보 SHA, 미해결 항목, 다음 행동 |

작업 시점과 위험에 맞춰 단계를 선택한다. V1·V2를 마쳐도 Task 상태는 완료로 바뀌지 않는다. 확인하지 못한 범위도 기록한다. 표와 아래 그래프는 BATON 저장소의 기본 검증 절차를 보여 준다. 연결한 프로젝트에는 그 프로젝트에서 승인한 정책을 적용한다.

검사하는 자료, 남기는 증거, 통과와 보류의 차이는 아래에서 단계별로 펼쳐볼 수 있다.

<details name="baton-validation-diagrams">
<summary>V1 · 편집 중 어떤 변경을 바로 검사하나요?</summary>

```mermaid
flowchart TD
    accTitle: V1 편집 중 빠른 확인
    accDescr: 직접 변경한 파일과 관련 테스트를 검사하고 실행 여부와 결과를 기록한다.
    I["Task 시작 커밋부터 현재까지의 변경"] --> A["직접 변경 파일 검사 · Python 구문, 문서 UTF-8, 삭제 확인"]
    I -. 영향 범위 확인 가능 .-> B["변경과 관련된 테스트"]
    A --> R["실행한 검사·결과·미확인 범위를 기록"]
    B --> R
    R -->|실패| F["수정 후 다시 검사"]
    R -->|검사 0건| N["NOT_RUN 기록"]
    R -->|검사 통과| P["편집 피드백으로 사용"]
```

관리형 Task에서 `baton validate --task TASK-ID --stage in_progress`로 실행할 수 있다. 검사 가능한 변경 파일은 영향 그래프를 읽지 못해도 직접 검사한다. 구문이나 문서 인코딩 검사 결과는 수락 기준을 입증하는 테스트 결과와 구분한다.

</details>

<details name="baton-validation-diagrams">
<summary>V2 · 체크포인트에서 어디까지 다시 검사하나요?</summary>

```mermaid
flowchart TD
    accTitle: V2 작업 체크포인트 영향 검증
    accDescr: 영향 모듈 테스트와 SDD 검사를 실행한 뒤 결과와 미확인 범위를 기록한다.
    I["작업 체크포인트 · Task 시작 커밋과 현재 변경"] --> A["영향받는 모듈 테스트와 필수 회귀"]
    I --> B["check_sdd.py --base · 문서·참조·변경 범위"]
    A --> R["테스트 범위와 결과 기록"]
    B --> R
    R -. 로컬 영향 범위 일부만 확인 .-> P["미확인 범위 기록 · 추가 검사 필요"]
    R -->|실패| F["수정 후 다시 검사"]
    R -->|체크포인트 검사 통과| S["작업 단위 저장 판단"]
```

관리형 Task에서는 `baton validate --task TASK-ID --stage checkpoint`를 사용한다. 로컬 중간 단계에서는 실행한 검사와 미확인 범위를 함께 남긴다. 범위 밖 실패나 최종 판정에 해당하면 V3로 확인한다.

</details>

<details name="baton-validation-diagrams">
<summary>V3 · 최종 후보와 통합 결과를 어떻게 확인하나요?</summary>

```mermaid
flowchart TD
    accTitle: V3 후보와 통합 결과 최종 검증
    accDescr: 후보의 전체 오프라인 검사와 독립 검토, PR 병합 예상 결과의 GitHub CI, 최종 승인 기록을 확인한다.
    I["검토할 후보 SHA · 기준 커밋과 수락 기준"] --> A["verify_environment.py · SDD 정적 검사 후 전체 오프라인 테스트"]
    I --> B["별도 리뷰어 · 같은 후보 SHA의 변경과 수락 기준 확인"]
    I --> C["PR 병합 예상 결과 · 필수 Windows CI 3.11과 3.12"]
    A --> G{"후보와 통합 범위의 증거·승인이 충족됐나요?"}
    B --> G
    C --> G
    G -->|충족| P["완료 또는 병합 판단"]
    G -->|실패 또는 지적| F["수정하고 새 후보의 증거 확인"]
    G -. 미실행·증거 누락·승인 대기 .-> N["보류"]
```

관리형 Task는 후보 SHA·기준 커밋·변경 목록·검사 정의를 고정한다. 독립 리뷰 결과가 같은 후보의 변경을 검토했는지, 수락 기준마다 실제 테스트가 실행됐는지, 필수 검사에 실패나 건너뜀이 있는지 대조한다. 통합 결과는 기준 커밋과 포함된 후보들로 만든 tree와 대조하고 구성 Task별로 재검사한다. 증거를 확인한 뒤 작성자와 분리된 승인을 기록한다.

</details>

<details>
<summary>BATON 저장소 검증 계약과 예외</summary>

PR 없는 branch push는 CI를 실행하지 않는다. CI는 PR의 `opened`/`synchronize`/`reopened`/`ready_for_review` 이벤트와
`main` push에서 실행한다. 충돌이 있는 PR은 merge ref가 없어 PR CI가 실행되지 않으며, 충돌 해결 전에는 검증된 것으로 보지 않는다.

편집 중(in_progress/debugging)=V1 `graph_affected` 대상 테스트. 작업 단위/checkpoint=V2 `affected_modules` 전체 테스트 + Task 시작 base 기준 `check_sdd.py --base`. 리뷰 반영은 지적을 묶은 뒤 V2 1회이며 회차마다 push하지 않는다. 최종 L2/L3 후보(task_complete/pre_merge)=V3 `full`: 정확한 현재 조건의 공식 순차 `verify_environment.py` 1회 + 필수 독립 검토·CI. 통합·충돌 반영은 영향 파일 검사 후 바뀐 후보/base의 최종 증거 갱신.
CBM 선택 전 freshness/coverage 확인·stale incremental index·재확인을 요구한다. L3 경로·workflow/검증 진입점·의존성/설정 변경·이전 범위 밖 실패는 V3로 상향한다. graph stale/failed/partial·테스트 매핑 불가는 V2에서 V3로 fallback한다. 단, 로컬 중간 단계(stage in_progress/debugging/checkpoint, event local)는 CI-VTIER-001(2026-11-17)을 따른다: 위험 경로는 사유로 기록하고 V2에 필수 회귀 모듈을 더하며, graph/inventory 불완전은 부분 V1/V2(`PARTIAL_IMPACT_SCOPE`, `unverified_scope`)로 검증한다. 이전 범위 밖 실패·상태 변경·minimum 3·최종 단계·원격 event는 그대로 V3다. V1은 가용 CBM 영향 범위와 전체 Task-base Git diff의 직접 변경 파일 검사를 합친다. 그래프 불완전/조회 실패만으로 V1을 full로 올리거나 실패시키지 않는다. 잘못된 root/generation/schema 결과는 폐기하고 직접 파일 검사를 실행한다. 실행 검사 실패는 V1 실패, 검사 없음은 NOT_RUN이며 passed가 아니다. graph 실패가 검사를 생략하지 않는다. V1=L1 Fast Feedback, V2=L2 Impact Validation, V3=L3 Full Validation은 SDD 변경 위험 등급 L1/L2/L3와 구별한다. 기존 fast runner는 보조 피드백이며 공식 V3를 대체하지 않는다.
같은 SHA만으로 검증 재사용을 결정하지 않는다. V3의 `sdd_static`·독립 검토·원격 CI는 재사용하지 않는다. `offline_suite` 입력 지문 재사용(AC-12 revision 5)은 2026-11-19 사용자 결정으로 독립 기능(`scripts/suite_reuse.py`)으로 분리·비활성화(기본 off)됐다. 기본 V3는 매번 `offline_suite` 전체를 실행하고 `reuse_decision=not_configured`를 남기며 이는 passed가 아니다. 켜는 것은 재설계·사용자 결정 뒤다. 켜진 경우에만 `offline_suite`만 AC-12 revision 5 입력 지문(`suite-fp/1`: 실행 중 관측한 read set 기반 파일·절·목록·외부 입력, 환경 변수 전체, 실행 환경 manifest, git, 정책)이 같고 원본 read set이 complete이며 원본이 성공한 실행일 때만 재사용하고, unknown/partial이면 재실행한다. 지문 입력이 바뀌면 관련 증거는 무효다. 잔여 위험은 Spec Risk Acceptance RA-1/RA-2다.
최근 1~3개 커밋 조회는 빠른 파악용이며 최종 diff 범위는 Task base 또는 통합 대상이다. CBM 선택과 (분리·비활성인) AC-12 입력 지문 V3 재사용만 허용하며 새 검증 DB·두 번째 정책 엔진은 금지한다. 기존 MetricsStore·Task 증거를 사용하고 `evidence.py`의 후보/통합 검사(전체 AC·nonzero·no-skip)는 바뀌지 않는다. merge에는 유효한 V3가 필요하고 미설정 검사는 `not_configured`이며 passed가 아니다.
worker 실행은 V1, 명시 `validate --stage checkpoint`는 V2, 기본 완료 validate/verify는 V3다. V1/V2 결과는 Task 완료 상태를 올리지 않는다. 단, 허용 목록 안의 작은 변경은 V2를 통과하면 사람이 승인 한 번으로 완료할 수 있고 전체 테스트는 모은 PR의 Windows CI가 맡는다(POLICY-001 AC-11). draft PR=V2 범위, ready/main=V3 Windows 전체 2 matrix이며 로컬 재사용이 필수 원격 CI를 생략하지 않는다. hosted runner에 CBM이 없어 현재 draft도 V3 fallback이다.
현재 구현 한계(2026-11-13, 안전한 설계·사용자 결정 전): worker V1은 `Orchestrator._run` 직접 실행 피드백이며 Orca author settle 경로는 CI-VTIER-001(2026-11-17)부터 V2 checkpoint로 실행하며, 완료·통합 증거 기록은 지금처럼 V3를 다시 실행한다. managed CLI `validate --stage in_progress`로 V1을 직접 실행할 수 있다. `offline_suite` 재사용은 2026-11-19부터 분리·비활성화되어 Orchestrator V3 caller와 원격 CI는 재사용·입력 관측 없이 실행하며(`verify_environment.py --enable-suite-reuse`로만 켠다) 재사용 절감은 실측 전이라 주장하지 않는다. 원격 plan은 run attempt에 묶여 있어 부분 재실행(Re-run failed jobs)은 fail-closed로 실패하므로 현재 구현에서는 Re-run all jobs가 필요하다. 이는 승인된 영구 정책이 아니라 안전한 부분 재실행 설계/결정 전 한계다. plan/gate 로그는 event 종류·activity·event 시점 draft·merge-ref SHA/tree·PR head·입력/해결 base·run id/attempt·event/plan digest·고정 matrix를 기록하며 raw event·PR 본문·사용자 식별·env를 기록하지 않는다. 첫 merge parent는 비교 base/단계를 바꾸지 않는 실제 Git 관측값이며 확인할 수 없으면 null이다.
T3c workflow는 draft에 V2를 요청하고 ready/main에는 V3를 요청한다. CBM 미설치/partial이면 V3 full로 fallback하므로 현재 hosted runner의 draft 절감은 입증되지 않았다.
`ci:full` 라벨은 다음 지원 PR 이벤트에서 V3로 올리며 라벨 변경 이벤트는 추가하지 않는다.
`workflow_dispatch`는 필수 base(commit/ref)와 tier=full만 받아 현재 checkout HEAD와 입력/해결 base를 기록하고 Windows 전체 2 matrix를 실행한다. dispatch는 ref+run ID별 그룹이며 취소하지 않는다.
always gate는 event 사실과 계획/필수 범위/Windows 고정 2 matrix 및 needs.offline.result의 matrix aggregate success를 요구한다. Actions needs는 개별 child 결과를 직접 제공하지 않으므로 child별 성공을 별도로 조회했다고 주장하지 않는다.
옛 draft 재실행은 당시 event payload를 사용하며 현재 ready 상태의 V3 증거가 아니다. 원격 실행, 독립 검토, 최종 V3 결과는 후보마다 확인한다.

Worker 입력은 Task·base·소유 scope·AC·정책·증거 경로로 제한하고, 결과는 기능/계약 변화·검증·후보 SHA·미해결·다음 행동으로 요약한다.
raw transcript를 재전달하지 않고 가까운 수정·리뷰 지적은 묶어서 반영한다. 관측 기록은 기존 계측(MetricsStore·Task 증거)으로 남기며
수집 불가 값은 `unknown`/`partial`/`null`이고 0으로 바꾸지 않는다. 이 지침은 모델 호출·Orca 배정·push를 승인하지 않는다.
상세는 [개발 계약](docs/sdd.md)의 검증 사다리 절.

Windows 우선 안정화(2026-11-13 사용자 결정): 현재 CI는 windows-latest × Python 3.11/3.12 두 검증 조합이며 plan/gate도 Windows다. Linux/Ubuntu 검증은 후속 확장이고 로컬 Git 가속용 Ubuntu/WSL은 띄우지 않는다. 필수 Windows 검사의 nonzero/no-skip 규칙은 유지한다.

</details>
