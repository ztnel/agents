# agents

Custom agent definitions.

## Public API

Each `*.agent.md` file defines a main-session custom agent:

| Agent | Responsibility |
| --- | --- |
| `agents:developer` | Brief feature alignment through `presentation`, implementation, and review-gated delivery through `tuicr` (in a `tmux` pane when available) and `git-commit`; issue reporting through `github-issue` |
| `agents:demystifier` | Sourced concept explanations discussed through `presentation` |

## Design criteria

Keep these files separate from Agent Skills. Agent Plugins 1.0.0 defines no
agent component; supported clients discover this root `agents/` directory by
convention (see `docs/ARCH.md`, spec deviations).
Agents own content and workflow policy; `presentation` owns document display
and annotations. Annotations reach an agent only when the human pastes them
(`:clip`). Presentation closure is not implementation or code approval.
