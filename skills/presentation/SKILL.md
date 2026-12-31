---
name: presentation
description: "Present a Markdown document or a Mermaid .mmd diagram on a live, read-only local page the human annotates and prints to PDF. Supports declarative animated scenes, Mermaid and SVG diagrams annotated part by part, LaTeX math, images, GIFs and sandboxed widgets. Annotations stay with the human until they paste them into the conversation with :clip. Use when presenting a document for discussion, including an alignment brief or explainer, when the human wants to review or comment on a Mermaid diagram, or when the human pastes a '## Presentation:' block of annotations. Content and workflow decisions belong to the invoking agent; closing a page is not approval."
---

# `presentation` — show a document the human annotates

Owns the presentation surface: a Markdown document the agent writes, served
read-only to the human, who annotates lines, text and diagram elements.
The invoking agent owns content, sourcing requirements, brevity and workflow
decisions. This skill does not define teaching or development policy.
Closing a page ends discussion; it does not approve implementation, code or
publication.

`$SKILL_DIR` is the directory containing this SKILL.md. Run scripts by that
absolute path, directly; they have shebangs, so never prefix `python`.
The entry point is `$SKILL_DIR/lib/presentation.py` (Python 3.11+,
stdlib only). Every command prints JSON. Pass the same document path to each.

## Workflow

1. **Build** the page: write `<topic>.md` with your session state, outside the
   workspace (see *Authoring*). To review one existing diagram, open its `.mmd`
   file directly.
2. **Open** it. This one call checks every figure and shows the page; do not run
   `check` first or after.
   ```bash
   $SKILL_DIR/lib/presentation.py open <doc.md> --model <model-id>
   ```
   - `opened: false` (exit 1): the human cannot see the page yet. Fix every error
     in `check` and run `open` again.
   - `opened: true`: view the screenshots in `check` and fix any warning that is
     not deliberate. The page reloads when you save; run `open` again after
     changing a figure. Later calls reuse the tab; pass `--browser` only if the human closed it.
3. **End your turn.** Annotations belong to the human: you cannot read or write
   them, so never poll or wait. The human sends them with `:clip` and a paste:
   ```text
   ## Presentation: /path/to/topic.md
   ...
   1. `topic.md:12` "the selected text" - Why does this overshoot?
   ```
   Line numbers refer to the Markdown source; an entry marked `text since
   changed` quotes text you have already rewritten. `diagram element: node B "Check"`
   names the part by its id in the diagram source: `edge A>B`, `message User>Server#2`
   (the second one), `member Animal#1`.
4. **Respond** in the conversation, in the document, or both. Saving the document
   updates the page, and annotations follow their text. End your turn again.

A server with no tab or request for 15 minutes exits on its own; annotations
persist and `open` resumes them. An open tab keeps annotating, copying and
printing without the server, and stores its changes when the server returns.

Other commands:

| Command | Use |
|---|---|
| `check <doc.md> [--shots DIR]` | The audit `open` runs, without showing the page |
| `close <doc.md>` | End the session (normally the human does this with `:q`) |
| `list` | Running sessions and their URLs |

Exit code `4` means no server is running for that document: run `open` again.
Reopening resumes saved annotations. After the skill's code changes, `open --restart`
reloads the server; the human's tab reconnects, and a page reload picks up new assets.

## Authoring

Write a standalone document, not a chat transcript. Scenes, diagrams, math,
widgets and citations are available, not mandatory.

### Animations: use `scene`

For anything that moves, flows, switches, fills, heats or can be adjusted, write a
```` ```scene Caption ```` block: one JavaScript object naming parts, links and a
small model, or `messages` for ordered events such as a protocol. The engine supplies layout, routing, animated symbols, sliders,
charts, guided steps and fullscreen. **Read `$SKILL_DIR/references/scene.md` before
writing one**, and start from its complete example. Do not hand-write SVG or
animation code for something a scene can show. Draw circuits as schematics (*Circuits* in that file).

### Static structure: use `mermaid`

For structure that does not change, such as a flowchart, state machine, sequence,
class or entity diagram, write a ```` ```mermaid Caption ```` block. The page
applies its own theme, so omit `%%{init}%%`, `style` and `classDef` colours. If
the point is how something moves or responds, use a `scene` instead. The human can
annotate every node, edge, label and message, inline or fullscreen. Keep ids stable
when you revise a diagram: annotations follow the id, not the label.

### Check the figures

`open` runs each figure at its extremes and returns `errors`, `warnings` and
screenshot paths. Fix the messages, look at the screenshots, and repeat until
`check.ok` is true.

### Syntax

- **One sentence per source line.** Each source line is one selectable line on
  the page; paragraphs still render as flowing text.
- **Citations.** Attach `[^1]` to a sentence and define
  `[^1]: [Title](https://…)` on its own line. Reuse numbers. For diagrams,
  widgets and fenced math, put `[^1]` after the opening fence's language/caption.
  Definitions become the final **Sources** section; an optional `## Sources`
  heading is relocated there. Missing definitions are flagged on the page;
  duplicates reject the revision. The invoking agent decides which claims need
  sources; citation rendering does not verify their accuracy.
- **Claim status (optional).** Use badges selectively where evidence or uncertainty
  matters; leave page descriptions, definitions and instructions unclassified.
  Add `[!verified]`, `[!derived]` or `[!assumed]` to a line,
  table cell, list item or SVG/widget/math opening fence. Change the marker
  without rewording the claim; it persists in Markdown and renders as a badge
  on the page and PDF. A verified claim without a defined attached citation is
  flagged. Badges describe the author's assessment, not automatic verification.
- Supported Markdown: headings, paragraphs, `-`/`1.` lists (nestable), `>`
  quotes, tables, fenced code, `**bold**`, `*em*`, `` `code` ``, http(s) links.
  No raw HTML.
- **Images** are local PNG, GIF or JPEG files: `![Caption](file.png)` alone on a line,
  relative to the document, with `<…>` around a path containing spaces. Citations and claim
  badges may follow. An image is one stop, annotated as a whole and zoomable in fullscreen;
  the page updates when the file changes. A missing or remote image rejects the revision.
- **Code** fences take a language (`python`, `js`, `bash`, `cpp`, etc.) for local
  syntax highlighting. Omitted languages are auto-detected;
  unsupported ones stay plain text.
- **Math** is LaTeX: `$…$` inline, `$$…$$` display (one or more lines) or a
  ```` ```math ```` block. It renders as native MathML. The human can select and
  search inline math; a display equation is one stop, annotated as a whole. Common commands work: scripts, `\frac`, `\sqrt`, Greek letters,
  operators, functions, accents, `\mathbf`/`\mathbb`, `\left…\right`, `\text`, and
  `matrix`/`pmatrix`/`cases`/`aligned`. Unknown commands render in red. Write `\$`
  for a literal dollar. `$…$` also works in Mermaid, SVG and scene text, drawn on one line, but never inside other code; quote a Mermaid label that contains brackets.
- **SVG diagrams** are fenced ```` ```svg ```` blocks with inline SVG, for static drawings
  whose geometry matters. Set `viewBox`.
  Put `data-label="name"` on each `<g>` the human may want to discuss. The human
  cycles parts with `h`/`l` and can search the diagram's `<text>`; selecting a part's text anchors to that part.
  Scripts and event handlers are stripped.
- Animate and add interactivity with SMIL (`<animate>`, `<set begin="id.click">`).
  Use ids without `-`, which SMIL parses as a time offset. Animated diagrams get
  a separate Play/Pause and Restart toolbar; reduced-motion users start paused.
  Keep the drawing in a generous `viewBox`, with labels outside motion paths.
  Use widgets for sliders and complex controls instead of crowding them into SVG.
  Press `o` on a selected diagram or widget to expand it; Escape restores the
  inline view without restarting the animation or controls. In VISUAL mode on
  text, `o` still swaps the selection end.
  Page CSS colours `<text>`; override with `style="fill:…"`, not `fill=`.
- **Widgets** are fenced ```` ```widget Caption ```` blocks of HTML, CSS and
  inline `<script>`, for interactions a `scene` cannot express. Each runs in a sandboxed
  frame: no network, no external scripts, no access to the page. Height fits the
  content. Helpers: `dm.plot(el, {x: [lo, hi], y?, series: [{f, color?, label?}],
  xlabel?, ylabel?, marks?})` draws an SVG plot; `dm.state({k: v})` adds values.
  Give inputs a `name` or `id`: their current values are copied with the annotation.
  A widget is one cursor stop; the human presses `Enter` to interact and `Esc`
  to return. Put the visualization in `.stage`, followed by `.controls`: use
  `.control` for each label, value and slider, and `.control-group` for playback
  buttons. The responsive grid keeps controls separate from the drawing.
  Widget lines must not start with a code fence.
  In fullscreen, `.stage` fills the space beside a `.controls` sidebar, `dm.plot` redraws to fit
  when its host is a direct child of `.stage`, and `.stage > p` prose is hidden.
  Controls and drawings shrink to fit the window. If they would be unreadable, `body` also gets
  `flow`: the inline layout returns and the figure scrolls as one page;
  widgets can use `body.fullscreen` for additional responsive layout.
- The page is dark. Use the built-in classes instead of hard-coded colours:
  `box` (with optional `accent`, `ok`, `warn`, `alt`), `edge` (optional `accent`),
  `label`, `muted`, `arrow` (for marker paths). Plain `<text>` is already light.
- Rewriting an annotated line detaches its annotation (shown as *outdated*, still
  readable).

## Gotchas

- **Print.** `:w` opens the browser print dialog, even offline. Choose Save as
  PDF and enable background graphics. `:wq` also prints but leaves the session
  open because browsers cannot report whether printing was canceled; use `:q`
  afterwards. Figure checking still needs Playwright Chromium.

- **Copy.** On the document, `yy` copies the current sentence, `yap` the paragraph,
  `yiw` the inner word, and `y` a visual selection to the system clipboard.
  In an annotation editor, `yy` still copies a logical line.

- State directories, browser storage keys, widget message markers and the `dm`
  helper keep their legacy names, so authored widgets still work. Use
  `open --restart` to update an existing tab's assets.

- `--model` must be your real model id. It credits you in the authorship watermark
  on the page and printed PDF with changes made since the last `open`.
- The browser URL contains the session token. Keep it local.
