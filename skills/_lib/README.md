# `_lib/skillkit` — shared primitives for the agent skills

The skills are **glue**: they drive `git`, `gh` and other CLI tools and
shuttle JSON between them. `skillkit` holds the primitives they all need, so a
portability fix lands **once** instead of seventeen times.

## Why this exists

Every portability bug these skills have hit was an *environment* bug, not a
logic bug — GNU vs BSD coreutils flags, and bash 3.2 on macOS lacking `declare
-A` and `mapfile`. Python has neither class of problem. The rules that keep it
that way:

| Never shell out for | Use instead |
| --- | --- |
| `sha1sum` / `shasum` | `paths.short_hash()` (`hashlib`) |
| `stat -c` / `stat -f` | `paths.file_size()` (`os.stat`) |
| `date -d` / `date -v` | `datetime` |
| `grep` / `sed` / `awk` | `re` |
| `setsid` / `nohup … &` | `proc.detach()` (`start_new_session=True`) |
| `mktemp` flag variants | `tempfile` |

Argument vectors are **lists, never shell strings**, so quoting and word
splitting cannot go wrong.

### Scope: Linux, macOS, WSL

Process handling (`proc.detach`, process groups) is POSIX-bound, so **native
Windows is out of scope**; WSL is the supported path there.

## Importing

Entry points live at `skills/<skill>/lib/<name>.py`, so `_lib` is
always two levels up. Start each one with:

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_lib"))
```

Set `SKILLS_ROOT` to override the location when a skill is vendored elsewhere.

## Modules

| Module | Responsibility |
| --- | --- |
| `proc` | `run()`, `detach()`, `require()`, PID liveness, ancestry and descendants |
| `cli` | `==>` / `WARN:` / `ERROR:` output, `KEY=VALUE` metadata, `run_main()` |
| `paths` | XDG dirs, local scratch paths, `short_hash()`, atomic writes, tolerant JSON reads |
| `gitio` | Typed `git` wrapper, incl. `default_remote_branch()` |
| `errors` | `SkillError` and friends, each carrying its process exit code |

`skillkit` is stdlib-only.

## Design contracts worth knowing

**Exit codes are part of the API.** The shell scripts signalled failure with
distinct codes (`3` missing dependency, `4` bad target) and the test suites assert on them. `SkillError` carries a `code`, and
`cli.run_main()` maps it to the process exit status, so those contracts survive
the port.

**Output format is part of the API.** `==> `, `WARN: `, `ERROR: ` and
`KEY=VALUE` blocks are consumed by callers and tests. `cli.emit()` additionally
`shlex.quote`s values, so `eval "$(script.py …)"` survives paths with spaces —
a case the hand-rolled shell emitters got wrong.
