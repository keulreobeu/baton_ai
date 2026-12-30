"""VERIFY-LITE-001 AC-07: what a V1 answers without Git is what the real Git answers. Needs the real Git, so V2, V3 and the CI run it."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from tests import quick_git

QUESTIONS = [(*quick_git.DIFF, "HEAD"), ("ls-files", "--others", "-z"), ("status", "--porcelain"), ("rev-parse", "HEAD"), ("rev-parse", "--git-common-dir"),
             ("rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir", "--show-toplevel"),
             ("rev-parse", "--path-format=absolute", "--git-common-dir", "--show-toplevel")]


def git(root, *args, **options):
    return quick_git.real_run(["git", "-C", str(root), *args], check=True, capture_output=True, **options).stdout


def write(name, data):
    def act(root): (root / name).parent.mkdir(exist_ok=True); (root / name).write_bytes(data)
    return act


def run(*args): return lambda root: git(root, *args)


def both(*steps): return lambda root: [step(root) for step in steps]


def same_times(root):
    before = (root / "b.txt").stat(); (root / "b.txt").write_bytes(b"c\n"); os.utime(root / "b.txt", ns=(before.st_atime_ns, before.st_mtime_ns))


def replaced_by_folder(root): (root / "a.txt").unlink(); (root / "a.txt").mkdir(); (root / "a.txt/k").write_bytes(b"1")


def conflict(root):
    blob = git(root, "rev-parse", "HEAD:a.txt").strip()
    git(root, "update-index", "--index-info", input=b"0 " + b"0" * 40 + b"\ta.txt\n100644 " + blob + b" 1\ta.txt\n")


nothing = lambda root: None
gone = lambda name: lambda root: (root / name).unlink()
edit = write("a.txt", b"z\n")
# name: (before the commit, after it, whether the change must be answered without Git where nothing converts line endings)
CASES = {
    "nothing": (nothing, nothing, True), "edit": (nothing, edit, True), "same size and times": (nothing, same_times, None),
    "deleted": (nothing, gone("a.txt"), True), "removed from the index only": (nothing, run("rm", "-q", "--cached", "a.txt"), True),
    "new file": (nothing, write("new/n.txt", b"q"), True), "ignored file": (write(".gitignore", b".env\n"), write(".env", b"S=1"), True),
    "staged new file": (nothing, both(write("n.txt", b"q"), run("add", "n.txt")), True),
    "staged new file, gone again": (nothing, both(write("n.txt", b"q"), run("add", "n.txt"), gone("n.txt")), True),
    "staged edit, undone on disk": (nothing, both(edit, run("add", "a.txt"), write("a.txt", b"one\ntwo\n")), True),
    "touched": (nothing, lambda root: os.utime(root / "a.txt"), None), "a commit on top": (nothing, both(edit, run("commit", "-qam", "2")), None),
    "a file became a folder": (nothing, replaced_by_folder, True), "empty folder": (nothing, lambda root: (root / "e").mkdir(), True),
    "names": (both(write("한글 이름.txt", b"1"), write("'q'.txt", b"1")), both(write("한글 이름.txt", b"2"), write("새 파일.txt", b"")), True),
    "crlf on disk": (nothing, write("a.txt", b"one\r\ntwo\r\n"), None), "crlf and an edit": (nothing, write("a.txt", b"one\r\nTWO\r\n"), True),
    "crlf in the commit": (write("c.txt", b"x\r\ny\r\n"), edit, None), "lone cr": (nothing, write("a.txt", b"one\rtwo\r\n"), True),
    "binary": (write("z.bin", b"\0\r\n\1"), write("z.bin", b"\0\n\1"), None),
    "line ending rules": (write(".gitattributes", b"*.txt text eol=crlf\n"), write("a.txt", b"one\r\ntwo\r\n"), None),
    "rules added later": (write("c.txt", b"x\r\ny\r\n"), write(".gitattributes", b"c.txt text\n"), None),
    "filter": (both(write(".gitattributes", b"*.txt filter=up\n"), run("config", "filter.up.clean", "tr A-Z a-z")), write("a.txt", b"ONE\nTWO\n"), False),
    "executable": (nothing, lambda root: (root / "a.txt").chmod(0o755), True), "executable in the index": (nothing, run("update-index", "--chmod=+x", "a.txt"), True),
    "modes ignored": (run("config", "core.filemode", "false"), lambda root: (root / "a.txt").chmod(0o755), True),
    "assumed unchanged": (nothing, both(run("update-index", "--assume-unchanged", "a.txt"), edit), False),
    "skipped": (nothing, both(run("update-index", "--skip-worktree", "a.txt"), edit), False),
    "intent to add": (nothing, both(write("n.txt", b"q"), run("add", "-N", "n.txt")), False), "conflict": (nothing, conflict, False),
    "index version 4": (nothing, both(run("update-index", "--index-version", "4"), edit), False),
    "split index": (nothing, both(run("update-index", "--split-index"), edit), False),
    "nested repository": (nothing, lambda root: ((root / "sub").mkdir(), git(root / "sub", "init", "-q"), (root / "sub/f").write_bytes(b"1")), False),
    "renamed in case": (nothing, lambda root: (root / "a.txt").rename(root / "A.txt"), False),
}


class QuickGitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(temp.cleanup); self.temp = Path(temp.name).resolve()
        clean = {name: value for name, value in os.environ.items() if not quick_git.ELSEWHERE.fullmatch(name)}
        patcher = patch.dict(os.environ, clean, clear=True); patcher.start(); self.addCleanup(patcher.stop)

    def repository(self, name, before, converts="false"):
        root = self.temp / name; root.mkdir(); git(root, "init", "-q")
        for key, value in (("user.name", "Offline"), ("user.email", "offline@example.invalid"), ("core.autocrlf", converts)): git(root, "config", key, value)
        write("a.txt", b"one\ntwo\n")(root); write("b.txt", b"b\n")(root); before(root)
        git(root, "add", "-A"); git(root, "commit", "-qm", "1")
        return root

    def plain(self, words, out):
        """The parts of an answer that BATON reads: names for a diff, folders for places."""
        if "diff" in words: return sorted(row.split(b"\t", 2)[2] for row in out.split(b"\0") if row)
        if words[0] == "ls-files": return sorted(out.split(b"\0"))
        if words[1:2] != ("HEAD",) and words[0] == "rev-parse": return [(self.where / os.fsdecode(line)).resolve() for line in out.splitlines()]
        return out

    def compare(self, root):
        """{question: answered without Git}; every answer given must be Git's."""
        self.where, given = root, {}
        for words in QUESTIONS:
            try: mine = quick_git.answer(root, words)
            except quick_git.AskGit: given[words] = False; continue
            given[words] = True
            self.assertEqual(self.plain(words, mine), self.plain(words, git(root, *words)), words)
        return given

    def check(self, converts):
        for number, (name, (before, after, expected)) in enumerate(CASES.items()):
            with self.subTest(case=name, autocrlf=converts):
                main = self.repository(f"{converts}{number}", before, converts); tree = self.temp / f"{converts}{number}-tree"
                git(main, "worktree", "add", "--detach", str(tree))
                for root in (main, tree):
                    self.compare(root); time.sleep(0.02); after(root); given = self.compare(root)
                    if converts == "false" and expected is not None: self.assertEqual(given[QUESTIONS[0]], expected)

    def test_every_answer_is_gits_own(self): self.check("false")

    def test_every_answer_is_gits_own_where_line_endings_are_converted(self): self.check("true")

    def test_other_questions_settings_and_places_go_to_git(self):
        root = self.repository("r", nothing)
        for words in (("rev-parse", "HEAD^"), ("rev-parse", "--show-prefix"), ("status",), ("ls-files", "-z"), ("add", "."), (*quick_git.DIFF, "main"), ()):
            with self.subTest(words=words), self.assertRaises(quick_git.AskGit): quick_git.answer(root, words)
        for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_CONFIG_COUNT"):
            with self.subTest(name=name), patch.dict(os.environ, {name: "1"}), self.assertRaises(quick_git.AskGit): quick_git.answer(root, ("rev-parse", "HEAD"))
        (root / "sub").mkdir()
        with self.assertRaises((quick_git.AskGit, OSError)): quick_git.answer(root / "sub", ("rev-parse", "HEAD"))
        broken = lambda: quick_git.run(["git", "-C", str(root / "sub/none"), "rev-parse", "HEAD"], capture_output=True)
        self.assertNotEqual(broken().returncode, 0)

    def test_a_commit_only_in_packed_refs_and_a_broken_index_go_to_git(self):
        root = self.repository("r", nothing); head = git(root, "rev-parse", "HEAD")
        git(root, "pack-refs", "--all")
        with self.assertRaises(quick_git.AskGit): quick_git.answer(root, ("rev-parse", "HEAD"))
        self.assertEqual(quick_git.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True).stdout, head)
        (root / ".git/index").write_bytes((root / ".git/index").read_bytes()[:-1] + b"?")
        with self.assertRaises(quick_git.AskGit): quick_git.answer(root, ("ls-files", "--others", "-z"))

    def test_only_a_v1_uses_it(self):
        with patch.object(subprocess, "run", quick_git.real_run):
            for value, used in (("1", True), ("0", False), ("", False)):
                with patch.dict(os.environ, {quick_git.FLAG: value}): quick_git.install()
                self.assertIs(subprocess.run is quick_git.run, used); subprocess.run = quick_git.real_run


if __name__ == "__main__": unittest.main()
