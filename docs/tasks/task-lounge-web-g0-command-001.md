# TASK-LOUNGE-WEB-G0-COMMAND-001 · 실행 아이콘과 관리 명령의 결과 계약

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-G0-COMMAND-001"
status = "in_progress"
owner = "라운지 코디네이터 / 계약 작성 Codex 워커"
level = 3
specs = ["docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
plan = "docs/plans/multi-agent-flow.md"
adr = "docs/adr/ADR-FLOW-001.md"
scope = ["docs/specs/lounge-web-001.md", "docs/plans/lounge-web-mvp.md", "docs/adr/adr-lounge-web-001.md", "docs/tasks/task-lounge-web-mvp-001.md", "docs/tasks/task-lounge-web-g0-reopen-001.md", "docs/tasks/task-lounge-web-g0-command-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
base = "7fb381202766bb1ee8e42938b4afb9675dcfd2cc"
parent_task = "docs/tasks/task-lounge-web-mvp-001.md"
previous_task = "docs/tasks/task-lounge-web-g0-reopen-001.md"

[design_contract]
spec = "docs/specs/lounge-web-001.md"
spec_revision = 8
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
status = "draft / draft / proposed"
review_receipt = "msg_3e7ddbfe1e96"
revision_7_review_receipt = "msg_38f3f6f06518"
```

## Route

L3 Route A. [재개 Task](task-lounge-web-g0-reopen-001.md)의 두 번째 후보에 대한 설계 후속이다. 종료·복구가 프로세스 소유권과 세션 수명에 닿는다. 설계 착수 근거는 기존 승인 계약 SETUP·FLOW다. 라운지 제품 계약은 [Spec](../specs/lounge-web-001.md) revision 8 초안, [Plan](../plans/lounge-web-mvp.md) 초안, [ADR](../adr/adr-lounge-web-001.md) A8 제안이다. [부모 Task](task-lounge-web-mvp-001.md)에 이전 개정·판정이 있다.

### 재계획 판단

2026-12-06. 독립 Codex 배정 `ctx_ab574f195877`이 고정 후보 `7fb38120`에 FAIL을 냈다. 원인: 하나의 결과에 도달하는 여러 이력을 표시 규칙과 개별 시험에서 따로 정의해 호출의 효과와 문구가 어긋났다. 기존 Claude 검토 중단과 별개의 판정이다. 코디네이터 기록은 `../lounge-web-mvp-coordinator/docs/tasks/TASK-LOUNGE-WEB-MVP-001.md`의 “재계획 판단 — 개정 6 Codex 독립 판정”과 “기존 지원 유지 결정과 COMMAND-001 등록”이다. REOPEN의 작성 2/2와 FAIL을 보존하고 새 Task에서 AC-01·02·13의 연결을 고친다. 사용자는 창 없는 관리 명령 대화상자를 포함한 네 단위를 선택했다.

2회차는 고정 후보 `0f80733ee2c125834223824c9e0e7383d802c90c`의 독립 Codex FAIL(`ctx_7799f6e472c4`, `msg_38f3f6f06518`)에서 시작한다. 기존 검사는 L26의 두 수치가 서로 뒤바뀌거나 종료 시간 초과 안내에 거짓 문장이 붙어도 통과했다. 이번 개정에서는 같은 입력을 개별적으로 거부하는지 검사한다. K1의 COM 증거와 I1에서 연 파일의 동일성, 교체 서버의 ready 뒤 hello 실패도 같은 Task에서 다룬다.

## 수락 기준과 반례

아래 행은 [AC-13 정본](../specs/lounge-web-001.md#lounge-command-matrix)의 실제 행이다. Plan 사례는 G1에서 실행할 fixture이고, G0에서는 입력·기대값과 정본의 일치 여부를 검사한다.

| 지적 | 만족 조건과 정본 행 | Plan 사례 |
| --- | --- | --- |
| 1. N14 호출 범위 | 잠금 사용 중인 실제 바로가기(O02)는 첫 다시 시도·취소, 콘솔 무인자는 명령 결과. 양 채널의 관리 명령은 S01·O02·D01·C01을 따른다. | K1, I1, N14 |
| 2. 진단 ID | D06의 서로 다른 세 이력에 같은 결과·채널 규칙을 적용한다. D01–D05, S08, O07과 확인 뒤의 출력도 비교한다. | L26(a)·(n) 두 입력, L26(d–m), L26(b,c), N14 |
| 3. 동의 전 효과 | D01–D06, O07 대기 구간의 조회 계수와 O09의 실제 시작·발급·브라우저 시도 순서를 검사한다. | L15, L26, N13b |
| 4. 이력에 맞는 명령 본문 | S04 → O05의 교체 서버 시작 지연, S05·S07의 다른 요청 횟수에서도 해당 고정 문구가 참이다. | L28b, L24 |
| 5. 브라우저 설정 안내 | O09 결과·명령 문구에서 기본 브라우저 설정 확인을 사용자 수동 행동으로 허용한다. 알림 버튼은 단계별 사전을 따른다. | N13, N10, N13b |

유효한 증명과 쿠키를 제시하는 복원 탭은 계속 쓰고, 바로가기는 별도 라운지 계정·비밀번호 없이 입장한다(AC-04, A14·A19·A20). 아이콘 알림은 첫 알림과 선택 결과까지다. 정상 종료 중에는 요청을 재전송하지 않으며 응답 불능 복구는 동의한 스냅숏과 같은 핸들에 한정한다(AC-02, L12·L20–L25). 단위 2 AI·설정, 단위 3 요청·결과, 단위 4 Windows 통합 및 O4·O7은 부모 Task와 같다.

### revision 7 독립 검토의 세 지적

| 지적 | 정본·사례 | 2회차 검사 |
| --- | --- | --- |
| I1의 추가 COM 조회 | AC-01·O02, K1·I0·I1 | K1의 실측 대상·인자와 경로·해시를 I1로 전달하고 실제 파일을 열 때의 허용 호출을 대조한다. |
| 교체 서버가 ready를 기록한 뒤 무응답 | C05·C06, L16·L27(h)·N6·N14 | 교체 전 잠금 해제와 교체 후 응답 확인을 구분한다. 종결 코드·단계·효과와 두 이력이 공유하는 안내 전체를 검사한다. |
| 모순이 있는 문서가 검사를 통과함 | D06·S05·S07, L26·L24 | 채널별 ID 수와 요청 횟수 1/0 양쪽에 적용되는 본문 전체를 고정하고 아래에서 두 단일 오류를 각각 주입한다. |

## 재실행 가능한 오프라인 대조

저장소 루트에서 아래 PowerShell로 이 Task의 Python 블록을 읽어 실행한다. 정본과 예시를 파일에서 읽으므로 다른 checkout에서도 같은 후보의 문구·행·시험을 대조할 수 있다. 이는 제품이나 브라우저를 실행하는 시험과 별개다.

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:PYTHONPATH = "src"
python -X utf8 -c "from pathlib import Path; s=Path('docs/tasks/task-lounge-web-g0-command-001.md').read_text(encoding='utf-8'); exec(s.split(chr(96)*3+'python'+chr(10),1)[1].split(chr(96)*3,1)[0])"
```

```python
from pathlib import Path
import re

def read(path):
    return Path(path).read_text(encoding="utf-8")

def rows(document):
    return [[c.strip() for c in line.strip("|").split("|")]
            for line in document.splitlines() if line.startswith("| ")]

def contains(value, *terms):
    for term in terms:
        assert term in value, (term, value)

class ContractMismatch(AssertionError):
    def __init__(self, rule, actual, expected):
        self.rule = rule
        super().__init__(f"{rule}: expected {expected!r}, got {actual!r}")

def compare(rule, actual, expected):
    if actual != expected:
        raise ContractMismatch(rule, actual, expected)

def check(spec, plan):
    matrix = [r for r in rows(spec) if re.fullmatch(r"[OSDC]\d{2}", r[0])]
    m = {r[0]: r for r in matrix}
    assert len(m) == len(matrix) == 29 and all(len(r) == 9 for r in matrix)
    def example(name):
        [row] = [r for r in rows(plan) if r[0].split()[0] == name]
        return " ".join(row[1:3])

    def copy(stage):
        block = spec.split("**" + stage + ".**", 1)[1].split("\n\n| ", 1)[1]
        return {r[0].strip("`"): r[1:] for r in rows("| " + block.split("\n\n", 1)[0])
                if r[0].startswith("`")}

    first, final, command = map(copy, ["첫 알림", "결과 알림", "명령 결과"])
    assert [len(d) for d in (first, final, command)] == [7, 9, 11]
    def codes(prefix):
        return {code for r in matrix if r[0].startswith(prefix)
                for code in re.findall(r"`(opened|lounge_\w+)`", r[4])}
    assert set(first) == codes("O") - {"opened"}
    assert set(final) == (codes("O") | codes("C")) - {"opened"}
    assert set(command) == (codes("O") | codes("S") | codes("D") | codes("C")) - {"opened", "lounge_stopped"}

    # 1. 실제 바로가기와 관리 명령의 같은 busy를 서로 다른 열에서 읽는다.
    contains(example("K1"), "COM으로 다시 읽은", "pythonw.exe", "-m baton lounge", "절대 경로·SHA-256", "I1")
    contains(example("I1"), "K1의 COM 증거", "I0 통과", "K1과 절대 경로·SHA-256", "os.startfile", "I1의 COM 호출은 0회")
    contains(plan, "K1–K5·I0의 `powershell.exe` COM 생성·재조회")
    contains(example("I1"), "pythonw.exe", "-m baton lounge", "O02", "first", "MB_RETRYCANCEL")
    contains(example("N14"), "콘솔에서만", "창 없는 관리", "S01", "D01", "C01", "I1")
    assert m["O02"][5:8] == ["첫/결과", "오류", "확인"]
    assert all(m[key][6:8] == ["오류", "확인"] for key in ("S01", "D01", "C01"))
    contains(first["lounge_launch_busy"][2], "IDRETRY", "IDCANCEL")
    # 2. ID 기대값은 사례의 글자가 아니라 결과와 채널에서 구한다.
    for row in matrix:
        diagnostic = row[1] == "진단" and row[4] == "`lounge_unresponsive`"
        assert row[8] == ("1/0" if diagnostic else "0/0"), row
    contains(m["D06"][2], "hello 무응답", "starting 120초 초과", "stopping 60초 초과")
    l26 = example("L26")
    contains(l26, "(a) ready hello 무응답", "(n) starting 150초 전과 stopping 70초 전", "각각 D06")
    console, windowless = m["D06"][8].split("/")
    match = re.search(r"콘솔에서는 본문 다음 줄의 식별자 \*\*각 (\d+)개\*\*, "
                      r"창 없는 관리에서는 확인 한 번과 식별자 \*\*각 (\d+)개\*\*", l26)
    assert match, "L26 채널별 기대값 형식"
    compare("L26-D06-ID", match.groups(), (console, windowless))
    contains(example("L26(d–m)"), "D01", "D02", "D03", "D04", "D05", "ID 0/0")
    contains(example("L26(b,c)"), "C06", "C02", "두 채널 모두 새 식별자 출력 0")
    assert m["S08"][4] == m["O07"][4] == m["D06"][4]
    assert m["S08"][8] == m["O07"][8] == "0/0"
    # 3. 동의·진단 구간과 이미 수행된 입장의 계수를 비교한다.
    assert all(r[3].startswith("조회") for r in matrix if r[1] == "진단" or r[0] == "O07")
    contains(m["O09"][3], "0(재사용)", "1(빈 잠금)", "토큰 1", "브라우저 시도 1 후 표시")
    contains(example("N13b"), "O09", "시작 1 / 0", "토큰 1 → 브라우저 시도 1 → 첫 알림")
    contains(example("L15"), "O07", "IDNO", "모두 0")
    # 4. 한 문구가 서로 다른 요청·시작 이력에 맞는지 본문까지 대조한다.
    contains(m["S04"][3], "요청 1")
    contains(m["O05"][3], "시작 1")
    assert m["S05"][4] == m["S07"][4] == "`lounge_stop_timeout`"
    contains(m["S05"][3], "요청 1")
    contains(m["S07"][3], "요청 0")
    contains(example("L28b"), "S04 → O05", "종료 요청 1", "교체 서버 시작 1")
    contains(example("L24"), "S05", "S07", "요청 횟수 1 / 0")
    assert command["lounge_starting"][1] == "라운지가 아직 시작하는 중입니다. 잠시 뒤 같은 명령을 다시 실행하세요."
    timeout = ("15초 안에 라운지 종료를 확인하지 못했습니다. 잠시 뒤 baton lounge stop을 다시 실행하세요. "
               "60초가 지나도 남으면 baton lounge recover를 실행하세요.")
    for key in ("S05", "S07"):
        result = m[key][4].strip("`")
        compare("S05-S07-TIMEOUT-BODY", command[result][1], timeout)
    # 5. 안내 본문·다음 행동·수동 행동 목록·Plan을 함께 읽는다.
    for text in (final["lounge_browser_failed"][0], command["lounge_browser_failed"][1]):
        contains(text, "기본 브라우저 설정을 확인")
    for action in (final["lounge_browser_failed"][1], command["lounge_browser_failed"][2]):
        contains(action, "브라우저 설정 확인")
    manual = next(line for line in spec.splitlines() if "안내할 수 있는 수동 행동" in line)
    contains(manual, "기본 브라우저 설정 확인")
    contains(example("N13"), "O09", "기본 브라우저 설정 확인", "수동 행동", "버튼은 0개")
    # 교체 서버의 ready 기록만으로 성공하지 않는다. N6의 닫힌 집합과 문구를 대조한다.
    failed = "lounge_recovery_failed"
    contains(m["C06"][3], "새 서버 1", "hello 3회(각 2초) 모두 무응답이면 `lounge_recovery_failed`",
             "토큰·브라우저 0", "교체 서버 종료 요청·핸들 열기·강제 종료 0", "추가 시작·재동의·재복구 0")
    assert set(re.findall(r"`(\w+)`", m["C06"][4])) == {
        "opened", "lounge_unavailable", "lounge_starting", "lounge_browser_failed", failed}
    assert codes("C") == {"opened"} | (set(final) - {"lounge_unresponsive"})
    assert len(codes("C") - {"opened"}) == 8
    contains(example("N6"), "성공 1개·실패 8개", "L16(C05)", "L27(h)", failed)
    contains(example("L16"), failed, "새 서버 0")
    contains(example("L27(h)"), "C06", "`hello` 3회 모두 무응답", "하나의 최종 코드 `lounge_recovery_failed`",
             "교체 서버 시작 1, hello 3", "토큰·브라우저 0", "교체 서버 종료 요청·핸들 열기·강제 종료 0",
             "추가 시작·재동의·재복구 0", "`final` / `MB_OK` 1개", "콘솔은 `command` 오류 1건",
             "창 없는 관리는 `command` / `MB_OK` 1개", "ID 0/0")
    failure_body = ("라운지를 복구하지 못했습니다. 실행 중인 작업이 끝난 뒤 Windows에서 로그아웃하거나 "
                    r"PC를 다시 시작하세요. 기록: BATON_HOME\lounge\launcher.log")
    assert final[failed][0] == command[failed][1] == failure_body
    assert final[failed][1] == command[failed][2] == "Windows 로그아웃이나 PC 재시작"

def replace_once(document, old, new):
    assert document.count(old) == 1, old
    return document.replace(old, new)

spec = read("docs/specs/lounge-web-001.md")
plan = read("docs/plans/lounge-web-mvp.md")
check(spec, plan)
print("PASS original: 5 findings, 29 matrix rows, 7/9/11 message rows, K1/I1 and C05/C06")

# 각 사본에는 독립 검토자가 발견한 오류 하나만 넣는다. 다른 실패는 그대로 전파한다.
counts = "식별자 **각 1개**, 창 없는 관리에서는 확인 한 번과 식별자 **각 0개**"
inverted = "식별자 **각 0개**, 창 없는 관리에서는 확인 한 번과 식별자 **각 1개**"
end = "60초가 지나도 남으면 baton lounge recover를 실행하세요."
claim = " 이번 호출에서 종료 요청을 보냈습니다."
for expected_rule, sample_spec, sample_plan in [
    ("L26-D06-ID", spec, replace_once(plan, counts, inverted)),
    ("S05-S07-TIMEOUT-BODY", replace_once(spec, end, end + claim), plan),
]:
    try:
        check(sample_spec, sample_plan)
    except ContractMismatch as err:
        if err.rule != expected_rule:
            raise
        print("EXPECTED FAIL", err)
    else:
        raise AssertionError(f"{expected_rule}: 오류 입력을 통과시켰습니다")
```

## 검증과 남은 게이트

### 1회차 (revision 7)

작성 배정 `task_7ccf83d8ac75` / `ctx_fabeceb2ec1b`. 코디네이터의 배정 기록은 Codex `gpt-6.2-astra high normal` / Pro Lite이며 실제 모델 identity는 이 문서 검사에서 측정하지 않았다.

고정 base와 작성 checkout의 HEAD는 모두 `7fb381202766bb1ee8e42938b4afb9675dcfd2cc`다. checkout 전용 `.venv/Scripts/python.exe`가 없어 설치 없이 기존 Windows Python 3.12.16(`E:/baton_ai/.venv/Scripts/python.exe`)으로 정적 검사와 문서 회귀를 실행했다. `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=src`를 적용했다.

| 실행 검사 | 관측 결과 |
| --- | --- |
| `python -X utf8 scripts/check_sdd.py --base 7fb381202766bb1ee8e42938b4afb9675dcfd2cc` | PASS. 요청·실효 base 일치, changed_paths 8, documents 74, tasks 27, features 16, acs 94, provider_calls 0 |
| revision 7 당시 Python 대조 블록 | 다섯 지적 PASS. 행렬 29행, 첫 알림·결과 알림·명령 결과 문구 7·9·11행 |
| `python -X utf8 -m unittest tests.test_setup_docs tests.test_adapt_docs` | 문서 회귀 32건 OK, 실패·오류·skip 0 |
| `git diff --check`, `git diff --name-only <base>`, `git ls-files --others --exclude-standard` | 공백 오류 0. 실제 확인한 추적 7경로와 미추적 1경로는 아래와 같다. |

```text
docs/adr/adr-lounge-web-001.md
docs/plans/lounge-web-mvp.md
docs/sdd/traceability.json
docs/specs/lounge-web-001.md
docs/tasks/current.md
docs/tasks/task-lounge-web-g0-reopen-001.md
docs/tasks/task-lounge-web-mvp-001.md
docs/tasks/task-lounge-web-g0-command-001.md
```

마지막 경로가 새 영구 Task다. 이 작성 검사는 문서 입력과 예시를 대조한 결과이며, G1 제품 동작이나 공식 V3의 증거로 승격하지 않는다.

코디네이터의 후보 고정·설계 검토, 같은 후보의 별도 Codex 독립 판정과 공식 Windows 검증은 대기다. 사용자가 명시적으로 제품 Spec을 승인하고 G0 게이트를 통과해야 단위 1을 배정한다. 그전에는 Spec draft, Plan draft, ADR proposed, Task in_progress다.

### 2회차 (revision 8)

작성 배정 `task_c01897ed5cc6` / `ctx_ea56ffb2e3d0`은 보존된 revision 7 후보의 일곱 추적 파일과 새 Task의 Git blob을 대조한 뒤 착수했다. Task base와 작성 checkout HEAD는 `7fb381202766bb1ee8e42938b4afb9675dcfd2cc`다. checkout 전용 venv가 없어 위와 같은 Windows Python과 환경 변수로 실행했다.

| 검사 | 관측 결과 |
| --- | --- |
| 위 문서 대조의 원본 입력 | PASS. 기존 다섯 지적, 정본 29행, 표시 사전 7/9/11행, K1·I1, C05·C06과 L27(h) 일치 |
| L26의 두 채널 수치만 뒤집은 메모리 입력 | `EXPECTED FAIL L26-D06-ID`. 기대 (콘솔 1, 창 없음 0), 관측 (0, 1) |
| 시간 초과 본문 끝에 “이번 호출에서 종료 요청을 보냈습니다.”만 붙인 메모리 입력 | `EXPECTED FAIL S05-S07-TIMEOUT-BODY`. S07의 추가 요청은 0이며, 덧붙인 문장까지 포함한 전체 본문이 기대 문구와 달랐다. |
| `scripts/check_sdd.py --base 7fb381202766bb1ee8e42938b4afb9675dcfd2cc` | PASS. 요청·실효 base 일치, 변경 경로 8, 문서 74, Task 27, feature 16, AC 94, provider_calls 0 |
| `-m unittest tests.test_setup_docs tests.test_adapt_docs` | 32건 OK, 실패·오류·skip 0 |
| Task base 기준 경로·공백 검사 | 위에 열거한 추적 7경로와 새 영구 Task 1경로 확인. `traceability.json`은 revision 7의 문서 등록을 유지한다. |

revision 8은 미커밋 설계 초안이다. 고정 후보의 독립 Codex 재검토, 공식 검증 및 사용자의 명시적 Spec 승인이 남아 있다.
