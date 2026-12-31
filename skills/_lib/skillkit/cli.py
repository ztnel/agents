"""Output conventions and entry-point plumbing shared by every skill script.

The skills speak a small, stable protocol to their callers — the agent reading
their output, and the shell test suites asserting on it:

* ``==> message``    progress, on stdout.
* ``ERROR: message`` fatal, on stderr, paired with a non-zero exit.

Preserving these byte-for-byte is what lets the port swap the implementation
language without touching a single call site in ``SKILL.md`` or the tests.
"""

from __future__ import annotations

import sys
from typing import Callable, NoReturn, Sequence

from .errors import SkillError


def info(message: str) -> None:
    """Print a progress line as ``==> message`` on stdout."""
    print(f"==> {message}", flush=True)


def error(message: str) -> None:
    """Print ``ERROR: message`` on stderr without exiting."""
    print(f"ERROR: {message}", file=sys.stderr, flush=True)


def run_main(entry: Callable[[Sequence[str]], int | None], argv: Sequence[str] | None = None) -> NoReturn:
    """Invoke *entry* as a script's ``main``, mapping errors onto exit codes.

    Converts :class:`SkillError` into its diagnosed message plus carried exit
    code, turns ``Ctrl-C`` into the conventional 130, and lets a broken pipe
    (``script.py | head``) exit quietly instead of dumping a traceback.

    Args:
        entry: Callable taking argv-without-program-name, returning an exit code.
        argv: Override for ``sys.argv[1:]``, for testing.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        raise SystemExit(entry(args) or 0)
    except SkillError as exc:
        if getattr(exc, "raw", False):
            print(str(exc), file=sys.stderr, flush=True)
        else:
            error(str(exc))
        if exc.hint:
            print(f"       {exc.hint}", file=sys.stderr, flush=True)
        raise SystemExit(exc.code) from None
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except BrokenPipeError:
        raise SystemExit(0) from None
