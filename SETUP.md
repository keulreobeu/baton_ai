# BATON 프로젝트 시작하기

BATON을 클론했다면 AI에서 저장소 폴더를 열고 **“설치해줘”**라고 요청한다. AI는 저장소 지침에 따라 아래 설치 절차를 읽고 진행한다. 저장소 파일에 접근할 수 없는 채팅에서는 아래 프롬프트를 그대로 복사한다. 프롬프트는 첨부 없이도 시작할 수 있으며 BATON 프로젝트 설정까지 진행하려면 이 파일도 함께 제공한다.

파일·터미널에 접근할 수 있는 로컬 AI 세션을 사용한다. 그런 세션이 아직 없는 새 PC에서는 선택한 AI의 공식 App 또는 CLI를 먼저 설치하거나, 채팅에서 공식 설치 안내를 받아 사용자가 첫 설치를 진행한다.

| 요청 | 시작 위치 |
|---|---|
| “BATON 설치해줘”, “새 PC 환경 잡아줘” | [A. 최초 설치 및 환경 구성](#a-최초-설치-및-환경-구성) |
| “이 프로젝트에 BATON 연결해줘” | [B. 프로젝트 시작 및 BATON 연결](#b-프로젝트-시작-및-baton-연결) |
| “기존 프로젝트 재개해줘”, “새 PC에서 이 프로젝트 이어서 해줘” | [C. 기존 프로젝트 재개 및 PC 이동](#c-기존-프로젝트-재개-및-pc-이동) |

선택 UI가 있는 호스트에서는 복수 선택이나 단일 선택을 제공한다. 없으면 채팅에서 번호로 답할 수 있게 한다. 이미 승인한 범위의 명령은 다시 묻지 않고 진행한다.

## 새 PC 설치 프롬프트

```text
이 Windows PC에 AI 개발 환경을 구성해 줘. 아래 순서대로 진행하고, 설치나 설정 변경 전에 내가 선택할 수 있게 해 줘.
프로젝트를 명시적으로 연결하기 전에는 프로젝트 파일이나 정책을 바꾸거나 새 worktree를 만들지 마.

1. 먼저 사용할 AI를 체크리스트로 물어봐. Claude Code, Codex, Antigravity 중 여러 개를 고르거나 BATON만 설치할 수 있게 해 줘. 이전 선택이 확인되면 보여 주고 재사용해. 선택 UI가 없다면 채팅에서 번호로 답할 수 있게 해 줘. 로컬 파일이나 터미널에 접근할 수 없다면, 내가 첫 AI를 직접 설치할 수 있도록 공식 링크와 순서를 안내해 줘.

2. 선택한 AI의 앱에서 시작하는 방법을 알려 주고, 해당 AI CLI와 GitHub 작업에 필요한 Git·GitHub CLI(gh)의 설치 여부, 경로, 버전을 확인해 줘. 이미 있는 도구는 재사용해. Orca는 권장 선택 항목으로 보여 줘. 여러 공급자의 CLI와 지원되는 새 채팅을 한 창에서 열고 작업 상태를 비교할 수 있어, 터미널 창을 오가거나 공급자별 데스크톱 앱을 따로 띄우는 부담을 줄인다고 설명해 줘. Orca를 고르면 드라이브별 여유 공간을 먼저 확인하고, 앱 설치 위치와 별도로 작업 폴더를 둘 드라이브와 경로를 내가 선택하게 해 줘. 작업 폴더는 프로젝트 폴더 안이 아니라 여러 프로젝트의 작업을 함께 모을 별도 폴더 한 곳으로 권장해 줘. Windows에서는 경로가 길면 빌드나 테스트가 실패할 수 있으니 짧은 경로로 제안해 줘. C: 공간이 적은 SSAFY PC에서는 여유 있는 별도 드라이브(예: D:가 있으면 D:\Orca\workspaces)를 권장해 줘. 첫 작업을 만들기 전에 Orca의 Workspace directory 설정에서 내가 고른 경로를 확인해 줘.

3. BATON만 설치하는 경우에도 Python 3.11 이상과 사용할 가상환경을 확인해 줘. 신뢰한 BATON 배포본 또는 내가 지정한 checkout에서 선택한 Python으로 BATON을 설치하거나 재사용하고, 같은 Python으로 `python -m baton --help`와 설치 경로를 확인해 줘. 설치 후보의 용도, 공식 출처, 필수 의존성, 변경 범위를 먼저 보여 주고 내가 승인한 항목만 설치해. 패키지 관리자의 무결성 검사나 신뢰할 수 있는 서명·검토된 해시를 사용하고, 검증할 수 없는 다운로드는 공식 수동 설치로 안내해 줘. 설치 후 실제 실행 경로와 버전을 확인해 줘. Windows에서 배포본을 쓰면 BATON 저장소의 scripts/install-baton.ps1이 파일 확인과 설치, 업데이트를 한 번에 하니 그것을 먼저 제안해 줘.

4. 선택한 AI와 GitHub CLI의 로그인 상태를 확인해 줘. AI는 구독 로그인만 사용해. 로그인이 필요하면 공식 로그인 창이나 터미널을 열어 내가 직접 완료할 수 있게 하고, 그 뒤 상태를 다시 확인해 줘. 계정 이메일, 토큰, 인증 출력 원문은 보여 주거나 저장하지 마.

5. 선택한 도구에 맞는 스킬 후보를 보여 줘. BATON의 baton-flow, Orca 스킬, 오픈소스 스킬을 필요에 따라 제안하고, 각 항목에 용도, 지원 AI, 설치 위치, 버전 또는 커밋, 공식 링크를 적어 줘. 내가 승인한 사용자 범위 스킬만 설치하고, 프로젝트 경로가 필요한 스킬은 프로젝트 연결 단계로 넘겨 줘. 기존 스킬과 설정을 보존하고, 파일 검증과 AI의 스킬 발견을 구분해 줘.

6. 설치·재사용한 도구, 로그인 상태, 스킬, 확인된 기능과 남은 문제를 요약해 줘. BATON을 쓸 프로젝트 폴더가 정해져 있으면 내가 터미널에서 `baton setup`을 직접 실행하게 안내하고, 끝나면 `baton setup --check`로 남은 것을 확인해 줘. 아직 프로젝트가 연결되지 않았다면 지금 연결할지 나중에 할지 한 번 물어봐. 나중에 연결한다고 답하면 설치를 완료하고 끝내 줘. 지금 연결한다고 답한 경우에만 SETUP.md의 프로젝트 연결 단계로 넘어가 줘. 이미 연결한 프로젝트는 설정을 재사용해. 실제 모델 호출과 워커 실행은 별도 승인 뒤에 해 줘.
```

## A. 최초 설치 및 환경 구성

### 읽기 전용으로 현재 환경 확인

SETUP.md만 첨부된 새 PC에서도 탐색·공급자 선택·설치 계획을 시작할 수 있다. 명령을 실행하기 전에 BATON 문서의 출처를 확인한다. 전달본을 확인해야 하면 신뢰한 checkout 또는 승인받아 설치한 wheel의 SETUP.md와 SHA-256을 대조한다. 복사 방식 때문에 바이트가 다르면 원본 revision 또는 wheel을 확인한다.

운영체제·셸, Git, Python 버전과 가상환경, BATON import 경로, 기존 CLI·Orca·스킬 상태를 조사한다. 프로젝트 폴더를 열어 둔 경우 그 저장소의 안전·승인 규칙을 적용하고, 프로젝트 루트와 BATON 설치 위치를 구분한다. 폴더를 열었다는 이유로 BATON 연결을 시작하지 않는다.

Windows에서는 `Get-Command git,python,baton,gh,codex,claude,agy,orca -All -ErrorAction SilentlyContinue`로 경로를 살핀다. 이미 설치했는데 현재 셸에서 명령이 안 보이면 새 터미널에서 다시 확인하고 설치 위치와 사용자 PATH를 대조한다. 같은 이름의 실행 파일이 여러 개면 실행할 경로를 확인한다. BATON Python 환경은 `python -c "import sys, baton; print(sys.executable); print(baton.__file__)"`로 확인한다. Python은 3.11 이상이 필요하며 기본 의존성은 표준 라이브러리다. 프로젝트의 기존 가상환경이나 다른 checkout의 editable 설치가 잘못 연결됐으면 먼저 대상 위치를 고른다.

### Windows 설치 스크립트와 첫 설정 안내

배포본은 아래 두 명령으로 설치하고 설정한다. 두 명령 모두 다시 실행하면 이미 된 것은 그대로 두고 남은 것만 한다.

1. **설치와 업데이트**: [install-baton.ps1](https://github.com/keulreobeu/baton_ai/blob/main/scripts/install-baton.ps1)을 내려받아 내용을 확인하고 실행한다. 릴리스의 wheel과 `SHA256SUMS`를 받아 해시가 같을 때만 사용자 폴더의 `baton-app`에 설치한다. PATH에는 물어본 뒤 `baton`만 더한다. 해시 확인은 내려받다 깨지거나 바뀐 파일을 걸러 내며, 릴리스 자체가 믿을 만한지는 확인하지 못한다. 다른 폴더는 `-Destination`, 특정 버전은 `-Version`으로 정한다. 업데이트한 뒤에는 BATON을 쓰는 프로젝트마다 `baton skills update`를 한 번 실행한다(아래 "새 버전으로 업데이트").

   ```powershell
   Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/keulreobeu/baton_ai/main/scripts/install-baton.ps1 -OutFile install-baton.ps1
   powershell -ExecutionPolicy Bypass -File .\install-baton.ps1
   ```

2. **첫 설정**: BATON을 쓸 프로젝트 폴더의 터미널에서 **사용자가 직접** `baton setup`을 실행한다. Git 이름, AI 로그인, 설치된 스킬 승인, 테스트의 쓰기 제한을 확인하고, AI마다 요금제와 과금 조건을 물어 이 PC의 `.local_runtime/routing-support.md`에 적는다. 로그인은 사용자가 다른 창에서 하고, 스킬은 목록을 보고 직접 답해야 승인된다.

AI는 `baton setup --check`로 상태만 본다. 아무것도 바꾸지 않고 JSON으로 `할 일`(`todo`)과 `선택`(`optional`)을 알려 준다. `baton setup`을 대신 실행하거나 사용자의 답을 대신 넣지 않는다. `todo`가 남으면 무엇을 해야 하는지 사용자에게 알리고, 끝난 뒤 다시 확인한다. AI 자동 선택을 쓸 때만 [로컬 모델 목록 갱신](https://github.com/keulreobeu/baton_ai/blob/main/skills/baton-flow/references/model-routing.md#로컬-모델-목록-갱신)을 따라 확인한 모델을 같은 파일의 `[[models]]`에 더한다. `[hosts.*]`는 사용자가 답한 내용이므로 고치지 않는다.

`baton setup`은 0.3.0부터 있다. 이전 버전이면 먼저 업데이트한다. 업데이트하지 않으면 아래 절차로 하나씩 확인한다.

### 공급자 선택과 설치 승인

저장된 공급자 선택을 재사용한다. 신규 선택은 **Codex / Claude Code / Antigravity** 중 복수 선택을 지원하고 BATON만 설치하는 경로도 보여 준다. Google 개인 사용자 신규 설치 대상은 Antigravity CLI이며 App은 선택 사항이다. 기존 Gemini CLI 환경은 이전 가능성을 확인하고 사용자의 파일을 보존한다.

BATON과 선택한 공급자에 공통으로 필요한 도구만 제안한다. 프로젝트 기능이 있어야 필요 여부를 판단할 도구와 설정은 B로 넘긴다. 각 항목의 **현재 상태, 필요한 이유, 쓸 수 있게 되는 기능, 설치·활성화·권한 변경 내용**을 한 번에 보여 준다. 기존 설치 재사용, 선택 도구 제외가 가능해야 한다. 신규 설치·업데이트, 주요 기능 활성화와 권한·비용 변경은 사용자 승인을 받는다. 사용자가 거절하면 기존 대체 수단과 제한되는 기능을 알려 준다. 같은 승인 범위 안의 명령마다 재질문할 필요는 없다.

| 대상 | 선택 기준과 확인 방법 |
|---|---|
| BATON·공통 도구 | 대상 가상환경에서 Python 3.11 이상과 `python -m baton --help`를 확인한다. 필요할 때만 신뢰된 배포본을 선택한 Python으로 설치한다. BATON 자체 개발 환경을 요청한 경우에만 `scripts/setup-environment.ps1` → `. ./scripts/enter-environment.ps1` 순서로 그 checkout 전용 환경을 선택한다. GitHub CLI는 사용자가 Issue·PR·CI 작업을 할 때 제안하고, 프로젝트별 도구는 B에서 결정한다. |
| Orca | 권장하는 선택 항목이다. 여러 공급자의 AI를 함께 쓸 때 작업 진행 상황을 한곳에서 더 쉽게 확인할 수 있다. 사용자가 선택한 경우에만 설치한다. 공급자 간 통합 배정 또는 BATON의 Orca 감독형 실행을 선택하면 `orca status --json`, `orca agent installed --json`과 `baton runtime doctor`에서 실제 호스트·공급자·연동 상태를 확인한다. |
| 개발 스킬 | 감독형 BATON에는 baton-flow, Orca에는 orca-cli·orchestration, GUI가 필요할 때만 orca-computer-use를 확인한다. gstack·Superpowers·Spec Kit은 필요한 묶음 단위로 고른다. 기존 프로젝트의 lock/revision과 설치 출처를 우선한다. 예컨대 BATON의 gstack 고정값은 checkout의 `docs/development-skills.md`에서 확인한다. |

공급자별 기본 앱과 터미널에서 여러 CLI를 따로 열면 작업 상태를 확인하거나 응답할 때 창을 오가게 된다. Orca에서는 프로젝트의 AI 세션을 한 창에 모아 탭이나 분할 화면으로 볼 수 있다. 지원되는 AI의 새 대화도 Orca 안에서 시작할 수 있어 각 공급자의 데스크톱 앱을 따로 띄우는 데 드는 창 관리와 앱 실행 부담을 줄일 수 있다. [Orca Chat UI와 터미널](https://github.com/stablyai/orca/blob/main/docs/site/content/docs/agents/native-chat.mdx) · [Orca 작업 화면](https://github.com/stablyai/orca/blob/main/docs/site/content/docs/first-session.mdx)

### Orca 작업 폴더의 디스크 선택

Orca를 선택한 경우 설치 계획에 작업 폴더 위치를 포함한다. Windows에서 `Get-PSDrive -PSProvider FileSystem`으로 로컬 드라이브와 여유 공간을 확인해 보여 준 뒤, 사용자가 드라이브와 절대 경로를 고르게 한다. 프로젝트마다 여러 worktree와 빌드 산출물이 쌓일 수 있으므로 여유가 넉넉한 드라이브를 권장한다. SSAFY PC처럼 C:의 여유가 적으면 여유 있는 별도 드라이브를 제안한다. D:가 있는 경우 `D:\Orca\workspaces`는 예시 경로다.

작업 폴더는 **프로젝트 원본 폴더 밖의 한 곳**으로 정하고 여러 프로젝트가 함께 쓰도록 권장한다. Orca 기본 설정에서는 그 아래에 `<저장소 폴더 이름>\<작업 이름>`으로 나뉘어 생긴다. 프로젝트 폴더 안에 두면 검색에 같은 파일이 여러 벌 나오고 다른 브랜치의 지침이 섞일 수 있다. Windows에서는 경로가 길면 빌드나 테스트가 실패할 수 있으므로 짧은 경로를 고른다.

Orca 설치 후 첫 worktree를 만들기 전에 **Settings → General → Workspace → Workspace directory**에서 선택한 경로를 설정하고 화면에 표시되는 경로를 확인한다. 설치한 버전에서 메뉴를 찾을 수 없으면 해당 버전의 설정 화면에서 확인한다. 실제 폴더가 선택한 드라이브에 생기는지는 사용자가 프로젝트 연결 후 worktree를 처음 만들 때 확인한다. 원본 저장소와 기존 worktree 이동은 사용자가 별도로 요청했을 때 다룬다. [Orca 작업 폴더 설정 안내](https://github.com/stablyai/orca/issues/39545) · [Orca worktree 문서](https://orca.dev/docs/model/worktrees)

이미 Orca를 쓰던 PC에서는 프로젝트별로 정한 위치가 위의 전체 설정보다 우선한다. `orca project setups --json`의 `worktreeBasePath`로 확인하고, 사용자가 승인한 프로젝트만 `orca project setup-update --setup <id> --worktree-base-path <경로> --json`으로 바꾼 뒤 다시 읽어 확인한다(Orca 1.4.322 Windows에서 확인). 바꾼 위치는 그 뒤에 만드는 worktree부터 적용된다. BATON이 Orca를 거치지 않고 만드는 격리 작업 폴더는 이 설정과 관계없이 프로젝트의 `.local_runtime` 아래에 생긴다.

### 승인된 환경 구성

승인한 범위 안에서 기존 공급자 CLI·Orca·프로젝트 도구의 공식 설치 방법을 사용한다. 모델은 구독 로그인만 사용한다. 인증 상태와 구독 인증 방식은 선택한 CLI가 지원하는 로컬 정보로 각각 확인한다. 로그인이나 인증 방식 확인이 필요하면 사용자에게 넘긴다. 계정 이메일·토큰·인증 출력 원문은 표시·저장하지 않는다. 실모델 실행, 권한 확대, 게시, 유료 옵션은 설치 승인에 포함되지 않는다.

CLI 실행 전에 설치 위치와 실제로 선택될 실행 파일을 확인한다. 다운로드한 실행 파일이나 스크립트는 패키지 관리자의 검증 경로 또는 확인된 게시자 서명·사전 검토한 해시를 사용한다. 확인할 수 없는 원격 설치 스크립트는 공식 수동 설치 링크로 안내한다. 외부 스킬은 설명·출처·설치 범위를 먼저 보여 주고, 승인받은 revision 또는 버전을 사용한다. 파일 무결성, 호스트 발견, 스킬 실행을 각각 기록한다.

| 선택 기능 | AI가 확인·적용할 절차 |
|---|---|
| Codex 네이티브 멀티 에이전트 | 설치한 CLI에서 `codex --version`, `codex features list`로 상태를 확인한다. 이 PC의 0.179.0에서는 `multi_agent_v2`가 꺼져 있었고 이전 `multi_agent`는 deprecated였다. 지원 버전에서는 세션 전용 `codex --enable multi_agent_v2`로 확인할 수 있다. 영구 변경은 해당 키와 적용 범위를 확인하고 사용자 승인을 받은 뒤 `codex features enable multi_agent_v2`로 적용한다. Windows에서 PowerShell 래퍼가 차단되면 설치된 `codex.cmd`를 확인한다. 새 세션의 기능 노출과 실제 사용을 각각 확인한다. |
| Claude Code 하위 에이전트 | 일반적인 구현·검증 분담에는 기본 하위 에이전트를 사용한다. 공유 Task 목록과 워커 간 직접 메시지가 필요할 때 실험 기능인 Agent Teams를 별도로 제안한다. 선택한 클라이언트에서 기능 지원을 확인하고 승인한 범위에만 설정을 적용한다. [Claude 하위 에이전트](https://code.claude.com/docs/en/sub-agents) · [Claude Agent Teams](https://code.claude.com/docs/en/agent-teams) |
| Antigravity | 공식 설치 문서와 설치 버전 도움말에서 CLI/App 및 구독 로그인 경로를 확인한다. 해당 계정·호스트가 제공하는 하위 에이전트 기능을 확인한다. Orca 연동을 선택했다면 Orca 공급자 목록과 BATON 어댑터를 각각 확인한다. [Antigravity](https://antigravity.google/docs/) · [Gemini CLI 전환](https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/) |
| 스킬 등록 | 공급자별 기존 등록·활성·로딩 상태를 확인한다. 공통 환경에서는 호스트가 지원하는 사용자 범위 스킬 중 승인 항목만 설치한다. `baton-flow`처럼 프로젝트 경로가 필요한 스킬은 프로젝트 연결 단계에서 처리한다. 스킬 충돌 시 사용자 수정본을 보존한다. |

Orca의 Worker 자동 해제, 배정·권한 요청과 모델/effort 전달, 동시 Task 수, 중첩 Worker 깊이, 네이티브 하위 에이전트 수는 별도 설정이다. 관측 가능한 항목만 기록한다. Fast, sandbox, MCP, hook, plugin, 세션 재개 등은 현재 설정을 재사용하고 비용·실행 권한이 달라질 때만 선택을 묻는다. 같은 파일의 동시 작성과 작성자의 자기 독립 검토를 피한다. 스킬 설치나 팀 기능 활성화만으로 새 리뷰·테스트 의무 또는 실제 Worker 호출이 생기지 않는다.

### 새 버전으로 업데이트

설정과 작업 기록은 프로젝트의 `.local_runtime`과 사용자 폴더에 있어 업데이트해도 남는다. 실행 중인 `baton worker`, 관제 화면, 채팅 기록 화면을 먼저 끈다. `install-baton.ps1`로 설치했으면 그 스크립트를 다시 실행하고, 직접 만든 가상환경이면 거기서 `python -m pip install --upgrade <새 wheel>`을 실행한다. 그 뒤 BATON을 쓰는 프로젝트마다 `baton skills update`를 한 번 실행해 이전 버전의 `baton-flow` 스킬을 새것으로 바꾸고, 스킬을 Git에 올린 프로젝트는 바뀐 파일을 커밋한다. `skill_conflict`가 나오면 사용자가 고친 스킬이므로 그대로 두고 어떻게 할지 묻는다.

### 설치 완료 또는 프로젝트 연결

최초 설치와 반복 설치 모두 같은 경로·버전·인증·선택 기능 확인을 실행하고 [결과를 보고한다](#결과-전달). 정상 설치된 도구는 재사용하고, 필요한 변경만 제안한다. 설치만 진행할 때에는 개발 프리셋과 다섯 정책값을 묻지 않는다. 프로젝트 파일 쓰기와 새 worktree 생성은 프로젝트 연결 또는 사용자가 명시한 프로젝트 작업에 속한다.

프로젝트가 아직 연결되지 않았다면 **지금 연결 / 나중에 연결**을 한 번 제시한다. 나중에 연결을 고르면 설치 결과로 끝낸다. 이미 연결된 프로젝트는 연결 상태를 알려 주고 기존 선택을 다시 묻지 않는다. 지금 연결을 고르거나 사용자가 명시적으로 연결을 요청했을 때만 B로 진행한다.

## B. 프로젝트 시작 및 BATON 연결

대상 프로젝트 루트를 정하고 목표, 기존 파일과 규칙, 팀 규모, 자동화 필요도, 변경 위험을 파악한다. 읽어서 알 수 있는 정보는 재질문하지 않는다. 필요한 도구에 차이가 있을 때만 A의 확인·승인 절차를 사용한다. 이미 연결한 프로젝트를 재개할 때는 C로 진행한다.

### 프로젝트 도구와 워커 확인

프로젝트 범위에 필요한 스킬의 용도·출처·위치를 보여 주고 승인받는다. 승인된 `baton-flow` 등록은 신뢰한 BATON checkout 또는 wheel의 `share/baton`에서 `python scripts/install_flow_skill.py --host codex --destination <프로젝트-루트>`를 사용한다. `--host`는 `codex`, `claude`, `antigravity` 중 대상과 맞추며 충돌하면 기존 파일을 보존한다.

호스트의 기본 하위 에이전트를 쓸 때는 **현재 AI 세션을 코디네이터로 두고 구현·검증 워커를 직접 배정**한다. 사용 중인 앱 또는 CLI와 계정에서 기능을 확인한다. 코디네이터를 하위 에이전트로 두고 그 아래 다시 배정하려면 호스트의 중첩 깊이와 권한을 추가로 확인한다. 지원이 확인되지 않으면 현재 세션에서 직접 배정하거나 별도 세션으로 검토한다. [Codex 하위 에이전트](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Antigravity 하위 에이전트](https://antigravity.google/docs/subagents/)

사용자가 실제 워커 시험을 승인하면 임시 폴더에서 구현 워커에 작은 함수 작성을 맡기고, 별도 검증 워커에 반환된 코드와 테스트 입력을 전달한다. 최종 답변과 함께 두 워커의 배정·완료 및 결과 수신 이벤트를 확인한다. 계정 로그인과 모델 할당량은 별도다. Antigravity가 `Individual quota reached`로 중단하면 부분 배정과 완료를 구분하고, 모델 그룹의 [할당량 갱신 시각](https://antigravity.google/docs/cli/commands/usage/)을 확인해 검증을 보류한다. CLI 재설치나 Orca 추가는 이 오류의 해결 단계에 포함하지 않는다.

구현 워커는 쓰기 범위와 기준 SHA를 받는다. 여러 작성자가 동시에 작업하면 별도 worktree와 파일 범위를 정한다. Orca로 worktree를 처음 만들면 경로가 [A에서 고른 작업 폴더](#orca-작업-폴더의-디스크-선택) 아래인지 확인한다. 아직 고르지 않았으면 만들기 전에 같은 절에 따라 정한다. 검증 워커에는 구현을 마친 후보 SHA의 스냅샷, 수락 기준과 검증 명령을 전달한다. 소스 수정 권한은 검증 역할에 주지 않는다. 코디네이터는 검토 결과가 후보 SHA와 일치하는지 확인하고, 중단 시 이어갈 위치를 기존 Task에 기록한다. Independent는 프로젝트 정책이 허용하면 같은 공급자의 별도 검토 실행으로 구성할 수 있다. Cross는 다른 공급자 검토가 필요하다.

Claude·Codex·Antigravity는 Task의 `execution`에 `providers`나 `routing`을 적으면 Orca 없이 BATON이 구독 로그인 CLI로 실행한다([공급자 순서](https://github.com/keulreobeu/baton_ai/blob/main/README.md#여러-공급자로-이어서-실행-provider-001)). `execution.runtime=orca`로 정한 감독형 배정에만 Orca가 필요하다. doctor의 guide_detected는 실제 호출 검증과 구분한다.

호스트의 하위 에이전트는 그 호스트가 배정한다. BATON의 감독형 Task를 선택했다면 지원되는 runtime과 기존 승인·증거·완료 절차를 따른다. 여러 AI를 독립된 세션으로 쓰는 경우에도 같은 구분을 적용한다.

### 프로젝트 정책 선택과 기록

구성한 환경에서 핵심 경로가 막히면 이유와 사용할 수 있는 범위를 알린다. 저장된 정책이 있으면 재사용한다. 새로 연결할 프로젝트에 정책이 없거나 사용자가 변경을 요청했다면, 프로젝트에서 확인한 근거로 추천과 적용 한계를 설명하고 아래 여섯 가지를 보여 준다.

1. 자율 개발 — 개발 절차를 AI에 위임
2. 기본 개발 — 통합 브랜치 반영 전 품질 확인
3. 경량 SDD — 요구사항·작업 상태와 기본 로드맵 관리
4. 관리형 SDD — 장기 작업의 의존성·차단·재개와 로드맵 관리
5. 정식 SDD — 기존 승인 계약 적용
6. 상세 설정 — Roadmap·SDD·Review·Validation·Checker를 각각 선택

선택한 프리셋의 실제 **Roadmap·SDD·Review·Validation·Checker** 다섯 값을 보여 주고 승인받은 값만 기록한다. 일치하는 배포본의 [프리셋·독립 정책·로드맵 대화](docs/setup-policies.md)를 참조한다. 상세표나 정식 SDD의 승인 계약을 확인할 수 없으면 해당 정책의 적용을 보류한다. 기존 필수 CI·검토·브랜치 보호는 유지한다.

Validation 정책은 **Auto·Merge·Task·Full** 중에서 고른다. BATON의 **V1·V2·V3**는 실제 검증 단계이며, **V4 shadow**는 기존 V3와 독립 검토 증거를 통합 후보와 대조하는 읽기 전용 관측이다. 새 프로젝트에는 **V3 이상을 기본으로 권장하지 않는다**. V3 전체 검증은 실행 시간 최적화가 더 필요해 오래 걸릴 수 있다. 프로젝트 정책이나 변경 위험에 따라 V3가 필수인 경우에는 그 요건을 적용한다.

프로젝트가 관리하는 기존 Markdown이나 정책 문서 한 곳에 **승인된 다섯 정책값과 정본 경로**를 기록한다. 공급자·Orca·스킬·고정 revision 같은 프로젝트 요구는 사용자가 그 범위를 별도로 승인한 경우에만 기록한다. 적합한 문서가 없으면 예를 들어 `.baton/project.md` 한 곳을 사용할 수 있다. 프로젝트 공통 지침에 그 문서를 읽을 상대 경로를 연결한다. 다음 신규 Task를 여는 에이전트가 실제로 그 정본을 열고 다섯 값과 기존 계약을 확인하도록 한다. 기존 Task는 시작 당시 증거·승인 조건을 유지한다. `tooling/baton-project.json`은 context_roots/source_roots 전용이다.

기존 파일을 읽고 필요한 차이만 합친다. 같은 선택을 다시 적용하면 diff 0이어야 한다. 중단 후에는 저장한 값과 실제 지침 참조를 다시 읽고 누락된 연결만 보충한다. 사용자 편집·중복·권한·작성자 경합이 있으면 해당 쓰기를 보류하고 차이를 제시한다. Codex의 AGENTS.override.md 등 지침 우선순위, Claude의 CLAUDE.md import, Antigravity의 실제 버전별 규칙을 확인한다. 자동 로딩이 확인되지 않으면 신규 Task에서 정본을 명시적으로 열고 로딩 상태를 미확인으로 보고한다.

## C. 기존 프로젝트 재개 및 PC 이동

현재 프로젝트의 정책 정본, `HANDOFF` 재개 요약, 관련 Task를 먼저 읽고 저장된 설정과 작업 상태를 재사용한다. 다른 프로젝트의 정책을 복사하지 않는다. 정책 변경 필요를 확인했거나 사용자가 재설정을 요청한 경우에만 B의 해당 선택을 다시 묻는다.

새 PC에서는 요구 환경을 보존하고 로컬 실행 파일·venv·설치 버전·활성 상태·연동·인증을 재탐지한다. Orca를 쓰면 작업 폴더 위치도 새 PC의 드라이브에 맞춰 [다시 고른다](#orca-작업-폴더의-디스크-선택). 로컬 관측이 필요하면 사용자 로컬 또는 기존 ignore 경로에만 둔다. 빠진 스킬, 이전 PC와 다른 Agent Teams/multi-agent 상태 등 차이를 제시하고 필요한 새 설치·활성화만 승인받는다. 사용자가 의도적으로 끈 기능은 그대로 둔다. 비밀·토큰·절대경로·full-access 권한·기존 실행 승인을 복사하지 않는다. 작업 중 파일이나 Worker lease 복구는 프로젝트의 기존 Handoff 절차에 따른다.

## 결과 전달

선택한 기능별로 **Supported**(지원 근거), **Installed**(로컬 설치), **Enabled**(유효 설정), **Verified**(확인한 동작과 범위), **Used**(실제 사용 근거)를 구분한다. 불명·실패·미실행은 그대로 기록한다. 설치나 로그인만으로 모델 실행 성공을 표시하지 않는다. BATON 자체 검증용 실모델·GMS 호출, Windows 등록·전원 동작, 원격 Git 쓰기는 기존 승인 경계를 따른다.

사용자에게 아래처럼 짧게 보고한다.

> **Ready / Partial / Blocked 중 하나** — 선택한 필수 환경 충족 / 일부 구성으로 사용 가능 / 핵심 조건 미충족.
> 사용 가능한 기능과 관측 근거 · 재사용하거나 구성한 항목 · 미검증·차단·다음 행동.

프로젝트를 연결하거나 연결 상태를 재개한 경우에는 활성 정책과 정본 위치도 함께 알려 준다. 설치만 완료한 경우에는 설치 결과와 프로젝트 연결 여부를 알려 준다.

## 라운지 준비

로컬 웹 라운지는 화면을 고치는 중이라 배포본에 들어 있지 않다. 사용자가 라운지를 고르면 BATON 저장소를 받아 `pip install -e`로 설치하고, [라운지 준비 문서](https://github.com/keulreobeu/baton_ai/blob/main/docs/lounge-setup.md)의 절차를 따른다. 배포본만 설치한 환경에서는 라운지를 제안하지 않는다.
