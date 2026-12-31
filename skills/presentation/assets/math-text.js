// Draws figure text whose LaTeX was converted by lib/latex.py `to_text`: private-use characters mark
// subscripts and superscripts, so the same strings work in SVG and HTML and measure close to their length.
(() => {
  const MARKS = /([\ue000-\ue002])/;
  const plain = (text) => String(text).replaceAll("\ue000", "_").replaceAll("\ue001", "^").replaceAll("\ue002", "");

  // SVG has no reliable baseline-shift, so scripts move by dy and the next run moves back.
  function put(node, text) {
    const value = String(text);
    if (!MARKS.test(value)) { node.textContent = value; return node; }
    const svg = node.namespaceURI.endsWith("svg"), parts = [];
    let script = null, offset = 0;
    for (const run of value.split(MARKS)) {
      if (run === "\ue000" || run === "\ue001") { script = run === "\ue000" ? "sub" : "sup"; continue; }
      if (run === "\ue002") { script = null; continue; }
      if (!run) continue;
      if (!svg) {
        const piece = script ? document.createElement(script) : document.createTextNode(run);
        if (script) piece.textContent = run;
        parts.push(piece);
        continue;
      }
      const piece = document.createElementNS(node.namespaceURI, "tspan"), wanted = script === "sub" ? 0.25 : script === "sup" ? -0.38 : 0;
      const size = script ? 0.75 : 1;
      if (script) piece.style.fontSize = "0.75em";
      if (wanted !== offset) piece.setAttribute("dy", `${((wanted - offset) / size).toFixed(3)}em`);
      piece.textContent = run;
      offset = wanted;
      parts.push(piece);
    }
    if (offset) { // Later siblings on this line continue from here.
      const back = document.createElementNS(node.namespaceURI, "tspan");
      back.setAttribute("dy", `${-offset}em`);
      back.textContent = "\u200b";
      parts.push(back);
    }
    if (svg) node.replaceChildren(...parts);
    else { // One child, so a flex container does not space the runs apart.
      const line = document.createElement("span");
      line.className = "math-text";
      line.append(...parts);
      node.replaceChildren(line);
    }
    return node;
  }
  window.mathText = { put, plain, bare: (text) => String(text).replace(/[\ue000-\ue002]/g, ""), marked: (text) => MARKS.test(text) };
})();
