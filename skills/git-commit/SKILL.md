---
name: git-commit
description: "Commit reviewed, already-staged changes with a provenance trailer block: Generated-by lists each distinct author model (a commit can mix authors, e.g. a generator wrote the implementation and the adversary the tests), Approved-by the local human's git identity, and Reviewed-by the human approver first, then any agent reviewer model IDs. Prepares the message and prints the git commit command for the agent to run, so the host can add its own Co-authored-by credit, then verifies the result. Never stages anything; never pushes. Use when a human asks to commit reviewed changes and wants authorship and review provenance recorded in the commit message."
allowed-tools: bash
---

# `git-commit` — provenance-stamped git commits

Owns the **mechanics** of producing a commit whose message records *who and what*
produced and approved the change:

- the **author model** (the agent that generated the code — may differ from the
  agent running this skill),
- the **human approver** (local git identity), and
- the **reviewers** (the human approver, plus any number of agent reviewers).

The agent runs the `git commit` itself, so the host running the agent can add its
own `Co-authored-by` credit; the script never commits.

The script is `$SKILL_DIR/commit.py`. `$SKILL_DIR` is the directory containing this SKILL.md. Run scripts by that
absolute path, directly; they have shebangs, so never prefix `python`.

## Commit message format

```
<one-sentence description>

Generated-by: <author-model-1>, <author-model-2>
Approved-by: <name> <email>
Reviewed-by: <name> <email>, <reviewer-model-1>, <reviewer-model-2>
Co-authored-by: <host credit, added by the host if it credits itself>
```

- **Description**: the commit subject. Keep it brief, ideally one sentence.
- **Generated-by**: one comma-separated line with each distinct model that
  *generated* part of the staged code, not necessarily the one running this
  skill. A commit may mix authors (e.g. the generator wrote the implementation
  and the adversary the tests).
- **Approved-by**: the local human's git identity (`user.name` / `user.email`).
- **Reviewed-by**: one comma-separated line with the **human approver first**,
  then zero or more agent reviewer model IDs. Always present, so review is always
  recorded.
- **Co-authored-by**: the host's own credit. The script never writes it; `verify`
  accepts only these lines beyond the prepared message.

## Roles & model IDs

- **Author model(s)**: the model(s) that wrote the staged code. Pass one
  `--author-model` per distinct author (**required, repeatable**): your own model
  ID if you generated it, or the sub-agents' IDs if they did. The developer
  resolves these from its per-file provenance ledger for the staged set.
- **Reviewer models**: any agent(s) that reviewed the change. Pass one
  `--reviewer-model` per agent reviewer. The human approver is added
  automatically as the first reviewer.

## Workflow

1. **Prepare.** After the human has staged exactly what they want committed and
   approved it:
   ```bash
   $SKILL_DIR/commit.py \
     --description "Add CAN bus timeout guard to the inverter driver" \
     --author-model "<model-that-wrote-the-code>" \
     --reviewer-model "<agent-reviewer-model>" \
     --confirm-reviewed
   ```
   It writes the message into the git directory and prints a command such as
   `git commit -F <repo>/.git/AGENTS_COMMIT_MSG`.
2. **Commit.** Run that command yourself, as a plain `git commit` in the
   repository (not `git -C`). If your instructions give a `Co-authored-by`
   trailer, add it with `--trailer`; change nothing else.
3. **Verify.** Run `$SKILL_DIR/commit.py verify`. It refuses, exit 1, unless
   HEAD is one new commit on the prepared parent with the prepared tree and
   message plus `Co-authored-by` lines only. It warns, without failing, when no
   host credit was added. On refusal the commit is local: stop, do not push, and
   report to the human.

## Constraints

- **Human-review gate, never bypassed.** The script refuses to prepare without
  `--confirm-reviewed`. Set that flag **only after** a human has explicitly
  confirmed they reviewed the staged changes. When asked to commit, first ask
  the human whether they have reviewed the changes; if the human is unavailable,
  **stop and wait**; do not commit.
- **Never pushes.** Whether and where to push is the calling workflow's decision.
- **Never stages anything.** The human stages exactly what they want committed
  (`git add`). If nothing is staged, nothing is prepared.

## Script

`README.md` covers arguments and exit codes; a normal commit does not need it.
