"""VERIFY-LITE-001 AC-07: what a V1 answers without Git is what the real Git answers. Needs the real Git, so V2, V3 and the CI run it."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from tests import quick_git
from tests.repository import commit_fixture

QUESTIONS = [(*quick_git.DIFF, "HEAD"), ("ls-files", "--others", "-z"), ("status", "--porcelain"), ("rev-parse", "HEAD"), ("rev-parse", "--is-inside-work-tree"), ("rev-parse", "--git-common-dir"),
             ("rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir", "--show-toplevel"),
             ("rev-parse", "--path-format=absolute", "--git-common-dir", "--show-toplevel"),
             ("rev-parse", "--verify", "HEAD^{commit}"), ("rev-parse", "--git-path", "index"), ("ls-files", "-z"), ("ls-files", "--stage", "-z"), ("ls-tree", "-r", "HEAD"),
             ("ls-files", "--others", "--exclude-standard", "-z"), ("ls-files", "-co", "--exclude-standard", "-z"), ("config", "--list", "-z")]

ABOUT_FILES = [QUESTIONS[0], QUESTIONS[1], QUESTIONS[2], ("ls-files", "--stage", "-z"), ("ls-tree", "-r", "HEAD")]
EVERYTHING = {"nothing", "names", "ignored file", "staged new file", "removed from the index only", "a commit on top"}  # the rest of the questions is not about the contents


def git(root, *args, **options):
    return quick_git.real_run(["git", "-C", str(root), *args], check=True, capture_output=True, **options).stdout


def write(name, data):
    def act(root): (root / name).parent.mkdir(exist_ok=True); (root / name).write_bytes(data)
    return act


def append(name, data): return lambda root: (root / name).write_bytes((root / name).read_bytes() + data)


def again(name):
    """The same bytes, a second later: Git compares whole seconds on some systems."""
    def act(root): info = (root / name).stat(); os.utime(root / name, ns=(info.st_atime_ns, info.st_mtime_ns + 2 * 10**9))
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
    "crlf that the index has too": (write("c.txt", b"x\r\ny\r\n"), again("c.txt"), True), "some lines crlf": (nothing, write("a.txt", b"one\r\ntwo\n"), True),
    "crlf and a control character": (write("c.txt", b"x\1\ny\n"), write("c.txt", b"x\1\r\ny\r\n"), None), "crlf after a cr": (write("c.txt", b"x\r\ny\n"), write("c.txt", b"x\r\r\ny\r\n"), None),
    "crlf from before the setting": (both(write("c.txt", b"x\r\ny\r\n"), lambda root: os.utime(root / "c.txt", (10**9, 10**9)), run("config", "core.autocrlf", "true")), run("config", "core.autocrlf", "false"), None),
    "crlf staged, lf in the commit": (nothing, both(run("config", "core.autocrlf", "false"), write("a.txt", b"one\r\ntwo\r\n"), run("add", "a.txt"), run("config", "core.autocrlf", "true"), again("a.txt")), None),
    "safe line endings": (run("config", "core.safecrlf", "false"), write("a.txt", b"one\r\ntwo\r\n"), False), "input only": (run("config", "core.autocrlf", "input"), write("a.txt", b"one\r\ntwo\r\n"), True),
    "no setting here": (run("config", "--unset", "core.autocrlf"), write("a.txt", b"one\r\ntwo\r\n"), None),
    "edit and delete": (write("sub/c.txt", b"c\n"), both(edit, gone("sub/c.txt")), True), "project file": (write("pyproject.toml", b"[project]\n"), nothing, True),
    "binary": (write("z.bin", b"\0\r\n\1"), write("z.bin", b"\0\n\1"), None),
    "binary, times only": (write("z.bin", b"\0png\n"), again("z.bin"), False),
    "binary by rule, times only": (both(write(".gitattributes", b"*.lock binary\n"), write("z.lock", b"1\n")), again("z.lock"), False),
    "crlf commit, lf on disk": (write("c.txt", b"x\r\ny\r\n"), write("c.txt", b"x\ny\n"), None),
    "rules deleted": (both(write(".gitattributes", b"*.txt ident\n"), write("i.txt", b"$Id$\n")), both(gone(".gitattributes"), again("i.txt")), False),
    "mode setting in a comment": (append(".git/config", b"# filemode = false\n"), lambda root: (root / "a.txt").chmod(0o755), False),
    "mode setting in quotes": (append(".git/config", b'[core]\n\tfilemode = "false"\n'), lambda root: (root / "a.txt").chmod(0o755), False),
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
        if len(words) > 1 and "dir" in words[-1] + words[1] or "--show-toplevel" in words: return [(self.where / os.fsdecode(line)).resolve() for line in out.splitlines()]
        return out

    def compare(self, root, questions=QUESTIONS):
        """{question: answered without Git}; every answer given must be Git's."""
        self.where, given = root, {}
        for words in (*questions, ("ls-tree", "--name-only", git(root, "rev-parse", "HEAD").decode().strip(), "--", "pyproject.toml")):
            try: mine = quick_git.answer(root, words)
            except quick_git.AskGit: given[words] = False; continue
            given[words] = True
            mine, real = self.plain(words, mine), self.plain(words, git(root, *words))
            if self.unseen and words[0] == "status" and not real: self.assertIn(mine, (b"", b" M b.txt\n")); continue
            if self.unseen and "diff" in words and not real: self.assertIn(mine, ([], [b"b.txt"])); continue
            self.assertEqual(mine, real, words)
        return given

    def check(self, converts, linked=False):
        for number, (name, (before, after, expected)) in enumerate(CASES.items()):
            self.unseen = name == "same size and times"  # Git may miss this edit, the files do not
            with self.subTest(case=name, autocrlf=converts):
                root = self.repository(f"{converts}{number}", before, converts)
                if linked: git(root, "worktree", "add", "--detach", str(self.temp / f"tree{number}")); root = self.temp / f"tree{number}"
                some = QUESTIONS if name in EVERYTHING else ABOUT_FILES
                self.compare(root, some[:1]); time.sleep(0.02); after(root); given = self.compare(root, some)
                if converts == "false" and expected is not None: self.assertEqual(given[QUESTIONS[0]], expected)

    def test_every_answer_is_gits_own(self): self.check("false")

    def test_every_answer_is_gits_own_where_line_endings_are_converted(self): self.check("true", linked=True)  # in a worktree, as a Task is

    def test_other_questions_settings_and_places_go_to_git(self):
        root = self.repository("r", nothing)
        for words in (("rev-parse", "HEAD^"), ("rev-parse", "--show-prefix"), ("status",), ("ls-files", "-s"), ("ls-tree", "-r", "HEAD^"), ("rev-parse", "--verify", "HEAD^{tree}"), ("add", "."), (*quick_git.DIFF, "main"), ()):
            with self.subTest(words=words), self.assertRaises(quick_git.AskGit): quick_git.answer(root, words)
        for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_CONFIG_COUNT"):
            with self.subTest(name=name), patch.dict(os.environ, {name: "1"}), self.assertRaises(quick_git.AskGit): quick_git.answer(root, ("rev-parse", "HEAD"))
        (root / "sub").mkdir()
        with self.assertRaises((quick_git.AskGit, OSError)): quick_git.answer(root / "sub", ("rev-parse", "HEAD"))
        broken = lambda: quick_git.run(["git", "-C", str(root / "sub/none"), "rev-parse", "HEAD"], capture_output=True)
        self.assertNotEqual(broken().returncode, 0)

    def test_a_folder_without_a_repository_and_a_commit_of_another_one(self):
        words = ("rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir")
        ask = lambda run, root, *words, **more: run(["git", "-C", str(root), *words], capture_output=True, **more)
        (self.temp / "sub").mkdir()
        with patch.object(quick_git, "real_run", side_effect=AssertionError): mine = ask(quick_git.run, self.temp / "sub", *words)
        real = ask(quick_git.real_run, self.temp / "sub", *words)
        self.assertEqual((mine.returncode, mine.stdout, mine.stderr[:27]), (real.returncode, real.stdout, real.stderr[:27]))
        with self.assertRaises(subprocess.CalledProcessError): ask(quick_git.run, self.temp / "sub", *words, check=True)
        self.assertNotEqual(ask(quick_git.run, self.temp / "none", *words).returncode, 0)
        root, other = self.repository("r", nothing), self.repository("o", write("n.txt", b"1")); (root / "sub").mkdir(); (root / "a.txt").write_bytes(b"2")
        self.assertEqual(ask(quick_git.run, root / "sub", *words).stdout, git(root / "sub", *words))  # inside a repository, and in a bare one
        git(self.temp, "init", "-q", "--bare", "bare"); self.assertEqual(ask(quick_git.run, self.temp / "bare", *words).stdout, git(self.temp / "bare", *words))
        commit = git(other, "rev-parse", "HEAD").decode().strip(); ask(quick_git.run, other, *quick_git.DIFF, commit)
        self.assertNotEqual(ask(quick_git.run, root, *quick_git.DIFF, commit).returncode, 0)

    def test_line_endings_follow_the_users_own_settings(self):
        root = self.repository("r", nothing); git(root, "config", "--unset", "core.autocrlf"); write("a.txt", b"one\r\ntwo\r\n")(root)
        for number, (settings, rules, answered) in enumerate((("", "", True), ("[core]\n\tautocrlf = true\n", "", True), ("[core]\n\tautocrlf = input\n", "", True), ("[core]\n\tautocrlf = 1\n", "", False),
                ("[include]\n\tpath = more\n", "", False), ("[core]\n\tattributesfile = ~/rules\n", "", False), ("", "*.txt text\n", False), ("", "# text\n*.doc diff=astextplain\n*.png -diff\n", True))):
            home = self.temp / f"home{number}"; (home / ".config/git").mkdir(parents=True); (home / ".gitconfig").write_text(settings, encoding="utf-8")
            (home / ".config/git/attributes").write_text(rules, encoding="utf-8")
            with self.subTest(settings=settings, rules=rules), patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home)}):
                os.environ.pop("XDG_CONFIG_HOME", None); self.unseen = False
                self.assertEqual(self.compare(root)[QUESTIONS[0]], answered)

    def test_a_replaced_object_goes_to_git(self):
        """Two repositories can have the same commit, and only one of them a replacement for something in it."""
        when = {**os.environ, "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}
        roots = []
        for name in ("r1", "r2"):
            root = self.repository(name, nothing); git(root, "commit", "-q", "--amend", "--reset-author", "-m", "same", env=when); roots.append(root)
        first, second = roots; words = (*quick_git.DIFF, "HEAD"); self.unseen = False
        self.assertEqual(git(first, "rev-parse", "HEAD"), git(second, "rev-parse", "HEAD"))
        write("a.txt", b"other\n")(first); git(first, "add", "."); tree = git(first, "write-tree").decode().strip()
        git(first, "replace", "HEAD^{tree}", tree)
        for pack in (False, True):
            if pack: git(first, "pack-refs", "--all")
            self.assertFalse(self.compare(first, [words])[words])
        self.assertTrue(self.compare(second, [words])[words])

    def test_the_settings_are_listed_as_they_are_now(self):
        root = self.repository("r", nothing); self.unseen = False; words = ("config", "--list", "-z")
        tree = self.temp / "tree"; git(root, "worktree", "add", "--detach", str(tree))
        for change in (("filter.x.clean", "cat"), ("--unset", "filter.x.clean"), ("core.hooksPath", "elsewhere")):
            git(root, "config", *change)
            for place in (root, tree): self.assertTrue(self.compare(place, [words])[words])
        for change in (("include.path", "../more"), ("extensions.worktreeConfig", "true")):  # other files decide too
            git(root, "config", *change); self.assertFalse(self.compare(root, [words])[words])

    def worktrees(self, before=nothing, converts="false"):
        """The same repository twice: worktrees `n` of Git, and `n` made here."""
        root = self.repository("r", before, converts)
        places = [self.temp / kind / "deep/n" for kind in ("git", "here", "first")]
        git(root, "worktree", "add", "--detach", str(places[0]), "HEAD")
        return root, *places

    def test_a_worktree_made_here_is_one_that_git_would_make(self):
        rules = both(write("sub/run.sh", b"x\r\ny\n"), lambda root: (root / "sub/run.sh").chmod(0o755), write("e.txt", b"1\n2\n"), write(".gitattributes", b"e.txt text eol=crlf\n"))
        for converts in ("false", "true"):
            with self.subTest(autocrlf=converts), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp, patch.object(self, "temp", Path(temp).resolve()):
                root, made, here, first = self.worktrees(rules, converts); common = root / ".git/worktrees"
                commit = git(root, "rev-parse", "HEAD").decode().strip(); add = lambda place: quick_git.run(["git", "-C", str(root), "worktree", "add", "--detach", str(place), commit], capture_output=True, check=True)
                self.assertRaises(quick_git.AskGit, quick_git.write, root, ("worktree", "add", "--detach", str(first), commit))  # the name `n` is in use
                git(root, "worktree", "remove", "--force", "--force", str(made)); add(first); git(root, "worktree", "remove", "--force", "--force", str(first))
                files, calls = [], []; quick_git._outside_values()
                for place in (made, here):
                    with patch.object(quick_git, "real_run", side_effect=AssertionError) if place is here else patch.dict(quick_git._checkouts, clear=True): out = add(place).stdout
                    index, _ = quick_git._index(common / "n")  # its own times, not those of the worktree that was copied
                    for name, (_, _, seen) in index.items(): info = (place / name).stat(); self.assertEqual((seen[0], seen[1], seen[2]), (info.st_mtime_ns // 10**9, info.st_mtime_ns % 10**9, info.st_size), name)
                    self.assertEqual((git(place, "diff-files"), git(place, "status", "--porcelain")), (b"", b""))  # its record of the files is right as it is
                    listed = [git(root, "worktree", "list", "--porcelain").replace(os.fsencode(place.as_posix()), b""), git(place, "ls-files", "--stage"), git(place, "rev-parse", "HEAD", "--is-inside-work-tree")]
                    files.append({str(path.relative_to(place)): (path.read_bytes(), path.stat().st_mode) for path in place.rglob("*") if path.is_file() and path.name != ".git"})
                    calls.append([out, *listed, sorted(path.relative_to(common).as_posix() for path in common.rglob("*"))]); git(root, "fsck", "--strict")
                    write("sub/run.sh", b"changed")(place); write("new/n.txt", b"1")(place)
                    done = quick_git.write(root, ("worktree", "remove", "--force", "--force", str(place))); self.assertEqual((done.returncode, done.stdout), (0, b""))
                    self.assertFalse(place.exists() or common.exists()); self.assertEqual(git(root, "worktree", "list", "--porcelain").count(b"worktree "), 1); git(root, "worktree", "prune", "-v")
                self.assertEqual(files[0], files[1]); self.assertEqual(calls[0], calls[1])

    def test_a_worktree_that_is_not_plain_goes_to_git(self):
        root, made, here, first = self.worktrees(); git(root, "worktree", "remove", "--force", str(made))
        add = lambda place, base="HEAD": quick_git.write(root, ("worktree", "add", "--detach", str(place), base)); remove = lambda place: quick_git.write(root, ("worktree", "remove", "--force", "--force", str(place)))
        add(first); remove(first); add(here)
        refused = lambda act, *args: self.assertRaises((quick_git.AskGit, OSError), act, *args)
        refused(add, here); refused(add, made); refused(add, self.temp / "x", "0" * 40); refused(add, self.temp / "x", "main"); refused(add, Path("x")); refused(remove, root); refused(remove, self.temp / "none")
        refused(quick_git.write, here, ("worktree", "remove", "--force", "--force", str(here)))
        (here / "sub").mkdir(); git(here / "sub", "init", "-q"); refused(remove, here); self.assertTrue((here / "a.txt").is_file())
        with self.subTest("hooks elsewhere"):
            git(root, "config", "core.hooksPath", "hooks")
            refused(add, self.temp / "x"); git(root, "config", "--unset", "core.hooksPath")
        (root / ".git/hooks").mkdir(exist_ok=True); write(".git/hooks/post-checkout", b"#!/bin/sh\n")(root); refused(add, self.temp / "x")
        other = self.repository("o", write("o.txt", b"")); theirs = self.temp / "theirs"; git(other, "worktree", "add", "--detach", str(theirs)); refused(remove, theirs)
        with patch.dict(os.environ, {"GIT_DIR": "x"}): refused(add, self.temp / "x")

    def test_a_worktree_that_git_made_but_cannot_be_copied_is_there(self):
        root = self.repository("r", nothing); add = lambda place: quick_git.run(["git", "-C", str(root), "worktree", "add", "--detach", str(place), "HEAD"], capture_output=True)
        for name in ("a b", ".x"): self.assertEqual(add(self.temp / name).returncode, 0); self.assertTrue((self.temp / name / "a.txt").is_file())
        with patch.object(quick_git, "LIMIT", 0): self.assertEqual(add(self.temp / "many").returncode, 0)

    def test_two_callers_with_one_name_do_not_touch_each_other(self):
        root, made, here, first = self.worktrees(); git(root, "worktree", "remove", "--force", str(made)); add = lambda place: quick_git.write(root, ("worktree", "add", "--detach", str(place), "HEAD"))
        add(first); quick_git.write(root, ("worktree", "remove", "--force", "--force", str(first))); real = quick_git._outside_values
        def meanwhile():
            with patch.object(quick_git, "_outside_values", real): add(here); (here / "work.txt").write_bytes(b"1")
            return real()
        with patch.object(quick_git, "_outside_values", meanwhile), self.assertRaises(FileExistsError): add(first)
        self.assertTrue((here / "work.txt").is_file()); self.assertFalse(first.exists()); self.assertEqual(git(here, "status", "--porcelain"), b"?? work.txt\n")
        moved = self.temp / "moved"; here.rename(moved); self.assertRaises(quick_git.AskGit, quick_git.write, root, ("worktree", "remove", "--force", "--force", str(moved))); self.assertTrue((moved / "work.txt").is_file())
        (root / ".git/worktrees/n").rename(root / ".git/worktrees/n1"); self.assertRaises(quick_git.AskGit, add, here)  # still registered under the other name

    def test_a_folder_in_use_and_a_file_that_is_also_elsewhere(self):
        root, made, here, first = self.worktrees(); outside = self.temp / "outside"; outside.write_bytes(b"1"); outside.chmod(0o755); mode = outside.stat().st_mode
        os.link(outside, made / "linked"); words = ("worktree", "remove", "--force", "--force", str(made))
        with patch.object(Path, "rmdir", side_effect=PermissionError): self.assertEqual(quick_git.write(root, words).returncode, 255)
        self.assertEqual((outside.stat().st_mode, list(made.iterdir())), (mode, [])); self.assertEqual(git(root, "worktree", "list", "--porcelain").count(b"worktree "), 1)

    def test_a_link_is_never_followed_out_of_a_worktree(self):
        root, made, here, first = self.worktrees(); outside = self.temp / "outside"; outside.mkdir(); (outside / "kept.txt").write_bytes(b"1"); link = made / "link"
        def point(at):
            if os.name == "nt": quick_git.real_run(["cmd", "/c", "mklink", "/J", str(at), str(outside)], check=True, capture_output=True)
            else: at.symlink_to(outside, target_is_directory=True)
        remove = lambda place: quick_git.write(root, ("worktree", "remove", "--force", "--force", str(place)))
        point(link); self.assertRaises(quick_git.AskGit, remove, made)
        with patch.object(quick_git, "_disk"): self.assertRaises(quick_git.AskGit, remove, made)  # it came after the look at the files
        self.assertTrue((outside / "kept.txt").is_file() and (made / ".git").is_file())
        with patch.object(quick_git, "_places", side_effect=AssertionError): self.assertRaises(quick_git.AskGit, remove, link)

    def test_a_worktree_that_cannot_be_written_leaves_nothing(self):
        root, made, here, first = self.worktrees(); git(root, "worktree", "remove", "--force", str(made)); words = ("worktree", "add", "--detach")
        quick_git.write(root, (*words, str(first), "HEAD")); git(root, "worktree", "remove", "--force", str(first))
        with patch.object(quick_git, "restat", side_effect=OSError), self.assertRaises(OSError): quick_git.write(root, (*words, str(here), "HEAD"))
        self.assertFalse(here.exists() or (root / ".git/worktrees/n").exists())

    def test_an_ignored_secret_is_neither_opened_nor_copied(self):
        root = self.repository("r", write(".gitignore", b".env\n")); write(".env", b"S=1")(root); edit(root); opened, real = [], open
        look = lambda name, *a, **k: opened.append(os.path.basename(str(name))) or real(name, *a, **k)
        with patch("builtins.open", look), patch("io.open", look):  # `Path.read_bytes` uses the second one
            for words in (QUESTIONS[0], ("ls-files", "--others", "-z")): quick_git.answer(root, words)
            for name in ("one", "two"): quick_git.write(root, ("worktree", "add", "--detach", str(self.temp / name), "HEAD")); self.assertFalse((self.temp / name / ".env").exists())
        self.assertTrue({"a.txt", "index"} <= set(opened)); self.assertNotIn(".env", opened)

    def test_settings_of_the_checkout_itself_do_not_count(self):
        root = self.repository("r", nothing, "true"); git(root, "config", "extensions.worktreeConfig", "true"); git(root, "config", "--worktree", "core.autocrlf", "true"); home = self.temp / "home"; home.mkdir(); before = os.getcwd()
        with patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home), quick_git.FLAG: "1"}), patch.dict(quick_git._outside, clear=True), patch.object(subprocess, "run", quick_git.real_run):
            for name in ("XDG_CONFIG_HOME", quick_git.OUTSIDE): os.environ.pop(name, None)
            known = quick_git.real_run(["git", "config", "--system", "--get-all", "core.autocrlf"], capture_output=True, text=True).stdout.split()
            try: os.chdir(root); quick_git.install()
            finally: os.chdir(before)
            self.assertEqual(list(json.loads(os.environ[quick_git.OUTSIDE]).values()), [known])

    def test_the_call_itself_must_be_plain(self):
        root = self.repository("r", nothing); words = ["-C", str(root), "rev-parse", "HEAD"]; head = git(root, "rev-parse", "HEAD")
        plain = {"capture_output": True, "env": {**os.environ, "GIT_TERMINAL_PROMPT": "0"}}
        with patch.object(quick_git, "real_run", side_effect=AssertionError):
            self.assertEqual(quick_git.run(["git", "--no-optional-locks", *words], **plain).stdout, head)
            for args, options in ((["git", *words], {**plain, "env": {**os.environ, "GIT_DIR": "x"}}), (["git", *words], {**plain, "cwd": "."}), (["git", *words], {}), (["git", "-c", "a.b=c", *words], plain)):
                with self.subTest(args=args[1:3], options=sorted(options)), self.assertRaises(AssertionError): quick_git.run(args, **options)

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
            told = json.dumps({"some files": ["true"]})  # by the process that started this one: nothing is asked again
            with patch.dict(os.environ, {quick_git.FLAG: "1", quick_git.OUTSIDE: told}), patch.dict(quick_git._outside, clear=True), patch.object(quick_git, "real_run", side_effect=AssertionError):
                quick_git.install(); self.assertEqual(quick_git._outside, {"some files": ["true"]})


class PreparationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(temp.cleanup); self.temp = Path(temp.name).resolve()

    def test_test_databases_do_not_wait_for_the_disk(self):
        one = lambda c, name: c.execute("PRAGMA " + name).fetchone()[0]
        with closing(sqlite3.connect(self.temp / "a.db", timeout=7)) as c:
            self.assertEqual((one(c, "synchronous"), one(c, "journal_mode"), one(c, "busy_timeout")), (0, "delete", 7000))
            with self.assertRaises(ZeroDivisionError), c: c.execute("CREATE TABLE t(x)"); c.commit(); c.execute("INSERT INTO t VALUES(1)"); 1 / 0
            self.assertEqual(one(c, "user_version"), 0); self.assertEqual(c.execute("SELECT count(*) FROM t").fetchone()[0], 0)  # rolled back as ever
            c.execute("PRAGMA journal_mode=WAL")
        with closing(sqlite3.connect(self.temp / "a.db")) as c: self.assertEqual(one(c, "journal_mode"), "wal")
        (self.temp / "b.db").write_bytes(b"not a database" * 100)
        with closing(sqlite3.connect(self.temp / "b.db")) as c, self.assertRaises(sqlite3.DatabaseError): c.execute("SELECT 1 FROM sqlite_master")

    def test_a_copied_repository_is_the_one_git_would_make(self):
        made = []
        for name in ("first", "copy"):
            root = self.temp / name; (root / "sub").mkdir(parents=True); write("a.txt", b"one\n")(root); write("sub/b.txt", b"b\r\n")(root)
            for file in ("a.txt", "sub/b.txt"): os.utime(root / file, (10**9 + len(made),) * 2)  # another second for each, or Git cannot tell the copies apart
            commit_fixture(root, ("user.name", "Offline"), ("user.email", "offline@example.invalid"), branch="main", message="made for this test")
            self.assertEqual((git(root, "diff-files"), git(root, "status", "--porcelain")), (b"", b"")); git(root, "fsck", "--strict")  # the times are right before `status` may correct them
            made.append((git(root, "rev-parse", "HEAD", "HEAD^{tree}"), git(root, "config", "--local", "--list"), git(root, "symbolic-ref", "HEAD")))
        self.assertEqual(*made); self.assertIn(b"user.name=Offline\nuser.email=offline@example.invalid\n", made[0][1])
        write("a.txt", b"two\n")(self.temp / "copy"); git(self.temp / "copy", "commit", "-qam", "2")
        self.assertEqual(git(self.temp / "first", "rev-parse", "HEAD", "HEAD^{tree}"), made[0][0])
        other = self.temp / "other"; other.mkdir(); write("a.txt", b"other\n")(other)
        commit_fixture(other, ("user.name", "Offline"), ("user.email", "offline@example.invalid"), branch="main", message="made for this test")
        self.assertEqual(git(other, "show", "HEAD:a.txt"), b"other\n")


if __name__ == "__main__": unittest.main()
