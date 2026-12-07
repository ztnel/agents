# `git-commit` scripts

## `commit.py`

Prepares a commit of the changes the human has **already staged**, then
verifies the commit the agent made. Never stages, never commits by itself, never
pushes.

### Usage

```
commit.py --description "<one sentence>" --author-model <id> --confirm-reviewed [options]
commit.py verify
```

### Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `--description "<text>"` | yes | Commit subject. Keep it brief, ideally one sentence. |
| `--confirm-reviewed` | yes | Asserts a human has reviewed the staged changes. Set **only** after explicit human confirmation. |
| `--author-model <id>` | yes | Model ID of an agent that *generated* part of the staged code. **Repeatable**; each distinct model joins the single `Generated-by` line. |
| `--reviewer-model <id>` | no | Model ID of an agent reviewer. **Repeatable**; each joins `Reviewed-by` after the human approver. |
| `--approved-by "<name> <email>"` | no | Override the approver identity. Defaults to local `git config user.name` / `user.email`. |
| `-h`, `--help` | no | Print usage. |

### Prepare

1. Verifies the current directory is inside a git work tree.
2. Refuses unless `--confirm-reviewed` is present (human-review gate).
3. Requires a non-empty `--description` and at least one `--author-model`.
4. Resolves the approver from `--approved-by`, else from git config.
5. Refuses if nothing is staged.
6. Writes the message to `AGENTS_COMMIT_MSG` and the parent, staged tree and
   message to `AGENTS_COMMIT.json`, both in the git directory, then prints the
   `git commit -F` command to run.

### Verify

Refuses unless HEAD's parent and tree match the prepared state and HEAD's
message equals the prepared message after removing `Co-authored-by` lines.
Prints each host credit, warns when there is none, and removes the prepared
files on success.

### Output trailer block

```
<description>

Generated-by: <author-model-1>, <author-model-2>
Approved-by: <name> <email>
Reviewed-by: <name> <email>, <reviewer-model-1>, <reviewer-model-2>
Co-authored-by: <host credit, if the host adds one>
```

### Exit behaviour

Exits 1 with a `commit.py: error:` message on any refusal: not a git work
tree, missing `--confirm-reviewed`, description or author model, unresolved
approver, nothing staged, nothing prepared, or a HEAD that differs from the
prepared commit. Tests: `tests/test_commit.py`.
