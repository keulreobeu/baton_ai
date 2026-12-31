# ADR-LOUNGE-WEB-001 · 로컬 웹 라운지의 실행기·세션·프로젝트 식별·요청 소유권

```toml
kind = "adr"
id = "ADR-LOUNGE-WEB-001"
status = "accepted"
owner = "라운지 계약 작성 워커 (회차별 담당은 Task)"
specs = ["docs/specs/lounge-web-001.md"]
base = "d6fbfda26540cd2533031a7882c8aa56545c26b5"
command_task = "docs/tasks/task-lounge-web-g0-command-001.md"
```

## 맥락

[LOUNGE-WEB-001](../specs/lounge-web-001.md)은 L3 기능이다. 브라우저의 프로젝트 선택이 로컬 설치·설정·실행 권한으로 이어진다. 재시작 뒤 같은 요청을 중복 실행할 위험도 있다. 기준 `d6fbfda2`에서 확인한 기존 구현은 다음과 같다.

| 영역 | 기존 구현 (d6fbfda2) | 라운지에 주는 의미 |
| --- | --- | --- |
| 루프백 서버 | `src/baton/credential_server.py`는 `ThreadingHTTPServer`를 `127.0.0.1:8786`(고정)에 바인딩한다. `allow_reuse_address=False`라 두 번째 실행은 `OSError`로 끝나고 `managed_cli._credentials`가 `local_server_unavailable`로 응답한다. 정확한 Host 검사(421)와 쓰기 요청의 Origin·CSRF 검사(403)가 있다. CSRF 토큰은 프로세스에 하나이며 `GET /` HTML에 그대로 삽입된다. 보안 헤더·CSP·16KiB 본문 제한·`discard_rejected_body`를 쓰고 로그에 값을 반사하지 않는다. | 보호 패턴은 재사용한다. 하지만 고정 포트, 중복 실행 처리, "페이지를 받은 누구나 CSRF 획득"은 설치·실행 권한을 가진 라운지에 부족하다. |
| 진입점 | `src/baton/__main__.py`는 `git`과 `verification-shadow`만 따로 분기하고 나머지는 `managed_cli.main`으로 넘긴다. `managed_cli`는 cwd 루트 아래 `.local_runtime`만 상태 디렉터리로 허용한다. | 라운지는 사용자 단위이며 cwd에 묶이지 않는다. 그래서 `__main__.py`에서 `lounge`를 따로 분기한다. |
| 실행·복구 CLI | `managed_cli`가 제공하는 명령은 다음과 같다. 등록은 `create`/`new-task --request`다. `run --task`는 Orca runtime이면 `runtime.dispatch`를 내부에서 호출하고, 아니면 실행 잠금 아래 local 실행을 한다. 관찰은 `status`/`tasks`와 `report --task`다. 복구는 `resume --task [--recover-running]`, `retry --task`, `runtime ingest`/`runtime reconcile --task --request`, `runtime review`다. `--recover-running`은 `resume`에만 있다(`managed_cli.py`의 parser). `retry`는 같은 `store.ready`를 `recover=False`로 부른다. 기준 CLI에는 `runtime dispatch` 명령이 없다. | 라운지의 실행과 복구는 이 진입점만 쓴다(D7·D8). |
| 창 없는 실행 | Windows venv의 `Scripts\pythonw.exe`는 기본 인터프리터를 자식으로 띄우는 리디렉터일 수 있다. 그러면 `Popen().pid`는 실제 서버 PID가 아니다. `pythonw.exe`에서 `sys.stdout`·`sys.stderr`는 `None`일 수 있어 출력과 예외가 사라진다. 기존 코드에 창 없는 실행의 알림 경로는 없다. | 서버 PID는 서버가 스스로 기록하고(D2), 실패는 알림 계층으로 보인다(D11). |
| OS 잠금 | `runtime.execution_lock`은 `msvcrt.locking(LK_NBLCK)`(비 Windows는 `fcntl.flock`) 바이트 범위 잠금이다. 획득 실패는 `worker_busy`다. 프로세스가 끝나면 OS가 잠금을 해제한다. `isolation.process_alive`는 접근 거부를 생존으로 본다. | 실행기·서버 소유권 판정에 같은 잠금 방식을 쓴다(D2). pid 재사용에 기대지 않는다. |
| 패키지 자료 | `pyproject.toml`에 `package-data = {baton = ["static/*"]}`가 있다. 기존 `static/`에는 credentials·gms 자료와 공통 `common.js`가 있다. | `static/lounge.{html,js,css}`는 pyproject를 바꾸지 않아도 wheel에 실린다. |
| 사용자 홈·식별 | `memory.baton_home`과 `quota_window.baton_home`은 `BATON_HOME` 또는 `%LOCALAPPDATA%\baton`을 쓴다. `memory.project_info`는 git common dir 기준 키와 `_identity`(st_dev:st_ino)를 쓴다. | 레지스트리 위치와 파일 식별 방식은 재사용한다. 라운지는 worktree별로 식별하므로 경로 해시가 아니라 영구 ID를 쓴다(D4). |
| 라우팅 | `src/baton/routing.py`에 `show(root, ...)`, `resolve(root, intent)`(preview), `prepare`(등록 시 고정)가 있다. 프로필은 `<root>/baton-routing.md`, 지원 정보는 `<root>/.local_runtime/routing-support.md`다. | 모델 설정 표시와 미리보기는 이 함수를 그대로 쓴다. 새 정책 엔진을 만들지 않는다. |
| 요청 소유권 | `src/baton/managed.py`의 `ManagedStore`는 `<root>/.local_runtime/harness-managed/state.sqlite3`에 있다. `create`는 `task_id`와 본문 digest로 멱등이며 내용이 다르면 `task_id_conflict`다. 시작 시 `PLANNING` 이벤트에 lease·pid를 남긴다. `ready`는 `uncertain_dispatch`면 `--recover-running` 없이 거절한다. 살아 있는 worker와 Orca 미정산 lease도 거절한다. | 라운지 요청 ID를 managed `task_id`로 결정적으로 사상한다. 그러면 기존 멱등성과 영수증을 그대로 쓸 수 있다. |
| 실행 수단 | `execution.py`의 `CodexCLIProvider.availability()`는 `--help`만 실행하고 `authentication: "unverified"`를 반환한다. `MockProvider`는 외부 호출이 없다. | 로그인 상태 조회는 기존 코드에 없다. 단위 2의 새 어댑터이며 fake로 시험한다. |

## 결정 (제안)

각 결정은 코디네이터 설계 검토와 사용자 승인 전까지 proposed다. "결정자"는 최종 승인 주체다. 전용 실행 아이콘에서 여는 로컬 웹 라운지라는 제품 형태는 2026-12-06 사용자가 이미 정했다. 그래서 아래 결정 대상에 들어가지 않는다.

| ID | 결정 | 근거 | 결정자 |
| --- | --- | --- | --- |
| D1 | 라운지는 `credential_server`와 **다른 프로세스·다른 모듈**(`lounge_server.py`)이다. 금고 모듈을 import하지 않고 금고 API 경로도 제공하지 않는다. 금고는 기존 `baton credentials`로만 연다. 2026-12-31 사용자 요청으로 라운지는 그 화면을 같은 탭에서 연다(`lounge_keys.py`). 금고는 여전히 다른 프로세스와 다른 포트이고, 라운지는 주소만 받는다. | 설치·실행 권한과 API 키 권한을 한 세션에 묶지 않는다. 기존 금고 회귀를 바꾸지 않는다. | 사용자 |
| D2 | **실행기와 서버의 소유권과 수명.** 아래 D2 상세를 따른다. 시작·정상 종료·재시작·응답 불능 복구를 포함한다. | 시간 초과만으로 생존을 판정하면 느린 서버를 덮어쓴다. 잠금 파일 존재만으로 판정하면 강제 종료 뒤 영구히 막힌다. OS 잠금은 두 문제를 함께 피한다. 고정 포트 충돌도 없다. 복구가 프로세스를 종료할 때는 소유권을 확인한 서버 PID 하나만 대상으로 해 프로젝트 Task와 다른 프로세스를 보존한다(G0 B2). | 코디네이터 검토 → 사용자(복구의 프로세스 종료 허용 포함) |
| D3 | **세션과 출처 결속 권한 증명.** 아래 D3 상세를 따른다. 쿠키는 세션 위치만 알려 주고 권한은 출처별 `sessionStorage`에 둔 증명 헤더로만 얻는다. | 루프백 포트는 같은 PC의 다른 사용자·프로세스도 접근할 수 있다. 쿠키는 포트를 구별하지 않아 같은 호스트의 다른 로컬 서비스로 전송되고 덮어써질 수 있다([RFC 6265 §8.5](https://www.rfc-editor.org/rfc/rfc6265.html#section-8.5), G0 B1). 페이지 GET이나 쿠키만으로 권한을 얻지 못하게 한다. | 코디네이터 검토 → 사용자 |
| D4 | **프로젝트 식별.** 아래 D4 상세를 따른다. | worktree별 Task·설정 혼동(검토 초점 ①)을 막는다. 경로 해시 ID는 경로를 재사용하면 충돌한다(G0 F1). | 코디네이터 |
| D5 | 레지스트리와 라운지 설정은 `BATON_HOME/lounge/lounge.sqlite3`(BEGIN IMMEDIATE, 행 revision)에 둔다. 폴더 찾아보기는 서버의 읽기 전용 디렉터리 목록 API다. 디렉터리 이름만 반환하고 개수를 제한한다. 링크·reparse point는 표시만 하고 따라가지 않는다. 경로 직접 입력도 같은 검증을 거친다. 2026-12-31 사용자 요청으로 `폴더 찾아보기`는 서버가 별도 프로세스로 띄우는 Windows 폴더 선택 창을 쓴다. 고른 경로는 입력칸에만 들어가고 등록할 때 같은 검증을 거친다. 목록 API는 창을 띄울 수 없을 때만 쓴다. | 브라우저 파일 선택기는 실제 경로를 주지 않는다. 표준 라이브러리만 쓴다. | 사용자(목록 노출 범위) |
| D6 | 라운지 요청 ID는 UUID이며 미리보기를 확정할 때 클라이언트가 만든다. 이를 managed `task_id` `LOUNGE-<id>`로 결정적으로 사상한다. 먼저 라운지 원장(`lounge.sqlite3`의 requests)에 고정 필드와 `submitting`을 기록한다. 고정 필드는 프로젝트 ID, 정규화 루트, 종류, 허용 범위, AI 조합, 템플릿 경로/SHA-256, 요청 ID다. 그 뒤 대상 프로젝트 루트에서 `baton create --request`를 호출한다. 응답 유실과 이중 클릭에는 기존 행을 반환한다. | 기존 `create`의 멱등성과 `task_id_conflict`를 그대로 쓴다. 두 번째 원장 엔진을 만들지 않는다. | 코디네이터 검토 → 사용자 |
| D7 | **실행 수명과 진입점.** 실행은 라운지 서버가 소유하지 않는다. 라운지는 대상 프로젝트 루트를 cwd로, 전용 인터프리터의 `-m baton run --task LOUNGE-<id>`를 분리 프로세스로 시작한다. 고정 argv를 쓰고 셸을 거치지 않는다. Orca runtime이면 `run`이 내부에서 기존 `runtime.dispatch`를 호출한다. local runtime이면 기존 실행 잠금 아래 실행한다. 관찰은 `baton status --task`와 `baton report --task`다. 라운지는 제출·관찰·결과 열기만 한다. 탭 종료·프로젝트 전환·라운지 종료는 실행을 멈추지 않는다. managed DB를 직접 쓰지 않는다. Windows에서는 `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`으로 시작하고, 허용되면 `CREATE_BREAKAWAY_FROM_JOB`을 더한다. 허용되지 않으면 그 사실을 원장에 기록한다. 어느 경우에도 라운지는 프로세스 트리 종료를 하지 않는다(D2). | 브라우저나 서버 수명에 실행을 묶지 않는다(검토 초점 ④). 기준 CLI에 있는 진입점만 쓴다(G0 F4). | 사용자 |
| D8 | **시작·결과 증명과 복구 진입점.** 아래 D8 상세를 따른다. | 어떤 영수증이 무엇을 증명하는지 고정해 임의 재발송(검토 초점 ④)을 막는다. 복구는 기존 CLI만 쓴다(G0 F4). | 코디네이터 검토 |
| D9 | **실행 아이콘 구현.** 아래 D9 상세를 따른다. | 사용자가 정한 아이콘을 실제로 만들고 다시 실행하는 것까지 검증한다(G0 F3). 첫 단위에서 의존성·pyproject 변경을 피한다. | 코디네이터(생성 방식). 아이콘 제공 자체는 사용자가 이미 결정함 |
| D10 | 라운지 화면·API·로그는 다음을 표시하거나 저장하지 않는다: 계정 이메일, 토큰, 인증 출력 원문, 환경 변수, 원시 예외. 오류는 고정 코드와 한국어 안내로만 낸다. | 검토 초점 ⑤. | 코디네이터 |
| D11 | **창 없는 실행의 실패 표시.** 아래 D11 상세를 따른다. 실행기 결과는 표준 출력이 아니라 알림 계층으로 보낸다. 콘솔이 없으면 `MessageBoxW` 대화 상자, 있으면 표준 오류다. | `pythonw.exe` 바로가기에서는 출력과 예외가 보이지 않는다. 사용자가 지연·사용 중·복구 필요를 구별하고 다음 행동을 고를 수 있어야 한다(G0 B3). 표준 라이브러리 `ctypes`만 쓴다. | 코디네이터 검토 → 사용자(알림 형태) |

### D2 상세 · 실행기와 서버의 소유권

한 사용자의 실행기·서버·종료 명령은 같은 버전으로 운용한다. 버전 교체 시 이전 설치에서 정상 종료를 확인한 후 새 설치에서 시작한다. 두 버전의 실행이 겹칠 때의 입장은 지원 범위 밖이며, 살아 있는 기존 소유자를 자동 종료하거나 그 잠금을 넘겨받지 않는다.

실행기 `baton lounge`는 단명 프로세스다. 서버는 숨은 내부 인자 `baton lounge --serve`로 시작한 분리 프로세스다. 2026-12-31부터 `pythonw.exe`가 아니라 같은 폴더의 `python.exe`를 보이지 않는 콘솔(`CREATE_NO_WINDOW`)로 시작한다. 콘솔이 없는 서버가 Git 같은 명령을 부르면 그때마다 CMD 창이 떴다 사라지기 때문이다. 잠금은 둘이며 둘 다 `runtime.execution_lock`과 같은 OS 바이트 범위 잠금이다.

- `BATON_HOME/lounge/launch.lock`은 실행기끼리 직렬화한다. 획득 대기 상한이 있다. 획득하지 못하면 `lounge_launch_busy`로 끝내고 아무것도 쓰지 않는다.
- `BATON_HOME/lounge/server.lock`은 서버가 소켓 바인딩 전에 비차단으로 획득하고 수명 내내 보유한다. 획득에 실패한 서버는 바인딩·쓰기 없이 `lounge_already_running`으로 끝난다.
- `instance.json`은 `server.lock` 보유자만 `os.replace`로 쓴다. 필드는 `server_pid`(서버의 `os.getpid()`), `server_image`(OS가 보고한 자기 실행 이미지 경로), `server_created`(OS가 보고한 자기 생성 시각), port, nonce, `launch_key`, state, `started_at`, `stopping_since`다. state는 잠금 획득 직후 `starting`, 바인딩 뒤 `ready`, 정상 종료 중 `stopping`이다. 파일과 `BATON_HOME/lounge/` 폴더는 현재 사용자만 읽도록 둔다. 실행기의 `Popen().pid`(`launcher_child_pid`)는 서버가 알 수 없으므로 `instance.json`에 넣지 않는다. 실행기가 메모리와 `launcher.log`에만 둔다.

실행기의 OS 잠금·프로세스 관측 방식은 이 절에 둔다. 관측한 상태에서 어느 동작과 표시로 이어지는지는 [Spec AC-13 행렬](../specs/lounge-web-001.md#lounge-command-matrix)의 O·S·D·C 행을 따른다.

- 데이터 홈 확인은 잠금보다 먼저다. `BATON_HOME/lounge/`를 만들거나 `launch.lock`을 열 수 없으면 서버를 시작하지 않고 `lounge_unavailable`(`home_unusable`)이다. 이 경로는 어떤 파일도 쓰지 않는다.
- 입장(O04·O05·O08·O09)에서 `server.lock`을 비차단으로 시험해 획득되면 서버가 없다. 즉시 해제하고 새 서버를 시작한 뒤 `ready`까지 상한 안에서 기다린다. 이전 `instance.json`은 낡은 정보이며 새 서버가 교체한다.
- 획득되지 않으면 서버가 살아 있다. 기록이 없거나 손상이면 시작 직후일 수 있으므로 시작 대기 상한까지 다시 읽는다. `ready`는 `GET /api/hello`(정확한 Host, nonce 일치)로, `starting`은 `started_at`으로, `stopping`은 `stopping_since`로 판정한다.

강제 종료된 실행기나 서버의 잠금은 OS가 해제한다. 그래서 낡은 잠금 정리 절차가 없다. 실행기가 기다리다 끝나고, 늦게 뜬 서버와 다음 실행기가 시작한 서버가 겹칠 수 있다. 이 경우도 `server.lock` 경쟁에서 진 쪽이 바인딩 전에 끝나므로 서버는 하나다. 대기 상한과 시계는 시험에서 인자로 주입한다.

**서버 PID와 실행기 PID.** 바로가기 대상은 venv의 `Scripts\pythonw.exe`다. Windows에서 이 파일은 기본 인터프리터의 `pythonw.exe`를 자식으로 띄우는 리디렉터일 수 있다. 그러면 실행기의 `Popen().pid`는 리디렉터 PID이고 서버 PID와 다르다. 그래서 서버 식별은 서버가 스스로 쓴 `server_pid`·`server_image`·`server_created` 세 값이다. `launcher_child_pid`는 시작 실패 진단(조기 종료 확인)에만 쓰고 종료 대상이 되지 않는다. 리디렉터가 없는 환경에서는 두 PID가 같을 수 있으며 판정 규칙은 같다.

**시작 지연과 시작 실패.** `starting`이면 실행기는 20초까지 기다린 뒤 `lounge_starting`으로 끝낸다. `started_at`이 120초보다 오래된 `starting`만 응답 불능으로 본다. 실행기가 띄운 서버가 아직 `server.lock`을 얻지 못한 채 실행기가 끝나도 문제가 없다. 다음 실행기가 새 서버를 띄우고 두 서버가 잠금을 다투며, 진 쪽은 쓰기 없이 끝난다. 실행기가 시작한 자식이 `ready` 전에 끝나면 `lounge_unavailable`(`server_exited`)이다. 서버는 `BATON_HOME/lounge/`에 쓸 수 있을 때만 `startup-error.json`에 고정 코드를 남긴다. 실행기는 파일이 없어도 자식의 조기 종료만으로 같은 결과를 낸다. 같은 실행기 호출 안에서 서버를 다시 띄우지 않는다.

**정상 종료와 재시작.** 종료 요청은 실행기 전용 `POST /api/shutdown`(`launch_key`, 현재 nonce를 담은 `X-Baton-Instance`, `Origin` 없음)이나 화면의 `라운지 종료`(D3의 쓰기 권한)로만 받는다. nonce가 다르면 `launcher_only` 403이다. 서버는 `stopping`과 `stopping_since`를 쓰고 새 요청을 거절한다. 진행 중 HTTP 요청은 10초까지 마무리하고 남은 연결은 닫는다. 그 뒤 소켓을 닫고 `instance.json`을 지운 다음 `server.lock`을 놓고 끝난다. 요청 제출 중(`submitting`)인 원장 행은 마무리하지 못하면 그대로 두고 D8의 재시작 대조로 넘긴다. 세션과 권한 증명은 메모리에만 있으므로 모두 사라진다. 정지·재시작은 S01–S08에서 현재 nonce와 잠금을 관찰한다. 성공한 재시작에서 수행하는 입장은 O01–O09에 연결된다.

**응답 불능 복구.** 복구는 진단 스냅숏에 묶인 사용자 동의가 있을 때만 한다. 시간 초과만으로 자동 복구하지 않는다. 순서는 Spec AC-02 복구 1–7단계이고 구현 방식은 다음과 같다.

0. **동의 전 진단.** D01–D06에 사용하는 진단 함수는 서버 시작·토큰 발급·브라우저·종료·프로세스 어댑터를 받지 않는다. 아이콘은 입장 함수를 사용하며 O07의 첫 동의 대기 구간에서만 같은 조회 제한을 적용한다. 브라우저 실패까지 수행한 입장 동작의 근거는 O09다.
1. 진단 스냅숏은 (nonce, `server_pid`, `server_created`, `server_image`)다. 아이콘은 메모리에 보관한다. CLI가 전달하는 식별자의 산출 방식은 Spec AC-02, 출력 여부는 D06의 채널 열을 쓴다. `--confirm` 값과 현재 기록에서 계산한 값이 다르면 C02로 간다.
2. 동의 뒤 다시 얻은 `launch.lock` 아래에서 상태를 다시 읽는다. 대상이 바뀌었거나 `hello`가 같은 nonce로 응답하거나 `stopping`(60초 안)이면 종료 요청도 강제 종료도 보내지 않는다. 이때와 잠금 획득 실패·잠금 빔·데이터 홈 사용 불가의 결과는 Spec AC-02 복구 2·3단계가 정한 닫힌 집합이다.
3. 종료 요청은 스냅숏 nonce를 담은 `POST /api/shutdown`이다. 같은 nonce의 서버만 받아들인다.
4. 잠금이 10초 안에 풀리지 않으면 `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_TERMINATE | SYNCHRONIZE)`로 `server_pid`의 핸들을 한 번 연다. 그 핸들로 `GetProcessTimes`의 생성 시각과 `QueryFullProcessImageNameW`의 이미지 경로를 읽어 스냅숏과 대조한다. 이어서 `instance.json`을 다시 읽어 스냅숏과 대조한다. 프로세스 없음, 값 불일치(PID 재사용 포함), 조회 실패, 접근 거부는 모두 `lounge_owner_unverified`다. 이때 핸들을 닫고 아무것도 종료하지 않는다. 기존 `isolation.process_alive`가 접근 거부를 생존으로 보는 보수 규칙과 같은 방향이다.
5. `TerminateProcess`는 4에서 검증한 그 핸들에만 호출한다. 열린 핸들은 그 프로세스 객체를 가리키므로 그 사이 PID가 재사용되어도 다른 프로세스를 종료하지 않는다. PID로 다시 열지 않는다. 프로세스 트리, 이미지 이름, 포트 점유자, `launcher_child_pid`를 기준으로 종료하지 않는다. 라운지 서버는 Job 객체를 만들지 않는다.
6. `server.lock` 대기의 끝점은 AC-13 C05·C06을 따른다. 동의는 이전 스냅숏에만 묶인다. C06에서 교체 서버의 `ready` 기록은 응답 확인을 대신하지 않으며, 교체 서버에 대한 종료 권한도 주지 않는다.

라운지가 시작한 `baton run --task` 프로세스는 D7에 따라 서버와 분리되어 있다. 복구가 서버를 종료해도 이 프로세스와 그 하위 프로세스는 계속 실행된다. 새 서버는 원장의 요청을 `baton status --task`로 다시 관찰하고 다시 보내지 않는다. 운영체제 호출은 얇은 어댑터 뒤에 두어, 시험에서는 가짜 프로세스 표로 판정 규칙을 확인한다.

### D3 상세 · 세션과 출처 결속 권한 증명

revision 2의 D3은 세션 쿠키와 세션별 CSRF로 쓰기를 막았다. 그러나 쿠키는 포트를 구별하지 않는다. 같은 PC의 다른 로컬 서비스(`127.0.0.1`의 다른 포트)도 브라우저가 보낸 라운지 쿠키를 받을 수 있고 같은 이름의 쿠키를 심을 수 있다. 쿠키를 얻은 쪽이 `GET /`로 CSRF 값을 받으면 쿠키만으로 쓰기 권한까지 얻는다. revision 3은 쿠키에서 권한을 떼어 낸다.

**구성 요소.**

| 값 | 생성·보관 | 수명 | 묶이는 대상 |
| --- | --- | --- | --- |
| `launch_key` | 서버 시작 때 생성, `instance.json`(현재 사용자 전용) | 서버 수명 | 인스턴스 nonce |
| 입장 토큰 | 실행기가 `launch_key`로 요청, 서버 메모리에 해시 | 60초, 1회. 미사용 토큰은 4개까지 | 인스턴스 nonce |
| 세션 ID 쿠키 `baton_lounge_sid_<세션 표지>` | 세션 교환 때 `Set-Cookie`(HttpOnly, SameSite=Strict, Path=/, Max-Age 12시간). 세션 표지는 세션마다 만든 무작위 12자 16진수 | 세션과 같음. 세션 끝내기 응답은 그 이름만 만료 | 세션 |
| 권한 증명 | 세션 교환 응답 본문으로 한 번 전달, 서버는 SHA-256만 메모리에. 값 앞에 인스턴스 표지(nonce SHA-256 앞 8자)를 붙인다 | 유휴 30분, 절대 12시간 | 출처 `http://127.0.0.1:<port>`, 세션 ID, 인스턴스 nonce |
| 끝난 세션 기록 | 세션 끝내기·상한 초과·만료로 끝난 세션의 증명 해시, 서버 메모리 | 최근 32개 | 거절 코드 구별(`session_ended`·`proof_expired`)에만 쓴다 |
| 확인 토큰 | 특권 동작의 미리보기 응답 | 5분, 1회 | 세션, 동작 종류, 대상, 내용 해시 |

**발급 순서.** 실행기는 `http://127.0.0.1:<port>/?launch=<입장 토큰>`을 연다. `GET /`는 정적 껍데기만 주며 질의 문자열을 처리하지 않는다. 응답에는 `Referrer-Policy: no-referrer`를 둔다. 페이지 스크립트는 `history.replaceState`로 주소에서 토큰을 지우고 `POST /api/session`에 토큰을 보낸다. 서버는 정확한 Host·Origin, `Sec-Fetch-Site`(있으면 `same-origin`), 토큰의 미사용·미만료·인스턴스 일치를 확인한다. 그 뒤 세션을 만들고 그 세션 표지 이름의 쿠키와 응답 본문의 증명을 준다. 기존 쿠키가 있어도 그 세션을 연장·재발급하거나 끝내지 않는다. 요청에 서버가 모르는 표지의 `baton_lounge_sid_*` 쿠키가 있으면 최대 16개를 `Max-Age=0`으로 만료시킨다. 살아 있는 세션의 쿠키는 건드리지 않는다. 페이지는 증명을 출처별 `sessionStorage`에만 둔다. 이 교환이 사용자가 하는 입장의 전부다. 라운지 계정·로그인 화면·비밀번호는 없다.

**판정 순서.** 각 요청은 다음 순서로 판정한다. 앞 단계에서 거절하면 상태를 바꾸지 않는다.

1. Host가 정확하지 않으면 421이다.
2. 경로 분류를 정한다. 공개·실행기 전용·세션 교환·읽기·쓰기·특권이다. 금고 경로는 404다.
3. 실행기 전용은 `launch_key` 헤더가 맞고 `Origin` 헤더가 없어야 한다. 종료 요청은 `X-Baton-Instance`가 현재 nonce와 같아야 한다. 하나라도 어긋나면 403 `launcher_only`다.
4. 읽기 이상은 다음 순서다. 모두 401이다. `X-Baton-Proof`가 없으면 `proof_required`다. 증명의 인스턴스 표지가 현재와 다르면 `instance_changed`다. 끝난 세션 기록에 있으면 끝난 이유에 따라 `session_ended`나 `proof_expired`다. 살아 있는 세션의 증명과 일치하지 않으면 `proof_required`다. 일치한 세션이 유휴·절대 만료를 넘었으면 그 세션을 끝난 세션 기록으로 옮기고 `proof_expired`다. 마지막으로 그 세션 표지 이름의 쿠키 값 중 하나가 그 세션 ID와 같아야 한다(아니면 `proof_required`). 일치하지 않는 쿠키 값과 다른 이름의 쿠키는 무시한다. `Sec-Fetch-Site`가 있으면 `same-origin`이어야 한다(403 `origin_rejected`). 허가하면 유휴 기준을 갱신한다.
5. 쓰기 이상은 `Origin`이 정확해야 한다(없거나 다르면 403 `origin_rejected`).
6. 특권은 같은 세션의 확인 토큰이 동작·대상·내용 해시와 맞아야 한다(403 `confirmation_required`).

이 판정은 HTTP 처리와 분리한 순수 함수로 둔다. 시험은 합성 요청·시계·저장소로 결정표를 확인한다. 응답 본문·헤더를 바꾸는 쪽은 HTTP 계층이다. OPTIONS 사전 요청에는 CORS 허용 헤더를 주지 않는다.

**무효화.** 범위는 Spec AC-04와 같이 둘이다. 세션 하나: 세션 끝내기(`이 탭 연결 끝내기`, revision 4까지의 "로그아웃")는 요청한 세션 하나만 끝내고 그 세션 쿠키만 만료시킨다. 활성 세션이 8개인데 새 교환이 오면 가장 오래 쓰지 않은 것 하나를 끝낸다. 그 밖의 새 세션 교환과 탭 닫기는 어떤 세션도 끝내지 않는다. 서버는 탭이 닫혔는지 알 수 없고 알려고 하지 않는다. 서버 전체: 화면의 `라운지 종료`, `baton lounge stop`·`restart`, 복구, nonce 변경은 세션 저장소가 메모리이므로 모든 세션을 없앤다. 세션 끝내기는 서버 종료가 아니며 `라운지 종료`와 다른 버튼이다. 둘 다 공급자 CLI의 로그인 상태를 바꾸지 않는다.

**다시 열기.** 세션의 유효성은 탭이 어떻게 열렸는지와 무관하게 제시한 증명의 상태로만 정한다(Spec AC-04 세션 상태표). 같은 탭 새로고침, 닫은 탭 복원, 브라우저 세션 복원은 `sessionStorage`의 증명과 그 세션 쿠키가 함께 돌아오므로, 같은 서버에서 만료·끝내기 전이면 계속 허가된다. 증명이 없거나 401이면 화면은 "실행 아이콘으로 다시 열기"만 보이고 보호 API를 다시 부르지 않는다. 실행 아이콘은 언제든 자동 입장으로 새 세션을 연다.

이 선택은 2026-12-06 사용자 결정이다. 복원 탭 거절(탭 상태를 세션 수명으로 쓰는 방식)은 서버가 탭 닫기를 관측할 수 없어 구현할 수 없고, 단일 쿠키 이름은 새 교환이 다른 탭의 세션을 사실상 끝낸다. 복원 탭을 허가해도 권한은 같은 출처의 `sessionStorage`에 있던 증명과 HttpOnly 쿠키가 함께 있을 때만 생기므로 B1의 "쿠키만으로 권한 없음"은 유지된다.

**남는 위험.** 같은 사용자 권한의 로컬 프로세스는 `instance.json`을 읽거나 브라우저 실행 인자에서 입장 토큰을 볼 수 있다. 이는 범위 밖이며 `BATON_HOME` ACL에 맡긴다. 다른 OS 사용자는 `instance.json`을 읽지 못하므로 입장 토큰을 받을 수 없다. 다른 포트의 로컬 서비스는 쿠키를 받거나 심을 수 있지만 증명이 없어 권한을 얻지 못한다. 그런 서비스가 `baton_lounge_sid_*` 쿠키를 많이 심어 요청 헤더를 상한 너머로 키우면 라운지 요청이 400으로 거절될 수 있다. 권한 상승은 아니며 교환 때의 정리(최대 16개)와 브라우저 쿠키 삭제로 회복한다. 복원 탭이 유효한 동안(유휴 30분, 절대 12시간) 그 PC의 브라우저 화면을 쓸 수 있는 사람은 그 세션을 쓸 수 있다. 개인용 로컬 도구라는 사용자 결정에 따른 수용 위험이며, 세션 끝내기와 라운지 종료로 즉시 끊을 수 있다. 브라우저 확장은 범위 밖이다.

### D4 상세 · 프로젝트 식별

최초 등록 시 `uuid4` 영구 프로젝트 ID를 만든다. 경로 해시를 쓰지 않는다. 레지스트리 행에는 다음을 둔다.

- 표시 이름
- 현재 실제 경로: `git rev-parse --show-toplevel`을 `resolve(strict=True)`한 뒤 `os.path.normcase`
- 식별자: 파일 시스템 `_identity`, 절대 `--git-dir`과 `--git-common-dir`
- 상태(`active`·`reconnect_required`·`identity_unknown`), 등록·관측 시각

등록 판정은 다음 순서다.

1. 같은 경로이고 식별자가 같은 활성 행이 있으면 그 ID를 반환한다. 대소문자·끝 구분자·하위 폴더·junction 별칭도 여기에 해당한다.
2. 같은 경로인데 식별자가 다르면 경로 재사용이다. 기존 행은 ID·설정·요청 이력을 유지한 채 `reconnect_required`가 된다. 새 worktree는 새 ID를 받는다.
3. 경로는 다르고 식별자가 같은 행이 있으면 이동한 것으로 보인다. 자동으로 합치지 않고 그 행의 재연결을 제안한다.
4. 어디에도 해당하지 않으면 새 ID를 만든다.

재연결은 사용자가 고른 행과 새 경로에만 적용한다. ID는 유지한다. 다른 활성 행이 쓰는 경로는 거절한다. 식별자가 다르면 경고하고 사용자 확인을 받는다. `st_ino`가 0이거나 읽을 수 없으면 `identity_unknown`이다. 이때 Git 디렉터리 식별로 판정하고, 겹치면 사용자 확인 없이 합치지 않는다. 설정·요청·이력은 프로젝트 ID 키로만 저장한다. 비 Git 폴더는 MVP에서 연결하지 않는다(O1).

**경로 재사용 뒤 이력.** 같은 경로에 이전 행(`reconnect_required` 또는 `archived`)과 새 활성 행이 함께 있을 수 있다. 목록은 두 행을 따로 보이고, 각 행의 이력은 그 ID로만 연다. 이전 행은 읽기 전용이다. 그 행을 대상으로 한 실행·설치·설정 저장은 `project_not_active`로 거절한다. 그래야 이전 행의 요청이 같은 경로에 있는 새 worktree에서 실행되지 않는다. 같은 저장소를 같은 경로에 다시 복제한 경우도 식별자가 다르므로 같다. 두 행을 합치거나 이력을 옮기는 기능은 없다. `archived`는 사용자가 이전 행을 목록 아래로 내리는 표시이며 이력을 지우지 않는다. 원본 worktree가 사라져 `baton status`를 부를 수 없으면, 원장의 고정 필드와 마지막 관측 상태를 보이고 `원본 Task 저장소 없음`으로 표시한다.

### D8 상세 · 시작·결과 증명과 복구 진입점

**시작 증명**은 runtime에 따라 다르다. local runtime은 `managed_events`의 `PLANNING`(lease·pid)이다. Orca runtime은 기존 dispatch 영수증(dispatch ID)과 `runtime ingest` 기록이다. 라운지는 이를 `baton status --task`로 읽는다.

**결과 증명**은 `managed_tasks.state`의 종료 상태와 `result`, 그리고 `evidence record`/Task 증거다.

라운지 재시작 시 원장의 `submitting`은 결정적 `task_id`로 조회한다. 행이 있으면 `submitted`, 없으면 `not_submitted`로 둔다. 사용자 재확인 없이 다시 보내지 않는다. 시작 증거가 없는 미확인 시작은 FLOW-001-AC-03에 따라 `확인 필요`로 둔다.

복구는 기존 진입점만 쓰며 각각 사용자 확인 뒤 실행한다.

- `baton resume --task <id> --recover-running`
- `baton runtime reconcile --task <id> --request <file>`: 시작하지 않았다는 운영자 확인
- `baton runtime ingest --task <id> --request <file>`: 영수증 반영

기존 거절 코드 `uncertain_dispatch_requires_review`·`worker_still_alive`·`orca_settlement_required`·`recovery_confirmation_required`는 그대로 `확인 필요` 사유로 표시한다.

**G3 보완(A14 → A15).** 위 문단은 `submitting`만 다뤘다. 등록 뒤 실행 전 공백, 원장 기록 시점, 실행 세대, 데이터 일치와 실행 소유의 구분, 복구의 시도 결속, Orca 역할별 입력은 아래 A15가 정본이다. A14는 1회차 FAIL 이력이다.

### D9 상세 · 실행 아이콘 구현

`baton lounge shortcut --dest <폴더> [--python <인터프리터>] [--replace]`가 `BATON 라운지.lnk`를 만든다. 생성과 재조회는 `ctypes`로 `IShellLinkW` COM을 직접 쓴다. 2026-12-31에 바꿨다. 처음에 쓴 `WScript.Shell`은 시스템 코드 페이지에 없는 글자가 경로에 있으면 저장하지 못할 수 있고, 한글 경로를 쓰는 시험이 영어 Windows에서 실패했다. 바로가기 대상은 전용 venv의 절대 경로 `pythonw.exe`이고 인자는 `-m baton lounge`다. 대상 인터프리터에서 `import baton`을 확인한 뒤에만 만든다.

같은 대상과 인자면 `unchanged`다. 다르면 `shortcut_exists`이며 `--replace` 없이는 기존 파일을 바꾸지 않는다. `--print-launcher`는 같은 대상과 인자를 출력만 한다. 사용자 PC의 바탕 화면·시작 메뉴 설치는 SETUP의 AI가 사용자 승인 아래 수행한다. 에이전트 검증은 임시 폴더에서만 한다. `gui-scripts` 실행 파일은 pyproject 변경이라 후속이다.

### D11 상세 · 창 없는 실행의 실패 표시

실행기와 관리 명령은 `Outcome(code, stage, exit_code)`를 알림 계층에 전달한다. 호출 분기는 [Spec AC-13 행렬](../specs/lounge-web-001.md#lounge-command-matrix)의 아이콘·콘솔·창 없는 관리 열에서 결정한다. 구현은 (코드, 단계)별 문구와 버튼을 AC-13의 세 사전에서 옮긴다. N2·N10·N13은 사전을, N14와 I1은 호출 분기를 검사한다. `Notifier` 구현은 셋이다.

- `MessageBoxNotifier`: `ctypes.windll.user32.MessageBoxW`. 버튼 플래그는 셋뿐이다. 확인 `MB_OK`(0x0), 다시 시도·취소 `MB_RETRYCANCEL`(0x5), 예·아니요 `MB_YESNO | MB_DEFBUTTON2`(0x4 | 0x100)다. 여기에 경고 아이콘 `MB_ICONWARNING`(0x30)과 `MB_SETFOREGROUND`(0x10000)를 더한다. 반환값은 `IDOK`=1, `IDCANCEL`=2, `IDRETRY`=4, `IDYES`=6, `IDNO`=7만 선택으로 읽는다. 0은 표시 실패, 그 밖의 값은 닫기다. `MB_RETRYCANCEL`에서 Esc나 창 닫기는 `IDCANCEL`이다. 버튼 이름은 OS 언어를 따르므로 다중 버튼 첫 알림의 본문 첫 줄에 버튼의 뜻을 쓴다.
- `StderrNotifier`: 콘솔이 있을 때 `command` 단계의 제목·본문(Spec AC-13 명령 결과 표)을 표준 오류에 쓴다. 선택을 묻지 않고 닫기 값을 돌려준다. 식별자 줄의 개수는 행렬의 마지막 열에서 읽는다.
- `FileNotifier`: 시험 전용. 환경 변수 `BATON_LOUNGE_NOTIFY=file:<절대 경로>`일 때만 쓰며 대화 상자 대신 JSON 한 줄을 쓴다. 기록에는 호출(`launcher`·`stop`·`restart`·`recover`·`recover_confirm`), 코드, 단계(`first`·`final`·`command`), 선택되었을 표시 경로(`messagebox` 또는 `stderr`), 제목, 본문, 버튼 플래그, 돌려준 값, `sys.stderr is None` 관측값이 있다. 돌려주는 값은 그 버튼 집합의 닫기 값(`IDOK`, `IDCANCEL`, `IDNO`)이다. 그래서 실제 바로가기 관측(I 사례)은 복구나 다시 시도를 실행하지 않는다. 기존 `BATON_LOUNGE_BROWSER=none`과 같은 시험용 연결점이다.

**선택 규칙.** `sys.stderr`가 `None`이거나 `isatty()`가 거짓이면 `messagebox`, 아니면 `stderr`다. `FileNotifier`는 출력 장치만 바꾸고 선택 결과는 그대로 기록한다.

**제한.**

- O02·O09의 첫 알림과 다시 시도의 결과는 행렬의 아이콘 열을 따른다. 복구는 O07의 첫 알림에서 동의를 받으면 C행으로 진행한다.
- 콘솔 명령과 창 없는 관리 명령은 행렬의 해당 열을 따른다. 명령 결과 문구를 두 경로가 공유한다.
- 같은 (코드, 단계)의 알림이 이미 떠 있으면 이름 있는 뮤텍스 `Local\BatonLoungeNotice-<code>-<stage>`로 감지하고 새로 띄우지 않는다.
- 알림은 `launch.lock`을 놓은 뒤 띄운다. 대화 상자가 열려 있는 동안 다른 실행기가 막히지 않는다. 그래서 동의를 받은 뒤의 상태는 진단 때와 다를 수 있고, D2 복구는 동의 뒤 다시 판정한다.
- 제목 40자, 본문 300자 이하다. 문구는 코드별 고정 한국어 문장이며 원시 예외·환경 변수·입장 토큰·권한 증명·사용자별 실제 경로를 넣지 않는다. 로그 안내는 `BATON_HOME\lounge\launcher.log`라는 고정 문구다.
- 실행기와 알림 계층은 클립보드 API를 호출하지 않고, 탐색기·로그 파일을 열지 않는다. 입장 토큰이 든 주소는 `webbrowser.open` 인자로만 쓴다.
- `예`(복구)를 고르면 D2의 복구 순서를 같은 호출 안에서 실행한다. 결과 알림 여부와 문구는 Spec AC-13 결과 알림 표를 따른다.
- 알림 표시가 실패하면 `BATON_HOME/lounge/`에 쓸 수 있을 때만 `launcher-last.json`에 코드와 시각을 남긴다. 종료 코드는 코드별 고정값이며 쓰기 가능 여부와 무관하다.
- `launcher.log`는 쓸 수 있을 때만 고정 코드·시각·단계·`launcher_child_pid`를 담고 크기를 제한해 교체한다.

**실제 바로가기 관측.** 단위 1은 임시 사용자 폴더에 만든 `.lnk` 자체를 `os.startfile`로 연다. 바로가기가 환경 변수를 물려받는지 먼저 확인용 바로가기로 본다. 물려받지 않으면 실제 라운지 바로가기를 열지 않고 실패로 기록한다. 시험용 `BATON_HOME`이 빠진 채 사용자의 `%LOCALAPPDATA%\baton`에 쓰는 일을 막기 위해서다. 대화 상자가 실제로 보이는지는 Plan M1의 별도 관측 증거로 남긴다.

## 열린 결정

| ID | 질문 | 제안 | 필요한 시점 | 결정자 |
| --- | --- | --- | --- | --- |
| O1 | 비 Git 폴더나 새 폴더(`git init`)를 "새 프로젝트"로 만들 수 있는가 | MVP는 기존 worktree 연결만 한다. 생성은 단위 2의 승인된 설치 항목으로 미룬다. | 단위 1 승인 | 사용자 |
| O2 | 구독 CLI별 로그인 상태를 읽는 읽기 전용 명령과 그 출력 해석 | **결정됨(G2, 사용자)**: Codex와 Claude **둘 다** 지원하고 나란히 따로 조회한다. 구체 명령(`codex login status`, `claude auth status --json`)과 검증 대상 버전(0.174.0·2.1.332)은 G2 배정 지시 값이며, 해석표·저장 방식은 작성자 구현 선택이다(Spec REQ-02 "단위 2 구현 선택", A10·A11) | 닫힘 | 사용자(두 호스트). 명령·해석은 배정 지시·작성자 |
| O3 | 직접 설치의 첫 지원 항목 | **결정됨(G2, 사용자)**: 기존 `scripts/install_flow_skill.py`(baton-flow)를 `--host codex`·`--host claude`와 `--destination <선택한 프로젝트 루트>`로만 실행한다. 대상은 `.agents/skills/baton-flow`·`.claude/skills/baton-flow`이며 호스트마다 따로 승인한다. 미리보기 상태·revision·재생 등은 작성자 구현 선택(Spec REQ-02, A11) | 닫힘 | 사용자 |
| O4 | 단위 4의 실제 브라우저 확인 수단과 단위 1 M1(실제 알림 대화 상자) 관측 수단 | Orca 내장 브라우저, Orca 컴퓨터 사용이나 수동 확인을 별도 증거로 기록하고 오프라인 suite에는 넣지 않는다. | M1은 G1 전, 브라우저는 단위 4 시작 전 | 코디네이터. 2026-12-06 설계 검토용으로 결정됨: M1은 격리된 Windows 사용자 테스트 폴더의 실제 바로가기로 대화 상자의 문구·선택·결과를 관측하고, 단위 4는 실제 브라우저에서 실행·다시 열기·프로젝트 전환을 확인한다. 둘 다 자동화 stub 결과와 별도 증거다 |
| O5 | 사용자 작성 프롬프트 파일의 위치 규약 | **결정됨(2026-12-07, 사용자 "승인", 코디네이터 전달)**: 활성 프로젝트 루트 `.baton/prompts/` 바로 아래 `*.md`만 목록에 올린다(하위 폴더 재귀 없음). BATON 패키지에 읽기 전용 예시 1개를 싣는다. 폴더 생성과 예시 복사는 사용자가 직접 하며 라운지는 하지 않는다. 쓰기 요청은 대상·범위를 미리보기에서 확인한다. 목록 정렬·입력 변수 표기·크기 상한은 작성자 구현 선택이다(A14, [G3 설계 Task](../tasks/task-lounge-web-g3-design-001.md)) | 닫힘 | 사용자 |
| O8 | 라운지가 Orca runtime 요청을 만들 때 `run_id`·`repo_id`·`coordinator_id`의 출처와 Orca 영수증(`runtime ingest` 입력)의 출처 | 범위 축소가 아니라 신뢰 가능한 입력·권한의 출처 문제다(코디네이터 2회차 결정). 1안(제안, 사용자 답 전): `repo_id`는 `orca repo show --repo path:<루트>`, `run_id`는 사용자가 고른 기존 Run(`run-list`·`run-show`), `coordinator_id`는 그 Run의 조정자 표시값(없으면 미검증 기록값), 영수증은 그 Run 조정자가 받은 실제 알림을 운영자가 입력. 결정 전에는 Orca 조합을 차단하고 다른 조합으로 대체하지 않는다(A15-7) | Orca 조합(특정 모델·Claude 포함) 실행 전 | 사용자. 코디네이터 검토 |
| O7 | D2·D3·D11의 시간 상한과 개수 초기값(입장 토큰 60초, 유휴 30분, 절대 12시간, 확인 토큰 5분, 세션 8개, 시작 대기 20초, 시작 정체 120초, `hello` 2초×3, 종료 유예 10초). revision 4가 더한 값: 종료 대기 15초(stop과 실행기가 `stopping` 서버의 잠금 해제를 기다리는 상한), 종료 정체 60초(`stopping_since`가 이보다 오래면 응답 불능). revision 5가 더한 값: 세션 쿠키 Max-Age 12시간(절대 만료와 같음), 끝난 세션 기록 32개, 교환 때 만료시키는 모르는 쿠키 16개. revision 5는 세션 8개 상한을 유지하고 초과 때 끝내는 대상을 "가장 오래된"에서 "가장 오래 쓰지 않은" 세션으로 바꿨다 | 위 값을 초기값으로 두고 시험은 주입한다. 바꾸면 Spec과 Plan을 함께 고친다. | 단위 1 승인 | 코디네이터. revision 3의 값은 2026-12-06 코디네이터 검토에서 구현 착수 초기값으로 채택됨(원 Task 코디네이터 초안 "후속 설계 문서 검토와 운영 결정"). revision 4가 더한 종료 대기 15초·종료 정체 60초는 2026-12-06 코디네이터가 단위 1 초기 설계값으로 채택함(같은 초안 "개정 4 코디네이터 설계 검토 및 O7 결정"). revision 5가 더한 값과 상한 초과 기준 변경은 2026-12-06 코디네이터가 단위 1 초기값으로 채택함(같은 초안 "개정 5 설계 검토와 O7 초기값"). revision 6은 새 값을 더하지 않음 |
| O6 | 파일 이름 대소문자 | **결정됨(2026-12-06, 코디네이터 G0 검토)**: 작성본의 소문자 경로(`lounge-web-001.md`, `lounge-web-mvp.md`, `adr-lounge-web-001.md`, `task-lounge-web-mvp-001.md`)가 정본이다. 대문자 코디네이터 초안은 별도 checkout에 보관한다. | 닫힘 | 코디네이터 |

## 결과

- 단위 1은 금고·라우팅·managed·runtime 코드를 바꾸지 않는다. 새 모듈·정적 자료·`__main__.py` 분기·SETUP.md 라운지 절과 시험만 추가한다.
- 단위 2–3은 기존 `routing`의 공개 함수와 기존 `baton` CLI 진입점만 호출한다. 새 승인 엔진, 검증 DB, 두 번째 정책 엔진은 만들지 않는다. 단위 2의 설치·AI 요청 승인은 단위 1의 확인 토큰(`SessionStore.issue_confirmation`·특권 판정)을 그대로 쓰고, 한 번 쓴 승인의 결과는 토큰을 소모하는 같은 전이에서 서버 메모리에 기록한다(작성자 구현 선택, A10·A11). AI 설정 요청은 기존 `quota_window`·`execution`의 CLI 해석·프로세스 실행기를 재사용하며 새 실행 기계를 만들지 않는다.
- 위험: 같은 PC의 다른 OS 사용자와 다른 로컬 서비스가 루프백에 접속하거나 쿠키를 받을 수 있다. D3의 출처 결속 증명과 `BATON_HOME` ACL로 줄이며, 잔여 위험은 D3 상세와 검토에서 확인한다. 같은 사용자 권한의 악성 프로세스와 브라우저 확장은 범위 밖이다. 복구의 `TerminateProcess`는 소유권을 확인한 서버 PID 하나에만 쓰며 확인할 수 없으면 아무것도 종료하지 않는다(D2). 알림 대화 상자는 `user32`에 의존한다. 표시하지 못하면 `launcher-last.json`과 종료 코드만 남는다(D11). 바로가기 생성은 PowerShell COM 호출에 의존한다. 이 호출이 정책상 막힌 PC에서는 `--print-launcher` 출력으로 사용자가 직접 만든다.

## Eng Review Amendments

### A1 · 2026-12-06 · G0 1회차 독립 검토 FAIL 반영 (revision 2)

고정 후보 `ae29bc48213a1a62dee4d0bfbec2bd70f455085d`의 독립 검토는 FAIL이었다. 검토 배정은 `ctx_4727db3d7e29`, 원본 메시지는 `msg_9bab85746846`이다. 지적 F1–F5는 다음과 같이 반영했다. 정식 코디네이터 `plan-eng-review`는 아직 남아 있으며, 그 결과는 이 절에 A2로 추가한다.

| 지적 | 1회차 결정 | 변경 |
| --- | --- | --- |
| F1 경로 재사용 | D4: 첫 ID가 경로 해시이고 이동 뒤에도 유지된다. 그래서 다른 worktree가 원래 경로를 쓰면 같은 ID가 계산됐다. | D4: `uuid4` 영구 ID와 식별자 대조. 경로 재사용 시 기존 행은 `reconnect_required`가 되고 새 ID를 만든다. Spec AC-03과 Plan P9·P10 |
| F2 느린 서버·시작 중·강제 종료 | D2: 응답이 없으면 교체하고 `instance.lock` 배타 생성으로 직렬화했다. | D2: OS 잠금 `launch.lock`·`server.lock`, 보유자만 쓰는 `instance.json`, 느림·시작 중이면 교체 금지. Spec AC-02와 Plan L2–L8 |
| F3 최초 SETUP과 실제 바로가기 | D9: `--print-launcher` 출력만 검증했다. | D9: SETUP.md 라운지 절과 `baton lounge shortcut`. 임시 사용자 폴더에서 생성·재조회·재실행, 한글·공백, 기존 바로가기 보존. Spec AC-01과 Plan K1–K6 |
| F4 실행·복구 진입점 | D7: 기준 CLI에 없는 `baton runtime dispatch`를 예시로 들었다. | D7·D8: `baton create`·`run --task`·`status`·`report`·`resume --recover-running`·`runtime reconcile`·`runtime ingest`. Spec AC-09 |
| F5 독립 검토 요건 | Plan G0·G1이 "다른 provider 독립 검토"를 의무로 인용했다. | FLOW-001-AC-04는 별도 검토자를 요구하고 다른 모델을 우선한다. provider가 다른 것은 선호다. 프로젝트 정책에 명시된 Cross 조건만 필수로 더한다. Plan 게이트와 Task 표 |

### A2 · 2026-12-06 · 2회차 코디네이터 검토와 독립 검토 FAIL

코디네이터 checkout의 `TASK-LOUNGE-WEB-MVP-001.md` 초안 "A2 · 2회차 코디네이터 검토"는 2회차 후보에서 F1–F5 반영을 확인했다. 그 후보는 `ae29bc48`의 자식 로컬 커밋 `7f24d5842af1cc4a84e65bd61536b0e1fff9904f`(tree `1ee79426…`)이다. 독립 재검토 배정은 `ctx_e072e47825c8`(Orca Task `task_686ea4d4e178`)였다. 판정은 FAIL이며 메시지는 `msg_20e47ca56ce4`다. 검토자는 F1–F5 반영을 인정했고 새 차단 3건을 냈다. 코디네이터는 `### 재계획 판단`에서 L3 Route A 재계획을 적용했다. 원인은 실행기·브라우저·서버 사이 권한과 수명을 시작 시점 위주로 설계한 것이다. 사용자는 네 단위 전체를 유지하고 세 차단을 별도 Task로 다루기로 했다. 원문은 [TASK-LOUNGE-WEB-G0-BOUNDARY-001](../tasks/task-lounge-web-g0-boundary-001.md)에 보존했다. 정식 `plan-eng-review` 결과는 이 A2를 대체하지 않으며, 수행되면 다음 절에 더한다.

### A3 · 2026-12-06 · G0 경계 보완 (Spec revision 3)

| 지적 | revision 2 | 변경 |
| --- | --- | --- |
| B1 라운지 권한 | D3: 세션 쿠키와 세션별 CSRF. 쿠키를 가진 쪽이 `GET /`에서 CSRF를 얻을 수 있다. | D3: 출처 결속 권한 증명. 보호 동작 분류표, 발급·만료·무효화, 판정 순서, 쿠키만으로는 발급·연장 없음. Spec AC-04, Plan A1–A18 |
| B2 종료와 복구 | D2: 시작과 경쟁만 정의. 응답 불능이면 알리고 끝낸다. | D2: 정상 종료·재시작·응답 불능 복구, 생성 시각·이미지로 소유권 확인, 서버 PID 하나만 종료, 프로젝트 Task 보존, 시작 지연. D7: 분리 시작 플래그. Spec AC-02, Plan L9–L18 |
| B3 실행 오류 표시 | 실행기 오류는 표준 출력·종료 코드뿐이었다. | D11: 알림 계층, 선택 규칙, 개수·길이 제한, 실제 `.lnk` 관측. Spec AC-13, Plan N1–N9·I1–I4·M1 |
| 부수: 복구 플래그 | 맥락 표가 `resume`/`retry --task [--recover-running]`으로 적었다. | `--recover-running`은 `resume`에만 있다. Spec AC-09 |
| 부수: 재복제 뒤 이력 | 경로 재사용 시 ID 보존만 정의. | D4: 행별 읽기 전용 이력, 암묵 병합 없음, 원본 없음 표시. Spec AC-03, Plan P11·P12 |
| 부수: 리디렉터 PID | 언급 없음. | D2: `server_pid`는 서버가 직접 기록, `launcher_child_pid`는 진단용. Plan K7·L13 |

### A4 · 2026-12-06 · revision 3 후보 독립 검토 FAIL 반영 (Spec revision 4)

revision 3의 고정 후보 `de55fdd77f88aae332cf6f60fb735807c7d1e79d`(tree `fd2f09e3…`)의 독립 검토 `ctx_c4e78e43d495`는 FAIL이었다. 원본 메시지는 `msg_27130a28d1c5`, 지적은 6건이다. 같은 후보의 Codex Windows 오프라인 V3 배정은 `ctx_474d81392475`다. 코디네이터는 원인을 "진단 시점, 사용자 선택 시점, 실행 직전 상태가 달라지는 경우와 각 동작의 실제 결과를 한 기준으로 대조하지 않음"으로 정리했다. 범위와 Route는 그대로다. 여섯 건은 [후속 Task](../tasks/task-lounge-web-g0-boundary-001.md)에서 C1–C6으로 부르며 다음과 같이 반영했다.

| 지적 | revision 3 | 변경 |
| --- | --- | --- |
| C1 복구 동의의 대상 | 동의 뒤 `instance.json`을 다시 읽기만 하고 진단 대상과 대조하지 않았다. 검증한 PID를 다시 열어 종료할 수 있었다. | D2: 진단 스냅숏(nonce·PID·생성 시각·이미지), 동의 뒤 재판정, 대상 변경·회복·종료 중이면 종료 요청·강제 종료 0, nonce 결속 종료 요청, 검증한 핸들로만 `TerminateProcess`. CLI는 `--confirm <진단 식별자>`. Spec AC-02, Plan L12·L20–L22·L25·L26 |
| C2 종료 중 상태 | `stopping`의 실행기 판정, 종료 유예 초과, 기록 누락·손상이 없었다. | Spec AC-02 상태표의 "종료 중"·"기록 없음·손상", stop·restart 결과 셋(`lounge_not_running`·`lounge_stopped`·`lounge_stop_timeout`), 종료 중 복구 제안 금지, `stopping_since`와 종료 정체 60초(O7). Plan L19·L23·L24 |
| C3 창 없는 실행기의 조작 | Spec·ADR의 조작 목록이 달랐다. `주소 복사`는 입장 토큰을 클립보드로 보내고 `로그 위치 열기`는 버튼으로 만들 수 없었다. | Spec AC-13 코드표를 정본으로 하고 D11은 버튼 플래그·반환값 상수만 둔다. 클립보드·폴더 열기 제거, `lounge_browser_failed`는 새 입장 토큰으로 다시 시도. `FileNotifier`는 닫기 값을 돌려준다. Plan N3·N6·N10·N11 |
| C4 로그아웃 범위 | Spec은 로그아웃이 모든 세션을 무효로 한다고, D3은 그 세션만이라고 적었다. | 세션 하나(로그아웃·상한 초과)와 서버 전체(종료·재시작·복구·nonce 변경)로 나눴다. Spec AC-04, D3 무효화, Plan A7·L11 |
| C5 시작 실패 관측 | `BATON_HOME`이 파일인 경우에도 서버 시작 1회와 `startup-error.json`을 기대했다. | `home_unusable`(서버 시작 0회, 파일 쓰기 0)과 `server_exited`(1회, 오류 파일은 쓸 수 있을 때만)를 나눴다. Spec AC-02 "시작 실패", D2, Plan L18·L18b·N7·I3 |
| C6 추적 문서 | 원 Task 본문이 revision 2를 현재 값으로 적었다. | 원 Task·후속 Task·`current.md`의 현재 revision을 Spec TOML(4)과 맞췄고 과거 revision 기록은 보존했다. |

추가 정합: `launcher_child_pid`는 서버가 알 수 없는 값이므로 `instance.json` 필드에서 빼고 실행기 메모리와 `launcher.log`에만 둔다(D2, Plan K7·L13). `Sec-Fetch-Site` 불일치와 실행기 전용 거절의 고정 코드(`origin_rejected`, `launcher_only`)를 정했다(Spec AC-04).

### A5 · 2026-12-06 · revision 4 후보 독립 검토 FAIL 반영 (Spec revision 5)

revision 4의 고정 후보 `e1d0615692d7a13f49455e867a09683623953961`(tree `f1063b0f…`)의 독립 검토(Orca Task `task_d1b20214636d`, 배정 `ctx_1b266426a34b`)는 FAIL이었다. 원본 메시지는 `msg_998c87111584`, 차단은 2건이다. 코디네이터는 원인을 "같은 서버에서 살아 있는 세션의 유효성과 탭 상태를 동일하게 취급했고, 같은 결과 코드가 첫 알림과 마지막 알림에서 다른 조작을 제공하는데도 코드 하나만으로 표시 규칙을 정함"으로 정리했다. 사용자는 유효한 증명이 남은 복원 탭을 계속 쓰고, 세션 끝내기·만료·서버 재시작 뒤에는 바로가기로 자동 재입장하는 방안을 골랐다. 네 작업 단위와 Route는 그대로다. 반영은 [TASK-LOUNGE-WEB-G0-REOPEN-001](../tasks/task-lounge-web-g0-reopen-001.md)에서 R1–R3으로 부른다.

| 항목 | revision 4 | 변경 |
| --- | --- | --- |
| R1 세션 유효성과 탭 상태 | AC-04·D3은 탭을 닫거나 복원하면 증명이 없다고 보았고, AC-11 4단계는 닫기 전 증명의 거절을 요구했다. 그러나 A7·A14는 같은 서버의 세션이 탭과 무관하게 남는다고 보았다. 쿠키 이름이 하나라 새 교환이 다른 탭의 쿠키를 덮어썼다. 라운지의 "로그아웃"과 공급자 로그인·Windows 로그아웃이 같은 낱말을 썼다. | 유효성은 제시한 증명의 상태로만 정한다. 세션 상태표(증명 없음·복원 탭 유효·만료·명시적으로 끝남·이전 인스턴스·여러 세션), 세션별 쿠키 이름, `session_ended`, 끝난 세션 기록, 상한 초과는 가장 오래 쓰지 않은 세션. 용어 구분표(자동 입장·세션 끝내기·라운지 종료·공급자 로그인·Windows 로그아웃). Spec AC-04·AC-05·AC-01·AC-11 4·5단계, D3, Plan A7·A11·A14·A18–A20 |
| R2 첫 알림과 결과 알림 | 코드표 하나가 코드별 버튼을 정했다. 다시 시도 뒤 `lounge_unresponsive`가 나오면 표는 예·아니요를, 결과 알림 규칙은 확인만을 요구했다. 복구 중 종료 중·시작 중·시작 실패가 되는 경우의 결과가 표에 없었다(L21의 `lounge_stopping` 포함). | (코드, 단계) 키의 첫 알림 표(7개)와 결과 알림 표(9개). 다시 시도는 판정 1회, 복구는 닫힌 8개 결과. 결과 알림은 확인 하나 뒤 끝. D11 `Outcome`에 `stage`, 뮤텍스 이름에 단계. Spec AC-02 복구 2·3·7단계, AC-13, Plan N2·N3·N6·N9·N10·N12·N13·L21·L27·M1 |
| R3 정지·재시작 결과 | stop 결과를 "셋"이라 하고 네 개를 적었다. 시작 중·응답 불능 서버에 대한 stop·restart와 확인 없는 `recover`의 결과가 없었다. | stop 결과표(8개, 종료 요청은 정상 서버에만 1회, 강제 종료 0). restart는 stop 성공 뒤 판정 1회, 새 서버 최대 1. `recover`의 정상 서버 결과. Spec AC-02, D2 "정상 종료와 재시작", Plan L26·L28 |

A4 표의 "stop·restart 결과 셋"은 revision 4 당시 기록으로 남기며 R3이 대체한다. O4·O7 결정, D1(금고 분리)과 특권 확인 토큰은 바꾸지 않았다.

### A6 · 2026-12-06 · revision 5 후보 독립 검토 FAIL 반영 (Spec revision 6)

revision 5의 고정 후보 `9060f4e305dd5d4516e3066ec03755eef5176bbc`(tree `dc724d33…`)의 독립 검토는 FAIL이었다. 원본 메시지는 `msg_19ab2e88e1ef`이고 R1(로그인 없는 재입장·유효 세션 보존)에는 차단 지적이 없었다. 코디네이터가 정리한 원인은 두 가지다. 아이콘의 판정 1회에는 서버 시작과 브라우저 열기가 들어 있는데 읽기 전용 진단도 같은 절차를 참조했다. 최종 알림 코드의 출처를 아이콘·다시 시도 경로로만 계산해 창 없는 CLI의 실패(`lounge_stop_timeout`)를 놓쳤다. 반영은 [TASK-LOUNGE-WEB-G0-REOPEN-001](../tasks/task-lounge-web-g0-reopen-001.md) 2회차에서 R4·R5로 부른다. 네 작업 단위, Route, 사용자의 재개 세션 결정은 그대로다.

| 항목 | revision 5 | 변경 |
| --- | --- | --- |
| R4 창 없는 CLI의 최종 표시 | 콘솔 없는 `stop`·`restart`·`recover`의 실패는 "결과 알림 형식"으로 보인다고만 했고 `lounge_stop_timeout`은 결과 알림 표에 없었다. 콘솔 문구는 결과 알림 본문을 바꿔 쓰는 규칙이라 정본이 둘이었다. N13은 판정 1회·복구·stop의 목록만 비교했다. 진단 식별자를 stop의 다음 행동과 실행기 상태표가 각자 다르게 가리켰다. | Spec AC-13 표시 대상 표(호출 × 콘솔 유무 × 성공·그 밖)와 명령 결과 표(`command` 단계, 11개 코드, `lounge_stop_timeout` 포함). 무알림은 표에 적은 성공 코드에만. D11 `stage`에 `command`, `FileNotifier` 기록에 호출. 진단 식별자는 확인 없는 `recover`의 응답 불능 결과에서만 만들고 콘솔에만 출력. Plan N2·N10·N13·N14·L24 |
| R5 복구 진단의 부작용 | 확인 없는 `recover`가 판정 1회를 해서 서버 없음이면 서버를 시작하고 브라우저를 열 수 있었다. | Spec AC-02 "복구 진단" 표(데이터 홈 사용 불가·잠금 사용 중·서버 없음·기록 손상·시작 지연·정상·종료 중·응답 불능, 대기 중 잠금 해제는 서버 없음). 서버 시작·입장 토큰·브라우저·종료 요청·핸들 열기·강제 종료·상태 기록 쓰기 0. 동의 전과 동의 뒤의 효과 분리. D2 복구 0단계(진단 함수는 시작·브라우저·종료 어댑터를 받지 않음). Plan L26 |

D1(금고 분리)과 특권 확인 토큰, D3의 세션 상태표와 R1 계약, O4·O7 결정은 바꾸지 않았다. revision 6은 새 시간 상한이나 개수를 더하지 않는다. 복구 진단은 기존 O7 값(시작 대기 20초, 종료 대기 15초, `hello` 2초×3, 시작 정체 120초, 종료 정체 60초)만 쓴다.

### A7 · 2026-12-06 · revision 6 독립 검토 FAIL 반영 (Spec revision 7)

Codex 판정 `msg_3e7ddbfe1e96`의 다섯 지적은 [명령 계약 Task](../tasks/task-lounge-web-g0-command-001.md)에 기록했다. D2·D11은 호출 분기(O02·S01·D01·C01), 진단 식별자(D06), 동의 전 효과(O07·O09·D01–D06), 이력에 맞는 상태 문구(S04 → O05, S05·S07), 브라우저 실패 뒤 수동 조치(O09)를 AC-13에서 참조한다. 이전 사용자 결정과 O4·O7은 유지하며 이 개정은 proposed다.

### A8 · 2026-12-06 · revision 7 독립 검토 FAIL 반영 (Spec revision 8)

`msg_38f3f6f06518`의 세 지적을 [명령 계약 Task](../tasks/task-lounge-web-g0-command-001.md) 2회차에 연결한다. D9의 실제 바로가기 관측은 K1에서 확인한 파일과 증거를 I1에서 재사용한다. D2·D11은 [AC-13 C06](../specs/lounge-web-001.md#lounge-command-matrix)의 교체 서버 무응답을 종결 결과로 처리한다. L16과 L27(h)는 C05·C06의 서로 다른 이력에 같은 실패 안내가 맞는지 검사한다. D06·S05·S07의 표와 문구 검사는 Task의 두 독립 오류 주입으로 재현한다.


### G0 결정 · 2026-12-06

사용자는 개정 8의 D1·D2·D3·D7·D11·O1과 단위 1 착수를 승인했다. 코디네이터는 D4–D6·D8–D10과 O7의 초기값을 채택했다. O4의 M1은 격리한 Windows 폴더에서 실제 바로가기와 대화상자를 관측한다. K2/K3는 런타임 prefix, K7은 실제 서버 PID의 이미지와 생성 시각으로 판정한다. 근거와 후속 관측은 [단위 1 Task](../tasks/task-lounge-web-unit1-001.md)에 연결한다.

### A9 · 2026-12-06 · FIX-004 후 사용자 결정 (Spec revision 9)

구형 probe와 최초 게시 전 구형 서버는 모두 byte 0을 점유할 수 있다. 첫 획득이 거절된 뒤 잠금이 비었다는 관측만으로는 두 경우를 구분할 수 없다. 사용자는 D2의 실행 계약을 같은 버전으로 한정하고 업데이트 순서를 정했다. 혼합 버전 판별기를 추가하거나 경합 종료 코드 21을 바꾸지 않는다. D4·D5와 AC-03의 영구 ID, 확인 재연결 및 저장 이력 계약은 계속 적용한다. 네 정정과 지원 범위 밖 한 사례의 검토 근거는 [버전 결정 Task](../tasks/task-lounge-web-unit1-version-001.md)에 있다.

### A10 · 2026-12-07 · 단위 2 G2 사용자 결정 (Spec revision 10)

사용자는 단위 2 착수(G2)에서 라운지 AI를 Codex와 Claude **둘 다** 지원하기로 정했다. O2·O3을 닫고 Spec AC-05~07을 개정 10으로 고쳤다. 구현 기준은 G1 대상 후보 `d33f9b3b15f2fb56cb02c3a36d0da585bc3a2045`이며 추적은 [단위 2 Task](../tasks/task-lounge-web-unit2-001.md)에 있다. 네 작업 단위와 D1~D11, O4·O7 결정은 바꾸지 않는다.

| 항목 | 개정 9까지 | 개정 10 |
| --- | --- | --- |
| 라운지 AI 수 | "사용자가 고른 지원 CLI 하나" | Codex와 Claude를 나란히 표시하고 호스트별로 다시 확인한다. 한 호스트의 관측은 다른 호스트를 바꾸지 않는다 |
| 상태 명령(O2) | 미정 | `codex login status`(0.174.0), `claude auth status --json`(2.1.332). 고정 argv, 셸 없음, 10초 상한. 공식 구독만 `logged_in`. 해석 못 함·실패·시간 초과는 `unknown`. 정규화 값만 `lounge.sqlite3`의 `provider_status`에 둔다 |
| 설치 항목(O3) | 제안 | baton-flow를 `--host codex` 또는 `--host claude`와 `--destination <프로젝트 루트>`로만. 미리보기는 설치기의 원본 검증 함수로 파일·대상 상태를 읽고 실행하지 않는다. 승인은 (세션, `install`, 프로젝트·호스트·위치, revision)에 묶인 단위 1 확인 토큰이다 |
| 프로젝트 설정 | 정본 위치 미정 | 프로젝트 Markdown의 `baton-policy` 블록 하나와 `baton-routing.md`의 `[active]`만 쓴다. 읽은 해시에 묶고 409에는 차이를 보인다. 없음·여럿은 명시 상태이며 저장하지 않는다 |
| 중복 제출 | "같은 승인을 두 번 보내도 한 번만" | 확인 토큰은 판정에서 소모된다. 같은 세션이 같은 승인을 다시 보내면 서버 메모리의 결과를 `replayed`로 돌려주고, 처리 중이면 409다. 서버가 다시 시작되면 기록과 토큰이 함께 사라지므로 새 미리보기가 필요하다 |
| AI 설정 요청 | 대상·목적·권한 전달 | 목적별 쓰기 경로 하나, 네트워크·인증 값 없음, 구독 로그인된 호스트만. 주입한 실행기에만 넘기고 없으면 요청문을 사용자에게 준다. 단위 3의 실행 기계는 쓰지 않는다 |

**개정 11 정정(A11):** 위 표의 "개정 10" 열 가운데 라운지 AI 두 호스트, 쓰기 범위(정책 정본 한 곳·`baton-routing.md`·승인한 호스트 스킬 폴더), 기존 설치기와 두 대상만 사용자 G2 결정이다. 상태 명령·버전은 G2 배정 지시 값, 정책 블록 형식·찾는 위치·재생·AI 요청 대체 방식은 작성자 구현 선택이었다. 이 표는 당시 기록으로 남긴다.

남은 위험: 상태 명령의 출력 형식은 G2 배정 지시의 버전 기준이며 에이전트는 실제 CLI를 실행해 대조하지 않았다(자격 상태 접근 금지). 다른 버전은 같은 엄격한 해석을 적용하고 "검증 버전과 다름"을 함께 표시한다. 외부 편집기가 해시 확인과 교체 사이에 쓰는 경합은 막을 수 없으며, 교체 뒤 다시 읽은 해시가 다르면 `changed_after_write`로 보인다. 설치는 활성 확인 뒤 실행하며 그 사이 프로젝트가 옮겨지는 경우 설치기의 링크·위치 검사에 기댄다.

### A11 · 2026-12-07 · 단위 2 독립 검토 FAIL 정정 (Spec revision 11)

후보 `f172ed3a`(tree `0d40063b`)의 Claude 독립 검토 `ctx_4d29bf0ec7b9`(`msg_fa024337db7e`)는 FAIL이다(High 2, Medium 2, Low 3, Nit 2). 검토자는 선택 시험 89건 통과와 `check_sdd --base d33f9b3b` PASS를 함께 기록했다. 정정은 [정정 Task](../tasks/task-lounge-web-unit2-fix-001.md)가 소유하며 D1~D11, O4·O7, 네 작업 단위는 바꾸지 않는다.

| 지적 | 정정 |
| --- | --- |
| F1·F7 기존 정책 문서를 읽지 못함 | SETUP 5절의 실제 정본을 찾는다: 지침이 가리키는 Markdown(하위 폴더), `.baton/project.md`, 블록 문서. 굵은 키·표·대소문자를 읽고 펜스 안 예시는 무시한다. 바뀐 값 범위만 쓴다 |
| F3 AI 요청이 경쟁 정본을 만듦 | AI 요청은 확인된 같은 정본만 대상으로 하고, 정본이 없거나 여럿이거나 읽기 전용이면 거절한다. 여럿이면 사용자가 라운지에서 한 곳을 지정한다(라운지 레지스트리, 프로젝트 파일 없음). AGENTS·CLAUDE는 쓰지 않는다 |
| F2 승인된 AI 요청이 전달되지 않음 | 배포 서버가 `AiDelivery`로 선택한 구독 CLI에 실제로 보낸다. 모델은 빈 임시 폴더에서 도구 없이(Codex는 읽기 전용 sandbox) 제안만 하고, BATON이 검사해 승인한 문서·revision에만 적용한다. 작업으로 추적하고 끝난 뒤에만 다시 읽는다 |
| F4 작성자 선택을 사용자 승인으로 기록 | Spec AC-05~07을 개정 9 원문과 G2 결정으로 되돌리고 구현 선택을 별도 절로 옮겼다. O2·O3 결정자를 나눴다. A10은 당시 기록으로 남긴다 |
| F5 토큰 소모와 실행 기록 사이 403 | 세션 저장소가 토큰을 소모하는 같은 잠금 전이에서 실행 기록을 남긴다(`authorize(on_consume=...)`) |
| F6 재시도가 모든 호스트를 다시 미리보기 | 실패한 카드의 호스트만 다시 미리보기 하고 그 카드만 바꾼다 |
| F8 미리보기가 바이트코드를 씀 | 설치기를 해시한 바이트에서 직접 컴파일해 `__pycache__`를 남기지 않는다 |
| F9 프로젝트 참조 문서를 기본 제공으로 표시 | `project_reference` 출처로 경로와 함께 표시한다 |

### A12 · 2026-12-07 · 정정 후보 독립 검토 FAIL 반영 (Spec revision 12)

정정 후보 `a5076e68`(tree `3d624743`)의 Claude 독립 검토 `msg_f5729894fa86`(Orca 배정 `task_5b9963cc73ee`/`ctx_5b7d2c56c033`)는 FAIL이다(High 1, Medium 2, Low 2, Nit 2). 검토자는 4개 라운지 모듈 101건 통과와 `check_sdd` PASS를 함께 기록했다. 반영은 [FIX-002](../tasks/task-lounge-web-unit2-fix-002.md)가 R1–R6으로 소유한다. AC-05~07 본문과 G2 결정, A11의 F1–F9 정정은 그대로다.

| 지적 | 결정 |
| --- | --- |
| R1 High · AI 전달이 구독 전용 경계를 강제하지 않음 | `quota_window`의 과금 규칙(`billing_findings`)과 인증 판정(`subscription_auth`)을 모듈 함수로 꺼내 두 경로가 같은 함수를 쓴다. 미리보기와 실제 실행 직전에 같은 실행 파일·환경·설정으로 과금·버전·제어 옵션·로그인을 확인하고, 하나라도 모르면 보내지 않는다. 하위 프로세스는 두 호스트의 `STRIP_ENV`와 비밀처럼 보이는 이름을 물려받지 않는다 |
| R2 Medium · Task 문서를 정본으로 찾아 고침 | Task 문서·Task 이력은 발견·지정·승인·저장·AI 쓰기·최종 적용에서 정본이 아니다. 문서의 SDD 메타데이터, `tasks` 폴더, 재개 카드 표지로 판정한다. 문장 정책 줄은 바꾸지 않는다(R5 포함) |
| R3 Medium · Codex 권한 표시가 실제보다 강함 | Claude는 설치된 2.1.332 도움말의 제어(`--tools ""`·`--strict-mcp-config`·`--safe-mode`·`--restricted`·`--disable-slash-commands`·`--permission-prompts none`)로 표시한 권한을 강제한다. Codex 0.174.0에는 모델의 파일 읽기를 막는 문서화된 제어가 없어 표시를 약하게 바꾸지 않고 AI 요청을 실행 전에 거절한다. 코디네이터가 사용자 결정 전까지 이 차단을 유지하라고 전달했다 |
| R4 Nit · 표시한 CLI와 실행한 CLI가 다를 수 있음 | 상태 확인이 AI 요청과 같은 실행 해석을 쓰고 실행 파일을 보인다. 확인 지문(실행 파일·버전·설정 해시)이 승인 뒤 바뀌면 보내지 않는다 |
| R6 Nit · 요청문에 로컬 절대 경로 | 프로젝트 이름만 보낸다 |

당시에는 Codex 격리 범위가 미정이었고 실제 CLI·모델 관측은 하지 않았다.

### A13 · 단위 2 후속 격리 평가 (2026-12-07)

사용자는 기존 파일 접근 범위를 유지하는 별도 Codex 격리 평가를 승인했다. 격리가 입증될 때까지 Codex AI 설정 요청은 확인 토큰 발급과 프로세스 시작 전에 거절한다. 두 호스트의 상태 확인과 설치는 계속 지원한다. 관리 정책이 있는 Claude 환경에서는 정책과 관리 플러그인의 hook이 적용될 수 있음을 승인 전에 표시한다. 다섯 수정과 시험 근거는 [FIX-003](../tasks/task-lounge-web-unit2-fix-003.md)에 둔다.

남은 위험: 두 CLI의 비대화 실행 인자와 출력 형식은 기존 어댑터 경로의 재사용이며 이번에 실제 CLI로 관측하지 않았다(실제 모델 호출 금지). Codex는 도구를 끄는 인자가 없어 읽기 전용 sandbox와 빈 임시 폴더로 한정한다. 서버가 AI 작업 중에 종료되면 그 작업 기록은 사라지고 하위 프로세스는 실행기의 작업 객체 정리에 기댄다.

### A14 · 2026-12-07 · G3 단위 3 중복 실행 방지·복구 설계 보완 (Spec revision 14)

> **이력(대체됨).** 이 절은 G3 1회차 문서 후보 `dc6b22db`의 내용이다. 그 후보의 독립 검토는 FAIL(지적 6건)이었다. A15가 이 절 전체를 대체하므로 이 절은 구현 근거가 아니다. 120초 관측 창 뒤 재실행, local runtime 한정, Orca 안내 전용, `breakaway=false` 실행 허용은 폐기되었다.

G3 착수 조건(Plan)의 D6–D8 재검토다. 결정 메모 4절의 9개 기준을 실제 코드(base `fe38a68`)와 대조했다. 그 결과 4번 공백(`create`와 `run` 사이)이 있어 D8을 보완한다. 대조표, 승인 조건 G3-1…G3-9, 합성 사례 C01–C45는 [G3 설계 Task](../tasks/task-lounge-web-g3-design-001.md)에 있다. 이 절은 **작성자 설계**이며 사용자 결정이 아니다. 단위 3 구현은 이 설계가 작성자와 분리된 독립 검토에서 PASS를 받은 뒤에만 착수한다(2026-12-07 사용자 조건). D1–D5·D9–D11, O4·O7과 단위 2 결정은 바꾸지 않는다.

**A14-1 원장 열과 멱등 키.** 단위 1 `requests` 행(`request_id` 기본키, 프로젝트·루트·`task_id`·출처 식별)에 단위 3이 열을 더한다. 더하는 열은 다음과 같다.

- 고정 필드: 종류, 허용 범위, AI 조합, 템플릿 상대 경로와 내용 SHA-256
- `body_json`과 `body_sha256`: `create`에 넘기는 정확한 바이트
- `fixed_sha256`: 위 고정 필드와 `body_sha256`의 정규 JSON 해시
- `phase`와 `revision`
- 실행 기록: 직전 관측 `attempt`·상태, 시작 pid·생성 시각, `breakaway`
- 마지막 관측 요약과 시각, 거절 코드

멱등 키는 `request_id`다. 같은 키와 같은 `fixed_sha256`은 기존 행을 반환한다. 다른 `fixed_sha256`은 409 `request_id_conflict`이며 새 ID를 만들지 않는다. 재전송은 템플릿을 다시 조합하지 않고 `body_json`을 그대로 보낸다. 원문 출력·이메일·토큰은 저장하지 않는다(D10).

**A14-2 단계와 기록 시점.** 모든 전이는 `BEGIN IMMEDIATE` 안의 조건부 갱신(`request_id`·현재 `phase`·`revision` 일치)이다. 커밋이 실패하면 다음 외부 호출을 하지 않는다.

| 단계 | 기록 시점 | 뜻 |
| --- | --- | --- |
| `submitting` | `create` 호출 **전** INSERT | 고정 필드와 본문이 확정됨. managed 행 존재는 모름 |
| `submitted` | `create`가 같은 `task_id` 행을 돌려준 **뒤**, 또는 관측에서 행 발견 | managed 행 존재 확정. 라운지 실행 기록 없음 |
| `not_submitted` | 이전 인스턴스의 `submitting`을 관측했더니 `unknown_task` | 관측 시점에 행 없음 |
| `create_rejected` | `create`가 고정 오류 코드로 끝남 | 등록 거절. 코드 보존 |
| `launching` | 실행 직전 관측(READY·lease 없음·예산 남음) **뒤**, `Popen` **전** | 시작 의도와 직전 `attempt` 확정 |
| `launched` | `Popen` 반환 **뒤** | 분리 프로세스 생성 확정(pid·생성 시각·breakaway) |
| `launch_failed` | `Popen`이 두 플래그 조합 모두 `OSError` | 프로세스 없음 확정 |
| `launch_unknown` | 이전 인스턴스의 `launching`에서 시작 증거가 없음 | 시작 여부 불명 |

**A14-3 관측만으로 확정하는 것과 불명.** 확정할 수 있는 사실은 다음 네 가지다.

- managed 행 존재. 행은 삭제되지 않는다.
- `status --task`가 돌려준 상태·lease·`attempt`·`result.uncertain_dispatch`, `result.runtime`의 단계·`dispatch_id`
- `Popen` 실패
- 같은 인스턴스가 쥔 `Popen` 핸들의 종료

`unknown_task`는 관측 시점의 "행 없음"이다. 다만 살아남은 `create` 자식이 늦게 커밋할 수 있다. job 할당이 조용히 실패하는 경우(`execution.py:86`–`93`)다. 그래서 `not_submitted`의 재전송은 같은 본문이라 멱등이고, 실행 전에 다시 관측해 행을 확인한다. 위 네 가지 밖의 경우는 불명이다. `status` 오류·시간 초과(`observation_failed`), 시작 증거 없는 `launching`이 여기에 든다. 불명 상태의 사용자 행동은 "다시 관찰" 또는 확인 1회 뒤 호출 1회뿐이다.

**A14-4 실행 수단.** 대상 루트를 cwd로 한다. `run`만 분리 시작한다. argv는 `[전용 인터프리터, -m, baton, run, --task, LOUNGE-<id>]`이고 셸 없이, 표준 입출력 DEVNULL과 `close_fds`로 실행한다. 플래그는 `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB`이며 거부되면 breakaway 없이 한 번 다시 시도하고 `breakaway=false`를 기록한다. 짧은 명령(`create`·`status`·`report`·`resume`·`retry`)은 `execution.run_process`로 실행하며 상한 60초(초기값)다. 상한을 넘으면 job이 자식을 끝내고, 결과는 불명이므로 바로 `status`로 확인한다. 기록 pid는 venv 리디렉터일 수 있어 lease pid와 다를 수 있다. 그래서 표시와 동작 제안에만 쓰고 lease와 비교하거나 종료하지 않는다. 라운지는 어떤 프로세스도 종료하지 않는다(D2의 서버 PID 하나 예외만 유지).

**A14-5 Orca 행.** 단위 3 라운지는 Orca 행을 만들지 않는다(A14-7). 그래도 Orca 행을 관찰하면 lease가 남은 동안 `resume`·`retry`·`run`·`reconcile`·`ingest`를 하나도 실행하지 않는다. 화면은 binding 단계별로 다음 사실과 입력을 안내한다.

- `submitted`·`running`이고 `dispatch_id`가 있으면 `실행 중`이다. 정산은 Orca 알림을 받은 쪽이 `baton runtime ingest --task T --request <file>`로 한다. 파일은 `{"dispatch_id": D, "event_id": …, "sequence": 1 이상 정수, "role": "author"}`이고 `dispatch_id`는 binding과 같아야 한다. Orca가 종료 상태일 때만 반영된다. 라운지는 영수증을 만들지 않는다.
- `unknown`·`submitting`이고 `dispatch_id`가 있으면 `확인 필요`다. 채택은 `runtime reconcile`에 `{"adopt_unknown": true, "dispatch_id": D}`를 넘긴다. Orca에서 읽은 dispatch·workspace·run이 binding과 같아야 한다.
- `unknown`·`submitting`이고 `dispatch_id`가 없으면 `확인 필요`다. 사용자가 Orca에서 해당 작업자가 없음을 직접 확인한 뒤에만 `{"confirmed_not_started": true, "operator": <식별자>}`를 넘긴다. 결과는 `BLOCKED`이며 작업자를 시작하지 않는다(FLOW-001-AC-03).

Orca lease에 `resume --recover-running`을 제안하지 않는다. store도 `orca_settlement_required`로 거절한다(`managed.py:434`–`436`). 이미 진행 중인 dispatch는 `runtime.dispatch`가 반복하지 않는다(`runtime.py:445`–`446`).

**A14-6 복구와 확인 묶음.** 확인 토큰(단위 1)은 (세션, 동작, `request_id`, 관측 스냅숏 해시)에 묶는다. 스냅숏은 상태·lease 유무·`attempt`·`uncertain_dispatch`·binding 단계·`dispatch_id`·기록 프로세스 생존이다. 실행 직전 다시 관측해 다르면 409 `observation_changed`이고 호출은 0이다. 확인 한 번에 CLI 호출 한 번이다. 같은 확인의 재전송은 첫 결과를 돌려준다.

| 관측 | 화면 | 확인 뒤 호출 |
| --- | --- | --- |
| local, `uncertain_dispatch` | 확인 필요 `uncertain_dispatch_requires_review` | `resume --task T --recover-running` |
| local lease, 기록 프로세스 종료 | 확인 필요 `recovery_confirmation_required` | `resume --task T --recover-running`. `worker_still_alive`면 그대로 확인 필요 |
| local FAILED·BLOCKED·INTERRUPTED, lease 없음 | 실패 | `retry --task T`(플래그 없음) |
| `submitted`·`not_submitted`·`launch_failed`·`launch_unknown`(관측 창 경과)·`launch_exited_before_start` | 확인 필요 | `not_submitted`는 `create`(저장 본문), 나머지는 `launching` 기록 뒤 분리 `run` |
| Orca lease | 확인 필요 또는 실행 중 | 없음(A14-5 안내) |

`resume`·`retry`는 상태만 `READY`로 바꾼다(`managed.py:420`–`448`). 실행은 별도 확인의 `run`이다. 실행 시작 관측 창은 120초(초기값)다. 그 안의 `launch_unknown`은 "다시 관찰"만 허용한다. 창이 지나 늦게 시작된 자식이 있어도 task 실행 잠금과 `claim`의 READY 검사가 두 번째 시도를 막는다. 표시 상태(AC-10)는 다음과 같다.

- 대기: 같은 인스턴스의 `submitting`·`submitted`·`launching`과 READY
- 실행 중: `PLANNING`·`RUNNING`·`VALIDATING`·`RETRYING`의 lease
- 입력 필요: `WAITING_FOR_APPROVAL`·`REVIEW_REQUIRED`·`WAITING_FOR_PROVIDER`·`QUOTA_EXHAUSTED`·`PAUSED`. 라운지 동작은 없고 안내만 한다.
- 완료: `COMPLETED`
- 실패: `FAILED`·`BLOCKED`·`INTERRUPTED`·`CANCELLED`, `create_rejected`의 검증 오류
- 확인 필요: 그 밖의 모든 경우

**A14-7 runtime 범위.** 라운지 본문은 local runtime과 기존 provider(구독 Codex CLI, 시험은 `mock`)만 쓴다. `routing`·`gms`는 쓰지 않는다. Orca 본문의 필수 식별자 출처가 없기 때문이다(O8). 단위 2의 Codex 거절은 AC-07 AI 설정 요청에만 적용한다. 단위 3 요청과 AC-10 읽기 전용 AI 조회는 기존 managed `run`의 sandbox·scope 규칙을 그대로 쓴다(코디네이터 확인 항목).

**A14-8 다중 프로젝트와 지속성.** 모든 관찰·복구·실행은 그 행의 기록 루트를 cwd로 한다. 그 전에 기록한 출처 식별을 다시 확인하며, 다르면 `repository_missing`이고 호출은 0이다. 활성 프로젝트 전환은 어떤 행도 바꾸지 않는다. 재시작 시 자동 호출은 이전 인스턴스의 진행 행에 대한 `status --task`뿐이다. `status`는 대상에 빈 managed 저장소 폴더를 만들 수 있다(`managed.py:226`–`234`)는 부수 효과가 있다. 원장 행은 라운지가 지우지 않는다.

남은 위험: 늦은 `create` 커밋은 막지 않고 멱등으로 흡수한다. breakaway가 거부되면 라운지 서버가 속한 job이 닫힐 때 `run`도 끝날 수 있어 기록하고 고지한다. `pythonw` 리디렉터 때문에 기록 pid로는 생존만 근사한다. 판정의 최종 근거는 store의 `worker_still_alive`다.

### A15 · 2026-12-07 · G3 2회차 · 실행 세대·소유 증거·역할별 복구 입력 (Spec revision 14 2회차)

A14 후보 `dc6b22db`의 독립 검토는 FAIL이었다. 지적은 6건이다: ① 120초 뒤 지연 자식의 claim, ② 데이터 일치와 실행 소유의 혼동, ③ 복구 확인의 시도 결속, ④ breakaway 거부 뒤의 수명, ⑤ Orca 역할·소유권·입력, ⑥ O8·AI 조회의 제품 계약. 이 절은 A14 전체를 대체한다. 반례별 대응과 합성 사례는 [G3 설계 Task](../tasks/task-lounge-web-g3-design-001.md)에 있다. AC-08~10 본문, D1–D5·D9–D11, O4·O7, 단위 2 결정은 바꾸지 않는다.

**A15-0 출처 구분.** 다음을 섞지 않는다.

| 출처 | 내용 |
| --- | --- |
| 사용자 결정 | AC-08~10(개정 8 승인), D7(실행 수명·진입점), O5, G2 범위 수락, 단위 3 구현은 이 설계의 독립 PASS 조건부 |
| 코디네이터 결정(2회차 배정 `task_93ad9ef95a59`) | 기존 AC-08~10과 모델·역할 선택을 유지한다. local 전용 축소와 다른 모델 대체를 하지 않는다. O8은 범위 축소가 아니라 신뢰 가능한 입력·권한의 출처 문제다 |
| 입력 자료 | 결정 메모 4절 9개 기준, 1회차 검토 지적 6건 |
| 작성자 설계(독립 검토 대상) | 아래 A15-1~A15-10의 방법. 그중 사용자 결정이 필요한 것은 A15-3(D7 정밀화), A15-6(선행 계약 채택), A15-7(O8 방법)이며 "제안"으로 표시한다 |

**A15-1 원장의 비교 단위.** 단위 1 `requests` 행에 열을 더한다. 고정 필드는 프로젝트 ID, 정규화 루트, 제출 당시 저장소 식별(fs·git dir·git common), Task ID, 종류, 허용 범위, AI 조합, 템플릿 상대 경로와 내용 SHA-256, 보낼 원시 본문(`body_json`)이다. AI 조합은 runtime, 역할별 provider·model·effort, Orca 식별자를 포함한다. 해시는 둘이다.

- `request_sha256`: 고정 필드와 원시 본문의 정규 JSON 해시. 원장 멱등 키(`request_id`)의 비교 대상이다.
- `managed_hash`: `create`가 돌려준 행의 `hash`. 기본값·routing을 적용한 managed 정규 본문의 digest다.

같은 `request_id`에 다른 `request_sha256`이면 409 `request_id_conflict`이다. 프로젝트나 루트만 달라도 같다(managed 본문이 같아도). 증거는 세 가지로 따로 표시한다.

1. **데이터 일치.** `create`가 그 행을 돌려주거나 관측한 `hash`가 `managed_hash`와 같을 때다. 등록 주체는 증명하지 않는다.
2. **현재 시도 관측.** `status`의 상태·`attempt`·`lease`·`pid`다. 누가 claim했는지는 증명하지 않는다.
3. **라운지 실행 소유.** A15-3의 세대 기록만 해당한다.

비교할 수 없거나 불일치하면 실행·복구는 0이다.

**A15-2 단계와 기록 시점.** 전이는 모두 `lounge.sqlite3`의 `BEGIN IMMEDIATE` 조건부 갱신이다. 조건은 `request_id`, 현재 단계, `revision`, 대상 세대다. 커밋이 실패하면 다음 외부 호출은 0이다.

| 단계 | 기록 시점과 조건 | 다음 |
| --- | --- | --- |
| `submitting` | 첫 제출 또는 재전송 확인. `create` **전** | `create` 1회 |
| `submitted` | `create` 응답의 행 `hash`를 `managed_hash`로 기록. 또는 재시작 대조(`status`만)에서 데이터 일치 | 첫 제출이면 같은 확인으로 실행, 그 밖은 실행 확인 대기 |
| `not_submitted` | 이전 인스턴스 `submitting`의 `status`가 `unknown_task` | "다시 보내기" 확인 → `create` 1회만 |
| `create_rejected` | `create`의 고정 오류(`task_id_conflict` 포함) 또는 재시작 대조의 본문 불일치 | 없음. 새 ID 0 |
| `launching(g)` | 실행 직전 관측(READY, lease 없음, `attempt = a`, `hash = managed_hash`, 예산 남음, Orca binding 정산됨) 뒤. 세대 `g`와 기대 `attempt = a`를 기록. 대리자 생성 **전** | 대리자 생성 1회 |
| `runner_started(g)` | **대리자 자신**이 시작 직후 `launching(g) → runner_started(g)`로 바꾼 경우. 자기 pid·생성 시각을 함께 기록 | 대리자가 `baton run` 1회 |
| `revoked(g)` | 사용자가 시작 불명 세대의 재시작을 확인함. `launching(g)` → `revoked(g)` | 새 세대 `launching(g+1)` |
| `run_finished(g)` | 대리자가 `baton run`의 종료 코드와 결과 요약(상태, 마지막 `attempt`, 오류 코드)을 기록 | 관측 |
| `launch_blocked` | 대리자 생성 전 수명 보장 실패(A15-4) 또는 생성 `OSError` | 원인 해소 뒤 실행 확인 |

라운지는 원시 본문을 기본값까지 모두 적어 보낸다. 대상은 `execution`의 provider·fallback·시도·시간·sandbox·allow_fallback·runtime과 정규 상대 경로의 범위다. 그래서 `validate`가 더하는 값은 routing 등록 결과뿐이다. 그 결과는 `routing_selection`, 그리고 routing이 정하는 author provider·model·effort와 `orca.review_*`이다.

이전 인스턴스의 `submitting`은 재시작 때 `status --task`만으로 대조한다. `create` 재호출은 0이다. 행이 있으면 행의 `task`를 원시 본문과 비교한다. routing 등록 결과 키를 뺀 나머지가 모두 같고, routing 결과가 미리보기의 역할별 tuple과 같으면 데이터 일치다. 이때 행의 `hash`를 `managed_hash`로 기록하고 `submitted`가 된다. 다르거나 모르는 키가 있으면 `create_rejected(managed_body_mismatch)`이고 실행은 0이다. 실행 직전에는 매번 `hash = managed_hash`를 확인한다. 외부 `provider`·`priority` 변경(`managed.py:450`–`482`)은 불일치로 막는다.

**A15-3 실행 대리자와 단일 사용 세대(제안, D7 정밀화).** D7의 managed 진입점 `baton run --task T`와 argv는 그대로다. 라운지 서버는 `baton run`을 직접 띄우지 않는다. 대신 라운지 소유의 실행 대리자 `[전용 인터프리터, -m, baton, lounge, run-request, --request-id R, --generation g]`를 분리 시작한다.

대리자는 다음 순서로 일한다.

1. 시작 직후 원장에서 `launching(g) → runner_started(g, pid, 생성 시각)`를 시도한다. 실패하면(이미 `revoked`·다른 세대) 아무것도 하지 않고 끝난다.
2. `status --task`로 A15-2의 실행 직전 조건을 다시 확인한다. 다르면 `run_finished(g, precheck_failed)`이다.
3. `baton run --task T`를 고정 argv·셸 없음·대상 루트 cwd로 시작한다. 자식은 일시 정지 상태로 만들고, `KILL_ON_JOB_CLOSE` job 할당에 성공한 뒤에만 재개한다. 할당이 실패하면 실행 전인 그 자식만 끝내고 `child_job_unavailable`로 기록한다.
4. 자식의 표준 출력 JSON에서 상태·`attempt`·오류 코드만 기록한다.

여기서 다음이 성립한다.

- 재시작 확인은 `launching(g)`을 `revoked(g)`로 바꿀 때만 성공한다. 그러면 지연된 대리자 P는 1단계에서 끝나 claim이 0이다. P가 먼저 1단계를 통과했다면 재시작은 409 `generation_active`다. **시간은 어느 쪽도 허가하지 않는다.**
- `runner_started(g)`의 pid·생성 시각에 해당하는 프로세스가 끝났음을 OS에서 관측하면, job 때문에 그 세대의 `baton run`과 하위 프로세스도 끝난 것이다. 그 세대는 다시 claim하지 못한다. 접근 거부는 생존으로 본다.
- 자식 `run`이 결과 JSON으로 끝나면 그 실행의 claim(내부 자동 재시도 포함, `orchestrator.py:462`–`467`·`490`–`496`)은 그 자식의 것이다. 다른 주체가 중간에 claim하면 자식의 다음 claim이 `task_not_ready`로 실패한다. 오류로 끝나거나 대리자가 결과 기록 전에 끝나면 "소유 미확인"이다.
- 외부 터미널 `run`·`retry`나 `baton worker`(`orchestrator.py:925`–`944`)가 READY 행을 claim하는 것은 라운지가 막을 수 없다. 그 경우 대리자의 `run`은 `worker_busy`·`task_not_ready`로 끝나고 화면은 "다른 실행 주체"로 표시한다. 라운지 자체는 세대당 `baton run`을 최대 1회 시작한다.

**D7과의 관계(사용자 확인 필요).** D7은 "라운지가 `-m baton run`을 분리 프로세스로 시작"이라는 사용자 결정이다. 대리자를 끼우면 프로세스 구조가 바뀐다. 사용자가 이 정밀화를 거부하면 대안은 둘 중 하나다. ① 서버가 `baton run`을 직접 시작하고, 시작 불명 세대는 영구히 관찰만 한다. 그 Task의 라운지 재시작·READY 복구는 0이고 터미널 경로를 안내한다. ② 별도 managed 계약(A15-6 P1)이다.

**A15-4 분리 수명.** 서버가 job에 속하지 않으면(`IsProcessInJob` 거짓) 대리자를 `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`로 시작한다. job에 속하면 `CREATE_BREAKAWAY_FROM_JOB`를 더한다. 이 경우 미리보기 때 현재 job의 breakaway 허용을 조회한다. 허용이 확인되지 않으면 **등록 전에** 차단하고 `create`는 0이다. 실제 생성이 거부되면(`OSError`, 프로세스 생성 0) breakaway 없이 다시 시도하지 않는다. 결과는 `launch_blocked(detached_lifetime_unproven)`이고 바로가기 실행(D2 launcher)이나 터미널 경로를 안내한다. 라운지가 끝내는 프로세스는 다음 둘뿐이다.

- D2의 서버 PID
- 자기 짧은 명령 자식(`run_process` job, 상한 60초 초기값). 시간 초과 때 그 자식만 끝나며 결과는 불명이다. 자동 재호출은 0이다.

대리자와 그 `baton run`은 라운지 종료·재시작·복구로 끝나지 않는다.

**A15-5 관측 해석.** `status --task`의 종료 0과 3(`FAILED`·`BLOCKED`·`INTERRUPTED`·`WAITING_FOR_PROVIDER`)은 둘 다 행 JSON이며 유효한 관측이다(`managed_cli.py:249`–`252`). 종료 2의 `unknown_task`만 "행 없음"이다. 그 밖의 종료 2와 시간 초과는 `observation_failed`다. `status`는 대상에 빈 managed 저장소를 만들 수 있다(`managed.py:226`–`234`). `report --task`는 `reports/`와 `events.jsonl` 파생 파일을 쓴다(`managed.py:531`–`552`). 그래서 `report`는 사용자가 "결과 열기"를 눌렀을 때만 부르고, 이 부수 효과를 표시한다.

**A15-6 로컬 복구와 선행 계약.** 기존 `resume`·`retry`는 기대 `attempt`·lease·상태를 인자로 받지 않는다. 같은 트랜잭션에서 대조하지도 않는다(`managed.py:420`–`448`). 그래서 라운지의 재관측과 CLI 내부 전이 사이에 다른 운영자가 끼어들 수 있다. 그러면 확인하지 않은 시도 N+1이 READY가 될 수 있고, READY는 `baton worker`가 실행할 수 있다. 기존 CLI만으로는 시도별 복구를 보장할 수 없다.

**(b) 선행 계약이 없는 동안(기본안).** 라운지는 `resume --recover-running`·`retry`를 실행하지 않는다. 대신 다음을 보인다: 현재 `attempt`·lease 문자열·pid, 라운지 세대의 종료 증명 여부, 터미널에서 실행할 정확한 명령과 cwd, 그 명령이 바꾸는 것(READY로만 바뀌고 실행은 따로). 외부 복구로 READY가 되면 라운지는 새 실행 확인(새 세대)만 제공한다.

**(a) 최소 선행 계약(별도 L3 Task, managed 변경).** 채택하면 라운지가 시도별 복구를 확인 뒤 실행한다. 영향 범위는 `managed.py`·`managed_cli.py`·`orchestrator.py`·`runtime.py`와 기존 회귀다.

- **P1** `run --task T --expect-attempt a`: claim이 같은 트랜잭션에서 READY·`attempt = a`를 확인한다. 외부 READY에 대한 늦은 실행이 닫힌다.
- **P2** `resume --task T --recover-running --expect-attempt a --expect-lease L`
- **P3** `retry --task T --expect-attempt a --expect-state S`
- **P4** Orca: `reconcile`의 비시작 확인에 기대 `attempt`를 둔다. `intent`·`workspace`·binding 없는 lease를 정산하는 운영자 경로를 둔다.

어느 쪽을 쓸지는 사용자 결정이다. AC-09의 "각각 사용자 확인 뒤 실행"을 라운지 안의 실행으로 읽으면 (a)가 필요하다.

**A15-7 Orca 실행과 O8(제안, 사용자 답 전).** Orca 조합은 지원 범위에 남긴다. 다만 아래 입력이 검증되기 전에는 그 조합을 미리보기에서 차단하고 `create`는 0이다. local 등 다른 조합으로 대체해 보내지 않는다. 새 장기 자격은 저장하지 않는다. 기존 Orca 소유자와 CLI의 읽기 전용 조회만 쓴다. Orca CLI 1.4.286 도움말로 명령 존재를 확인했고 실제 실행은 하지 않았다.

| 식별자 | 출처(제안) | 검증 |
| --- | --- | --- |
| `repo_id` | `orca repo show --repo path:<정규화 루트> --json` | Orca 등록 경로가 루트와 같음 |
| `run_id` | 사용자가 고르는 기존 Run. `orca orchestration run-list --json` → `run-show --id <id> --json` | Run이 있고 종료되지 않음 |
| `coordinator_id` | 그 Run에 묶인 조정자 식별(`run-show` 표시값). 없으면 사용자가 적은 식별자를 "Orca 미검증 기록값"으로 표시 | identifier 형식. `dispatch`는 이 값을 검증하지 않는다(`runtime.py:451`, `496`, `913`) |
| 영수증 | 그 Run의 조정자가 받은 실제 `worker_done` 알림. 운영자가 붙여 넣는다 | 아래 표 |

routing은 기존 경로를 쓴다. `baton routing preview --request`로 작성·검토 tuple을 미리 보인다. 등록 뒤에는 `routing_selection`의 역할별 tuple이 미리보기와 같아야 하며, 다르면 실행 0과 재확인이다. 실행 직전 검사는 dispatch의 `check_registered`가 한다.

역할별 적법 입력과 라운지 동작(`runtime.py:98`–`109`, `425`–`605`, `608`–`660`, `870`–`921`, FLOW-001-AC-03)은 다음과 같다.

| 관측(역할 author는 `result.runtime`, reviewer는 `result.review_runtime`) | 적법 명령과 입력 | 입력 주체 | 라운지 |
| --- | --- | --- | --- |
| `running`, `dispatch_id` D, 미정산 | `runtime ingest --task T --request F`. F = `{"dispatch_id": D, "event_id": E, "sequence": n, "role": 역할}`. n > 저장 sequence. Orca 재조회의 orca task·run·workspace가 같고 owner = D이며 종료 단계여야 함 | 실제 알림을 받은 조정자(운영자) | 붙여 넣은 영수증을 `worker-show --dispatch D --full --json`(읽기)으로 대조. 일치하면 확인 뒤 1회 |
| 같은 `event_id`·같은 내용의 재생 | 같은 ingest. 상태 전이 없음. 정산 2단계 미완료면 완료만 함 | 운영자 | `settlement_pending`이면 확인 뒤 1회, 아니면 0 |
| 다른 내용의 같은 `event_id`, 작거나 같은 sequence, 다른·과거 D(`previous_dispatch_ids`), 역할·run·workspace·task 불일치 | 거절(`runtime_event_conflict`·`stale_runtime_event`·`unknown_orca_dispatch`·`orca_dispatch_identity_mismatch`) | — | 호출 0. 불일치 항목 표시 |
| `submitted`(D 저장, 소유권 재확인 전) 또는 `unknown`·`submitting`과 `workspace_id` | `runtime reconcile --task T --request F`. F = `{"adopt_unknown": true, "dispatch_id": D, "role": 역할}`. D는 저장값이거나 운영자가 Orca에서 찾은 실제 작업자. 과거 ID가 아니어야 함. run·workspace 일치, 저장소·base 일치, 소유 owned(종료 뒤 released) | 운영자(D 제공) | `worker-show`로 대조. 일치하면 확인 뒤 1회 |
| `unknown`·`submitting`, 저장 D 없음, 작업자 없음 | `reconcile` F = `{"confirmed_not_started": true, "operator": 식별자, "role": 역할}`. author는 `BLOCKED`, reviewer는 그 binding만 정산 | 그 역할 작업자가 없음을 Orca에서 직접 확인한 운영자 | (b)에서는 안내만(시도 결속 없음, P4). 0 |
| `intent`·`workspace` 단계 lease, binding 없는 lease, 실행 대리자 생존 | 기존 CLI에 적법 정산 경로 없음(`ready`는 `orca_settlement_required`, `reconcile`은 단계 거절) | — | 관찰과 안내만. P4 필요 |
| reviewer binding 미정산(author lease 없음, `REVIEW_REQUIRED`) | 위와 같은 표에 `role: "reviewer"` | 운영자 | 같은 규칙. 라운지는 `runtime review`를 실행하지 않음 |

Orca lease에는 `resume --recover-running`·`retry`·새 `run`을 제안하지 않는다. 정산되지 않은 binding이 있으면 실행 대리자의 사전 확인이 실패한다. 반복 dispatch도 `runtime.py:445`–`446`이 막는다.

**A15-8 AI 조합 결속.** 미리보기 조합은 둘이다.

- local Codex 구독 CLI 기본 모델: Task별 모델 주입이 없다(`managed_cli.py:176`–`179`, `execution.py:239`–`241`, `285`–`292`).
- Orca routing 역할별 tuple

사용자가 특정 모델·effort나 Claude를 고르면 Orca 조합이 필요하다. 그 입력이 없으면 차단하고, 기본 모델로 바꾸지 않는다. 대리자는 `baton run` 자식의 환경에서 단위 2 `STRIP_ENV`와 비밀처럼 보이는 이름을 뺀다. 미리보기 때 공유 구독 판정(FIX-002의 과금·인증 함수)이 `logged_in`이 아니면 `create`는 0이다. managed `run`의 sandbox·scope와 HEAD worktree 사용(`orchestrator.py:385`–`399`)은 바꾸지 않는다. 미리보기에는 "커밋된 HEAD 기준, 미커밋 파일 미포함"과 실제 provider sandbox 이름을 보인다. 프로젝트 밖 읽기 제한이 입증되었다고 표시하지 않는다. G2의 Codex AI 설정 요청 거절은 그대로다.

**A15-9 AC-10 조회(작성자 설계).**

- 모델 없는 조회: 원장과 `status`(읽기)로 한다. 결과 열기는 A15-5의 `report`이고, 수신 세션 다시 열기는 Orca 행의 `dispatch_id`를 보여 주는 것이다.
- 읽기 전용 AI 조회: managed 실행이 아니다. 단위 2 `AiDelivery`의 도구 없는 경로를 재사용한다. Claude 2.1.332의 `--tools ""`·`--strict-mcp-config`·`--safe-mode`·`--restricted` 등 확인된 제어에, 같은 구독·버전·과금·환경 확인을 붙인다.
- 입력: 라운지가 직접 읽은 자료만 보낸다. 사용자가 조회 화면에서 확인한 Task 원장·관측 요약, 그리고 같은 프로젝트 루트 안의 사용자가 고른 파일(링크 없음, 개수·크기 상한)이다. 사용자 홈 등 프로젝트 밖 경로는 거절한다.
- 답의 근거: 각 인용(파일 경로·Task ID)을 보낸 자료 목록과 대조한다. 목록에 없거나 확인할 수 없으면 "근거 미확인"으로 표시한다.
- Codex: 선택하면 G2 격리 미입증으로 차단하고 Claude로 바꾸지 않는다. 구독·버전·제어가 불확실해도 호출은 0이다.

**A15-10 프로젝트·지속성.** 관찰·실행·복구 대상 루트는 기존 이력 규칙(`lounge_projects.py:478`–`494`)으로 고른다. 기록 루트, 또는 출처 식별이 같은 현재 프로젝트 루트다. 원본이 없거나 다른 저장소면 CLI 호출은 0이다. 활성 프로젝트 전환은 행을 바꾸지 않는다. 재시작 때 자동 호출은 이전 인스턴스 진행 행에 대한 `status`뿐이다. 라운지 서버와 대리자는 managed DB·모듈을 직접 열지 않는다. CLI 자식의 정당한 DB 접근은 별개다.

**남은 위험.** 외부 운영자·`baton worker`가 READY를 claim하는 것은 P1 전까지 관찰만 할 수 있다. `coordinator_id`는 Orca가 검증하지 않는다. AI 조회는 Claude 구독이 있어야 한다. 실제 Orca·CLI 관측은 이번에 하지 않았다.
