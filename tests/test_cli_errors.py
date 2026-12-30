"""Each cause of an unusable request file has its own stable error code (TASK-REALWORK-001)."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from baton import managed_cli
from baton.cli import read_json
from baton.contracts import HarnessError


class RequestFileErrorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root / "request.json"

    def assert_code(self, code):
        with self.assertRaises(HarnessError) as caught:
            read_json(self.path)
        # The whole message is the code: no path, content or operating system text.
        self.assertEqual(str(caught.exception), code)

    def test_missing_file(self):
        self.assert_code("request_file_not_found")

    def test_directory(self):
        self.path.mkdir()
        self.assert_code("request_file_unreadable")

    def test_not_utf8(self):
        self.path.write_bytes(b'{"name": "\xff"}')
        self.assert_code("invalid_json_file")

    def test_not_json(self):
        self.path.write_text("not json", encoding="utf-8")
        self.assert_code("invalid_json_file")

    def test_too_large(self):
        self.path.write_bytes(b" " * 128_001)
        self.assert_code("input_too_large")

    def test_command_reports_a_missing_request_file(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = managed_cli.main(["routing", "preview", "--request", str(self.path)], workspace=self.root)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue()), {
            "status": "error", "error": "request_file_not_found",
            "message": "요청 파일을 찾을 수 없습니다. 파일 경로와 이름을 확인한 뒤 다시 실행해 주세요."})


if __name__ == "__main__":
    unittest.main()
