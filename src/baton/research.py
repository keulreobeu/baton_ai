"""RESEARCH-001: the lounge's research session. It opens the same `baton-research` skill that works without the lounge.

The documents under references/ are unchanged copies from google-gemini/demolab (see SOURCE.md).
What BATON does not allow in them is said in SKILL.md, not edited into the copies.
"""
from __future__ import annotations

from pathlib import Path

NAME = "baton-research"
SOURCE = Path(__file__).with_name("bundled") / NAME
ABOUT = "궁금한 주제를 웹에서 조사해 출처가 달린 보고서를 씁니다. 원문 문장을 근거 표에 남기고, 보고서를 마치기 전에 원문과 다시 맞춰 봅니다. 아래 메모에 주제와 크기(빠르게, 보통, 깊게)를 적으세요. 클수록 구독 한도를 많이 씁니다."
SKILLS = {  # name: (what it does, when the AI reads it)
    "deep-research": ("주제를 3~5개 질문으로 나눠 찾고, 원문으로 확인해 출처가 달린 보고서를 씁니다", "시작할 때 항상"),
    "research-visuals": ("확인한 자료를 차트, 도표, 그림으로 만듭니다", "그림이 이해를 도울 때"),
    "gemini-frontend-design": ("보고서를 웹 페이지로 다듬습니다", "사용자가 웹 페이지를 원할 때"),
}


def about() -> dict:
    """What the page says about the mode."""
    return {"text": ABOUT, "skills": [{"name": name, "does": does, "when": when} for name, (does, when) in SKILLS.items()]}


def files() -> dict[str, bytes]:
    """The skill to put next to the handoff file, so an AI can read it without leaving the project."""
    names = ["LICENSE", "SKILL.md", "SOURCE.md", *(f"references/{name}.md" for name in SKILLS)]
    return {f"skills/{NAME}/{name}": (SOURCE / name).read_bytes() for name in names}


def guide(folder: str) -> str:
    """Where the skill and the report go; how to research is in the skill."""
    return f"""## 조사 방법

`{folder}/skills/{NAME}/SKILL.md`를 읽고 그 방법과 규칙대로 메모에 적힌 주제를 조사한다.
보고서와 그림은 `{folder}/research/<날짜-주제>/`에 쓴다. Git에 올라가지 않는 폴더다. 사용자가 다른 곳을 말하면 그곳에 쓴다."""
