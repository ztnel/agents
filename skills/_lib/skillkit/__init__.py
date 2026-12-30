"""skillkit — shared primitives for agent skills.

The skills are glue: they drive unix CLI tools and shuttle JSON between them.
This package holds the primitives that every skill needs so a portability fix
lands once not multiple times.

Target platforms: Linux, macOS and WSL. The rules that keep that true:

* Never shell out for something the standard library does. ``hashlib`` instead
  of ``sha1sum``/``shasum``, ``os.stat`` instead of ``stat -c``/``stat -f``,
  ``re`` instead of ``grep``/``sed``/``awk``, ``datetime`` instead of ``date``.
  Those tools differ between GNU and BSD userland and are the single largest
  source of macOS breakage.
* Never rely on a shell to split, quote or glob. Argument vectors are lists.
* Process handling is POSIX-bound, so native Windows is out of scope; WSL is the
  supported path there.
* Everything is stdlib-only.

Import from an entry point with :func:`skillkit.bootstrap.ensure_path`, or rely
on the ``_lib`` directory already being on ``sys.path``.

What this module re-exports, and why that line is where it is: the three
*universal* modules — :mod:`~skillkit.errors`, :mod:`~skillkit.cli` and
:mod:`~skillkit.proc` — are re-exported whole, because every entry point needs
them and they cost nothing beyond interpreter startup. The remaining modules are
imported by path (``from skillkit.gitio import ...``): :mod:`~skillkit.gitio`
is only meaningful to a script that uses ``git``, and :mod:`~skillkit.paths`
carries a measurable import cost (``hashlib`` + ``json``, ~7 ms).
Partially re-exporting a module is the one thing to avoid — it makes
``from skillkit import SkillError`` work and ``from skillkit import UsageError``
fail for no discoverable reason.
"""

from .cli import (
    METADATA_RE,
    Metadata,
    detail,
    die,
    emit,
    emit_all,
    error,
    info,
    parse_metadata,
    read_metadata,
    run_main,
    warn,
)
from .errors import MissingDependency, SkillError, UsageError
from .proc import (
    BinaryCommandResult,
    CommandResult,
    command_of,
    detach,
    is_wsl,
    iter_missing,
    pid_alive,
    require,
    run,
    run_bytes,
    terminate,
    which,
)

__all__ = [
    "METADATA_RE",
    "BinaryCommandResult",
    "CommandResult",
    "Metadata",
    "MissingDependency",
    "SkillError",
    "UsageError",
    "command_of",
    "detach",
    "detail",
    "die",
    "emit",
    "emit_all",
    "error",
    "info",
    "is_wsl",
    "iter_missing",
    "parse_metadata",
    "pid_alive",
    "read_metadata",
    "require",
    "run",
    "run_bytes",
    "run_main",
    "terminate",
    "warn",
    "which",
]

__version__ = "1.0.0"
