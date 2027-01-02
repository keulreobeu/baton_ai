# 첫 작업 따라 하기

Windows PowerShell에서 작은 Task 하나를 등록하고, 실행하고, 승인하는 순서입니다. Claude가 작성하고 Codex가 검토합니다. 커밋이 하나 이상 있는 자신의 Git 프로젝트에서 해 보세요. BATON 저장소 자체에는 더 엄격한 승인 조건이 있습니다. **`baton setup`이 있는 버전이면** 1번 대신 프로젝트의 최상위 폴더에서 그것을 실행하고, "준비가 끝났습니다"가 나오면 2번으로 넘어갑니다.

## 1. 설치와 구독 로그인 확인
[README의 실행 절](../../README.md#실행)대로 설치하고 가상환경을 켠 뒤, 프로젝트의 최상위 폴더에서 실행합니다.

```powershell
baton --help
baton providers
claude auth status
codex login status
```

`baton providers`에서 `claude`와 `codex`가 모두 `"available":true`이면 설치된 것입니다. 이 명령은 로그인까지 확인하지는 않습니다. 로그인은 뒤의 두 명령으로 확인합니다. **BATON은 구독 계정 로그인만 받고, API 키 로그인은 거절합니다.** Claude는 `"loggedIn": true`와 함께 `authMethod`가 `claude.ai` 또는 `oauth_token`이어야 하고, Codex는 `Logged in using ChatGPT`가 나와야 합니다. 다르게 나오면 `claude auth login`이나 `codex login`을 직접 실행해 구독 계정으로 로그인합니다. API 키로 로그인되어 있었다면 먼저 `claude auth logout`이나 `codex logout`을 실행합니다. 환경 변수 `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `CODEX_API_KEY`가 있어도 막히므로, 있다면 지우고 PowerShell을 새로 엽니다.
- 승인할 때 커밋하려면 Git 사용자 이름과 이메일도 필요합니다. `git config user.name`과 `git config user.email`을 실행해 값이 나오는지 봅니다. 비어 있으면 `git config --global user.name "이름"`과 `git config --global user.email "이메일"`로 설정합니다.

## 2. 요청 파일 쓰기
프로젝트의 최상위 폴더에 `task.json`을 만들고 아래 내용을 UTF-8로 저장합니다.

```json
{
  "task_id": "FIRST-TASK",
  "objective": "src/greeting.py에 이름을 받아 인사말을 돌려주는 greet 함수를 만들고, tests/test_greeting.py에 from greeting import greet로 불러오는 unittest 테스트를 추가한다.",
  "acceptance_criteria": ["AC1"],
  "scope": {"allowed_paths": ["src/greeting.py", "tests/test_greeting.py"]},
  "execution": {"providers": [{"provider": "claude"}], "review_providers": [{"provider": "codex"}], "assurance": "standard"},
  "validation": [{"argv": ["python", "-m", "unittest", "tests.test_greeting"], "acs": ["AC1"]}]
}
```

`allowed_paths`는 AI가 바꿀 수 있는 파일이고, `validation`은 BATON이 실행할 테스트입니다. `standard`는 테스트 뒤에 다른 AI의 검토를 받는다는 뜻입니다.

## 3. 등록하고 실행하기
```powershell
baton new-task --request task.json
baton run --task FIRST-TASK
baton inbox --task FIRST-TASK
```

- **`baton run`은 AI를 부르고 구독 사용량을 씁니다.** 테스트 실패나 검토 지적이 있으면 한 번의 실행에서 AI를 여러 번 부를 수 있습니다.
- 이 안내의 다른 `baton` 명령은 AI를 부르지 않습니다. `new-task`는 등록만 하고, `inbox`는 결과를 보여 주거나 답을 기록합니다.

## 4. 승인하거나 거절하기
승인함에서 `changed_files`(바뀐 파일), `checks`(테스트), `auto_review`(검토 결과)를 읽습니다. 검토의 `status`가 `passed`가 아니면 이유를 먼저 확인합니다. `answers`에 `approve`가 있으면 승인할 수 있습니다. 함께 나온 `token`을 넣고 아래 둘 중 하나만 실행합니다. `my-name`에는 영문, 숫자, `-`, `_`로 이름을 적습니다.

```powershell
baton inbox --task FIRST-TASK --answer approve --token 보여준-token --by my-name   # 승인
baton inbox --task FIRST-TASK --answer cancel --token 보여준-token --by my-name    # 거절
```

승인하면 BATON이 `codex/harness-`로 시작하는 이름의 브랜치에 변경을 커밋합니다. **병합이나 push는 절대 하지 않습니다.** 거절하면 Task가 취소되고 커밋하지 않습니다. 승인할 때 `git_identity_missing` 오류가 나면 1번처럼 Git 이름과 이메일을 설정하고 같은 승인 명령을 다시 실행합니다.

## 5. 커밋된 브랜치 찾기
승인 결과의 `commit`에 있는 `branch`가 브랜치 이름입니다. 같은 이름의 브랜치가 이미 있으면 뒤에 다른 글자가 붙으므로, 이름을 짐작하지 말고 이 값을 그대로 씁니다. 결과를 놓쳤다면 아래 첫 명령의 `result`에 있는 `branch`를 봅니다. 내용을 확인한 뒤 병합은 직접 합니다.

```powershell
baton status --task FIRST-TASK
git show --stat 보여준-branch
```

## 멈췄을 때
먼저 `baton inbox --task FIRST-TASK`에서 `state`, `reason`, `answers`를 확인합니다.

| 상태 | 뜻 | 할 일 |
|---|---|---|
| `FAILED` | 테스트 실패 등으로 끝났습니다 | `checks`를 보고 다시 시도합니다. 요청이 잘못됐다면 취소하고 새 `task_id`로 등록합니다(아래 설명) |
| `BLOCKED` | 설정, 권한, 작업 범위 등의 문제로 막혔습니다 | `reason`과 `provider_check`의 원인을 고친 뒤 다시 시도합니다 |
| `INTERRUPTED` | 시간 제한이나 Ctrl+C로 중단됐습니다 | 다른 실행이 없는지 확인하고 다시 시도합니다 |

`answers`에 `retry`가 있으면 아래처럼 다시 시도합니다. `retry`는 실행 대기로만 바꾸며, 이어지는 `baton run`이 AI를 다시 부릅니다.

```powershell
baton inbox --task FIRST-TASK --answer retry --token 보여준-token --by my-name
baton run --task FIRST-TASK
```

- 창이 닫혀 `answers`에 `recover`가 나오면 `retry` 대신 `recover`로 답한 뒤 `baton run`을 실행합니다.
- `execution_budget_exhausted`가 보이면 실행 횟수나 시간을 다 쓴 것입니다. `cancel`로 답하고 새로 등록합니다.
- 새로 등록할 때는 `task.json`의 `task_id`를 `FIRST-TASK-2`처럼 바꿉니다. 취소한 뒤에도 같은 이름으로 고친 요청을 등록하면 `task_id_conflict` 오류가 납니다. 그 뒤의 명령에도 `--task FIRST-TASK-2`처럼 새 이름을 씁니다. 브랜치 이름은 이때도 승인 결과의 `branch`에서 확인합니다.
