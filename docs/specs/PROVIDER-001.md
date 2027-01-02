# PROVIDER-001 — 세 공급자 직접 실행과 순차 전환

```toml
kind = "spec"
id = "PROVIDER-001"
status = "approved"
owner = "Claude Code"
revision = 2
approved_by = "사용자"
approved_at = "2026-12-29"
approval_ref = "2026-12-29 결정 '1단계 계약을 승인하고 구현을 시작할까요?'에서 사용자가 '세 공급자 모두 승인' 선택. revision 2(AC-04의 기본 주소)는 2027-01-02 결정 'Claude 앱에서도 BATON이 Claude를 쓰게 고칠까요?'에서 '고쳐서 PR 올리기' 선택"
```

로컬 Task 하나를 사용자의 구독 로그인으로 Claude Code, Codex, Antigravity가 이어서 수행한다.
사용자는 8개 항목의 1단계 계약을 승인했고, 아래 AC는 그 계약을 시험할 수 있게 풀어 쓴 것이다. 이 승인은 구현과 가짜 CLI 시험에 한한다. 실제 모델 첫 실행은 사용자의 Windows PC에서 따로 확인한다.
자동 교차 검토, 한도 대기 후 재개, 연구 모드, 정책 화면은 범위 밖이다.

## PROVIDER-001-REQ-01 공식 CLI와 좁은 권한

### PROVIDER-001-AC-01

Claude는 수정하지 않은 `claude`를 사용자 로그인으로 실행한다. 파일 도구(Read/Edit/Write/Glob/Grep)만 주고
셸과 MCP는 주지 않으며 프로젝트 설정을 불러오지 않는다. `--bare`, `--fallback-model`, 권한 우회 옵션을 쓰지 않는다.

### PROVIDER-001-AC-02

Antigravity는 수정하지 않은 `agy`를 터미널 샌드박스를 켠 편집 허용 모드로 실행한다. 일괄 자동 승인을 쓰지 않는다.
프롬프트는 표준 입력으로만 전달한다. 남은 한도를 조회하거나 표시하지 않는다.

### PROVIDER-001-AC-03

CLI가 끝난 결과를 명시하고 종료 코드가 0일 때만 실행 성공이다. 읽지 못한 출력, 취소·대기 상태, 결과 누락은 실패다.
Claude의 `session/weekly/Opus/Sonnet limit`과 `quota reached`는 한도 소진으로, 과부하 안내는 일시 제한으로 분류한다.

## PROVIDER-001-REQ-02 구독 외 과금 차단

### PROVIDER-001-AC-04

Claude·Codex는 실행 전에 API 키, 외부 base URL, 구독이 아닌 공급자 설정이 있으면 시작하지 않는다. 단독 Codex Task에도 같다.
Claude 데스크톱 앱은 모든 대화에 환경 변수 `ANTHROPIC_BASE_URL`을 Anthropic의 기본 주소로 넘긴다. 값이 `https://api.anthropic.com`과 정확히 같을 때만 막지 않는다.
이때도 BATON이 직접 시작하는 AI 프로세스에서는 그 변수를 제거하므로 주소를 정해 부르지 않는다. 다른 값, 빈 값, 사용자 설정 파일에 적은 주소와 나머지 변수는 지금처럼 막는다.
Antigravity는 API 키 환경 변수를 자식 프로세스에서 제거하고, 유료 크레딧·Gemini API·사용자 모델·Cloud 프로젝트 설정이
켜져 있으면 시작하지 않는다. 작업 폴더 밖 쓰기를 열거나 일괄 승인하거나 모델 목록을 넓히는 사용자 설정과,
Antigravity가 읽는 작업 폴더의 훅·MCP 설정도 막는다.
기록에는 설정 이름만 남기고 값, 토큰, 계정은 남기지 않는다. 자격 증명 파일은 읽지 않는다.

### PROVIDER-001-AC-05

실행 전에 공식 로그인 상태 명령을 확인한다. 명확한 로그아웃만 로그인 만료로 본다. 시간 초과나 해석할 수 없는 답은
확인 불가로 멈추며 다음 공급자로 넘기지 않는다.

## PROVIDER-001-REQ-03 순차 전환

### PROVIDER-001-AC-06

`execution.providers`에 적힌 순서로만 전환한다. 목록 밖 공급자와 모델은 쓰지 않고, 앞 공급자로 자동으로 되돌아가지 않는다.
자동 재시도는 도달한 공급자에서 한다. 목록과 충돌하는 설정은 등록에서 거부한다. 모델을 비우면 그 CLI의 기본 모델이다.

### PROVIDER-001-AC-07

한도 소진, CLI 미설치, 로그인 만료일 때만 전환한다. 실행 중 판단은 CLI가 결과로 보고한 오류만 근거로 하고
stderr의 경고는 근거로 쓰지 않는다. 유료 크레딧이나 지출 한도는 한도 소진으로 보지 않고 멈춘다. 과금 경로, 권한, 네트워크, 시간 초과, 결과 불확실은 전환하지 않는다.

### PROVIDER-001-AC-08

작업 폴더에 변경이 남아 있으면 기본은 멈춘다. 어느 시도에서 생긴 변경이든 같다. Task의 `continue_partial=true`일 때만
범위 검사를 통과한 변경을 같은 worktree에서 다음 공급자가 이어받는다. 범위 밖 변경은 항상 막는다.
변경이 남은 채 재개하면 마지막 공급자가 이어간다.

## PROVIDER-001-REQ-04 기록과 완료 규칙

### PROVIDER-001-AC-09

모델 실행을 시작한 모든 공급자를 `author_providers`에 기록한다. 시작하지 못한 공급자는 `provider_attempts`에만 남긴다.
테스트 통과 뒤에는 `REVIEW_REQUIRED`에서 멈춘다. 자동 승인, 병합, push는 없다.

### PROVIDER-001-AC-10

`providers`가 없는 기존 Task의 형식과 전환 규칙은 유지한다. Orca의 묵시적 전환 금지도 유지한다. 두 CLI의 사용량은
관측값으로 기록하되 완전한 집계로 표시하지 않는다. 시험은 실제 모델 호출 없이 수행한다.
