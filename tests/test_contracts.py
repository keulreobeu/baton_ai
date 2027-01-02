import hashlib
from pathlib import Path
import tempfile
import unittest

from baton.contracts import HarnessError, file_hash, identifier, overlaps, person, relative_path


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

    def test_a_persons_name_may_use_any_language(self):
        for value, name in (("이진호", "이진호"), ("jin-ho_2", "jin-ho_2"), ("\u110b\u1175\u110c\u1175\u11ab", "이진"), ("José", "José"), ("हिन्दी", "हिन्दी"), ("李" * 100, "李" * 100)):
            with self.subTest(value=value): self.assertEqual(person(value), name)
        for value in ("", "이 진호", "이진호\n", "a/b", "../x", "a.b", "a\u200bb", "a\u202eb", "\u3164", "a\ufe0f", "\u0301a", "😀", "李" * 101, "a" * 1000, None, 1):
            with self.subTest(value=value): self.assert_error_code("invalid_identifier", person, value)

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
