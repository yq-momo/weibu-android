"""Exercise parallel worktree creation using disposable local Git repositories."""
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import team_worktrees


def git(repo, *args):
    import subprocess
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          text=True, capture_output=True).stdout.strip()


class TeamWorktreeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "demo"
        self.repo.mkdir()
        import subprocess
        subprocess.run(["git", "-C", str(self.repo), "init", "-q", "-b", "main"], check=True)
        git(self.repo, "config", "user.name", "Test")
        git(self.repo, "config", "user.email", "test@example.invalid")
        (self.repo / "file.txt").write_text("base\n", encoding="utf-8")
        git(self.repo, "add", "file.txt")
        git(self.repo, "commit", "-qm", "base")
        self.base = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "update-ref", "refs/remotes/origin/main", self.base)

    def invoke(self, args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = team_worktrees.main(args, cwd=self.repo)
        return code, out.getvalue(), err.getvalue()

    def test_uses_one_pinned_base_without_switching_current_branch(self):
        (self.repo / "file.txt").write_text("later\n", encoding="utf-8")
        git(self.repo, "commit", "-am", "later", "-q")
        main_head = git(self.repo, "rev-parse", "HEAD")
        later = main_head
        git(self.repo, "update-ref", "refs/remotes/origin/main", self.base)
        root = Path(self.tmp.name) / "workers"
        actual = team_worktrees.run_git
        adds = 0

        def move_base_after_first_add(repo, *args, **kwargs):
            nonlocal adds
            result = actual(repo, *args, **kwargs)
            if args[:2] == ("worktree", "add"):
                adds += 1
                if adds == 1:
                    actual(repo, "update-ref", "refs/remotes/origin/main", later)
            return result

        with patch.object(team_worktrees, "run_git", side_effect=move_base_after_first_add):
            code, out, err = self.invoke(["sqlite", "review", "tests", "--base", "origin/main",
                                          "--root", str(root)])
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"Base commit: {self.base}", out)
        self.assertEqual(git(self.repo, "branch", "--show-current"), "main")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), main_head)
        for role in ("review", "tests"):
            path = root / "sqlite" / role
            self.assertEqual(git(path, "rev-parse", "HEAD"), self.base)
            self.assertEqual(git(path, "branch", "--show-current"), f"team/sqlite/{role}")

    def test_preflight_rejects_invalid_duplicate_existing_branch_and_path(self):
        root = Path(self.tmp.name) / "workers"
        for roles in (["bad/name"], ["same", "same"]):
            code, _, err = self.invoke(["topic", *roles, "--root", str(root)])
            self.assertEqual(code, 1)
            self.assertFalse(root.exists())
        git(self.repo, "branch", "team/topic/role", self.base)
        code, _, err = self.invoke(["topic", "role", "--root", str(root)])
        self.assertEqual(code, 1)
        self.assertIn("分支已存在", err)
        self.assertFalse(root.exists())
        path = root / "topic" / "role"
        path.mkdir(parents=True)
        code, _, err = self.invoke(["topic", "role", "--root", str(root)])
        self.assertEqual(code, 1)
        self.assertIn("路径已存在", err)

    def test_failed_later_add_keeps_prior_worktree_and_reports_it(self):
        actual = team_worktrees.run_git
        adds = 0

        def fail_second(repo, *args, **kwargs):
            nonlocal adds
            if args[:2] == ("worktree", "add"):
                adds += 1
                if adds == 2:
                    raise RuntimeError("synthetic second-add failure")
            return actual(repo, *args, **kwargs)

        with patch.object(team_worktrees, "run_git", side_effect=fail_second):
            code, out, err = self.invoke(["topic", "one", "two", "--base", "main",
                                          "--root", str(Path(self.tmp.name) / "workers")])
        first = Path(self.tmp.name) / "workers" / "topic" / "one"
        self.assertEqual(code, 1)
        self.assertTrue(first.is_dir())
        self.assertIn("Partial setup was kept", err)
        self.assertIn(str(first), err)
        self.assertIn("worktree " + first.as_posix() + "\n", git(self.repo, "worktree", "list", "--porcelain"))
        self.assertIn(f"Base commit: {self.base}", out)

    def test_topic_symlink_cannot_redirect_work_into_existing_checkout(self):
        root = Path(self.tmp.name) / "workers"
        root.mkdir()
        link = root / "topic"
        try:
            link.symlink_to(self.repo, target_is_directory=True)
        except OSError as error:
            if getattr(error, "winerror", None) != 1314:
                raise
            # Unprivileged Windows accounts can use a directory junction.
            import _winapi
            _winapi.CreateJunction(str(self.repo), str(link))
            self.assertEqual(link.resolve(), self.repo.resolve())
        code, _, _ = self.invoke(["topic", "inside", "--root", str(root)])
        self.assertEqual(code, 1)
        self.assertFalse((self.repo / "inside").exists())


if __name__ == "__main__":
    unittest.main()
