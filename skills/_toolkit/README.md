# `_toolkit` — workflow scripts for the developer agent

Not a skill. Like `_lib`, the leading underscore marks a directory the skill
loader ignores: there is no `SKILL.md`, so nothing here is ever presented to a
model as an activatable capability. These are plain entry points that an agent
runs by absolute path.

## Provenance

Most of this directory is the salvage of the former `dev` skill. That skill's
prose was removed because it had rotted past the point of being runnable — ten
of the eleven script paths its `SKILL.md` told an agent to execute did not
exist, pointing either at a `dev-lite/` directory that had been renamed or at
five `dev/lib/*.py` files belonging to a deleted predecessor. Its *scripts*,
however, were sound and unit-tested, so they were kept and the workflow prose
they belonged to now lives in the `developer` agent.

The layout is deliberately a sibling of `_lib`: every entry point bootstraps
the shared package with `parents[2] / "_lib"`, and `profile_resolve` resolves
its bundled TOML with `parents[1] / "templates"`. Both hold here with no edits.
Moving these scripts anywhere shallower would mean rewriting those paths in
every file for no benefit.

## Public contract

Each script is a standalone CLI. All of them emit `KEY=VALUE` lines on stdout
for the caller to consume, and use distinct non-zero exits so a caller can tell
*why* something failed rather than only *that* it did. Run any of them with
`--help` for the full argument list.

### `profile_resolve.py [--repo D] [--profile P]`

Resolves the TOML platform profile that keeps everything job-specific out of
the workflow: branch naming, ticket ids and URLs, ticket fetch, PR templates,
and PR open command. Search order is `<repo>/.dev.toml`,
then `~/.config/dev/profile.toml`, then `templates/profiles/default.toml`.

Also the importable helper the other scripts use — they call `load_profile()`
rather than re-reading the TOML.

`HAS_TICKET_FETCH=0` means no tracker command is configured, so the ticket text
has to come from the human. `HAS_PR_OPEN=0` means the human opens the PR.

### `branch_parse.py <branch> [--repo D]`

Validates a branch name against the profile's `[branch].pattern` and parses it
once, up front, so everything downstream keys off the same values. Emits
`BRANCH`, `PREFIX`, `TICKET_ID`, `TICKET_URL`, `SLUG`, `SCOPE`,
`WORKTREE_SUFFIX`.

A rejection quotes the profile's own `[branch].describe`, so the human sees
their convention rather than a regex. A rejected branch is a profile mismatch,
not a bug — check which profile resolved before changing anything, and never
loosen a pattern to make one branch fit.

Exits: `2` usage, `3` no profile, `4` branch does not match.

### `pr_render.py --worktree D --ticket-url U [--title T] [--description F]`

Renders `PR.md` in the worktree from the profile's PR template, falling back to
the bundled vendor-neutral `templates/pr-fallback.md` so a repo with no
template still gets a usable body. Places the ticket link by convention rather
than by title, so it works for any tracker.

Adds `PR.md` to the worktree's `.git/info/exclude` so it never shows up in a
review diff. That file lives in the **common** git dir, not the per-worktree
one; the script resolves it correctly, so do not hand-edit it.

Exits: `2` usage, `3` worktree missing, `4` `PR.md` exists (use `--force`),
`5` no template and the fallback is missing.

### `teardown.py --worktree D --branch B [--merged] [--prune-remote]`

Retires a merged feature's worktree and local branch; `--prune-remote` also
deletes the remote branch.

`--merged` is a caller-asserted gate: without it nothing is removed and the
script only reports what teardown *would* do. The removal is a force-remove
that discards any work still in the worktree, so it must never be reachable by
accident — pass it only after the human confirms the merge.

Exits: `2` usage, `3` worktree missing or helper not installed, `4` branch
undeterminable or worktree unsafe to remove.

## Related tooling

These live in real skills and are called from there, not duplicated here:
`git-worktree/` for worktree lifecycle, and `git-commit/commit.py` for
provenance-stamped commits.

## Testing

```bash
cd skills/_toolkit
for t in tests/test_*.py; do python3 "$t"; done
```

Tests use temp dirs, temp git repos and `PATH` overrides
— no network, no daemon, and nothing written outside `/tmp`.
