#!/usr/bin/env python3
"""Remove a non-main Git worktree and optionally its local branch.

The command refuses the canonical worktree before requesting any destructive
Git operation.  It never touches shared agent-context targets: Git removes only
the symlinks that live in the removed worktree.

Git itself refuses worktrees that hold untracked context links or submodules,
even when no work would be lost.  This command therefore checks for work first
and overrides Git's refusal only when it finds none.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_lib"))

from skillkit.cli import info, run_main
from skillkit.errors import SkillError, UsageError
from skillkit.gitio import git, toplevel


def usage() -> None:
    """Print the public command usage.

    Returns:
        None.
    """
    print("""Usage: worktree_remove.py <branch> [--force] [--delete-branch]

  branch           Branch whose worktree should be removed.
  --force          Remove the worktree even if work in it would be lost.
  --delete-branch  Also delete the local branch afterwards.
                   Combine with --force to force-delete an unmerged branch.

Refuses to remove the main worktree. Without --force, also refuses when the
worktree or one of its submodules has uncommitted changes, or a submodule has a
stash or commits that are on no remote. Links to the main worktree's agent
context do not count as changes.""")


def git_or_raise(root: Path, *args: str) -> str:
    """Run Git, relaying its output and preserving a failing exit status.

    Args:
        root: Repository root passed to Git.
        *args: Git arguments after ``git -C <root>``.

    Returns:
        Captured standard output.

    Raises:
        SkillError: If Git exits unsuccessfully.
    """
    result = git(root, *args)
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    if not result.ok:
        raise SkillError(f"git {' '.join(args)} failed", code=result.returncode or 1)
    return result.stdout


def worktree_records(root: Path) -> tuple[Path | None, list[tuple[Path, str]]]:
    """Parse the canonical and branch-associated Git worktree paths.

    Args:
        root: Repository root.

    Returns:
        The first worktree path reported by Git, if present, and
        ``(path, branch)`` pairs. Detached worktrees are omitted from the
        branch pairs as Git's shell implementation did.

    Raises:
        SkillError: If Git cannot produce porcelain output.
    """
    result = git(root, "worktree", "list", "--porcelain")
    if not result.ok:
        raise SkillError("git worktree list failed", code=result.returncode or 1)
    main: Path | None = None
    records: list[tuple[Path, str]] = []
    current: Path | None = None
    prefix = "branch refs/heads/"
    for line in result.stdout.splitlines():
        if line.startswith("worktree "):
            current = Path(line[len("worktree ") :])
            if main is None:
                main = current
        elif current is not None and line.startswith(prefix):
            records.append((current, line[len(prefix) :]))
    return main, records


def query(repo: Path, *args: str) -> str:
    """Run a read-only Git query that must succeed before anything is removed.

    Args:
        repo: Directory Git runs in.
        *args: Git arguments after ``git -C <repo>``.

    Returns:
        Captured standard output.

    Raises:
        SkillError: If Git exits unsuccessfully.
    """
    result = git(repo, *args)
    if not result.ok:
        raise SkillError(f"cannot check {repo} for unsaved work: {result.stderr}", code=result.returncode or 1)
    return result.stdout


def is_context_link(path: Path, canonical: Path) -> bool:
    """Report whether a path only links to the main worktree's agent context.

    Args:
        path: Untracked path in the worktree being removed.
        canonical: The same relative path in the main worktree.

    Returns:
        True if removing ``path`` loses nothing.
    """
    return (
        path.name in {".agents", "AGENTS.md"}
        and path.is_symlink()
        and os.path.realpath(path) == os.path.realpath(canonical)
    )


def checked_out_submodules(repo: Path) -> list[Path]:
    """Find populated submodules recursively from the index.

    Reads the index rather than using ``git submodule foreach``, which fails on
    a gitlink that ``.gitmodules`` does not describe.

    Args:
        repo: Worktree or submodule to search.

    Returns:
        Absolute submodule paths.
    """
    found: list[Path] = []
    for entry in query(repo, "ls-files", "--stage", "-z").split("\0"):
        if entry.startswith("160000 "):
            path = repo / entry.split("\t", 1)[1]
            if os.path.lexists(path / ".git"):
                found += [path, *checked_out_submodules(path)]
    return found


def uncommitted_work(target: Path, repo: Path, main_worktree: Path) -> list[str]:
    """List changes in one checkout, ignoring links to shared context.

    Args:
        target: Worktree being removed.
        repo: ``target`` or one of its submodules.
        main_worktree: Canonical worktree that owns the shared context.

    Returns:
        ``git status`` codes with paths relative to ``target``.
    """
    work: list[str] = []
    status = query(repo, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all",
                   "--ignore-submodules=dirty")
    for entry in filter(None, status.split("\0")):
        path = repo / entry[3:]
        relative = path.relative_to(target)
        if entry.startswith("??") and is_context_link(path, main_worktree / relative):
            continue
        work.append(f"{entry[:2]} {relative}")
    return work


def submodule_git_dirs(target: Path, submodules: list[Path]) -> dict[Path, str]:
    """Find every submodule repository that is deleted with a worktree.

    A submodule missing from the current checkout still keeps its repository,
    and any unpushed commits, in the worktree's Git directory.

    Args:
        target: Worktree being removed.
        submodules: Its checked-out submodules.

    Returns:
        Git directories mapped to a readable submodule name.
    """
    modules = Path(query(target, "rev-parse", "--absolute-git-dir")) / "modules"
    found = {
        head.parent.resolve(): str(head.parent.relative_to(modules))
        for head in modules.rglob("HEAD")
        if (head.parent / "objects").is_dir()
    }
    for path in submodules:
        found[Path(query(path, "rev-parse", "--absolute-git-dir")).resolve()] = str(path.relative_to(target))
    return found


def unpushed_work(git_dir: Path, name: str) -> list[str]:
    """List commits and stashes that exist only in one submodule repository.

    Args:
        git_dir: Git directory of the submodule.
        name: Submodule name used in the report.

    Returns:
        One line per commit on no remote, plus one if there is a stash.
    """
    # The configured work tree may be gone, and Git would fail to enter it.
    repository = (f"--git-dir={git_dir}", f"--work-tree={git_dir}")
    revisions = ["--branches"]
    if git(git_dir, *repository, "rev-parse", "--verify", "--quiet", "HEAD").ok:
        revisions.append("HEAD")
    log = query(git_dir, *repository, "log", "--format=%h %s", *revisions, "--not", "--remotes")
    work = [f"{name}: unpushed commit {line}" for line in log.splitlines()]
    if git(git_dir, *repository, "rev-parse", "--verify", "--quiet", "refs/stash").ok:
        work.append(f"{name}: stash")
    return work


def work_at_risk(target: Path, main_worktree: Path) -> list[str]:
    """List everything that removing a worktree would destroy.

    Commits and stashes of the repository itself are shared by all worktrees and
    survive; those of its submodules do not.

    Args:
        target: Worktree being removed.
        main_worktree: Canonical worktree that owns the shared context.

    Returns:
        Readable descriptions, empty when removal is safe.
    """
    submodules = checked_out_submodules(target)
    work = [line for repo in (target, *submodules) for line in uncommitted_work(target, repo, main_worktree)]
    for git_dir, name in submodule_git_dirs(target, submodules).items():
        work += unpushed_work(git_dir, name)
    return work


def main(argv: list[str]) -> int:
    """Remove the worktree associated with one branch.

    Args:
        argv: Command-line arguments excluding the program name.

    Returns:
        Process exit status.

    Raises:
        SkillError: If a requested Git operation fails.
        UsageError: If arguments are invalid.
    """
    if not argv or argv[0] in {"-h", "--help"}:
        usage()
        return 2 if not argv else 0

    branch = argv[0]
    force = False
    delete_branch = False
    for arg in argv[1:]:
        if arg == "--force":
            force = True
        elif arg == "--delete-branch":
            delete_branch = True
        else:
            print(f"ERROR: unknown argument: {arg}", file=sys.stderr)
            usage()
            return 2

    root = toplevel(Path.cwd())
    main_worktree, records = worktree_records(root)
    if main_worktree is None:
        raise SkillError("main worktree not found", code=3)
    target = next((path for path, name in records if name == branch), None)
    if target is None:
        raise SkillError(f"no worktree found for branch '{branch}'", code=3)
    if target == main_worktree:
        raise SkillError(f"refusing to remove the main worktree ({target})", code=4)

    checked = not force and target.is_dir()
    if checked:
        work = work_at_risk(target, main_worktree)
        if work:
            shown = work[:20] + ([f"and {len(work) - 20} more"] if len(work) > 20 else [])
            raise SkillError(
                f"{target} has work that would be lost:\n  " + "\n  ".join(shown)
                + "\nCommit it (and push it, in a submodule), or pass --force to discard it.",
                code=5,
            )

    info(f"Removing worktree {target}")
    remove_args = ["worktree", "remove"]
    if force or checked:
        remove_args.append("--force")
    remove_args.append(str(target))
    git_or_raise(root, *remove_args)
    git_or_raise(root, "worktree", "prune")

    if delete_branch:
        if force:
            info(f"Force-deleting branch {branch}")
            git_or_raise(root, "branch", "-D", branch)
        else:
            info(f"Deleting branch {branch}")
            # `-d` compares a branch without an upstream to HEAD, which refuses
            # one merged on the remote until the local base catches up.
            on_remote = not query(root, "rev-list", "--max-count=1", f"refs/heads/{branch}", "--not", "--remotes")
            git_or_raise(root, "branch", "-D" if on_remote else "-d", branch)

    print("Done.")
    return 0


if __name__ == "__main__":
    run_main(main)
