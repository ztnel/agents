---
name: presentation
description: "Present a Markdown document on a live, read-only local page with anchored comments, agent replies, live updates and PDF export. Supports declarative animated scenes, Mermaid and SVG diagrams, LaTeX math and sandboxed widgets. Use when presenting a document for interactive discussion, including an alignment brief or explainer, or when opening, reading, replying to or waiting for comments on this surface. Content and workflow decisions belong to the invoking agent; closing a page is not approval."
---

# `presentation` — discuss a live document

Owns the presentation surface: a Markdown document the agent writes, served
read-only to the human with line and diagram-element comments.
The invoking agent owns content, sourcing requirements, brevity and workflow
decisions. This skill does not define teaching or development policy.
Closing a page ends discussion; it does not approve implementation, code or
publication.

`$SKILL_DIR` is the directory containing this SKILL.md. Run scripts by that
absolute path, directly; they have shebangs, so never prefix `python`.
The entry point is `$SKILL_DIR/lib/presentation.py` (Python 3.11+,
stdlib only). Every command prints JSON. Pass the same document path to each.

## Workflow

Open once; wait only when the invoking workflow asks for a live loop.

1. **Build** the page: write `<topic>.md` with your session state, outside the
   workspace (see *Authoring*).
2. **Open** it. This one call checks every figure, shows the page and returns
   `pending` comments; do not run `check` or `read` first or after.
   ```bash
   $SKILL_DIR/lib/presentation.py open <doc.md> --model <model-id>
   ```
   - `opened: false` (exit 1): the human cannot see the page yet. Fix every error
     in `check` and run `open` again.
   - `opened: true`: view the screenshots in `check` and fix any warning that is
     not deliberate. The page reloads when you save; run `open` again after
     changing a figure. Later calls reuse the tab; pass `--browser` only if the human closed it.
3. **Answer** the `pending` comments, then return control. The human can wake you
   for more: run `read` then.
   For an explicitly requested live loop, **wait**, passing your model id:
   ```bash
   $SKILL_DIR/lib/presentation.py wait <doc.md> --model <model-id> --timeout 300
   ```
   - `feedback`: answer every entry in `pending`. Each carries `thread`, the
     anchored `context` text and the human's `messages`.
   - `timeout`: no comments yet; return control unless a live loop was requested.
   - `closed`: the human ended the session; stop the loop and summarise.
4. **Reply** in the thread, then revise the document if the explanation was
   unclear or wrong. The page reloads on save; comments follow their text.
   ```bash
   $SKILL_DIR/lib/presentation.py reply <doc.md> --model <model-id> --thread <id> --body "…"
   ```
   Use `--body-file` for long or quoted text. Replies render `**bold**`, `*em*`,
   `` `code` ``, lists, fenced code and `$…$`/`$$…$$` math. Reply before editing so the
   human sees the answer, then say in the reply what you changed.
5. In a requested live loop, wait again.

**MCP feedback (preferred in a live loop).** After `open`, call `connect_review(doc)` on the
`presentation-feedback` MCP server, then `receive_feedback(review_id)`, or
`wait_for_feedback(review_id, author=<model-id>)` for a live loop. Each batch holds ordered
events: answer each non-`superseded` `message` with
`reply(review_id, message_id, message_version, content, author, verdict?, task?)`
(it replies at the thread's current tail; change requests use verdict
`accepted` with a one-line `task` or `declined`; questions and remarks omit the
verdict), skip `withdrawn`, and stop on `closure` —
closure is not approval. Then `acknowledge_feedback(review_id, batch_id)`; an
unacknowledged batch replays, also after a server restart, so never duplicate a
reply. Revise the document as in step 4: presentation work is not batched, so
apply accepted changes immediately.

A server with no tab, bridge or agent request for 15 minutes exits on its own;
threads persist and `open` resumes them. The bridge stops polling at closure.

The green dot means a presentation wait request is active; otherwise it is red.
It does not infer that the agent is working after a request ends, nor monitor
unrelated tools.

Other commands:

| Command | Use |
|---|---|
| `read <doc.md>` | All threads, contexts and pending comments |
| `ask <doc.md> --model M --line N [--end N] [--element L \| --text T] --body …` | Start a thread on lines, a diagram part or exact text on those lines, e.g. a check-for-understanding question |
| `ask <doc.md> --model M --document --body …` | Start a whole-document thread |
| `check <doc.md> [--shots DIR]` | The audit `open` runs, without showing the page |
| `close <doc.md>` | End the session (normally the human does this with `:q`) |
| `list` | Running sessions and their URLs |

Exit code `4` means no server is running for that document: run `open` again.
Reopening resumes saved conversations. After the skill's code changes, `open --restart`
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
the point is how something moves or responds, use a `scene` instead. The diagram
is one cursor stop, commented as a whole. This page is its review surface: do not
open a separate diagram viewer unless the human asks.

### Check the figures

`open` runs each figure at its extremes and returns `errors`, `warnings` and
screenshot paths. Fix the messages, look at the screenshots, and repeat until
`check.ok` is true, also before replying about a changed figure.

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
  No raw HTML or images.
- **Code** fences take a language (`python`, `js`, `bash`, `cpp`, etc.) for local
  syntax highlighting, including in replies. Omitted languages are auto-detected;
  unsupported ones stay plain text.
- **Math** is LaTeX: `$…$` inline, `$$…$$` display (one or more lines) or a
  ```` ```math ```` block. It renders as native MathML. The human can select and
  search inline math; a display equation is one stop, commented as a whole. Common commands work: scripts, `\frac`, `\sqrt`, Greek letters,
  operators, functions, accents, `\mathbf`/`\mathbb`, `\left…\right`, `\text`, and
  `matrix`/`pmatrix`/`cases`/`aligned`. Unknown commands render in red. Write `\$`
  for a literal dollar.
- **SVG diagrams** are fenced ```` ```svg ```` blocks with inline SVG, for static drawings
  whose geometry matters. Set `viewBox`.
  Put `data-label="name"` on each `<g>` the human may want to discuss. The human
  cycles parts with `h`/`l` and can search the diagram's `<text>`; selecting a part's text anchors to that part. A diagram's line for `ask --line` is its opening fence.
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
  Give inputs a `name` or `id`: their current values reach you with the comment.
  A widget is one cursor stop; the human presses `Enter` to interact and `Esc`
  to return. Put the visualization in `.stage`, followed by `.controls`: use
  `.control` for each label, value and slider, and `.control-group` for playback
  buttons. The responsive grid keeps controls separate from the drawing.
  Widget lines must not start with a code fence.
  In fullscreen, `.stage` fills the space beside a `.controls` sidebar, `dm.plot` redraws to fit
  when its host is a direct child of `.stage`, and `.stage > p` prose is hidden;
  widgets can use `body.fullscreen` for additional responsive layout.
- The page is dark. Use the built-in classes instead of hard-coded colours:
  `box` (with optional `accent`, `ok`, `warn`, `alt`), `edge` (optional `accent`),
  `label`, `muted`, `arrow` (for marker paths). Plain `<text>` is already light.
- Rewriting a commented line detaches its thread (shown as *outdated*, still
  readable). Prefer adding clarifying lines over rewording the commented one.

## Gotchas

- **Save.** `:w` opens an app dialog for an absolute PDF path and saves matching
  `.pdf` and `.md` files there. Existing files require confirmation. Export
  freezes displayed SVG, canvas and widget controls before rendering locally;
  animation scripts are never replayed. Canceling or failing `:wq` leaves the
  session open. Saving needs the server and `uv`; install Chromium once with
  `uv run --script $SKILL_DIR/lib/export_pdf.py --install`.

- **Copy.** On the document, `yy` copies the current sentence, `yap` the paragraph,
  `yiw` the inner word, and `y` a visual selection to the system clipboard.
  In a comment editor, `yy` still copies a logical line.

- Existing state directories, browser storage keys, widget message markers and
  the `dm` helper retain their legacy names to preserve saved conversations and
  authored widgets. Use `open --restart` to update an existing tab's assets.

- `--model` must be your real model id. It names you in replies and in the
  authorship watermark on the page, the PDF and the saved Markdown; `open` credits
  you with changes made since the last agent call. Never write or edit the final
  `[//]: # (authors: …)` line yourself.
- `wait` returns pending comments until each thread has an agent reply, so a
  second `wait` without replying returns the same feedback immediately.
- The browser URL contains the session token. Keep it local.
