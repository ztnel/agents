// Draws Mermaid figures in the presentation theme and names every component, so each can be annotated.
(() => {
  const [bg, panel, raised, border, muted, fg, cyan, amber, purple, green, orange, blue, red] = ["#0d1117", "#161b22", "#21262d",
    "#465160", "#8b949e", "#e6edf3", "#39c5cf", "#e3b341", "#a371f7", "#3fb950", "#f0883e", "#58a6ff", "#f85149"];
  const [cyanFill, purpleFill, greenFill, amberFill, blueFill, orangeFill] = ["#0c2d3a", "#271a40", "#0f2d19", "#341f00", "#10243f", "#3a1f0c"];
  const font = "ui-monospace, SFMono-Regular, Consolas, monospace";
  const hues = [cyan, purple, green, amber, blue, orange];
  const fills = [cyanFill, purpleFill, greenFill, amberFill, blueFill, orangeFill];
  const cycle = (name, first, count, value) =>
    Object.fromEntries(Array.from({ length: count }, (_, i) => [name + (i + first), value(i)]));

  mermaid.initialize({
    startOnLoad: false, securityLevel: "strict", suppressErrorRendering: true, theme: "base", look: "classic",
    htmlLabels: false, flowchart: { htmlLabels: false }, fontFamily: font,
    themeVariables: {
      darkMode: true, background: bg, fontFamily: font, fontSize: "13px", textColor: fg, titleColor: fg,
      mainBkg: cyanFill, primaryColor: cyanFill, primaryTextColor: fg, primaryBorderColor: cyan, nodeBorder: cyan,
      secondaryColor: purpleFill, secondaryTextColor: fg, secondaryBorderColor: purple,
      tertiaryColor: panel, tertiaryTextColor: fg, tertiaryBorderColor: border,
      lineColor: muted, arrowheadColor: muted, edgeLabelBackground: panel, clusterBkg: "#11161d", clusterBorder: border,
      noteBkgColor: amberFill, noteTextColor: fg, noteBorderColor: amber,
      actorBkg: cyanFill, actorBorder: cyan, actorTextColor: fg, actorLineColor: border,
      signalColor: muted, signalTextColor: fg, sequenceNumberColor: bg,
      labelBoxBkgColor: raised, labelBoxBorderColor: border, labelTextColor: fg, loopTextColor: fg,
      activationBkgColor: raised, activationBorderColor: cyan,
      rowOdd: panel, rowEven: bg, labelColor: fg, altBackground: panel, transitionColor: muted, transitionLabelColor: fg, stateLabelColor: fg,
      sectionBkgColor: panel, altSectionBkgColor: bg, sectionBkgColor2: panel, gridColor: border, todayLineColor: orange,
      taskBkgColor: cyanFill, taskBorderColor: cyan, taskTextColor: fg, taskTextLightColor: fg, taskTextDarkColor: fg,
      taskTextOutsideColor: fg, activeTaskBkgColor: purpleFill, activeTaskBorderColor: purple,
      doneTaskBkgColor: raised, doneTaskBorderColor: border, critBkgColor: "#2a1215", critBorderColor: red,
      pieTitleTextColor: fg, pieLegendTextColor: fg, pieSectionTextColor: bg, pieStrokeColor: bg, pieOuterStrokeColor: border, pieOpacity: "1",
      ...cycle("pie", 1, 12, (i) => hues[i % 6]),
      ...cycle("cScale", 0, 12, (i) => fills[i % 6]), ...cycle("cScaleLabel", 0, 12, () => fg),
      ...cycle("cScalePeer", 0, 12, (i) => hues[i % 6]), ...cycle("cScaleInv", 0, 12, (i) => hues[i % 6]),
      ...cycle("git", 0, 8, (i) => hues[i % 6]), ...cycle("gitBranchLabel", 0, 8, () => bg),
      commitLabelColor: fg, commitLabelBackground: raised, tagLabelColor: fg, tagLabelBackground: raised, tagLabelBorder: border,
    },
  });

  // Mermaid marks each component with a semantic id, such as n:A, e:A>B or m:User>Server#2.
  const KINDS = { n: "node", e: "edge", p: "participant", f: "fragment", note: "note", a: "attribute", t: "task",
    per: "period", ev: "event", b: "branch", c: "commit", slice: "slice" };
  const BY_DIAGRAM = {
    "mermaid-sequence": { m: "message" }, "mermaid-class": { m: "member", s: "namespace", n: "class", e: "relation" },
    "mermaid-er": { n: "entity", e: "relation" }, "mermaid-gitGraph": { m: "merge" },
    "mermaid-flowchart": { s: "subgraph" }, "mermaid-state": { s: "state", n: "state", e: "transition" }, "mermaid-gantt": { s: "section" },
  };
  const LINES = "path, line, polyline";

  function nameParts(svg) {
    const kinds = { ...KINDS, ...BY_DIAGRAM[[...svg.classList].find((name) => name in BY_DIAGRAM)] };
    const readable = (ast) => {
      const [, prefix, rest] = ast.match(/^([a-z]+):?(.*)$/i) || [null, "", ast];
      return `${kinds[prefix] || prefix} ${rest.replace(/^n:/, "to ")}`.trim();
    };
    // One component can be drawn as several elements, such as an edge and its label; they share a data-id.
    const names = new Map();
    for (const node of svg.querySelectorAll("[data-ast]")) {
      node.dataset.label = readable(node.dataset.ast);
      if (node.dataset.id) names.set(node.dataset.id, node.dataset.label);
    }
    // Arrows between commits are left out: Mermaid gives unnamed commits a random id on every drawing.
    for (const node of svg.querySelectorAll("[data-id]:not([data-ast], .commit-arrows *)")) {
      const { id } = node.dataset;
      const label = names.get(id) || (node.matches(".branch-lane") ? `branch ${id}` : readable(id.replace(/^n:/, "")));
      if (node.parentElement.closest("[data-label]")?.dataset.label !== label) node.dataset.label = label;
    }
    for (const node of svg.querySelectorAll("text")) {
      if (!node.closest("[data-label], defs, .tick") && node.textContent.trim()) node.dataset.label = `text ${node.textContent.trim()}`;
    }
    const texts = new Map();
    for (const node of svg.querySelectorAll("text")) {
      const label = node.closest("[data-label]")?.dataset.label;
      if (!label || label.startsWith("text ")) continue;
      const words = (node.querySelector("tspan") ? [...node.children].map((line) => line.textContent).join(" ") : node.textContent);
      texts.set(label, (texts.get(label) || new Set()).add(words.replace(/\s+/g, " ").trim()));
    }
    for (const node of svg.querySelectorAll("[data-label]")) {
      const words = [...(texts.get(node.dataset.label) || [])].filter(Boolean).join(" ");
      if (words && !/^\d+-[0-9a-f]{7}$/.test(words)) node.dataset.text = words;
    }
    // A thin line is hard to click, so give each one a wide invisible twin.
    for (const line of svg.querySelectorAll(LINES)) {
      if (!line.closest("[data-label]") || line.closest("defs, .marker, .node") || getComputedStyle(line).fill !== "none" && line.tagName !== "line") continue;
      const twin = line.cloneNode(false);
      for (const name of ["id", "style", "marker-start", "marker-end", "data-ast"]) twin.removeAttribute(name);
      twin.setAttribute("class", "hit");
      line.after(twin);
    }
  }

  // Part names come from the source, so they are read before the maths is drawn.
  function typeset(svg) {
    const { put, plain, marked } = window.mathText;
    for (const node of svg.querySelectorAll("*")) {
      for (const name of ["data-label", "data-text", "aria-label"]) {
        if (marked(node.getAttribute(name) || "")) node.setAttribute(name, plain(node.getAttribute(name)));
      }
      if (!node.childElementCount && marked(node.textContent)) node.matches("text, tspan") ? put(node, node.textContent) : (node.textContent = plain(node.textContent));
    }
  }

  let queue = Promise.resolve();
  // Replaces a figure's source with its drawing. Resolves to an error message, or null once drawn.
  window.drawMermaid = (figure, id) => (queue = queue.then(async () => {
    const holder = figure.querySelector(".mermaid-source");
    const source = holder.textContent;
    const bench = document.createElement("div"); // Mermaid measures text here, out of sight
    bench.className = "mermaid-bench";
    bench.style.width = `${figure.clientWidth}px`;
    document.body.append(bench);
    try {
      const { svg } = await mermaid.render(id, source, bench);
      holder.insertAdjacentHTML("afterend", svg);
      nameParts(holder.nextElementSibling);
      typeset(holder.nextElementSibling);
      figure.dataset.mermaid = "ready";
      return null;
    } catch (error) {
      let message = String(error?.message || error);
      if (message.startsWith("No diagram type detected")) {
        message = "Unknown diagram type " + JSON.stringify(source.trim().split(/\s/, 1)[0]) +
          ": start with flowchart, sequenceDiagram, stateDiagram-v2, classDiagram, erDiagram, gantt, timeline, mindmap or gitGraph.";
      }
      const notice = document.createElement("pre");
      notice.className = "figure-error";
      notice.textContent = "This diagram has a mistake.\n" + message;
      holder.after(notice);
      return message;
    } finally {
      bench.remove();
    }
  }));
})();
