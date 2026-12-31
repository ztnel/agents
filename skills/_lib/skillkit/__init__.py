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

Entry points put ``_lib`` on ``sys.path`` and import the module they need, e.g.
``from skillkit.gitio import git``. This package re-exports nothing.
"""
