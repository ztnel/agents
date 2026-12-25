// Draws the page's one Mermaid diagram in the presentation theme. Labels stay SVG text: HTML labels
// (foreignObject) would taint the canvas the PDF snapshot is made from.
(() => {
  const stage = document.querySelector(".mermaid");
  const holder = document.getElementById("source");
  const source = holder.textContent;
  holder.remove();
  const report = window.__mermaid = { problems: [], done: false };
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
      pieTitleTextColor: fg, pieLegendTextColor: fg, pieSectionTextColor: bg, pieStrokeColor: bg, pieOuterStrokeColor: border,
      ...cycle("pie", 1, 12, (i) => hues[i % 6]),
      ...cycle("cScale", 0, 12, (i) => fills[i % 6]), ...cycle("cScaleLabel", 0, 12, () => fg),
      ...cycle("cScalePeer", 0, 12, (i) => hues[i % 6]), ...cycle("cScaleInv", 0, 12, (i) => hues[i % 6]),
      ...cycle("git", 0, 8, (i) => hues[i % 6]), ...cycle("gitBranchLabel", 0, 8, () => bg),
      commitLabelColor: fg, commitLabelBackground: raised, tagLabelColor: fg, tagLabelBackground: raised, tagLabelBorder: border,
    },
  });

  mermaid.render("diagram", source).then(({ svg }) => {
    stage.innerHTML = svg;
  }).catch((error) => {
    let message = String(error?.message || error);
    if (message.startsWith("No diagram type detected")) {
      message = "Unknown diagram type " + JSON.stringify(source.trim().split(/\s/, 1)[0]) +
        ": start with flowchart, sequenceDiagram, stateDiagram-v2, classDiagram, erDiagram, gantt, timeline, mindmap or gitGraph.";
    }
    report.problems.push({ level: "error", path: "mermaid", message });
    const notice = document.createElement("pre");
    notice.className = "scene-errors";
    notice.textContent = "This diagram has a mistake.\n" + message;
    stage.replaceWith(notice);
  }).finally(() => { report.done = true; });
})();
