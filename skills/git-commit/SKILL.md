---
name: git-commit
description: "Commit reviewed changes with a provenance trailer block: Generated-by lists each distinct author model (a commit can mix authors, and human-only changes name none), Approved-by the local human's git identity, and Reviewed-by the human approver first, then any agent reviewer model IDs. Commits only approved paths; never pushes. Use when a human asks to commit reviewed changes and wants authorship and review provenance recorded in the commit message."
allowed-tools: bash
---

# `git-commit` — provenance-stamped git commits

Owns the **mechanics** of producing a commit whose message records *who and what*
produced and approved the change:

- the **author model** (the agent that generated the code — may differ from the
  agent running this skill),
- the **human approver** (local git identity), and
- the **reviewers** (the human approver, plus any number of agent reviewers).

The script is `$SKILL_DIR/commit.py`. `$SKILL_DIR` is the directory containing this SKILL.md. Run scripts by that
absolute path, directly; they have shebangs, so never prefix `python`.

## Commit message format

```
<one-sentence description>

Generated-by: <author-model-1>, <author-model-2>
Approved-by: <name> <email>
Reviewed-by: <name> <email>, <reviewer-model-1>, <reviewer-model-2>
```

- **Description**: the commit subject. Keep it brief, ideally one sentence.
- **Generated-by**: one comma-separated line with each distinct model that
  *generated* part of the staged code, not necessarily the one running this
  skill. A commit may mix authors (e.g. the generator wrote the implementation
  and the adversary the tests). Omitted when the human wrote the whole change.
- **Approved-by**: the local human's git identity (`user.name` / `user.email`).
- **Reviewed-by**: one comma-separated line with the **human approver first**,
  then zero or more agent reviewer model IDs. Always present, so review is always
  recorded.

## Roles & model IDs

- **Author model(s)**: the model(s) that wrote the staged code. Pass one
  `--author-model` per distinct author (repeatable): your own model ID if you
  generated it, or the sub-agents' IDs if they did. Pass none if the human wrote
  all of it. Never guess: ask if you do not know who wrote a change.
- **Reviewer models**: any agent(s) that reviewed the change. Pass one
  `--reviewer-model` per agent reviewer. The human approver is added
  automatically as the first reviewer.

## Workflow

After the human has approved the change and it is staged, run from the
repository:

```bash
$SKILL_DIR/commit.py \
  --description "Add CAN bus timeout guard to the inverter driver" \
  --author-model "<model-that-wrote-the-code>" \
  --reviewer-model "<agent-reviewer-model>" \
  --confirm-reviewed
```

It commits the staged changes with exactly this message and prints the new
commit. On refusal, exit 1, nothing is committed: report it to the human.

## Constraints

- **Human-review gate, never bypassed.** The script refuses to commit without
  `--confirm-reviewed`. Set that flag **only after** a human has explicitly
  confirmed they reviewed the staged changes. When asked to commit, first ask
  the human whether they have reviewed the changes; if the human is unavailable,
  **stop and wait**; do not commit.
- **Never pushes.** Whether and where to push is the calling workflow's decision.
- **The script never stages.** If the human has staged a selection, commit exactly
  that. If nothing is staged, stage only the paths the human approved, by name;
  never `git add -A` or `git add .`. If the approved set is unclear, ask.

## Script

`README.md` covers arguments and exit codes; a normal commit does not need it.
