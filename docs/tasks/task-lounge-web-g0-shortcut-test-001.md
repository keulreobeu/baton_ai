# TASK-LOUNGE-WEB-G0-SHORTCUT-TEST-001 · Windows 바로가기의 실행 환경 검증 정정

```toml
kind = "task"
id = "TASK-LOUNGE-WEB-G0-SHORTCUT-TEST-001"
status = "in_progress"
owner = "라운지 코디네이터 / Codex 문서 작성 워커"
level = 3
specs = ["docs/specs/SETUP-001.md", "docs/specs/FLOW-001.md"]
plan = "docs/plans/multi-agent-flow.md"
adr = "docs/adr/ADR-FLOW-001.md"
scope = ["docs/plans/lounge-web-mvp.md", "docs/tasks/task-lounge-web-g0-shortcut-test-001.md", "docs/tasks/current.md", "docs/sdd/traceability.json"]
acs = ["SETUP-001-AC-01", "FLOW-001-AC-03"]
base = "cff836c86fd3053fd495d8dce203c627cf9edf9d"
previous_task = "docs/tasks/task-lounge-web-g0-command-001.md"

[design_contract]
spec = "docs/specs/lounge-web-001.md"
spec_revision = 8
plan = "docs/plans/lounge-web-mvp.md"
adr = "docs/adr/adr-lounge-web-001.md"
```

## Route

L3 Route A. [Spec AC-01·02](../specs/lounge-web-001.md)와 [ADR D2](../adr/adr-lounge-web-001.md)가 바로가기의 전용 환경과 종료·복구 대상 프로세스의 소유권을 정의한다. 이 Task의 변경 범위는 [Plan K2·K3](../plans/lounge-web-mvp.md)의 기대값과 Task 등록이다. 상위 SDD 연결은 [COMMAND-001](task-lounge-web-g0-command-001.md)을 따른다.

### 재계획 판단

2026-12-06. revision 8 후보 `cff836c8`의 마지막 5+3 독립 검토는 PASS(`msg_ee4634181f34`)였다. 누적 검토(`msg_0fda0fb4a652`)는 F3/B2에서 차단 1건을 발견했다. 원인: K2가 서버 실행 이미지로 Python 환경을 판정해, AC-02가 허용하는 Windows 리디렉터 사례를 실패로 처리한다. K3에도 잘못 선택한 환경을 식별할 관측값이 빠졌다. 사용자는 기존 revision 8 제품 설계, 검증 뒤 단위 1 착수, 별도 K2·K3 정정과 독립 Codex 검토를 승인했다. 두 검토의 판정과 이전 설계 영수증은 각 원후보에 귀속된다.

## 수락 기준

| 사례 | 판정 근거 |
| --- | --- |
| K1 → K2·K3 / I1 (AC-01) | K2·K3는 K1의 COM 실측 대상·인자로 실행한다. I1은 I0 통과 후 K1과 절대 경로·SHA-256이 같은 실제 바로가기를 열며 COM을 다시 호출하지 않는다. |
| K2·K3 (AC-01·02) | 시험 전용 `.pth`가 두 실행기와 첫 서버의 런타임 prefix를 기록한다. 호출마다 새 관측 폴더를 쓰고 서버 기록은 ready 인스턴스의 PID로 고른다. 잘못된 prefix와 기록 누락은 각각 실패다. K3는 두 venv가 같은 소스와 기본 이미지를 쓸 때도 경쟁 PATH·VIRTUAL_ENV의 영향을 검출한다. |
| K7 / L13 (AC-02) | K7은 시험이 시작한 실제 `server_pid`에 대해 OS에서 독립적으로 읽은 이미지와 생성 시각을 `instance.json`의 `server_image`·`server_created`와 대조한다. 실행기가 받은 `Popen().pid`는 리디렉터일 수 있고 서버 신원 근거로 쓸 수 없다. L13의 가짜 표에서도 리디렉터 100과 서버 200 중 핸들 열기·종료 대상은 200 하나다. |

## Windows 오프라인 관측

다음은 제품 구현 전에도 재실행할 수 있는 시험용 sentinel이다. 두 임시 venv의 관측기가 자기 PID, Python prefix와 자기 프로세스 핸들의 OS 이미지만 읽는다. 경쟁 환경을 활성화한 채 전용 `pythonw.exe`를 절대 경로로 실행하고, 음성 대조로 경쟁 `pythonw.exe`도 실행한다. 각 sentinel은 즉시 종료한다. 이 블록은 Windows에서 `PYTHONDONTWRITEBYTECODE=1`로 실행한다.

```python
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import venv

probe = """
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import sys

image = ctypes.create_unicode_buffer(32768)
size = wintypes.DWORD(len(image))
if not ctypes.windll.kernel32.QueryFullProcessImageNameW(
        wintypes.HANDLE(-1), 0, image, ctypes.byref(size)):
    raise ctypes.WinError()
pid = os.getpid()
(Path(os.environ["SHORTCUT_TEST_DIR"]) / f"{pid}.json").write_text(
    json.dumps([pid, sys.prefix, image.value]), encoding="utf-8")
"""

with TemporaryDirectory() as temp:
    root = Path(temp)
    selected, other = root / "전용 venv", root / "경쟁 venv"
    for env_root in (selected, other):
        venv.EnvBuilder(with_pip=False).create(env_root)
        site = env_root / "Lib" / "site-packages"
        (site / "shortcut_fixture.py").write_text(probe, encoding="utf-8")
        (site / "shortcut_fixture.pth").write_text("import shortcut_fixture\n", encoding="ascii")

    env = dict(os.environ, PATH=str(other / "Scripts") + os.pathsep + os.environ["PATH"],
               VIRTUAL_ENV=str(other), PYTHONNOUSERSITE="1")
    env.pop("PYTHONPATH", None)
    for label, target in (("K1", selected), ("control", other)):
        out = root / label
        out.mkdir()
        with subprocess.Popen([target / "Scripts" / "pythonw.exe", "-c", "pass"],
                              env=dict(env, SHORTCUT_TEST_DIR=str(out))) as child:
            assert child.wait(timeout=15) == 0
        [record] = out.glob("*.json")
        pid, prefix, image = json.loads(record.read_text(encoding="utf-8"))
        assert record.stem == str(pid) and Path(prefix).samefile(target)
        matches_k1 = Path(prefix).samefile(selected)
        assert matches_k1 == (label == "K1")
        base_image = Path(image).samefile(Path(sys.base_prefix) / "pythonw.exe")
        print(label, "K1_prefix", matches_k1, "Popen_PID", child.pid,
              "runtime_PID", pid, "base_pythonw_image", base_image)
```

## 검증과 남은 게이트

작성 배정 `task_831ecac6341c` / `ctx_0d1af5d040dc`. 작성 checkout에 전용 `.venv`가 없어 기존 Windows Python 3.12.16(`E:/baton_ai/.venv/Scripts/python.exe`)으로 검사했다. 문서 검사는 `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=src`로 실행한다.

| 2026-12-06 작성자 검사 | 관측 결과 |
| --- | --- |
| 위 sentinel, 경쟁 환경에서 K1 절대 경로 실행 | `Popen_PID=20396`, `runtime_PID=4568`. 런타임 prefix는 K1 루트였고 OS 이미지는 기본 Python의 `pythonw.exe`와 같은 파일이었다. |
| 같은 환경에서 경쟁 venv 절대 경로 실행 | `Popen_PID=25720`, `runtime_PID=12852`. 같은 기본 이미지였지만 prefix는 경쟁 루트여서 K1 판정이 거짓이었다. 두 실행 모두 종료 코드 0. PID는 이번 실행의 관측값이다. |
| `python -X utf8 scripts/check_sdd.py --base cff836c86fd3053fd495d8dce203c627cf9edf9d` | PASS. 요청·실효 base 일치, 변경 4경로, 문서 75, Task 28, feature 16, AC 94, provider_calls 0. |
| `python -X utf8 -m unittest tests.test_setup_docs tests.test_adapt_docs` | 32건 OK, 실패·오류·skip 0. |
| COMMAND-001의 기존 Python 문서 대조 블록 | 원본 PASS. 다섯 지적, 행렬 29행, 문구 7/9/11행, K1/I1·C05/C06 일치. 메모리에 주입한 두 오류는 각각 `EXPECTED FAIL L26-D06-ID`, `EXPECTED FAIL S05-S07-TIMEOUT-BODY`로 검출했다. |

정정 후보를 고정하고 해당 후보의 필수 오프라인 검증과 별도 Codex 독립 판정을 받은 뒤 코디네이터가 G0를 결정한다. 단위 1은 G0 통과를 조건으로 승인되었다. 실제 바로가기·실행기 두 번·같은 포트와 새 토큰·실제 서버 기록의 prefix·K7의 독립 이미지/생성 시각 대조는 단위 1 제품 시험에 남아 있다.
