import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from veridex.runner import git_commit

GIT = shutil.which("git")


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd,
                   check=True, capture_output=True)


def commit_file(repo, name, message):
    (repo / name).write_text("x", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", message)


@unittest.skipUnless(GIT, "git not installed")
class GitProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_not_a_repo_gives_none(self):
        self.assertIsNone(git_commit(self.root))

    def test_repo_without_commits_gives_none(self):
        git(self.root, "init", "-q")
        self.assertIsNone(git_commit(self.root))

    def test_repo_root_with_commit_gives_hash(self):
        git(self.root, "init", "-q")
        commit_file(self.root, "a.txt", "c1")
        h = git_commit(self.root)
        self.assertTrue(h and 4 <= len(h) <= 12)

    def test_project_inside_a_parent_repo_does_not_report_the_parents_hash(self):
        git(self.root, "init", "-q")
        commit_file(self.root, "a.txt", "parent commit")
        child = self.root / "veridex"
        child.mkdir()
        self.assertIsNotNone(git_commit(self.root))   # the parent itself is fine
        self.assertIsNone(git_commit(child))           # a subfolder must not borrow the parent's hash

    def test_nested_own_repo_reports_its_own_hash(self):
        git(self.root, "init", "-q")
        commit_file(self.root, "a.txt", "parent")
        child = self.root / "veridex"
        child.mkdir()
        git(child, "init", "-q")
        commit_file(child, "b.txt", "child")
        self.assertNotEqual(git_commit(child), git_commit(self.root))
        self.assertIsNotNone(git_commit(child))


if __name__ == "__main__":
    unittest.main()
