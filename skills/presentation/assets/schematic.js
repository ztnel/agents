// Circuit schematics for dm.scene: standard symbols, wire connectivity and Kirchhoff's current law.
// A symbol is drawn along +x, centred on 0,0, with current entering at -half and leaving at +half.
(() => {
  const line = (d, cls = "") => `<path class="c-ink ${cls}" d="${d}"/>`;
  const ring = (r = 20) => `<circle class="c-ink c-paper" r="${r}"/>`;
  const still = (half, markup) => ({ half, make: (g) => { g.innerHTML = markup; return () => {}; } });
  const letter = (text) => ({ half: 20, make: (g, turn, level) => { g.innerHTML = `${ring()}<text class="c-letter" y="5" text-anchor="middle" transform="${level}">${text}</text>`; return () => {}; } });
  const diode = (bar, extra = "") => ({ half: 13, make: (g) => {
    g.innerHTML = `<path class="c-ink c-fill" d="M-13,-13L12,0L-13,13Z"/>${line(bar)}${extra}`;
    const body = g.firstChild;
    return ({ on, current }) => body.classList.toggle("on", current === undefined ? on : Math.abs(current) > 1e-9);
  } });

  const symbols = {
    resistor: still(30, line("M-30,0L-25,-10L-15,10L-5,-10L5,10L15,-10L25,10L30,0")),
    capacitor: still(5, line("M-5,-17V17M5,-17V17")),
    inductor: still(32, line("M-32,0" + "a8,9 0 0 1 16,0".repeat(4))),
    diode: diode("M12,-13V13"),
    zener: diode("M7,-16L12,-12V12L17,16"),
    led: diode("M12,-13V13", line("M-2,-18L6,-28M1,-28H6V-23M9,-18L17,-28M12,-28H17V-23", "c-thin")),
    switch: { half: 20, make: (g) => {
      g.innerHTML = `<path class="c-ink arm" d="M-20,0H20"/><circle class="c-ink c-paper" cx="-20" r="3.5"/><circle class="c-ink c-paper" cx="20" r="3.5"/>`;
      const arm = g.firstChild;
      let angle;
      return ({ on }) => { const goal = on ? 0 : -28; angle = angle === undefined ? goal : angle + (goal - angle) * 0.3; arm.setAttribute("transform", `rotate(${angle.toFixed(1)} -20 0)`); };
    } },
    mosfet: { half: 26, gate: -32, make: (g) => {
      g.innerHTML = line("M-26,0H-16V-14M16,-14V0H26M16,0H0V-13") + line("M-21,-14H-11M-5,-14H5M11,-14H21", "bar") + line("M-16,-14H16", "channel") + line("M-16,-21H16M0,-21V-32", "gate") + '<path class="c-solid" d="M0,-14L-5,-5H5Z"/>';
      const channel = g.querySelector(".channel"), gate = g.querySelector(".gate");
      return ({ on }) => { channel.style.opacity = on ? 1 : 0; gate.classList.toggle("on", on); };
    } },
    npn: { half: 26, gate: -32, make: (g) => {
      g.innerHTML = line("M-26,0H-18L-7,-16M7,-16L18,0H26") + line("M-16,-16H16M0,-16V-32", "gate") + '<path class="c-solid" d="M17,-1L8,-6L15,-11Z"/>';
      const gate = g.querySelector(".gate");
      return ({ on }) => gate.classList.toggle("on", on);
    } },
    dcsource: { half: 20, make: (g, turn) => { g.innerHTML = ring() + line("M4,0H14M9,-5V5") + line(turn % 180 ? "M-9,-5V5" : "M-14,0H-4"); return () => {}; } },
    battery: still(11, line("M11,-17V17M-3,-17V17") + line("M4,-8V8M-11,-8V8", "c-thick")),
    source: { half: 20, make: (g, turn, level) => { g.innerHTML = `${ring()}<path class="c-ink" d="M-11,0C-7,-13 -4,-13 0,0S7,13 11,0" transform="${level}"/>`; return () => {}; } },
    currentsource: still(20, ring() + line("M-12,0H9M3,-6L10,0L3,6")),
    ammeter: letter("A"), voltmeter: letter("V"), motor: letter("M"),
    lamp: { half: 20, make: (g) => {
      g.innerHTML = `<circle class="c-glow" r="30"/>${ring()}${line("M-14,-14L14,14M-14,14L14,-14")}`;
      return ({ level, rate, current }) => { g.firstChild.style.opacity = (0.45 * (current === undefined ? level : rate)).toFixed(3); };
    } },
    fuse: still(24, '<rect class="c-ink c-paper" x="-24" y="-8" width="48" height="16" rx="2"/>' + line("M-24,0H24", "c-thin")),
    block: still(34, '<rect class="c-ink c-paper" x="-34" y="-20" width="68" height="40" rx="3"/>'),
    // Two windings facing a core: leads step in from the terminals so rails above and below stay clear.
    transformer: { half: 0, windings: true, make: (g, sides, inverted) => {
      const coil = (side) => line(`M${side * 16},-32` + `a9,8 0 0 ${side < 0 ? 1 : 0} 0,16`.repeat(4));
      const dot = ([side, end]) => `<circle class="c-solid polarity" cx="${side * 25}" cy="${end * 22}" r="2.6"/>`;
      const [primary, secondary] = sides;
      g.innerHTML = coil(-1) + coil(1) + line("M-3,-32V32M3,-32V32", "c-thin") + dot([primary.side, -primary.down]) + dot([secondary.side, inverted ? -secondary.down : secondary.down]);
      return () => {};
    } },
    ground: { half: 0, single: true, ...{ make: (g) => { g.innerHTML = line("M0,0V14M-14,14H14M-9,20H9M-4,26H4"); return () => {}; } } },
    terminal: { half: 0, single: true, ...{ make: (g) => { g.innerHTML = '<circle class="c-ink c-paper" r="4.5"/>'; return () => {}; } } },
  };
  const names = Object.keys(symbols);
  const same = (a, b) => a[0] === b[0] && a[1] === b[1];
  const show = (p) => `[${p.join(", ")}]`;
  const within = (p, a, b) => (a[0] === b[0] ? p[0] === a[0] && p[1] > Math.min(a[1], b[1]) && p[1] < Math.max(a[1], b[1]) : p[1] === a[1] && p[0] > Math.min(a[0], b[0]) && p[0] < Math.max(a[0], b[0]));
  const point = (p) => Array.isArray(p) && p.length === 2 && p.every((v) => v >= 0 && v <= 12 && Number.isInteger(v * 2));
  const used = (spec) => !!spec.wires || Object.values(spec.parts || {}).some((p) => p?.from || p?.to);

  function validate(spec, error, nearest) {
    const grid = "must be [column, row] on the grid, both 0 or more, in whole or half steps, e.g. [2, 0]";
    if (spec.links?.length) error("links", "a schematic uses wires, not links; join terminals with wires: [ [[0, 0], [2, 0]] ] and give parts a current");
    if (spec.messages) error("messages", "do not work in a schematic; use a separate scene");
    for (const [id, p] of Object.entries(spec.parts || {})) {
      const path = `parts.${id}`, symbol = symbols[p?.kind];
      if (!symbol) { const guess = p?.kind && nearest(p.kind, names); error(`${path}.kind`, `unknown schematic symbol "${p?.kind}"${guess ? `; did you mean "${guess}"?` : ""} Allowed: ${names.join(", ")}`); continue; }
      if (symbol.single) { if (!point(p.at)) error(`${path}.at`, grid); continue; }
      if (!point(p.from) || !point(p.to)) { error(path, `needs from and to: the grid points of its two terminals; each ${grid}`); continue; }
      const span = Math.abs(p.from[0] - p.to[0]) + Math.abs(p.from[1] - p.to[1]);
      if (p.from[0] !== p.to[0] && p.from[1] !== p.to[1]) error(path, `runs diagonally from ${show(p.from)} to ${show(p.to)}; keep it in one row or one column`);
      else if (span < 1) error(path, "needs its terminals at least 1 grid step apart");
      if (!symbol.windings) {
        for (const key of ["secondary", "ratio"]) if (p[key] !== undefined) error(`${path}.${key}`, "belongs to a transformer only");
        continue;
      }
      const w = p.secondary, rows = (a) => [a.from[1], a.to[1]].sort((x, y) => x - y).join();
      const example = "e.g. from: [1, 0], to: [1, 1], secondary: { from: [2, 1], to: [2, 0] }";
      if (!w || typeof w !== "object" || !point(w.from) || !point(w.to)) error(`${path}.secondary`, `needs from and to, the second winding's terminals; ${example}`);
      else {
        for (const key of Object.keys(w)) if (!["from", "to", "current", "inverted"].includes(key)) error(`${path}.secondary.${key}`, "is not a field; use from, to, current, inverted");
        if (p.from[0] !== p.to[0] || w.from[0] !== w.to[0] || rows(p) !== rows(w) || Math.abs(p.from[0] - w.from[0]) < 1) error(path, `needs two vertical windings over the same rows, at least 1 column apart; ${example}`);
      }
      if (p.ratio !== undefined && !(Number.isFinite(p.ratio) && p.ratio > 0)) error(`${path}.ratio`, "must be secondary turns / primary turns, a number above 0, e.g. 0.1 to step down ten times");
      if (p.sub) error(`${path}.sub`, "does not fit beside the windings; use value or info");
    }
    (spec.wires || []).forEach((w, i) => {
      const path = `wires[${i}]`;
      if (!Array.isArray(w) || w.length < 2 || !w.every(point)) { error(path, `must list at least two grid points, e.g. [[0, 0], [2, 0]]; each ${grid}`); return; }
      w.forEach((p, k) => { if (k && (same(p, w[k - 1]) || (p[0] !== w[k - 1][0] && p[1] !== w[k - 1][1]))) error(path, `${show(w[k - 1])} to ${show(p)} is not horizontal or vertical; add the corner point`); });
    });
  }

  // Terminals and wire corners are nodes. A wire passing over a node joins it; two wires that merely cross do not join.
  function build(spec, report) {
    const list = Object.entries(spec.parts).flatMap(([id, p]) => [{ id, part: id, p, single: !!symbols[p.kind].single },
      ...(symbols[p.kind].windings ? [{ id: `${id}.secondary`, part: id, p: p.secondary, single: false }] : [])]);
    // An ideal transformer's ampere-turns cancel, so one winding's current gives the other's.
    const couplings = list.filter((c) => c.p.ratio).map((c) => ({ id: c.id, other: `${c.id}.secondary`, gain: (c.p.secondary.inverted ? -1 : 1) / c.p.ratio }));
    const nodes = [], index = new Map();
    const node = (p) => { const key = p.join(); if (!index.has(key)) { index.set(key, nodes.length); nodes.push({ p, degree: 0, parts: [] }); } return index.get(key); };
    for (const c of list) {
      c.a = node(c.single ? c.p.at : c.p.from); c.b = c.single ? c.a : node(c.p.to);
      for (const n of c.single ? [c.a] : [c.a, c.b]) { nodes[n].degree++; nodes[n].parts.push(c.id); }
    }
    const segments = (spec.wires || []).flatMap((w) => w.slice(1).map((p, k) => [w[k], p]));
    segments.flat().forEach(node);
    const edges = [], seen = new Set();
    for (const [a, b] of segments) {
      const stops = [a, ...nodes.map((n) => n.p).filter((p) => within(p, a, b)).sort((p, q) => Math.abs(p[0] - a[0]) + Math.abs(p[1] - a[1]) - Math.abs(q[0] - a[0]) - Math.abs(q[1] - a[1])), b];
      for (let k = 1; k < stops.length; k++) {
        const ends = [node(stops[k - 1]), node(stops[k])], key = [...ends].sort((x, y) => x - y).join();
        if (seen.has(key)) continue;
        seen.add(key); edges.push({ a: ends[0], b: ends[1] }); ends.forEach((n) => nodes[n].degree++);
      }
    }
    for (const c of list.filter((x) => !x.single)) {
      const mid = [(c.p.from[0] + c.p.to[0]) / 2, (c.p.from[1] + c.p.to[1]) / 2];
      const hit = segments.find(([a, b]) => within(mid, a, b)) || (nodes.some((n) => within(n.p, c.p.from, c.p.to)) && [nodes.find((n) => within(n.p, c.p.from, c.p.to)).p]);
      const other = list.find((o) => o !== c && !o.single && same(mid, [(o.p.from[0] + o.p.to[0]) / 2, (o.p.from[1] + o.p.to[1]) / 2]));
      if (other) report("error", `parts.${c.id}`, `sits on top of parts.${other.id}; give them different grid points`);
      else if (hit) report("error", `parts.${c.id}`, `something runs through it at ${show(hit.length > 1 ? mid : hit[0])}; route the wire around it, or end the wire at its terminal`);
    }
    for (const t of list.filter((x) => symbols[x.p.kind]?.windings)) {
      const [x0, x1] = [t.p.from[0], t.p.secondary.from[0]].sort((a, b) => a - b), [y0, y1] = [t.p.from[1], t.p.to[1]].sort((a, b) => a - b);
      const inside = ([a, b]) => Math.max(a[0], b[0]) > x0 && Math.min(a[0], b[0]) < x1 && Math.max(a[1], b[1]) > y0 && Math.min(a[1], b[1]) < y1;
      const intruder = list.find((o) => o.part !== t.part && inside(o.single ? [o.p.at, o.p.at] : [o.p.from, o.p.to]));
      if (intruder) report("error", `parts.${intruder.id}`, `sits between the windings of parts.${t.id}; move it outside`);
      else if (segments.some(inside)) report("error", `parts.${t.id}`, "a wire runs between its windings; route it around the transformer");
    }
    const net = nodes.map((_, i) => i), root = (i) => (net[i] === i ? i : (net[i] = root(net[i])));
    const grounds = list.filter((c) => c.p.kind === "ground");
    const joins = [...edges.map((e) => ({ n: [e.a, e.b], e })), ...grounds.slice(1).map((c) => ({ n: [grounds[0].a, c.a] }))];
    joins.forEach(({ n: [a, b] }) => { net[root(a)] = root(b); });
    for (const [i, n] of nodes.entries()) {
      if (n.degree === 1) report("error", n.parts.length ? `parts.${n.parts[0]}` : "wires", `loose end at ${show(n.p)}: nothing else is connected there; end a wire or another terminal on exactly that point`);
      n.net = root(i);
    }
    for (const c of list) if (!c.single && nodes[c.a].net === nodes[c.b].net) report("error", `parts.${c.id}`, "is short-circuited: wires join both of its terminals");
    // A spanning tree of the wires fixes each wire's current from what the parts inject.
    const order = [], visited = new Set();
    nodes.forEach((_, start) => {
      if (visited.has(start)) return;
      visited.add(start);
      const queue = [{ n: start }];
      while (queue.length) {
        const at = queue.shift(); order.push(at);
        for (const { n: [a, b], e } of joins) for (const [from, to, sign] of [[a, b, -1], [b, a, 1]]) if (from === at.n && !visited.has(to)) { visited.add(to); queue.push({ n: to, up: from, e, sign }); }
      }
    });
    const nets = new Map();
    for (const c of list.filter((x) => !x.single)) for (const [n, sign] of [[c.a, -1], [c.b, 1]]) { const k = nodes[n].net; if (!nets.has(k)) nets.set(k, []); nets.get(k).push({ id: c.id, sign, at: nodes[n].p }); }

    // Known part currents in; every other part's current, every wire's current and any imbalance out.
    function solve(known) {
      const I = { ...known }, open = new Set(nets.keys());
      for (let again = true; again;) {
        again = false;
        for (const k of open) {
          const unknown = nets.get(k).filter((t) => I[t.id] === undefined);
          if (unknown.length > 1) continue;
          open.delete(k);
          if (!unknown.length) continue;
          I[unknown[0].id] = -unknown[0].sign * nets.get(k).reduce((sum, t) => sum + t.sign * (I[t.id] || 0), 0); again = true;
        }
        for (const { id, other, gain } of couplings) {
          if (I[id] !== undefined && I[other] === undefined) { I[other] = I[id] * gain; again = true; }
          else if (I[other] !== undefined && I[id] === undefined) { I[id] = I[other] / gain; again = true; }
        }
      }
      const inflow = nodes.map(() => 0), wire = new Map();
      for (const c of list) if (!c.single) { inflow[c.a] -= I[c.id] || 0; inflow[c.b] += I[c.id] || 0; }
      for (const { n, up, e, sign } of [...order].reverse()) { if (up === undefined) continue; inflow[up] += inflow[n]; if (e) wire.set(e, inflow[n] * sign); }
      const unbalanced = [];
      for (const terminals of nets.values()) {
        if (terminals.some((t) => I[t.id] === undefined)) continue;
        const sum = terminals.reduce((x, t) => x + t.sign * I[t.id], 0), size = Math.max(...terminals.map((t) => Math.abs(I[t.id])));
        if (Math.abs(sum) > 0.01 * size + 1e-9) unbalanced.push({ at: terminals[0].at, terminals: terminals.map((t) => ({ id: t.id, into: t.sign * I[t.id] })) });
      }
      const mismatched = couplings.filter(({ id, other, gain }) => I[id] !== undefined && I[other] !== undefined
        && Math.abs(I[id] * gain - I[other]) > 0.01 * Math.max(Math.abs(I[id] * gain), Math.abs(I[other])) + 1e-9)
        .map(({ id, other, gain }) => ({ id, primary: I[id], secondary: I[other], expected: I[id] * gain }));
      return { I, wire, unbalanced, mismatched, missing: list.filter((c) => !c.single && I[c.id] === undefined).map((c) => c.id) };
    }
    return { list, nodes, edges, solve };
  }

  window.sceneCircuit = { symbols, used, validate, build };
})();
