"""Offline regression checks for the operator-facing Markdown contract."""
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]


def table_after(document, header):
    lines = document.splitlines()
    start = lines.index(header) + 2
    rows = []
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        rows.append([part.strip() for part in line.strip("|").split("|")])
    return rows


def heading_anchors(document):
    headings = re.findall(r"^#{1,6} +(.+)$", document, re.MULTILINE)
    return {re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-") for heading in headings}


class SetupDocsTests(unittest.TestCase):
    def test_checkout_entry_and_policy_navigation(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("[SETUP.md](SETUP.md)", readme)
        setup = (ROOT / "SETUP.md").read_text(encoding="utf-8")
        self.assertIn("[SETUP.md](SETUP.md)", (ROOT / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertIn("@AGENTS.md", (ROOT / "CLAUDE.md").read_text(encoding="utf-8").splitlines())
        self.assertIn("## 새 PC 설치 프롬프트", setup)
        disk_heading = "Orca 작업 폴더의 디스크 선택"
        disk_anchor = disk_heading.lower().replace(" ", "-")
        self.assertIn(f"](SETUP.md#{disk_anchor})", readme)
        self.assertIn(f"### {disk_heading}", setup.splitlines())
        documents = {ROOT / "SETUP.md", ROOT / "docs/setup-policies.md"}
        for document in documents:
            links = re.findall(r"\]\(([^)]+)\)", document.read_text(encoding="utf-8"))
            local = set()
            for url in map(urlsplit, links):
                if url.scheme:
                    continue
                target = (document.parent / url.path).resolve() if url.path else document
                self.assertTrue(target.is_file(), target)
                local.add(target)
                if url.fragment:
                    self.assertIn(url.fragment, heading_anchors(target.read_text(encoding="utf-8")))
            self.assertTrue((documents - {document}).issubset(local))

    def test_first_install_can_end_before_project_policy_selection(self):
        setup = (ROOT / "SETUP.md").read_text(encoding="utf-8")
        disk_anchor = "orca-작업-폴더의-디스크-선택"
        before_resume, resume = setup.split("\n## C. 기존 프로젝트 재개 및 PC 이동\n", 1)
        before_project, project = before_resume.split("\n## B. 프로젝트 시작 및 BATON 연결\n", 1)
        entry, install = before_project.split("\n## A. 최초 설치 및 환경 구성\n", 1)
        prompt = entry.split("```text\n", 1)[1].split("\n```", 1)[0]
        route_table = entry.split("\n| 요청 | 시작 위치 |\n", 1)[1].split("\n\n", 1)[0]
        self.assertEqual(re.findall(r"\]\(#([^)]+)\)", route_table), [
            "a-최초-설치-및-환경-구성", "b-프로젝트-시작-및-baton-연결", "c-기존-프로젝트-재개-및-pc-이동",
        ])
        self.assertIn("BATON만 설치", prompt)
        self.assertIn("python -m baton --help", prompt)
        self.assertIn("프로젝트 파일이나 정책을 바꾸거나 새 worktree를 만들지 마", prompt)
        self.assertIn("나중에 연결한다고 답하면 설치를 완료하고 끝내 줘", prompt)
        self.assertIn("지금 연결한다고 답한 경우에만 SETUP.md의 프로젝트 연결 단계로 넘어가 줘", prompt)
        self.assertIn("작업 폴더를 둘 드라이브와 경로를 내가 선택하게 해 줘", prompt)
        self.assertIn("지금 연결 / 나중에 연결", install)
        self.assertIn("나중에 연결을 고르면 설치 결과로 끝낸다", install)
        self.assertIn("프로젝트 기능이 있어야 필요 여부를 판단할 도구와 설정은 B로 넘긴다", install)
        self.assertIn("프로젝트 연결 후 worktree를 처음 만들 때 확인한다", install)
        self.assertNotIn("](docs/setup-policies.md)", install)
        options = re.findall(r"^\d+\. (.+?) — ", setup, re.MULTILINE)
        self.assertEqual(options, ["자율 개발", "기본 개발", "경량 SDD", "관리형 SDD", "정식 SDD", "상세 설정"])
        for option in options:
            self.assertRegex(project, rf"(?m)^\d+\. {option} — ")
        self.assertIn("다섯 값을 보여 주고 승인받은 값만 기록한다", project)
        self.assertIn("승인된 다섯 정책값과 정본 경로", project)
        self.assertIn("같은 선택을 다시 적용하면 diff 0", project)
        self.assertIn("저장된 설정과 작업 상태를 재사용한다", resume)
        self.assertIn("`HANDOFF` 재개 요약, 관련 Task를 먼저 읽고", resume)
        self.assertIn("정책 변경 필요를 확인했거나 사용자가 재설정을 요청한 경우에만", resume)
        self.assertIn("Orca 작업 폴더의 디스크 선택", install)
        self.assertIn("여러 프로젝트의 작업을 함께 모을 별도 폴더 한 곳으로 권장해 줘", prompt)
        self.assertIn("경로가 길면 빌드나 테스트가 실패할 수 있으니 짧은 경로로 제안해 줘", prompt)
        self.assertIn("**프로젝트 원본 폴더 밖의 한 곳**", install)
        self.assertIn("프로젝트별로 정한 위치가 위의 전체 설정보다 우선한다", install)
        self.assertIn("BATON이 Orca를 거치지 않고 만드는 격리 작업 폴더는 이 설정과 관계없이", install)
        self.assertIn("`<저장소 폴더 이름>\\<작업 이름>`으로 나뉘어 생긴다", install)
        self.assertIn("짧은 경로를 고른다", install)
        self.assertIn(f"경로가 [A에서 고른 작업 폴더](#{disk_anchor}) 아래인지 확인한다", project)
        self.assertIn(f"작업 폴더 위치도 새 PC의 드라이브에 맞춰 [다시 고른다](#{disk_anchor})", resume)
        self.assertIn("프로젝트 폴더 밖의 한 곳에 모으고", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_preset_table_preserves_the_five_independent_choices(self):
        policies = (ROOT / "docs/setup-policies.md").read_text(encoding="utf-8")
        presets = table_after(policies, "| 프리셋 | Roadmap | SDD | Review | Validation | Checker |")
        self.assertEqual(presets, [
            ["자율 개발", "Auto", "Free", "Auto", "Auto", "Auto"],
            ["기본 개발", "Auto", "Free", "Auto", "Merge", "Auto"],
            ["경량 SDD", "Basic", "Lite", "Auto", "Task", "Auto"],
            ["관리형 SDD", "Managed", "Managed", "Auto", "Task", "Auto"],
            ["정식 SDD"] + ["기존 계약"] * 5,
        ])

    def test_checker_triggers_follow_validation_for_every_sdd_choice(self):
        policies = (ROOT / "docs/setup-policies.md").read_text(encoding="utf-8")
        rows = table_after(policies, "| Validation | 필수 실행 검증 시점 | Checker Auto | Checker Required |")
        self.assertEqual(rows, [
            ["Auto", "AI 판단", "AI 판단", "작업 완료 전"],
            ["Merge", "통합 브랜치 반영 전", "AI 판단", "통합 전"],
            ["Task", "작업 완료와 통합 전", "AI 판단", "작업 완료와 통합 전"],
            ["Full", "기존 계약", "기존 계약", "기존 계약"],
        ])
