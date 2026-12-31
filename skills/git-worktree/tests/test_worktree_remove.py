#!/usr/bin/env python3
"""End-to-end tests: removal needs --force only when work would be lost."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]


class RemoveTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.main = self.base / "widgets"
        config = self.base / "gitconfig"
        config.write_text('[user]\n\tname = t\n\temail = t@t\n[protocol "file"]\n\tallow = always\n')
        self.env = {**os.environ, "HOME": str(self.base / "home"), "GIT_CONFIG_GLOBAL": str(config)}
        self.git(self.base, "init", "-q", "--bare", "-b", "main", "origin.git")
        self.git(self.base, "clone", "-q", "origin.git", str(self.main))
        (self.main / ".gitignore").write_text(".agents/\n")
        (self.main / "code.txt").write_text("code")
        self.commit(self.main, "init")
        self.git(self.main, "push", "-q", "origin", "HEAD:main")
        (self.main / ".agents").mkdir()
        (self.main / ".agents" / "note").write_text("shared")
        (self.main / "AGENTS.md").write_text("shared")
        self.target = self.base / "home" / ".worktrees" / "widgets" / "feat"

    def git(self, cwd: Path, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=cwd, env=self.env, check=True, text=True, capture_output=True).stdout

    def commit(self, repo: Path, message: str) -> None:
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", message)

    def run_script(self, name: str, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPTS / name), *args],
                              cwd=self.main, env=self.env, text=True, capture_output=True)

    def create(self) -> None:
        result = self.run_script("worktree_new.py", "feat")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def add_nested_submodules(self) -> None:
        """Give main a submodule ``lib`` that itself contains ``deep``."""
        for name in ("deep", "lib"):
            source = self.base / f"{name}-src"
            self.git(self.base, "init", "-q", "-b", "main", str(source))
            (source / "f").write_text(name)
            if name == "lib":
                self.git(source, "submodule", "add", "-q", str(self.base / "deep-src"), "deep")
            self.commit(source, name)
        self.git(self.main, "submodule", "add", "-q", str(self.base / "lib-src"), "lib")
        self.git(self.main, "commit", "-qm", "add lib")
        self.git(self.main, "push", "-q", "origin", "HEAD:main")

    def assert_removed(self, *args: str) -> None:
        result = self.run_script("worktree_remove.py", "feat", *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.target.exists())
        self.assertEqual((self.main / ".agents" / "note").read_text(), "shared")
        self.assertEqual((self.main / "AGENTS.md").read_text(), "shared")

    def assert_refused(self, *named: str) -> None:
        result = self.run_script("worktree_remove.py", "feat", "--delete-branch")
        self.assertEqual(result.returncode, 5, result.stdout + result.stderr)
        for text in named:
            self.assertIn(text, result.stderr)
        self.assertTrue(self.target.is_dir())
        self.assertIn("feat", self.git(self.main, "branch", "--list", "feat"))

    def test_removes_clean_worktree_with_context_links(self) -> None:
        self.create()
        self.assertIn("?? .agents", self.git(self.target, "status", "--short"))
        self.assert_removed("--delete-branch")
        self.assertEqual(self.git(self.main, "branch", "--list", "feat"), "")

    def test_removes_clean_worktree_with_nested_submodules_and_links_inside(self) -> None:
        self.add_nested_submodules()
        (self.main / "lib" / "AGENTS.md").write_text("shared")
        self.create()
        self.assertTrue((self.target / "lib" / "AGENTS.md").is_symlink())
        self.assertTrue((self.target / "lib" / "deep" / "f").is_file())
        self.assert_removed()
        self.assertTrue((self.main / "lib" / "AGENTS.md").is_file())

    def test_refuses_modified_and_untracked_files(self) -> None:
        self.git(self.main, "config", "status.showUntrackedFiles", "no")
        self.create()
        (self.target / "code.txt").write_text("edited")
        (self.target / "new file.txt").write_text("new")
        self.assert_refused("code.txt", "new file.txt")
        self.assert_removed("--force")

    def test_refuses_context_that_is_not_a_link_to_main(self) -> None:
        self.create()
        (self.target / "AGENTS.md").unlink()
        (self.target / "AGENTS.md").symlink_to(self.base / "elsewhere")
        self.assert_refused("AGENTS.md")

    def test_refuses_dirty_nested_submodule_even_if_configured_ignored(self) -> None:
        self.add_nested_submodules()
        self.create()
        self.git(self.main, "config", "submodule.lib.ignore", "all")
        (self.target / "lib" / "deep" / "new").write_text("new")
        self.assert_refused("lib/deep/new")

    def test_refuses_unpushed_submodule_work(self) -> None:
        self.add_nested_submodules()
        self.create()
        lib = self.target / "lib"
        recorded = self.git(lib, "rev-parse", "HEAD").strip()
        self.git(lib, "switch", "-qc", "local")
        (lib / "f").write_text("unpushed")
        self.commit(lib, "unpushed work")
        self.git(lib, "switch", "-q", "--detach", recorded)
        self.git(lib, "submodule", "update", "-q")
        self.assert_refused("lib", "unpushed work")
        self.git(lib, "branch", "-D", "local")
        (lib / "f").write_text("stashed")
        self.git(lib, "stash")
        self.assert_refused("lib", "stash")

    def test_refuses_unpushed_work_in_submodule_missing_from_checkout(self) -> None:
        self.add_nested_submodules()
        self.create()
        lib = self.target / "lib"
        self.git(lib, "switch", "-qc", "local")
        (lib / "f").write_text("unpushed")
        self.commit(lib, "unpushed work")
        shutil.rmtree(lib)
        lib.mkdir()
        self.assert_refused("unpushed work")

    def test_deletes_branch_merged_on_origin_before_local_main_catches_up(self) -> None:
        self.create()
        (self.target / "code.txt").write_text("feature")
        self.git(self.target, "commit", "-qam", "feature")
        self.git(self.target, "push", "-q", "origin", "HEAD:main")
        self.assert_removed("--delete-branch")
        self.assertEqual(self.git(self.main, "branch", "--list", "feat"), "")

    def test_keeps_branch_with_unpushed_commits(self) -> None:
        self.create()
        (self.target / "code.txt").write_text("feature")
        self.git(self.target, "commit", "-qam", "feature")
        result = self.run_script("worktree_remove.py", "feat", "--delete-branch")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("feat", self.git(self.main, "branch", "--list", "feat"))


if __name__ == "__main__":
    unittest.main()
