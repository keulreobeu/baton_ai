"""docs/guides/how-baton-checks.md stays short and its links work. Reads files only; no model is called."""
from pathlib import Path
import re
import unittest

GUIDE = Path(__file__).resolve().parents[1] / "docs/guides/how-baton-checks.md"


class ChecksGuide(unittest.TestCase):
    def setUp(self):
        self.text = GUIDE.read_text(encoding="utf-8")

    def test_guide_is_short(self):
        self.assertLessEqual(len(self.text.splitlines()), 60)

    def test_links_point_to_existing_files(self):
        # The guide writes every link as [text](path); any other form fails here instead of going unchecked.
        links = re.findall(r"\[[^\]\n]+\]\(([^()\s<>]+)\)", self.text)
        self.assertTrue(links)
        self.assertEqual(self.text.count("["), len(links))
        for link in links:
            with self.subTest(link=link):
                self.assertTrue((GUIDE.parent / link).is_file())


if __name__ == "__main__":
    unittest.main()
