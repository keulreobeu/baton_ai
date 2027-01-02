"""LOST-TESTS-001: the warning about tests that a change took away. No model is called."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from baton import group, inbox, lost_tests
from baton.isolation import git, snapshot
from tests import test_group, test_provider_chain

BEFORE = '''import unittest
class A(unittest.TestCase):
    def helper(self, x): self.assertEqual(x, 1)
    def test_one(self):
        self.assertEqual(one(), 1)
        self.assertTrue(one())
    def test_two(self):
        with self.assertRaises(ValueError): two()
def test_three():
    assert three() == 3
'''


def compared(before, after, name="tests/test_a.py", other="tests/test_b.py"):
    """`after` is the new text of the file, or {file: text}."""
    after = after if isinstance(after, dict) else {name: after}
    side = lambda files: {file: lost_tests.read(file, text.encode()) for file, text in files.items()}
    return lost_tests.compare(side({name: before}), side(after))


class CompareTests(unittest.TestCase):
    def test_removed_and_switched_off_tests_and_fewer_checks_in_python(self):
        file = "tests/test_a.py"
        change = lambda *pairs: compared(BEFORE, self.replaced(BEFORE, *pairs))
        self.assertEqual(change(), ({}, {}))
        self.assertEqual(compared(BEFORE, {}), ({file: ["A.test_one", "A.test_two", "test_three"]}, {file: [("A.helper", 1, 0)]}))
        for pair in (("def test_three", "def check_three"), ("def test_three", "@pytest.mark.skip(reason='later')\ndef test_three"),
                     ("def test_three", "@pytest.mark.skipif(True, reason='later')\ndef test_three"),
                     ("def test_three():\n    assert three() == 3", "# def test_three():\n#     assert three() == 3"),
                     ("def test_three():\n    assert three() == 3", '"""\ndef test_three():\n    assert three() == 3\n"""')):
            self.assertEqual(change(pair)[0], {file: ["test_three"]}, pair)
        for pair in (("class A(unittest.TestCase)", "@unittest.skip('later')\nclass A(unittest.TestCase)"), ("class A(unittest.TestCase)", "class A")):
            self.assertEqual(change(pair)[0], {file: ["A.test_one", "A.test_two"]}, pair)
        # A check that cannot fail is not one.
        for pair in (("        self.assertTrue(one())\n", ""), ("self.assertTrue(one())", "self.assertTrue(True)"), ("self.assertTrue(one())", "assert (one(), 'text')"),
                     ("self.assertTrue(one())", "one()")):
            self.assertEqual(change(pair), ({}, {file: [("A.test_one", 2, 1)]}), pair)
        for check in ("with self.assertLogs('app'): one()", "self.assertTemplateUsed('a.html')", "expect(page).to_have_title('x')"):
            self.assertEqual(compared(f"def test_a():\n    {check}\n", "def test_a(): one()\n")[1], {file: [("test_a", 1, 0)]}, check)
        self.assertEqual(change(("self.assertEqual(x, 1)", "pass")), ({}, {file: [("A.helper", 1, 0)]}))
        self.assertEqual(compared("assert one()\nassert two()\n", "assert one()\n"), ({}, {file: [("함수 밖", 2, 1)]}))

    @staticmethod
    def replaced(text, *pairs):
        for old, new in pairs:
            assert text.count(old) == 1, old
            text = text.replace(old, new)
        return text

    def test_a_move_a_new_name_and_more_tests_are_not_a_loss(self):
        for after in (BEFORE.replace("test_three", "test_third"), BEFORE.replace("class A(", "class Renamed("), BEFORE + "def test_four(): assert four()\n",
                      BEFORE.replace("three() == 3", "three() == 4"), {"tests/test_b.py": BEFORE}, {"tests/test_b.py": BEFORE.replace("three() == 3", "three() == 4")},
                      BEFORE.replace("        self.assertTrue(one())\n", "        self.assertFalse(one())\n"), BEFORE.replace("\n", "\r\n"), "\ufeff" + BEFORE):
            self.assertEqual(compared(BEFORE, after), ({}, {}), after)
        # Where no test runner looks, or with fewer checks, it is one.
        self.assertEqual(len(compared(BEFORE, {"tests/old.py": BEFORE})[0]["tests/test_a.py"]), 3)
        moved = {"tests/test_b.py": BEFORE.replace("        self.assertTrue(one())\n", "")}
        self.assertEqual(compared(BEFORE, moved), ({}, {"tests/test_a.py": [("A.test_one", 2, 1)]}))
        # The same content under another name in another file can test something else.
        self.assertEqual(compared("def test_a(): assert value\n", {"tests/test_a.py": "", "tests/test_b.py": "def test_b(): assert value\n"})[0], {"tests/test_a.py": ["test_a"]})
        # One test removed and another written: the number stays the same and the loss does not hide.
        self.assertEqual(compared(BEFORE, BEFORE.replace("def test_three():\n    assert three() == 3", "def test_new():\n    assert new()"))[0], {"tests/test_a.py": ["test_three"]})
        # A test of the same name about something else does not hide it either.
        new = "class B(unittest.TestCase):\n    def test_two(self): self.assertEqual(other.thing(5), [6])\n"
        gone = BEFORE.replace("    def test_two(self):\n        with self.assertRaises(ValueError): two()\n", "")
        for after in ({"tests/test_a.py": gone + new}, {"tests/test_a.py": gone, "tests/test_b.py": new}): self.assertEqual(compared(BEFORE, after)[0], {"tests/test_a.py": ["A.test_two"]})
        twice = "def test_a(): assert a()\ndef test_a(): assert b()\n"
        self.assertEqual(compared(twice, "def test_a(): assert b()\n"), ({}, {}))

    def test_other_languages_are_read_by_patterns(self):
        script = "describe('x', () => {\n  it('adds', () => { expect(add(1, 2)).toBe(3); expect(add(0, 0)).toBe(0); });\n  test.each([[1, 2]])('each %i', (a) => { expect(a).toBe(1); });\n});\n"
        java = "class AdderTest {\n  @Test\n  @DisplayName(\"adds\")\n  public void adds() { assertEquals(3, add(1, 2)); }\n  @Test void zero() { assertThat(add(0, 0)).isZero(); }\n}\n"
        ruby = "class AddTest < Minitest::Test\n  def test_adds\n    assert_equal 3, add(1, 2)\n    expect { add }.to raise_error\n  end\n  def test_zero\n    assert_nil zero\n  end\nend\n"
        swift = "class T: XCTestCase {\n  func testAdd() { XCTAssertEqual(add(1, 2), 3); XCTAssertTrue(ok) }\n}\n"
        sharp = "class T {\n  [Fact]\n  public void Adds() { Assert.Equal(3, Add(1, 2)); Assert.Throws<E>(() => Add()); }\n}\n"
        for name, text, pair, gone, fewer in (
                ("test/add_test.rb", ruby, ("    assert_equal 3, add(1, 2)\n", ""), [], [("test_adds", 2, 1)]),
                ("test/add_test.rb", ruby, ("    expect { add }.to raise_error\n", ""), [], [("test_adds", 2, 1)]),
                ("test/add_test.rb", ruby, ("  def test_zero\n    assert_nil zero\n  end\n", ""), ["test_zero"], []),
                ("Tests/T.swift", swift, ("XCTAssertEqual(add(1, 2), 3); ", ""), [], [("testAdd", 2, 1)]),
                ("Tests/T.cs", sharp, (" Assert.Throws<E>(() => Add());", ""), [], [("Adds", 2, 1)]),
                ("Tests/T.cs", sharp, ("[Fact]", "[Fact(Skip = \"later\")]"), ["Adds"], []),
                ("src/test/T.kt", "class T {\n @Test fun `adds two`() { assertFailsWith<E> { add() } }\n}\n", ("assertFailsWith<E> { add() }", "add()"), [], [("adds two", 1, 0)]),
                ("src/test/T.kt", "class T {\n @Test fun adds() { assertFailsWith<E> { add() } }\n}\n", ("@Test", "@Test(enabled = false)"), ["adds"], []),
                ("add_test.go", "func (s *Suite) TestAdd() { s.Equal(1, 1) }\n", ("TestAdd", "oldAdd"), ["TestAdd"], []),
                ("web/a.test.ts", script, ("test.each", "test.skip.each"), ["each %i"], []),
                ("web/a.test.ts", script, ("  it('adds', () => { expect(add(1, 2)).toBe(3);", "  it('adds', () => { add(1, 2); // expect(add(1, 2)).toBe(3);\n"), [], [("adds", 2, 1)]),
                ("web/a.test.ts", script, ("  it('adds'", "  it.skip('adds'"), ["adds"], []),
                ("web/a.test.ts", script, ("  it('adds'", "  // it('adds'"), ["adds"], []),
                ("web/a.test.ts", script, ("test.each([[1, 2]])('each %i', (a) => { expect(a).toBe(1); });", ""), ["each %i"], []),
                ("web/a.test.ts", script, (" expect(add(0, 0)).toBe(0);", ""), [], [("adds", 2, 1)]),
                ("web/a.test.ts", script, ("expect(add(0, 0))", "expect(true)"), [], [("adds", 2, 1)]),
                ("src/test/AdderTest.java", java, ("  @Test void zero() { assertThat(add(0, 0)).isZero(); }\n", ""), ["zero"], []),
                ("src/test/AdderTest.java", java, ("assertEquals(3, add(1, 2));", "add(1, 2);"), [], [("adds", 1, 0)]),
                ("add_test.go", "func TestAdd(t *testing.T) {\n if add(1, 2) != 3 { t.Errorf(\"no\") }\n}\n", ("func TestAdd", "func oldAdd"), ["TestAdd"], []),
                ("tests/add.rs", "#[test]\nfn adds() { assert_eq!(add(1, 2), 3); }\n", ("#[test]\n", ""), ["adds"], []),
                ("test/add_test.rb", "test \"adds\" do\n  assert_equal 3, add(1, 2)\nend\n", ("test \"adds\"", "# test \"adds\""), ["adds"], [])):
            found = compared(text, self.replaced(text, pair), name)
            self.assertEqual((found[0].get(name, []), found[1].get(name, [])), (gone, fewer), (name, pair))
            self.assertEqual(compared(text, text.replace("\n", "\r\n"), name), ({}, {}))
        # Names that come more than once are told apart by their content.
        works = "describe('a', () => { it('works', () => { expect(a()).toBe(1); expect(a(2)).toBe(3); }); });\n"
        more = "describe('b', () => { it('works', () => { expect(other.thing(7)).toEqual([8]); }); });\n"
        self.assertEqual(compared(works, more + works, "a.test.js"), ({}, {}))
        self.assertEqual(compared(works + more, more, "a.test.js"), ({"a.test.js": ["works"]}, {}))
        cases = "class T {\n [TestCase(1)]\n public void A(int x) { Assert.That(x, Is.Positive); }\n}\n"
        self.assertEqual(compared(cases, cases.replace("[TestCase(1)]", "[TestCase(2)]\n [TestCase(1)]"), "Tests/T.cs"), ({}, {}))
        for text in ("class T {\n @Test void a() { assertTrue(x()); }\n}\n", "#[test]\nfn a() { assert!(x()); }\n"):
            off = text.replace("@Test", "@Disabled(\"later\") @Test").replace("#[test]", "#[ignore]\n#[test]")
            self.assertEqual(list(compared(text, off, "tests/a.rs" if "fn" in text else "test/A.java")[0].values()), [["a"]])
        # What a pattern or a raw string holds hides nothing after it, and a block in Ruby does not end its method.
        for name, line in (("a.test.js", "it('a', () => { x = s.replace(/\"/g, ''); y = /^https:\\/\\/`/.test(s); expect(x).toBe(1); });"),
                           ("a_test.go", "func TestA(t *testing.T) { x := `\\`; if x != y { t.Errorf(`no`) } }"), ("test/a_test.rb", "def test_a\n assert_raises(E) { f }\n refute_equal(1, f)\nend\ndef helper\n assert f\nend")):
            check = {"a.test.js": "expect(x).toBe(1);", "a_test.go": "t.Errorf(`no`)", "test/a_test.rb": "refute_equal(1, f)"}[name]
            (found,), = compared(line, line.replace(check, ""), name)[1].values()
            self.assertEqual((found[0], found[1] - found[2]), ("test_a" if name.endswith("rb") else "TestA" if name.endswith("go") else "a", 1), name)
        # A new test above a helper, text that only looks like a check, and a test block that is none.
        helper = script + "function same(a) { expect(a).toBe(1); }\n"
        self.assertEqual(compared(helper, helper.replace("function same", "it('new', () => { expect(1 + a).toBe(2); });\nfunction same"), "a.test.js"), ({}, {}))
        self.assertEqual(compared("it('a', () => { expect(a); log('expect(b)'); });", "it('a', () => { expect(a); });", "a.test.js"), ({}, {}))
        self.assertEqual(list(lost_tests.read("a.test.js", b"test.describe('x', () => { test('y', () => {}); });")), ["y", ""])

    def test_hostile_text_takes_no_long_time(self):
        size = lost_tests.MAX_BYTES - 10
        for name, start, piece in (("a.js", "it('", "\\a"), ("a.js", "it('", "\\'"), ("a.js", "", "/*\n"), ("a.js", "", "it'a'"), ("a.js", "", "it.each("), ("a.js", "", "it.each(['a',"),
                                   ("a.js", "", "it('a',("), ("a.js", "", ".assert"), ("a.js", "assert", ".a"), ("a.cs", "", "[Fact]"), ("a.rs", "", "'a "), ("a.js", "", " "), ("a.js", "", "func ("), ("a.js", "", "(/["), ("a.js", "", "(/a")):
            text = (start + piece * (size // len(piece)))[:size].encode(); began = time.monotonic()
            lost_tests.read(name, text)
            self.assertLess(time.monotonic() - began, 20, (name, piece))
        names = [f"def test_{n}(): assert f({n}, {n + 1})\n" for n in range(3000)]; began = time.monotonic()
        self.assertEqual(len(compared("".join(names), "".join(names).replace("test_", "test_x").replace("f(", "g("))[0]["tests/test_a.py"]), 3000)
        self.assertLess(time.monotonic() - began, 20)


class FolderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve(); (self.root / "tests").mkdir()
        git(self.root, "init", "-q"); git(self.root, "config", "user.name", "t"); git(self.root, "config", "user.email", "t@example.invalid"); git(self.root, "config", "core.autocrlf", "false")
        self.write("tests/test_A.py", BEFORE); self.write("tests/data.json", "{}"); self.write("app.py", "def f(): assert x\n"); self.write("tests/run.sh", "true\n")
        git(self.root, "add", "."); git(self.root, "commit", "-qm", "base")

    def write(self, name, text): (self.root / name).write_text(text, encoding="utf-8", newline="")

    def lost(self): return lost_tests.lost(self.root, "HEAD", tuple(sorted(snapshot(self.root).items())))

    def test_the_folder_is_compared_with_the_start(self):
        self.write("app.py", "def f(): pass\n"); self.write("tests/data.json", "[]"); self.write("tests/test_new.py", "def test_x(): assert y\n")
        self.assertIsNone(self.lost())
        (self.root / "tests/test_A.py").unlink(); (self.root / "tests/run.sh").unlink()
        self.assertEqual(self.lost(), {"message": lost_tests.MESSAGE, "lines": ["tests/run.sh: 파일이 없어짐", "tests/test_A.py: 없어지거나 꺼진 테스트 3개 (A.test_one, A.test_two, test_three)",
                                                                                "tests/test_A.py: 검사가 줄어든 곳 1개 (A.helper 1→0)"]})
        self.write("tests/test_B.py", BEFORE); self.write("tests/run.sh", "true\n")
        self.assertIsNone(self.lost())

    def test_interpreter_caches_take_no_place(self):
        self.write(".gitignore", "__pycache__/\n"); git(self.root, "add", "."); git(self.root, "commit", "-qm", "ignore"); (self.root / "tests/__pycache__").mkdir()
        for n in range(lost_tests.MAX_FILES + 5): (self.root / f"tests/__pycache__/a{n}.pyc").write_bytes(b"")
        (self.root / "tests/test_A.py").unlink()
        self.assertEqual(len(self.lost()["lines"]), 2)

    def test_what_cannot_be_read_is_said(self):
        self.write("tests/test_A.py", "def broken(:\n")
        self.assertEqual(self.lost(), {"message": lost_tests.UNKNOWN, "lines": ["읽지 못한 테스트 파일 1개: tests/test_A.py"]})
        for error, kept in ((MemoryError, True), (PermissionError, False)):  # a file that another program held can be read later
            with patch.object(lost_tests, "read", side_effect=error):
                self.write("tests/test_A.py", BEFORE + "# " + error.__name__); self.assertEqual(self.lost()["message"], lost_tests.UNKNOWN)
            self.assertEqual(self.lost() is not None, kept)
        with patch.object(lost_tests, "compare", side_effect=MemoryError): self.write("tests/test_A.py", BEFORE + "#"); self.assertEqual(self.lost()["message"], lost_tests.UNKNOWN)
        self.write("tests/a_test.cc", "TEST(A, B) {}\n"); self.assertIsNone(self.lost())
        git(self.root, "add", "."); git(self.root, "commit", "-qm", "c"); self.write("tests/a_test.cc", "")
        self.assertEqual(self.lost()["lines"], ["읽지 못한 테스트 파일 1개: tests/a_test.cc"])
        git(self.root, "checkout", "-q", "tests/a_test.cc")
        self.assertEqual(lost_tests.lost(self.root, "no-such-commit", ()), {"message": lost_tests.UNKNOWN, "lines": []})
        many = "".join(f"def test_{n}(): assert x\n" for n in range(9)); self.write("tests/test_A.py", many); git(self.root, "commit", "-qam", "many")
        self.write("tests/test_A.py", "")
        self.assertIn("9개 (test_0, test_1, test_2, test_3, test_4 외 4개)", self.lost()["lines"][0])


class InboxTests(test_provider_chain.ProviderChainTests):
    """Reuses the fixture only; its own tests are removed below."""
    def test_the_item_warns_and_can_still_be_approved(self):
        (self.root / "tests/test_old.py").write_text("def test_old(): assert x\n", encoding="utf-8"); git(self.root, "add", "."); git(self.root, "commit", "-m", "old")
        from baton.execution import ExecutionResult
        class Remover:
            def preflight(self, cwd, stop): return None, ""
            def execute(self, request, stop):
                (Path(request.cwd) / "tests/test_old.py").unlink(); return ExecutionResult(summary="done")
        _, _, task = self.run_chain(self.body(("claude",), assurance="fast"), {"claude": Remover()})
        shown, = [item for item in inbox.pending(self.store) if item["task"] == task]
        self.assertEqual(shown["lost_tests"], {"message": lost_tests.MESSAGE, "lines": ["tests/test_old.py: 없어지거나 꺼진 테스트 1개 (test_old)"]})
        self.assertIn("approve", shown["answers"])
        with patch.object(inbox, "snapshot", side_effect=OSError):  # the changed files cannot even be listed
            unread, = [item for item in inbox.pending(self.store) if item["task"] == task]
        self.assertEqual((unread["changed_files"], unread["lost_tests"]), (None, {"message": lost_tests.UNKNOWN, "lines": []}))
        self.assertEqual(inbox.answer(self.store, task, "approve", shown["token"], "kim")["state"], "COMPLETED")


class GroupWarningTests(test_group.GroupTests):
    """Reuses the fixture only; its own tests are removed below."""
    def test_the_whole_group_warns_before_its_one_approval(self):
        (self.root / "tests/test_kept.py").write_text(test_group.good("kept")["tests/test_kept.py"].replace("from kept import value", "value = 1"), encoding="utf-8")
        git(self.root, "add", "tests"); git(self.root, "commit", "-m", "kept")
        self.ais["codex"].writes["b"] = {**test_group.good("b"), "tests/test_kept.py": "import unittest\n"}
        self.started(test_group.item("a"), test_group.item("b", allowed_paths=["src/b.py", "tests/test_b.py", "tests/test_kept.py"])); self.work(2)
        shown, = group.pending(self.store)
        self.assertEqual((shown["reason"], shown["lost_tests"]), ("group_review_required", {"message": lost_tests.MESSAGE, "lines": ["tests/test_kept.py: 없어지거나 꺼진 테스트 1개 (T.test_kept)"]}))
        self.assertEqual(self.say("approve")["status"], "completed"); self.assertIsNone(self.show()["lost_tests"])


for _case in (InboxTests, GroupWarningTests):
    for _name in dir(_case):
        if _name.startswith("test_") and _name not in vars(_case): setattr(_case, _name, None)
del _case


if __name__ == "__main__":
    unittest.main()
