# Architecture

See the maintained [infrastructure megadrawing](INFRASTRUCTURE.md) for the current system block view and policy boundaries.

## Package layout

One package serves every supported client. It follows
[Agent Plugins 1.0.0](https://agent-plugins.org/specification) except where a
simpler structure loads in every client (see [spec deviations](#spec-deviations)).
The manifest's `version` tracks plugin releases.

| Path | Responsibility |
| --- | --- |
| `plugin.json` | Plugin manifest |
| `.mcp.json` | GitHub MCP endpoint |
| `skills/<name>/SKILL.md` | Discoverable skill contract and activation description |
| `skills/_lib/skillkit/` | Shared Python primitives for processes, paths and Git |
| `agents/` | Custom agents that compose skills into workflows |
| `tests/` | Regression harness and per-client discovery smoke tests (`tests/smoke/<client>.py`) |

### Spec deviations

Each deviation was verified in GitHub Copilot CLI 1.0.108 and Grok Build 1.0.97 (internal version 2.0.6).

| Deviation | Spec rule | Why |
| --- | --- | --- |
| No `$schema` in `plugin.json` or `.mcp.json` | Manifest declares the spec version | With `$schema`, Copilot switches to spec mode and ignores `.mcp.json` and root `agents/` |
| `.mcp.json`, not `mcp.json` | MCP config lives in `mcp.json` | Grok ignores `mcp.json`; one file serves both clients |
| GitHub server uses `http` | `streamable-http` | Both clients accept `http` |
| Root `agents/` | Client components go under reverse-domain `extensions` | Both clients discover `agents/` by convention; Grok ignores `extensions` |
| `headersHelper` on the GitHub server | Closed server schema | Grok needs a bearer token from `gh auth token --hostname github.com`, pinned so `GH_HOST` never sends another host's token; Copilot ignores the key and authenticates itself |

## Design criteria

**Supported clients are GitHub Copilot CLI and Grok Build.** Prefer the
simplest structure both load over specification conformance; verify each
deviation in both and record it under [spec deviations](#spec-deviations).

**Shared content is host-neutral.** Skills and agents describe capabilities
(ask the human a structured question, run a sub-agent on a named model), never
a client or its tool names. Client facts live only in package-root files,
per-client smoke tests, CI and the user's own configuration.
[`tests/test_host_neutral.py`](../tests/test_host_neutral.py) enforces this.

**Skills own capabilities; agents own orchestration.** Each skill is standalone
and must not depend on another skill's implementation. Custom agents compose
skills and own cross-capability workflow policy.

**Prefer executable processes to procedural prose.** Python scripts implement
repeatable behavior; documentation explains intent, interfaces, and constraints.
Reuse shared primitives in [`skillkit`](../skills/_lib/README.md) rather than
duplicating platform-specific logic.

**Keep guardrails focused.** Require restrictions needed for safety and
correctness; otherwise preserve agent flexibility and judgment. Human
approval is explicit and given in the conversation, never inferred from a review
tool.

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
