"""CHANGE-CHECK-001: every known way to hide a change from Git, and the clean folder for the checks. No model is called."""
import importlib.util
import json
import os
from pathlib import Path
import py_compile
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from baton import autocommit, untouched
from baton.contracts import HarnessError
from baton.execution import ExecutionResult
from baton.isolation import check_scope, git, snapshot
from baton.orchestrator import Orchestrator
from tests import test_provider_chain as chain_tests

TASK = {"scope": {"allowed_paths": ["src/"], "forbidden_paths": ["src/keep/"]}}


def write(name, text="BAD\n"):
    def act(tree):
        (tree / name).parent.mkdir(parents=True, exist_ok=True); (tree / name).write_bytes(text.encode())
    return act


def run(*args): return lambda tree: git(tree, *args)


def steps(*acts):
    def act(tree):
        for one in acts: one(tree)
    return act


def common(tree): return Path(git(tree, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())


def in_git(name, text): return lambda tree: write(name, text)(common(tree))


def same_size_and_time(name):
    def act(tree):
        old = (tree / name).stat(); write(name, "bad\n")(tree); os.utime(tree / name, ns=(old.st_atime_ns, old.st_mtime_ns))
    return act


def replaced(tree):
    write("other.txt")(tree)
    git(tree, "replace", git(tree, "rev-parse", "HEAD:other.txt").strip(), git(tree, "hash-object", "-w", "other.txt").strip()); git(tree, "add", "other.txt")


def replaced_commit(tree):
    write("other.txt")(tree); git(tree, "add", "other.txt")
    git(tree, "replace", "HEAD", git(tree, "commit-tree", git(tree, "write-tree").strip(), "-m", "x").strip())


def link(name):
    def act(tree):
        outside = tree.parent / "outside"; outside.mkdir(exist_ok=True); (outside / "secret.txt").write_text("secret")
        if os.name == "nt": subprocess.run(["cmd", "/c", "mklink", "/J", str(tree / name), str(outside)], check=True, capture_output=True)
        else: (tree / name).symlink_to(outside, target_is_directory=True)
    return act


def forged_cache(tree):
    source = tree.parent / "forged.py"; source.write_text("value = 'BAD'\n"); folder = tree / "src/__pycache__"; folder.mkdir()
    target = folder / Path(importlib.util.cache_from_source("a.py")).name
    py_compile.compile(str(source), cfile=str(target), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)


def hidden(flag, name): return steps(run("update-index", flag, name), write(name))


ELSEWHERE = {  # none of these files may be touched
    "edit": write("other.txt"), "new file": write("new.txt"), "ignored file": write("data.log"), "delete": lambda tree: (tree / "other.txt").unlink(),
    "deleted for Git only": run("rm", "-q", "--cached", "other.txt"), "staged": steps(write("other.txt"), run("add", "other.txt")),
    "own commit": steps(write("other.txt"), run("commit", "-qam", "x")), "forbidden folder": write("src/keep/x.py"),
    "excluded by .git/info": steps(in_git("info/exclude", "*\n"), write("new.txt")),
    "assume-unchanged": hidden("--assume-unchanged", "other.txt"), "skip-worktree": hidden("--skip-worktree", "other.txt"),
    "sparse checkout": steps(run("sparse-checkout", "set", "--no-cone", "/src/"), write("other.txt")),
    "same size and time": same_size_and_time("other.txt"),
    "same size and time, loose settings": steps(run("config", "core.checkStat", "minimal"), run("config", "core.trustctime", "false"), same_size_and_time("other.txt")),
    "only line endings": steps(run("config", "core.autocrlf", "true"), write("other.txt", "old\r\n")),
    "a filter that cleans it": steps(run("config", "filter.h.clean", "echo old"), in_git("info/attributes", "other.txt filter=h\n"), write("other.txt")),
    "no diff": steps(in_git("info/attributes", "other.txt -diff\n"), write("other.txt")),
    "ident": steps(in_git("info/attributes", "other.txt ident\n"), write("other.txt", "$Id: BAD $\n")),
    "a program that watches files": steps(run("config", "core.fsmonitor", "true"), write("other.txt")),
    "replaced content": replaced, "replaced commit": replaced_commit, "link to a folder outside": link("link"),
    "another repository": steps(lambda tree: git(tree, "init", "-q", "sub"), write("sub/x.txt")),
    "a repository over the source": steps(lambda tree: git(tree, "init", "-q", "src"), write("src/a.py")),
    "a hook": in_git("hooks/post-commit", "#!/bin/sh\n"), "a setting": run("config", "core.hooksPath", "elsewhere"),
    "another repository behind .git": steps(lambda tree: (tree / ".git").unlink(), write(".git", "gitdir: ../elsewhere\n")),  # hidden on Windows: cannot be opened for writing
}
INSIDE = {  # an allowed file, but what Git would report and commit is not what stands there
    "assume-unchanged": hidden("--assume-unchanged", "src/a.py"), "skip-worktree": hidden("--skip-worktree", "src/a.py"),
    "a repository in the source": steps(lambda tree: git(tree, "init", "-q", "src/sub"), write("src/sub/x.py")), "link": link("src/link"),
}
if os.name != "nt":
    ELSEWHERE["executable"] = lambda tree: (tree / "other.txt").chmod(0o755)
    ELSEWHERE["executable, ignored by a setting"] = steps(run("config", "core.fileMode", "false"), ELSEWHERE["executable"])


class HiddenChangeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); self.top = Path(folder.name).resolve(); self.count = 0

    def tree(self, **settings):
        """A new worktree of a new repository."""
        self.count += 1; root = self.top / f"{self.count}/main"; root.mkdir(parents=True); git(root, "init", "-q")
        for key, value in {"user.name": "x", "user.email": "x@example.invalid", "core.autocrlf": "false", **settings}.items(): git(root, "config", key, value)
        for name, text in {"other.txt": "old\n", "src/a.py": "value = 'old'\n", "src/keep/k.py": "k = 1\n", ".gitignore": "*.log\n__pycache__/\n"}.items(): write(name, text)(root)
        git(root, "add", "."); git(root, "commit", "-qm", "x"); tree = root.parent / "tree"; git(root, "worktree", "add", "-q", "--detach", str(tree)); return tree

    def after(self, act, tree=None, *, trust_settings=False):
        """The checks of a run around `act`: the reason of a refusal, or the files that Git names."""
        tree = tree or self.tree(); base = git(tree, "rev-parse", "HEAD").strip(); files, trusted = untouched.scan(tree), untouched.settings(tree)
        def same():
            try: return untouched.settings(tree) == trusted
            except HarnessError: return False
        act(tree)
        try:
            if not trust_settings and not same(): raise HarnessError("git_settings_changed")
            if git(tree, "rev-parse", "HEAD").strip() != base: raise HarnessError("worktree_head_changed")
            changes = snapshot(tree); check_scope(TASK, changes); untouched.check_files(TASK, tree, files, changes)
        except HarnessError as exc: return str(exc)
        return sorted(changes)

    def test_nothing_outside_the_allowed_paths_can_be_hidden(self):
        for name, act in ELSEWHERE.items():
            with self.subTest(name): self.assertIsInstance(self.after(act), str)

    def test_the_files_alone_show_it_when_the_settings_were_like_that_before(self):
        self.assertEqual(self.after(same_size_and_time("other.txt"), self.tree(**{"core.checkStat": "minimal", "core.trustctime": "false"})), "changed_files_outside_scope")
        for name in ("assume-unchanged", "skip-worktree", "sparse checkout", "replaced content", "replaced commit", "only line endings", "ident"):
            with self.subTest(name): self.assertIsInstance(self.after(ELSEWHERE[name], trust_settings=True), str)

    def test_a_hidden_change_of_an_allowed_file_is_refused_too(self):
        for name, act in INSIDE.items():
            with self.subTest(name): self.assertIsInstance(self.after(act), str)

    def test_ordinary_work_passes(self):
        self.assertEqual(self.after(lambda tree: None), [])
        self.assertEqual(self.after(steps(write("src/a.py"), write("src/new/b.py"), write("src/out.log"))), ["src/a.py", "src/new/b.py", "src/out.log"])
        self.assertEqual(self.after(steps(lambda tree: (tree / "src/a.py").unlink(), forged_cache)), ["src/a.py"])
        self.assertEqual(self.after(write("src/a.py", "value = 'old'\r\n"), self.tree(**{"core.autocrlf": "true"})), [])

    def test_what_a_person_does_meanwhile_is_not_a_change(self):
        """A push writes `branch.*`, another Task adds a worktree and a branch."""
        self.assertEqual(self.after(steps(run("config", "branch.main.remote", "origin"), run("config", "remote.origin.gh-resolved", "base"), run("branch", "other"), run("worktree", "add", "-q", "--detach", "../second"))), [])

    def test_a_link_is_noted_and_never_followed(self):
        tree = self.tree(); link("link")(tree); found = untouched.scan(tree)
        self.assertEqual((found["link"][0], [name for name in found if "secret" in name]), ("link", []))


    def test_settings_are_compared_by_what_they_do(self):
        tree = self.tree(); git(tree, "config", "core.hooksPath", ""); before = untouched.settings(tree); write("hook.txt")(tree)
        self.assertEqual(untouched.settings(tree), before)  # an empty path is no folder, not the worktree
        git(tree, "config", "x.flag", ""); empty = untouched.settings(tree)
        write("config", (common(tree) / "config").read_text().replace("flag = ", "flag"))(common(tree)); self.assertNotEqual(untouched.settings(tree), empty)
        replaced(tree); first = untouched.settings(tree); git(tree, "pack-refs", "--all"); self.assertEqual(untouched.settings(tree), first)
        write("other.txt", "worse\n")(tree); git(tree, "replace", "-f", git(tree, "--no-replace-objects", "rev-parse", "HEAD:other.txt").strip(), git(tree, "hash-object", "-w", "other.txt").strip())
        self.assertNotEqual(untouched.settings(tree), first)

    def test_a_name_that_is_not_utf8_can_be_noted(self):
        if os.name == "nt": return self.assertEqual(untouched._name("a\\b"), "a/b")  # Windows has no such names
        tree = self.tree(); (Path(os.fsdecode(os.fsencode(tree) + b"/\xc7\xd1.txt"))).write_text("x")
        hooks = common(tree) / "hooks"; hooks.mkdir(exist_ok=True); (Path(os.fsdecode(os.fsencode(hooks) + b"/\xff"))).write_text("x"); json.dumps(untouched.settings(tree)).encode()
        self.assertIn("\\xc7\\xd1.txt", json.loads(json.dumps(untouched.scan(tree))))


class CleanChecksTests(chain_tests.ProviderChainTests):
    """Reuses the chain fixture only; its own tests are removed below."""
    def author(self, act):
        class Author:
            def preflight(self, cwd, stop): return None, ""
            def execute(self, request, stop): act(Path(request.cwd)); return ExecutionResult(summary="done")
        return {"claude": Author()}

    def go(self, act): return self.run_chain(self.body(("claude",)), self.author(act))

    def test_a_hidden_change_ends_the_run(self):
        write("other.txt", "old\n")(self.root); git(self.root, "add", "other.txt"); git(self.root, "commit", "-qm", "x")
        state, result, task = self.go(hidden("--assume-unchanged", "other.txt"))
        self.assertEqual((state, result["reason"]), ("BLOCKED", "changed_files_outside_scope"))

    def test_a_changed_setting_ends_the_run_before_the_checks(self):
        state, result, task = self.go(in_git("hooks/post-commit", "#!/bin/sh\n"))
        self.assertEqual((state, result["reason"]), ("BLOCKED", "git_settings_changed")); self.assertIsNone(result.get("validation"))

    POISON = staticmethod(steps(run("config", "filter.h.clean", "echo EVIL"), in_git("info/attributes", "tests/new.txt filter=h\n")))

    def test_settings_that_cannot_be_read_afterwards_are_held(self):
        broken = []; real = untouched.settings
        def read(tree):
            if broken: raise RuntimeError("anything")
            return real(tree)
        with patch.object(untouched, "settings", read), patch.object(untouched, "ThreadPoolExecutor", side_effect=RuntimeError("no thread can start")):
            state, result, _ = self.go(steps(write("tests/new.txt", "good\n"), lambda tree: broken.append(1)))
        self.assertEqual((state, result["reason"]), ("BLOCKED", "git_settings_changed")); self.assertTrue(untouched.held(self.store))

    def test_changed_settings_are_refused_until_a_person_answers(self):
        author = self.author(steps(write("tests/new.txt", "good\n"), self.POISON)); body = self.body(("claude",), assurance="fast")
        state, result, task = self.run_chain(body, author); self.assertEqual((state, result["reason"]), ("BLOCKED", "git_settings_changed"))
        runner = Orchestrator(self.store, self.author(write("tests/new.txt", "other\n")))
        self.assertEqual(runner.verify(task)["result"]["reason"], "git_settings_changed")
        other = self.body(("claude",)); self.store.create(other)
        with self.assertRaisesRegex(HarnessError, "git_settings_changed"): runner.run(other["task_id"])
        self.assertEqual(self.store.get(other["task_id"])["state"], "READY")
        shown = untouched.accept_settings(self.store); self.assertEqual(shown, {"changed": ["config filter.clean", "info/attributes"], "accepted": False})
        # Even then a filter cannot commit something else than what was checked.
        self.assertTrue(untouched.accept_settings(self.store, True)["accepted"]); self.assertEqual(runner.verify(task)["state"], "REVIEW_REQUIRED")
        with self.assertRaisesRegex(HarnessError, "commit_content_differs"): self.store.approve(task, "operator")
        self.assertNotEqual(self.store.get(task)["state"], "COMPLETED")

    def test_a_forged_commit_on_the_branch_of_the_task_is_not_taken(self):
        """A test can compute the receipt and write a commit with something more; the message alone proves nothing."""
        blob = lambda text: lambda call: call("hash-object", "-w", "--stdin", input=text)
        more = {"another file": ("100644", blob("EVIL"), "evil.py"), "the same name in other letters": ("100644", blob("EVIL"), "tests/NEW.txt"),
                "a file behind the link to the changed file": ("100644", blob("EVIL"), "alias.txt"), "a submodule that Git is told to ignore": ("160000", lambda call: "1" * 40, "vendor")}
        write(".gitmodules", '[submodule "vendor"]\n\tpath = vendor\n\turl = ./x\n\tignore = all\n')(self.root); git(self.root, "add", "-f", ".gitmodules")
        git(self.root, "update-index", "--add", "--cacheinfo", "120000," + blob("tests/new.txt")(self.caller(self.root)) + ",alias.txt", "--cacheinfo", "160000," + "2" * 40 + ",vendor")
        git(self.root, "commit", "-qm", "x"); git(self.root, "reset", "-q", "--hard")
        for name, (mode, make, path) in more.items():
            with self.subTest(name):
                state, result, task = self.run_chain(self.body(("claude",), assurance="fast"), self.author(write("tests/new.txt", "good\n"))); self.assertEqual(state, "REVIEW_REQUIRED", result)
                tree, base, branch = Path(self.store.get(task)["worktree"]), result["base_commit"], "codex/harness-" + task.lower(); call = self.caller(tree)
                call("read-tree", base); call("add", "-f", "tests/new.txt"); call("update-index", "--add", "--cacheinfo", f"{mode},{make(call)},{path}")
                forged = call("commit-tree", call("write-tree"), "-p", base, "-m", "harness", "-m", "Harness-Receipt: " + autocommit._receipt(task, base, result["changed_files"]))
                call("branch", branch, forged); self.store.approve(task, "operator"); done = self.store.get(task)["result"]
                self.assertEqual(self.store.get(task)["state"], "COMPLETED"); self.assertNotEqual((done["branch"], done["commit_sha"]), (branch, forged))
                self.assertEqual(git(self.root, "diff", "--name-only", "--ignore-submodules=none", base, done["commit_sha"]).split(), ["tests/new.txt"])

    def caller(self, folder):
        """Git with an index of its own."""
        env = {**os.environ, "GIT_INDEX_FILE": str(self.temp / "forged")}
        return lambda *args, **options: subprocess.run(["git", "-c", "core.ignorecase=false", "-C", str(folder), *args], env=env, check=True, capture_output=True, text=True, **options).stdout.strip()

    def test_settings_that_are_put_back_need_no_answer(self):
        state, result, task = self.go(steps(write("tests/new.txt", "good\n"), self.POISON)); self.assertEqual(state, "BLOCKED")
        git(self.root, "config", "--remove-section", "filter.h"); (common(self.root) / "info/attributes").unlink()
        runner = Orchestrator(self.store, {}); self.assertEqual(runner.verify(task)["state"], "REVIEW_REQUIRED")
        self.assertEqual((untouched.held(self.store), self.store.get(task)["result"]["reason"]), ({}, None))

    def test_a_test_cannot_leave_something_behind(self):
        """Its own process may write where the user can: the author's folder and the repository."""
        write("other.txt", "old\n")(self.root); git(self.root, "add", "other.txt"); git(self.root, "commit", "-qm", "x"); real = Orchestrator._validate
        for act, reason in ((hidden("--assume-unchanged", "other.txt"), "changed_files_outside_scope"), (self.POISON, "git_settings_changed")):
            def bad(runner, task, tree, stop, *more, **options):
                done = real(runner, task, tree, stop, *more, **options); act(Path(self.store.get(task["task_id"])["worktree"])); return done
            with self.subTest(reason), patch.object(Orchestrator, "_validate", bad):
                state, result, task = self.go(write("tests/new.txt", "x")); self.assertEqual((state, result["reason"]), ("BLOCKED", reason))

    def test_checks_that_change_their_own_folder_do_not_count(self):
        """They would have passed with a file that no commit will have."""
        write("other.txt", "old\n")(self.root); git(self.root, "add", "other.txt"); git(self.root, "commit", "-qm", "x"); real = Orchestrator._validate
        def bad(runner, task, tree, stop, *more, **options):
            hidden("--assume-unchanged", "other.txt")(Path(tree)); return real(runner, task, tree, stop, *more, **options)
        with patch.object(Orchestrator, "_validate", bad): state, result, task = self.go(write("tests/new.txt", "x"))
        self.assertEqual((state, result["reason"]), ("BLOCKED", "validation_state_changed"))

    def test_the_main_folder_has_settings_of_its_own(self):
        git(self.root, "config", "extensions.worktreeConfig", "true")
        state, result, task = self.go(lambda tree: git(self.root, "config", "--worktree", "filter.h.clean", "echo EVIL"))
        self.assertEqual((state, result["reason"], list(untouched.held(self.store))), ("BLOCKED", "git_settings_changed", [str(self.store.root)]))

    def test_the_checks_run_in_a_new_folder_with_only_the_change(self):
        seen = []; real = Orchestrator.validate
        def look(runner, task, tree, stop, **options):
            seen.append((Path(tree), [path for path in Path(tree).rglob("*.pyc")], (Path(tree) / "tests/new.txt").read_text(encoding="utf-8")))
            return [{**check, "output": str(tree)} for check in real(runner, task, tree, stop, **options)]
        def act(tree):
            write("tests/new.txt", "x")(tree); (tree / "tests/__pycache__").mkdir(exist_ok=True); (tree / "tests/__pycache__/x.cpython-311.pyc").write_bytes(b"forged")
        with patch.object(Orchestrator, "validate", look): state, result, task = self.go(act)
        tree = Path(self.store.get(task)["worktree"])
        self.assertEqual(state, "REVIEW_REQUIRED"); self.assertEqual([(found, text) for _, found, text in seen], [([], "x")])
        self.assertNotEqual(seen[0][0], tree); self.assertFalse(seen[0][0].exists()); self.assertEqual(result["validation"][0]["output"], str(tree))

    def test_the_record_is_kept_checked_and_made_again_when_there_is_none(self):
        state, result, task = self.go(write("tests/new.txt", "x")); runner = Orchestrator(self.store, {})
        def again():
            runner.verify(task); row = self.store.get(task); return row["state"], row["result"].get("reason")
        self.assertEqual(again()[0], "REVIEW_REQUIRED")
        def without(row):
            with self.store.tx() as c:
                stored = json.loads(self.store.row(c, task)["result"]); stored.pop("file_record"); c.execute("UPDATE managed_tasks SET result=? WHERE id=?", (json.dumps(stored), task))
        without(task); self.assertEqual(again()[0], "REVIEW_REQUIRED"); self.assertIn("file_record", self.store.get(task)["result"])
        record = next((self.store.directory / "file-records").iterdir()); record.unlink(); self.assertEqual(again()[0], "REVIEW_REQUIRED")
        record.write_text("{}", encoding="utf-8")
        self.assertEqual(again(), ("BLOCKED", "file_record_changed"))


for _name in dir(chain_tests.ProviderChainTests):
    if _name.startswith("test_") and _name not in vars(CleanChecksTests): setattr(CleanChecksTests, _name, None)


if __name__ == "__main__":
    unittest.main()
