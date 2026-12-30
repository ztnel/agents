# `github-issue/lib`

Python helpers backing the `github-issue` skill.

## Public API

### `issue_draft.py`

Renders and parses the reviewed draft markdown format:

- H1 title
- adaptive free-form body
- final provenance table with `Identified by`, `Authored by`, and `Approved by`

`Identified by` accepts either a valid human email or a concrete model ID.
`Authored by` is concrete model IDs only. `Approved by` is a valid human email
only. Blank values, placeholders, malformed email attempts, and malformed
human-looking pseudo-model IDs are rejected. `strip_provenance()` remains
available for callers that want title+body only.

### `issue_workspace.py`

Creates and reuses dedicated git workspaces under
`XDG_STATE_HOME/agents/github-issue/<draft-id>`, creates exactly one baseline
commit so `HEAD` exists for review, stores `draft.md` and `metadata.json` as
working-tree changes, and keeps the target checkout untouched.

### `issue_review.py`

`prepare <draft.md> <metadata.json> <duplicates.json>` rejects open duplicates,
validates metadata and the draft, and prints the `issue_write` payload with the
final provenance table in its body. It does not check approval: the human gives
that in the conversation (see `SKILL.md`).
