# Infrastructure megadrawing

System block view of the repository's skills, declared MCP servers, custom agents, and relevant external review surfaces.
This drawing describes the checked-out implementation; it is not a deployment inventory of installed plugins.

**Legend:** arrows show invocation or data flow; dashed arrows show prose workflow constraints, not executable enforcement.
Blue blocks are capabilities, green blocks executable checks, amber blocks policy, and purple blocks external applications.
Review skills own their feedback MCP servers; one shared contract in `skillkit.feedback` keeps them uniform. The `tmux` skill only manages panes; nothing injects keystrokes.

<!-- mermaid-review: infrastructure -->
```mermaid
flowchart LR
    subgraph agents["Custom agents"]
        agent_developer["developer"]
        agent_demystifier["demystifier"]
    end

    subgraph skills["Standalone skills"]
        skill_presentation["presentation"]
        skill_tuicr["tuicr"]
        skill_writer["writer"]
        skill_github_issue["github-issue"]
        skill_git_commit["git-commit"]
        skill_agents_md["agents-md"]
        skill_skill_writer["skill-writer"]
        skill_git_worktree["git-worktree"]
        skill_tmux["tmux"]
    end

    subgraph mcps["Declared MCP servers"]
        mcp_tuicr_feedback["tuicr-feedback"]
        mcp_presentation_feedback["presentation-feedback"]
        mcp_github["github"]
    end

    subgraph surfaces["Native review surfaces"]
        presentation_ui["Presentation HTTP app"]
        pdf_renderer["Local Playwright / Chromium<br/>Snapshot renderer / figure check"]
        presentation_exports["PDF + raw Markdown<br/>Same destination"]
        tuicr_ui["tuicr CLI / TUI"]
        external_mmdr["External mmdr MCP / viewer"]
    end

    kit_feedback["skillkit.feedback<br/>Contract / inbox / conformance"]

    agent_developer --> skill_presentation
    agent_developer --> skill_tuicr
    agent_developer --> skill_writer
    agent_developer --> skill_github_issue
    agent_developer --> skill_git_commit
    agent_developer -->|"Where tuicr runs"| skill_tmux
    agent_demystifier --> skill_presentation
    skill_presentation --> presentation_ui
    presentation_ui -->|"Frozen SVG / canvas images<br/>Inert widget DOM"| pdf_renderer
    pdf_renderer --> presentation_exports
    skill_presentation -->|"open / check: audit + screenshots"| pdf_renderer
    skill_tuicr --> tuicr_ui
    skill_github_issue --> mcp_github
    skill_presentation -->|"Owns"| mcp_presentation_feedback
    skill_tuicr -->|"Owns"| mcp_tuicr_feedback
    mcp_presentation_feedback -->|"HTTP"| presentation_ui
    mcp_tuicr_feedback -->|"CLI / close report"| tuicr_ui
    mcp_presentation_feedback --> kit_feedback
    mcp_tuicr_feedback --> kit_feedback

    classDef capability fill:#15324b,color:#f1f5f9,stroke:#7dd3fc
    classDef executable fill:#14352b,color:#f1f5f9,stroke:#86efac
    classDef contract fill:#42321a,color:#fff7ed,stroke:#fcd34d
    classDef external fill:#302347,color:#f5f3ff,stroke:#c4b5fd
    class agent_developer,agent_demystifier contract
    class skill_presentation,skill_tuicr,skill_writer,skill_github_issue,skill_git_commit,skill_agents_md,skill_skill_writer,skill_git_worktree,skill_tmux,mcp_tuicr_feedback,mcp_presentation_feedback capability
    class kit_feedback executable
    class mcp_github,presentation_ui,pdf_renderer,presentation_exports,tuicr_ui,external_mmdr external
```

mmdr keeps its own native MCP server in its repository; adopting the shared contract there is a follow-up.
Unconnected support skills are activated by their task triggers, not dependencies of the developer workflow.

## Policy and feedback loop

<!-- mermaid-review: policy-and-feedback -->
```mermaid
flowchart LR
    policy["AGENTS.md<br/>Design and maintenance contract"]
    developer["Developer workflow<br/>Prose gates"]
    toolkit["_toolkit<br/>Role guard and commit ledger"]
    ci["CI / tests<br/>Inventory and skill lint<br/>Client-neutral lint<br/>Per-client discovery smoke"]
    drawing["INFRASTRUCTURE.md<br/>System map"]
    receipt["skillkit.approval<br/>Content-bound receipt"]
    issue["github-issue helper<br/>Validate reviewed inputs"]
    remote["Git / GitHub"]
    review["tuicr skill"]
    launcher["tuicr_up.py<br/>Foreground review / close report"]
    host["Agent client<br/>Copilot CLI / Grok Build"]
    servers["Skill feedback servers<br/>connect / wait / reply / ack"]
    inbox["SQLite inbox<br/>Batches / ack"]
    conformance["Conformance suite<br/>Native per connector"]

    policy -.-> developer
    developer --> toolkit
    developer -.->|"Staging / push gates"| remote
    developer --> review
    review -->|"Emits"| receipt
    receipt --> issue
    issue -->|"Publication checks"| remote
    receipt -.->|"Delivery gate"| developer
    review --> launcher
    launcher -->|"Close report"| servers
    host -->|"wait_for_feedback"| servers
    servers --> inbox
    ci --> conformance
    conformance -->|"Checks"| servers
    policy -.->|"Requires maintenance"| drawing
    ci -->|"Checks owned inventory"| drawing

    classDef contract fill:#42321a,color:#fff7ed,stroke:#fcd34d
    classDef executable fill:#14352b,color:#f1f5f9,stroke:#86efac
    classDef capability fill:#15324b,color:#f1f5f9,stroke:#7dd3fc
    classDef external fill:#302347,color:#f5f3ff,stroke:#c4b5fd
    class policy,developer contract
    class toolkit,ci,receipt,issue,inbox,conformance executable
    class review,launcher,servers,drawing capability
    class remote,host external
```

## Separation and enforcement

| Boundary | Owner and mechanism |
|---|---|
| Capability versus workflow | Skills own capabilities; custom agents compose them. This is a prose contract, not a runtime sandbox. |
| Shared implementation | `skills/_lib/skillkit` supplies primitives used by agents-md, git-commit, git-worktree, github-issue, presentation, skill-writer, tuicr, and `_toolkit`. It is a library, not a discoverable skill. |
| Review versus approval | Frontend closure is not general approval. tuicr emits `agents.approval/v1`; the issue helper verifies current inputs in code, while developer delivery gates remain agent instructions backed by helpers. |
| Work ownership | `_toolkit/role_guard.py` checks edits after dispatch; it is not a per-tool path sandbox. `_toolkit/ledger.py` gates commits on per-file authors and an approved close report. |
| Feedback servers versus workflow | Each review skill owns a stdio MCP server; `skillkit.feedback` enforces reply checks and durable delivery, and the shared conformance suite runs natively against every connector. SQLite retains observed changes and outstanding batches until acknowledgement; servers own no work execution, publication permission or idle-agent wake. |
| Feedback reply contract | `accepted` with a task and `declined` apply to change requests; questions and remarks omit the verdict. The structured reply API has no `answered` verdict. |
| Native feedback semantics | mmdr uses message parents; presentation uses thread tails; tuicr infers answers by anchor/time. Connectors preserve these differences and expose the native `comment_type` hint. |
| Presentation lifecycle | `open` checks the figures, opens the tab and returns pending comments in one call. Demystifier opens and returns; the human wakes it for comments. Developer may request a live loop. These are prose workflows, not idle-agent wake machinery. |
| Presentation presence | An active native wait or renewable MCP wait lease makes the dot green. Tool completion clears the lease; crashes expire within three seconds. No ten-minute inferred working state and no visibility into unrelated client tools. |
| Presentation authorship | The server credits each document revision to the model that last identified itself through `open`, `wait` or `reply`, and shows the names in the page header, on every PDF page and in a trailing comment of the saved Markdown. Model ids are self-declared, not verified. |
| Presentation export | The viewing browser freezes SVG geometry and rasterizes SVG/canvas there, preserving its fonts, zoom and animation state; sandboxed widgets send snapshots through `postMessage`. Local Playwright/Chromium renders the inert widget DOM and builds the PDF with scripts and network disabled, then the server writes it alongside the displayed raw Markdown. Existing destinations require confirmation. |
| Document clipboard | `yy`, `yap`, `yiw` and visual `y` copy rendered sentence, paragraph, word or selected text through the browser clipboard API. They do not send clipboard contents to the server or agent. Comment-editor `yy` remains line-based. |
| Scene engine | A `scene` fence holds a declarative JavaScript object. `scene.js`, `glyphs.js` and `schematic.js` run in the widget sandbox and own layout, routing, symbols, motion, charts, controls and steps; invalid specs name the path and fix on the page. Circuits are drawn as schematics on a grid: loose ends and shorts are rejected on the page, and the figure check reports currents that break Kirchhoff's current law or a transformer's turns ratio. Preferring scenes over hand-written SVG is a prose policy. |
| Mermaid diagrams | A `mermaid` fence is drawn by the vendored Mermaid 13.0.0 in the same widget sandbox, without network access, in the page's theme. The figure check reports syntax errors with their document line. Each diagram is one comment target; per-part feedback belongs to the separate mmdr app. Choosing Mermaid for static structure and scenes for change is a prose policy. |
| Figure check | `presentation.py check` renders each figure in local Playwright/Chromium with all other requests aborted, sweeps scene parameters to their limits and returns errors, warnings and screenshots. `open` runs the same check and refuses a page with errors; warnings are only reported, and a missing renderer skips the check. |
| Fullscreen diagrams | Press `o` on a selected figure to open an in-place browser popover; Escape restores its inline view without moving or reloading it. Keyboard focus stays in its controls. Widget `postMessage` layout updates toggle `body.fullscreen`, keeping visualization and controls separate. |
| Claim status | Optional `[!verified]`, `[!derived]` and `[!assumed]` badges persist in Markdown and render on the page/PDF. Agents use them selectively for evidence or uncertainty, not page descriptions or instructions (a prose policy). The renderer flags verified claims without a defined attached citation; it does not fact-check them. |
| tuicr closure | `tuicr_up.py` deletes settled comments, keeping descriptions, review notes and unanswered comments, then writes the verdict report when its window exits; the tuicr server delivers it as the closure event, treating a session tuicr dropped once emptied as awaiting that report. Sessions opened otherwise report unknown closure. |
| End-to-end workflow | `tests/e2e/run_e2e.py` drives a fixture repo through brief, review rounds, commit and push with a scripted agent and human in a private tmux server and XDG state, judged by a deterministic oracle and hidden acceptance test. CI runs it on every PR; no live model is involved. |
| Client neutrality | Skills and agents name capabilities, never a client or its tools; `tests/test_host_neutral.py` enforces it. Client facts live in package-root files and `tests/smoke/<client>.py`. Default/CI discovery checks run only for Copilot for now; the standalone Grok check remains available. |
| Commit provenance | `git-commit` commits with `Generated-by`, `Approved-by` and `Reviewed-by` trailers and does not identify the client. See [commit provenance](ARCH.md#commit-provenance). |
| Diagram maintenance | `tests/test_infrastructure_drawing.py` checks owned skill/agent/MCP node inventory. Humans audit relationship accuracy, design separation, and policy meaning. |

Standalone support skills remain task-triggered, not fabricated dependencies of every custom agent.
The external `mermaid-review` skill and mmdr package belong to the separate mmdr repository; built-in host tools and stale installed plugin versions are outside this repository's inventory.
`writer` has a standalone comparison helper; do not infer a shared-library dependency from group membership.

## Sources of truth

[Plugin registration](../plugin.json), [MCP configuration](../.mcp.json), [skill contracts](../skills/), and [custom-agent contracts](../agents/) define the owned inventory and invocation rules.
[Shared feedback contract](../skills/_lib/skillkit/feedback.py), [conformance suite](../skills/_lib/skillkit/feedback_conformance.py), and [shared approval code](../skills/_lib/skillkit/approval.py) define the depicted mechanisms.
Update this drawing in the same change as infrastructure additions, removals, rewiring, or policy-enforcement changes; preserve stable node IDs for review comments.
