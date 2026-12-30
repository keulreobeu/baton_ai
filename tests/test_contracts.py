import hashlib
from pathlib import Path
import tempfile
import unittest

from baton.contracts import HarnessError, file_hash, identifier, overlaps, relative_path


class ContractsTest(unittest.TestCase):
    def assert_error_code(self, code, function, *args):
        with self.assertRaises(HarnessError) as caught:
            function(*args)
        self.assertEqual(str(caught.exception), code)

    def test_identifier(self):
        for value in ("a", "AZaz09_-", "x" * 100):
            with self.subTest(value=value):
                self.assertEqual(identifier(value), value)
        for value in ("", "x" * 101, "a b", 123):
            with self.subTest(value=value):
                self.assert_error_code("invalid_identifier", identifier, value)

    def test_relative_path(self):
        self.assertEqual(relative_path("src/baton/"), "src/baton")
        for value in ("/absolute", "..", "src/../file", "src\\file", "C:folder",
                      "src/name./file", "src/name /file", "src/.git/config", "src/.env"):
            with self.subTest(value=value):
                self.assert_error_code("invalid_path", relative_path, value)

    def test_overlaps(self):
        for first, second in (("src/a", "src/a"), ("src/a", "src/a/file"),
                              ("src/a/file", "src/a")):
            with self.subTest(first=first, second=second):
                self.assertTrue(overlaps(first, second))
        self.assertFalse(overlaps("src/a", "src/ab"))
        self.assertFalse(overlaps("src/ab", "src/a"))

    def test_file_hash(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            content = b"BATON contract test\n"
            (root / "artifact.txt").write_bytes(content)
            (root / "folder").mkdir()
            self.assertEqual(file_hash(root, "artifact.txt"), hashlib.sha256(content).hexdigest())
            for name in ("missing.txt", "folder"):
                with self.subTest(name=name):
                    self.assert_error_code("artifact_unavailable", file_hash, root, name)


if __name__ == "__main__":
    unittest.main()
