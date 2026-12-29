"""The short report an author may end its answer with (SWAP-001 REQ-04).

It only feeds a stop and working notes. It never proves a pass, an approval or a wider scope.
"""
from __future__ import annotations

import json
import re

MAX_NOTES, MAX_ITEM = 5, 500
BLOCK = re.compile(r"^```baton-report[ \t]*\n(.*?)^```[ \t]*$", re.S | re.M)
GUIDE = """

If a requirement is unclear, or you learned something about this project that later work needs, end your answer with one block:
```baton-report
{"question": "one question for the person", "notes": ["one fact that later work needs"]}
```
Leave out what does not apply, or the whole block. At most 5 notes, each text at most 500 characters, no secrets.
The report changes neither the allowed paths nor the checks."""


def without_dropped(answer: str, report: dict) -> str:
    """The answer to keep: a report that was refused is not stored in the summary either."""
    at = answer.find("```baton-report") if report["status"] in {"invalid", "sensitive"} else -1
    return answer if at < 0 else answer[:at] + "[baton-report dropped: " + report["status"] + "]"


def read(answer: str) -> dict:
    """{"status": received, none, invalid or sensitive, and what was received}. A report with one bad item is dropped whole."""
    from .auto_review import _unique
    from .contracts import HarnessError
    from .memory import _scan
    from .orchestrator import persisted_text
    answer = answer.replace("\r\n", "\n")
    blocks = BLOCK.findall(answer)
    if not blocks and "```baton-report" not in answer: return {"status": "none"}
    try:
        if len(blocks) != 1: raise ValueError
        value = json.loads(blocks[0], object_pairs_hook=_unique)
        if not isinstance(value, dict) or not value or set(value) - {"question", "notes"}: raise ValueError
        notes = value.get("notes", [])
        if not isinstance(notes, list) or len(notes) > MAX_NOTES: raise ValueError
        items = [*([value["question"]] if "question" in value else []), *notes]
        if any(not isinstance(item, str) or not item.strip() or len(item) > MAX_ITEM for item in items): raise ValueError
        for item in items: item.encode("utf-8")  # a lone surrogate cannot be stored
    except (ValueError, RecursionError):
        return {"status": "invalid"}
    try:
        for item in items:
            if "[REDACTED]" in item or persisted_text(item) != item: raise HarnessError("sensitive")
            _scan(item)  # notes may later become shared memory, so its stricter rule already holds here
    except HarnessError: return {"status": "sensitive"}
    return {"status": "received", "question": value.get("question"), "notes": notes}
