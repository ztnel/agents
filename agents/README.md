# agents

Custom agent definitions.

## Public API

Each `*.agent.md` file defines a main-session custom agent:

| Agent | Responsibility |
| --- | --- |
| `agents:developer` | Brief feature alignment through `presentation`, implementation, human-owned review, and delivery through `git-commit` after approval in the conversation; issue reporting through `github-issue` |
| `agents:demystifier` | Sourced concept explanations discussed through `presentation` |

## Design criteria

Keep these files separate from Agent Skills. Agent Plugins 1.0.0 defines no
agent component; supported clients discover this root `agents/` directory by
convention (see `docs/ARCH.md`, spec deviations).
Agents own content and workflow policy; `presentation` owns document display
and annotations. Review comments reach an agent only when the human pastes them
(`:clip` in `presentation` and in tuicr). Closing a page or a review is not approval.
