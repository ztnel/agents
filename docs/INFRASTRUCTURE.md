# Infrastructure megadrawing

System block view of the repository's skills, declared MCP servers, and relevant external review surfaces.
This drawing describes the checked-out implementation; it is not a deployment inventory of installed plugins.

**Legend:** arrows show invocation or data flow; dashed arrows show prose workflow constraints, not executable enforcement.
Blue blocks are capabilities, green blocks executable checks, amber blocks policy, and purple blocks external applications.
No review surface sends comments to an agent: the human copies them with `:clip` and pastes them into the conversation.

<!-- mermaid-review: infrastructure -->
```mermaid
flowchart LR
    human["Human<br/>Annotates, edits, approves"]

    subgraph workflows["Workflow skills"]
        skill_developer["developer"]
        skill_demystifier["demystifier"]
        skill_mockup["mockup"]
    end

    subgraph skills["Capability skills"]
        skill_presentation["presentation"]
        skill_writer["writer"]
        skill_github_issue["github-issue"]
        skill_git_commit["git-commit"]
        skill_agents_md["agents-md"]
        skill_skill_writer["skill-writer"]
        skill_git_worktree["git-worktree"]
    end

    subgraph mcps["Declared MCP servers"]
        mcp_github["github"]
    end

    subgraph surfaces["Review surfaces"]
        presentation_ui["Presentation page<br/>Annotations / :clip / print"]
        pdf_renderer["Local Playwright / Chromium<br/>Figure check / mockup capture"]
        tuicr_ui["tuicr TUI<br/>Comments / :clip"]
    end

    skill_developer --> skill_presentation
    skill_developer --> skill_writer
    skill_developer --> skill_github_issue
    skill_developer --> skill_git_commit
    skill_demystifier --> skill_presentation
    skill_mockup --> skill_presentation
    skill_mockup -->|"render"| pdf_renderer
    skill_presentation -->|"open"| presentation_ui
    skill_presentation -->|"open / check"| pdf_renderer
    skill_github_issue --> mcp_github
    human -->|"Opens"| tuicr_ui
    presentation_ui -->|":clip"| human
    tuicr_ui -->|":clip"| human
    human -->|"Paste / approve"| workflows

    classDef capability fill:#15324b,color:#f1f5f9,stroke:#7dd3fc
    classDef contract fill:#42321a,color:#fff7ed,stroke:#fcd34d
    classDef external fill:#302347,color:#f5f3ff,stroke:#c4b5fd
    class skill_developer,skill_demystifier,skill_mockup,human contract
    class skill_presentation,skill_writer,skill_github_issue,skill_git_commit,skill_agents_md,skill_skill_writer,skill_git_worktree capability
    class mcp_github,presentation_ui,pdf_renderer,tuicr_ui external
```

Unconnected support skills are activated by their task triggers, not dependencies of the developer workflow.

## Distribution

```mermaid
flowchart LR
    tag["Release tag<br/>vX.Y.Z"]
    catalog["marketplace.json<br/>Pins the tag"]
    check["run_ci.py<br/>Catalog matches plugin.json"]
    copilot["Copilot CLI<br/>agents@ztnel"]
    grok["Grok Build<br/>tagged plugin"]

    catalog -->|"Names"| tag
    check -->|"Checks"| catalog
    catalog -->|"plugin install / update"| copilot
    tag -->|"plugin install"| grok

    classDef executable fill:#14352b,color:#f1f5f9,stroke:#86efac
    classDef capability fill:#15324b,color:#f1f5f9,stroke:#7dd3fc
    classDef external fill:#302347,color:#f5f3ff,stroke:#c4b5fd
    class check executable
    class catalog,tag capability
    class copilot,grok external
```

## Policy and review loop

<!-- mermaid-review: policy-and-review -->
```mermaid
flowchart LR
    policy["AGENTS.md<br/>Design and maintenance"]
    work["Agent works<br/>Leaves changes unstaged"]
    review["Human reviews and edits<br/>Any tool"]
    decision{"Human decides"}
    commit["git-commit<br/>Provenance trailers"]
    remote["Git / GitHub"]
    ci["CI / tests<br/>Inventory, lint, smoke"]
    drawing["INFRASTRUCTURE.md<br/>System map"]

    policy -.-> work
    work -.->|"Ends its turn"| review
    review --> decision
    decision -->|"Pastes comments"| work
    decision -->|"Approves in chat"| commit
    commit --> remote
    policy -.->|"Requires maintenance"| drawing
    ci -->|"Checks inventory"| drawing

    classDef contract fill:#42321a,color:#fff7ed,stroke:#fcd34d
    classDef executable fill:#14352b,color:#f1f5f9,stroke:#86efac
    classDef capability fill:#15324b,color:#f1f5f9,stroke:#7dd3fc
    classDef external fill:#302347,color:#f5f3ff,stroke:#c4b5fd
    class policy,work,review,decision contract
    class ci,commit executable
    class drawing capability
    class remote external
```

## Separation and enforcement

| Boundary | Owner and mechanism |
|---|---|
| Capability versus workflow | Capability skills own capabilities; the `developer`, `demystifier` and `mockup` workflow skills invoke them by name. This is a prose contract, not a runtime sandbox. |
| Build paths | The human chooses how `developer` builds: direct, developer as adversary (it owns the tests and gates; one generator sub-agent implements) or the TDD loop (adversary and generator sub-agents). Test and implementation ownership, tests failing first, two model vendors and the three-failure cap are a prose contract; the agent checks ownership with `git status` and test-file checksums. |
| Shared implementation | `skills/_lib/skillkit` supplies primitives used by agents-md, git-commit, git-worktree, mockup, presentation, skill-writer and `_toolkit`. It is a library, not a discoverable skill. |
| Review versus approval | Approval is an explicit statement by the human in the conversation. Pasted comments, annotations and closed review tools are not approval. This is a prose contract: no code verifies it. `git-commit` only requires the agent to assert it with `--confirm-reviewed`. |
| Human edits | The human may edit any file at any time. No ownership or content check blocks the commit; agents must keep those edits. This is a prose contract. |
| Review comments | They belong to the human. No server or tool in this repository gives them to an agent, so waiting costs no tokens. The `developer` skill must not open, poll, read or comment in a review tool. This is a prose contract. |
| Presentation annotations | One plain-text note per anchor, with no replies. The page owns them: writing, `:clip` and printing work without the server, which stores changes when it returns. Agents answer in the conversation or by revising the document, which updates the page. |
| Presentation authorship | The server credits each document revision to the model that last identified itself through `open`, including any human edits made since, and shows the names in the page header and printed pages. Model ids are self-declared, not verified. |
| Presentation export | `:w` opens the native browser print dialog online or offline; the human chooses Save as PDF and enables background graphics. No companion Markdown is saved. `:wq` leaves the session open because browsers cannot report whether printing was canceled. |
| Document clipboard | `yy`, `yap`, `yiw` and visual `y` copy rendered sentence, paragraph, word or selected text through the browser clipboard API. They do not send clipboard contents to the server or agent. Annotation-editor `yy` remains line-based. |
| Scene engine | A `scene` fence holds a declarative JavaScript object. `scene.js`, `glyphs.js`, `math-text.js` and `schematic.js` run in the widget sandbox and own layout, routing, symbols, motion, charts, controls and steps. A step zooms the drawing and the plots to an event, which runs on a fixed time grid so that every replay matches the plotted curve; invalid specs name the path and fix on the page. Circuits are drawn as schematics on a grid: loose ends and shorts are rejected on the page, and the figure check reports currents that break Kirchhoff's current law or a transformer's turns ratio. Preferring scenes over hand-written SVG is a prose policy. |
| Mermaid diagrams | A `mermaid` fence or `.mmd` file is drawn in the page by the vendored Mermaid 13.0.0, in the page's theme. Mermaid's strict mode and the page's Content Security Policy block scripts in a diagram. Every node, edge, label and message is an annotation target, anchored to its id in the source, so notes survive label edits; a note on a removed part is marked outdated. The figure check reports syntax errors with their document line, low contrast and crowding. Choosing Mermaid for static structure and scenes for change is a prose policy. |
| Figure check | `presentation.py check` renders each figure in local Playwright/Chromium with all other requests aborted, sweeps scene parameters to their limits and returns errors, warnings and screenshots, one per scene step. `open` runs the same check and refuses a page with errors; warnings are only reported, and a missing renderer skips the check. |
| Mockup capture | `mockup.py render` captures agent-written HTML in local Playwright/Chromium as a PNG, or as a GIF on a virtual clock with scripted keys and clicks. Requests to anything but local files and loopback servers are aborted and reported. The HTML is throwaway and stays outside the repository; the human chooses in the conversation (a prose contract). |
| Presentation images | `presentation` embeds local PNG, GIF and JPEG files by content hash. The server serves only files the document names, checks their type by signature, and re-renders the page when one changes. Remote images are rejected. |
| Fullscreen diagrams | Press `o` on a selected figure to expand it in place over the document; Escape restores its inline view without moving or reloading it. The annotation panel and status line stay usable, so any figure can be annotated in fullscreen. Diagrams also zoom and pan. Widget `postMessage` layout updates toggle `body.fullscreen`, keeping visualization and controls separate. |
| Claim status | Optional `[!verified]`, `[!derived]` and `[!assumed]` badges persist in Markdown and render on the page/PDF. Agents use them selectively for evidence or uncertainty, not page descriptions or instructions (a prose policy). The renderer flags verified claims without a defined attached citation; it does not fact-check them. |
| GitHub credentials | `mcp.json` holds only the endpoint; `skills/github-issue/tests/test_mcp_config.py` rejects credentials in it. Copilot signs in itself. Grok's `.mcp.json` invokes `gh auth token --hostname github.com`; the token is not stored in the package. Regression checks both configurations match apart from the helper. |
| Client neutrality | Skills name capabilities, never a client or its tools; `tests/test_host_neutral.py` enforces it. Client facts live in package-root files and `tests/smoke/<client>.py`. Copilot and Grok are the [supported clients](ARCH.md#design-criteria). CI runs discovery for both; smoke tests do not validate workflows or authentication. |
| Commit provenance | `git-commit` commits with `Generated-by`, `Approved-by` and `Reviewed-by` trailers and does not identify the client. See [commit provenance](ARCH.md#commit-provenance). |
| Diagram maintenance | `tests/test_infrastructure_drawing.py` checks owned skill/MCP node inventory. Humans audit relationship accuracy, design separation, and policy meaning. |

Standalone support skills remain task-triggered, not fabricated dependencies of every workflow skill.
Built-in host tools and stale installed plugin versions are outside this repository's inventory.
`writer` has a standalone comparison helper; do not infer a shared-library dependency from group membership.

## Sources of truth

[Plugin registration](../plugin.json), [MCP configuration](../mcp.json), and [skill contracts](../skills/) define the owned inventory and invocation rules.
Update this drawing in the same change as infrastructure additions, removals, rewiring, or policy-enforcement changes; preserve stable node IDs for review.
