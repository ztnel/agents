#!/usr/bin/env python3
"""Tests for home-staged worktree path construction."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "worktree_new.py"
SPEC = importlib.util.spec_from_file_location("worktree_new", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class StagedWorktreePathTests(unittest.TestCase):
    def test_preserves_branch_hierarchy_under_home(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            actual = MODULE.staged_worktree_path(Path("/src/widgets"), "feat/auth", home)
            self.assertEqual(actual, home / ".worktrees" / "widgets" / "feat" / "auth")

    def test_rejects_path_traversal(self) -> None:
        with self.assertRaises(MODULE.UsageError):
            MODULE.staged_worktree_path(Path("/src/widgets"), "feat/../escape")


class TrackedContextTests(unittest.TestCase):
    """Tracked context stays as checked out; untracked context is shared."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name).resolve()
        self.main = base / "widgets"
        self.env = {**os.environ, "HOME": str(base / "home"), "GIT_CONFIG_GLOBAL": os.devnull}
        self.git(base, "init", "-q", "--bare", "origin.git")
        self.git(base, "init", "-q", "-b", "main", str(self.main))
        (self.main / "sub").mkdir()
        (self.main / "sub" / "code.txt").write_text("code")
        (self.main / "AGENTS.md").write_text("tracked")
        self.git(self.main, "add", ".")
        self.git(self.main, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
        self.git(self.main, "remote", "add", "origin", str(base / "origin.git"))
        self.git(self.main, "push", "-q", "origin", "main")
        (self.main / "AGENTS.md").write_text("edited in main")
        (self.main / "sub" / "AGENTS.md").write_text("local")
        self.target = base / "home" / ".worktrees" / "widgets" / "feat"

    def git(self, cwd: Path, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=cwd, env=self.env, check=True, text=True, capture_output=True).stdout

    def script(self, name: str, *args: str) -> None:
        result = subprocess.run([sys.executable, str(SCRIPT.parent / name), *args],
                                cwd=self.main, env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def assert_tracked_kept(self) -> None:
        self.assertFalse((self.target / "AGENTS.md").is_symlink())
        self.assertEqual((self.target / "AGENTS.md").read_text(), "tracked")
        self.assertEqual(self.git(self.target, "status", "--short", "-uno"), "")

    def test_links_only_untracked_context(self) -> None:
        self.script("worktree_new.py", "feat")
        self.assert_tracked_kept()
        self.assertTrue((self.target / "sub" / "AGENTS.md").is_symlink())

    def test_copy_then_relink_keeps_tracked_context(self) -> None:
        self.script("worktree_new.py", "--copy-agent-context", "feat")
        self.assert_tracked_kept()
        self.assertFalse((self.target / "sub" / "AGENTS.md").is_symlink())
        self.script("relink_agent_context.py", "--apply")
        self.assert_tracked_kept()
        self.assertTrue((self.target / "sub" / "AGENTS.md").is_symlink())


class NewBranchUpstreamTests(unittest.TestCase):
    """A new branch must not track its base, or a push can land on main."""

    def setUp(self) -> None:
        TrackedContextTests.setUp(self)

    git = TrackedContextTests.git
    script = TrackedContextTests.script

    def upstream(self, branch: str) -> str:
        return self.git(self.main, "for-each-ref", "--format=%(upstream:short)", f"refs/heads/{branch}").strip()

    def test_new_branch_has_no_upstream(self) -> None:
        self.git(self.main, "config", "branch.autoSetupMerge", "always")
        self.script("worktree_new.py", "feat")
        self.script("worktree_new.py", "explicit", "origin/main")
        self.assertEqual(self.upstream("feat"), "")
        self.assertEqual(self.upstream("explicit"), "")

    def test_branch_on_origin_tracks_itself(self) -> None:
        self.git(self.main, "push", "-q", "origin", "main:shared")
        self.script("worktree_new.py", "shared")
        self.assertEqual(self.upstream("shared"), "origin/shared")


if __name__ == "__main__":
    unittest.main()
