# TASK-SETUP-001 · 프로젝트용 BATON Setup

```toml
kind = "task"
id = "TASK-SETUP-001"
status = "in_progress"
owner = "Codex Setup 작성자"
level = 3
specs = ["docs/specs/SETUP-001.md"]
plan = "docs/plans/setup-mvp.md"
adr = "docs/adr/ADR-SETUP-001.md"
scope = ["AGENTS.md", "SETUP.md", "README.md", "docs/setup-policies.md", "docs/designs/setup-install-project-link.md", "pyproject.toml", "scripts/qualify_flow_package.py", "tests/test_setup_docs.py", "docs/tasks/TASK-SETUP-001.md", "docs/tasks/current.md", "docs/specs/SETUP-001.md", "docs/plans/setup-mvp.md", "docs/adr/ADR-SETUP-001.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "SETUP-001-AC-02", "SETUP-001-AC-03"]
```

## Route

2026-11-26 Route A, L3. 설치·구독 인증·권한·멀티 에이전트·PC 복구의 사용자 의도와 실행 경계를 다룬다. 기준은 `8fb4e82747442e22bfc79ef7ab1643a7a67115b0`이다. 최종안이 승인한 Markdown 안내·정책·배포와 오프라인 검증만 적용한다. 단일 작성자와 코디네이터, 작성 실행과 분리한 검토자를 둔다.

## 착수 전 설계 검토

2026-11-26 코디네이터와 독립 설계 검토자 setup_review가 기준점의 기존 경로와 사용자 최종안에 대해 검토했다. 같은 공급자의 별도 실행이다. 기존 명시 off·작업 중 Task·정식 계약 부재·비Python 동작 증거·no-skip·커스텀 base·중단 충돌·새 PC 차이를 반영한다. 이 검토는 이후 구현 후보의 검토가 아니다.

| 결정 변경 | 반영 위치 |
|---|---|
| 일괄 로드맵 off와 4단계에서 독립 5정책·5프리셋과 상세 선택으로 변경 | SETUP 4절, 정책표, ADR의 Eng Review Amendments |
| 설치·활성·실측·사용 근거 구분, wheel의 독립 진입 확인 | SETUP 1~3·6절, 배포 확인 스크립트 |
| 기존 계약, 사용자 편집과 실행 권한 보존 | SETUP 5절, 정책별 실패·재개 규칙 |

## 검증과 다음 행동

checkout 전용 Python과 로컬 캐시로 설치한 오프라인 환경에서 확인한다. 검사 결과와 후보, 독립 검토, 원격 CI를 구분한다. 현재 제품 사용자의 실제 설치·인증, 실모델, 새 OS/PC 복구, Orca와 네이티브 Worker의 동시 운용은 미검증이다.

| 2026-11-26 작업 중 확인 | 실제 결과와 범위 |
|---|---|
| `.venv/Scripts/python.exe -X utf8 -m unittest tests.test_setup_docs tests.test_flow_skill tests.test_input_check tests.test_sdd` | 76개 통과, 실패·오류·skip 0. README와 정책 진입, 프리셋·검사 시점 표, 임시 프로젝트 스킬 설치 재실행·사용자 수정 보존, 검사기 미실행·SDD 계약을 확인했다. |
| `.venv/Scripts/python.exe -X utf8 scripts/check_sdd.py --base 8fb4e827` | 12개 변경 경로, 문서 66·feature 16·AC 94·Task 22, static PASS. |
| `.venv/Scripts/python.exe -X utf8 scripts/qualify_flow_package.py` | 처음에는 긴 Windows 경로에서 기존 wheel 데이터 파일 빌드 실패. 임시 작업 위치를 시스템 temp로 바꾼 후 오프라인 wheel 빌드·독립 설치 PASS. SETUP/정책 두 파일이 원본과 동일하고 안내에서 정책 접근 가능. isolated import·Orca 부재·상태 쓰기 0·설치기 무결성도 확인했다. |
| `.venv/Scripts/python.exe -X utf8 scripts/ci_plan.py --base 8fb4e827 --stage checkpoint --event local` | 요청 V2, 실제 V3 full. CBM_WRONG_ROOT 결과 폐기, INCOMPLETE_IMPACT_SCOPE·REGRESSION_UNMAPPED·POLICY_PATH·CONFIG_OR_TEST_PATH·UNKNOWN_PATH. 위 76개 검사는 작업 중 피드백이다. |

첫 고정 tree `10755c54`에서는 README가 importlib.metadata의 파일 목록만 읽어 Windows pip --target에서 설치된 지침을 찾지 못했다. 일반 venv와 --target을 나누어 안내하고 두 방식으로 실제 wheel을 설치해 SETUP과 상대 정책 링크를 각각 대조했다(PASS). 사용자별 설치의 경로 확인 방법은 안내하며 --user 설치는 미실행이다. 검토 반영으로 BATON을 처음 도입하는 기존 저장소의 선택과 단독 SETUP 첨부본의 출처 대조도 명시했다.

다음은 코디네이터가 고정한 새 tree의 공식 순차 V3·별도 구현 후보 독립 검토와 그 결과 귀속이다. 원격 CI는 게시 승인과 실제 실행 대기이며 Task 상태는 in_progress다.

## 설치 안내 배포 후보

사용자가 GitHub 기본 브랜치에 설치 안내를 공개할 PR을 승인했다. Orca에서 완료된 두 검토는 개발 후보 `694a211`의 미게시 커밋 10개를 조사했고, `d6fbfda` 기준 배포 브랜치에 검토된 안내만 옮기라고 권고했다. 외부 설치 스크립트 무결성과 스킬 revision 검증 문제를 해소하기 전까지 PowerShell 실행 초안과 그 이력은 개발용으로 남긴다.

Orca를 선택하면 작업 폴더에 쓸 드라이브의 여유 공간과 경로를 확인하고, 첫 worktree 전에 사용자가 고른 위치를 설정한다. C: 여유가 적은 SSAFY PC에서는 넉넉한 별도 드라이브를 권장하며 고정 드라이브는 전제하지 않는다. 원본 저장소와 기존 작업 폴더 이동은 별도 요청 범위다.

공개 설치 안내를 비교했다. [OpenHands Quick Start](https://docs.openhands.dev/overview/quickstart)의 짧은 시작 진입점을 README에 적용하고, [Ollama의 저장 위치 안내](https://docs.ollama.com/faq#where-are-models-stored)처럼 설치 위치와 용량을 쓰는 작업 데이터 위치를 구분했다. 실제 Orca 메뉴와 worktree 동작은 해당 프로젝트 문서와 설정 사례를 대조했다.

초기 배포 후보에 대한 Orca 검토에서 README 디스크 선택 링크와 대상 제목을 함께 검사하도록 보완했다. 원격 기준 `d6fbfda`, 민감정보 패턴 없음, GitHub 비공개 메타데이터 주소 사용을 확인한 뒤 확정된 배포 ref만 게시한다.

## 설치와 프로젝트 연결 분리 검토

사용자가 공통 환경 설치, 프로젝트 최초 연결, 기존 프로젝트 재개를 분리하는 설계를 요청했다. [변경 범위 설계](../designs/setup-install-project-link.md)에 현재 문서의 질문 진입점, 승인과 상태 저장의 경계, 검증 시나리오, 문서 PR과 정식 버전 배포의 분리를 기록한다. 기존 로컬 배포 후보 `b8bd97a`는 Orca 후속 검토에서 링크 지적이 해소됐으나 변경된 범위에 따라 V3와 게시를 보류했다. 설계 검토 뒤 실행 문서와 테스트의 구현 범위를 확정한다.

설계 검토에서 설치만 요청했을 때의 종료, 이미 연결된 프로젝트에 대한 재질문 방지, 프로젝트 범위 스킬을 설치 단계에서 쓰지 않는 경계를 확인했다. 설계 문서의 단계·참조 파일 및 원격 기준 `d6fbfda`의 SDD 정적 검사·`git diff --check`를 통과했다. 이 기록은 설계 확인 결과이며 개편한 설치 흐름의 구현 또는 공식 V3 증거가 아니다.

### 승인된 문서 구현과 배포 범위

사용자 승인에 따라 `SETUP.md`의 복사용 프롬프트와 본문에서 최초 설치, 프로젝트 연결, 재개를 구분한다. 설치 완료 시 정책을 선택하지 않으며 미연결이면 연결을 연기할 수 있다. 연결 때 여섯 가지 선택과 실제 다섯 정책값을 보여 주고, 재개 때 기존 정본을 재사용한다. Orca 첫 worktree의 디스크·폴더 선택은 설치 단계에 유지한다. 로컬 웹 라운지의 프로젝트 선택과 초기 채팅 설정은 후속 설계이며 이 후보의 실행 기능에 포함하지 않는다.

공개 대상은 `d6fbfda`에서 분기한 `codex/release`의 안내·진입점·설계·회귀 문서 변경이다. 이전 Orca 검토와 민감정보 점검을 적용해 설치 실행 초안, `baton-dispatch`, 미게시 개발 이력은 제외한다. 보호된 `main`에는 최종 후보의 공식 V3, Orca 독립 검토, PR Windows CI를 확인한 뒤 반영한다. 배포 wheel 확인은 오프라인 검증으로 수행하며 레지스트리나 GitHub Release에 업로드하는 작업은 별도다.

작성 단위 검사: 문서·스킬 테스트 13개 통과, Task base SDD 정적 검사와 `git diff --check` 통과. 기존 `qualify_flow_package.py`로 wheel을 일반 가상환경과 `--target`에 설치해 두 문서 일치, 37개 모델 역할 조회, Orca 미설치 시 진단, 스킬 무결성을 확인했다. Windows 앱 격리 경로에서는 기존 스킬 테스트가 긴 임시 경로로 실패하여 표준 로컬 임시 경로에서 같은 테스트를 다시 실행했다. 실제 모델 실행과 새 PC 셋업은 확인 범위 밖이다.

후속 독립 검토의 지적을 반영해 복사용 프롬프트에 BATON 자체 설치·확인과 프로젝트 쓰기 금지 경계를 추가했다. 공통 설치에서는 Orca 설정 화면의 경로를 확인하고 실제 worktree 확인은 프로젝트 작업 시작으로 넘긴다. 프로젝트 문서에는 승인된 값만 기록한다. 원격 배포 후보를 공개된 기반의 안내 커밋 하나로 준비하고, 내부 실행 식별자 및 이전 후보 이력은 게시하지 않는다.

### 재계획 판단

원인: 설치 경로를 안내하는 문장은 검토에서 통과했지만, 연기 응답·정책 승인·인계 읽기·Orca 디스크·진입 링크가 삭제되거나 바뀌어도 테스트가 일부 통과하는 문제가 반복됐다. 단계 진입표와 프롬프트·B·C를 각각 검사하도록 계약 테스트에 경계별 기준을 추가했다. 문서 동작은 다시 작성하지 않고, 검토 수정과 최종 Git 후보 확인을 묶어 배포 검증을 진행한다.

README 맨 위에 **빠르게 LLM으로 시작하기**를 두고, 짧은 설치 요청과 SETUP의 A·B·C 진입 링크를 제공한다. 파일 접근이 없는 채팅의 복사용 프롬프트와 Orca 작업 디스크 안내를 함께 연결한다. README의 SETUP 앵커 5개, 문서 테스트 4개, `f429e7e` 기준 SDD 정적 검사, `git diff --check`를 통과했다.

사용자 요청에 따라 보호된 `main`으로 보낼 PR의 시작점을 `f429e7e`로 확인하고, 배포용 `codex/release`를 해당 기준까지 fast-forward한 뒤 README와 이 증거 기록만 공개 후보에 포함한다. 이전 배포용 원격 끝점은 이미 `main`에 병합된 `73082e6`이며, 다른 개발·설치 초안·릴리스 준비 브랜치의 미게시 커밋은 포함하지 않는다. GitHub의 필수 검증을 통과한 동일 후보만 병합한다.

배포 후보에서 문서·CI 설정 회귀 25개, README 앵커 5개, `f429e7e` 기준 SDD 정적 검사, `git diff --check`를 통과했다. 공개 대상 변경은 설치 진입점 설명과 이 기록이다. 모델 호출 0.

## 팀 소개 README 배포 검증

팀 소개 초안은 채팅 세션, 코디네이터, 워커, 검증의 흐름과 단계별 검사·증거를 설명한다. P0 확인, 로컬 API 보관소, 세션·PC 인계, 후속 계획을 함께 안내한다. Mermaid 파서로 그래프 네 개의 구문을 확인했다. 배포 브랜치 `bb34449`의 실제 GitHub README에서 전체 흐름과 V1·V2·V3가 모두 렌더링됐다. V1을 열면 나머지 두 단계가 닫혀 있고, V2와 V3를 차례로 열면 직전 단계가 자동으로 닫혔다. V2와 V3는 키보드 Enter로 확인했다.

사용자가 요청한 V3 실행 시간 안내를 `SETUP.md`의 프로젝트 연결 단계에 추가한다. 새 프로젝트 기본값을 추천할 때는 최적화 전 V3 이상을 권장하지 않으며, 기존 필수 검증에는 해당 정책을 적용한다. README와 SETUP에서 일반 검증 V1·V2·V3와 별도로 통합 증거를 대조하는 읽기 전용 V4 shadow를 설명한다.

`main` 병합 후보에는 해당 README, SETUP 안내 한 문단과 이 검증 기록을 포함한다. `128c654` 기준 SDD 정적 검사와 문서·CI 회귀 25개를 통과했다. 원격 PR의 필수 검사와 병합 결과는 GitHub에서 확인한다. 모델 호출 0.

## Orca 작업 폴더를 한곳에 모으는 안내

2026-12-29 사용자 요청으로 처음 쓰는 사용자에게 작업 폴더 경로를 정하도록 알리는 안내를 보완한다. 작성자는 Claude, 기준은 `f2882f1`이다. 드라이브 여유 공간 확인과 Workspace directory 설정 안내는 이미 있었다. 여기에 프로젝트 원본 밖의 한 폴더를 여러 프로젝트가 함께 쓰는 권장과 이유, 프로젝트별 위치가 전체 설정보다 우선한다는 점, BATON이 Orca를 거치지 않고 만드는 격리 작업 폴더에는 이 설정이 적용되지 않는다는 점을 보탠다. AC-01 범위의 안내 보완이며 정책과 승인 경계는 바꾸지 않는다.

Orca 1.4.322 Windows에서 전체 설정을 그대로 둔 채 프로젝트 두 개의 `worktreeBasePath`를 지정하고 worktree를 하나씩 만들었다. 둘 다 지정한 폴더 아래 `<프로젝트>\<작업 이름>`에 생겼고 기존 worktree 목록과 경로는 바뀌지 않았다. BATON의 격리 경로는 `src/baton/git_lifecycle.py`와 `src/baton/isolation.py`에서 확인했다. 전체 설정 화면은 이번에 열어 보지 않았다.

검사: 새 문구 검사는 문서를 고치기 전에 실패하고 고친 뒤 통과했다. `f2882f1` 기준 SDD 정적 검사와 `git diff --check`를 통과했다. 이 검사 기록을 더하기 직전 내용으로 `scripts/run_tests_fast.py`를 실행해 전체 912개에서 실패·오류·skip 0을 확인했다. 병렬 실행은 로컬 피드백이다. 공식 순차 V3, 독립 검토, 원격 CI는 미실행이며 게시하지 않았다. 모델 호출 0.

같은 요청의 재점검에서 README의 진입 표를 따라 B나 C로 바로 들어온 사용자는 작업 폴더를 정하라는 안내를 만나지 못하는 것을 확인했다. B에는 첫 worktree의 경로를 확인하고 고른 적이 없으면 먼저 정하는 문장을, C에는 새 PC에서 위치를 다시 고르는 문장을 넣고 둘 다 A의 해당 절로 연결했다. README의 한 줄 안내에도 프로젝트 밖 한 곳에 모으는 권장을 더했다. 하위 폴더 이름은 Orca 표시 이름이 아니라 저장소 폴더 이름이므로 표기를 고쳤고, 위 검증 표의 긴 Windows 경로 실패를 근거로 짧은 경로를 권한다.

재점검 검사: 새 문구 검사는 고치기 전에 실패하고 고친 뒤 통과했다. 이 기록을 더하기 직전 내용으로 `scripts/run_tests_fast.py` 912개에서 실패·오류·skip 0을 확인했고, `f2882f1` 기준 SDD 정적 검사, `git diff --check`, `scripts/qualify_flow_package.py`(설치된 두 안내 문서가 원본과 일치)를 통과했다. 공식 순차 V3, 독립 검토, 원격 CI는 미실행이며 게시하지 않았다. 모델 호출 0.

2026-12-29 사용자 요청으로 다시 확인하면서, 저장소를 열 수 없는 채팅에 복사하는 설치 프롬프트에만 짧은 경로 권장이 빠진 것을 찾아 채웠다. 새 문구 검사는 고치기 전에 실패하고 고친 뒤 통과했다. 이 기록을 더하기 직전 내용으로 `scripts/run_tests_fast.py` 912개에서 실패·오류·skip 0을 확인했고, `f2882f1` 기준 SDD 정적 검사와 `scripts/qualify_flow_package.py`를 통과했다. 공식 순차 V3, 독립 검토, 원격 CI는 미실행이며 게시하지 않았다. 모델 호출 0.

2026-12-31 게시 준비: 위 세 커밋을 최신 `main`(`e4c5059`) 위로 옮겼고 충돌은 없었다. 원격에 없는 커밋은 이 세 개와 이 기록뿐이며 README·SETUP·이 Task·문서 테스트만 바꾼다. 비밀값과 개인 경로가 없음을 확인했다. 이 기록을 더하기 직전 내용으로 두 문서를 언급하는 테스트 모듈 11개(332개 테스트), `e4c5059` 기준 SDD 정적 검사, `scripts/qualify_flow_package.py`를 통과했다. 이 기준에서 전체 테스트는 로컬로 실행하지 않았고 PR의 Windows CI에서 확인한다. 독립 검토는 미실행. 모델 호출 0.
