import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const window = {};
vm.runInNewContext(readFileSync(new URL("../assets/schematic.js", import.meta.url), "utf8"), { window });

function build(spec) {
  const problems = [];
  const circuit = window.sceneCircuit.build(spec, (level, path, message) => problems.push(`${path}: ${message}`));
  const wire = (current, from, to) => {
    const at = (n) => circuit.nodes[n].p.join();
    const e = circuit.edges.find((x) => [at(x.a), at(x.b)].sort().join("|") === [from.join(), to.join()].sort().join("|"));
    return current.get(e) * (at(e.a) === from.join() ? 1 : -1);
  };
  return { ...circuit, problems, wire };
}

const parallel = () => ({
  parts: {
    v: { kind: "battery", from: [0, 1], to: [0, 0] },
    r1: { kind: "resistor", from: [1, 0], to: [1, 1] },
    r2: { kind: "resistor", from: [2, 0], to: [2, 1] },
  },
  wires: [[[0, 0], [2, 0]], [[0, 1], [2, 1]]],
});

test("omitted currents and every wire follow from Kirchhoff's current law", () => {
  const c = build(parallel());
  assert.deepEqual(c.problems, []);
  const { I, wire, missing, unbalanced } = c.solve({ r1: 2, r2: 3 });
  assert.equal(I.v, 5);
  assert.equal(missing.length + unbalanced.length, 0);
  assert.equal(c.wire(wire, [0, 0], [1, 0]), 5);
  assert.equal(c.wire(wire, [1, 0], [2, 0]), 3);
  assert.equal(c.wire(wire, [2, 1], [1, 1]), 3);
  assert.equal(c.wire(wire, [1, 1], [0, 1]), 5);
});

test("a wrong current is reported and too few currents are named, not guessed", () => {
  const c = build(parallel());
  assert.equal(c.solve({ v: 4, r1: 2, r2: 3 }).unbalanced.length, 2);
  assert.deepEqual([...c.solve({ r1: 2 }).missing].sort(), ["r2", "v"]);
});

test("crossing wires stay apart, while a wire over a terminal joins it", () => {
  const spec = parallel();
  spec.wires.push([[0.5, -1], [0.5, 2]]);
  const c = build(spec);
  assert.equal(c.nodes.some((n) => n.p.join() === "0.5,0"), false);
  assert.equal(c.nodes.find((n) => n.p.join() === "1,0").degree, 3);
});

test("separate ground symbols are one net and return the current", () => {
  const c = build({
    parts: {
      v: { kind: "battery", from: [0, 1], to: [0, 0] }, r: { kind: "resistor", from: [1, 0], to: [1, 1] },
      g1: { kind: "ground", at: [0, 1] }, g2: { kind: "ground", at: [1, 1] },
    },
    wires: [[[0, 0], [1, 0]]],
  });
  assert.deepEqual(c.problems, []);
  assert.equal(c.solve({ r: 2 }).I.v, 2);
});

test("shorts, loose ends and overlapping parts name the part", () => {
  const has = (change, pattern) => { const spec = parallel(); change(spec); assert.match(build(spec).problems.join("\n"), pattern); };
  has((s) => s.wires.push([[1, 0], [1.5, 0], [1.5, 1], [1, 1]]), /parts\.r1: is short-circuited/);
  has((s) => { s.wires[1] = [[0, 1], [1, 1]]; }, /parts\.r2: loose end at \[2, 1\]/);
  has((s) => { s.parts.r2.from = [1, 0]; s.parts.r2.to = [1, 1]; }, /sits on top of parts\.r1/);
  has((s) => { s.wires[0] = [[0, 0], [0, 1]]; }, /parts\.v: something runs through it/);
});

const coupled = (secondary = {}, extra = {}) => ({
  parts: {
    v: { kind: "source", from: [0, 1], to: [0, 0] },
    t: { kind: "transformer", from: [1, 0], to: [1, 1], secondary: { from: [2, 1], to: [2, 0], ...secondary }, ...extra },
    r: { kind: "resistor", from: [3, 0], to: [3, 1] },
  },
  wires: [[[0, 0], [1, 0]], [[0, 1], [1, 1]], [[2, 0], [3, 0]], [[2, 1], [3, 1]]],
});

test("a transformer's turns ratio carries current between isolated circuits, both ways", () => {
  const c = build(coupled({}, { ratio: 0.1 }));
  assert.deepEqual(c.problems, []);
  const net = (p) => c.nodes.find((n) => n.p.join() === p).net;
  assert.notEqual(net("1,0"), net("2,0"));
  assert.equal(c.solve({ r: 10 }).I.v, 1);
  assert.equal(c.solve({ v: 1 }).I.r, 10);
  assert.equal(c.solve({ r: 10 }).mismatched.length, 0);
  assert.equal(c.solve({ v: 2, r: 10 }).mismatched[0].expected, 20);
  assert.equal(build(coupled({ inverted: true }, { ratio: 0.1 })).solve({ v: 1 }).I.r, -10);
});

test("without a ratio the windings are independent, as in a flyback", () => {
  const c = build(coupled());
  const solved = c.solve({ t: 0, "t.secondary": 3 });
  assert.equal(solved.I.v, 0);
  assert.equal(solved.I.r, 3);
  assert.equal(solved.mismatched.length, 0);
  assert.deepEqual([...c.solve({ r: 3 }).missing].sort(), ["t", "v"]);
});

test("nothing may be drawn between a transformer's windings, but a shared rail beside it may", () => {
  const between = coupled(); between.wires.push([[1.5, 0], [1.5, 1]]);
  assert.match(build(between).problems.join("\n"), /parts\.t: a wire runs between its windings/);
  const rail = coupled(); rail.wires.push([[1, 1], [2, 1]]);
  assert.deepEqual(build(rail).problems, []);
  const shorted = coupled(); shorted.wires.push([[2, 0], [2.5, 0], [2.5, 1], [2, 1]]);
  assert.match(build(shorted).problems.join("\n"), /parts\.t\.secondary: is short-circuited/);
});
