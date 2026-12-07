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
| `.mcp.json` | GitHub MCP endpoint and skill-owned review-feedback servers |
| `skills/<name>/SKILL.md` | Discoverable skill contract and activation description |
| `skills/_lib/skillkit/` | Shared Python primitives for processes, paths, Git, tmux, review sessions, and the review-feedback contract |
| `skills/tmux/` | Terminal pane management; application skills expose commands and custom agents choose where they run |
| `agents/` | Custom agents that compose skills into workflows |
| `tests/` | Regression harness, end-to-end workflow runs and per-client discovery smoke tests (`tests/smoke/<client>.py`) |

### Spec deviations

Each deviation was verified in GitHub Copilot CLI 1.0.108 and Grok Build 1.0.97 (internal version 2.0.6).

| Deviation | Spec rule | Why |
| --- | --- | --- |
| No `$schema` in `plugin.json` or `.mcp.json` | Manifest declares the spec version | With `$schema`, Copilot switches to spec mode and ignores `.mcp.json` and root `agents/` |
| `.mcp.json`, not `mcp.json` | MCP config lives in `mcp.json` | Grok ignores `mcp.json`; one file serves both clients |
| `${CLAUDE_PLUGIN_ROOT}`, not `${PLUGIN_ROOT}` | Spec placeholders | Grok does not expand `${PLUGIN_ROOT}`; both expand `${CLAUDE_PLUGIN_ROOT}` |
| Stdio servers omit `type`; GitHub uses `http` | `type` is required; `streamable-http` | Both clients default to stdio and accept `http` |
| No `${PLUGIN_DATA}` | Plugin data directory for dependencies | No name expands in both clients; feedback servers are PEP 723 scripts whose environments live in uv's cache |
| Root `agents/` | Client components go under reverse-domain `extensions` | Both clients discover `agents/` by convention; Grok ignores `extensions` |
| `headersHelper` on the GitHub server | Closed server schema | Grok needs a bearer token from `gh auth token`; Copilot ignores the key and authenticates itself |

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
correctness; otherwise preserve agent flexibility and judgment. Local review
workflows keep human approval explicit, with staging, commits, and remote
publication outside the tuicr watch loop.

## Commit attribution

The host that runs the agent credits itself; the package never hardcodes a
client identity. [`git-commit`](../skills/git-commit/SKILL.md) checks the gates
and writes the message (`Generated-by` model IDs, `Approved-by`, `Reviewed-by`),
then prints `git commit -F <file>`. The agent runs that command, so the host
can add its `Co-authored-by` trailer, and `commit.py verify` accepts the commit
only if its parent, tree and message match what was prepared, apart from
`Co-authored-by` lines. A commit without host credit is accepted with a warning.

| Client | Mechanism | Setting |
| --- | --- | --- |
| Copilot CLI | Its prompt asks the model to add `Copilot <223556219+Copilot@users.noreply.github.com>`; not enforced | `includeCoAuthoredBy` |
| Grok Build | Its shell tool rewrites a command that runs `git commit` to add `Cursor <cursoragent@cursor.com>`; `git -C <dir> commit` is not rewritten | `attribution.attributeCommitsToAgent` |

## Presentation and human alignment

`presentation` owns local Markdown display, anchored comments, agent replies,
live updates and PDF export. It is standalone and has no teaching, development
or approval policy.

Keep one design-heavy feature active; parallelize bounded execution within
stable interfaces. Code review remains in `tuicr`, with orientation on behavior,
complexity, tradeoffs and acceptance evidence before the diff.

See [CI and validation](CI.md) for the checks covering these surfaces.

## Generic review approval

The review surface and approval gate are provider-independent software
interfaces. A capability exposes its inputs as files on the review surface and
waits for approval. [`skillkit.approval`](../skills/_lib/skillkit/approval.py)
defines the versioned `agents.approval/v1` receipt: approval status, workspace,
`HEAD`, and relative file paths with SHA-256 content fingerprints. It validates
the receipt and verifies current inputs. It carries no skill-specific fields.

tuicr is the current adapter. Its close report includes the generic receipt in
`approval`; the invoking workflow passes that receipt, not the tool-specific
report, to consuming skills. A replacement adapter can emit the same receipt
without changing those skills.

```mermaid
flowchart TB
    human["Human reviewer"] --> surface["Review surface: tuicr"]
    surface --> adapter["tuicr approval adapter"]
    adapter -->|"Implements and emits"| contract["Shared contract: skillkit.approval<br/>agents.approval/v1"]
    alternative["Alternative review adapter"] -.->|"Same contract"| contract
    contract -->|"Validate receipt and current inputs"| issue["github-issue consumer"]
    contract -->|"Workflow approval consumer"| developer["agents:developer custom agent"]
    contract -.->|"Same interface"| other["Other skill consumers"]
    issue --> publication["Issue-specific publication rules"]
    developer --> delivery["Reviewed commit and push"]
    other -.-> actions["Capability-specific actions"]
```

Solid arrows show the current implementation; dashed arrows show extension
points, not additional implemented adapters or consumers.
`agents:developer` consumes approval through its workflow gates; `github-issue`
uses the typed receipt validation API.

After approval, the consuming skill verifies its own current files and applies
its own publication rules. For GitHub issues, both `draft.md` and `metadata.json`
must be reviewed and unchanged. The target repository and issue metadata come
from that reviewed `metadata.json`, not fields added to the tuicr report.

Only explicitly registered questions to the human block approval. Questions
and answers are linked by comment ID; editing either invalidates resolution.
Agent comments carry model IDs in tuicr's persisted `author` field; authorless
comments count as human answers. This is a local identity convention, not
cryptographic authentication. `description` and `review-note` are orientation,
never approval blockers.
