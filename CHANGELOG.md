# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Changed
- `developer` publishes a branch that has no upstream under its own name when the repository has exactly one remote, and stops when the upstream is a different branch (#53).

### Fixed
- New worktree branches no longer track `origin/main`, so a push cannot land there by mistake (#53).
- `worktree_remove.py` removes clean worktrees that have agent context links or submodules without `--force`. It refuses, and lists the work, when changes, or submodule commits or stashes, would be lost (#52).
- `worktree_remove.py --delete-branch` deletes a branch whose commits are on a remote even when the local base branch is behind (#52).

## [0.10.0] - 2026-12-31

### Added
- `mockup` skill: renders design options as PNG stills or GIF recordings of an interaction, presents them on an annotated page and iterates until the human picks one (#51). Start it with `/agents:mockup` in Copilot or `/mockup` in Cursor.
- Presentation documents embed local PNG, GIF and JPEG images, annotated, zoomed and printed like other figures. The page updates when an image file changes.
- Scene steps zoom into an event: the camera moves to the parts in `focus`, the plots zoom to `play`, and the event runs in slow motion and stops. The whole view shades every event. `duration` gives a scene one finite run and a step's `takes` sets its real length (#50).
- Scenes have a Replay button and speeds from 0.1× to 4×.
- The figure check saves a screenshot of every scene step, and warns when a plotted value changes too little to see.
- Math in figures: `$V_{out}$` is typeset in Mermaid, SVG and scene text. The figure check reports a raw `V_out`, and LaTeX left inside inline code or a plain code block, and a heading that promises an animation on a page where nothing moves.

### Changed
- Scene parts are plain blocks with a name and live value unless `kind` names a symbol, and `level` draws a bar on them. The `process` symbol and the default cube are gone.
- The figure check warns when a symbol shows something its part is not, such as a capacitor drawn as a battery, and no longer asks for symbols on plain blocks.
- Scene steps with `focus` zoom in, so such scenes may have 7 columns and 14 parts.

### Fixed
- The selected part of a diagram stands out: blocks fill with colour and connections thicken (#49).
- The figure check no longer hangs on a script that never ends or a run far too long to watch; it reports the figure.
- A scene colour the engine does not know is reported and drawn grey instead of black.
- Printed scenes keep their charts side by side, so the bottom is no longer cut off.

## [0.9.0] - 2026-12-30

### Added
- Mermaid diagrams are annotated part by part: click or select any node, edge, label or message, inline or fullscreen, and press `c`. `:clip` names the part by its id. This replaces the separate mmdr viewer.
- Figures can be annotated in fullscreen, including scenes and widgets. Fullscreen diagrams zoom (`+`, `-`, `0`), pan (scroll or drag) and select the nearest part with `h` `j` `k` `l`.
- `presentation.py open` accepts a Mermaid `.mmd` file.
- The figure check warns about low-contrast text and crowded Mermaid diagrams.
- Copilot installs from this repository's plugin marketplace: `copilot plugin marketplace add ztnel/agents`, then `copilot plugin install agents@ztnel`. Direct installs are deprecated.
- The README covers install, update and uninstall for both clients.
- `developer` offers a third build path, developer as adversary: it writes failing tests first and one generator sub-agent implements.
- The README explains why Cursor needs its own GitHub MCP server for `github-issue`.
- `tests/smoke/cursor.py` checks that Cursor loads every skill and MCP server, without a login or model calls.

### Changed
- `developer` and `demystifier` are skills instead of custom agents, so they run in the main conversation in both Copilot and Cursor. Start them with `/agents:developer` in Copilot or `/developer` in Cursor.
- The package follows Agent Plugins 1.1.0 with no deviations: `plugin.json` declares `$schema`, and `mcp.json` replaces `.mcp.json`.
- `git-commit`: when nothing is staged, the agent stages the paths the human approved, by name, instead of asking the human to do it.
- `i` and `dd` act on the annotation of the selected diagram part, not the first one on its line.
- Saving a document keeps its fullscreen figure open.
- Copilot CLI and Cursor CLI are the supported clients. `docs/ARCH.md` lists Cursor's open gaps.

### Fixed
- Fullscreen figures fit the screen: charts, controls and widget drawings shrink or move instead of being cut off, and the annotation panel no longer covers them. In a window too small to show everything readably, the figure scrolls as one page.
- `github-issue`: the duplicate search uses plain sentences and also checks open titles. Keyword searches with qualifiers returned nothing, so duplicates could be missed.
- `git-worktree` no longer fails when `AGENTS.md` is tracked by Git, and never replaces tracked files.

### Removed
- The `agents/` directory. `copilot --agent agents:developer` no longer works.
- Grok Build support, including its smoke test and the GitHub token helper.

## [0.8.0] - 2026-12-30

### Added
- `:clip` on the presentation page copies every annotation as a numbered list to paste to an agent, in the shape of tuicr's `:clip`. `:clear` starts the next round.
- Annotating, `:clip` and printing work while the presentation server is offline; the page stores its changes when the server returns.

### Changed
- Presentation comments are annotations: one note per anchor, edited with `i` and deleted with `dd`, with no threads or agent replies. Conversations saved by earlier versions no longer load.
- The human owns every review. Agents present work, end their turn, and act on pasted comments. Approval is an explicit statement in the conversation, and the human may edit any file during review.
- `git-commit` no longer requires `--author-model`; `Generated-by` is omitted when the human wrote the whole change.
- `github-issue`: `issue_review.py prepare` takes the draft, metadata and duplicate list only.
- `:w` opens the browser's print dialog, also when the server is offline.
- Scene charts redraw fewer points, so heavy pages animate more smoothly.

### Fixed
- An already credited presentation revision is no longer credited again to the next model that opens the document.
- Printed figures and scenes keep the page's dark background instead of turning white.
- `o` expands a clicked scene or widget without pressing `Esc` first.

### Removed
- The `tuicr` skill. The human opens tuicr and pastes `:clip`; agents need no skill for it.
- The `tmux` skill.
- The `tuicr-feedback` MCP server and `skillkit.feedback`, `workqueue`, `tuicrio`, `tmuxio` and `lock`.
- The approval gate: `skillkit.approval`, `ledger.py` and `role_guard.py`.
- `tests/e2e`, which exercised the removed feedback loop.
- The `presentation-feedback` MCP server, `presentation.py wait`, `read`, `reply` and `ask`, and the agent status dot.
- Saving Markdown beside the PDF, and the server-side PDF export.

## [0.7.0] - 2026-12-24

### Added
- Presentation `scene` fences: agents declare parts, links, messages, charts and guided steps as one JavaScript object; the engine owns layout, routing, 30 animated symbols, controls and fullscreen. See `skills/presentation/references/scene.md`.
- Schematics in scenes: 22 standard circuit symbols on a grid, including transformers with a turns ratio and polarity. Wire currents follow from Kirchhoff's current law; loose ends, shorts and currents that do not balance are named.
- `presentation.py check` renders every figure offline, sweeps its parameters and returns errors, warnings and screenshots.
- `open` runs that check, refuses a page whose figures have errors, and returns pending comments, so agents need one call instead of three.
- `mermaid` fences render on the page, in fullscreen and in the PDF, offline and in the page's theme. Each diagram is one comment target, and `check` reports syntax errors by document line.
- Claim badges: `[!verified]`, `[!derived]` and `[!assumed]` mark a line, table cell or fence on the page and in the PDF. A `verified` claim without a citation is flagged. `demystifier` and `developer` use them instead of prose tags (#9).
- `o` opens a diagram in fullscreen and `Esc` closes it. `:split` puts text and figures side by side (experimental); `:inline` returns to the default.
- Authorship watermark: the page header, every PDF page and the saved Markdown name the models that wrote the document. `open` now requires `--model`; each revision is credited to the last model that identified itself, and existing documents stay unattributed until edited.
- `yy`, `yap`, `yiw` and visual `y` copy from the document.

### Changed
- `:w` saves the Markdown source beside the PDF, and the PDF shows each figure exactly as displayed.
- The page uses a terminal-style monospace layout. The header no longer shows the document's path or breaks when zoomed, and commented lines no longer carry a count.
- The agent indicator sits at the right edge and follows live tool calls; it turns red without an agent. The disconnect notice is a small message instead of a banner.
- `demystifier` ends its turn instead of watching for comments; the human wakes it.
- Feedback replies need a `verdict` only for `accepted` and `declined`, so answers no longer start with "Answered".
- `Esc` closes the `:toc` sidebar.
- CI and the default smoke run cover GitHub Copilot CLI only; `tests/smoke/grok.py` remains for manual runs.

### Removed
- The nightly `e2e-live` workflow and the live-model mode of `tests/e2e/run_e2e.py`, including its `--agent` and `--model` options. The scripted run still covers every PR.

### Fixed
- Pages with several figures load reliably: the presentation server accepts the burst of script requests instead of dropping some, which left figures blank.

## [0.6.1] - 2026-12-09

### Changed
- CI tests against tuicr 0.30.0.

## [0.6.0] - 2026-12-08

### Changed
- One package layout for GitHub Copilot CLI and Grok Build: `plugin.json` drops `$schema` and `extensions`, `mcp.json` becomes `.mcp.json` with `${CLAUDE_PLUGIN_ROOT}`, and custom agents move to root `agents/`. Deviations from Agent Plugins 1.0.0 are recorded in `docs/ARCH.md`.
- Review-feedback servers run as locked PEP 723 scripts (`uv run --frozen --script`) instead of a project environment under `${PLUGIN_DATA}`.
- Commits no longer identify the client: `commit.py` records author models on a `Generated-by` line instead of Copilot `Co-authored-by` credit. `--author-model` is required; `$COPILOT_MODEL` is no longer read.
- Placeholder model IDs are `auto`, `unknown` and any `*-auto` router alias, in `ledger.py` and `github-issue`.
- Skills, custom agents and `skill-writer` describe capabilities instead of naming a client or its tools.
- The package smoke test runs per client (`tests/smoke/copilot.py`, `tests/smoke/grok.py`), checking discovery without model calls. CI installs pinned Copilot CLI and Grok Build in a matrix; the live model check moves to the nightly `e2e-live` workflow.

### Added
- The GitHub MCP server's `headersHelper` sends the github.com `gh auth token` as a bearer header for clients without built-in GitHub auth, even when `GH_HOST` selects another host.
- `tests/test_host_neutral.py` fails when `skills/` or `agents/` name a client or a client tool.

### Fixed
- `ledger.py approve` accepts reviewed renames: the staged-set check lists both the deleted and added path. A refusal after staging now leaves the index empty.

## [0.5.0] - 2026-11-10

### Added
- Review-feedback MCP servers `tuicr-feedback` and `presentation-feedback`, registered in the root `mcp.json`. Agents connect to a review and block on `wait_for_feedback` instead of being woken by tmux keystrokes. Both share the `skillkit.feedback` contract: a durable SQLite inbox, a work queue for accepted changes, and a conformance suite every connector must pass.
- `ledger.py` in `_toolkit`: per-file author and reviewer provenance, plus a commit gate that stages exactly the paths an approved tuicr close report covers.
- `tmux` skill: list, open, verify, focus, resize, capture and close panes by exact pane ID, with JSON output and explicit exit codes when tmux is missing.
- End-to-end harness in `tests/e2e`: a scripted human drives the developer workflow through presentation and tuicr, then deterministic assertions and a hidden acceptance test judge the pushed result. CI runs it with a scripted agent on every PR and with the developer agent on gpt-6-luna nightly or on demand.

### Changed
- Removed the tuicr watch daemon (`tuicr_watch.py`, `watch_up.py`) and the copilot session-injection helper; review feedback arrives through the MCP servers only.
- Presentation opens its tab on the agent's first wait, so the human never comments before the agent listens. A tuicr close report from an earlier round is ignored while the session is active again.
- Closing a tuicr review deletes settled comments (replies, what they answer and answered questions), whose anchors go stale once the work lands. Descriptions, review notes and unanswered comments remain.
- The tuicr feedback server no longer fails when tuicr drops a session emptied by the close-time wipe before the close report is written.
- Replying to a feedback message no longer produces a `withdrawn` event; only the human removing or resolving a message does. The inbox records answered messages.
- tuicr 0.28 or newer is required; `tuicr_up.py` warns on older versions, which hide unsaved reviews from agents.
- `tuicr_up.py` no longer opens tmux windows. It runs tuicr in the current terminal; agents read the result through `tuicr-feedback`. The developer agent opens it in a pane through the `tmux` skill, or gives the human the command when tmux is unavailable. `TUICR_WINDOW_NAME` is removed.
- Skill authoring no longer requires or scaffolds duplicate READMEs; `SKILL.md` is the capability document. Removed the presentation README.
- Split `demystify` into the standalone `presentation` skill and the `agents:demystifier` custom agent. Invoke `skills/presentation/lib/presentation.py`; the old skill and entry point are removed.
- Presentation retains rendering, anchored comments, live updates, PDF export and saved conversations. Invoking agents own content and workflow policy; page closure is not approval.
- The developer agent presents a brief outcome, requirements, constraints, non-goals, approach and acceptance criteria before implementation, requiring explicit agreement on the current brief.
- Material design changes trigger reconsideration; parallel work stays within one design-heavy feature, and code review highlights behavior, complexity, tradeoffs and acceptance evidence.

## [0.4.1] - 2026-11-02

### Added
- Numbered claim/diagram citations, a final Sources section and `gd` source jumps.
- `Ctrl-o`/`Ctrl-i` source-jump history restores cursor, diagram part and viewport.
- `K` inspects cited reference details in a floating window without navigating away.
- Comment `u` undo for deletions, paste and Insert-mode sessions.
- `demystify` inner text objects: `viw` selects a word without adjacent spaces; `vip` selects a paragraph.
- Comment Normal mode: Esc leaves Insert mode without closing the editor; Vim motions, visual selections and clipboard yanks work inside it, and `i` resumes editing.
- Comment editing: `x` deletes, `a` inserts after the cursor, `A` inserts at line end, and `p` pastes the clipboard once. Inline keybinding hints are removed.
- Local Highlight.js syntax highlighting for code fences in explainers and comment threads, preserving source-line anchors.

### Fixed
- Live thread refreshes no longer detach an open comment editor while a message is being sent.

## [0.4.0] - Unreleased

### Added
- `demystify` contents sidebar (`gO`, `:toc`) highlighting the current section; `{`/`}` jump between sections.
- Comments render bold, italic, code, lists, fenced code and LaTeX math.

### Changed
- On a diagram, `h`/`l` cycle its labelled parts instead of entering its text.
- `V` selects whole screen rows; `h`/`l` continue across a paragraph's sentences.

## [0.3.1] - Unreleased

### Added
- `demystify` interactive widgets: ```` ```widget ```` blocks run agent HTML and JavaScript in a sandboxed frame with `dm.plot` and `dm.state` helpers; comments include the widget's current values. `:e` reloads the page in place.

### Changed
- Display math is a single cursor stop like a diagram; commented equations show a side bar, and the cursor blinks.

## [0.3.0] - Unreleased

### Added
- `demystify` skill: agents explain concepts on a live, read-only page of Markdown and inline SVG diagrams, the human comments with Vim keys, agents wait and reply with their model id, and the page saves as a PDF. Comments anchor to lines, diagram parts or character selections (`v`); commented text stays highlighted and opens its thread on click. The Vim cursor and `/` search reach every character, including diagram text. LaTeX math (`$…$`, `$$…$$`, ```` ```math ````) renders as native MathML without dependencies.

## [0.2.5] - Unreleased

### Fixed
- Changed file types no longer permanently block tuicr approval. An observed human unmark/re-mark can approve the unchanged current diff even when the binary retains an old status.

## [0.2.4] - Unreleased

### Fixed
- GitHub issue publication consumes generic tuicr approval and verifies the reviewed draft and metadata against content fingerprints.
- Only explicitly registered, unanswered questions to the human block tuicr approval; orientation comments never block it.

## [0.2.3] - Unreleased

### Fixed
- New tuicr review windows inherit the caller's `EDITOR` and `VISUAL`, preserving the preferred editor without changing tmux's global environment.

## [0.2.2] - Unreleased

### Fixed
- tuicr review windows preserve terminal access for external editors such as Neovim; exports use the clipboard instead of stdout capture.

## [0.2.1] - Unreleased

### Added
- The `writer` skill for concise human-facing documentation without semantic loss.
- The standalone `github-issue` skill with a separate draft workspace, duplicate-search gate, metadata validation, and reviewed issue publication flow.
- Root `mcp.json` for the official GitHub MCP streamable HTTP endpoint scoped to `repos,issues`.
- CI regression and Copilot package smoke coverage for manifests, skills, tuicr shell tests, and live agent discovery.

### Changed
- Agent worktrees are staged under `~/.worktrees/<repo>/<branch>`.
- tuicr supports agent-authored `description` and `review-note` context, and unanswered comments no longer block approval.
- The `agents:developer` workflow now preserves the local tuicr review repo/session across issue-draft revisions.
- Approved tuicr close reports remain the gate for reviewed code delivery and now also authorize GitHub issue publication.
- Provenance rules now require concrete model IDs and human email identities in reviewed issue drafts.
