# `scene` — animated, interactive explanations

A ```` ```scene Caption ```` block holds **one JavaScript object**: what exists, how it is connected and how it behaves.
The engine draws it: layout, line routing, animated symbols, flow speed, colours, charts, sliders, guided steps, fullscreen and PDF capture.
Never write coordinates in pixels, SVG, CSS or animation code.

## Method

1. State the one thing the reader should see happen, e.g. "halving the flow doubles the temperature rise".
2. Choose the shape. **Continuous** (heat, current, load): parts, `links` with `rate`, and `update`. **One run with key moments** (a step response, start-up, fault or crash): the same with `duration`, and `play` on the steps; read *Events* below. **Discrete events in order** (protocols, handshakes, retries, request traces): `messages`. **An algorithm**: a `cells` part. **A relationship**: `charts` with `x`. **An electric circuit**: a schematic with `from`, `to` and `wires`; read *Circuits* below first.
   Then pick 2 to 8 parts.
3. Write `update(s, dt)`: the smallest honest model that produces the effect. Use real units.
4. Bind what is seen to `s`: `rate` moves things, `temp` colours them, `level` fills them, `value` prints them.
5. Add 1 to 4 `params` that cause the effect, and a chart if the effect is about time or a relationship.
6. Add 3 to 5 `steps`. Start with an overview (no `focus`); each later step isolates one idea: `focus` zooms in on its parts, `play` on its moment, and `set` changes a parameter.
7. Run `presentation.py open <doc.md> --model <model-id>`, which checks every figure. Fix every message, view the screenshots, repeat until `check.ok` is true.

## Complete example

```scene Flow and heat
{
  title: "Flow sets the temperature rise",
  params: {
    heat: { label: "Heat load", min: 100, max: 1000, value: 600, unit: "W" },
    flow: { label: "Pump flow", min: 0.5, max: 4, value: 2, step: 0.1, unit: "L/min" },
  },
  init: { hot: 30 },
  timeScale: 2,
  tempRange: [20, 60],
  update(s, dt) {
    s.rise = s.heat / (s.flow / 60 * 4180);
    s.hot += (30 + s.rise - s.hot) / 3 * dt;
  },
  parts: {
    pump:  { kind: "pump", label: "Pump", value: s => s.flow.toFixed(1) + " L/min" },
    plate: { label: "Cold plate", temp: s => s.hot, value: s => s.heat.toFixed(0) + " W", info: "Heat enters the water here." },
    rad:   { kind: "radiator", label: "Radiator", temp: s => s.hot },
    tank:  { kind: "tank", label: "Reservoir", temp: 30, level: 0.7 },
  },
  links: [
    { from: "pump", to: "plate", rate: s => s.flow / 4, temp: 30, label: "cold" },
    { from: "plate", to: "rad", rate: s => s.flow / 4, temp: s => s.hot, label: "hot", value: s => s.hot.toFixed(1) + " °C" },
    { from: "rad", to: "tank", rate: s => s.flow / 4, temp: 30 },
    { from: "tank", to: "pump", rate: s => s.flow / 4, temp: 30 },
  ],
  charts: [
    { title: "Outlet temperature", unit: "°C", series: { Outlet: s => s.hot } },
    { title: "Rise against flow", unit: "°C", x: [0.5, 4], xlabel: "flow (L/min)", mark: s => s.flow,
      series: { Rise: (x, s) => s.heat / (x / 60 * 4180) } },
  ],
  steps: [
    { title: "One closed loop", text: "The same water carries heat from the plate to the radiator, over and over." },
    { title: "Less flow, hotter water", text: "The same heat enters less water each second, so each litre warms more.", focus: ["pump", "plate"], set: { flow: 0.5 } },
    { title: "More flow has diminishing returns", text: "Going from 2 to 4 L/min saves far less than going from 0.5 to 1.", focus: ["plate", "rad"], set: { flow: 4 } },
  ],
}
```

## The state object `s`

`s` holds every parameter, everything in `init`, anything `update` assigns, and `s.t` (simulated seconds).
Functions receive `s` and return a value. A fixed value works wherever a function does.

| Key | Meaning |
|---|---|
| `title` | Accessible name |
| `params` | Reader controls, below |
| `init` | Starting state: an object, or `params => object` |
| `update(s, dt)` | Advance the model by `dt` simulated seconds by assigning to `s` |
| `timeScale` | Simulated seconds per real second, default 1. Pick it so the effect takes 3 to 10 real seconds: `6` for heating, `2e-5` for a 100 kHz converter. Omit it for a run with `duration`, `play` or `messages` |
| `duration` | Length of a run that plays once and stops, in the unit of `s.t`; see *Events*. Omit it for steady behaviour, and with `messages` |
| `messages` | Discrete events, below |
| `timeUnit` | Unit shown on time axes, e.g. `"ms"`, when `t` is not in seconds |
| `tempRange` | `[cold, hot]` for the blue-to-red scale, default `[20, 90]` |
| `layout` | `"loop"` or `"row"`; normally omit, since the engine detects loops and layers |

**`params`**: number `{ label, min, max, value, step?, unit? }`; toggle `{ label, value: true }`; choice `{ label, options: ["a", "b"], value: "a" }` or `options: { key: "Shown name" }`. A choice arrives in `s` as its string key, so compare `s.mode === "fast"`, never a number.

## Math

`$V_{out}$` works in every string: labels, `sub`, step text, chart titles, series names and control labels. Double each backslash: `"$\\Delta V$"`.
It is drawn on one line, so a fraction becomes `a/b`; put large equations in the document.

## `parts: { id: {...} }`

| Key | Effect |
|---|---|
| `kind` | Symbol, below. Omit it for a plain block with the name and live value |
| `label`, `sub`, `info` | Name (short), one muted line, hover explanation |
| `value` | Live text, e.g. `s => s.v.toFixed(1) + " V"` |
| `temp` | Number coloured through `tempRange` |
| `rate` | -1..1: how fast it spins or pulses. Defaults to its links' rate |
| `level` | 0..1: fill of a tank, battery, queue, capacitor, gauge, lamp, valve; a bar on a plain block |
| `on` | Boolean: conducting or stopped (switch, mosfet, diode, motor…) |
| `alert` | `s => s.temp > 85 && "Too hot"`: red outline and badge |
| `color` | `cyan orange green amber red purple blue muted`; normally omit |
| `at` | `[column, row]` grid cell. Give it on every part or on none |

**A symbol must depict the part itself.** Never pick the nearest one: a capacitor drawn as a battery is wrong, a plain block is not.
In block diagrams of control loops and signal chains, leave `kind` out everywhere.
`check` warns when a part's text does not name what its symbol shows.

Kinds — general: `user cloud document sensor controller gauge lamp`;
fluid and thermal: `pump fan radiator tank valve heater chip`;
electrical, for a block diagram: `source` (AC) `battery motor transformer`; for a circuit use a schematic, below;
software: `server database queue chip`; arrays: `cells`.

`cells` shows a list for algorithms and buffers: `values: s => s.items` and `mark: s => ({ [s.lo]: "lo", [s.hi]: "hi" })` (index → caption).
Step an algorithm by accumulating `dt` and acting about once a second.

## `links: [ {...} ]`

`from`, `to` (part ids), `kind`, `label`, `value`, `rate` (-1..1; negative reverses), `temp`, `id` (to use in `focus`).
Kinds: `fluid` (default, a pipe), `air`, `heat`, `power`, `signal`, `data`, `mechanical`.
Always set `rate`, divided by its maximum, so motion means something: `rate: s => s.flow / 4`.

## `messages: [ {...} ]` — events in order

Each message travels as a labelled capsule and is drawn on a timeline under the stage. Lines between parts are added for you.
The run plays once and stops; changing a parameter or step replays it.

```scene A retry hides one lost request
{
  title: "Retry after a timeout",
  timeUnit: "ms",
  params: { drop: { label: "Drop the first request", value: true } },
  messages: s => s.drop ? [
    { at: 0, from: "client", to: "api", label: "GET /order", takes: 40, lost: true },
    { at: 100, from: "client", to: "api", id: "retry", label: "GET again", takes: 40 },
    { at: 150, from: "api", to: "client", id: "reply", label: "200 OK", takes: 40, color: "green" },
  ] : [
    { at: 0, from: "client", to: "api", label: "GET /order", takes: 40 },
    { at: 50, from: "api", to: "client", id: "reply", label: "200 OK", takes: 40, color: "green" },
  ],
  parts: {
    client: { kind: "user", label: "Client", value: s => s.got("reply") ? "done" : s.sent("retry") ? "retrying" : "waiting" },
    api: { kind: "server", label: "API", value: s => s.sent("reply") ? "answered" : "idle" },
  },
  steps: [
    { title: "The request vanishes", text: "Neither side is told, so the client can only wait.", set: { drop: true }, play: [0, 90] },
    { title: "The timer fires", text: "After 100 ms the client sends the same request again.", set: { drop: true }, play: [90, 210] },
    { title: "Without the loss", text: "The same exchange finishes in under half the time.", set: { drop: false } },
  ],
}
```

- `at` is the sending time and `takes` the travel time, in any one unit; name it with `timeUnit`. Omit `timeScale`: the engine picks a readable pace.
- `lost: true` drops it halfway. `id` names it for `s.got("id")` (arrivals so far) and `s.sent("id")` (departures so far); without an `id`, use its label.
- Keep labels to 16 characters: `seq 1500`, `ACK 1500`, not `bytes 1500–1999 (lost)`.
- Build the array with a loop when it is regular, and return a different array per parameter value. Read only parameters inside it.
- Derive part values, alerts and charts from `s.got` and `s.sent`, so they always agree with what is on screen.
- A step's `play: [from, to]` zooms the timeline to that part of the run; see *Events*.

## Events: zoom into the moments that matter

Give each key moment of a run its own step with `focus` and `play: [from, to]` (simulated time).
The camera moves to the parts in `focus`, every plot zooms to `play`, and that moment runs in slow motion and stops.
The reader steps through with the arrow keys and can pause, replay or change the speed. The first step has neither key: it shows the whole run, with every event shaded on the plots.

```scene Load step in a control loop
{
  title: "Voltage loop catches a load step",
  timeUnit: "ms",
  duration: 12,
  params: { load: { label: "Load step", min: 2, max: 20, value: 12, unit: "A" } },
  init: { v: 12, i: 4, u: 4, x: 4 },
  update(s, dt) {
    s.need = s.t < 2 ? 4 : 4 + s.load;
    s.err = 12 - s.v;
    s.x += s.err * 6 * dt;
    s.u = s.x + s.err * 9;
    s.i += (s.u - s.i) / 0.15 * dt;
    s.v += (s.i - s.need) / 6 * dt;
  },
  parts: {
    ref: { label: "$V_{ref}$", value: "12 V", at: [0, 0] },
    sum: { label: "Error", value: s => s.err.toFixed(2) + " V", at: [1, 0] },
    pi: { label: "PI", sub: "$K_p + K_i/s$", value: s => s.u.toFixed(1) + " A", at: [2, 0] },
    pwm: { label: "PWM", at: [3, 0] },
    stage: { label: "Power stage", value: s => s.i.toFixed(1) + " A", at: [4, 0] },
    cap: { label: "$C_{out}$", level: s => s.v / 14, value: s => s.v.toFixed(2) + " V", at: [5, 0] },
    out: { label: "Load", level: s => s.need / 24, value: s => s.need.toFixed(0) + " A", at: [6, 0] },
    adc: { label: "ADC", value: s => s.v.toFixed(2) + " V", at: [3, 1] },
  },
  links: [
    { from: "ref", to: "sum", kind: "signal", rate: 0.3 },
    { from: "sum", to: "pi", kind: "signal", rate: s => Math.min(1, Math.abs(s.err)) },
    { from: "pi", to: "pwm", kind: "signal", rate: s => s.u / 40 },
    { from: "pwm", to: "stage", kind: "signal", rate: s => s.u / 40 },
    { from: "stage", to: "cap", kind: "power", rate: s => s.i / 40 },
    { from: "cap", to: "out", kind: "power", rate: s => s.need / 40 },
    { from: "cap", to: "adc", kind: "signal", rate: 0.3 },
    { from: "adc", to: "sum", kind: "signal", rate: 0.3 },
  ],
  charts: [
    { title: "Output voltage", unit: "V", series: { "$V_{out}$": s => s.v } },
    { title: "Currents", unit: "A", series: { Load: s => s.need, Inductor: s => s.i } },
  ],
  steps: [
    { title: "The whole response", text: "A load step at 2 ms pulls the output down; the loop brings it back." },
    { title: "The load steps", text: "The capacitor alone supplies the extra current.", focus: ["cap", "out"], play: [1.9, 2.2] },
    { title: "The loop sees it", text: "The error grows and the controller asks for more.", focus: ["sum", "pi"], play: [2.1, 2.8] },
    { title: "Recovery", text: "Inductor current $i_L$ passes the load and refills the capacitor.", focus: ["stage", "cap"], play: [2.6, 6], takes: 5 },
  ],
}
```

- An event lasts 3 real seconds however short it is; set `takes: 6` on the step for more or less.
- Order the steps as cause and effect. Start `play` just before the trigger, so the reader sees it happen.
- `focus` the parts whose change explains the event, usually 2 or 3 neighbours. Parts far apart leave no room to zoom.
- Wider systems stay readable this way: with two or more `focus` steps, up to 7 columns and 14 parts.
- With `timeUnit: "µs"`, `s.t`, `dt`, `play` and `duration` are all in µs, so give the model's constants in matching units: L in µH and C in µF.
- `update` must depend only on `s` and `dt`, so that a replay repeats the plotted curve. Omit `timeScale` and chart `window`.

## Circuits: a schematic

Draw a circuit as a schematic, never as boxes and links. Each part spans two grid points, `from` → `to`; `wires` join points on the same grid.

```scene A buck converter's two current paths
{
  title: "Buck converter, 12 V in",
  timeUnit: "µs", timeScale: 3,
  params: { duty: { label: "Duty cycle", min: 0.2, max: 0.8, step: 0.05, value: 0.5 } },
  init: { i: 1.25, v: 6, on: true },
  update(s, dt) {
    s.on = s.t % 10 < 10 * s.duty;
    s.i = Math.max(0, s.i + ((s.on ? 12 : 0) - s.v) / 20 * dt);  // 20 µH; the diode blocks reverse current
    s.v += (s.i - s.v / 3) / 20 * dt;                            // 20 µF, 3 Ω load
  },
  parts: {
    vin:  { kind: "dcsource", label: "Vin", value: "12 V", from: [0, 1], to: [0, 0] },
    q:    { kind: "mosfet", label: "Q1", value: s => s.on ? "on" : "off", on: s => s.on, from: [0, 0], to: [1, 0], current: s => s.on ? s.i : 0 },
    d:    { kind: "diode", label: "D1", from: [1, 1], to: [1, 0] },
    l:    { kind: "inductor", label: "L 20 µH", value: s => s.i.toFixed(1) + " A", from: [1, 0], to: [2, 0], current: s => s.i },
    c:    { kind: "capacitor", label: "C 20 µF", from: [2, 0], to: [2, 1], info: "Absorbs the ripple" },
    load: { kind: "resistor", label: "Load 3 Ω", value: s => s.v.toFixed(1) + " V", from: [3, 0], to: [3, 1], current: s => s.v / 3 },
    gnd:  { kind: "ground", at: [0, 1] },
  },
  wires: [
    [[2, 0], [3, 0]],
    [[0, 1], [3, 1]],
  ],
  charts: [
    { title: "Inductor current", unit: "A", window: 60, series: { Current: s => s.i } },
    { title: "Output voltage", unit: "V", window: 60, series: { Output: s => s.v, Target: s => 12 * s.duty } },
  ],
  steps: [
    { title: "Two paths take turns", text: "With Q1 on, the input feeds the inductor and its current rises. With Q1 off, D1 keeps the current going and it falls." },
    { title: "The inductor never lets go", text: "Its current cannot jump, so D1 must take over the moment Q1 opens.", focus: ["d", "l"] },
    { title: "Duty sets the voltage", text: "At 75 % duty the output settles near 9 V, after a transient.", focus: ["c", "load"], set: { duty: 0.75 } },
  ],
}
```

- Lay it out as a textbook does: supply on the left, load on the right, positive rail in row 0, ground rail in the last row, shunt parts vertical between them.
- One part per grid step. Parts that share a point are joined without a wire. A wire along a rail joins every terminal it passes; wires that only cross do not join.
- `current: s => amperes`, positive from `from` to `to`; no scaling. **Give it only for the parts you know**: Kirchhoff's current law supplies the rest and every wire, and `check` names any junction that does not balance.
- A source's positive terminal is `to`; a diode conducts from `from` to `to`; a mosfet runs drain to source and an npn collector to emitter.
- **Transformer**: `{ kind: "transformer", from: [1, 0], to: [1, 1], secondary: { from: [2, 1], to: [2, 0] }, ratio: 0.5, current: s => s.ip }`. `from`/`to` is the primary and `secondary` the other winding, both vertical over the same rows. `ratio` is secondary turns / primary turns and gives the other winding's current. Polarity dots sit at the primary's `from` and the secondary's `to`; `secondary: { …, inverted: true }` moves the second dot. For a flyback, omit `ratio`, set `inverted: true` and give each winding its own `current`. Keep the two sides unconnected unless they share a ground.
- `on` closes a switch or drives a gate. Diodes light up by themselves when they conduct.
- Symbols: `resistor capacitor inductor diode zener led switch mosfet npn dcsource battery source` (AC) `currentsource ammeter voltmeter lamp motor fuse block transformer`, and, placed with a single `at`, `ground terminal`.
- Integrate the real equations in `update`, so ripple and transients are true.

## `charts: [ {...} ]`

- Over time: `{ title, unit, series: { Name: s => number }, window?, limit?: { value, label } }`. `window` is in simulated seconds, for steady behaviour only.
- A relationship: add `x: [min, max]`, use `(x, s) => number`, and `mark: s => currentX` for the operating point. `xlabel` names the axis.
- Colours are automatic; override with `colors: { Name: "orange" }`.
- Up to 3 series, all in one unit; use a second chart for another unit. A scene may consist of charts alone.

## `steps: [ {...} ]`

`{ title, text, focus?: [part or link ids], set?: { param: value }, play?: [from, to], takes?: real seconds }`. One or two sentences of text; parameters glide to their new values.
Never use a choice parameter as a list of story phases: that is a slide show. Let time run, and keep parameters for real "what if" questions.
Every step after the first must change the picture through `focus`, `set` or `play`; text alone is not a step.

## Choosing something else

Use `scene` for systems, flows, circuits, processes, algorithms and relationships.
Use `svg` for a static drawing whose exact geometry is the point, and `widget` only for an interaction a scene cannot express.
