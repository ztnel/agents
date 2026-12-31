# `presentation/lib`

Python 3.11+, standard library except the figure checker. Shared
primitives come from [`../../_lib/skillkit`](../../_lib/README.md).

## `presentation.py <command> <doc.md> …`

Entry point. Prints JSON on stdout; errors use the `skillkit` format and exit
codes (`2` usage, `4` no server for the document).

| Command | Contract |
|---|---|
| `open --model M [--no-browser \| --browser] [--restart]` | Run `check`; on an error return `opened: false` and exit 1, leaving any running server alone. Otherwise start or reuse the server and open a tab on start (`--browser` forces one). If the renderer is unavailable, `check.ok` is `null` with the reason in `skipped`, and the page still opens. `--restart` preserves port and token so tabs reconnect. Credits `M` with changes since the last `open`. Returns `opened`, `url`, `reused`, `pid`, `tab`, `authors` and `check` |
| `check [--shots DIR]` | Render and audit every figure without a server; returns `ok`, `next` and `figures` |
| `close` | End the session; the server exits |
| `list` | Running sessions |
| `serve` | Internal: the detached server process started by `open` |

State lives in `$XDG_STATE_HOME/demystify/<hash-of-doc-path>/`:
`session.json` (port, token, pid; mode 0600), `annotations.json` (annotations,
closed flag and credited authors) and `server.log`.
Closing a session never means workflow approval.

## `server.py`

`Session` holds the rendered document and annotations behind one condition
variable. A watcher re-renders on mtime change and relocates anchors.
HTTP routes: `/api/state` (browser long-poll), `/api/annotations`, `/api/close`,
and `/agent/{author,close}`. All require the `X-Token` header.
`/widget/<hash>` serves a widget's HTML without the token, under a CSP with
`sandbox allow-scripts` and no network sources.

## Annotations

An annotation is `{id, anchor, note}`: one plain-text note per anchor, with no
replies. `anchor` holds the source lines, their quoted text and, where they apply,
the exact `excerpt`, diagram `element` or widget `state`; `start: 0` is the whole
document.

The page owns annotations. It applies each change at once, then posts
`{changes: [annotation, …]}`; `note: null` deletes. Changes that cannot be stored
stay in the tab and are sent again when the server returns, and the browser warns
before closing a tab that still holds some. The server relocates incoming anchors,
since the document may have changed meanwhile.

`:clip` builds the copied text in the page, in the shape of tuicr's `:clip`, so it
needs no server. No route gives annotations to an agent.

## `check_page.py`

`presentation.py open` and `check` render every figure from memory (all other requests are
aborted), collects script errors with document line numbers, runs the scene
engine's `audit()` and flags overlapping, clipped or tiny diagram text. Scenes
and Mermaid diagrams are also captured in fullscreen.

The scene engine lives in `assets/scene.js` (spec validation, layout, routing,
charts, steps, audit) and `assets/glyphs.js` (symbols). A symbol is
`kind: [colour, make(g) => update({ rate, level, on, phase, time })]`; add its
name to `references/scene.md`.
`assets/schematic.js` holds the circuit symbols, joins terminals and wires into
nets, and solves the wire currents from the parts' currents.

Math in figures goes through `latex.py` `to_text`, which marks subscripts and superscripts with
private-use characters; `assets/math-text.js` draws them in SVG and HTML.

`assets/mermaid.min.js` is the unmodified `dist/mermaid.min.js` of `mermaid@13.0.0`
(licence in `mermaid.LICENSE`); the page loads it only for documents with a Mermaid
diagram and draws in place, not in a frame: Mermaid's `strict` mode and the page's
Content Security Policy both block scripts in a diagram. `assets/mermaid-view.js` sets the theme, returns syntax
errors and names each part from Mermaid's `data-ast` ids (`data-label`), which
annotations use as their anchor. To upgrade, run
`npm pack mermaid@<version>`, replace both files and run the browser tests.

## Printing

`:w` opens the browser's print dialog online or offline. Choose Save as PDF and
enable background graphics. `:wq` also opens the dialog but does not close the
session: browsers cannot distinguish a completed print from cancellation.
Native printing uses the browser's current rendering and settings.

Run the browser regressions with
`uv run --script skills/presentation/tests/test_browser.py`.
They require Chromium and WebKit:
`uv run --with playwright==1.66.1 python -m playwright install --with-deps chromium webkit`.
They exercise native printing, offline behavior, clipboard yanks, claim badges,
controls, fixed status placement, cursor motion preferences and disconnection.
Diagrams and widgets expand in place with `o` when selected.
The figure covers the document but not the annotation panel or status line, so it can
be annotated there. The panel sits beside it, or below it in a narrow portrait window. Escape restores the inline view; iframe controls and animation state survive.
Widgets receive the layout change through `body.fullscreen`. `widget.js` shrinks controls
that overflow and `scene.js` picks the most readable chart arrangement for the window. When
neither keeps text readable, `body.flow` restores the inline layout and scrolls the figure as one page.

Profile six chart scenes against a Git revision with
`uv run --script skills/presentation/tests/benchmark_charts.py --baseline-ref HEAD`.
The 346px plots sampled 601 points per redraw before width-based sampling and
243 after; timings vary by machine.

## Server-free operation

A loaded tab views, animates, annotates, copies and prints without the server.
The server is still needed to load the page, show document edits, keep
annotations across reloads and end the session.

A standalone page would need the assets inlined into one HTML file and
annotations in browser storage. Live updates would be lost: browsers do not
generally let a page watch arbitrary local files without permission;
[file-system APIs](https://developer.mozilla.org/en-US/docs/Web/API/File_System_API)
and [`file:` origins](https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Same-origin_policy#file_origins)
also differ between browsers. This mode is not implemented.

## `document.py`

`render(markdown)` returns the title, HTML and ordered units (source line, kind,
plain text, diagram labels) and widget bodies keyed by content hash. `relocate(anchor, units)` keeps an
anchor whose text is still at its line, moves it to the unique exact match of its
quoted units, or marks it outdated.
Code fences retain `data-lang`; the browser's local Highlight.js bundle colours
it, preserving source-line units and selection anchors.
Numeric `[^N]` citations render as links to a generated final Sources section;
`[^N]: …` defines a source. Diagram, widget and math fences accept citations in
their opening info. Badge digits stay outside selectable anchor text. Missing
definitions produce a visible warning entry; duplicate definitions raise
`ValueError`, reported by the server while retaining the last valid revision.
`[!verified]`, `[!derived]` and `[!assumed]` render claim badges outside anchor
text, including on SVG/widget/math fences. Verified claims need a defined
attached citation or show a warning; changing status preserves anchors.

## `latex.py`

`to_mathml(source, display=False)` converts a common LaTeX math subset to a
MathML Core `<math>` element, which browsers render and print natively. Unknown
commands become `<merror>`; malformed input never raises.
