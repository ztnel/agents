# `presentation/lib`

Python 3.11+, standard library except the feedback MCP and PDF renderer. Shared
primitives come from [`../../_lib/skillkit`](../../_lib/README.md).

## `presentation.py <command> <doc.md> …`

Entry point. Prints JSON on stdout; errors use the `skillkit` format and exit
codes (`2` usage, `4` no server for the document).

| Command | Contract |
|---|---|
| `open --model M [--no-browser \| --browser] [--restart]` | Run `check`; on an error return `opened: false` and exit 1, leaving any running server alone. Otherwise start or reuse the server and open a tab on start (`--browser` forces one). If the renderer is unavailable, `check.ok` is `null` with the reason in `skipped`, and the page still opens. `--restart` preserves port and token so tabs reconnect. Credits `M` with changes since the last agent call. Returns `opened`, `url`, `reused`, `pid`, `tab`, `authors`, `check` and `pending` |
| `check [--shots DIR]` | Render and audit every figure without a server; returns `ok`, `next` and `figures` |
| `wait --model M [--timeout S]` | Block 1–300 s; returns `status` (`feedback`, `timeout`, `closed`) and `pending` threads with `context`. Returns `closed` after the session ended even though the server has exited |
| `read` | All threads with `context`, plus `pending` |
| `reply --model M --thread T (--body \| --body-file)` | Append an agent message to a thread |
| `ask --model M (--line N [--end N] [--element L \| --text T] \| --document) (--body \| --body-file)` | Start an agent thread |
| `close` | End the session; waits return `closed` and the server exits |
| `list` | Running sessions |
| `serve` | Internal: the detached server process started by `open` |

State lives in `$XDG_STATE_HOME/demystify/<hash-of-doc-path>/`:
`session.json` (port, token, pid; mode 0600), `threads.json` (conversation,
closed flag and credited authors) and `server.log`.
The legacy directory name preserves conversations from before the skill split.
Session closure signals the end of discussion, never workflow approval.

## `feedback_server.py`

Stdio MCP server `presentation-feedback`, run from the plugin's `.mcp.json` as a
PEP 723 script (`uv run --script`; needs `mcp`). Adds `connect_review(doc)` —
requires a running `presentation.py open <doc>` — to the common tools from
[`skillkit.feedback`](../../_lib/README.md#review-feedback-contract), using the
server's local `/agent/*` routes. `reply` answers the thread's current human
tail. While `wait_for_feedback` blocks, a one-second heartbeat renews a
three-second presence lease; completion clears it. Native waits track the
connection, not an inferred working period. The dot is red otherwise.
Closure is the session's closed flag; it never implies approval.

## `server.py`

`Session` holds the rendered document, threads and agent presence behind one
condition variable. A watcher re-renders on mtime change and relocates anchors.
HTTP routes: `/api/state` (browser long-poll), `/api/comment`, `/api/close`,
`/api/export`, and `/agent/{author,wait,read,post,presence,close}`. All require the
`X-Token` header. `/widget/<hash>` serves a widget's HTML without the token,
under a CSP with `sandbox allow-scripts` and no network sources; comments on a
widget may carry its reported `state` (≤2000 chars of JSON).

## `check_page.py`

`presentation.py open` and `check` render every figure from memory (all other requests are
aborted), collects script errors with document line numbers, runs the scene
engine's `audit()` and flags overlapping, clipped or tiny diagram text. Scenes
and Mermaid diagrams are also captured in fullscreen. It shares Chromium with `export_pdf.py`.

The scene engine lives in `assets/scene.js` (spec validation, layout, routing,
charts, steps, audit) and `assets/glyphs.js` (symbols). A symbol is
`kind: [colour, make(g) => update({ rate, level, on, phase, time })]`; add its
name to `references/scene.md`.
`assets/schematic.js` holds the circuit symbols, joins terminals and wires into
nets, and solves the wire currents from the parts' currents.

`assets/mermaid.min.js` is the unmodified `dist/mermaid.min.js` of `mermaid@13.0.0`
(licence in `mermaid.LICENSE`); only Mermaid frames load it. `assets/mermaid-view.js`
sets the theme and reports syntax errors. HTML labels stay off because
`foreignObject` would taint the canvas the PDF snapshot uses. To upgrade, run
`npm pack mermaid@<version>`, replace both files and run the browser tests.

## `export_pdf.py`

`:w` asks for an absolute PDF path and saves matching `.pdf` and `.md` files.
The browser sends the displayed source and frozen diagram/widget DOM (computed
styles, animated geometry, canvas images and current control values).
SVG shape bounds become explicit user coordinates, retaining CSS geometry
overrides and motion; the snapshot keeps the displayed, zoomed dimensions.
The viewing browser rasterizes SVG (including inside widgets) so another engine
cannot substitute its fonts. The local renderer handles the remaining inert DOM
and builds the PDF. SVG stays interactive on the page; the PDF contains static
images, not animated vectors. Scripts and network requests are disabled.
Existing files require confirmation, and renderer
failures leave them untouched. `:wq` closes only after a successful save.
Install Chromium once:
`uv run --script skills/presentation/lib/export_pdf.py --install`.
The PEP 723 script and lock pin Playwright; ordinary browsing stays stdlib-only.

Run the browser regressions with
`uv run --script skills/presentation/tests/test_browser.py`.
They require Chromium and WebKit:
`uv run --with playwright==1.66.1 python -m playwright install --with-deps chromium webkit`.
They exercise the save dialog, actual PDF/Markdown output, per-shape geometry
and current-frame image comparisons at several zooms and animation phases,
clipboard yanks, claim badges, controls, fixed status placement, cursor motion
preferences and disconnection.
Diagrams and widgets expand in place with `o` when selected.
Escape restores the inline view; iframe controls and animation state survive.
Widgets receive the layout change through `body.fullscreen`.

Profile six chart scenes against a Git revision with
`uv run --script skills/presentation/tests/benchmark_charts.py --baseline-ref HEAD`.
The 346px plots sampled 601 points per redraw before width-based sampling and
243 after; timings vary by machine.

## `document.py`

`render(markdown)` returns the title, HTML and ordered units (source line, kind,
plain text, diagram labels) and widget bodies keyed by content hash. `relocate(anchor, units)` moves an anchor to the
unique exact match of its quoted units or marks it outdated.
`message_html(text)` renders a comment's inline spans, lists, fenced code and
display math; the server adds it to each message as `html`.
Code fences retain `data-lang`; the browser's local Highlight.js bundle colours
both page and comment code, preserving source-line units and selection anchors.
Numeric `[^N]` citations render as links to a generated final Sources section;
`[^N]: …` defines a source. Diagram, widget and math fences accept citations in
their opening info. Badge digits stay outside selectable anchor text. Missing
definitions produce a visible warning entry; duplicate definitions raise
`ValueError`, reported by the server while retaining the last valid revision.
`[!verified]`, `[!derived]` and `[!assumed]` render claim badges outside anchor
text, including on SVG/widget/math fences. Verified claims need a defined
attached citation or show a warning; changing status preserves comment anchors.

## `latex.py`

`to_mathml(source, display=False)` converts a common LaTeX math subset to a
MathML Core `<math>` element, which browsers render and print natively. Unknown
commands become `<merror>`; malformed input never raises.
