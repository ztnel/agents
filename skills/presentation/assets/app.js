// Presentation client: read-only document with vim-style navigation and annotations.
// Mode, pane and visual kind are explicit state, never inferred from focus or selection.

const $ = (id) => document.getElementById(id);
const doc = $("doc");

const token = (() => {
  const match = location.hash.match(/t=([\w-]+)/);
  if (match) {
    sessionStorage.setItem("demystify-token", match[1]);
    history.replaceState(null, "", location.pathname);
  }
  return sessionStorage.getItem("demystify-token") || "";
})();

let state = null;
let version = "";
let html = null;
let units = [];
let cursor = 0;
let col = 0;
let wantCol = 0;
let wantX = null; // sticky screen x for j/k, like Vim's curswant
let whole = false; // j/k landed on a diagram: the cursor covers the whole figure
let visual = null;          // null | "line" | "char"
let frozenRows = null;      // a row selection being commented: fixed while the layout reflows
let vstart = null;          // {i, col} where the visual selection began
let element = -1;
let mode = "NORMAL";        // NORMAL | VISUAL | INSERT | COMMAND | SEARCH
let pane = "doc";           // doc | notes
let panelOpen = false;      // floating annotation panel
let tocOpen = localStorage.getItem("demystify-toc") === "1"; // contents sidebar
let count = "";
let prefix = "";
let active = null;
let compose = null;         // {key, label, id, anchor, note}
let editor = { head: 0, anchor: null, line: false, count: "", prefix: "", column: null };
let pastePending = false;
let commentUndo = [];
let insertBefore = null;
const jumpBack = [];
const jumpForward = [];
let searchTerm = "";
let matches = [];
let reachable = true;
const outbox = new Map();   // id -> annotation the server has not stored yet; note null deletes
let syncing = false;
const drafts = new Map();
let excerptHits = [];       // [{id, range}] for excerpt annotations painted by decorate()
// CSS Custom Highlight API: paints character ranges without touching the DOM.

// -- server ---------------------------------------------------------------
async function api(path, body) {
  const response = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: { "X-Token": token, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || response.statusText);
  return data;
}

async function poll() {
  for (;;) {
    try {
      const next = await api(`/api/state?since=${version}`);
      reachable = true;
      version = next.version;
      if (!next.unchanged) apply(next);
      else showError(state?.error || "");
      sync();
    } catch (exc) {
      reachable = false;
      showError(token ? "Server offline · annotate, :clip and :w still work; keep this tab open."
        : "Missing session token: open the URL printed by presentation.py open.");
      renderStatus();
      await new Promise((resolve) => setTimeout(resolve, 3000));
    }
  }
}

function showError(text) {
  $("error").textContent = text;
  $("error").hidden = !text;
}

// Highlight a complete block so multiline strings/comments retain their grammar.
// Redistribute its tokens into the original source-line units to preserve anchors.
function highlightCode(root) {
  for (const code of root.querySelectorAll("pre > code")) {
    const lang = code.parentElement.dataset.lang;
    if (lang && !hljs.getLanguage(lang)) continue;
    const lines = [...code.children].filter((node) => node.classList.contains("u"));
    const source = lines.length ? lines.map((node) => node.textContent).join("\n") : code.textContent;
    const result = lang ? hljs.highlight(source, { language: lang }) : hljs.highlightAuto(source);
    code.classList.add("hljs");
    const tokens = document.createElement("template");
    tokens.innerHTML = result.value;
    if (!lines.length) { code.replaceChildren(tokens.content); continue; }
    const fragments = lines.map(() => document.createDocumentFragment());
    let row = 0;
    function append(node, parents = []) {
      if (node.nodeType === Node.TEXT_NODE) {
        node.data.split("\n").forEach((text, i) => {
          if (i) row++;
          let host = fragments[row];
          for (const parent of parents) {
            const span = parent.cloneNode(false);
            host.append(span);
            host = span;
          }
          host.append(document.createTextNode(text));
        });
      } else {
        for (const child of node.childNodes) append(child, [...parents, node]);
      }
    }
    for (const node of tokens.content.childNodes) append(node);
    lines.forEach((line, i) => line.replaceChildren(fragments[i]));
  }
}

// -- text model -------------------------------------------------------------
const lineOf = (i) => Number(units[i]?.dataset.line || 0);
const isDiagram = (i) => units[i]?.classList.contains("u-diagram");
const isWidget = (i) => units[i]?.classList.contains("u-widget");
// Display math and widgets are single stops, like an image: no characters.
const isAtomic = (i) => units[i]?.classList.contains("u-math") || isWidget(i);
const lengthOf = (i) => unitIndex(i).text.length;
const clampCol = (i, c) => Math.max(0, Math.min(c, lengthOf(i) - 1));
const charAt = (i, c) => unitIndex(i).text[c] || "";
const pos = () => ({ i: cursor, col });
const before = (a, b) => a.i < b.i || (a.i === b.i && a.col <= b.col);
const SEP = "\n";           // virtual character between units and between diagram labels
let unitCache = new Map();

function indexForLine(line) {
  let best = 0;
  units.forEach((unit, i) => { if (Number(unit.dataset.line) <= line) best = i; });
  return best;
}

// The characters of one unit: its text nodes, or for a diagram the text inside its
// SVG <text> elements, with a separator between labels so words never merge.
function unitIndex(i) {
  if (unitCache.has(i)) return unitCache.get(i);
  const unit = units[i];
  const nodes = [];
  let text = "";
  if (unit && !isAtomic(i)) {
    const diagram = isDiagram(i);
    const walker = document.createTreeWalker(unit, NodeFilter.SHOW_TEXT, diagram
      ? { acceptNode: (n) => (n.parentElement?.closest("text") ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT) }
      : null);
    let label = null;
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (diagram) {
        if (!node.data.trim()) continue;
        const owner = node.parentElement.closest("text");
        if (label && owner !== label) text += SEP;
        label = owner;
      }
      nodes.push({ node, start: text.length });
      text += node.data;
    }
  }
  const index = { text, nodes };
  unitCache.set(i, index);
  return index;
}

// Characters of units i0..i1 joined by separators, with each unit's base offset.
function textIndex(i0, i1) {
  const nodes = [];
  const bases = new Map();
  let text = "";
  for (let i = i0; i <= i1; i++) {
    if (i > i0) text += SEP;
    const one = unitIndex(i);
    bases.set(i, text.length);
    for (const rec of one.nodes) nodes.push({ node: rec.node, start: text.length + rec.start, unit: i, unitStart: rec.start });
    text += one.text;
  }
  return { text, nodes, bases };
}

function locate(index, offset) {
  const { nodes } = index;
  let rec = nodes[0];
  for (const item of nodes) { if (item.start <= offset) rec = item; else break; }
  return rec && { node: rec.node, offset: Math.max(0, Math.min(offset - rec.start, rec.node.data.length)),
    unit: rec.unit, col: rec.unitStart + offset - rec.start };
}

function rangeFor(index, from, to) {
  const a = locate(index, from);
  const b = locate(index, to);
  if (!a || !b) return null;
  const range = new Range();
  range.setStart(a.node, a.offset);
  range.setEnd(b.node, b.offset);
  return range;
}

function span(a, b) {
  const index = textIndex(a.i, b.i);
  return { index, from: index.bases.get(a.i) + a.col, to: Math.min(index.bases.get(b.i) + b.col + 1, index.text.length) };
}

// Inclusive character range between two cursor positions.
function charRange(a, b) {
  const { index, from, to } = span(a, b);
  return from < to ? rangeFor(index, from, to) : null;
}

function selectedText(a, b) {
  const { index, from, to } = span(a, b);
  return index.text.slice(from, to).replace(/\s+/g, " ").trim();
}

// The labelled diagram part that owns the character at (i, c), if any.
function partAt(i, c) {
  if (!isDiagram(i)) return null;
  const rec = locate(unitIndex(i), c);
  return rec?.node.parentElement.closest("[data-label]") || null;
}

// Where an annotation's excerpt sits now: the whitespace-insensitive match nearest its column hint.
function findExcerpt(anchor) {
  const i0 = indexForLine(anchor.start);
  const i1 = indexForLine(anchor.end);
  const index = textIndex(i0, i1);
  const words = anchor.excerpt.split(/\s+/).filter(Boolean).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!words.length) return null;
  let best = null;
  for (const match of index.text.matchAll(new RegExp(words.join("\\s*"), "g"))) {
    if (!best || Math.abs(match.index - (anchor.col || 0)) < Math.abs(best.index - (anchor.col || 0))) best = match;
  }
  if (!best) return null;
  return { range: rangeFor(index, best.index, best.index + best[0].length), start: locate(index, best.index) };
}

// Character marks are boxes drawn over the text from its layout rects. The CSS Custom
// Highlight API would be lighter, but Safari does not reliably paint it.
const LAYERS = ["dm-note", "dm-note-focus", "dm-match", "dm-visual", "dm-cursor"];
const painted = new Map();
let marks = null;

function textRects(range) {
  const root = range.commonAncestorContainer;
  if (root.nodeType === Node.TEXT_NODE) return [...range.getClientRects()].filter((r) => r.width && r.height);
  const rects = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!range.intersectsNode(node)) continue;
    const part = document.createRange();
    part.setStart(node, node === range.startContainer ? range.startOffset : 0);
    part.setEnd(node, node === range.endContainer ? range.endOffset : node.length);
    if (!part.collapsed) rects.push(...[...part.getClientRects()].filter((r) => r.width && r.height));
  }
  return rects;
}

function drawLayer(name) {
  if (!marks) return;
  const layer = marks.querySelector(`[data-layer="${name}"]`);
  const base = doc.getBoundingClientRect();
  const dx = doc.scrollLeft - base.left - doc.clientLeft, dy = doc.scrollTop - base.top - doc.clientTop;
  const figure = expandedDiagram?.figure;
  const view = figure?.getBoundingClientRect();
  const rects = (painted.get(name) || []).filter((range) => !figure || figure.contains(range.startContainer)).flatMap(textRects)
    .filter((r) => !view || (r.left >= view.left && r.right <= view.right && r.top >= view.top && r.bottom <= view.bottom));
  layer.replaceChildren(...rects.map((r) => {
    const box = document.createElement("div");
    box.style.cssText = `left:${r.left + dx}px;top:${r.top + dy}px;width:${r.width}px;height:${r.height}px`;
    return box;
  }));
}

function mountMarks() {
  marks = document.createElement("div");
  marks.id = "marks";
  marks.setAttribute("aria-hidden", "true");
  for (const name of LAYERS) {
    const layer = document.createElement("div");
    layer.dataset.layer = name;
    marks.append(layer);
  }
  doc.append(marks);
}

function paint(name, ranges) {
  painted.set(name, ranges.filter(Boolean));
  drawLayer(name);
}

let relayout = 0;
function redrawMarks() {
  cancelAnimationFrame(relayout);
  relayout = requestAnimationFrame(() => LAYERS.forEach(drawLayer));
}
new ResizeObserver(redrawMarks).observe(doc);
document.fonts?.ready.then(redrawMarks);
doc.addEventListener("transitionend", redrawMarks);

// -- state ----------------------------------------------------------------
// :e reloads the page (fresh assets and document) and lands back on the same spot.
function reloadPage() {
  if (!reachable) { say("server offline: reloading would lose the page", true); return; }
  sessionStorage.setItem("demystify-view", JSON.stringify({ line: lineOf(cursor), col, top: doc.scrollTop }));
  location.reload();
}

function apply(next) {
  const restore = !html && JSON.parse(sessionStorage.getItem("demystify-view") || "null");
  sessionStorage.removeItem("demystify-view");
  const keep = restore || { line: lineOf(cursor), col };
  const keepPart = labelled()[element]?.dataset.label;
  const keepExpanded = expandedDiagram && figureKey(expandedDiagram.figure);
  const keepStart = vstart && { line: lineOf(vstart.i), col: vstart.col };
  state = next;
  if (next.html !== html) {
    closeExpandedDiagram(false);
    if ($("source-inspector").open) $("source-inspector").close();
    jumpBack.length = jumpForward.length = 0;
    html = next.html;
    doc.innerHTML = html;
    highlightCode(doc);
    pairFigures();
    mountDiagramControls();
    mountMarks();
    unitCache = new Map();
    units = [...doc.querySelectorAll(".u")];
    cursor = units.length ? indexForLine(keep.line) : 0;
    col = clampCol(cursor, keep.col);
    if (keepStart) {
      const i = indexForLine(keepStart.line);
      vstart = { i, col: clampCol(i, keepStart.col) };
    }
    element = -1;
    if (keepExpanded) {
      const same = units.filter((unit) => figureKey(unit) === keepExpanded);
      const figure = same.find((unit) => Number(unit.dataset.line) === keep.line) || (same.length === 1 && same[0]);
      if (figure) { cursor = units.indexOf(figure); whole = true; expandDiagram(figure); }
    }
    drawDiagrams(keepPart, restore?.top);
    if (searchTerm) runSearch(searchTerm);
    buildToc();
  }
  document.title = next.title || "presentation";
  $("title").textContent = next.title || "presentation";
  $("authors").hidden = !next.authors?.length;
  $("authors").textContent = next.authors?.length ? `authored by ${next.authors.join(", ")}` : "";
  $("print-authors").hidden = !next.authors?.length;
  $("print-authors").textContent = $("authors").textContent;
  showError(next.error);
  decorate();
  renderAnnotations();
  renderCursor(false);
  if (restore) doc.scrollTop = restore.top;
}

// -- split layout (experimental) ----------------------------------------------
// Group each figure with the prose around it, in source order: the text before it, plus the
// section's closing text for the last figure. The wrappers always exist, so :split and :inline
// only toggle a class and never reload a widget.
function pairFigures() {
  const isFigure = (node) => node.matches("figure.u");
  const sections = [[]];
  for (const node of [...doc.children]) {
    if (node.matches("h1, h2")) sections.push([]);
    sections.at(-1).push(node);
  }
  for (const section of sections) {
    let last = section.findLastIndex(isFigure);
    let group = null;
    section.forEach((node, i) => {
      if (last < 0) return;
      if (!group) {
        group = el("div", "pair");
        node.before(group);
        group.append(el("div", "pair-text"));
      }
      if (isFigure(node)) {
        group.append(node);
        if (i < last) group = null;
        else group.append(el("div", "pair-text"));
      } else group.lastElementChild.append(node);
    });
  }
  figureSizes.disconnect();
  doc.querySelectorAll(".pair > figure").forEach((figure) => figureSizes.observe(figure));
}

// A pinned figure taller than the page scrolls to its end before it sticks.
function pinFigures() {
  for (const figure of doc.querySelectorAll(".pair > figure")) {
    figure.style.setProperty("--pin", `${Math.min(16, doc.clientHeight - figure.offsetHeight - 16)}px`);
  }
}
const figureSizes = new ResizeObserver(() => { pinFigures(); redrawMarks(); });
addEventListener("resize", pinFigures);

function setSplit(on) {
  sessionStorage.setItem("presentation-split", on ? "1" : "0");
  document.body.classList.toggle("split", on);
  pinFigures();
  units[cursor]?.scrollIntoView({ block: "center" });
  redrawMarks();
  say(on && innerWidth < 900 ? "split · window too narrow, showing inline" : on ? "split · :inline returns" : "inline");
}
if (sessionStorage.getItem("presentation-split") === "1") document.body.classList.add("split");

// -- Mermaid -----------------------------------------------------------------
const drawings = new Map(); // source -> its drawing, so a reload does not redraw or flash
let drawRun = 0;
let drawCount = 0;
let mermaidReady = null;

function loadMermaid() {
  const load = (src) => new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = src;
    script.onload = resolve;
    script.onerror = () => reject(new Error("Mermaid could not be loaded"));
    document.head.append(script);
  });
  return mermaidReady ??= load("/mermaid.min.js").then(() => load("/math-text.js")).then(() => load("/mermaid-view.js")).catch((exc) => { mermaidReady = null; throw exc; });
}

async function drawDiagrams(part, top) {
  const run = ++drawRun;
  const seen = new Map();
  const figures = [...doc.querySelectorAll("figure[data-mermaid]")].map((figure) => {
    const source = figure.querySelector(".mermaid-source").textContent;
    const nth = seen.get(source) || 0;
    seen.set(source, nth + 1);
    return { figure, key: `${nth}:${source}` };
  });
  for (const key of drawings.keys()) if (!figures.some((item) => item.key === key)) drawings.delete(key);
  const pending = figures.filter(({ figure, key }) => {
    const svg = drawings.get(key);
    if (!svg) return true;
    figure.querySelector(".mermaid-source").after(svg);
    figure.dataset.mermaid = "ready";
    return false;
  });
  selectPart(part);
  if (!pending.length) return;
  try {
    await loadMermaid();
    for (const { figure, key } of pending) {
      if (run !== drawRun) return;
      const error = await window.drawMermaid(figure, `mermaid-${++drawCount}`);
      if (!error) drawings.set(key, figure.querySelector("svg"));
    }
  } catch (exc) {
    say(exc.message, true);
  }
  if (run !== drawRun) return;
  // The figures grew: refresh everything measured from them and keep the cursor where it was on screen.
  unitCache = new Map();
  if (element < 0) selectPart(part);
  if (searchTerm) runSearch(searchTerm);
  decorate();
  renderAnnotations();
  renderCursor(false);
  if (top !== undefined) doc.scrollTop = top;
  redrawMarks();
}

function selectPart(label) {
  if (label && isDiagram(cursor)) element = labelled().findIndex((node) => node.dataset.label === label);
}

// -- fullscreen ----------------------------------------------------------------
// The figure covers the document, not the annotation panel or status line, so it can be annotated.
const DRAWING = ":scope > :is(svg, img)";
let expandedDiagram = null; // {figure, placeholder, blocked, view: {k, x, y}}

const figureKey = (figure) => `${figure.className.match(/u-\w+/)?.[0]} ${figure.matches("figure") && figure.querySelector("figcaption")?.textContent}`;

function closeExpandedDiagram(focus = true) {
  if (!expandedDiagram) return;
  const { figure, placeholder, blocked } = expandedDiagram;
  expandedDiagram = null;
  figure.removeAttribute("role");
  figure.removeAttribute("aria-label");
  figure.classList.remove("expanded-diagram");
  const svg = figure.querySelector(DRAWING);
  if (svg) svg.style.transform = "";
  placeholder.remove();
  document.body.classList.remove("figure-open");
  blocked.forEach((node) => { node.inert = false; });
  figure.querySelector("iframe")?.contentWindow.postMessage({ demystify: true, type: "layout", expanded: false }, "*");
  if (focus) doc.focus({ preventScroll: true });
  figure.scrollIntoView({ block: "nearest" });
  redrawMarks();
}

function expandDiagram(figure) {
  if (expandedDiagram?.figure === figure) { closeExpandedDiagram(); return; }
  closeExpandedDiagram(false);
  const placeholder = el("div", "diagram-placeholder");
  placeholder.style.height = `${figure.offsetHeight}px`;
  placeholder.style.margin = getComputedStyle(figure).margin;
  figure.before(placeholder);
  const blocked = [];
  const block = (node) => { if (!node.inert) { node.inert = true; blocked.push(node); } };
  for (let node = figure; node !== doc; node = node.parentElement) {
    for (const sibling of node.parentElement.children) if (sibling !== node) block(sibling);
  }
  block($("toc"));
  expandedDiagram = { figure, placeholder, blocked, view: { k: 1, x: 0, y: 0 } };
  figure.classList.add("expanded-diagram");
  figure.setAttribute("role", "region");
  figure.setAttribute("aria-label", figure.querySelector("figcaption")?.textContent || "Fullscreen diagram");
  document.body.classList.add("figure-open");
  figure.querySelector("iframe")?.contentWindow.postMessage({ demystify: true, type: "layout", expanded: true }, "*");
  doc.focus({ preventScroll: true });
  redrawMarks();
}

new ResizeObserver(([entry]) => document.body.style.setProperty("--status-h", `${entry.target.offsetHeight}px`)).observe($("statusline"));

const expandedSvg = () => expandedDiagram?.figure.querySelector(DRAWING);

// The drawing's box before zoom and pan.
function viewBase() {
  const { k, x, y } = expandedDiagram.view;
  const box = expandedSvg().getBoundingClientRect();
  return { left: box.left - x, top: box.top - y, width: box.width / k, height: box.height / k };
}

function setView(k, x, y) {
  const { width, height } = viewBase();
  const keep = 80; // pixels of the drawing that always stay on screen
  x = Math.max(keep - k * width, Math.min(width - keep, x));
  y = Math.max(keep - k * height, Math.min(height - keep, y));
  expandedDiagram.view = { k, x, y };
  expandedSvg().style.transform = k === 1 && !x && !y ? "" : `translate(${x}px, ${y}px) scale(${k})`;
  redrawMarks();
}

function panView(dx, dy) {
  const { k, x, y } = expandedDiagram.view;
  setView(k, x + dx, y + dy);
}

function zoomView(factor, at) {
  const { k, x, y } = expandedDiagram.view;
  const base = viewBase();
  const next = Math.max(0.5, Math.min(8, k * factor));
  at ??= partPoint(labelled()[element]) || { x: base.left + base.width / 2, y: base.top + base.height / 2 };
  const px = at.x - base.left, py = at.y - base.top;
  setView(next, px - (next / k) * (px - x), py - (next / k) * (py - y));
}

function bounds(nodes) {
  const boxes = nodes.map((node) => node.getBoundingClientRect()).filter((box) => box.width || box.height);
  if (!boxes.length) return null;
  const left = Math.min(...boxes.map((b) => b.left)), top = Math.min(...boxes.map((b) => b.top));
  return { left, top, right: Math.max(...boxes.map((b) => b.right)), bottom: Math.max(...boxes.map((b) => b.bottom)) };
}

// Where a part reads as being: its text, or its shape when it has none.
function partPoint(part) {
  if (!part) return null;
  const nodes = partNodes(cursor, part.dataset.label);
  const text = nodes.map((node) => (node.matches("text") ? node : node.querySelector("text"))).find((node) => node?.textContent.trim());
  const box = bounds(text ? [text] : nodes);
  return box && { x: (box.left + box.right) / 2, y: (box.top + box.bottom) / 2 };
}

// Keeps the cursor, or the selected part of a diagram, on screen.
function reveal() {
  const part = labelled()[element];
  if (!expandedDiagram) {
    if (part && whole) part.scrollIntoView({ block: "nearest" });
    else units[cursor]?.scrollIntoView({ block: "nearest" });
    return;
  }
  const at = part && expandedSvg() && partPoint(part);
  if (!at) return;
  const base = viewBase(), box = bounds(partNodes(cursor, part.dataset.label)), margin = 40;
  // The whole part when it fits, otherwise the point where it reads.
  const shift = (low, high, point, start, size) => {
    if (high - low > size - 2 * margin) low = high = point;
    return Math.max(0, start + margin - low) - Math.max(0, high - (start + size - margin));
  };
  const dx = shift(box.left, box.right, at.x, base.left, base.width);
  const dy = shift(box.top, box.bottom, at.y, base.top, base.height);
  if (expandedDiagram.view.k > 1 && (dx || dy)) panView(dx, dy);
}

// Selects the closest part in a direction, or pans a drawing that names no parts.
function moveToward(dx, dy) {
  const parts = labelled();
  if (!parts.length) { panView(-60 * dx, -60 * dy); return; }
  const from = partPoint(parts[element]);
  let best = from ? null : { i: 0 };
  if (from) {
    parts.forEach((part, i) => {
      const to = i !== element && partPoint(part);
      if (!to) return;
      const along = (to.x - from.x) * dx + (to.y - from.y) * dy;
      const across = Math.abs((to.x - from.x) * dy) + Math.abs((to.y - from.y) * dx);
      const score = along + 2 * across;
      if (along > 2 && (!best || score < best.score)) best = { i, score };
    });
  }
  if (!best) return;
  whole = true;
  col = 0;
  element = best.i;
  renderCursor();
}

const VIEW_KEYS = {
  h: () => moveToward(-1, 0), ArrowLeft: () => moveToward(-1, 0), l: () => moveToward(1, 0), ArrowRight: () => moveToward(1, 0),
  k: () => moveToward(0, -1), ArrowUp: () => moveToward(0, -1), j: () => moveToward(0, 1), ArrowDown: () => moveToward(0, 1),
  w: () => cycleElement(1), b: () => cycleElement(-1),
  "+": () => zoomView(1.25), "=": () => zoomView(1.25), "-": () => zoomView(0.8), 0: () => setView(1, 0, 0),
};
const PAGE_KEYS = ["c", "C", "i", "d", "m", "M", "n", "N", "K", "o", "Enter", ":", "/", "?", "Escape"];

// Keys while a figure is fullscreen; returns true when the page's own handling should follow.
function expandedKey(event) {
  if (event.metaKey || event.ctrlKey || event.altKey) return false;
  const { figure } = expandedDiagram;
  const { key } = event;
  const controls = [...figure.querySelectorAll("button, iframe")];
  if (key === "Tab" && controls.length && !panelOpen) {
    event.preventDefault();
    const at = controls.indexOf(document.activeElement);
    const next = controls[at < 0 ? (event.shiftKey ? controls.length - 1 : 0)
      : (at + (event.shiftKey ? -1 : 1) + controls.length) % controls.length];
    next.focus();
    if (next.tagName === "IFRAME") next.contentWindow.postMessage({ demystify: true, type: "focus", last: event.shiftKey }, "*");
    return false;
  }
  if (key === "f") { event.preventDefault(); closeExpandedDiagram(); return false; }
  if (key === "Tab" || pane === "notes" || prefix || PAGE_KEYS.includes(key)) return true;
  if (key.length > 1 && !key.startsWith("Arrow")) return false;
  event.preventDefault();
  if (expandedSvg()) VIEW_KEYS[key]?.();
  return false;
}

doc.addEventListener("wheel", (event) => {
  if (!expandedSvg()) return;
  event.preventDefault();
  if (event.ctrlKey || event.metaKey) zoomView(Math.exp(-event.deltaY / 200), { x: event.clientX, y: event.clientY });
  else panView(-event.deltaX, -event.deltaY);
}, { passive: false });

let drag = null; // {x, y, moved}
doc.addEventListener("pointerdown", (event) => {
  drag = expandedSvg()?.contains(event.target) && event.button === 0 && !event.shiftKey ? { x: event.clientX, y: event.clientY, moved: false } : null;
});
addEventListener("pointermove", (event) => {
  if (!drag || !event.buttons || !expandedSvg()) return;
  const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
  if (!drag.moved && Math.hypot(dx, dy) < 5) return;
  drag = { x: event.clientX, y: event.clientY, moved: true };
  panView(dx, dy);
});

function mountDiagramControls() {
  for (const svg of doc.querySelectorAll(".u-diagram > svg")) {
    if (!svg.querySelector("animate, animateMotion, animateTransform, set")) continue;
    const controls = el("div", "diagram-controls");
    controls.setAttribute("role", "group");
    controls.setAttribute("aria-label", "Animation playback");
    const toggle = el("button", "", "Pause");
    const restart = el("button", "", "Restart");
    toggle.type = restart.type = "button";
    function sync() {
      const paused = svg.animationsPaused();
      toggle.textContent = paused ? "Play" : "Pause";
      toggle.setAttribute("aria-pressed", String(!paused));
    }
    toggle.onclick = () => {
      if (svg.animationsPaused()) svg.unpauseAnimations(); else svg.pauseAnimations();
      sync();
    };
    restart.onclick = () => { svg.setCurrentTime(0); sync(); };
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) svg.pauseAnimations();
    controls.append(toggle, restart);
    svg.after(controls);
    sync();
  }
}

// -- annotations ------------------------------------------------------------
// The page owns annotations so they work without the server, which only stores
// them across reloads and moves them when the document changes.
function annotations() {
  const rank = (a) => (a.anchor.start === 0 ? -1 : a.anchor.outdated ? 1e9 : a.anchor.start);
  return [...(state?.annotations || []).filter((a) => !outbox.has(a.id)), ...outbox.values()]
    .filter((a) => a.note).map(checkPart).sort((a, b) => rank(a) - rank(b));
}

// Only the page knows a Mermaid diagram's parts, so it decides whether an annotated one is gone.
function checkPart(annotation) {
  const { anchor } = annotation;
  if (!anchor.element || anchor.outdated) return annotation;
  const i = units.findIndex((unit) => Number(unit.dataset.line) === anchor.start);
  if (units[i]?.dataset.mermaid !== "ready" || partNodes(i, anchor.element).length) return annotation;
  return { ...annotation, anchor: { ...anchor, outdated: true } };
}

const placed = (annotation) => annotation.anchor.start > 0 && !annotation.anchor.outdated;

function annotationsAt(line) {
  return annotations().filter((a) => placed(a) && a.anchor.start <= line && line <= a.anchor.end);
}

function change(entries) {
  for (const entry of entries) outbox.set(entry.id, entry);
  decorate();
  renderAnnotations();
  return sync();
}

async function sync() {
  if (syncing || !outbox.size || state?.closed) return;
  syncing = true;
  const batch = [...outbox.values()];
  let stored = false;
  try {
    const result = await api("/api/annotations", { changes: batch });
    for (const entry of batch) if (outbox.get(entry.id) === entry) outbox.delete(entry.id);
    if (result.version >= version) state.annotations = result.annotations;
    stored = true;
  } catch (exc) {
    if (reachable) say(`not stored, kept in this tab: ${exc.message}`, true);
  }
  syncing = false;
  if (stored && outbox.size) await sync();
}

function decorate() {
  for (const unit of units) unit.classList.remove("has-note", "focus-note");
  for (const node of doc.querySelectorAll(".noted")) node.classList.remove("noted", "focus-noted");
  const hits = { all: [], focus: [] };
  excerptHits = [];
  for (const { id, anchor } of annotations().filter(placed)) {
    const found = anchor.excerpt ? findExcerpt(anchor) : null;
    if (found) {
      excerptHits.push({ id, range: found.range });
      hits.all.push(found.range);
      if (id === active) hits.focus.push(found.range);
      continue;
    }
    const parts = anchor.element ? partNodes(indexForLine(anchor.start), anchor.element) : [];
    for (const node of parts) {
      node.classList.add("noted");
      if (id === active) node.classList.add("focus-noted");
    }
    if (parts.length) continue;
    for (const unit of units.filter((u) => anchor.start <= +u.dataset.line && +u.dataset.line <= anchor.end)) {
      unit.classList.add("has-note");
      if (id === active) unit.classList.add("focus-note");
    }
  }
  paint("dm-note", hits.all);
  paint("dm-note-focus", hits.focus);
}

// -- annotation panel -----------------------------------------------------
function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

function shorten(text, max = 40) {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

const partName = ({ element, title }) => (title ? `${element} “${shorten(title)}”` : element);

function where(anchor) {
  if (!anchor.start) return "whole document";
  const lines = anchor.start === anchor.end ? `L${anchor.start}` : `L${anchor.start}–${anchor.end}`;
  return (anchor.outdated ? `outdated · was ${lines}` : lines)
    + (anchor.element ? ` · ${partName(anchor)}` : "")
    + (anchor.excerpt ? ` · “${shorten(anchor.excerpt)}”` : "")
    + (anchor.state ? ` · ${shorten(Object.entries(anchor.state).map(([k, v]) => `${k}=${v}`).join(", "))}` : "");
}

function renderAnnotations() {
  const composer = $("composer");
  const input = $("composer-input");
  const focused = document.activeElement === input;
  const caret = [input.selectionStart, input.selectionEnd];
  const list = $("annotations");
  // Keep the composer connected while its containing card/list is rebuilt.
  if (list.contains(composer)) document.body.append(composer);
  list.replaceChildren();
  const all = annotations();
  for (const annotation of all) {
    const { id, anchor, note } = annotation;
    const card = el("section", "annotation");
    card.dataset.annotation = id;
    if (anchor.outdated) card.classList.add("outdated");
    if (id === active) card.classList.add("active");
    card.append(el("div", "where", where({ ...anchor, excerpt: undefined })));
    const quoted = anchor.excerpt || anchor.quote?.join("\n");
    if (quoted) card.append(el("div", anchor.excerpt ? "quote excerpt" : "quote", quoted));
    if (compose?.id !== id) card.append(el("div", "note", note));
    card.onclick = (event) => {
      if (event.target.closest("#composer")) return;
      activate(id);
      jumpToAnnotation(annotation);
    };
    list.append(card);
  }
  $("empty").hidden = all.length > 0 || !!compose;
  $("annotations-button").textContent = `${all.length} annotation${all.length === 1 ? "" : "s"}`;
  composer.hidden = !compose;
  if (compose) {
    $("composer-target").textContent = compose.label;
    const host = list.querySelector(`[data-annotation="${compose.id}"]`);
    if (host) host.append(composer); else list.prepend(composer);
    if (focused) { input.focus({ preventScroll: true }); input.setSelectionRange(...caret); }
  } else {
    document.body.append(composer);
  }
}

// -- contents sidebar ---------------------------------------------------------
function buildToc() {
  const list = $("toc-list");
  list.replaceChildren(...units.flatMap((unit, i) => {
    if (!unit.classList.contains("u-heading")) return [];
    const item = document.createElement("li");
    item.className = unit.tagName.toLowerCase();
    item.textContent = unit.textContent.trim();
    item.dataset.unit = i;
    item.addEventListener("click", () => { pane = "doc"; endVisual(); moveTo(i, 0); unit.scrollIntoView({ block: "start" }); });
    return [item];
  }));
}

function setToc(open) {
  tocOpen = open;
  localStorage.setItem("demystify-toc", open ? "1" : "0");
  $("toc").hidden = !open;
  document.body.classList.toggle("toc-open", open);
  markToc();
}

// Highlight the section holding the cursor.
function markToc() {
  if (!tocOpen) return;
  let current = null;
  for (const item of $("toc-list").children) {
    item.classList.remove("current");
    if (Number(item.dataset.unit) <= cursor) current = item;
  }
  current?.classList.add("current");
  current?.scrollIntoView({ block: "nearest" });
}

function setPanel(open) {
  panelOpen = open;
  $("panel").hidden = !open;
  document.body.classList.toggle("panel-open", open);
  if (!open) pane = "doc";
  reveal();
  renderStatus();
}

function activate(id, scroll = true) {
  active = id;
  if (id && !panelOpen) setPanel(true);
  decorate();
  for (const card of document.querySelectorAll(".annotation")) {
    card.classList.toggle("active", card.dataset.annotation === id);
    if (scroll && card.dataset.annotation === id) card.scrollIntoView({ block: "nearest" });
  }
}

function jumpToAnnotation(annotation) {
  const { anchor } = annotation;
  if (!placed(annotation)) return;
  endVisual();
  const found = anchor.excerpt ? findExcerpt(anchor) : null;
  if (found) moveTo(found.start.unit, found.start.col, true, true);
  else {
    setCursor(indexForLine(anchor.start), !anchor.element);
    if (!anchor.element) return;
    selectPart(anchor.element);
    renderCursor();
  }
}

// -- cursor ---------------------------------------------------------------
// The named parts of a diagram, each by its first element; one part may be drawn as several.
function labelled(i = cursor) {
  if (!isDiagram(i)) return [];
  const first = new Map();
  for (const node of units[i].querySelectorAll("[data-label]")) if (!first.has(node.dataset.label)) first.set(node.dataset.label, node);
  return [...first.values()];
}

const partNodes = (i, label) => (isDiagram(i)
  ? [...units[i].querySelectorAll("[data-label]")].filter((node) => node.dataset.label === label) : []);
const partIndex = (part, i = cursor) => (part ? labelled(i).findIndex((node) => node.dataset.label === part.dataset.label) : -1);

// A diagram is one stop with its parts cycled by h/l; only search and annotation
// jumps (chars) land on a character inside its text.
function setCursor(i, scroll = true, chars = false) {
  if (!units.length) return;
  const next = Math.max(0, Math.min(units.length - 1, i));
  wantX = null;
  if (next !== cursor) element = -1;
  cursor = next;
  whole = isDiagram(cursor) && !chars;
  col = whole ? 0 : clampCol(cursor, wantCol);
  if (charAt(cursor, col) === SEP) col--;
  if (!whole && lengthOf(cursor)) element = partIndex(partAt(cursor, col));
  renderCursor(scroll);
}

function moveTo(i, c, scroll = true, chars = false) {
  wantCol = c;
  wantX = null;
  setCursor(i, scroll, chars);
}

function endVisual() {
  visual = null;
  frozenRows = null;
  vstart = null;
  if (mode === "VISUAL") mode = "NORMAL";
}

// VISUAL LINE spans whole screen rows; a unit without rows (diagram, display
// math, widget) is selected whole.
function selection() {
  if (visual === "line" && frozenRows) return frozenRows;
  const [a, b] = before(vstart, pos()) ? [vstart, pos()] : [pos(), vstart];
  return visual === "line" ? { a: rowEdge(a, false), b: rowEdge(b, true) } : { a, b };
}

function rowEdge(p, end) {
  const row = rowsOf(p.i).find((r) => r.some((box) => box.i === p.i && box.c === p.col));
  if (!row) return { i: p.i, col: end ? Math.max(0, lengthOf(p.i) - 1) : 0 };
  const box = end ? row.at(-1) : row[0];
  return { i: box.i, col: box.c };
}

const hasRows = (i) => !isDiagram(i) && !isAtomic(i) && lengthOf(i) > 0;

// Character ranges for a row selection, split around units selected whole.
function rowRanges(a, b) {
  const ranges = [];
  let from = null;
  for (let i = a.i; i <= b.i; i++) {
    if (!hasRows(i)) { units[i].classList.add("visual"); continue; }
    from ??= i === a.i ? a : { i, col: 0 };
    if (i === b.i || !hasRows(i + 1)) {
      ranges.push(charRange(from, i === b.i ? b : { i, col: lengthOf(i) - 1 }));
      from = null;
    }
  }
  return ranges.filter(Boolean);
}

// How each shape and text of the selected part is painted; see style.css.
const PICKED = ["pick-fill", "pick-ring", "pick-line", "pick-ink", "pick-word", "pick-glow"];
const visible = (paint) => paint !== "none" && !/^rgba\(.*, 0\)$/.test(paint);

// A block with its own text is filled and its text turns dark. A shape that holds other parts, or
// whose text is not its own, keeps a dark fill so that everything on it stays readable. A line thickens.
function highlight(nodes) {
  const svg = nodes[0].closest("svg"), inside = (selector) => nodes.flatMap((node) => [node, ...node.querySelectorAll("*")])
    .filter((node) => node.matches(selector) && !node.closest("defs, marker, .hit"));
  for (const node of nodes) node.classList.add("element");
  const bodies = [], lines = [];
  for (const node of inside("rect, circle, ellipse, polygon, polyline, path, line")) {
    const style = getComputedStyle(node), box = node.getBoundingClientRect();
    if (node.localName !== "line" && visible(style.fill)) bodies.push({ node, box, area: box.width * box.height });
    else if (visible(style.stroke)) lines.push(node);
  }
  const over = (box, node) => {
    const b = node.getBoundingClientRect(), x = b.x + b.width / 2, y = b.y + b.height / 2;
    return b.width > 0 && x > box.left && x < box.right && y > box.top && y < box.bottom;
  };
  const holds = (a, b) => b.width + b.height > 0 && b.width * b.height < a.width * a.height * 0.95
    && b.left >= a.left - 2 && b.right <= a.right + 2 && b.top >= a.top - 2 && b.bottom <= a.bottom + 2;
  const words = inside("text"), main = bodies.sort((a, b) => b.area - a.area)[0];
  const other = main && [...svg.querySelectorAll("[data-label]")].some((node) => holds(main.box, node.getBoundingClientRect())
    && !node.closest(".hit") && !nodes.some((own) => own.contains(node) || node.contains(own)));
  const filled = main && !other && words.some((word) => over(main.box, word));
  const solid = filled ? bodies.filter((body) => body === main || words.some((word) => over(body.box, word))) : [];
  for (const { node } of solid) node.classList.add("pick-fill");
  if (main && !filled) main.node.classList.add("pick-ring");
  // An arrow runs outside its label; the rules inside a block belong to the block.
  for (const node of lines) {
    const within = main && holds(main.box, node.getBoundingClientRect());
    if (!within) node.classList.add("pick-line");
  }
  for (const word of words) word.classList.add(solid.some(({ box }) => over(box, word)) ? "pick-ink" : main && !filled ? "pick-glow" : "pick-word");
  if (!main && !lines.length && !words.length) for (const node of nodes) node.classList.add("pick-glow");
}

function renderCursor(scroll = true) {
  for (const node of doc.querySelectorAll(".cursor, .visual, .element")) node.classList.remove("cursor", "visual", "element", "no-char");
  for (const node of doc.querySelectorAll(PICKED.map((name) => `.${name}`).join())) node.classList.remove(...PICKED);
  const unit = units[cursor];
  if (expandedDiagram && expandedDiagram.figure !== unit) closeExpandedDiagram(false);
  let selected = [];
  if (unit) {
    unit.classList.add("cursor");
    if (whole || !lengthOf(cursor)) unit.classList.add("no-char");
    if (visual) {
      const { a, b } = selection();
      if (visual === "line") selected = rowRanges(a, b);
      if (visual === "char") selected = [charRange(a, b)];
    }
    const part = labelled()[element];
    if (part) highlight(partNodes(cursor, part.dataset.label));
    if (scroll) reveal();
  }
  paint("dm-visual", selected);
  paint("dm-cursor", unit && !whole && lengthOf(cursor) ? [charRange(pos(), pos())] : []);
  markToc();
  renderStatus();
}

function renderStatus() {
  const editing = compose && document.activeElement === $("composer-input");
  const shown = state?.closed && mode === "NORMAL" ? "CLOSED"
    : editing && editor.anchor !== null ? (editor.line ? "VISUAL LINE" : "VISUAL")
    : mode === "VISUAL" ? (visual === "line" ? "VISUAL LINE" : "VISUAL") : mode;
  $("mode").textContent = shown;
  $("mode").className = { VISUAL: "visual", "VISUAL LINE": "visual", INSERT: "insert", COMMAND: "command", SEARCH: "command", CLOSED: "closed" }[shown] || "";
  $("pane").textContent = editing ? "NOTE" : pane === "doc" ? "DOC" : "NOTES";
  document.body.classList.toggle("pane-notes", pane === "notes");
  $("keys").textContent = editing ? editor.count + editor.prefix : count + prefix;
  const part = labelled()[element]?.dataset;
  const label = part && partName({ element: part.label, title: part.text });
  $("position").textContent = units.length
    ? `Ln ${lineOf(cursor)}:${col + 1}${label ? ` · ${label}` : ""} · ${cursor + 1}/${units.length}` : "";
}

function say(text, error = false) {
  $("message").textContent = text;
  $("message").classList.toggle("error", error);
}

function pageMove(fraction) {
  const rect = units[cursor].getBoundingClientRect();
  const target = rect.top + fraction * doc.clientHeight;
  let best = cursor;
  if (fraction > 0) {
    for (let i = cursor + 1; i < units.length; i++) { best = i; if (units[i].getBoundingClientRect().top >= target) break; }
  } else {
    for (let i = cursor - 1; i >= 0; i--) { best = i; if (units[i].getBoundingClientRect().top <= target) break; }
  }
  doc.scrollBy(0, fraction * doc.clientHeight);
  setCursor(best, false);
  units[cursor].scrollIntoView({ block: "nearest" });
}

function heading(direction, times) {
  let i = cursor;
  for (let n = 0; n < times; n++) {
    let j = i + direction;
    while (j >= 0 && j < units.length && !units[j].classList.contains("u-heading")) j += direction;
    if (j < 0 || j >= units.length) break;
    i = j;
  }
  moveTo(i, 0);
}

// -- character motions ------------------------------------------------------
function words(i) {
  if (isDiagram(i) || !lengthOf(i)) return [{ start: 0, end: 1 }];
  return [...unitIndex(i).text.matchAll(/\w+|[^\w\s]+/g)].map((m) => ({ start: m.index, end: m.index + m[0].length }));
}

// w, b and e cross line boundaries like vim; a diagram counts as one word.
function wordMotion(kind, times) {
  let i = cursor;
  let c = col;
  for (let n = 0; n < times; n++) {
    let found = null;
    for (let j = i; j >= 0 && j < units.length && !found; j += kind === "b" ? -1 : 1) {
      const list = words(j);
      if (kind === "w") found = list.find((w) => j > i || w.start > c);
      else if (kind === "e") found = list.find((w) => j > i || w.end - 1 > c);
      else found = [...list].reverse().find((w) => j < i || w.start < c);
      if (found) { i = j; c = kind === "e" ? found.end - 1 : found.start; }
    }
    if (!found) break;
  }
  moveTo(i, c);
}

// Units laid out together: the sentences of one paragraph flow into shared screen rows.
function blockOf(i) {
  const parent = units[i].parentElement;
  if (parent.tagName !== "P") return [i, i];
  let a = i, b = i;
  while (units[a - 1]?.parentElement === parent) a--;
  while (units[b + 1]?.parentElement === parent) b++;
  return [a, b];
}

function charBoxes(i) {
  const index = unitIndex(i);
  const boxes = [];
  for (let c = 0; c < index.text.length; c++) {
    if (index.text[c] === SEP) continue;
    const rect = [...(rangeFor(index, c, c + 1)?.getClientRects() || [])].find((r) => r.height);
    if (rect) boxes.push({ i, c, x: rect.left + rect.width / 2, top: rect.top, bottom: rect.bottom });
  }
  return boxes;
}

function newRow(box) {
  return Object.assign([box], { bottom: box.bottom });
}

// Screen rows of the block holding unit i, each a list of character boxes.
// Text wraps in reading order; diagrams and display math are single stops.
function rowsOf(i) {
  if (isDiagram(i) || isAtomic(i)) return [];
  const rows = [];
  const [a, b] = blockOf(i);
  for (let u = a; u <= b; u++) {
    for (const box of charBoxes(u)) {
      const row = rows.at(-1);
      // A wrapped row starts fully below the current one; scripts and fractions overlap it.
      if (row && box.top < row.bottom - 2) { row.push(box); row.bottom = Math.max(row.bottom, box.bottom); }
      else rows.push(newRow(box));
    }
  }
  return rows;
}

function vertical(delta) {
  if (!units.length) return;
  const step = Math.sign(delta);
  let i = cursor;
  let rows = rowsOf(i);
  let r = rows.findIndex((row) => row.some((box) => box.i === cursor && box.c === col));
  if (wantX === null && r >= 0) wantX = rows[r].find((box) => box.i === cursor && box.c === col).x;
  for (let n = Math.abs(delta); n > 0; n--) {
    if (r >= 0 && rows[r + step]) { r += step; continue; }
    const [a, b] = rows.length ? [Math.min(...rows.flat().map((x) => x.i)), Math.max(...rows.flat().map((x) => x.i))] : [i, i];
    const next = step > 0 ? Math.max(b, i) + 1 : Math.min(a, i) - 1;
    if (!units[next]) break;
    i = next;
    rows = rowsOf(i);
    r = rows.length ? (step > 0 ? 0 : rows.length - 1) : -1;
  }
  let c = 0;
  if (r >= 0) {
    const target = wantX === null ? rows[r][0]
      : rows[r].reduce((best, box) => (Math.abs(box.x - wantX) < Math.abs(best.x - wantX) ? box : best));
    i = target.i;
    c = target.c;
  }
  if (i !== cursor) element = -1;
  cursor = i;
  wantCol = col = c;
  whole = isDiagram(i);
  element = !whole && lengthOf(cursor) ? partIndex(partAt(cursor, col)) : -1;
  renderCursor();
}

function horizontal(delta) {
  if (isDiagram(cursor)) { cycleElement(Math.sign(delta)); return; }
  const step = Math.sign(delta);
  const [first, last] = blockOf(cursor);
  let i = cursor;
  let c = col;
  for (let n = Math.abs(delta); n > 0; n--) {
    let next = c + step;
    while (charAt(i, next) === SEP) next += step;
    if (next < 0 || next >= lengthOf(i)) {
      // Sentences of one paragraph flow together, so h/l continue into the neighbour.
      const j = i + step;
      if (j < first || j > last || !lengthOf(j)) break;
      i = j;
      next = step > 0 ? 0 : lengthOf(j) - 1;
    }
    c = next;
  }
  moveTo(i, c, false);
}

function lineEdge(kind) {
  if (isDiagram(cursor)) return;
  const text = unitIndex(cursor).text;
  if (kind === "$") { moveTo(cursor, Infinity, false); return; }
  moveTo(cursor, kind === "^" ? Math.max(0, text.search(/\S/)) : 0, false);
}

// -- comments ---------------------------------------------------------------
const newId = () => [...crypto.getRandomValues(new Uint8Array(6))].map((b) => b.toString(16).padStart(2, "0")).join("");

function startAnnotation(whole = false) {
  let anchor = { start: 0, end: 0, quote: [] };
  if (!whole) {
    if (!units.length) return;
    const { a, b } = visual ? selection() : { a: pos(), b: pos() };
    if (visual === "line") frozenRows = { a, b };
    const start = lineOf(a.i), end = lineOf(b.i);
    anchor = { start, end, quote: state.units.filter((u) => start <= u.line && u.line <= end).map((u) => u.text) };
    const partial = visual === "line" && hasRows(a.i) && hasRows(b.i)
      && (a.col > 0 || b.col < lengthOf(b.i) - 1);
    if (visual === "char" || partial) {
      anchor.excerpt = selectedText(a, b);
      anchor.col = a.col;
      if (!anchor.excerpt) { say("selection has no text", true); return; }
      const part = partAt(a.i, a.col);
      if (part && a.i === b.i && part === partAt(b.i, b.col)) anchor.element = part.dataset.label;
    } else if (a.i === b.i && labelled(a.i)[element]) {
      const { label, text } = labelled(a.i)[element].dataset;
      anchor.element = label;
      if (text) anchor.title = text; // the name survives edits to the text, so keep what was read
    }
    const values = a.i === b.i && isWidget(a.i) && widgetState.get(units[a.i].querySelector("iframe"));
    if (values && Object.keys(values).length) anchor.state = values;
  }
  const same = (a) => !a.outdated && ["start", "end", "element", "excerpt", "col"].every((k) => a[k] === anchor[k]);
  const existing = annotations().find((a) => same(a.anchor));
  if (existing) { editAnnotation({ ...existing, anchor }); return; }
  compose = { key: `new:${anchor.start}-${anchor.end}-${anchor.element || ""}-${anchor.excerpt || ""}`,
    label: `New annotation · ${where(anchor)}`, id: newId(), anchor, note: "" };
  openComposer();
}

function editAnnotation(annotation) {
  if (!annotation) { say("no annotation here", true); return; }
  activate(annotation.id);
  compose = { key: annotation.id, label: `Edit · ${where(annotation.anchor)}`, ...annotation };
  openComposer();
}

function deleteAnnotation(annotation) {
  if (!annotation) { say("no annotation here", true); return; }
  if (active === annotation.id) active = null;
  drafts.delete(annotation.id);
  change([{ id: annotation.id, note: null }]);
  say("annotation deleted");
}

// The annotation a key acts on: the active one in the panel, else the one under the cursor.
function current() {
  if (pane === "notes") return annotations().find((a) => a.id === active);
  let here = annotationsAt(lineOf(cursor));
  if (isDiagram(cursor)) {
    const label = labelled()[element]?.dataset.label;
    here = here.filter(({ id, anchor }) => anchor.element === label || (id === active && (anchor.excerpt || !label)));
  }
  return here.find((a) => a.id === active) || here[0];
}

function openComposer() {
  mode = "INSERT";
  editor = { head: 0, anchor: null, line: false, count: "", prefix: "", column: null };
  count = ""; prefix = "";
  if (!panelOpen) setPanel(true);
  renderAnnotations();
  const input = $("composer-input");
  input.readOnly = false;
  input.classList.remove("normal");
  input.value = drafts.get(compose.key) ?? compose.note;
  commentUndo = [];
  insertBefore = { value: input.value, head: 0 };
  input.focus();
  $("composer").scrollIntoView({ block: "nearest" });
  renderStatus();
}

function leaveInsert(saved = false) {
  if (compose) {
    const text = $("composer-input").value;
    if (saved || !text.trim() || text === compose.note) drafts.delete(compose.key); else drafts.set(compose.key, text);
  }
  compose = null;
  mode = "NORMAL";
  endVisual();
  $("composer-input").blur();
  $("composer-input").readOnly = false;
  renderAnnotations();
  renderCursor(false);
  if (!saved && drafts.size) say("draft kept");
}

function save() {
  const note = $("composer-input").value.trim();
  if (!note) return;
  const { id, anchor } = compose;
  active = id;
  leaveInsert(true);
  change([{ id, anchor, note }]);
  say("annotation saved");
}

// The same shape as tuicr's :clip: a header, then a numbered list of `path:line` notes.
function clipText() {
  const name = state.doc.split("/").at(-1);
  const items = annotations().map(({ anchor, note }, n) => {
    const lines = anchor.start === anchor.end ? anchor.start : `${anchor.start}-${anchor.end}`;
    const quoted = (anchor.excerpt || (anchor.quote || []).join(" ")).replace(/\s+/g, " ").trim();
    const details = [
      anchor.outdated && "text since changed",
      anchor.element && `diagram element: ${anchor.element}${anchor.title ? ` "${anchor.title}"` : ""}`,
      anchor.state && `widget state: ${JSON.stringify(anchor.state)}`,
    ].filter(Boolean).join("; ");
    return `${n + 1}. ${anchor.start ? `\`${name}:${lines}\`` : "Whole document"}`
      + (quoted ? ` "${anchor.excerpt || anchor.outdated ? quoted : shorten(quoted, 120)}"` : "")
      + (details ? ` (${details})` : "")
      + ` - ${note.replace(/\n/g, "\n   ")}`;
  });
  return `## Presentation: ${state.doc}\n\nI reviewed this document and have the following comments. Please address them.\n\n${items.join("\n")}\n`;
}

async function clipAnnotations() {
  const total = annotations().length;
  if (!total) { say("no annotations to copy", true); return; }
  try {
    await navigator.clipboard.writeText(clipText());
    say(`copied ${total} annotation${total === 1 ? "" : "s"}${drafts.size ? " · unsaved drafts not included" : ""} · :clear starts the next round`);
  } catch (exc) {
    say(`Could not copy: ${exc.message}`, true);
  }
}

function clearAnnotations() {
  const all = annotations();
  active = null;
  drafts.clear();
  change(all.map(({ id }) => ({ id, note: null })));
  say(`cleared ${all.length} annotation${all.length === 1 ? "" : "s"}`);
}

// -- search and commands ----------------------------------------------------
function runSearch(term) {
  searchTerm = term;
  for (const unit of units) unit.classList.remove("match");
  matches = [];
  const ranges = [];
  if (term) {
    const sensitive = term !== term.toLowerCase();
    const needle = sensitive ? term : term.toLowerCase();
    units.forEach((unit, i) => {
      const index = textIndex(i, i);
      const text = sensitive ? index.text : index.text.toLowerCase();
      for (let at = text.indexOf(needle); at >= 0; at = text.indexOf(needle, at + 1)) {
        matches.push({ i, col: at });
        ranges.push(rangeFor(index, at, at + needle.length));
      }
    });
  }
  paint("dm-match", ranges);
}

function jumpMatch(direction) {
  // Search stays inside a fullscreen figure.
  const pool = expandedDiagram ? matches.filter((m) => m.i === cursor) : matches;
  if (!pool.length) { say(searchTerm ? `E486: Pattern not found: ${searchTerm}` : "no search", true); return; }
  const here = pos();
  const after = (m) => m.i > here.i || (m.i === here.i && m.col > here.col);
  const next = direction > 0 ? pool.find(after) ?? pool[0]
    : [...pool].reverse().find((m) => m.i < here.i || (m.i === here.i && m.col < here.col)) ?? pool.at(-1);
  moveTo(next.i, next.col, true, true);
  say(`/${searchTerm} [${pool.indexOf(next) + 1}/${pool.length}]`);
}

function openBar(kind) {
  mode = kind;
  $("command-prefix").textContent = kind === "SEARCH" ? "/" : ":";
  $("command-bar").hidden = false;
  $("command").value = "";
  $("command").focus();
  say("");
  renderStatus();
}

function closeBar() {
  $("command-bar").hidden = true;
  $("command").blur();
  mode = visual ? "VISUAL" : "NORMAL";
  renderStatus();
}

async function closeSession() {
  try {
    await sync();
    await api("/api/close", {});
    say("session closed: annotations saved; reopen to resume");
    // Browsers refuse unless the tab is script-closable; the message then stays.
    window.close();
  } catch (exc) {
    say(exc.message, true);
  }
}

function printDocument() {
  if (!state) { say("No presentation is loaded", true); return; }
  closeExpandedDiagram();
  say("Choose Save as PDF in the print dialog");
  window.print();
}

function command(text) {
  const cmd = text.trim();
  if (/^\d+$/.test(cmd)) { endVisual(); moveTo(indexForLine(Number(cmd)), 0); return; }
  if (cmd === "w") printDocument();
  else if (cmd === "clip") clipAnnotations();
  else if (cmd === "clear") clearAnnotations();
  else if (cmd === "e" || cmd === "e!" || cmd === "edit") reloadPage();
  else if (cmd === "q" || cmd === "q!") closeSession();
  else if (cmd === "wq" || cmd === "x") { printDocument(); say("Use :q to close after printing"); }
  else if (cmd === "toc") setToc(!tocOpen);
  else if (cmd === "split" || cmd === "inline") setSplit(cmd === "split");
  else if (cmd === "noh" || cmd === "nohlsearch") { runSearch(""); say(""); }
  else if (cmd === "h" || cmd === "help") $("help").showModal();
  else if (cmd) say(`E492: Not an editor command: ${cmd}`, true);
}

// -- keys -------------------------------------------------------------------
function takeCount() {
  const n = Math.max(1, parseInt(count || "1", 10));
  count = "";
  return n;
}

function togglePane() {
  if (!panelOpen) setPanel(true);
  pane = pane === "doc" ? "notes" : "doc";
  if (pane === "notes" && !active) active = annotations()[0]?.id || null;
  if (active) activate(active);
  renderStatus();
}

function cycleAnnotation(direction, times = 1) {
  const all = annotations();
  if (!all.length) { say("no annotations", true); return; }
  let i = all.findIndex((a) => a.id === active);
  if (i < 0) {
    const line = lineOf(cursor);
    const start = direction > 0 ? all.findIndex((a) => placed(a) && a.anchor.start > line)
      : all.findLastIndex((a) => placed(a) && a.anchor.start < line);
    i = (start < 0 ? (direction > 0 ? 0 : all.length - 1) : start) - direction;
  }
  i = ((i + direction * times) % all.length + all.length) % all.length;
  activate(all[i].id);
  if (pane === "doc") jumpToAnnotation(all[i]);
}

// Vim semantics: V/v toggle their own kind, switch between kinds, and keep the start.
function toggleVisual(kind) {
  if (kind === "char" && whole) kind = "line"; // a whole diagram has no characters to select
  if (visual === kind) { endVisual(); } else {
    vstart = vstart || pos();
    visual = kind;
    mode = "VISUAL";
  }
  renderCursor(false);
}

// Inner words exclude adjacent whitespace; punctuation is its own word.
const wordSpans = (text) => [...text.matchAll(/[\p{L}\p{N}\p{M}_]+|[^\s\p{L}\p{N}\p{M}_]+/gu)];

function innerWord(text, at) {
  const words = wordSpans(text);
  const word = words.find((w) => w.index + w[0].length > at) || words.at(-1);
  return word ? [word.index, word.index + word[0].length] : null;
}

function innerParagraph(text, at) {
  let start = 0;
  for (const gap of text.matchAll(/\n[ \t]*\n(?:[ \t]*\n)*/g)) {
    if (gap.index >= at) return [start, gap.index];
    start = gap.index + gap[0].length;
  }
  return [start, text.length];
}

function documentObject(kind) {
  if (!units[cursor] || isAtomic(cursor) || (isDiagram(cursor) && whole)) return "";
  if (kind === "w") {
    const text = unitIndex(cursor).text;
    const word = innerWord(text, col);
    return word ? text.slice(...word) : "";
  }
  const [first, last] = blockOf(cursor);
  const index = textIndex(first, last);
  const text = index.text.replace(/\s/g, " ");
  if (kind === "p") return text.trim();
  const at = index.bases.get(cursor) + col;
  const sentences = [...new Intl.Segmenter(undefined, { granularity: "sentence" }).segment(text)];
  return (sentences.find((s) => s.index + s.segment.length > at)?.segment || "").trim();
}

async function yankDocument(text) {
  if (!text) { say("no text to yank here", true); return; }
  endVisual();
  renderCursor(false);
  try {
    await navigator.clipboard.writeText(text);
    say("yanked");
  } catch (exc) {
    say(`Could not copy: ${exc.message}`, true);
  }
}

function selectObject(kind) {
  if (!["w", "p"].includes(kind)) return;
  if (isAtomic(cursor) || (isDiagram(cursor) && whole)) {
    say("text objects need text under the cursor", true);
    return;
  }
  let a, b;
  if (kind === "w") {
    const word = innerWord(unitIndex(cursor).text, col);
    if (!word) return;
    a = { i: cursor, col: word[0] };
    b = { i: cursor, col: word[1] - 1 };
  } else {
    const [first, last] = blockOf(cursor);
    a = { i: first, col: 0 };
    b = { i: last, col: Math.max(0, lengthOf(last) - 1) };
  }
  frozenRows = null;
  visual = "char";
  mode = "VISUAL";
  vstart = a;
  moveTo(b.i, b.col, false, true);
}

const DOC_KEYS = {
  j: (n) => vertical(n), ArrowDown: (n) => vertical(n),
  k: (n) => vertical(-n), ArrowUp: (n) => vertical(-n),
  h: (n) => horizontal(-n), ArrowLeft: (n) => horizontal(-n),
  l: (n) => horizontal(n), ArrowRight: (n) => horizontal(n),
  w: (n) => wordMotion("w", n), b: (n) => wordMotion("b", n), e: (n) => wordMotion("e", n),
  0: () => lineEdge("0"), "^": () => lineEdge("^"), $: () => lineEdge("$"),
  G: (n, raw) => moveTo(raw ? indexForLine(n) : units.length - 1, 0),
  "C-d": () => pageMove(0.5), "C-u": () => pageMove(-0.5),
  "C-f": () => pageMove(1), "C-b": () => pageMove(-1),
  "C-o": (n) => historyJump(-1, n), "C-i": (n) => historyJump(1, n),
  K: () => inspectSources(),
  v: () => toggleVisual("char"), V: () => toggleVisual("line"),
  y: () => {
    if (visual) {
      const { a, b } = selection();
      yankDocument(selectedText(a, b));
    } else prefix = "y";
  },
  o: () => {
    if (isDiagram(cursor) || isWidget(cursor)) { expandDiagram(units[cursor]); return; }
    if (!vstart) return;
    const here = pos();
    cursor = vstart.i;
    col = wantCol = vstart.col;
    wantX = null;
    vstart = here;
    renderCursor();
  },
  c: () => startAnnotation(), C: () => startAnnotation(true),
  i: () => editAnnotation(current()), d: () => { prefix = "d"; },
  Enter: () => { if (isWidget(cursor)) { enterWidget(); return; } const here = current(); if (here) activate(here.id); else say("no annotation on this line"); },
  m: (n) => cycleAnnotation(1, n), M: (n) => cycleAnnotation(-1, n),
  "{": (n) => heading(-1, n), "}": (n) => heading(1, n),
  n: () => jumpMatch(1), N: () => jumpMatch(-1),
};

const NOTE_KEYS = {
  j: (n) => cycleAnnotation(1, n), ArrowDown: (n) => cycleAnnotation(1, n),
  k: (n) => cycleAnnotation(-1, n), ArrowUp: (n) => cycleAnnotation(-1, n),
  m: (n) => cycleAnnotation(1, n), M: (n) => cycleAnnotation(-1, n),
  G: () => { const last = annotations().at(-1); if (last) activate(last.id); },
  i: () => editAnnotation(current()), d: () => { prefix = "d"; },
  Enter: () => { const a = current(); if (a) { pane = "doc"; jumpToAnnotation(a); renderStatus(); } },
};

function cycleElement(direction) {
  const parts = labelled();
  whole = true;
  col = 0;
  if (!parts.length) { renderCursor(false); say("this diagram has no labelled parts"); return; }
  element = element < 0 ? (direction > 0 ? 0 : parts.length - 1) : (element + direction + parts.length) % parts.length;
  renderCursor();
}

function inspectSources() {
  const unit = units[cursor];
  const numbers = unit?.dataset.sourceId
    ? [unit.dataset.sourceId]
    : [...(unit?.querySelectorAll(".source-ref") || [])].map(ref => ref.dataset.source);
  if (!numbers.length) { say("no source attached here", true); return; }
  const entries = [];
  for (const number of new Set(numbers)) {
    const source = doc.querySelector(`#source-${number}`);
    if (!source) { say(`Source ${number} is not listed`, true); return; }
    const entry = document.createElement("section");
    entry.className = "source-detail";
    entry.innerHTML = source.innerHTML;
    entries.push(entry);
  }
  $("source-inspector-body").replaceChildren(...entries);
  $("source-inspector").showModal();
}

function jumpPosition() {
  return { i: cursor, col, whole, element, top: doc.scrollTop };
}

function historyJump(direction, n) {
  const from = direction < 0 ? jumpBack : jumpForward;
  const to = direction < 0 ? jumpForward : jumpBack;
  if (!from.length) { say(`no ${direction < 0 ? "older" : "newer"} source jump`); return; }
  endVisual();
  pane = "doc";
  while (n-- > 0 && from.length) {
    to.push(jumpPosition());
    const saved = from.pop();
    moveTo(saved.i, saved.col, false, !saved.whole);
    whole = saved.whole;
    element = saved.element;
    renderCursor(false);
    doc.scrollTop = saved.top;
  }
  say("");
}

function jumpSource(number = null, nth = 1) {
  const refs = units[cursor]?.querySelectorAll(".source-ref") || [];
  number ??= refs[nth - 1]?.dataset.source;
  if (!number) { say("no source attached here", true); return; }
  const target = doc.querySelector(`#source-${number}`);
  const i = units.indexOf(target);
  if (i < 0) { say(`Source ${number} is not listed`, true); return; }
  if (i === cursor) return;
  jumpBack.push(jumpPosition());
  if (jumpBack.length > 100) jumpBack.shift();
  jumpForward.length = 0;
  endVisual();
  pane = "doc";
  moveTo(i, 0);
  target.scrollIntoView({ block: "center" });
}

function prefixed(key) {
  const seq = prefix + key;
  prefix = "";
  const n = takeCount();
  if (seq === "yi" || seq === "ya") { prefix = seq; renderStatus(); return; }
  if (seq === "yy" || seq === "yiw" || seq === "yap") {
    yankDocument(documentObject({ yy: "s", yiw: "w", yap: "p" }[seq]));
    return;
  }
  if (seq === "iw" || seq === "ip") { selectObject(key); return; }
  if (seq === "dd") { deleteAnnotation(current()); return; }
  if (seq === "gg") { moveTo(0, 0); return; }
  if (seq === "gd") { jumpSource(null, n); return; }
  if (seq === "[[") { heading(-1, n); return; }
  if (seq === "]]") { heading(1, n); return; }
  if (seq === "gO") { setToc(!tocOpen); return; }
  if (seq === "zz" || seq === "zt" || seq === "zb") {
    units[cursor]?.scrollIntoView({ block: { zz: "center", zt: "start", zb: "end" }[seq] });
    return;
  }
  renderStatus();
}

function normalKey(event) {
  if (event.metaKey || event.altKey || event.key === "Shift" || event.key === "Control") return;
  const key = event.ctrlKey ? `C-${event.key.toLowerCase()}` : event.key;
  if (event.ctrlKey && !["C-d", "C-u", "C-f", "C-b", "C-o", "C-i"].includes(key)) return;
  event.preventDefault();
  if (key === "Escape") {
    count = ""; prefix = "";
    if (visual) endVisual();
    else if (panelOpen) collapsePanel();
    else if (expandedDiagram) { if (element >= 0) { element = -1; whole = true; } else closeExpandedDiagram(); }
    else if (tocOpen) setToc(false);
    else if (element >= 0) element = -1;
    say("");
    renderCursor(false);
    return;
  }
  if (prefix) { prefixed(key); return; }
  if (key === "i" && visual && pane === "doc") { prefix = "i"; renderStatus(); return; }
  if (/^[0-9]$/.test(key) && (key !== "0" || count)) { count += key; renderStatus(); return; }
  if (["g", "[", "]", "z"].includes(key)) { prefix = key; renderStatus(); return; }
  if (key === "Tab") { count = ""; togglePane(); return; }
  if (key === ":") { count = ""; openBar("COMMAND"); return; }
  if (key === "/") { count = ""; openBar("SEARCH"); return; }
  if (key === "?") { count = ""; $("help").showModal(); return; }
  const raw = count !== "";
  const n = takeCount();
  const action = (pane === "notes" ? NOTE_KEYS : DOC_KEYS)[key];
  const before = cursor;
  if (action) action(n, raw);
  if (cursor !== before && isWidget(cursor)) say("widget · Enter to interact");
  renderStatus();
}

function barKey(event) {
  if (event.key === "Escape") {
    event.preventDefault();
    if (mode === "SEARCH") runSearch(searchTerm);
    closeBar();
  } else if (event.key === "Enter") {
    event.preventDefault();
    const text = $("command").value;
    const kind = mode;
    closeBar();
    if (kind === "SEARCH") { if (text) runSearch(text); jumpMatch(1); } else command(text);
  }
}

function insertKey(event) {
  if (event.key === "Escape") {
    event.preventDefault();
    const input = $("composer-input");
    const end = input.selectionStart;
    if (insertBefore && insertBefore.value !== input.value) commentUndo.push(insertBefore);
    insertBefore = null;
    editor.head = end > 0 && input.value[end - 1] !== "\n" ? end - 1 : end;
    editor.anchor = null;
    editor.count = ""; editor.prefix = ""; editor.column = null;
    mode = "NORMAL";
    paintEditor();
  }
  else if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); save(); }
}

function editorLine(text, at) {
  const start = at > 0 ? text.lastIndexOf("\n", at - 1) + 1 : 0;
  const end = text.indexOf("\n", at);
  return [start, end < 0 ? text.length : end];
}

function editorSelection() {
  const text = $("composer-input").value;
  let a = Math.min(editor.anchor ?? editor.head, editor.head);
  let b = Math.max(editor.anchor ?? editor.head, editor.head);
  if (editor.line) {
    a = editorLine(text, a)[0];
    b = Math.min(text.length, editorLine(text, b)[1] + 1);
  } else b = Math.min(text.length, b + 1);
  return [a, b];
}

function paintEditor() {
  const input = $("composer-input");
  input.readOnly = mode !== "INSERT";
  input.classList.toggle("normal", input.readOnly);
  if (input.readOnly) input.setSelectionRange(...editorSelection());
  renderStatus();
}

function editorMotion(text, at, key, times) {
  let p = at;
  for (let n = 0; n < times; n++) {
    const [start, end] = editorLine(text, p);
    if (key === "h" || key === "ArrowLeft") p = Math.max(start, p - 1);
    else if (key === "l" || key === "ArrowRight") p = Math.min(Math.max(start, end - 1), p + 1);
    else if (key === "0") p = start;
    else if (key === "^") p = start + (text.slice(start, end).search(/\S/) < 0 ? 0 : text.slice(start, end).search(/\S/));
    else if (key === "$") p = Math.max(start, end - 1);
    else if (["j", "k", "ArrowDown", "ArrowUp"].includes(key)) {
      editor.column ??= p - start;
      const down = key === "j" || key === "ArrowDown";
      if (down ? end < text.length : start > 0) {
        const [a, b] = editorLine(text, down ? end + 1 : start - 1);
        p = Math.min(a + editor.column, Math.max(a, b - 1));
      }
    } else if (["w", "b", "e"].includes(key)) {
      const words = wordSpans(text);
      const word = key === "b" ? words.reverse().find((w) => w.index < p)
        : words.find((w) => key === "w" ? w.index > p : w.index + w[0].length - 1 > p);
      if (word) p = key === "e" ? word.index + word[0].length - 1 : word.index;
      else if (key !== "b") p = Math.max(0, text.length - 1);
    }
  }
  return p;
}

async function yankComment(a, b) {
  const current = compose;
  const text = $("composer-input").value.slice(a, b);
  editor.head = a;
  editor.anchor = null; editor.line = false;
  mode = "NORMAL";
  paintEditor();
  try {
    await navigator.clipboard.writeText(text);
    if (compose === current) say("yanked");
  } catch (exc) {
    say(`Could not copy: ${exc.message}`, true);
  }
}

function replaceComment(a, b, text) {
  const input = $("composer-input");
  if (input.value.length - (b - a) + text.length > input.maxLength) {
    say(`Comment exceeds ${input.maxLength} characters`, true);
    return false;
  }
  const value = input.value.slice(0, a) + text + input.value.slice(b);
  if (value === input.value) return true;
  commentUndo.push({ value: input.value, head: editor.head });
  input.value = value;
  editor.anchor = null; editor.line = false; editor.column = null;
  editor.head = a + Math.max(0, text.length - 1);
  const [start, end] = editorLine(input.value, editor.head);
  editor.head = Math.min(editor.head, Math.max(start, end - 1));
  paintEditor();
  return true;
}

async function pasteComment() {
  if (pastePending) return;
  const input = $("composer-input");
  const current = compose, value = input.value, head = editor.head;
  const anchor = editor.anchor, line = editor.line;
  const range = editor.anchor !== null ? editorSelection()
    : [Math.min(head + 1, editorLine(value, head)[1]), Math.min(head + 1, editorLine(value, head)[1])];
  pastePending = true;
  try {
    const text = (await navigator.clipboard.readText()).replace(/\r\n?/g, "\n");
    if (compose !== current || mode !== "NORMAL" || document.activeElement !== input
        || input.value !== value || editor.head !== head || editor.anchor !== anchor || editor.line !== line) {
      say("Paste cancelled: the comment or cursor changed", true);
      return;
    }
    if (text) replaceComment(...range, text);
  } catch (exc) {
    say(`Could not paste: ${exc.message}`, true);
  } finally {
    pastePending = false;
  }
}

function editorKey(event) {
  if (mode === "INSERT") { insertKey(event); return; }
  if (event.metaKey || event.ctrlKey || event.altKey || ["Shift", "Control"].includes(event.key)) return;
  event.preventDefault();
  const key = event.key;
  const input = $("composer-input");
  const text = input.value;
  if (key === "Escape") {
    if (editor.anchor !== null || editor.prefix || editor.count) {
      editor.anchor = null; editor.line = false; editor.prefix = ""; editor.count = "";
      paintEditor();
    } else collapsePanel();
    return;
  }
  if (key === "Tab") { leaveInsert(); pane = "doc"; renderStatus(); return; }
  if (/^\d$/.test(key) && (key !== "0" || editor.count)) {
    editor.count += key; renderStatus(); return;
  }
  if (["i", "a", "A"].includes(key) && !editor.prefix && editor.anchor === null) {
    const end = editorLine(text, editor.head)[1];
    const at = key === "A" ? end : key === "a" ? Math.min(editor.head + 1, end) : editor.head;
    mode = "INSERT";
    editor.count = ""; editor.column = null;
    input.readOnly = false;
    input.classList.remove("normal");
    input.setSelectionRange(at, at);
    insertBefore = { value: input.value, head: editor.head };
    renderStatus();
    return;
  }
  if (key === "i" && (editor.anchor !== null || editor.prefix === "y")) {
    editor.prefix += "i"; renderStatus(); return;
  }
  const seq = editor.prefix + key;
  if (["iw", "ip", "yiw", "yip"].includes(seq)) {
    const range = key === "w" ? innerWord(text, editor.head) : innerParagraph(text, editor.head);
    editor.prefix = ""; editor.count = "";
    if (!range || range[0] === range[1]) return;
    editor.head = range[1] - 1;
    if (seq.startsWith("y")) { editor.head = range[0]; yankComment(...range); }
    else { editor.anchor = range[0]; editor.line = false; paintEditor(); }
    return;
  }
  if (key === "y" && !editor.prefix && editor.anchor !== null) {
    editor.count = "";
    yankComment(...editorSelection()); return;
  }
  if (["y", "g"].includes(key) && !editor.prefix) {
    editor.prefix = key; renderStatus(); return;
  }
  const n = Math.max(1, Number(editor.count) || 1);
  editor.count = "";
  if (!editor.prefix && key === "u") {
    let restored = false;
    for (let i = 0; i < n && commentUndo.length; i++) {
      const previous = commentUndo.pop();
      input.value = previous.value;
      editor.head = previous.head;
      restored = true;
    }
    editor.anchor = null; editor.line = false; editor.column = null;
    paintEditor();
    say(restored ? "undone" : "nothing to undo");
    return;
  }
  if (!editor.prefix && key === "x") {
    const range = editor.anchor !== null ? editorSelection()
      : [editor.head, Math.min(editorLine(text, editor.head)[1], editor.head + n)];
    if (range[0] === range[1]) return;
    yankComment(...range);
    replaceComment(...range, "");
    return;
  }
  if (!editor.prefix && key === "p") { pasteComment(); return; }
  const motion = ["h", "j", "k", "l", "ArrowLeft", "ArrowDown", "ArrowUp", "ArrowRight", "w", "b", "e", "0", "^", "$"].includes(key);
  if (!["j", "k", "ArrowDown", "ArrowUp"].includes(key)) editor.column = null;
  if (editor.prefix === "y") {
    const [start] = editorLine(text, editor.head);
    if (key === "y") {
      const last = editorMotion(text, editor.head, "j", n - 1);
      yankComment(start, Math.min(text.length, editorLine(text, last)[1] + 1));
    } else if (motion) {
      const target = editorMotion(text, editor.head, key, n);
      if (["j", "k", "ArrowDown", "ArrowUp"].includes(key)) {
        yankComment(Math.min(start, editorLine(text, target)[0]),
          Math.min(text.length, editorLine(text, Math.max(editor.head, target))[1] + 1));
      } else {
        const inclusive = key === "e" || key === "$";
        yankComment(Math.min(editor.head, target), Math.max(editor.head, target) + (inclusive ? 1 : 0));
      }
    }
  } else if (seq === "gg") editor.head = 0;
  else if (key === "G") editor.head = text.length ? editorLine(text, text.length)[0] : 0;
  else if (motion) editor.head = editorMotion(text, editor.head, key, n);
  else if (key === "v" || key === "V") {
    const line = key === "V";
    if (editor.anchor !== null && editor.line === line) { editor.anchor = null; editor.line = false; }
    else { editor.anchor ??= editor.head; editor.line = line; }
  }
  editor.prefix = "";
  paintEditor();
}

document.addEventListener("keydown", (event) => {
  if (event.target.closest?.(".diagram-controls") &&
      (["Enter", " "].includes(event.key) || (event.key === "Tab" && !expandedDiagram))) return;
  if ($("source-inspector").open) {
    if (event.key === "Escape" || event.key === "q") {
      event.preventDefault();
      $("source-inspector").close();
    } else if (["j", "k"].includes(event.key) && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault();
      $("source-inspector-body").scrollBy({ top: event.key === "j" ? 48 : -48 });
    }
    return;
  }
  if ($("help").open) {
    if (event.key === "Escape" || event.key === "q") { event.preventDefault(); $("help").close(); }
    return;
  }
  if (event.isComposing) return;
  if (compose && event.target === $("composer-input")) editorKey(event);
  else if (mode === "INSERT") insertKey(event);
  else if (mode === "COMMAND" || mode === "SEARCH") barKey(event);
  else if (!expandedDiagram || expandedKey(event)) normalKey(event);
});

$("command").addEventListener("input", () => { if (mode === "SEARCH") runSearch($("command").value); });
$("composer").addEventListener("submit", (event) => { event.preventDefault(); save(); });
$("composer-input").addEventListener("focus", () => { if (compose) renderStatus(); });
$("composer-input").addEventListener("mouseup", () => {
  if (!compose || mode === "INSERT") return;
  const input = $("composer-input");
  editor.head = input.selectionStart;
  editor.anchor = input.selectionEnd > input.selectionStart ? input.selectionEnd - 1 : null;
  editor.line = false;
  paintEditor();
});
$("help-button").onclick = () => $("help").showModal();
// -- widgets: sandboxed iframes that talk only through postMessage ------------
const widgetState = new WeakMap(); // iframe -> latest control values, stored with annotations

function enterWidget() {
  const frame = units[cursor]?.querySelector("iframe");
  if (!frame) return;
  frame.focus();
  say("widget · Esc returns to the page");
}

function leaveWidget(frame) {
  frame.blur();
  window.focus();
  const i = units.indexOf(frame.closest(".u"));
  if (i >= 0) moveTo(i, 0, false);
  say("");
}

addEventListener("message", (event) => {
  const frame = [...doc.querySelectorAll(".u-widget iframe")].find((f) => f.contentWindow === event.source);
  const data = event.data;
  if (!frame || !data?.demystify) return;
  if (data.type === "height") {
    if (expandedDiagram?.figure === frame.closest(".u")) {
      // A frame that reloaded while fullscreen has not been told yet.
      if (!data.expanded) frame.contentWindow.postMessage({ demystify: true, type: "layout", expanded: true }, "*");
      return;
    }
    if (data.expanded) return;
    frame.style.height = `${Math.min(2400, Math.max(40, Number(data.height) || 0))}px`;
    redrawMarks();
  } else if (data.type === "state" && data.state && typeof data.state === "object") {
    widgetState.set(frame, data.state);
  } else if (data.type === "escape") {
    leaveWidget(frame);
    if (expandedDiagram?.figure === frame.closest(".u")) closeExpandedDiagram();
  } else if (data.type === "annotate") {
    leaveWidget(frame);
    startAnnotation();
  } else if (data.type === "expand" && !expandedDiagram) {
    const i = units.indexOf(frame.closest(".u"));
    if (i >= 0) { moveTo(i, 0, false); expandDiagram(units[i]); }
  } else if (data.type === "focus-boundary" && expandedDiagram?.figure === frame.closest(".u")) {
    doc.focus({ preventScroll: true });
  }
});

// A click into a widget moves the page cursor onto it.
addEventListener("blur", () => setTimeout(() => {
  const frame = document.activeElement;
  if (frame?.tagName !== "IFRAME" || !doc.contains(frame)) return;
  const i = units.indexOf(frame.closest(".u"));
  if (i >= 0 && i !== cursor) moveTo(i, 0, false);
  say("widget · Esc returns to the page");
}));

// Closing the panel preserves its draft, including from the editor's Normal mode.
function collapsePanel() {
  if (compose) leaveInsert();
  active = null;
  pane = "doc";
  setPanel(false);
  decorate();
  renderAnnotations();
  renderCursor(false);
}

$("annotations-button").onclick = () => { if (panelOpen) collapsePanel(); else togglePane(); };
$("panel-close").onclick = collapsePanel;
$("toc-close").onclick = () => setToc(false);
setToc(tocOpen);
$("help-close").onclick = () => $("help").close();
$("source-inspector-close").onclick = () => $("source-inspector").close();


function caretAt(x, y) {
  const caret = document.caretPositionFromPoint?.(x, y);
  const range = caret ? null : document.caretRangeFromPoint?.(x, y);
  const node = caret ? caret.offsetNode : range?.startContainer;
  return node ? { node, offset: caret ? caret.offset : range.startOffset } : null;
}

function columnAt(i, point) {
  const rec = point && unitIndex(i).nodes.find((n) => n.node === point.node);
  return rec ? Math.min(rec.start + point.offset, lengthOf(i) - 1) : null;
}

// Annotations under the pointer: excerpts by their painted range, others by their unit.
function annotationsAtPoint(unit, point, part) {
  const ids = [];
  if (point?.node.nodeType === Node.TEXT_NODE) {
    for (const hit of excerptHits) {
      if (hit.range.isPointInRange(point.node, point.offset)) ids.push(hit.id);
    }
  }
  if (part) {
    const { label } = part.dataset;
    for (const { id, anchor } of annotationsAt(Number(unit.dataset.line))) if (anchor.element === label && !anchor.excerpt) ids.push(id);
  } else if (unit.classList.contains("has-note")) {
    const painted = new Set(excerptHits.map((hit) => hit.id));
    for (const { id, anchor } of annotationsAt(Number(unit.dataset.line))) if (!painted.has(id) && !(anchor.element && isDiagram(units.indexOf(unit)))) ids.push(id);
  }
  return ids;
}

doc.addEventListener("click", (event) => {
  const citation = event.target.closest(".source-ref");
  if (citation) {
    event.preventDefault();
    if (compose) leaveInsert();
    const origin = units.indexOf(citation.closest(".u"));
    if (origin >= 0 && origin !== cursor) moveTo(origin, 0, false);
    jumpSource(citation.dataset.source);
    return;
  }
  if (drag?.moved) return; // the end of a pan
  if (mode === "INSERT" || mode === "COMMAND" || mode === "SEARCH") return;
  if (compose) leaveInsert();
  const unit = event.target.closest(".u");
  if (!unit) return;
  pane = "doc";
  const index = units.indexOf(unit);
  const point = caretAt(event.clientX, event.clientY);
  if (event.shiftKey && !visual) { vstart = pos(); visual = "char"; mode = "VISUAL"; }
  const part = event.target.closest("[data-label]");
  let at = columnAt(index, point);
  // A click on a diagram part's shape lands on that part's first character.
  if (at === null && part) at = unitIndex(index).nodes.find((n) => part.contains(n.node))?.start ?? null;
  moveTo(index, at ?? 0, false);
  if (part && partIndex(part, index) !== element) { element = partIndex(part, index); renderCursor(false); }
  if (event.shiftKey || visual) return;
  // Repeated clicks on overlapping annotations cycle through them.
  const ids = annotationsAtPoint(unit, point, part);
  if (ids.length) activate(ids[(ids.indexOf(active) + 1) % ids.length]);
});

doc.addEventListener("mousemove", (event) => {
  const unit = event.target.closest(".u");
  doc.classList.toggle("over-note", !!unit && annotationsAtPoint(unit, caretAt(event.clientX, event.clientY), event.target.closest("[data-label]")).length > 0);
});

addEventListener("beforeunload", (event) => { if (outbox.size) event.preventDefault(); });

poll();
