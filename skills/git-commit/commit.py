#!/usr/bin/env python3
"""git-commit skill: prepare a provenance-stamped commit and verify the result.

The agent runs the printed ``git commit`` command itself, so the host that
runs the agent can add its own ``Co-authored-by`` credit. Message::

    <description>

    Generated-by: <author-model-1>, <author-model-2>
    Approved-by: <name> <email>
    Reviewed-by: <name> <email>, <reviewer-model-1>
    Co-authored-by: ...            (added by the host, if it credits itself)

The human-review gate is never bypassed: nothing is prepared without
``--confirm-reviewed``. This script never stages and never pushes.
"""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_lib"))

from skillkit.cli import run_main  # noqa: E402
from skillkit.errors import SkillError  # noqa: E402
from skillkit.proc import run  # noqa: E402

_ERROR_PREFIX = "commit.py: error:"
MESSAGE_FILE = "AGENTS_COMMIT_MSG"
STATE_FILE = "AGENTS_COMMIT.json"
HOST_TRAILER = "co-authored-by:"


class CommitError(SkillError):
    """A refusal, rendered as ``commit.py: error: ...`` with exit 1."""

    def __init__(self, message: str) -> None:
        super().__init__(f"{_ERROR_PREFIX} {message}", code=1, raw=True)


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse the prepare command line."""
    parser = argparse.ArgumentParser(
        prog="commit.py",
        usage='commit.py --description "<one sentence>" --author-model <id> --confirm-reviewed [options]\n'
        "       commit.py verify",
        description=(
            "Prepares a commit of the changes the human has already staged and prints the\n"
            "git commit command to run. After running it, run `commit.py verify`.\n"
            "Never stages anything itself and never pushes."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        add_help=False,
    )
    parser.add_argument("--description", default="", help="Commit subject. Keep it brief, ideally one sentence.")
    parser.add_argument(
        "--confirm-reviewed",
        action="store_true",
        help="Asserts the human has reviewed the staged changes. Set this ONLY after "
        "explicit human confirmation.",
    )
    parser.add_argument(
        "--author-model",
        action="append",
        default=[],
        metavar="<id>",
        help="Model ID of an agent that generated part of the staged code. Required and "
        "repeatable; each distinct model joins the single Generated-by line.",
    )
    parser.add_argument(
        "--reviewer-model",
        action="append",
        default=[],
        metavar="<id>",
        help="Model ID of an agent reviewer. Repeatable; each joins the Reviewed-by line "
        "after the human approver.",
    )
    parser.add_argument(
        "--approved-by",
        default="",
        metavar='"<name> <email>"',
        help="Override the approver identity. Defaults to local git config user.name/user.email.",
    )
    parser.add_argument("-h", "--help", action="help", help="Show this help.")

    known, extra = parser.parse_known_args(argv)
    if extra:
        raise CommitError(f"unknown argument: {extra[0]} (use -h for usage)")
    return known


def git(*args: str) -> str:
    """Stdout of a git command that must succeed."""
    result = run(["git", *args])
    if not result.ok:
        raise CommitError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def state_paths() -> tuple[Path, Path]:
    """The prepared message and its state, inside the git directory."""
    git_dir = Path(git("rev-parse", "--absolute-git-dir"))
    return git_dir / MESSAGE_FILE, git_dir / STATE_FILE


def resolve_approver(override: str) -> str:
    """The approver identity as ``Name <email>``.

    Raises:
        CommitError: If neither an override nor a complete git identity exists.
    """
    if override:
        return override
    name = run(["git", "config", "user.name"]).stdout.strip()
    email = run(["git", "config", "user.email"]).stdout.strip()
    if not name or not email:
        raise CommitError(
            "could not resolve approver from git config "
            "(set user.name/user.email or pass --approved-by)"
        )
    return f"{name} <{email}>"


def build_message(description: str, authors: list[str], approver: str, reviewers: list[str]) -> str:
    """Assemble the commit message and its trailer block.

    Raises:
        CommitError: If no non-empty author model was supplied.
    """
    # A commit may mix authors (the generator wrote the code, the adversary the
    # tests); dict.fromkeys dedupes while keeping first-seen order.
    distinct_authors = list(dict.fromkeys(model for model in authors if model))
    if not distinct_authors:
        raise CommitError("no non-empty --author-model provided")
    reviewed = ", ".join([approver, *dict.fromkeys(model for model in reviewers if model)])
    return (
        f"{description}\n\n"
        f"Generated-by: {', '.join(distinct_authors)}\n"
        f"Approved-by: {approver}\n"
        f"Reviewed-by: {reviewed}\n"
    )


def prepare(argv: list[str]) -> int:
    """Check the gates, write the message and print the command to run.

    Raises:
        CommitError: Not inside a work tree, the review gate not asserted, no
            description or author model, or nothing staged.
    """
    args = parse_args(argv)
    if not run(["git", "rev-parse", "--is-inside-work-tree"]).ok:
        raise CommitError("not inside a git work tree")
    # The human-review gate is asserted by the caller and is never inferred.
    if not args.confirm_reviewed:
        raise CommitError(
            "human-review gate: pass --confirm-reviewed only after a human has "
            "reviewed the staged changes"
        )
    if not args.description:
        raise CommitError("--description is required")
    if not args.author_model:
        raise CommitError(
            "at least one --author-model is required; "
            "these are the model(s) that generated the staged code"
        )
    approver = resolve_approver(args.approved_by)
    if run(["git", "diff", "--cached", "--quiet"]).ok:
        raise CommitError(
            "nothing staged to commit; stage the changes you want committed first "
            "(e.g. git add <paths>); this skill never stages for you"
        )

    message = build_message(args.description, args.author_model, approver, args.reviewer_model)
    message_path, state_path = state_paths()
    message_path.write_text(message, encoding="utf-8")
    state = {
        "parent": run(["git", "rev-parse", "--verify", "-q", "HEAD"]).stdout.strip(),
        "tree": git("write-tree"),
        "message": message,
    }
    state_path.write_text(json.dumps(state), encoding="utf-8")

    print(f"Prepared {message_path}")
    print("Run this command in this repository. If your instructions give a Co-authored-by")
    print("trailer, add it with --trailer; change nothing else:")
    print()
    print(f"    git commit -F {shlex.quote(str(message_path))}")
    print()
    print(f"Then run: {Path(__file__).resolve()} verify")
    return 0


def verify() -> int:
    """Check that HEAD is the prepared commit plus host credit only.

    Raises:
        CommitError: Nothing prepared, or HEAD differs from the prepared
            parent, tree or message.
    """
    message_path, state_path = state_paths()
    if not state_path.is_file():
        raise CommitError("no prepared commit; run commit.py --description ... first")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    parent = run(["git", "rev-parse", "--verify", "-q", "HEAD^"]).stdout.strip()
    if parent != state["parent"]:
        raise CommitError("HEAD is not a single new commit on the prepared parent")
    if git("rev-parse", "HEAD^{tree}") != state["tree"]:
        raise CommitError("HEAD does not contain the prepared staged tree")

    lines = git("log", "-1", "--format=%B").splitlines()
    credits = [line for line in lines if line.lower().startswith(HOST_TRAILER)]
    rest = "\n".join(line for line in lines if not line.lower().startswith(HOST_TRAILER)).rstrip()
    if rest != state["message"].rstrip():
        raise CommitError(
            "HEAD's message differs from the prepared message; only Co-authored-by "
            "trailers may be added. The commit is local; do not push it"
        )

    message_path.unlink(missing_ok=True)
    state_path.unlink()
    for credit in credits:
        print(f"Host credit: {credit.split(':', 1)[1].strip()}")
    if not credits:
        print("warning: no Co-authored-by trailer; the host did not credit itself "
              "(its attribution setting may be off)", file=sys.stderr)
    short = git("rev-parse", "--short", "HEAD")
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    print(f"Verified {short} on {branch}. Not pushed; pushing is the calling workflow's decision.")
    return 0


def main(argv: list[str]) -> int:
    """Entry point: ``verify`` or prepare."""
    if argv[:1] == ["verify"]:
        if len(argv) > 1:
            raise CommitError(f"unknown argument: {argv[1]}")
        return verify()
    return prepare(argv)


if __name__ == "__main__":
    run_main(main)
