"""git helpers.

``git`` is the single most-invoked external command across the skills (280
call sites). It is genuinely cross-platform and its porcelain is stable, so
this is a thin typed wrapper rather than a reimplementation — the value is in
not re-deriving ``rev-parse``/``for-each-ref`` invocations in every script, and
in :func:`default_remote_branch`, which is the de-hardcoding of ``develop``.
"""

from __future__ import annotations

from pathlib import Path

from .errors import SkillError
from .proc import CommandResult, run


def git(repo: str | Path, *args: str, check: bool = False) -> CommandResult:
    """Run ``git -C <repo> <args...>``."""
    return run(["git", "-C", str(repo), *args], check=check)


def toplevel(path: str | Path) -> Path:
    """Root of the work tree containing *path*.

    Raises:
        SkillError: If *path* is not in a repository.
    """
    result = git(path, "rev-parse", "--show-toplevel")
    if not result.ok:
        raise SkillError(f"not a git repository: {path}")
    return Path(result.stdout.strip())


def branch_exists(repo: str | Path, branch: str) -> bool:
    """Whether a local branch named *branch* exists."""
    return git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}").ok


def remote_branch_exists(repo: str | Path, branch: str, remote: str = "origin") -> bool:
    """Whether *remote* has a branch named *branch*."""
    return git(repo, "show-ref", "--verify", "--quiet", f"refs/remotes/{remote}/{branch}").ok
