// dm.scene: declare parts, links and a model; the engine owns layout, routing, motion, charts and
// controls. Reference: references/scene.md. Agents never supply coordinates beyond grid cells.
(() => {
  const NS = "http://www.w3.org/2000/svg";
  const COLORS = { cyan: "#39c5cf", orange: "#f0883e", green: "#3fb950", amber: "#e3b341", red: "#f85149", purple: "#a371f7", blue: "#58a6ff", muted: "#8b949e" };
  const PALETTE = ["cyan", "orange", "purple", "green", "amber", "blue", "red"];
  const HEAT = [[88, 166, 255], [57, 197, 207], [227, 179, 65], [240, 136, 62], [248, 81, 73]];
  // dash = [mark, gap]; speed in px/s at rate 1.
  const LINKS = {
    fluid: { color: "cyan", casing: 11, core: 6, dash: [7, 21], mark: 2.4, bright: true, speed: 150 },
    air: { color: "blue", casing: 0, core: 0, dash: [16, 14], mark: 2, speed: 190, streaks: true },
    heat: { color: "orange", casing: 0, core: 0, dash: [9, 9], mark: 2.6, speed: 70, wavy: true },
    power: { color: "amber", casing: 0, core: 2, dash: [0.1, 17], mark: 5, speed: 170 },
    signal: { color: "purple", casing: 0, core: 1.2, dash: [0.1, 34], mark: 5.5, speed: 130, dashed: true },
    data: { color: "blue", casing: 0, core: 1.5, dash: [9, 19], mark: 4, speed: 170 },
    mechanical: { color: "muted", casing: 6, core: 2.5, dash: [3, 9], mark: 2.5, bright: true, speed: 110 },
  };
  const KEYS = {
    scene: ["title", "params", "init", "update", "timeScale", "duration", "timeUnit", "tempRange", "layout", "parts", "wires", "links", "messages", "charts", "steps"],
    message: ["id", "at", "from", "to", "label", "takes", "lost", "color"],
    param: ["label", "min", "max", "value", "step", "unit", "options"],
    part: ["kind", "label", "sub", "info", "at", "value", "temp", "rate", "level", "on", "alert", "color", "values", "mark", "from", "to", "current", "secondary", "ratio"],
    link: ["id", "from", "to", "kind", "label", "value", "rate", "temp", "color"],
    chart: ["title", "unit", "y", "series", "window", "limit", "x", "xlabel", "mark", "colors"],
    step: ["title", "text", "focus", "set", "play", "takes"],
  };
  // Words that justify a physical symbol. A symbol that depicts another thing misleads more than none.
  const NAMES = {
    battery: /batter|\bcells?\b|\bpack\b|accumulator/i, capacitor: /capaci|\bcap\b|\bC\d*\b/i, inductor: /induct|choke|coil|\bL\d*\b/i,
    resistor: /resist|shunt|\bR\d*\b/i, diode: /diode|rectif|\bD\d*\b/i, mosfet: /mosfet|\bfet\b|transistor|\bQ\d*\b/i, switch: /switch|relay|contactor|breaker/i,
    transformer: /transformer|xfmr/i, source: /source|supply|mains|grid|generator|\bAC\b/i, dcsource: /source|supply|\bDC\b/i,
    motor: /motor|engine|servo|drive/i, pump: /pump/i, fan: /\bfans?\b|blower/i, radiator: /radiator|heat ?(sink|exchanger)|cooler/i,
    tank: /tank|reservoir|vessel|bucket|basin|\bcup\b/i, valve: /valve|\btap\b/i, heater: /heat|burner|boiler|furnace|oven/i, lamp: /lamp|light|\bleds?\b|bulb/i,
    sensor: /sens|probe|thermo|detector|camera|encoder|meter/i, controller: /control|\becu\b|\bplc\b|\bpid?\b|thermostat/i,
    chip: /chip|\b[cgt]pu\b|\bmcu\b|processor|\bsoc\b|fpga|asic|\bic\b/i,
  };
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const { put, plain, bare } = window.mathText;
  const s$ = (tag, attrs = {}, parent, text) => {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, k === "aria-label" ? plain(v) : v);
    if (text !== undefined) put(node, text);
    parent?.append(node);
    return node;
  };
  const h$ = (tag, cls, parent, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) put(node, text);
    parent?.append(node);
    return node;
  };
  const isColour = (c) => c in COLORS || CSS.supports("color", c);
  const colour = (c) => COLORS[c] || (isColour(c) ? c : COLORS.muted);
  const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const show = (v) => (typeof v === "number" ? String(+v.toPrecision(3)) : v === undefined || v === null ? "" : String(v));

  function heat(v) {
    const x = clamp(v, 0, 1) * (HEAT.length - 1), i = Math.min(HEAT.length - 2, Math.floor(x));
    return `rgb(${HEAT[i].map((c, k) => Math.round(c + (HEAT[i + 1][k] - c) * (x - i))).join(",")})`;
  }

  function nearest(word, options) {
    const distance = (a, b) => {
      let row = Array.from({ length: b.length + 1 }, (_, i) => i);
      for (let i = 1; i <= a.length; i++) {
        const next = [i];
        for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        row = next;
      }
      return row[b.length];
    };
    const best = options.map((o) => [distance(String(word).toLowerCase(), o.toLowerCase()), o]).sort((a, b) => a[0] - b[0])[0];
    return best && best[0] <= Math.max(1, String(word).length / 2) ? best[1] : null;
  }

  function wrap(text, max, lines = 2) {
    const out = [""], size = (line) => bare(line).length;
    for (const word of String(text).split(/[ \t\n]+/)) {
      const last = out.at(-1);
      if (!last || (size(last) + size(word) + 1) <= max) out[out.length - 1] = last ? `${last} ${word}` : word;
      else out.push(word);
    }
    if (out.length <= lines && out.every((l) => size(l) <= max)) return { lines: out, clipped: false };
    const kept = out.slice(0, lines).map((l) => (size(l) > max ? `${l.slice(0, max - 1)}…` : l));
    if (out.length > lines && !kept.at(-1).endsWith("…")) kept[lines - 1] = `${kept[lines - 1].slice(0, max - 1)}…`;
    return { lines: kept, clipped: true };
  }

  // -- validation: every message names the path and the fix ------------------
  function validate(spec, report) {
    const error = (path, message) => report("error", path, message);
    const known = (path, value, keys) => {
      for (const key of Object.keys(value)) {
        if (keys.includes(key)) continue;
        const guess = nearest(key, keys);
        error(`${path}.${key}`, `unknown key${guess ? `; did you mean "${guess}"?` : ""} Allowed: ${keys.join(", ")}`);
      }
    };
    if (!isObject(spec)) { error("scene", "must be one JavaScript object: { parts: {...}, links: [...] }"); return; }
    known("scene", spec, KEYS.scene);
    const chartOnly = spec.parts === undefined && spec.charts?.length && !spec.links?.length;
    if (!chartOnly && (!isObject(spec.parts) || !Object.keys(spec.parts).length)) { error("scene.parts", 'needs at least one part, e.g. parts: { pump: { kind: "pump", label: "Pump" } }; only a scene of charts may omit them'); return; }
    for (const [name, list] of [["links", spec.links], ["charts", spec.charts], ["steps", spec.steps]]) {
      if (list !== undefined && !Array.isArray(list)) error(`scene.${name}`, "must be an array: [ {...}, {...} ]");
    }
    if (spec.update !== undefined && typeof spec.update !== "function") error("scene.update", "must be a function: update(s, dt) { ... }");
    if (spec.params !== undefined && !isObject(spec.params)) error("scene.params", "must be an object keyed by name");
    for (const [id, p] of Object.entries(isObject(spec.params) ? spec.params : {})) {
      const path = `params.${id}`;
      if (!isObject(p)) { error(path, "must be an object with a value"); continue; }
      known(path, p, KEYS.param);
      if (id === "t") error(path, '"t" is reserved for simulated seconds; rename it');
      if (p.options) {
        const names = Array.isArray(p.options) ? p.options : Object.keys(p.options);
        if (!names.includes(p.value)) error(`${path}.value`, `must be one of the options: ${names.join(", ")}`);
      } else if (typeof p.value === "number") {
        if (!(p.min < p.max)) error(path, "a number needs min and max with min < max");
        else if (p.value < p.min || p.value > p.max) error(`${path}.value`, `must be between min ${p.min} and max ${p.max}`);
      } else if (typeof p.value !== "boolean") error(`${path}.value`, "must be a number (with min, max), a boolean, or one of options");
    }
    if (spec.messages !== undefined && !Array.isArray(spec.messages) && typeof spec.messages !== "function") error("scene.messages", "must be an array, or s => [ ... ] when it depends on a parameter");
    if (spec.duration !== undefined && !(spec.duration > 0)) error("scene.duration", "must be the length of the run in simulated seconds, above 0");
    else if (spec.duration !== undefined && spec.messages) error("scene.duration", "is set by the messages; delete it");
    const schematic = window.sceneCircuit.used(spec);
    const ids = Object.keys(spec.parts || {}), placed = ids.filter((id) => spec.parts[id]?.at), cells = {};
    if (schematic) window.sceneCircuit.validate(spec, error, nearest);
    else if (placed.length && placed.length < ids.length) error("parts", `give every part "at" or none; missing on: ${ids.filter((id) => !spec.parts[id]?.at).join(", ")}`);
    for (const id of ids) {
      const p = spec.parts[id], path = `parts.${id}`;
      if (!isObject(p)) { error(path, "must be an object"); continue; }
      known(path, p, KEYS.part);
      if (schematic) continue;
      if (p.current !== undefined) error(`${path}.current`, "works only in a schematic, where every part has from and to and wires join them");
      const names = ["box", ...Object.keys(window.sceneGlyphs), "cells"];
      if (p.kind !== undefined && !names.includes(p.kind)) {
        const guess = nearest(p.kind, names);
        error(`${path}.kind`, `unknown kind "${p.kind}"${guess ? `; did you mean "${guess}"?` : ""} Allowed: ${names.join(", ")}`);
      }
      if (p.kind === "cells" && !Array.isArray(p.values) && typeof p.values !== "function") error(`${path}.values`, 'kind "cells" needs values: s => [ ... ]');
      if (p.at !== undefined) {
        if (!Array.isArray(p.at) || p.at.length !== 2 || !p.at.every((v) => Number.isFinite(v) && v >= 0 && v <= 12)) error(`${path}.at`, "must be [column, row], both starting at 0, e.g. [2, 0]; these are grid cells, not pixels");
        else if (cells[p.at]) error(`${path}.at`, `same cell as parts.${cells[p.at]}`);
        else cells[p.at] = id;
      }
    }
    const linkIds = [];
    (Array.isArray(spec.links) ? spec.links : []).forEach((l, i) => {
      const path = `links[${i}]`;
      if (!isObject(l)) { error(path, "must be an object"); return; }
      known(path, l, KEYS.link);
      if (l.id) linkIds.push(l.id);
      for (const end of ["from", "to"]) {
        if (ids.includes(l[end])) continue;
        const guess = l[end] && nearest(l[end], ids);
        error(`${path}.${end}`, `"${l[end]}" is not a part${guess ? `; did you mean "${guess}"?` : ""} Parts: ${ids.join(", ")}`);
      }
      if (l.from && l.from === l.to) error(path, "links a part to itself");
      if (l.kind !== undefined && !LINKS[l.kind]) error(`${path}.kind`, `unknown kind "${l.kind}". Allowed: ${Object.keys(LINKS).join(", ")}`);
    });
    (Array.isArray(spec.charts) ? spec.charts : []).forEach((c, i) => {
      const path = `charts[${i}]`;
      if (!isObject(c)) { error(path, "must be an object"); return; }
      known(path, c, KEYS.chart);
      if (!isObject(c.series) || !Object.values(c.series).length || !Object.values(c.series).every((f) => typeof f === "function")) {
        error(`${path}.series`, c.x ? 'must be { "Name": (x, s) => number }' : 'must be { "Name": s => number }');
      }
      if (c.x !== undefined && !(Array.isArray(c.x) && c.x[0] < c.x[1])) error(`${path}.x`, "must be [min, max]");
      if (c.y !== undefined && !(Array.isArray(c.y) && c.y[0] < c.y[1])) error(`${path}.y`, "must be [min, max]");
    });
    (Array.isArray(spec.steps) ? spec.steps : []).forEach((step, i) => {
      const path = `steps[${i}]`;
      if (!isObject(step)) { error(path, "must be an object"); return; }
      known(path, step, KEYS.step);
      if (!step.title || !step.text) error(path, "needs a title and a text");
      if (step.play !== undefined && !(Array.isArray(step.play) && step.play[0] >= 0 && step.play[0] < step.play[1])) error(`${path}.play`, "must be [from, to] in simulated seconds");
      else if (step.play && spec.duration > 0 && step.play[1] > spec.duration) error(`${path}.play`, `ends after the run, which lasts ${spec.duration}; raise duration or shorten it`);
      if (step.takes !== undefined && !(step.takes > 0)) error(`${path}.takes`, "must be the real seconds the step lasts, above 0");
      else if (step.takes !== undefined && !timedBy(spec)) error(`${path}.takes`, "sets how long play: [from, to] lasts; add play");
      for (const id of step.focus || []) if (!ids.includes(id) && !linkIds.includes(id)) error(`${path}.focus`, `"${id}" is not a part or link id. Parts: ${ids.join(", ")}`);
      for (const [id, value] of Object.entries(step.set || {})) {
        const p = spec.params?.[id];
        if (!p) error(`${path}.set.${id}`, `not a parameter. Parameters: ${Object.keys(spec.params || {}).join(", ")}`);
        else if (p.options ? !(Array.isArray(p.options) ? p.options : Object.keys(p.options)).includes(value)
          : typeof value !== typeof p.value || (typeof value === "number" && (value < p.min || value > p.max))) error(`${path}.set.${id}`, `${JSON.stringify(value)} is outside what params.${id} allows`);
      }
    });
  }

  // A timed scene plays a run of known length and holds at its end; any other scene runs on for ever.
  const timedBy = (spec) => !!spec.messages || spec.duration !== undefined || (Array.isArray(spec.steps) && spec.steps.some((st) => st?.play));

  // Messages for one set of parameter values, checked, with default travel times and the total duration.
  function planFor(spec, values, report) {
    const known = Object.keys(spec.parts), raw = typeof spec.messages === "function" ? spec.messages({ ...values, t: 0 }) : spec.messages;
    if (!Array.isArray(raw) || !raw.length) { report("error", "messages", "must give at least one { at, from, to, label }"); return { list: [], end: 1 }; }
    const usual = Math.max(0, ...raw.map((m) => +m?.at || 0)) / 7 || 1;
    const list = raw.map((m, i) => {
      const path = `messages[${i}]`;
      if (!isObject(m)) { report("error", path, "must be an object"); return null; }
      for (const key of Object.keys(m)) if (!KEYS.message.includes(key)) { const guess = nearest(key, KEYS.message); report("error", `${path}.${key}`, `unknown key${guess ? `; did you mean "${guess}"?` : ""} Allowed: ${KEYS.message.join(", ")}`); }
      if (!(m.at >= 0)) report("error", `${path}.at`, "must be the sending time in simulated seconds");
      if (m.takes !== undefined && !(m.takes > 0)) report("error", `${path}.takes`, "must be a travel time above 0");
      for (const end of ["from", "to"]) if (!known.includes(m[end])) report("error", `${path}.${end}`, `"${m[end]}" is not a part. Parts: ${known.join(", ")}`);
      if (m.from === m.to) report("error", path, "goes from a part to itself; show a local change with that part's value");
      return { ...m, label: String(m.label ?? m.id ?? ""), name: String(m.id ?? m.label ?? ""), takes: m.takes || usual, lost: !!m.lost };
    }).filter(Boolean);
    return { list, end: Math.max(...list.map((m) => m.at + m.takes)) + usual * 0.5 };
  }

  // -- grid placement when the author gives none ------------------------------
  function place(spec) {
    const ids = Object.keys(spec.parts), links = spec.links || [];
    if (!ids.length) return {};
    if (spec.parts[ids[0]].at) return Object.fromEntries(ids.map((id) => [id, spec.parts[id].at]));
    const flows = links.filter((l) => l.kind !== "signal");
    const next = (id) => flows.filter((l) => l.from === id).map((l) => l.to);
    // The longest closed circuit becomes a ring; parts outside it sit beside the part they connect to.
    let ring = spec.layout === "loop" ? ids : [];
    if (!spec.layout) {
      const walk = (trail) => {
        for (const to of next(trail.at(-1))) {
          if (to === trail[0] && trail.length > ring.length) ring = [...trail];
          else if (!trail.includes(to) && trail.length < 12) walk([...trail, to]);
        }
      };
      if (ids.length <= 12) ids.forEach((id) => walk([id]));
      if (ring.length < 4 || ring.length < ids.length / 2) ring = [];
    }
    if (ring.length) {
      const first = Math.max(0, ring.indexOf(ids[0])), order = [...ring.slice(first), ...ring.slice(0, first)];
      const top = Math.ceil(order.length / 2), under = order.length - top, inset = (top - under) / 2;
      const at = Object.fromEntries(order.map((id, i) => [id, i < top ? [i, 0] : [inset + under - 1 - (i - top), 1]]));
      const free = ([c, r]) => !Object.values(at).some((o) => o[1] === r && Math.abs(o[0] - c) < 1);
      for (let pending = ids.filter((id) => !at[id]), pass = 0; pending.length; pending = pending.filter((id) => !at[id]), pass++) {
        const id = pending.find((x) => links.some((l) => (l.from === x && at[l.to]) || (l.to === x && at[l.from]))) || pending[0];
        const touch = links.filter((l) => l.from === id || l.to === id).map((l) => at[l.from === id ? l.to : l.from]).find(Boolean) || [0, 0];
        const [c, r] = touch, spans = Object.values(at).map((o) => o[0]);
        const wide = (x) => Math.max(...spans, x) - Math.min(...spans, x) >= 5;
        const near = c > (top - 1) / 2 ? [[c + 1, r], [c - 1, r]] : [[c - 1, r], [c + 1, r]];
        const options = [...near.filter(([x]) => !wide(x)), [c, r ? r + 1 : r - 1], [c, r ? r - 1 : r + 1]];
        at[id] = options.find(free) || [c, Math.max(...Object.values(at).map((o) => o[1])) + 1];
      }
      const c0 = Math.min(...Object.values(at).map((o) => o[0])), r0 = Math.min(...Object.values(at).map((o) => o[1]));
      return Object.fromEntries(Object.entries(at).map(([id, [c, r]]) => [id, [c - c0, r - r0]]));
    }
    if (spec.layout === "row") return Object.fromEntries(ids.map((id, i) => [id, [i, 0]]));
    const depth = Object.fromEntries(ids.map((id) => [id, 0]));
    const seen = new Set(), done = new Set(), back = new Set();
    const visit = (id) => {
      seen.add(id);
      for (const l of links.filter((x) => x.from === id)) {
        if (!seen.has(l.to)) visit(l.to);
        else if (!done.has(l.to)) back.add(l);
      }
      done.add(id);
    };
    ids.forEach((id) => { if (!seen.has(id)) visit(id); });
    for (let pass = 0; pass < ids.length; pass++) {
      for (const l of links) if (!back.has(l)) depth[l.to] = Math.max(depth[l.to], depth[l.from] + 1);
    }
    const layers = [];
    ids.forEach((id) => (layers[depth[id]] ??= []).push(id));
    const tall = Math.max(...layers.map((l) => l.length));
    return Object.fromEntries(layers.flatMap((layer, c) => layer.map((id, r) => [id, [c, r + (tall - layer.length) / 2]])));
  }

  // -- orthogonal routing: Dijkstra over lanes beside and between the cards ---
  function routeAll(links, rects, W, H) {
    const STUB = 15, boxes = Object.values(rects);
    const uniq = (list, hi) => [...new Set(list.map((v) => Math.round(v)))].filter((v) => v >= 5 && v <= hi - 5).sort((a, b) => a - b);
    const offsets = [0, -20, 20];
    const xs = uniq(boxes.flatMap((r) => [r.x - STUB, r.x + r.w + STUB, r.x - STUB - 12, r.x + r.w + STUB + 12, ...offsets.map((o) => r.x + r.w / 2 + o)]), W);
    const ys = uniq(boxes.flatMap((r) => [r.y - STUB, r.y + r.h + STUB, r.y - STUB - 12, r.y + r.h + STUB + 12, ...offsets.map((o) => r.y + r.h / 2 + o)]), H);
    const blocked = (x, y) => boxes.some((r) => x > r.x - 9 && x < r.x + r.w + 9 && y > r.y - 9 && y < r.y + r.h + 9);
    const DIRS = [[1, 0], [0, 1], [-1, 0], [0, -1]];
    const ports = (r) => offsets.flatMap((o) => [
      { px: r.x + r.w, py: r.y + r.h / 2 + o, dir: 0 }, { px: r.x + r.w / 2 + o, py: r.y + r.h, dir: 1 },
      { px: r.x, py: r.y + r.h / 2 + o, dir: 2 }, { px: r.x + r.w / 2 + o, py: r.y, dir: 3 },
    ].map((p) => ({ ...p, px: Math.round(p.px), py: Math.round(p.py), cost: Math.abs(o) * 0.6 })));
    const usedPorts = new Set(), usedEdges = new Map(), usedPoints = new Map();
    const span = (l) => { const a = rects[l.from], b = rects[l.to]; return Math.abs(a.x + a.w / 2 - b.x - b.w / 2) + Math.abs(a.y + a.h / 2 - b.y - b.h / 2); };
    const routes = new Map();
    for (const link of [...links].sort((a, b) => span(a) - span(b))) {
      const near = (v, list) => list.reduce((best, x, i) => (Math.abs(x - v) < Math.abs(list[best] - v) ? i : best), 0);
      const cell = (p) => {
        const x = near(p.px + DIRS[p.dir][0] * STUB, xs), y = near(p.py + DIRS[p.dir][1] * STUB, ys);
        const off = p.dir % 2 ? Math.abs(xs[x] - p.px) : Math.abs(ys[y] - p.py);
        return off > 1.5 || blocked(xs[x], ys[y]) ? null : { ...p, x, y };
      };
      const open = (r) => ports(r).map(cell).filter(Boolean).map((p) => ({ ...p, cost: p.cost + (usedPorts.has(`${p.px},${p.py}`) ? 400 : 0) }));
      const key = (x, y, d) => (y * xs.length + x) * 4 + d;
      const cost = new Map(), from = new Map(), heap = [];
      const push = (k, c, parent) => {
        if (c >= (cost.get(k) ?? Infinity)) return;
        cost.set(k, c); from.set(k, parent);
        let i = heap.push([c, k]) - 1;
        while (i && heap[(i - 1) >> 1][0] > heap[i][0]) { [heap[i], heap[(i - 1) >> 1]] = [heap[(i - 1) >> 1], heap[i]]; i = (i - 1) >> 1; }
      };
      const pop = () => {
        const top = heap[0], last = heap.pop();
        if (heap.length) {
          heap[0] = last;
          for (let i = 0; ;) {
            let j = 2 * i + 1;
            if (j >= heap.length) break;
            if (j + 1 < heap.length && heap[j + 1][0] < heap[j][0]) j++;
            if (heap[j][0] >= heap[i][0]) break;
            [heap[i], heap[j]] = [heap[j], heap[i]]; i = j;
          }
        }
        return top;
      };
      const starts = open(rects[link.from]), goals = open(rects[link.to]);
      starts.forEach((p) => push(key(p.x, p.y, p.dir), p.cost, p));
      let best = null;
      while (heap.length) {
        const [c, k] = pop();
        if (c > cost.get(k)) continue;
        if (best && c >= best.cost) break;
        const d = k % 4, cellIndex = (k - d) / 4, x = cellIndex % xs.length, y = (cellIndex - x) / xs.length;
        for (const g of goals) {
          if (g.x !== x || g.y !== y) continue;
          const turn = (d + 2) % 4 === g.dir ? 0 : d === g.dir ? 900 : 45;
          if (!best || c + g.cost + turn < best.cost) best = { cost: c + g.cost + turn, k, goal: g };
        }
        for (let nd = 0; nd < 4; nd++) {
          if ((nd + 2) % 4 === d) continue;
          const nx = x + DIRS[nd][0], ny = y + DIRS[nd][1];
          if (nx < 0 || ny < 0 || nx >= xs.length || ny >= ys.length) continue;
          if (blocked((xs[x] + xs[nx]) / 2, (ys[y] + ys[ny]) / 2) || blocked(xs[nx], ys[ny])) continue;
          const length = Math.abs(xs[nx] - xs[x]) + Math.abs(ys[ny] - ys[y]);
          const edge = nd % 2 ? `v${x},${Math.min(y, ny)}` : `h${Math.min(x, nx)},${y}`;
          const crossing = usedPoints.get(`${nx},${ny}`);
          const edgeLane = nd % 2 ? Math.min(xs[x], W - xs[x]) < 34 : Math.min(ys[y], H - ys[y]) < 40;
          push(key(nx, ny, nd), c + length * (edgeLane ? 1.9 : 1) + (nd === d ? 0 : 45) + (usedEdges.has(edge) ? 60 + length * 5 : 0) + (crossing ? 50 : 0), k);
        }
      }
      if (!best) { routes.set(link, null); continue; }
      const cells = [];
      let k = best.k;
      while (typeof k === "number") { const d = k % 4, i = (k - d) / 4; cells.unshift([i % xs.length, Math.floor(i / xs.length)]); k = from.get(k); }
      const start = k;
      cells.forEach(([x, y], i) => {
        usedPoints.set(`${x},${y}`, 1);
        const prev = cells[i - 1];
        if (prev) usedEdges.set(prev[0] === x ? `v${x},${Math.min(y, prev[1])}` : `h${Math.min(x, prev[0])},${y}`, 1);
      });
      usedPorts.add(`${start.px},${start.py}`); usedPorts.add(`${best.goal.px},${best.goal.py}`);
      const raw = [[start.px, start.py], ...cells.map(([x, y]) => [xs[x], ys[y]]), [best.goal.px, best.goal.py]];
      routes.set(link, raw.filter((p, i) => !i || i === raw.length - 1 || !((raw[i - 1][0] === p[0] && p[0] === raw[i + 1][0]) || (raw[i - 1][1] === p[1] && p[1] === raw[i + 1][1]))));
    }
    return routes;
  }

  function rounded(points, radius = 14) {
    let d = `M${points[0]}`;
    for (let i = 1; i < points.length - 1; i++) {
      const [a, b, c] = [points[i - 1], points[i], points[i + 1]];
      const r = Math.min(radius, Math.hypot(b[0] - a[0], b[1] - a[1]) / 2, Math.hypot(c[0] - b[0], c[1] - b[1]) / 2);
      const toward = (p) => { const n = Math.hypot(p[0] - b[0], p[1] - b[1]) || 1; return [b[0] + ((p[0] - b[0]) / n) * r, b[1] + ((p[1] - b[1]) / n) * r]; };
      d += `L${toward(a)}Q${b} ${toward(c)}`;
    }
    return `${d}L${points.at(-1)}`;
  }

  function wavy(path, amp = 4, period = 18) {
    const length = path.getTotalLength();
    let d = "";
    for (let at = 0; at <= length; at += 2) {
      const p = path.getPointAtLength(at), q = path.getPointAtLength(Math.min(length, at + 0.5)), o = path.getPointAtLength(Math.max(0, at - 0.5));
      const n = Math.hypot(q.x - o.x, q.y - o.y) || 1, w = amp * Math.sin((at / period) * Math.PI * 2) * Math.min(1, at / 12, (length - at) / 12);
      d += `${d ? "L" : "M"}${(p.x - ((q.y - o.y) / n) * w).toFixed(1)},${(p.y + ((q.x - o.x) / n) * w).toFixed(1)}`;
    }
    return d;
  }

  function niceTicks(lo, hi, count) {
    const raw = (hi - lo) / count, mag = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((v) => v >= raw * 0.999);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-6; v += step) out.push(+v.toPrecision(10));
    return out;
  }

  // Given the gap between ticks, neighbouring ticks stay distinct even far from zero.
  function seconds(v, span, unitName, gap) {
    const [unit, scale] = unitName ? [unitName, 1] : span >= 1 ? ["s", 1] : span >= 1e-3 ? ["ms", 1e3] : span >= 1e-6 ? ["µs", 1e6] : ["ns", 1e9];
    return `${gap ? +(v * scale).toFixed(clamp(1 - Math.floor(Math.log10(gap * scale)), 0, 9)) : show(v * scale)} ${unit}`;
  }
  const gapOf = (ticks) => (ticks.length > 1 ? ticks[1] - ticks[0] : 0);
  const mix = (a, b, k) => a + (b - a) * k;
  const easeInOut = (k) => (k < 0.5 ? 4 * k ** 3 : 1 - (2 - 2 * k) ** 3 / 2);

  // A slider step of 1, 2 or 5 times a power of ten, about a hundred steps across the range.
  function stepOf(p) {
    if (p.step) return p.step;
    const raw = (p.max - p.min) / 100, mag = 10 ** Math.floor(Math.log10(raw) + 1e-9);
    return +([1, 2, 5, 10].map((m) => m * mag).find((v) => v >= raw * 0.999)).toPrecision(6);
  }

  // Hot and cold series keep their expected colours; the rest take unused ones in order.
  function seriesColours(names, chosen = {}) {
    const fixed = names.map((n) => chosen[n] || (/\b(hot|heat)/i.test(n) ? "orange" : /\b(cold|cool)/i.test(n) ? "cyan" : null));
    const spare = PALETTE.filter((c) => !fixed.includes(c));
    return fixed.map((c, i) => colour(c && fixed.indexOf(c) === i ? c : spare.shift() || "muted"));
  }

  function scene(spec) {
    const problems = [];
    const report = (level, path, message) => {
      message = plain(message);
      if (!problems.some((p) => p.path === path && p.message === message)) problems.push({ level, path, message });
    };
    window.__scene = { problems };
    validate(spec, report);
    const fatal = () => problems.some((p) => p.level === "error");
    const errorPanel = h$("div", "scene-errors");
    errorPanel.setAttribute("role", "alert");
    const showErrors = () => {
      errorPanel.replaceChildren(h$("strong", "", null, "This scene needs a fix"));
      for (const p of problems.filter((x) => x.level === "error").slice(0, 6)) {
        const row = h$("div", "", errorPanel);
        h$("code", "", row, p.path);
        row.append(` ${p.message}`);
      }
      if (!errorPanel.isConnected) document.body.prepend(errorPanel);
    };
    if (fatal()) { showErrors(); return; }
    spec.parts ??= {};

    const params = spec.params || {}, timeline = !!spec.messages, timed = timedBy(spec);
    const extremes = (p) => (p.options ? (Array.isArray(p.options) ? p.options : Object.keys(p.options)).filter((o) => o !== p.value) : typeof p.value === "boolean" ? [!p.value] : [p.min, p.max]);
    const defaults = Object.fromEntries(Object.entries(params).map(([id, p]) => [id, p.value]));
    const planned = new Set(), asked = new Set();
    const plan = (values) => {
      if (!timeline) return null;
      const made = planFor(spec, values, report);
      made.list.forEach((m) => planned.add(m.name));
      return made;
    };
    if (timeline) {
      // Every direction a message ever travels needs a line, whichever scenario is showing.
      try {
        spec.links = [...(spec.links || [])];
        for (const values of [defaults, ...Object.entries(params).flatMap(([id, p]) => extremes(p).map((v) => ({ ...defaults, [id]: v })))]) {
          for (const { from, to } of plan(values).list) {
            if (spec.links.some((l) => l.from === from && l.to === to)) continue;
            spec.links.push({ from, to, kind: spec.links.some((l) => l.from === to && l.to === from) ? "signal" : "data", rate: 0 });
          }
        }
      } catch (error) { report("error", "messages", `threw ${error.message}`); }
      if (fatal()) { showErrors(); return; }
    }
    const circuit = window.sceneCircuit.used(spec) ? window.sceneCircuit.build(spec, report) : null;
    if (fatal()) { showErrors(); return; }
    const links = spec.links || [], charts = spec.charts || [], steps = spec.steps || [];
    const first = plan(defaults);
    const duration = timed && !timeline ? spec.duration ?? Math.max(...steps.map((st) => st.play?.[1] || 0)) : null;
    const lengthOf = (state) => duration ?? state.plan.end;
    const timeScale = spec.timeScale || (first ? first.end / clamp(first.list.length * 1.3, 5, 16) : timed ? duration / 8 : 1), tempRange = spec.tempRange || [20, 90];
    if (timed) {
      const length = duration ?? first.end, real = length / timeScale;
      if (!(real >= 1 && real <= 120)) {
        report("error", "scene.timeScale", `plays the ${+length.toPrecision(3)} long run in ${+real.toPrecision(3)} real seconds; delete timeScale, and the engine picks a readable pace`);
        showErrors();
        return;
      }
    }
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const fresh = (values) => {
      const state = { ...structuredClone(typeof spec.init === "function" ? spec.init(values) : spec.init || {}), ...values, t: 0 };
      if (timeline) {
        const made = plan(values);
        const count = (name, ready_) => { asked.add(name); return made.list.filter((m) => m.name === name && ready_(m)).length; };
        Object.defineProperties(state, {
          plan: { value: made },
          sent: { value: (name) => count(name, (m) => state.t >= m.at) },
          got: { value: (name) => count(name, (m) => !m.lost && state.t >= m.at + m.takes) },
        });
      }
      return state;
    };
    const run = (s, dt) => { spec.update?.(s, dt); s.t += dt; };

    // Author functions run through ev, so one bad accessor is reported instead of stopping the scene.
    function ev(path, v, s, ...rest) {
      if (typeof v !== "function") return v;
      try { return rest.length ? v(...rest, s) : v(s); } catch (error) { report("error", path, `threw ${error.message}`); return undefined; }
    }
    function num(path, v, s, fallback, ...rest) {
      const out = ev(path, v, s, ...rest);
      if (out === undefined && v === undefined) return fallback;
      if (typeof out === "boolean") return out ? 1 : 0;
      if (Number.isFinite(out)) return out;
      report("error", path, `returned ${out}; it must return a number. s has: ${Object.keys(s).join(", ")}`);
      return fallback;
    }

    let s = fresh(defaults);
    try { run(s, 0); s.t = 0; } catch (error) { report("error", "update", `threw ${error.message}`); showErrors(); return; }

    // -- DOM --------------------------------------------------------------------
    const stage = h$("div", "stage scene-stage", document.body);
    const view = h$("div", "scene-view", stage);
    const svg = s$("svg", { class: "scene", role: "img", "aria-label": spec.title || Object.values(spec.parts).map((p) => p.label || "").join(", ") }, view);
    const tip = h$("div", "scene-tip", view);
    tip.hidden = true;
    const map = h$("div", "scene-map", view);
    map.setAttribute("aria-hidden", "true");
    view.hidden = !Object.keys(spec.parts).length;
    const usesTemp = [...Object.values(spec.parts), ...links].some((x) => x.temp !== undefined);
    if (usesTemp) {
      const key = h$("div", "scene-key", view);
      h$("span", "", key, `${tempRange[0]}°`); h$("i", "", key); h$("span", "", key, `${tempRange[1]}°`);
    }

    const parts = Object.entries(spec.parts).map(([id, p]) => {
      const [tone, make] = circuit ? ["#dbe3ec", null] : window.sceneGlyphs[p.kind] || ["cyan", null];
      const attached = links.map((l, i) => [l, i]).filter(([l]) => (l.from === id || l.to === id) && l.rate !== undefined);
      return { id, p, tone: colour(p.color || tone), make, attached, phase: 0, live: {}, valueRows: 1, valueChars: 18 };
    });
    const byId = Object.fromEntries(parts.map((p) => [p.id, p]));
    const flows = links.map((l, i) => ({ l, i, style: LINKS[l.kind || "fluid"], phase: 0, live: {} }));
    const placed = circuit ? {} : place(spec);
    let home = null, grid = placed, rects = {}, focus = null, hovered = null, couriers = null;

    // The smallest scale for a drawing: its smallest text (see widget.css) stays at least 8px.
    const smallest = parts.some(({ p }) => p.sub || p.kind === "cells") ? 10.5 : timeline || links.some((l) => l.label || l.value !== undefined) ? 11 : 12.5;
    const READABLE = 8 / smallest;
    const crowded = () => stage.scrollHeight > stage.clientHeight + 1;

    // Fullscreen: share the stage between the drawing and its charts so that both stay readable.
    // Tries charts below and beside, in every column count; the first arrangement that needs no shrinking wins.
    let extent = [1, 1]; // the drawing's size at normal text size
    function arrange(expanded, [needW, needH]) {
      if (!board) return;
      stage.classList.remove("beside");
      board.style.gridTemplateColumns = "";
      stage.style.removeProperty("--charts");
      if (!expanded) return;
      const W = stage.clientWidth, H = stage.clientHeight;
      const full = board.querySelectorAll(".scene-ladder, .wide").length, small = board.childElementCount - full;
      const usual = clamp(Math.floor(W / 340), 1, small || 1);
      const columns = [usual, ...Array.from({ length: small }, (_, i) => i + 1)];
      const shares = parts.length ? [timeline ? 0.45 : 0.3, 0.3, 0.4, 0.5, 0.6, 0.7] : [1];
      let best = { score: -1 };
      for (const beside of parts.length ? [false, true] : [false]) for (const count of columns) for (const share of shares) {
        const w = beside ? W * share : W, h = beside ? H : H * share, rows = full + Math.ceil(small / count);
        const drawing = Math.min(1, (beside ? W - w : W) / needW, (parts.length ? (beside ? H : H - h) : needH) / needH);
        const score = drawing * Math.min(1, w / (full ? 420 : 0) || 1, w / count / 260) * Math.min(1, h / rows / 120);
        if (score > best.score + 0.02) best = { score, beside, count, share };
      }
      stage.classList.toggle("beside", best.beside);
      board.style.gridTemplateColumns = `repeat(${best.count}, minmax(0, 1fr))`;
      stage.style.setProperty("--charts", `${best.share * 100}%`);
    }

    function layout() {
      tip.hidden = true; // it was placed for the old size
      const fullscreen = document.body.classList.contains("fullscreen");
      const shelf = fullscreen ? controls : stage;
      if (story && story.parentElement !== shelf) {
        shelf[fullscreen ? "prepend" : "append"](story);
        window.dm.fullscreen.refit();
      }
      const flowing = document.body.classList.contains("flow"), expanded = fullscreen && !flowing;
      const flow = () => { window.dm.fullscreen.flow(); layout(); };
      if (circuit || !parts.length) arrange(expanded, extent);
      if (!parts.length) { if (expanded && crowded()) flow(); return; }
      const room = () => (expanded ? view.clientHeight - (view.querySelector(".scene-key")?.offsetHeight || 0) : 0);
      if (circuit) {
        const W = view.clientWidth || 800, H = room();
        if (expanded && (Math.min(W / extent[0], H / extent[1]) < READABLE || crowded())) return flow();
        // A circuit cannot wrap, so its text goes down to 7px before it scrolls sideways.
        drawCircuit(flowing ? Math.max(W, extent[0] * 0.56) : W, H, flowing);
        return;
      }
      const words = links.flatMap((l, i) => [...String(l.label || "").split(/\s+/), l.value === undefined ? "" : show(ev(`links[${i}].value`, l.value, s))]);
      if (timeline) words.push(...s.plan.list.map((m) => m.label));
      const PAD = 34, GAP = clamp(Math.max(0, ...words.map((w) => w.length)) * 6.7 + 34, timeline ? 120 : 66, timeline ? 170 : 116);
      grid = placed;
      const line = Object.entries(placed), fits = Math.floor((view.clientWidth / READABLE - 2 * PAD + GAP) / (118 + GAP));
      if (flowing && fits > 1 && fits < line.length && line.every(([, [c, r]]) => r === 0 && Number.isInteger(c))) {
        // One long row turns back at the edge, so that each part stays next to its neighbour.
        const length = Math.max(...line.map(([, [c]]) => c)) + 1, across = Math.ceil(length / Math.ceil(length / fits));
        grid = Object.fromEntries(line.map(([id, [c]]) => { const r = Math.floor(c / across); return [id, [r % 2 ? across - 1 - (c % across) : c % across, r]]; }));
      }
      const cols = Math.max(...Object.values(grid).map((a) => a[0])) + 1;
      const rows = [...new Set(Object.values(grid).map((a) => a[1]))].sort((a, b) => a - b);
      const wanted = (w) => clamp((w - 2 * PAD - (cols - 1) * GAP) / cols, 0, 172);
      const narrow = parts.some((p) => p.make || p.p.kind === "cells") ? 118 : 96; // words alone need less room
      const minimum = 2 * PAD + cols * narrow + (cols - 1) * GAP;
      const cardW = (w) => Math.max(narrow, wanted(w));
      const measure = (w) => {
        const chars = Math.floor((w - 14) / 7.3), small = Math.floor((w - 12) / 6.5);
        const heights = {};
        for (const part of parts) {
          const { p } = part;
          if (p.kind === "cells") { part.label = wrap(p.label || part.id, 60, 1); part.sub = wrap(p.sub || "", 80, 1); heights[part.id] = 104 + (p.sub ? 14 : 0); continue; }
          part.label = wrap(p.label || part.id, chars); part.sub = p.sub ? wrap(p.sub, small) : { lines: [] };
          part.rows = part.label.lines.length * 15 + part.sub.lines.length * 13 + (p.value === undefined ? 0 : 6 + 15 * part.valueRows);
          heights[part.id] = part.make ? 112 + part.rows : 34 + part.rows + (p.level === undefined ? 0 : 12);
          part.valueChars = Math.floor((w - 10) / 7.8);
        }
        return heights;
      };
      let heights = measure(narrow);
      const rowHeight = (row) => Math.max(...parts.filter((p) => grid[p.id][1] === row).map((p) => heights[p.id]));
      const natural = () => 2 * PAD + 20 + rows.reduce((sum, r) => sum + rowHeight(r), 0) + (rows.length - 1) * 62;
      arrange(expanded, [minimum, natural()]);
      const width = Math.max(view.clientWidth || 800, flowing ? minimum * READABLE : 0), height = room();
      let k = Math.min(1, width / minimum);
      heights = measure(cardW(width / k));
      if (height > 60) k = clamp(Math.min(width / clamp(width, minimum, minimum + cols * 40), height / natural()), 0.1, 1.8);
      if (expanded && (k < READABLE || crowded())) return flow();
      if (flowing) {
        // Leave room for the first chart, or for everything when that is possible.
        const spare = (innerHeight - document.documentElement.getBoundingClientRect().height + view.offsetHeight - (view.querySelector(".scene-key")?.offsetHeight || 0)) / natural();
        k = Math.min(k, Math.max(READABLE, (0.6 * innerHeight) / natural()), spare >= READABLE ? spare : Infinity);
      }
      const W = Math.round(width / k), w = cardW(W);
      heights = measure(w);
      // The camera keeps the stage's proportions, so a long low row needs height before a step can zoom in on it.
      const airy = !flowing && cols > 3 && steps.some((st) => st.focus?.length) ? 0.36 * W : 0;
      const H = Math.round(Math.max(natural(), airy, height > 60 ? height / k : 0));
      const gapX = cols > 1 ? Math.min(timeline ? 360 : 170, (W - 2 * PAD - cols * w) / (cols - 1)) : 0;
      const left = (W - cols * w - (cols - 1) * gapX) / 2;
      const gapY = rows.length > 1 ? 62 + Math.min(110, (H - natural()) / (rows.length - 1)) : 0;
      let y = (H - rows.reduce((sum, r) => sum + rowHeight(r), 0) - (rows.length - 1) * gapY) / 2;
      const tops = {};
      for (const r of rows) { tops[r] = y; y += rowHeight(r) + gapY; }
      rects = {};
      for (const part of parts) {
        const [c, r] = grid[part.id];
        let x = left + c * (w + gapX), cw = w;
        if (part.p.kind === "cells") {
          const count = (ev(`parts.${part.id}.values`, part.p.values, s) || []).length;
          cw = Math.min(W - 2 * PAD, Math.max(w, count * 48 + 28));
          x = clamp(x + w / 2 - cw / 2, PAD, W - PAD - cw);
        }
        rects[part.id] = { x: Math.round(x), y: Math.round(tops[r]), w: Math.round(cw), h: Math.round(parts.length > 1 && part.p.kind !== "cells" ? rowHeight(r) : heights[part.id]) };
      }
      home = { x: 0, y: 0, w: W, h: H };
      svg.style.height = expanded ? "100%" : `${Math.round(H * k)}px`;
      svg.style.width = "100%";
      svg.style.minWidth = flowing ? `${Math.ceil(minimum * READABLE)}px` : "";
      draw(W, H);
      settleCamera();
    }

    // -- schematics ---------------------------------------------------------------
    const driven = circuit ? circuit.list.filter(({ p }) => p.current !== undefined) : [];
    const amps = (state) => circuit.solve(Object.fromEntries(driven.map(({ id, p }) => [id, num(`parts.${id}.current`, p.current, state, 0)])));
    const powered = driven.length > 0;
    // Motion is scaled to the largest current the scene reaches, so authors give plain amperes.
    let fullScale = 1e-12;
    if (powered) {
      const largest = (state) => { const { I } = amps(state); fullScale = Math.max(fullScale, ...Object.values(I).map(Math.abs)); };
      try { const trial = fresh(defaults); for (let i = 0; i < 600; i++) { run(trial, timeScale / 60); if (i % 5 === 0) largest(trial); } } catch { largest(s); }
    }
    const beads = (d, start, parent) => ({ node: s$("path", { class: "c-dots", d }, parent), start });
    const flowDots = (dot, phase, strength) => { set(dot.node, "stroke-dashoffset", (dot.start - phase).toFixed(1)); set(dot.node, "opacity", strength.toFixed(2)); };

    const hoverable = (part) => {
      part.g.addEventListener("pointerenter", () => { hovered = part.id; paintFocus(); showTip(part); });
      part.g.addEventListener("pointerleave", () => { hovered = null; tip.hidden = true; paintFocus(); });
    };

    function drawTransformer(part, symbol, art, spot, cover) {
      const { p } = part, windings = [p, p.secondary].map((w) => [spot(w.from), spot(w.to)]);
      const x = (windings[0][0][0] + windings[1][0][0]) / 2, y = (windings[0][0][1] + windings[0][1][1]) / 2;
      const g = (part.g = s$("g", { class: "s-part c-part", "data-part": part.id, transform: `translate(${x},${y})` }, art));
      g.style.setProperty("--a", part.tone);
      const half = Math.abs(windings[0][0][0] - x), end = Math.abs(windings[0][0][1] - y);
      s$("rect", { x: -half, y: -end, width: 2 * half, height: 2 * end, fill: "transparent" }, g);
      const flows = part.windings || [];
      const sides = windings.map(([a, b]) => ({ side: Math.sign(a[0] - x), down: Math.sign(b[1] - a[1]) }));
      part.windings = sides.map(({ side, down }, i) => {
        const dots = [[`M${side * half},${-down * end}V${-down * 32}H${side * 16}`, 0], [`M${side * 16},${down * 32}H${side * half}V${down * end}`, end - 32 + half - 16 + 64]]
          .map(([d, start]) => { s$("path", { class: "c-wire", d }, g); return beads(d, start, g); });
        return { id: i ? `${part.id}.secondary` : part.id, dots, flow: flows[i]?.flow || 0 };
      });
      part.redraw = symbol.make(s$("g", {}, g), sides, !!p.secondary.inverted);
      part.label = wrap(p.label ?? part.id, 16); part.sub = { lines: [] }; part.valueChars = 16;
      const text = (cls, at, content) => s$("text", { class: cls, x: 0, y: at, "text-anchor": "middle" }, g, content);
      part.label.lines.forEach((t, i, all) => text("s-label", -42 - 15 * (all.length - 1 - i), t));
      if (p.value !== undefined) part.readout = text("s-value", 49, "");
      cover(x - 66, y - end, x + 66, y + end);
      part.badge = s$("g", { class: "s-badge", transform: `translate(0,${-end - 12})` }, g);
      hoverable(part);
    }

    function drawCircuit(width, height, fixed) {
      svg.replaceChildren();
      const PX = [160, 128], spot = (p) => [p[0] * PX[0], p[1] * PX[1]];
      const wires = s$("g", { class: "s-link" }, svg), art = s$("g", {}, svg), joints = s$("g", {}, svg);
      const box = [Infinity, Infinity, -Infinity, -Infinity];
      const cover = (x0, y0, x1, y1) => { box[0] = Math.min(box[0], x0); box[1] = Math.min(box[1], y0); box[2] = Math.max(box[2], x1); box[3] = Math.max(box[3], y1); };
      for (const n of circuit.nodes) { const [x, y] = spot(n.p); cover(x - 24, y - 24, x + 24, y + 24); }
      for (const e of circuit.edges) {
        const d = `M${spot(circuit.nodes[e.a].p)}L${spot(circuit.nodes[e.b].p)}`;
        e.g = s$("g", {}, wires);
        e.wire = s$("path", { class: "c-wire", d }, e.g);
        e.dots = beads(d, 0, e.g); e.phase ??= 0;
      }
      for (const n of circuit.nodes) if (n.degree > 2) { const [x, y] = spot(n.p); s$("circle", { class: "c-joint", cx: x, cy: y, r: 4.5 }, joints); }
      for (const part of parts) {
        const { p } = part, symbol = window.sceneCircuit.symbols[p.kind];
        if (symbol.windings) { drawTransformer(part, symbol, art, spot, cover); continue; }
        const a = spot(symbol.single ? p.at : p.from), b = spot(symbol.single ? p.at : p.to);
        const length = Math.hypot(b[0] - a[0], b[1] - a[1]), mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
        const turn = symbol.single ? 0 : Math.round((Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI), upright = Math.abs(turn) === 90;
        const g = (part.g = s$("g", { class: "s-part c-part", "data-part": part.id, transform: `translate(${mid})` }, art));
        g.style.setProperty("--a", part.tone);
        const turned = s$("g", { transform: `rotate(${turn})` }, g);
        // Gates and light arrows point up or left, which leaves the right side free for the name.
        const flip = turn === 90 || turn === 180;
        const body = s$("g", flip ? { transform: "scale(1,-1)" } : {}, turned);
        part.dots = []; part.windings = [{ id: part.id, dots: part.dots, flow: part.windings?.[0].flow || 0 }];
        if (!symbol.single) for (const [x0, x1] of [[-length / 2, -symbol.half], [symbol.half, length / 2]]) {
          s$("path", { class: "c-wire", d: `M${x0},0H${x1}` }, turned);
          part.dots.push(beads(`M${x0},0H${x1}`, x0 + length / 2, turned));
        }
        part.redraw = symbol.make(body, turn, `${flip ? "scale(1,-1) " : ""}rotate(${-turn})`);
        part.label = wrap(p.label ?? (p.kind === "ground" ? "" : part.id), 16); part.sub = p.sub ? wrap(p.sub, 18) : { lines: [] };
        part.valueChars = 16;
        const lines = [...part.label.lines.filter(Boolean).map((t) => ["s-label", t]), ...part.sub.lines.map((t) => ["s-sub", t])];
        const live = p.value === undefined ? 0 : part.valueRows, count = lines.length + live;
        const above = !upright && !symbol.gate && p.kind !== "ground";
        const reach = p.kind === "block" ? 26 : p.kind === "led" ? (upright ? 26 : 32) : 24;
        const x = upright ? (p.kind === "block" ? 28 : 30) : 0, anchor = upright ? "start" : "middle";
        let y = upright ? 5 - (count - 1) * 8 : above ? -reach - (lines.length - 1) * 15 - 2 : p.kind === "ground" ? 42 : 24;
        const wide = Math.max(0, ...lines.map(([, t]) => t.length * 7.7), live ? 7 * 8.6 : 0);
        cover(mid[0] + x - (upright ? 0 : wide / 2), mid[1] + Math.min(y - 14, -reach), mid[0] + x + (upright ? wide : wide / 2), mid[1] + Math.max(y + count * 16, reach));
        const text = (cls, content) => { const node = s$("text", { class: cls, x, y, "text-anchor": anchor }, g, content); y += 16; return node; };
        for (const [cls, t] of lines) text(cls, t);
        if (above) y = p.kind === "inductor" ? 24 : ["resistor", "switch", "fuse"].includes(p.kind) ? 28 : 38;
        if (live) { if (above) cover(mid[0], mid[1], mid[0], mid[1] + 30 + 16 * live); part.readout = text("s-value", ""); }
        part.badge = s$("g", { class: "s-badge", transform: `translate(${upright ? 0 : 0},${-reach - 22})` }, g);
        s$("rect", { x: -length / 2 || -24, y: -24, width: length || 48, height: 48, fill: "transparent", transform: `rotate(${turn})` }, g);
        hoverable(part);
      }
      const W = box[2] - box[0] + 48, H = box[3] - box[1] + 44, k = height > 60 ? Math.min(width / W, height / H, 2.2) : Math.min(width / W, 1.25);
      const w = width / k, h = height > 60 ? height / k : H;
      extent = [W, H];
      home = { x: box[0] - 24 - (w - W) / 2, y: box[1] - 22 - (h - H) / 2, w, h };
      svg.style.height = height > 60 ? "100%" : `${Math.round(H * k)}px`;
      svg.style.width = "100%";
      svg.style.minWidth = fixed ? `${Math.ceil(extent[0] * 0.56)}px` : "";
      paintFocus(); paint(0, true);
      settleCamera();
    }

    function paintCircuit(dt) {
      if (!powered) return;
      const { I, wire } = amps(s);
      fullScale = Math.max(fullScale, ...Object.values(I).map(Math.abs));
      const step_ = (i) => dt * 110 * Math.sign(i) * Math.min(1, Math.abs(i) / fullScale) ** 0.7, strength = (i) => Math.min(1, (Math.abs(i) / fullScale) * 12);
      for (const e of circuit.edges) {
        const i = wire.get(e) || 0;
        e.phase += step_(i);
        flowDots(e.dots, e.phase, strength(i));
        e.wire.classList.toggle("live", strength(i) > 0.1);
      }
      for (const part of parts) {
        part.current = I[part.id];
        for (const w of part.windings) {
          const i = I[w.id] || 0;
          w.flow += step_(i);
          w.dots.forEach((dot) => { flowDots(dot, w.flow, strength(i)); dot.node.previousSibling.classList.toggle("live", strength(i) > 0.1); });
        }
      }
    }

    function draw(W, H) {
      svg.replaceChildren();
      const defs = s$("defs", {}, svg);
      const panel = s$("linearGradient", { id: "scard", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
      s$("stop", { offset: 0, "stop-color": "#1f2630" }, panel); s$("stop", { offset: 1, "stop-color": "#141a22" }, panel);
      const halo = s$("radialGradient", { id: "shalo" }, defs);
      s$("stop", { offset: 0, "stop-color": "#fff", "stop-opacity": 0.55 }, halo); s$("stop", { offset: 1, "stop-color": "#fff", "stop-opacity": 0 }, halo);
      const under = s$("g", {}, svg), cards = s$("g", {}, svg), labels = s$("g", {}, svg);
      couriers = timeline ? s$("g", {}, svg) : null;
      const routes = routeAll(links, rects, W, H);
      const segments = [];

      for (const flow of flows) {
        const route = routes.get(flow.l), { style } = flow;
        flow.g = s$("g", { class: "s-link" }, under);
        flow.routed = !!route;
        if (!route) { report("warning", `links[${flow.i}]`, `no room to draw ${flow.l.from} -> ${flow.l.to}; put the parts in different cells`); continue; }
        flow.route = route;
        route.forEach((p, i) => i && segments.push({ a: route[i - 1], b: p, flow }));
        const d = rounded(route);
        const line = (attrs) => s$("path", { d, fill: "none", "stroke-linecap": "round", "stroke-linejoin": "round", ...attrs }, flow.g);
        flow.glow = line({ "stroke-width": Math.max(16, style.casing + 10), opacity: 0.09, "stroke-linecap": "butt" });
        if (style.casing) {
          line({ stroke: "#0a0d12", "stroke-width": style.casing + 3, "stroke-linecap": "butt" });
          line({ stroke: "#333c47", "stroke-width": style.casing, "stroke-linecap": "butt" });
        }
        const core = line({ "stroke-width": style.core || 1, "stroke-linecap": "butt", opacity: style.core ? (style.casing ? 0.72 : 0.5) : 0.22, ...(style.dashed ? { "stroke-dasharray": "5 5" } : {}) });
        const marks = [line({ "stroke-width": style.mark, "stroke-dasharray": style.dash.join(" ") })];
        if (style.wavy) marks[0].setAttribute("d", wavy(core));
        if (style.streaks) {
          marks.push(line({ "stroke-width": 1.3, "stroke-dasharray": "9 21", opacity: 0.55, transform: "translate(5,5)" }));
          marks.push(line({ "stroke-width": 1.3, "stroke-dasharray": "12 18", opacity: 0.55, transform: "translate(-5,-5)" }));
        }
        if (style.bright) marks[0].setAttribute("stroke", "#eafcff");
        const [a, b] = route.slice(-2), angle = (Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI;
        const head = style.casing ? 8.5 : 6.5;
        flow.head = s$("path", { d: `M0,0L${-head * 1.5},${-head}L${-head * 1.1},0L${-head * 1.5},${head}Z`, transform: `translate(${b}) rotate(${angle})` }, flow.g);
        Object.assign(flow, { core, marks, tints: [flow.glow, core, flow.head, ...(style.bright ? [] : marks)] });
      }

      for (const part of parts) {
        const r = rects[part.id], { p } = part;
        const g = (part.g = s$("g", { class: "s-part", "data-part": part.id, transform: `translate(${r.x},${r.y})` }, cards));
        g.style.setProperty("--a", part.tone);
        part.ring = s$("rect", { class: "s-ring", x: -4, y: -4, width: r.w + 8, height: r.h + 8, rx: 16 }, g);
        s$("rect", { class: "s-card", width: r.w, height: r.h, rx: 12, fill: "url(#scard)" }, g);
        s$("path", { class: "s-edge", d: `M14,0.75H${r.w - 14}` }, g);
        const text = (cls, y, content) => s$("text", { class: cls, x: r.w / 2, y, "text-anchor": "middle" }, g, content);
        part.redraw = null;
        if (p.kind === "cells") {
          text("s-label", 20, part.label.lines[0]);
          part.cells = s$("g", {}, g);
          if (p.sub) text("s-sub", r.h - 9, part.sub.lines[0]);
        } else {
          if (part.make) {
            part.halo = s$("ellipse", { cx: r.w / 2, cy: 56, rx: 62, ry: 52, class: "s-halo" }, g);
            const art = s$("g", { class: "s-glyph", transform: `translate(${r.w / 2},56) scale(1.3)` }, g);
            part.redraw = part.make(art);
          } else {
            part.halo = null;
            if (p.level !== undefined) {
              const bar = { x: 14, y: r.h - 14, height: 4, rx: 2 }, full = r.w - 28;
              s$("rect", { class: "s-track", width: full, ...bar }, g);
              const fill = s$("rect", { class: "s-fill", ...bar }, g);
              part.redraw = ({ level }) => fill.setAttribute("width", (full * level).toFixed(1));
            }
          }
          // Without a symbol the words sit in the middle of the card.
          let y = part.make ? 116 : 12 + (r.h - part.rows - (p.level === undefined ? 0 : 12)) / 2;
          for (const l of part.label.lines) { text("s-label", y, l); y += 15; }
          for (const l of part.sub.lines) { text("s-sub", y - 1, l); y += 13; }
          if (p.value !== undefined) part.readout = text("s-value", y + 6, "");
        }
        part.badge = s$("g", { class: "s-badge", transform: `translate(${r.w / 2},-2)` }, g);
        g.addEventListener("pointerenter", () => { hovered = part.id; paintFocus(); showTip(part); });
        g.addEventListener("pointerleave", () => { hovered = null; tip.hidden = true; paintFocus(); });
      }

      // Labels take the emptiest place along their route.
      const taken = [];
      for (const flow of flows.filter((f) => f.routed && (f.l.label || f.l.value !== undefined))) {
        const { l, route } = flow;
        const room = Math.max(...route.map((b, i) => (!i ? 0 : b[1] === route[i - 1][1] ? Math.abs(b[0] - route[i - 1][0]) - 26 : 130)));
        const name = l.label ? wrap(l.label, clamp(Math.floor(room / 6.7), 8, 18), 3).lines : [];
        const sample = l.value === undefined ? "" : show(ev(`links[${flow.i}].value`, l.value, s));
        const w = Math.max(...name.map((n) => bare(n).length * 6.7), sample ? (sample.length + 1) * 6.7 : 0) + 12;
        const hgt = name.length * 13 + (sample ? 13 : 0) + 6;
        let best = null;
        route.forEach((b, i) => {
          if (!i) return;
          const a = route[i - 1], length = Math.hypot(b[0] - a[0], b[1] - a[1]), flat = a[1] === b[1];
          if (length < 18) return;
          for (const t of [0.5, 0.3, 0.7]) {
            const x = a[0] + (b[0] - a[0]) * t, y = a[1] + (b[1] - a[1]) * t, off = (flat ? hgt : w) / 2 + 9;
            for (const side of [-1, 1, 0]) {
              const cx = x + (flat ? 0 : side * off), cy = y + (flat ? side * off : 0);
              const box = { x: cx - w / 2, y: cy - hgt / 2, w, h: hgt };
              const over = (o, m = 0) => Math.max(0, Math.min(box.x + w, o.x + o.w + m) - Math.max(box.x, o.x - m)) * Math.max(0, Math.min(box.y + hgt, o.y + o.h + m) - Math.max(box.y, o.y - m));
              let score = side === 0 ? 260 : side === 1 ? 6 : 0;
              score += Math.abs(t - 0.5) * 30 - Math.min(length, 120) * 0.2;
              for (const o of Object.values(rects)) score += over(o, 3) * 6;
              for (const o of taken) score += over(o, 3) * 8;
              for (const seg of segments) {
                if (seg.flow === flow && side === 0) continue;
                const o = { x: Math.min(seg.a[0], seg.b[0]) - 6, y: Math.min(seg.a[1], seg.b[1]) - 6, w: Math.abs(seg.a[0] - seg.b[0]) + 12, h: Math.abs(seg.a[1] - seg.b[1]) + 12 };
                score += over(o) * 1.6;
              }
              score += (Math.max(0, 4 - box.x) + Math.max(0, box.x + w - W + 4)) * 60 + (Math.max(0, 2 - box.y) + Math.max(0, box.y + hgt - H + 2)) * 60;
              if (!best || score < best.score) best = { score, box, cards: Object.values(rects).some((o) => over(o) > 30) };
            }
          }
        });
        if (!best) continue;
        if (best.cards) report("warning", `links[${flow.i}].label`, `"${l.label || sample}" does not fit beside its line; shorten it`);
        taken.push(best.box);
        flow.box = best.box;
        flow.tag = s$("g", { class: "s-tag", transform: `translate(${best.box.x},${best.box.y})` }, labels);
        s$("rect", { width: w, height: hgt, rx: 5 }, flow.tag);
        name.forEach((n, i) => s$("text", { x: w / 2, y: 13 + i * 13, "text-anchor": "middle" }, flow.tag, n));
        flow.readout = sample ? s$("text", { class: "live", x: w / 2, y: 13 + name.length * 13, "text-anchor": "middle" }, flow.tag) : null;
      }
      paintFocus();
      paint(0, true);
    }

    function showTip(part) {
      if (!part.p.info) return;
      const box = part.g.getBoundingClientRect(), base = view.getBoundingClientRect();
      put(tip, part.p.info);
      tip.hidden = false;
      tip.style.left = `${clamp(box.left - base.left + box.width / 2 - tip.offsetWidth / 2, 4, base.width - tip.offsetWidth - 4)}px`;
      const below = box.bottom - base.top + 8;
      tip.style.top = `${below + tip.offsetHeight < base.height ? below : Math.max(4, box.top - base.top - tip.offsetHeight - 8)}px`;
    }

    function paintFocus() {
      let lit = focus;
      if (hovered) lit = new Set([hovered, ...links.filter((l) => l.from === hovered || l.to === hovered).flatMap((l) => [l.from, l.to])]);
      for (const part of parts) {
        part.g?.classList.toggle("dim", !!lit && !lit.has(part.id));
        part.g?.classList.toggle("lit", !!focus && !hovered && focus.has(part.id));
      }
      for (const flow of flows) {
        const inside = lit && !hovered && links.some((l) => lit.has(l.from) && lit.has(l.to));
        const on = !lit || (hovered ? flow.l.from === hovered || flow.l.to === hovered : (flow.l.id && lit.has(flow.l.id)) || (inside ? lit.has(flow.l.from) && lit.has(flow.l.to) : lit.has(flow.l.from) || lit.has(flow.l.to)));
        flow.g?.classList.toggle("dim", !on);
        flow.tag?.classList.toggle("dim", !on);
      }
      if (circuit) for (const e of circuit.edges) {
        const net = circuit.nodes[e.a].net;
        e.g?.classList.toggle("dim", !!lit && circuit.list.filter((c) => lit.has(c.part) && [c.a, c.b].some((n) => circuit.nodes[n].net === net)).length < 2);
      }
    }

    // -- camera ---------------------------------------------------------------------
    // A step with a focus zooms the drawing to those parts, and one with play zooms every time axis to
    // that event; both move together. x, y and z are fractions of the whole drawing, a and b are times.
    const CLOSEST = 1 / 2.2, TRAVEL = 0.8;
    let look = { x: 0, y: 0, z: 1, a: 0, b: 1 }, aim = look, leave = look, moved = 1;
    const scrolling = () => document.body.classList.contains("flow");

    function boxOf(part) {
      if (!circuit) return rects[part.id];
      const b = part.g.getBBox(), { e, f } = part.g.transform.baseVal.consolidate().matrix;
      return { x: b.x + e, y: b.y + f, w: b.width, h: b.height };
    }
    function focusBoxes() {
      const near = links.filter((l) => l.id && focus.has(l.id)), ids = new Set([...focus, ...near.flatMap((l) => [l.from, l.to])]);
      const between = flows.filter(({ l, routed }) => routed && (near.length ? near.includes(l) : ids.has(l.from) && ids.has(l.to)));
      return [...parts.filter((p) => ids.has(p.id)).map(boxOf), ...between.flatMap((f) => (f.box ? [f.box] : [])),
        ...between.flatMap((f) => f.route.map(([x, y]) => ({ x, y, w: 0, h: 0 })))];
    }
    function target() {
      const end = timed ? lengthOf(s) : 1, [from, to] = timed ? span() : [0, 1], room = to - from < end * 0.98 ? (to - from) * 0.15 : 0;
      const whole = { x: 0, y: 0, z: 1, a: Math.max(0, from - room), b: Math.min(end, to + room) };
      const boxes = focus && home && !scrolling() ? focusBoxes() : [];
      if (!boxes.length) return whole;
      const x0 = Math.min(...boxes.map((b) => b.x)) - 26, x1 = Math.max(...boxes.map((b) => b.x + b.w)) + 26;
      const y0 = Math.min(...boxes.map((b) => b.y)) - 34, y1 = Math.max(...boxes.map((b) => b.y + b.h)) + 26;
      const z = Math.max((x1 - x0) / home.w, (y1 - y0) / home.h, CLOSEST);
      if (z > 0.86) return whole;
      return { ...whole, z, x: clamp(((x0 + x1) / 2 - home.x) / home.w - z / 2, 0, 1 - z), y: clamp(((y0 + y1) / 2 - home.y) / home.h - z / 2, 0, 1 - z) };
    }
    function applyCamera() {
      if (!home) return;
      svg.setAttribute("viewBox", [home.x + look.x * home.w, home.y + look.y * home.h, look.z * home.w, look.z * home.h].map((v) => +v.toFixed(2)).join(" "));
      const frame_ = map.querySelector(".s-frame");
      if (frame_) for (const [name, value] of [["x", home.x + look.x * home.w], ["y", home.y + look.y * home.h], ["width", look.z * home.w], ["height", look.z * home.h]]) frame_.setAttribute(name, value);
    }
    function travel() {
      leave = look; aim = target();
      moved = reduced || Object.keys(aim).every((key) => Math.abs(aim[key] - leave[key]) < 1e-3 * (key < "c" ? aim.b - aim.a : 1)) ? 1 : 0;
      if (moved === 1) look = aim;
      drawMap(); applyCamera(); scrollToFocus();
    }
    // The layout or the length of the run changed under the camera.
    function settleCamera() {
      aim = target();
      if (moved === 1) look = aim;
      drawMap(); applyCamera(); scrollToFocus();
    }
    function moveCamera(real) {
      moved = Math.min(1, moved + real / TRAVEL);
      const k = easeInOut(moved);
      look = moved === 1 ? aim : Object.fromEntries(Object.keys(aim).map((key) => [key, mix(leave[key], aim[key], k)]));
      applyCamera();
    }
    function scrollToFocus() {
      if (!home || !scrolling() || !focus) return;
      const boxes = focusBoxes(), middle = (Math.min(...boxes.map((b) => b.x)) + Math.max(...boxes.map((b) => b.x + b.w))) / 2;
      view.scrollTo({ left: ((middle - home.x) / home.w) * view.scrollWidth - view.clientWidth / 2, behavior: reduced || !ready ? "auto" : "smooth" });
    }
    // While zoomed in, a small map shows where in the whole drawing this is. It takes a free corner or stays away.
    function drawMap() {
      map.classList.remove("on");
      if (!home || aim.z === 1) return;
      const outer = view.getBoundingClientRect(), box = svg.getBoundingClientRect(), k = Math.min(box.width / home.w, box.height / home.h) / aim.z;
      const left = box.left - outer.left, top = box.top - outer.top;
      const seen = focusBoxes().map((b) => ({ x: left + (b.x - home.x - aim.x * home.w) * k, y: top + (b.y - home.y - aim.y * home.h) * k, w: b.w * k, h: b.h * k }));
      const key = view.querySelector(".scene-key")?.getBoundingClientRect();
      if (key) seen.push({ x: key.left - outer.left, y: key.top - outer.top, w: key.width, h: key.height });
      for (const w of [150, 110, 80]) {
        const h = (w * home.h) / home.w;
        if (w > box.width * 0.3 || h > box.height * 0.45) continue;
        const spot = [[1, 1], [0, 1], [1, 0], [0, 0]].map(([r, b]) => ({ x: left + (r ? box.width - w - 10 : 10), y: top + (b ? box.height - h - 10 : 10) }))
          .find((p) => !seen.some((o) => p.x < o.x + o.w + 4 && p.x + w > o.x - 4 && p.y < o.y + o.h + 4 && p.y + h > o.y - 4));
        if (!spot) continue;
        map.replaceChildren();
        Object.assign(map.style, { left: `${spot.x}px`, top: `${spot.y}px`, width: `${w}px`, height: `${h}px` });
        const root = s$("svg", { viewBox: `${home.x} ${home.y} ${home.w} ${home.h}` }, map);
        for (const e of circuit?.edges || []) s$("path", { class: "s-way", d: e.wire.getAttribute("d") }, root);
        for (const flow of flows) if (flow.routed) s$("path", { class: "s-way", d: rounded(flow.route) }, root);
        for (const part of circuit ? parts.filter((p) => focus.has(p.id)) : parts) { const b = boxOf(part); s$("rect", { class: focus.has(part.id) ? "on" : "", x: b.x, y: b.y, width: b.w, height: b.h, rx: 12 }, root); }
        s$("rect", { class: "s-frame" }, root);
        map.classList.add("on");
        return;
      }
    }

    // -- per-frame painting -------------------------------------------------------
    const set = (node, name, value) => { if (node && node.getAttribute(name) !== value) node.setAttribute(name, value); };
    const write = (node, value) => { if (node && node.written !== value) { put(node, value); node.written = value; } };
    const temperature = (path, v) => (v === undefined ? undefined : (num(path, v, s, tempRange[0]) - tempRange[0]) / (tempRange[1] - tempRange[0]));

    function paint(dt, snap = false) {
      if (timeline && couriers) paintMessages();
      if (circuit) paintCircuit(dt);
      const ease = snap ? 1 : 1 - Math.exp(-dt * 9);
      const glide = (live, key, target) => { live[key] = live[key] === undefined ? target : live[key] + (target - live[key]) * ease; return live[key]; };
      for (const flow of flows) {
        const { l, i, style, live } = flow;
        const rate = glide(live, "rate", clamp(num(`links[${i}].rate`, l.rate, s, l.rate === undefined && !timeline ? 0.45 : 0), -1, 1));
        flow.phase += dt * style.speed * Math.sign(rate) * Math.abs(rate) ** 0.8;
        if (!flow.routed) continue;
        const temp = temperature(`links[${i}].temp`, l.temp);
        const tint = temp === undefined ? colour(ev(`links[${i}].color`, l.color, s) || style.color) : heat(glide(live, "temp", temp));
        flow.tints.forEach((n) => set(n, n === flow.head ? "fill" : "stroke", tint));
        const strength = Math.min(1, Math.abs(rate) * 6);
        flow.marks.forEach((m, n) => {
          const period = n ? 30 : style.dash[0] + style.dash[1];
          set(m, "stroke-dashoffset", (-(flow.phase * (n ? 0.8 + n * 0.12 : 1)) % (period * 100)).toFixed(1));
          set(m, "opacity", ((n ? 0.55 : 1) * strength).toFixed(2));
        });
        set(flow.glow, "opacity", (0.04 + 0.12 * Math.abs(rate)).toFixed(3));
        if (flow.readout) write(flow.readout, show(ev(`links[${i}].value`, l.value, s)));
      }
      for (const part of parts) {
        const { p, id, live } = part, path = `parts.${id}`;
        const on = p.on === undefined ? true : !!ev(`${path}.on`, p.on, s);
        const attached = part.attached.reduce((m, [, i]) => Math.max(m, Math.abs(flows[i].live.rate || 0)), 0);
        const rate = on ? glide(live, "rate", clamp(num(`${path}.rate`, p.rate, s, circuit ? Math.abs(part.current || 0) / fullScale : part.attached.length ? attached : 0.4), -1, 1)) : glide(live, "rate", 0);
        const level = glide(live, "level", clamp(num(`${path}.level`, p.level, s, p.on === undefined ? 0.6 : on ? 1 : 0), 0, 1));
        part.phase += dt * rate;
        const temp = temperature(`${path}.temp`, p.temp);
        const tint = temp === undefined ? colour(ev(`${path}.color`, p.color, s) || part.tone) : heat(glide(live, "temp", temp));
        if (part.tint !== tint) { part.tint = tint; part.g.style.setProperty("--a", tint); }
        else if (part.g.style.getPropertyValue("--a") !== tint) part.g.style.setProperty("--a", tint);
        part.redraw?.({ rate: Math.abs(rate), level, on, phase: part.phase, time: clock, current: part.current });
        if (part.halo) part.halo.style.opacity = (0.1 + 0.3 * (temp === undefined ? Math.abs(rate) * 0.5 : clamp(live.temp, 0, 1))).toFixed(3);
        if (part.readout && p.value !== undefined) writeValue(part, show(ev(`${path}.value`, p.value, s)));
        if (part.cells) paintCells(part);
        const alert = p.alert === undefined ? "" : ev(`${path}.alert`, p.alert, s) || "";
        if (part.alerted !== alert || (alert && !part.badge.childNodes.length)) {
          part.alerted = alert;
          part.g.classList.toggle("alert", !!alert);
          part.badge.replaceChildren();
          if (alert) {
            const words = alert === true ? "ALERT" : String(alert).slice(0, 26), w = words.length * 6.8 + 14;
            s$("rect", { x: -w / 2, y: -10, width: w, height: 19, rx: 9.5 }, part.badge);
            s$("text", { y: 4, "text-anchor": "middle" }, part.badge, words);
          }
        }
      }
    }

    // Long live text takes a second line; the card grows once and keeps the room.
    function writeValue(part, text) {
      if (part.shown === text && part.readout.childNodes.length) return;
      part.shown = text;
      const { lines } = wrap(text, part.valueChars);
      if (lines.length > part.valueRows) { part.valueRows = 2; if (ready) requestAnimationFrame(layout); }
      part.readout.replaceChildren(...lines.map((l, i) => s$("tspan", { x: part.readout.getAttribute("x"), dy: i ? 15 : 0 }, null, l)));
    }

    // Each message is a labelled capsule moving along its line; a lost one stops halfway and burns out.
    function paintMessages() {
      const { list } = s.plan;
      while (couriers.childNodes.length > list.length) couriers.lastChild.remove();
      list.forEach((m, i) => {
        let g = couriers.childNodes[i];
        if (!g) { g = s$("g", { class: "s-courier" }, couriers); s$("rect", { height: 20, y: -10, rx: 10 }, g); s$("text", { y: 4, "text-anchor": "middle" }, g); }
        const q = (s.t - m.at) / m.takes, seen = q >= 0 && q < (m.lost ? 1.25 : 1);
        set(g, "visibility", seen ? "visible" : "hidden");
        if (!seen) return;
        const flow = flows.find((f) => f.l.from === m.from && f.l.to === m.to);
        if (!flow?.routed) return;
        const dead = m.lost && q > 0.5, at = flow.core.getPointAtLength(flow.core.getTotalLength() * (m.lost ? Math.min(q, 0.5) : q));
        const words = `${dead ? "✕ " : ""}${m.label}`, w = Math.max(20, bare(words).length * 6.8 + 16);
        write(g.childNodes[1], words);
        set(g.childNodes[0], "width", w); set(g.childNodes[0], "x", -w / 2);
        g.style.setProperty("--a", dead ? COLORS.red : colour(m.color || flow.style.color));
        set(g, "transform", `translate(${at.x.toFixed(1)},${(at.y + (dead ? 90 * (q - 0.5) ** 1.5 : 0)).toFixed(1)})`);
        set(g, "opacity", (dead ? clamp((1.25 - q) / 0.45, 0, 1) : Math.min(1, q * 10 + 0.2, (1 - q) * 10 + 0.2)).toFixed(2));
      });
    }

    // The ladder and every chart over time share one time axis.
    const gutter = { l: 44, r: 16 };
    // The same messages against time: one lane per part, a slanted line per message, a moving "now".
    function drawLadder() {
      const W = ladder.clientWidth, { list } = s.plan;
      const lanes = parts.filter((p) => list.some((m) => m.from === p.id || m.to === p.id));
      const H = ladder.clientHeight;
      if (W < 80 || H < 40) return;
      const names = lanes.map((p) => wrap(p.p.label || p.id, 14, 1).lines[0]);
      const left = gutter.l, right = gutter.r, top = 18, floor = H - 30;
      const { a, b } = look, X = (t) => left + ((t - a) / (b - a)) * (W - left - right), Y = (id) => { const i = lanes.findIndex((p) => p.id === id); return lanes.length < 2 ? top : top + (i * (floor - top)) / (lanes.length - 1); };
      const root = ladder.firstChild;
      root.setAttribute("viewBox", `0 0 ${W} ${H}`);
      root.replaceChildren();
      clip(root, "scene-ladder-clip", left - 5, 0, W - left - right + 10, H);
      drawWindows(root, X, left, W - right, 4, floor - top + 28);
      const ticks = niceTicks(a, b, clamp(Math.floor((W - left) / 90), 2, 8));
      for (const v of ticks) s$("text", { class: "s-tick", x: X(v), y: H - 4, "text-anchor": "middle" }, root, seconds(v, b - a, spec.timeUnit, gapOf(ticks)));
      lanes.forEach((p, i) => { s$("line", { class: "s-lane", x1: left, x2: W - right, y1: Y(p.id), y2: Y(p.id) }, root); s$("text", { class: "s-series", x: left - 12, y: Y(p.id) + 4, "text-anchor": "end" }, root, names[i]); });
      const placed = [], active = (m) => s.t >= m.at && s.t < m.at + m.takes;
      const texts = s$("g", {}, null), lines = s$("g", { "clip-path": "url(#scene-ladder-clip)" }, root);
      for (const m of [...list].filter((x) => x.at < b && x.at + x.takes > a).sort((a, b) => active(b) - active(a) || a.at - b.at)) {
        const flow = flows.find((f) => f.l.from === m.from && f.l.to === m.to), tone = m.lost ? COLORS.red : colour(m.color || flow.style.color);
        const reach = m.lost ? 0.5 : 1, x1 = X(m.at), y1 = Y(m.from), x2 = x1 + (X(m.at + m.takes) - x1) * reach, y2 = y1 + (Y(m.to) - y1) * reach;
        const q = clamp((s.t - m.at) / m.takes / reach, 0, 1);
        s$("line", { x1, y1, x2, y2, stroke: tone, "stroke-width": 1.5, opacity: 0.25, "stroke-dasharray": "3 4" }, lines);
        if (q > 0) s$("line", { x1, y1, x2: x1 + (x2 - x1) * q, y2: y1 + (y2 - y1) * q, stroke: tone, "stroke-width": active(m) ? 3 : 2, "stroke-linecap": "round" }, lines);
        if (m.lost) s$("path", { d: `M${x2 - 5},${y2 - 5}l10,10M${x2 + 5},${y2 - 5}l-10,10`, stroke: tone, "stroke-width": 2.2, opacity: q === 1 ? 1 : 0.35 }, lines);
        else s$("circle", { cx: x2, cy: y2, r: 3.5, fill: tone, opacity: q === 1 ? 1 : 0.35 }, lines);
        const w = bare(m.label).length * 6.7 + 4;
        // Labels sit on the part of the line that the time axis shows.
        const near = clamp((left - x1) / (x2 - x1), 0, 1), far = clamp((W - right - x1) / (x2 - x1), 0, 1);
        if (far - near < 0.02) continue;
        for (const part of m.lost ? [0.4, 0.8] : [0.5, 0.3, 0.7]) {
          const at = mix(near, far, part), cx = clamp(x1 + (x2 - x1) * at, left + w / 2, W - right - w / 2), cy = y1 + (y2 - y1) * at;
          if (placed.some((o) => Math.abs(o.cx - cx) < (o.w + w) / 2 + 4 && Math.abs(o.cy - cy) < 14)) continue;
          placed.push({ cx, cy, w });
          s$("text", { class: "s-note", x: cx, y: cy + 4, "text-anchor": "middle", style: `fill:${tone}`, opacity: s.t >= m.at ? 1 : 0.45 }, texts, m.label);
          break;
        }
      }
      root.append(texts);
      s$("line", { class: "s-now", x1: X(s.t), x2: X(s.t), y1: 6, y2: floor + 10 }, lines);
    }

    function clip(root, id, x, y, width, height) { s$("rect", { x, y, width, height }, s$("clipPath", { id }, root)); }
    // The whole view shades every event of the run on show, which marks what the steps zoom into; an event shades only itself.
    function drawWindows(root, X, left, right, y, height) {
      steps.forEach((st, i) => {
        if (!st.play || (i !== step && (steps[step]?.play || Object.entries(st.set || {}).some(([id, v]) => s[id] !== v)))) return;
        const x0 = clamp(X(st.play[0]), left, right), x1 = clamp(X(Math.min(st.play[1], lengthOf(s))), left, right);
        if (x1 - x0 > 0.5) s$("rect", { class: `s-window${i === step ? " on" : ""}`, x: x0, width: x1 - x0, y, height, rx: 4 }, root);
      });
    }

    function paintCells(part) {
      const values = ev(`parts.${part.id}.values`, part.p.values, s) || [], mark = ev(`parts.${part.id}.mark`, part.p.mark, s) || [];
      const marked = Array.isArray(mark) ? Object.fromEntries(mark.map((i) => [i, ""])) : mark;
      const signature = JSON.stringify([values, marked]);
      if (part.signature === signature && part.cells.childNodes.length) return;
      part.signature = signature;
      const size = Math.min(48, (rects[part.id].w - 28) / Math.max(1, values.length)), x0 = (rects[part.id].w - size * values.length) / 2;
      while (part.cells.childNodes.length > values.length) part.cells.lastChild.remove();
      values.forEach((v, i) => {
        let cell = part.cells.childNodes[i];
        if (!cell) {
          cell = s$("g", { class: "s-cell" }, part.cells);
          s$("rect", { width: size - 4, height: 38, rx: 7, x: 2 }, cell);
          s$("text", { x: size / 2, y: 24, "text-anchor": "middle" }, cell);
          s$("text", { class: "s-sub", x: size / 2, y: 53, "text-anchor": "middle" }, cell);
        }
        cell.setAttribute("transform", `translate(${x0 + i * size},30)`);
        cell.classList.toggle("on", i in marked);
        write(cell.childNodes[1], show(v)); write(cell.childNodes[2], show(marked[i]));
      });
    }

    // -- charts -------------------------------------------------------------------
    const plots = charts.map((c, i) => {
      const names = Object.keys(c.series), over = !!c.x;
      return { c, i, names, over, history: [], hover: null, tones: seriesColours(names, c.colors), window: c.window || (timeline ? first.end : 30 * timeScale) };
    });
    const board = plots.length || timeline ? h$("div", `scene-charts${timeline ? " timeline" : ""}`, stage) : null;
    let ladder = null;
    if (timeline) {
      gutter.l = Math.max(44, ...parts.filter((p) => links.some((l) => l.from === p.id || l.to === p.id)).map((p) => bare(wrap(p.p.label || p.id, 14, 1).lines[0]).length * 6.8 + 24));
      gutter.r = Math.max(16, ...plots.filter((p) => !p.over).flatMap((p) => p.names.map((n) => Math.min(150, (seen(n).length + 8) * 6.7 + 12))));
    }
    if (timeline) {
      const host = h$("div", "scene-chart scene-ladder", board);
      h$("div", "scene-chart-title", host, "Timeline");
      ladder = h$("div", "scene-plot", host);
      ladder.style.setProperty("--lanes", parts.filter((p) => links.some((l) => l.from === p.id || l.to === p.id)).length);
      s$("svg", { role: "img", "aria-label": "Messages over time" }, ladder);
    }
    for (const plot of plots) {
      const host = h$("div", `scene-chart${timeline && !plot.over ? " wide" : ""}`, board);
      h$("div", "scene-chart-title", host, plot.c.unit ? `${plot.c.title || "Response"} (${plot.c.unit})` : plot.c.title || "Response");
      plot.host = h$("div", "scene-plot", host);
      plot.svg = s$("svg", { role: "img", "aria-label": plot.c.title || "chart" }, plot.host);
      plot.host.addEventListener("pointermove", (event) => { plot.hover = event.clientX - plot.host.getBoundingClientRect().left; drawPlot(plot); });
      plot.host.addEventListener("pointerleave", () => { plot.hover = null; drawPlot(plot); });
    }

    // The whole run, computed ahead: the plots draw it faintly and fill it in as time passes.
    function traceRun() {
      const over = plots.filter((plot) => !plot.over), state = fresh(values());
      over.forEach((plot) => { plot.history = []; });
      if (!over.length) return;
      const keep = () => over.forEach((plot) => plot.history.push({ t: state.t, v: plot.names.map((n) => num(`charts[${plot.i}].series["${n}"]`, plot.c.series[n], state, 0)) }));
      run(state, 0); state.t = 0; keep();
      for (let i = 1; i < ticks_.length; i++) {
        run(state, ticks_[i] - state.t); state.t = ticks_[i];
        if (ticks_[i] - over[0].history.at(-1).t >= sampling(ticks_[i]) || i === ticks_.length - 1) keep();
      }
    }

    function record() {
      if (timed) return;
      for (const plot of plots) {
        if (plot.over) continue;
        const last = plot.history.at(-1);
        if (last && s.t - last.t < plot.window / 400) continue;
        plot.history.push({ t: s.t, v: plot.names.map((n) => num(`charts[${plot.i}].series["${n}"]`, plot.c.series[n], s, 0)) });
        while (plot.history.length > 2 && plot.history[1].t < s.t - plot.window) plot.history.shift();
      }
    }

    function drawPlot(plot) {
      const { c, names, tones } = plot, W = plot.host.clientWidth, H = plot.host.clientHeight;
      if (W < 80 || H < 40) return;
      const longest = Math.max(...names.map((n) => bare(n).length)), stacked = W < 380;
      const pad = { l: W < 220 ? 36 : 44, r: W < 220 ? 44 : stacked ? 60 : Math.min(W * 0.34, (longest + 8) * 6.7 + 12), t: 10, b: c.xlabel ? 34 : 22 };
      if (timeline && !plot.over) Object.assign(pad, gutter);
      let rows, x0, x1;
      if (plot.over) {
        [x0, x1] = c.x;
        const samples = Math.min(600, Math.max(100, Math.ceil(W - pad.l - pad.r)));
        rows = Array.from({ length: samples + 1 }, (_, i) => { const x = x0 + ((x1 - x0) * i) / samples; return { t: x, v: names.map((n) => num(`charts[${plot.i}].series["${n}"]`, c.series[n], s, 0, x)) }; });
      } else {
        rows = plot.history;
        x0 = Math.max(0, s.t - plot.window); x1 = x0 + plot.window;
      }
      const running = timed && !plot.over;
      if (running) {
        x0 = look.a; x1 = look.b;
        rows = rows.filter((r, i) => (rows[i + 1] || r).t >= x0 && (rows[i - 1] || r).t <= x1);
      }
      if (!rows.length) return;
      let [lo, hi] = c.y || [Infinity, -Infinity];
      for (const r of rows) for (const v of r.v) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
      if (!c.y) {
        if (c.limit) { lo = Math.min(lo, c.limit.value); hi = Math.max(hi, c.limit.value); }
        const room = Math.max((hi - lo) * 0.12, Math.abs(hi) * 0.02, 1e-6);
        lo -= lo >= 0 && lo - room < 0 ? lo : room; hi += room;
      }
      plot.lo = plot.lo === undefined ? lo : plot.lo + (lo - plot.lo) * (Math.abs(lo - plot.lo) < 1e-6 ? 1 : 0.25);
      plot.hi = plot.hi === undefined ? hi : plot.hi + (hi - plot.hi) * (Math.abs(hi - plot.hi) < 1e-6 ? 1 : 0.25);
      plot.moving = Math.abs(lo - plot.lo) + Math.abs(hi - plot.hi) > (hi - lo) * 1e-3;
      if (plot.lo === plot.hi) plot.hi += 1;
      const X = (v) => pad.l + ((v - x0) / (x1 - x0)) * (W - pad.l - pad.r), Y = (v) => H - pad.b - ((v - plot.lo) / (plot.hi - plot.lo)) * (H - pad.t - pad.b);
      const { svg: root } = plot, inner = `scene-plot-${plot.i}`;
      root.setAttribute("viewBox", `0 0 ${W} ${H}`);
      root.replaceChildren();
      if (running) {
        clip(root, inner, pad.l, 0, W - pad.l - pad.r + 5, H - pad.b + 3);
        drawWindows(root, X, pad.l, W - pad.r, pad.t - 4, H - pad.t - pad.b + 4);
      }
      for (const v of niceTicks(plot.lo, plot.hi, clamp(Math.floor(H / 34), 1, 6))) {
        s$("line", { class: "s-grid", x1: pad.l, x2: W - pad.r, y1: Y(v), y2: Y(v) }, root);
        s$("text", { class: "s-tick", x: pad.l - 7, y: Y(v) + 4, "text-anchor": "end" }, root, show(v));
      }
      const across = W - pad.l - pad.r;
      const ticks = niceTicks(x0, x1, across < 180 ? (across < 80 ? 1 : 2) : Math.min(7, Math.floor(across / 80)));
      for (const v of ticks) s$("text", { class: "s-tick", x: X(v), y: H - pad.b + 15, "text-anchor": "middle" }, root, plot.over ? show(v) : seconds(v, x1 - x0, spec.timeUnit, gapOf(ticks)));
      if (c.xlabel) s$("text", { class: "s-tick", x: (pad.l + W - pad.r) / 2, y: H - 4, "text-anchor": "middle" }, root, c.xlabel);
      if (c.limit) {
        s$("line", { class: "s-limit", x1: pad.l, x2: W - pad.r, y1: Y(c.limit.value), y2: Y(c.limit.value) }, root);
        s$("text", { class: "s-limit-text", x: pad.l + 6, y: Y(c.limit.value) - 5 }, root, c.limit.label || "limit");
      }
      const now = running ? { t: s.t, v: names.map((n) => num(`charts[${plot.i}].series["${n}"]`, c.series[n], s, 0)) } : rows.at(-1);
      const focusX = plot.hover !== null ? clamp(x0 + ((plot.hover - pad.l) / (W - pad.l - pad.r)) * (x1 - x0), rows[0].t, rows.at(-1).t)
        : plot.over ? (c.mark === undefined ? null : num(`charts[${plot.i}].mark`, c.mark, s, x0)) : now.t;
      const point = focusX === null || (running && plot.hover === null) ? now : rows.reduce((best, r) => (Math.abs(r.t - focusX) < Math.abs(best.t - focusX) ? r : best));
      if (running) s$("line", { class: "s-now", x1: X(now.t), x2: X(now.t), y1: pad.t - 4, y2: H - pad.b, "clip-path": `url(#${inner})` }, root);
      if (plot.hover !== null || (plot.over && focusX !== null)) s$("line", { class: "s-cursor", x1: X(point.t), x2: X(point.t), y1: pad.t, y2: H - pad.b }, root);
      const body = running ? s$("g", { "clip-path": `url(#${inner})` }, root) : root, past = running ? [...rows.filter((r) => r.t < now.t), now] : rows;
      names.forEach((n, k) => {
        const trail = (list) => list.map((r, i) => `${i ? "L" : "M"}${X(r.t).toFixed(1)},${clamp(Y(r.v[k]), pad.t - 2, H - pad.b + 2).toFixed(1)}`).join("");
        const d = trail(past);
        if (running) s$("path", { d: trail(rows), fill: "none", stroke: tones[k], "stroke-width": 1.5, opacity: 0.35 }, body);
        if (names.length === 1) s$("path", { d: `${d}L${X(past.at(-1).t)},${H - pad.b}L${X(past[0].t)},${H - pad.b}Z`, fill: tones[k], opacity: 0.1 }, body);
        s$("path", { d, fill: "none", stroke: tones[k], "stroke-width": 2, "stroke-linejoin": "round" }, body);
      });
      const tags = names.map((n, k) => ({ n, k, y: clamp(Y(point.v[k]), pad.t, H - pad.b), v: point.v[k] })).sort((a, b) => a.y - b.y);
      tags.forEach((tag) => { if (focusX !== null && point.t >= x0 && point.t <= x1) s$("circle", { cx: X(point.t), cy: tag.y, r: 3.5, fill: tones[tag.k], stroke: "#0d1117", "stroke-width": 1.5 }, root); });
      tags.forEach((tag, i) => { tag.ly = i ? Math.max(tag.y, tags[i - 1].ly + 14) : tag.y; });
      const spill = Math.max(0, tags.at(-1).ly - (H - pad.b));
      if (spill) for (let i = tags.length - 1, floor = H - pad.b; i >= 0; i--) { tags[i].ly = Math.min(tags[i].ly, floor); floor = tags[i].ly - 14; }
      for (const tag of tags) s$("text", { class: "s-series", x: W - pad.r + 10, y: tag.ly + 4, style: `fill:${tones[tag.k]}` }, root, stacked ? show(tag.v) : `${tag.n} ${show(tag.v)}`);
    }

    // -- story --------------------------------------------------------------------
    let step = -1;
    const tweens = new Map();
    const story = steps.length ? h$("div", "scene-story", stage) : null;
    let storyTitle, storyText, storyPace, dots;
    if (story) {
      const bar = h$("div", "scene-story-nav", story);
      const nav = (label, name, go) => { const b = h$("button", "", null, label); b.type = "button"; b.setAttribute("aria-label", plain(name)); b.onclick = go; return b; };
      bar.append(nav("←", "Previous step", () => goto(step - 1)));
      dots = steps.map((st, i) => { const b = nav("", `Step ${i + 1}: ${st.title}`, () => goto(i)); b.className = "dot"; bar.append(b); return b; });
      bar.append(nav("→", "Next step", () => goto(step + 1)));
      const words = h$("div", "scene-story-text", story);
      storyTitle = h$("strong", "", words); storyText = h$("span", "", words);
      if (timed) { storyPace = h$("div", "scene-story-pace", story); storyPace.setAttribute("aria-live", "off"); }
      story.setAttribute("aria-live", "polite");
    }
    function goto(i) {
      step = clamp(i, 0, steps.length - 1);
      const st = steps[step];
      focus = st.focus?.length ? new Set(st.focus) : null;
      put(storyTitle, st.title); put(storyText, st.text);
      dots.forEach((d, k) => { d.classList.toggle("on", k === step); d.setAttribute("aria-current", k === step ? "step" : "false"); });
      if (timed) {
        for (const [id, value] of Object.entries(st.set || {})) { s[id] = value; inputs[id]?.show(value); }
        if (ready) { playing = !reduced; replay(); }
      } else for (const [id, value] of Object.entries(st.set || {})) {
        if (typeof value === "number" && !reduced && clock > 0) tweens.set(id, { from: s[id], to: value, at: 0 });
        else setParam(id, value);
      }
      paintFocus();
      if (ready) { travel(); drawCharts(); }
    }

    // -- controls -----------------------------------------------------------------
    const inputs = {};
    const controls = h$("div", "controls", document.body);
    const digits = (p) => { const st = stepOf(p); return st >= 1 ? 0 : Math.min(4, Math.ceil(-Math.log10(st))); };
    function setParam(id, value) {
      s[id] = value;
      inputs[id].show(value);
      if (timed) { if (ready) { replay(); settleCamera(); } } else if (!playing) settle();
    }
    for (const [id, p] of Object.entries(params)) {
      const label = p.label || id;
      if (p.options) {
        const entries = Array.isArray(p.options) ? p.options.map((o) => [o, o]) : Object.entries(p.options);
        const wrapper = h$("div", "control", controls);
        h$("label", "", wrapper, label);
        const group = h$("div", "scene-segments", wrapper);
        group.setAttribute("role", "group"); group.setAttribute("aria-label", plain(label));
        const buttons = entries.map(([key, name]) => {
          const b = h$("button", "", group, name);
          b.type = "button"; b.onclick = () => { tweens.delete(id); setParam(id, key); };
          return [key, b];
        });
        inputs[id] = { show: (v) => buttons.forEach(([key, b]) => b.setAttribute("aria-pressed", String(key === v))) };
      } else if (typeof p.value === "boolean") {
        const wrapper = h$("label", "scene-toggle", controls);
        const box = h$("input", "", wrapper);
        box.type = "checkbox"; box.name = id; wrapper.append(label);
        box.onchange = () => setParam(id, box.checked);
        inputs[id] = { show: (v) => { box.checked = v; } };
      } else {
        const wrapper = h$("div", "control", controls);
        const name = h$("label", "", wrapper, label), out = h$("output", "", wrapper), range = h$("input", "", wrapper);
        name.htmlFor = range.id = `p-${id}`;
        Object.assign(range, { type: "range", name: id, min: p.min, max: p.max, step: stepOf(p) });
        range.oninput = () => { tweens.delete(id); setParam(id, Number(range.value)); };
        inputs[id] = { show: (v) => { range.value = v; out.textContent = `${v.toFixed(digits(p))}${p.unit ? ` ${p.unit}` : ""}`; } };
      }
      inputs[id].show(p.value);
    }
    const transport = h$("div", "control-group scene-transport", controls);
    const button = (label, act) => { const b = h$("button", "", transport, label); b.type = "button"; b.onclick = act; return b; };
    let playing = !reduced, speed = 1, clock = 0, halted = false, ready = false;
    const again = () => (timed ? replay(true) : restart());
    const play = button("", () => { if (halted || held()) { again(); playing = false; } playing = !playing; sync(); });
    const redo = button(timed ? "Replay" : "Restart", () => { again(); playing = true; sync(); });
    const RATES = [0.1, 0.25, 0.5, 1, 2, 4];
    const tempo = h$("div", "scene-tempo", transport);
    tempo.setAttribute("role", "group"); tempo.setAttribute("aria-label", "Playback speed");
    const shift = (by) => { speed = RATES[clamp(RATES.indexOf(speed) + by, 0, RATES.length - 1)]; sync(); };
    const slower = button("−", () => shift(-1)), pace = h$("output", "", tempo), faster = button("+", () => shift(1));
    slower.setAttribute("aria-label", "Slower"); faster.setAttribute("aria-label", "Faster");
    tempo.append(slower, pace, faster);
    const sync = () => {
      const rest = held(), [from, to] = timed ? span() : [0, 0];
      play.textContent = playing && !rest ? "Pause" : "Play"; play.setAttribute("aria-pressed", String(playing && !rest));
      redo.classList.toggle("on", !!rest);
      pace.textContent = `${speed}×`; slower.disabled = speed === RATES[0]; faster.disabled = speed === RATES.at(-1);
      if (storyPace) storyPace.textContent = rest ? "■ finished" : `${playing ? "▶" : "❚❚"} ${seconds(to - from, to - from, spec.timeUnit)} over ${show((to - from) / tempoOf() / speed)} s`;
    };
    const values = () => Object.fromEntries(Object.keys(params).map((id) => [id, s[id]]));

    // A timed scene plays its step's part of the run, then stops there. A step's event lasts the same
    // real time whether it takes a microsecond or an hour.
    function span() {
      const end = lengthOf(s), shown = steps[step]?.play;
      return shown && shown[0] < end ? [shown[0], Math.min(shown[1], end)] : [0, end];
    }
    const tempoOf = () => { const [from, to] = span(), st = steps[step]; return st?.takes ? (to - from) / st.takes : st?.play ? (to - from) / 3 : timeScale; };
    const held = () => timed && ready && s.t >= span()[1] - lengthOf(s) * 1e-9;

    // The run is integrated on fixed times, finer inside events, so replays at any speed match the plotted curve.
    let ticks_ = [0], tick = 0, head = 0;
    const windows = () => steps.filter((st) => st.play).map((st) => ({ from: st.play[0], to: st.play[1], real: st.takes || 3 }));
    function layTicks() {
      const end = lengthOf(s), list = windows().map((w) => ({ ...w, to: Math.min(w.to, end) })).filter((w) => w.from < w.to);
      const edges = [...new Set([0, end, ...list.flatMap((w) => [w.from, w.to])])].sort((x, y) => x - y);
      ticks_ = [0];
      for (let i = 1; i < edges.length; i++) {
        const from = edges[i - 1], size = edges[i] - from, inside = list.filter((w) => w.from <= from && w.to >= edges[i]);
        const n = Math.max(1, Math.ceil(size / Math.min(timeScale / 240, ...inside.map((w) => (w.to - w.from) / w.real / 240)) - 1e-6));
        for (let k = 1; k <= n; k++) ticks_.push(k === n ? edges[i] : from + (size * k) / n);
      }
      const dense = list.map((w) => ({ ...w, gap: (w.to - w.from) / 300 }));
      sampling = (t) => Math.min(end / 600, ...dense.filter((w) => t >= w.from - w.gap && t <= w.to + w.gap).map((w) => w.gap)) * 0.999;
    }
    let sampling = () => 0;
    function seek(time) {
      head = time;
      for (const slack = lengthOf(s) * 1e-9; tick + 1 < ticks_.length && ticks_[tick + 1] <= time + slack;) { tick++; run(s, ticks_[tick] - s.t); s.t = ticks_[tick]; }
    }
    // Without motion, a step shows the end of its event at once; pressing Play still plays it.
    function replay(fromStart = !reduced) {
      restart();
      if (!halted) attempt(() => seek(span()[fromStart ? 0 : 1]));
      refresh(0, true); sync();
    }
    function attempt(act) {
      try { act(); } catch (error) { report("error", "update", `threw ${error.message}`); halted = true; }
      const bad = Object.keys(s).find((key) => typeof s[key] === "number" && !Number.isFinite(s[key]));
      if (bad) { report("error", `update: s.${bad}`, `became ${s[bad]} at t=${seconds(s.t, s.t)}; check for division by zero, or lower timeScale`); halted = true; }
      if (halted) { playing = false; sync(); showErrors(); }
      return !halted;
    }
    function restart() {
      halted = false;
      s = fresh(values());
      tick = head = 0;
      plots.forEach((plot) => { plot.history = []; plot.lo = plot.hi = undefined; });
      if (!attempt(() => { run(s, 0); s.t = 0; if (timed) { layTicks(); traceRun(); } })) return;
      record(); refresh(0, true);
    }
    function settle() { if (!ready) return; try { spec.update?.(s, 0); } catch (error) { report("error", "update", `threw ${error.message}`); } refresh(0, true); }
    function refresh(dt, snap) { if (snap) plots.forEach((p) => { p.lo = p.hi = undefined; }); paint(dt, snap); drawCharts(); }
    function drawCharts() { if (ladder) drawLadder(); plots.forEach(drawPlot); }

    function advance(real) {
      if (held()) return;
      if (timed) {
        if (attempt(() => seek(Math.min(span()[1], head + real * tempoOf()))) && held()) { paint(0, true); drawCharts(); sync(); }
        return;
      }
      for (let i = 0; i < 4; i++) if (!attempt(() => run(s, (real * timeScale) / 4))) return;
      record();
    }
    let last = null, drawn = 0, told = 0;
    function frame(now) {
      const real = last === null ? 0 : Math.min(0.05, (now - last) / 1000);
      last = now;
      for (const [id, tween] of tweens) {
        tween.at = Math.min(1, tween.at + real / 0.9);
        setParam(id, tween.from + (tween.to - tween.from) * (1 - (1 - tween.at) ** 3));
        if (tween.at === 1) tweens.delete(id);
      }
      const moving = moved < 1;
      if (moving) moveCamera(real);
      if (playing && !held()) {
        clock += real * speed;
        // An event waits until the camera has arrived.
        if (!moving || !timed) advance(real * speed);
        if (!held()) paint(real * speed);
        if (now - drawn > (timed ? 30 : 50)) { drawn = now; drawCharts(); }
      }
      if (moving || plots.some((plot) => plot.moving && !(playing && !held()))) drawCharts();
      if (now - told > 500) { told = now; tell(); }
      requestAnimationFrame(frame);
    }
    function tell() {
      const values = Object.fromEntries(Object.entries(s).filter(([, v]) => ["number", "string", "boolean"].includes(typeof v)).slice(0, 40).map(([k, v]) => [k, typeof v === "number" ? +v.toPrecision(4) : v]));
      if (step >= 0) values.step = plain(steps[step].title);
      window.dm.state(values);
    }
    addEventListener("keydown", (event) => {
      if (event.target.closest?.("input, select, textarea")) return;
      if (story && event.key === "ArrowRight") goto(step + 1);
      else if (story && event.key === "ArrowLeft") goto(step - 1);
      else if (event.key === " " && !event.target.closest?.("button")) play.click();
      else return;
      event.preventDefault();
    });

    // -- self-audit, run by `presentation.py check` ---------------------------------
    const tinted = (path, c) => { if (c && !isColour(c)) report("error", path, `"${c}" is not a colour; use ${Object.keys(COLORS).join(", ")}`); };
    function outputs(state) {
      const out = [];
      const take = (path, v, ...rest) => { if (typeof v === "function") { const r = ev(path, v, state, ...rest); if (path.endsWith(".color")) tinted(path, r); out.push(typeof r === "number" ? +r.toPrecision(4) : r); } };
      for (const { id, p } of parts) for (const key of ["value", "temp", "rate", "level", "on", "alert", "color", "values", "mark", "current"]) take(`parts.${id}.${key}`, p[key]);
      for (const { id, p } of parts) if (circuit && p.secondary) take(`parts.${id}.secondary.current`, p.secondary.current);
      links.forEach((l, i) => ["value", "rate", "temp", "color"].forEach((key) => take(`links[${i}].${key}`, l[key])));
      charts.forEach((c, i) => { for (const [n, f] of Object.entries(c.series)) (c.x ? [0.2, 0.5, 0.8].map((q) => c.x[0] + q * (c.x[1] - c.x[0])) : [null]).forEach((x) => (x === null ? take(`charts[${i}].series["${n}"]`, f) : take(`charts[${i}].series["${n}"]`, f, x))); if (c.mark) take(`charts[${i}].mark`, c.mark); });
      return JSON.stringify(out);
    }
    function audit() {
      const warn = (path, message) => report("warning", path, message);
      const fixed = (path, c) => { if (typeof c === "string") tinted(path, c); };
      parts.forEach(({ id, p }) => fixed(`parts.${id}.color`, p.color));
      links.forEach((l, i) => fixed(`links[${i}].color`, l.color));
      const names = new Set();
      const probe = (state) => new Proxy(state, { get(target, key) {
        if (typeof key === "string" && !(key in target) && key !== "toJSON") names.add(key);
        return target[key];
      } });
      const probed = fresh(defaults);
      try { run(probed, 1e-3); run(probe(probed), 1e-3); outputs(probe(probed)); } catch (error) { report("error", "update", `threw ${error.message}`); }
      for (const key of names) {
        const guess = nearest(key, Object.keys(probed));
        report("error", `s.${key}`, `is read but never set${guess ? `; did you mean s.${guess}?` : ""} Available: ${Object.keys(probed).join(", ")}`);
      }
      const clashes = new Map(), worst = new Map(), longText = new Map(), moving = new Set(), flat = new Map();
      const simulate = (values, where) => {
        const state = fresh(values);
        const trail = [], real = timed ? lengthOf(state) / timeScale : 20, ranges = charts.map(() => ({}));
        if (timeline) trail.push(JSON.stringify(state.plan.list));
        for (let i = 0; i < real * 60; i++) {
          for (let n = 0; n < 4; n++) run(state, timeScale / 240);
          const bad = Object.keys(state).find((key) => typeof state[key] === "number" && !Number.isFinite(state[key]));
          if (bad) { report("error", `update: s.${bad}`, `became ${state[bad]} at t=${seconds(state.t, state.t)} with ${where}`); return ""; }
          if (i % 20 === 0) {
            trail.push(outputs(state));
            charts.forEach((c, n) => { if (!c.x) for (const [name, f] of Object.entries(c.series)) { const v = f(state), r = (ranges[n][name] ??= [v, v]); r[0] = Math.min(r[0], v); r[1] = Math.max(r[1], v); } });
            for (const { id, p, valueChars } of parts) {
              const text = p.value === undefined || p.kind === "cells" ? "" : show(ev(`parts.${id}.value`, p.value, state));
              if (text && wrap(text, valueChars).clipped) longText.set(id, `"${text}" does not fit; keep it under ${valueChars * 2 - 6} characters`);
            }
            const ranged = (path, v, lo, hi, hint) => { if (v === undefined) return; const got = num(path, v, state, lo); const past = Math.max(lo - got, got - hi); if (past > 1e-6 && past > (worst.get(path)?.past || 0)) worst.set(path, { past, message: `reached ${show(got)} with ${where}; ${hint}` }); };
            for (const { id, p } of parts) {
              ranged(`parts.${id}.rate`, p.rate, -1, 1, "rate must stay within -1..1, so divide by its maximum");
              ranged(`parts.${id}.level`, p.level, 0, 1, "level must stay within 0..1, so divide by its capacity");
              ranged(`parts.${id}.temp`, p.temp, tempRange[0] - 5, tempRange[1] + 5, `widen tempRange (now [${tempRange}]) or fix the model`);
            }
            if (powered) {
              const { unbalanced, mismatched, missing } = amps(state);
              for (const { at, terminals } of unbalanced) if (!clashes.has(String(at))) clashes.set(String(at), `currents do not balance on the wire at [${at.join(", ")}] with ${where}: ${terminals.map((t) => `${t.id} ${t.into < 0 ? "takes" : "brings"} ${show(Math.abs(t.into))}`).join(", ")}. Fix a value or a direction (current runs from -> to), or omit one part's current and it is worked out`);
              for (const m of mismatched) if (!clashes.has(m.id)) clashes.set(m.id, `needs a secondary current of ${show(m.expected)} when the primary carries ${show(m.primary)}, but it is ${show(m.secondary)} with ${where}; give only one winding's current, or omit ratio when the core stores energy, as in a flyback`);
              if (missing.length) clashes.set("missing", `current is unknown for ${missing.join(", ")}; give a current to enough of them, 0 when they block`);
            }
            links.forEach((l, n) => ranged(`links[${n}].rate`, l.rate, -1, 1, "rate must stay within -1..1, so divide by its maximum"));
          }
        }
        ranges.forEach((r, n) => Object.entries(r).forEach(([name, [lo, hi]]) => { if (hi - lo > 1e-9 * Math.max(1, Math.abs(hi))) moving.add(`${n}/${name}`); }));
        // A series that moves, but by less than about a line's width on its chart.
        ranges.forEach((r, n) => {
          const all = Object.values(r), hi = Math.max(...all.map((v) => v[1])), lo = Math.min(...all.map((v) => v[0]));
          const span = hi - lo + 2 * Math.max((hi - lo) * 0.12, Math.abs(hi) * 0.02);
          for (const [name, v] of Object.entries(r)) { const key = `charts[${n}].series["${name}"]`; flat.set(key, Math.max(flat.get(key) || 0, (v[1] - v[0]) / span || 0)); }
        });
        return trail.join("|");
      };
      try {
        const base = simulate(defaults, "the default parameters");
        for (const [id, p] of Object.entries(params)) {
          let changed = extremes(p).map((value) => simulate({ ...defaults, [id]: value }, `${id}=${value}`)).some((out) => out !== base);
          // Some parameters matter only in combination, e.g. a manual setting while automatic control is off.
          for (const [other, q] of changed ? [] : Object.entries(params).filter(([o]) => o !== id)) {
            for (const context of extremes(q)) {
              const with_ = { ...defaults, [other]: context }, reference = simulate(with_, `${other}=${context}`);
              changed ||= extremes(p).some((value) => simulate({ ...with_, [id]: value }, `${id}=${value}, ${other}=${context}`) !== reference);
            }
          }
          if (!changed) warn(`params.${id}`, `changing it alters nothing visible; ${p.options ? `option values are strings, so compare s.${id} === "${extremes(p)[0]}"` : `use s.${id} in update`}, or remove it`);
        }
      } catch (error) { report("error", "update", `threw ${error.message}`); }
      const columns = Math.max(0, ...Object.values(grid).map((a) => a[0])) + 1;
      // Steps that zoom in on their focus keep a larger drawing readable.
      const [wide, many] = steps.filter((st) => st.focus?.length).length > 1 ? [7, 14] : [5, 10];
      if (columns > wide) warn("parts", `${columns} columns are too narrow to read; use at most ${wide} and add rows`);
      if (parts.length > many) warn("parts", `${parts.length} parts are hard to follow; split into two scenes of at most ${many}`);
      for (const part of parts) {
        if (part.label.clipped) warn(`parts.${part.id}.label`, `"${part.p.label}" is cut off; use at most 2 lines of 14 characters`);
        if (part.sub.clipped) warn(`parts.${part.id}.sub`, `"${part.p.sub}" is cut off; move the detail to info`);
        if (!circuit && parts.length > 1 && !links.some((l) => l.from === part.id || l.to === part.id)) warn(`parts.${part.id}`, "is not connected by any link");
      }
      for (const [at, message] of clashes) report("error", at === "missing" ? "parts" : spec.parts[at] ? `parts.${at}.ratio` : "wires", message);
      const electrical = parts.filter((p) => ["resistor", "capacitor", "inductor", "diode", "mosfet", "switch", "transformer"].includes(p.p.kind));
      if (!circuit && electrical.length >= 3) warn("parts", "this is a circuit drawn as boxes; draw a schematic instead: give each part from and to grid points and join them with wires");
      if (circuit && !powered) warn("parts", "no part has a current, so nothing flows; add current: s => amperes to the parts whose current you know");
      for (const [path, w] of worst) warn(path, w.message);
      for (const [id, message] of longText) warn(`parts.${id}.value`, message);
      charts.forEach((c, i) => { if (!c.x && !Object.keys(c.series).some((n) => moving.has(`${i}/${n}`))) warn(`charts[${i}]`, "stays a flat line over time; plot something update changes gradually, or use x: [min, max] for a relationship"); });
      for (const [path, share] of flat) if (share > 1e-9 && share < 0.02) warn(path, `changes by only ${show(share * 100)}% of the chart's height, so the reader sees a flat line; check that the model's constants match the unit of s.t${spec.timeUnit ? ` (${spec.timeUnit})` : ""}, or give it its own chart`);
      for (const name of asked) if (!planned.has(name)) report("error", `s.got/s.sent("${name}")`, `no message has that id or label. Messages: ${[...planned].join(", ")}`);
      charts.forEach((c, i) => { if (c.window && timed) warn(`charts[${i}].window`, "does nothing here, since the plots show the whole run and zoom into each step's play; delete it"); });
      steps.forEach((st, i) => {
        if (st.play && timeline && st.play[0] >= plan({ ...defaults, ...st.set }).end) warn(`steps[${i}].play`, "starts after the last message has arrived");
        const same = i && JSON.stringify([st.focus, st.set, st.play]) === JSON.stringify([steps[i - 1].focus, steps[i - 1].set, steps[i - 1].play]);
        if (i && (same || (!st.focus?.length && !Object.keys(st.set || {}).length && !st.play))) warn(`steps[${i}]`, `changes nothing on the stage; add focus${Object.keys(params).length ? ", set" : ""}${spec.update || timeline ? ", play: [from, to]" : ""} so the reader sees what the text says`);
      });
      const live = (x, keys) => keys.some((key) => typeof x[key] === "function");
      if (!Object.keys(params).length) warn("params", "nothing for the reader to change; add 1 to 4 parameters that show cause and effect");
      if (!spec.update && !timeline && !charts.length && !links.some((l) => live(l, ["rate"])) && !parts.some(({ p }) => live(p, ["current"]) || (p.secondary && live(p.secondary, ["current"])))) warn("update", "nothing is modelled, so motion carries no meaning; make at least one rate, temp, level or value depend on s");
      links.forEach((l, i) => { if (l.rate === undefined && !timeline) warn(`links[${i}].rate`, "is not set, so the flow never changes; use rate: s => 0..1"); });
      // Choices walked through in order are a hand-made timeline: the reader gets a slide show, not motion.
      for (const [id, p] of Object.entries(params)) {
        if (!p.options || charts.some((c) => !c.x)) continue;
        const keys = Array.isArray(p.options) ? p.options : Object.keys(p.options);
        const walked = steps.map((st) => keys.indexOf(st.set?.[id])).filter((k, i, all) => k >= 0 && k !== all[i - 1]);
        if (walked.length >= 3 && walked.every((k, i) => !i || k > walked[i - 1])) warn(`params.${id}`, `the steps walk through its options in order, so it is a slide show of a sequence; delete it and let time run: ${parts.length > 1 ? "use messages for events between parts, with play: [from, to] per step, or " : ""}change state gradually in update from s.t and plot it in charts. If the options are real alternatives, let the steps compare only two`);
      }
      if (parts.length === 1 && parts[0].p.kind !== "cells" && !charts.length) warn("parts", "one part alone shows no cause and effect; add what acts on it with links, or a chart of what changes");
      for (const { id, p } of circuit ? [] : parts) {
        const named = NAMES[p.kind], words = [p.label ?? id, p.sub, p.info].filter(Boolean).join(" ");
        if (named && !named.test(words)) warn(`parts.${id}.kind`, `draws a ${p.kind}, but nothing in "${plain(words)}" says it is one; delete kind to show a plain block, or name the ${p.kind} in label, sub or info`);
      }
      const long = [...planned].length ? s.plan.list.filter((m) => m.label.length > 16) : [];
      if (s.plan?.list.length > 3 && long.length) warn("messages", `long labels crowd the timeline: ${[...new Set(long.map((m) => `"${m.label}"`))].slice(0, 3).join(", ")}; use at most 16 characters and explain in the step text`);
      if (!steps.length) warn("steps", "no guided steps; add 3 to 5 that each isolate one idea");
      return problems;
    }
    // A deterministic jump forward, so checks and screenshots show developed behaviour.
    function skip(real) {
      for (const [id, tween] of tweens) setParam(id, tween.to);
      tweens.clear();
      moved = 1; look = aim; applyCamera();
      if (timed) { const [from, to] = span(); clock += real; if (s.t < mix(from, to, 0.6)) seek(mix(from, to, 0.6)); }
      else for (let i = 0; i < real * 30; i++) { clock += 1 / 30; advance(1 / 30); paint(1 / 30); }
      refresh(0, true);
    }

    sync();
    if (story) goto(0);
    s = fresh(values());
    run(s, 0); s.t = 0;
    layout(); ready = true;
    if (timed) replay(); else { record(); drawCharts(); }
    let size = "";
    new ResizeObserver(() => requestAnimationFrame(() => {
      const expanded = document.body.classList.contains("fullscreen") && !document.body.classList.contains("flow");
      const next = `${stage.clientWidth},${expanded ? stage.clientHeight : ""},${document.body.className}`;
      if (next !== size) { size = next; layout(); }
      drawCharts();
    })).observe(stage);
    if (fatal()) showErrors();
    Object.assign(window.__scene, { audit, skip, goto: story ? goto : null, steps: steps.length });
    Object.defineProperty(window.__scene, "state", { get: () => s });
    requestAnimationFrame(frame);
  }
  window.dm.scene = scene;
})();
