#!/usr/bin/env python3
"""``commit.py`` prepares the message, the agent commits, ``verify`` checks the result."""

from __future__ import annotations

import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

COMMIT = Path(__file__).resolve().parents[1] / "commit.py"
CREDIT = "Co-authored-by: Host <host@example.com>"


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
        git(self.repo, "add", "a.py")

    def script(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(COMMIT), *args], cwd=self.repo, capture_output=True, text=True)

    def prepare(self) -> list[str]:
        result = self.script("--description", "Change a", "--confirm-reviewed",
                             "--author-model", "model-1", "--author-model", "model-2",
                             "--author-model", "model-1", "--reviewer-model", "model-3")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), self.base, "prepare must not commit")
        line = next(line for line in result.stdout.splitlines() if line.strip().startswith("git commit -F"))
        return shlex.split(line)

    def test_host_credit_is_accepted_and_reported(self):
        command = self.prepare()
        subprocess.run([*command[:2], "--trailer", CREDIT, *command[2:]], cwd=self.repo, check=True,
                       capture_output=True)
        result = self.script("verify")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Host credit: Host <host@example.com>", result.stdout)
        self.assertEqual(git(self.repo, "log", "-1", "--format=%B"), "\n".join([
            "Change a", "", "Generated-by: model-1, model-2", "Approved-by: Ann <ann@example.com>",
            "Reviewed-by: Ann <ann@example.com>, model-3", CREDIT]))
        self.assertNotEqual(self.script("verify").returncode, 0, "verify consumes the prepared state")

    def test_missing_credit_only_warns(self):
        subprocess.run(self.prepare(), cwd=self.repo, check=True, capture_output=True)
        result = self.script("verify")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("warning: no Co-authored-by trailer", result.stderr)

    def test_edited_message_is_refused(self):
        command = self.prepare()
        message = Path(command[-1]).read_text().replace("model-2", "model-9")
        git(self.repo, "commit", "-qm", message)
        result = self.script("verify")
        self.assertEqual(result.returncode, 1)
        self.assertIn("differs from the prepared message", result.stderr)

    def test_changed_index_is_refused(self):
        command = self.prepare()
        (self.repo / "b.py").write_text("b\n")
        git(self.repo, "add", "b.py")
        subprocess.run(command, cwd=self.repo, check=True, capture_output=True)
        result = self.script("verify")
        self.assertEqual(result.returncode, 1)
        self.assertIn("prepared staged tree", result.stderr)

    def test_author_model_is_required(self):
        result = self.script("--description", "Change a", "--confirm-reviewed")
        self.assertEqual(result.returncode, 1)
        self.assertIn("--author-model is required", result.stderr)


if __name__ == "__main__":
    unittest.main()
