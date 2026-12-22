# BATON

## 빠르게 LLM으로 시작하기

BATON을 클론하고 Claude Code, Codex, Antigravity 등 파일과 터미널에 접근할 수 있는 AI에서 저장소 폴더를 연다. **“설치해줘”**라고 말하면 AI가 [SETUP.md](SETUP.md)를 읽고 도구 선택, 설치 승인, 직접 로그인, 스킬 선택을 안내한다. BATON만 설치하고 프로젝트 연결은 나중에 할 수 있다.

| 이렇게 말하면 | 시작 위치 |
| --- | --- |
| “BATON 설치해줘”, “새 PC 환경 잡아줘” | [A. 최초 설치 및 환경 구성](SETUP.md#a-최초-설치-및-환경-구성) |
| “이 프로젝트에 BATON 연결해줘” | [B. 프로젝트 시작 및 BATON 연결](SETUP.md#b-프로젝트-시작-및-baton-연결) |
| “기존 프로젝트 재개해줘”, “새 PC에서 이 프로젝트 이어서 해줘” | [C. 기존 프로젝트 재개 및 PC 이동](SETUP.md#c-기존-프로젝트-재개-및-pc-이동) |

저장소를 읽을 수 없는 채팅에서는 [새 PC 설치 프롬프트](SETUP.md#새-pc-설치-프롬프트)를 그대로 복사한다. 로컬 AI가 아직 없으면 공식 앱이나 CLI부터 직접 설치할 수 있도록 안내받는다. 선택 화면이 없으면 채팅에서 번호로 답하고, 이미 승인한 범위는 다시 확인할 필요가 없다.

Orca를 선택했다면 첫 작업을 만들기 전에 [작업 폴더를 둘 디스크](SETUP.md#orca-작업-폴더의-디스크-선택)를 고른다. C: 공간이 부족하면 여유 있는 별도 드라이브를 권장한다.

wheel을 일반 가상환경에 설치했다면 아래 명령으로 설치 위치를 확인한다. `pip install --target DIR` 설치에서는 `DIR/share/baton/SETUP.md`를 연다. 사용자별 설치에서는 같은 Python의 `python -m pip show -f baton-ai`가 표시하는 Location과 SETUP.md 상대 경로를 함께 확인한다.

```shell
python -c "from pathlib import Path; import sysconfig; print(Path(sysconfig.get_path('data')) / 'share/baton/SETUP.md')"
```

이 컴퓨터의 개발 환경: [설치·활성화·검증 상태](docs/environment-20261106.md). 하네스 전용 checkout에서 `scripts/setup-environment.ps1` → `. ./scripts/enter-environment.ps1`을 사용한다.

2026-11-06 작업 재개: [브랜치·분리 현황](docs/workspace-recovery-20261106.md) · [Codex/Claude 스킬](docs/development-skills.md).


**Pass the task. Keep the progress.** AI가 바뀌어도 작업은 이어진다.

Provider-independent AI agent harness. 현재는 Jipdam `outputs/budongi_mvp_temp/src/jipdam_harness`를
**복사**해 `baton` 패키지로 분리한 단계다. Jipdam 원본은 그대로 두며 물리적 분리는 검증 후 진행한다.

| 구성 | 현재 모듈 |
|---|---|
| BATON Core | `managed.py`, `managed_cli.py`, `orchestrator.py`, `contracts.py`, `state.py` |
| BATON Relay (인계·복구) | `git_lifecycle.py`, `git_cli.py`, `isolation.py`, `autocommit.py` |
| BATON Guardian (검증) | `orchestrator.verify`, `wiki*.py` |
| BATON Scheduler | `quota_window.py`, `quota_window_cli.py` — P0 quota 창 고정(07:00·12:05 KST) |
| BATON Observer | `observability.py`, `metrics_cli.py` |

## 실행

BATON 저장소 루트에서 한 번 설치한다.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

그다음 대상 저장소 루트(작업 공간 = 현재 폴더)에서 실행한다.

```powershell
baton --help
python -m baton git --help
```

설치 없이 실행하려면 `$env:PYTHONPATH`에 BATON 저장소의 `src` 절대 경로를 지정한다.

## 멀티에이전트 흐름 (FLOW-001)

BATON이 작업·의존성·완료를 판정하고 Orca 코디네이터가 실행과 알림을 맡는다.
local 실행은 Orca 없이 동작한다. Orca 실제 연결·모델 동작은 별도 준비 게이트이며
fake 테스트 통과나 doctor의 guide 탐지만으로 실제 지원을 선언하지 않는다.
[계약](docs/specs/FLOW-001.md), [구현 계획](docs/plans/multi-agent-flow.md),
[검증](docs/validation/multi-agent-flow.md), [스킬](skills/baton-flow/SKILL.md)을 참고한다.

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

## 공유 메모리 (MEMORY-001)

Codex·Claude가 같은 프로젝트 기억을 읽고 쓴다. 사용자별 `BATON_HOME/memory/`에 저장소마다 SQLite 하나를 두며
같은 저장소의 worktree는 모두 공유한다. 쓰기는 한 번에 하나, 동시 수정은 `--expected-revision`으로 거부한다.
topic `claim`은 "작업 중" 표시이고 30분 뒤 만료된다. 내용은 참고 데이터이며 승인·실행 허가가 아니다.

```powershell
baton memory add --author claude --topic gms --kind decision --body "요청 없으면 GMS를 켜지 않는다"
baton memory list
baton memory claim --author codex --topic flow
baton memory mcp --print-config claude   # 설정 예시만 출력, 등록은 사용자가 직접
```

[계약](docs/specs/MEMORY-001.md), [검증](docs/validation/memory.md).

## P0 Quota Window Scheduler

매일 07:00·12:05 KST에 Claude·Codex에 최소 요청을 1회씩 보내 5시간 사용량 창의 리셋 시각(약 12:00·17:05)을 고정한다.
설계: [docs/designs/baton-p0-quota-window.md](docs/designs/baton-p0-quota-window.md), Task: [docs/tasks/p0-quota-window.md](docs/tasks/p0-quota-window.md).

```powershell
baton quota-window status                       # 원장·창 추정(신뢰도)·설정
baton quota-window run --trigger 0700           # 판정만(기본 enabled=false, dry_run=true)
baton quota-window config --enabled true --dry-run false   # 실핑 허용(사용자 결정)
baton quota-window run --trigger 0700 --apply   # 실핑 경로
baton quota-window retry --trigger 0700 --provider codex   # 확실히 미전송(FAILED)만 1회
baton quota-window install-task                 # 작업 스케줄러 등록 PowerShell을 출력만 함
```

원장은 사용자 단위(`BATON_HOME` 또는 `%LOCALAPPDATA%\baton`)다. 구독 로그인만 허용하며 API 과금 경로(환경변수·설정 파일)가 보이면 핑하지 않는다.
작업 스케줄러에서 실행하려면 `python -m pip install -e <baton_ai>`로 설치해 `python -m baton`이 어디서든 import되게 한다.

## GMS

GMS는 확장 기능이다. 신규 Task 기본 `fallback_provider`는 `none`이며, `--enable-gms`를 줄 때만 GMS provider가 등록된다.

## 테스트

가상환경을 활성화한 상태에서 BATON 저장소 루트에서 실행한다.

```powershell
python -X utf8 -m unittest discover -s tests -t .
```

Windows에서 전체 테스트는 15분 안팎 걸린다. 작업 중 빠르게 확인할 때는 병렬 실행기를 쓴다. 16코어 기준 약 3분이다. SDD 검사를 하지 않고 검증 증거로도 쓸 수 없으니, 마무리 검증은 `scripts/verify_environment.py`로 한다.

```powershell
python -X utf8 scripts/run_tests_fast.py
```

## WIP 백업과 입력 검사

미완성 작업은 `baton handoff backup --task TASK-ID`로 보존한다. [사용법](docs/harness/HANDOFF.md)
모델 호출 없는 결정적 검사는 `baton input-check --request PATH`로 실행한다. [사용법](docs/harness/INPUT_CHECK.md)

## API 키와 GMS 관리

```powershell
baton credentials
```

브라우저에서 로컬 관리 페이지(`http://127.0.0.1:8786`)가 열린다. 키는 이 컴퓨터의 암호화된 보관함에 저장되며, 암호화 키는 운영체제 자격 증명 저장소가 보관한다.

| 페이지 | 경로 | 내용 |
|---|---|---|
| 기본 API 관리 | `/` | 폴더와 API 키 등록·수정·삭제 |
| GMS 관리 | `/gms` | GMS on/off, 키 선택, 사용 한도, 잔액·연결 확인 |

GMS는 선택 기능이며 기본값은 꺼짐이다. 꺼져 있으면 작업에서 직접 지정했든 fallback이든 BATON이 GMS로 아무것도 보내지 않는다. 켜려면 GMS 키와 사용 한도를 먼저 저장해야 한다. BATON 작업이 GMS를 쓰려면 `/gms`에서 켜고, `baton credentials` 서버를 띄운 채 `--enable-gms`로 실행해야 한다. 키 관리와 GMS에는 `python -m pip install -e ".[gms]"`로 설치하는 `cryptography`가 필요하다.

GMS 호출 결과가 불확실한 작업은 이중 과금을 막기 위해 일반 `resume`·`retry`가 거부된다. `/gms`에서 원장을 확인한 뒤 `baton resume --task <id> --recover-running`으로 재개한다.

기존 Jipdam 보관함은 한 번만 복사해 온다. 원본은 지우지 않고, 키 ID를 유지하며, GMS는 꺼진 상태로 들어온다. BATON 보관함에 이미 데이터가 있으면 중단한다.

```powershell
baton credentials-import
```

## 아직 Jipdam에 묶인 부분

- wiki 경로·일부 기존 관측 메타데이터는 아직 집담 레이아웃을 사용한다. 실행 context/import 경로는 FLOW-001에서 설정으로 분리했다.
- Jipdam 앱의 데이터 수집과 자체 키 관리 화면은 아직 Jipdam 보관함을 쓴다. BATON 보관함으로의 전환은 후속 작업이다.

## BATON 개발 SDD

[개발 계약](docs/sdd.md), [현재 Task](docs/tasks/current.md), [검증 기록](docs/sdd/validation.md).
`python -X utf8 scripts/check_sdd.py`는 문서/참조/변경 범위만 확인한다.
`python -X utf8 scripts/verify_environment.py`는 기존 오프라인 테스트까지 실행한다.
테스트 skip과 실제 Provider/Windows 현장 미실행은 별도로 보고하며 실제 완료로 소급하지 않는다.
연결 프로젝트의 AGENTS/SDD/Skill은 프로젝트가 소유한다.

### 검증 사다리와 Worker 입출력 (CI-OPT-001)

PR 없는 branch push는 CI를 실행하지 않는다. CI는 PR의 `opened`/`synchronize`/`reopened`/`ready_for_review` 이벤트와
`main` push에서 실행한다. 충돌이 있는 PR은 merge ref가 없어 PR CI가 실행되지 않으며, 충돌 해결 전에는 검증된 것으로 보지 않는다.

편집 중(in_progress/debugging)=V1 `graph_affected` 대상 테스트. 작업 단위/checkpoint=V2 `affected_modules` 전체 테스트 + Task 시작 base 기준 `check_sdd.py --base`. 리뷰 반영은 지적을 묶은 뒤 V2 1회이며 회차마다 push하지 않는다. 최종 L2/L3 후보(task_complete/pre_merge)=V3 `full`: 정확한 현재 조건의 공식 순차 `verify_environment.py` 1회 + 필수 독립 검토·CI. 통합·충돌 반영은 영향 파일 검사 후 바뀐 후보/base의 최종 증거 갱신.
CBM 선택 전 freshness/coverage 확인·stale incremental index·재확인을 요구한다. L3 경로·workflow/검증 진입점·의존성/설정 변경·이전 범위 밖 실패는 V3로 상향한다. graph stale/failed/partial·테스트 매핑 불가는 V2에서 V3로 fallback한다. 단, 로컬 중간 단계(stage in_progress/debugging/checkpoint, event local)는 CI-VTIER-001(2026-11-17)을 따른다: 위험 경로는 사유로 기록하고 V2에 필수 회귀 모듈을 더하며, graph/inventory 불완전은 부분 V1/V2(`PARTIAL_IMPACT_SCOPE`, `unverified_scope`)로 검증한다. 이전 범위 밖 실패·상태 변경·minimum 3·최종 단계·원격 event는 그대로 V3다. V1은 가용 CBM 영향 범위와 전체 Task-base Git diff의 직접 변경 파일 검사를 합친다. 그래프 불완전/조회 실패만으로 V1을 full로 올리거나 실패시키지 않는다. 잘못된 root/generation/schema 결과는 폐기하고 직접 파일 검사를 실행한다. 실행 검사 실패는 V1 실패, 검사 없음은 NOT_RUN이며 passed가 아니다. graph 실패가 검사를 생략하지 않는다. V1=L1 Fast Feedback, V2=L2 Impact Validation, V3=L3 Full Validation은 SDD 변경 위험 등급 L1/L2/L3와 구별한다. 기존 fast runner는 보조 피드백이며 공식 V3를 대체하지 않는다.
같은 SHA만으로 검증 재사용을 결정하지 않는다. V3의 `sdd_static`·독립 검토·원격 CI는 재사용하지 않는다. `offline_suite` 입력 지문 재사용(AC-12 revision 5)은 2026-11-19 사용자 결정으로 독립 기능(`scripts/suite_reuse.py`)으로 분리·비활성화(기본 off)됐다. 기본 V3는 매번 `offline_suite` 전체를 실행하고 `reuse_decision=not_configured`를 남기며 이는 passed가 아니다. 켜는 것은 재설계·사용자 결정 뒤다. 켜진 경우에만 `offline_suite`만 AC-12 revision 5 입력 지문(`suite-fp/1`: 실행 중 관측한 read set 기반 파일·절·목록·외부 입력, 환경 변수 전체, 실행 환경 manifest, git, 정책)이 같고 원본 read set이 complete이며 원본이 성공한 실행일 때만 재사용하고, unknown/partial이면 재실행한다. 지문 입력이 바뀌면 관련 증거는 무효다. 잔여 위험은 Spec Risk Acceptance RA-1/RA-2다.
최근 1~3개 커밋 조회는 빠른 파악용이며 최종 diff 범위는 Task base 또는 통합 대상이다. CBM 선택과 (분리·비활성인) AC-12 입력 지문 V3 재사용만 허용하며 새 검증 DB·두 번째 정책 엔진은 금지한다. 기존 MetricsStore·Task 증거를 사용하고 `evidence.py`의 후보/통합 검사(전체 AC·nonzero·no-skip)는 바뀌지 않는다. merge에는 유효한 V3가 필요하고 미설정 검사는 `not_configured`이며 passed가 아니다.
worker 실행은 V1, 명시 `validate --stage checkpoint`는 V2, 기본 완료 validate/verify는 V3다. V1/V2 결과는 Task 완료 상태를 올리지 않는다. draft PR=V2 범위, ready/main=V3 Windows 전체 2 matrix이며 로컬 재사용이 필수 원격 CI를 생략하지 않는다. hosted runner에 CBM이 없어 현재 draft도 V3 fallback이다.
현재 구현 한계(2026-11-13, 안전한 설계·사용자 결정 전): worker V1은 `Orchestrator._run` 직접 실행 피드백이며 Orca author settle 경로는 CI-VTIER-001(2026-11-17)부터 V2 checkpoint로 실행하며, 완료·통합 증거 기록은 지금처럼 V3를 다시 실행한다. managed CLI `validate --stage in_progress`로 V1을 직접 실행할 수 있다. `offline_suite` 재사용은 2026-11-19부터 분리·비활성화되어 Orchestrator V3 caller와 원격 CI는 재사용·입력 관측 없이 실행하며(`verify_environment.py --enable-suite-reuse`로만 켠다) 재사용 절감은 실측 전이라 주장하지 않는다. 원격 plan은 run attempt에 묶여 있어 부분 재실행(Re-run failed jobs)은 fail-closed로 실패하므로 현재 구현에서는 Re-run all jobs가 필요하다. 이는 승인된 영구 정책이 아니라 안전한 부분 재실행 설계/결정 전 한계다. plan/gate 로그는 event 종류·activity·event 시점 draft·merge-ref SHA/tree·PR head·입력/해결 base·run id/attempt·event/plan digest·고정 matrix를 기록하며 raw event·PR 본문·사용자 식별·env를 기록하지 않는다. 첫 merge parent는 비교 base/단계를 바꾸지 않는 실제 Git 관측값이며 확인할 수 없으면 null이다.
T3c workflow는 draft에 V2를 요청하고 ready/main에는 V3를 요청한다. CBM 미설치/partial이면 V3 full로 fallback하므로 현재 hosted runner의 draft 절감은 입증되지 않았다.
`ci:full` 라벨은 다음 지원 PR 이벤트에서 V3로 올리며 라벨 변경 이벤트는 추가하지 않는다.
`workflow_dispatch`는 필수 base(commit/ref)와 tier=full만 받아 현재 checkout HEAD와 입력/해결 base를 기록하고 Windows 전체 2 matrix를 실행한다. dispatch는 ref+run ID별 그룹이며 취소하지 않는다.
always gate는 event 사실과 계획/필수 범위/Windows 고정 2 matrix 및 needs.offline.result의 matrix aggregate success를 요구한다. Actions needs는 개별 child 결과를 직접 제공하지 않으므로 child별 성공을 별도로 조회했다고 주장하지 않는다.
옛 draft 재실행은 당시 event payload를 사용하며 현재 ready 상태의 V3 증거가 아니다. 원격 실행/독립 검토/최종 V3는 pending이다.

Worker 입력은 Task·base·소유 scope·AC·정책·증거 경로로 제한하고, 결과는 기능/계약 변화·검증·후보 SHA·미해결·다음 행동으로 요약한다.
raw transcript를 재전달하지 않고 가까운 수정·리뷰 지적은 묶어서 반영한다. 관측 기록은 기존 계측(MetricsStore·Task 증거)으로 남기며
수집 불가 값은 `unknown`/`partial`/`null`이고 0으로 바꾸지 않는다. 이 지침은 모델 호출·Orca 배정·push를 승인하지 않는다.
상세는 [개발 계약](docs/sdd.md)의 검증 사다리 절.

Windows 우선 안정화(2026-11-13 사용자 결정): 현재 CI는 windows-latest × Python 3.11/3.12 두 검증 조합이며 plan/gate도 Windows다. Linux/Ubuntu 검증은 후속 확장이고 로컬 Git 가속용 Ubuntu/WSL은 띄우지 않는다. 필수 Windows 검사의 nonzero/no-skip 규칙은 유지한다.
