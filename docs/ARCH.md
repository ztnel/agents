# Architecture

See the maintained [infrastructure megadrawing](INFRASTRUCTURE.md) for the current system block view and policy boundaries.

## Package layout

One package serves every supported client. It follows
[Agent Plugins 1.1.0](https://agent-plugins.org/specification), with the
Grok-specific configuration below.
The manifest's `version` tracks plugin releases.

| Path | Responsibility |
| --- | --- |
| `plugin.json` | Plugin manifest |
| `mcp.json` | GitHub MCP endpoint |
| `.mcp.json` | Grok GitHub MCP endpoint and credential helper |
| `.github/plugin/marketplace.json` | Copilot marketplace `ztnel`: one entry, pinned to the release tag |
| `skills/<name>/SKILL.md` | Discoverable skill contract and activation description |
| `skills/_lib/skillkit/` | Shared Python primitives for processes, paths and Git |
| `tests/` | Regression harness and per-client discovery smoke tests (`tests/smoke/<client>.py`) |

### Spec deviations

| Deviation | Spec rule | Why |
| --- | --- | --- |
| Additional `.mcp.json` with `headersHelper` | MCP configuration is `mcp.json`; the server schema does not define `headersHelper` | Grok Build 2.0.31 ignores `mcp.json` and needs a GitHub bearer token. Copilot CLI 1.0.129 ignores `.mcp.json` in spec mode. Regression checks that both configurations match apart from the helper. |

## Design criteria

**Copilot and Grok Build are the supported clients.** Every skill must work in
both; a failure in either blocks a release. Discovery smoke does not validate
workflow behavior.

**Both clients install a release tag, never `main`.** Copilot reads the pinned
tag from the marketplace catalog; Grok users install the tag directly. The cost
is one more version to raise per release; `tests/run_ci.py` fails if the catalog
and `plugin.json` disagree.

**GitHub credentials stay outside the package.** Copilot signs in itself; Grok
obtains a token from `gh` through `.mcp.json`
([details](../README.md#github-access-in-grok)).

Follow the specification wherever both clients load it. Verify any deviation in
both, then record it under [spec deviations](#spec-deviations).

**Shared content is host-neutral.** Skills describe capabilities
(ask the human a structured question, run a sub-agent on a named model), never
a client or its tool names. Client facts live only in package-root files,
per-client smoke tests, CI and the user's own configuration.
[`tests/test_host_neutral.py`](../tests/test_host_neutral.py) enforces this.

**Capability skills own capabilities; workflow skills own orchestration.** No
skill depends on another skill's files or implementation. `developer`,
`demystifier` and `mockup` are workflow skills: they invoke capability skills by name and own
cross-capability policy. They replaced custom agents, which the specification
does not define. The tradeoff: a skill's
instructions can fade when a long conversation is compacted, so `developer`
names itself in each handoff message and is invoked again afterwards.

**Prefer executable processes to procedural prose.** Python scripts implement
repeatable behavior; documentation explains intent, interfaces, and constraints.
Reuse shared primitives in [`skillkit`](../skills/_lib/README.md) rather than
duplicating platform-specific logic.

**Keep guardrails focused.** Require restrictions needed for safety and
correctness; otherwise preserve agent flexibility and judgment. Human
approval is explicit and given in the conversation, never inferred from a review
tool.

## Build paths

`developer` offers three paths, so independent checking is bought only where
it pays:

| Path | Tests | Implementation | Estimated cost |
| --- | --- | --- | --- |
| Direct | Developer | Developer | 1× |
| Developer as adversary | Developer | Generator sub-agent | 2× |
| TDD loop | Adversary sub-agent | Generator sub-agent | 3× |

Developer as adversary saves a premium sub-agent, but its tests share the
assumptions of the brief's author. Both adversarial paths follow the same rules
in [`developer`](../skills/developer/SKILL.md).

## Commit provenance

[`git-commit`](../skills/git-commit/SKILL.md) checks the gates and commits the
staged changes itself, recording any author models (`Generated-by`), the
approving human (`Approved-by`) and the reviewers (`Reviewed-by`). It does not
identify the client that ran the agent: client identity would couple the
package to each client for little value, so a client's own commit-credit
setting has no effect on these commits.

## Presentation and human alignment

`presentation` owns local Markdown display, annotations,
live updates and PDF export. It is standalone and has no teaching, development
or approval policy.

Keep one design-heavy feature active; parallelize bounded execution within
stable interfaces. Before code review, orient the human on behavior,
complexity, tradeoffs and acceptance evidence.

See [CI and validation](CI.md) for the checks covering these surfaces.

## Human-owned review

The human runs the review and decides what reaches the agent. Comments stay in
the review tool until the human copies them with `:clip` and pastes them into the
conversation. Agents do not wait, poll or reply inside a review tool.

This replaced MCP feedback servers, a review-close approval receipt and a
per-file ownership ledger:

- **Token cost.** Each poll resent the agent's whole context, including while
  the human was away.
- **Hands-on editing.** Ownership and content-hash checks rejected files the
  human edited during review.
- **Maintenance.** Adapters for each review tool duplicated what a paste does.

The tradeoffs: approval is a prose contract rather than an executable gate, and
an agent learns nothing until the human pastes. A pasted list is a snapshot, and
later pastes repeat old comments unless the human clears them.

The human reviews code in [tuicr](https://github.com/agavra/tuicr), which agents
neither open nor read. `presentation` offers the same `:clip` for documents.
