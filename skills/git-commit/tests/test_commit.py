#!/usr/bin/env python3
"""``commit.py`` commits the staged changes with exactly the provenance trailers."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

COMMIT = Path(__file__).resolve().parents[1] / "commit.py"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


class CommitTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.name", "Ann")
        git(self.repo, "config", "user.email", "ann@example.com")
        (self.repo / "a.py").write_text("a\n")
        git(self.repo, "add", "a.py")
        git(self.repo, "commit", "-qm", "init")
        self.base = git(self.repo, "rev-parse", "HEAD")
        (self.repo / "a.py").write_text("a2\n")
        (self.repo / "b.py").write_text("b\n")
        git(self.repo, "add", "a.py")

    def script(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(COMMIT), *args], cwd=self.repo, capture_output=True, text=True)

    def test_commits_staged_changes_with_exact_trailers(self):
        result = self.script("--description", "Change a", "--confirm-reviewed",
                             "--author-model", "model-1", "--author-model", "model-2",
                             "--author-model", "model-1", "--reviewer-model", "model-3")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD^"), self.base)
        self.assertEqual(git(self.repo, "log", "-1", "--format=%B"), "\n".join([
            "Change a", "", "Generated-by: model-1, model-2", "Approved-by: Ann <ann@example.com>",
            "Reviewed-by: Ann <ann@example.com>, model-3"]))
        self.assertEqual(git(self.repo, "show", "--name-only", "--format=", "HEAD"), "a.py",
                         "only staged changes are committed")

    def test_human_only_changes_name_no_model(self):
        result = self.script("--description", "Change a", "--confirm-reviewed")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git(self.repo, "log", "-1", "--format=%B"), "\n".join([
            "Change a", "", "Approved-by: Ann <ann@example.com>", "Reviewed-by: Ann <ann@example.com>"]))

    def test_review_confirmation_is_required(self):
        result = self.script("--description", "Change a")
        self.assertEqual(result.returncode, 1)
        self.assertIn("--confirm-reviewed", result.stderr)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), self.base)


if __name__ == "__main__":
    unittest.main()
