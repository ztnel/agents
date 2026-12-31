---
name: mockup
description: "Mock up user-interface designs as still images or animated GIFs, present the options on an annotated page and iterate until the human picks one. Covers a single component, a component integrated into its real surface, and interactions such as key presses, transitions and zooms. Use when the human asks for a mockup, wireframe, design options or a look-and-feel comparison, when an issue says it needs mockups, or before building a visual change whose appearance the human has not agreed. Do not use it for photos or illustrations, or to explain how a system works."
---

# `mockup` — agree on how it looks before building it

Workflow that turns a visual idea into options the human compares, annotates and
chooses. You write each option as one HTML file, `mockup.py` captures it as a PNG or
GIF, and the `presentation` skill shows them.

`$SKILL_DIR` is the directory containing this SKILL.md. Run the script by that
absolute path, directly; it has a shebang, so never prefix `python`.

Run this workflow in the main conversation, never in a sub-agent.

## Workflow

1. **Find the question.** Read the request and the existing interface: its
   stylesheet, components and screenshots. Name the one decision the options settle.
   Ask only if you cannot tell what is being decided.
2. **Write the options** with your session state, outside the repository: one HTML
   file each, 2 to 4 of them, that differ in the idea, not only in a shade. Load the
   project's real stylesheet and assets by absolute `file://` URL, so the mockup
   cannot drift from the product. Use realistic content.
   - *Component*: only the part being decided, with every state that matters
     (selected, noted, disabled) side by side.
   - *Integrated*: the same part inside the real surface at its real size. Always
     include this before the human chooses; a component that looks right alone can
     disappear in place.
   - *Interaction*: anything that moves or answers input is a GIF.
3. **Render** them all in one call; fix every error and warning:
   ```bash
   $SKILL_DIR/lib/mockup.py render <a.html> <b.html> ...
   ```
   View every image. For a GIF, also view its `frames` sheet: a viewer may show only
   the first frame.
4. **Present** them with the `presentation` skill. Write one Markdown page: the
   question, today's behaviour, then for each option a heading (`Option A: …`), the
   returned `markdown` line on its own line, and its main tradeoff in a sentence. End
   with your recommendation and the open questions. End your turn.
5. **Iterate.** The human pastes annotations. Edit the HTML and render again; the open
   page updates by itself. Drop rejected options, and keep each name (`Option B`)
   for the same idea in every round.
6. **Finish** when the human names a choice in the conversation; closing the page is
   not a choice. State the agreed design in words, with the values that matter
   (colours, sizes, durations, easing). Building it is a separate request: mockup code
   is throwaway.

## A mockup file

```html
<!doctype html>
<title>Option A: slide in</title>
<!-- Use the project's styles and delete "standalone": <link rel="stylesheet" href="file:///absolute/path/to/project/style.css"> -->
<script type="application/json" id="mockup">
{ "size": [640, 240], "seconds": 2.5, "standalone": true, "steps": [{ "at": 0.5, "press": "ArrowRight" }, { "at": 1.5, "click": "#close" }] }
</script>
<style>
  body { margin: 0; background: #0d1117; color: #e6edf3; font: 16px system-ui; overflow: hidden; }
  #card { margin: 60px; padding: 24px; background: #161b22; transform: translateX(-120%); transition: transform 600ms cubic-bezier(.4, 0, .2, 1); }
  #card.open { transform: none; }
</style>
<div id="card">Details <button id="close">Close</button></div>
<script>
  addEventListener("keydown", (e) => { if (e.key === "ArrowRight") card.classList.add("open"); });
  document.getElementById("close").onclick = () => card.classList.remove("open");
</script>
```

| Setting | Meaning |
|---|---|
| `size` | Captured `[width, height]` in CSS pixels, default `[960, 600]`. The presentation page shows up to 846 px across at full size |
| `seconds` | Length of the GIF, up to 20. Omit it for a PNG |
| `start` | Seconds to run before the first frame, for content that needs time to draw |
| `steps` | Input at a time: `press` a key, `click` or `hover` a CSS selector. The GIF shows the key and the pointer |
| `scheme` | `"dark"` (default) or `"light"` |
| `standalone` | `true` only when the project has no interface yet. Otherwise a mockup that loads nothing from the project is an error |

`<title>` becomes the caption. Images are written beside the HTML, or in `--out DIR`.

Time is virtual: timers, `requestAnimationFrame`, `performance.now()`, CSS, Web and SVG
animations all advance frame by frame, so slow drawing never drops a frame. Video
does not follow it. Only local files and local servers load; other requests are errors.

GIFs run at 20 frames per second in 255 colours. Prefer flat colours, keep them under
about 12 seconds, and capture one interaction each.
The renderer needs `uv` and Playwright Chromium; a missing one is reported with its install command.
