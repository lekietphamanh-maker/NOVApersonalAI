// The 3D Roommaster avatars' shapes: points land where each avatar needs them, and the particle budget follows quality.
import assert from "node:assert/strict";
import test from "node:test";
import {
  fibonacciSphere, graticule, heartSurface, humanoid3d, irisFibres, neuralWeb, particleBudget, ribbonLoop,
} from "../ui/avatarshapes.js";

const triples = (array) => Array.from({ length: array.length / 3 }, (_, i) => [array[i * 3], array[i * 3 + 1], array[i * 3 + 2]]);
const length = ([x, y, z]) => Math.hypot(x, y, z);

test("Geo's globe dots sit on the sphere and cover both poles", () => {
  const dots = triples(fibonacciSphere(500, 0.9));
  assert.equal(dots.length, 500);
  dots.forEach((dot) => assert.ok(Math.abs(length(dot) - 0.9) < 1e-5));
  assert.ok(dots.some(([, y]) => y > 0.85) && dots.some(([, y]) => y < -0.85));
  const grid = triples(graticule(0.9));
  assert.equal(grid.length % 2, 0, "segments come in pairs");
  grid.forEach((point) => assert.ok(Math.abs(length(point) - 0.9) < 1e-5));
});

test("Dia's web wires each node to its neighbours, every wire once, all inside the ball", () => {
  const { nodes, edges } = neuralWeb(40, 3);
  triples(nodes).forEach((node) => assert.ok(length(node) <= 0.95 + 1e-6));
  const keys = edges.map(([a, b]) => `${a}-${b}`);
  assert.equal(new Set(keys).size, keys.length);
  edges.forEach(([a, b]) => assert.ok(a < b && b < 40));
  const linked = new Set(edges.flat());
  assert.equal(linked.size, 40, "no lonely node");
  assert.deepEqual(neuralWeb(40, 3).edges, edges, "seeded: the same web every time");
});

test("Memo's figure keeps the 2D outline and gives the head more depth than the body", () => {
  const { positions, kinds } = humanoid3d([[0.5, 0.34, 0], [0.5, 0.7, 1], [0.1, 0.7, 1]]);
  assert.deepEqual([...kinds], [0, 1, 1]);
  const [head, chest, shoulder] = triples(positions);
  assert.ok(head[1] > chest[1], "head above the chest");
  assert.ok(head[2] > chest[2] && chest[2] > shoulder[2], "rounded: deepest in the middle");
});

test("Max's heart is wider at the top lobes than at the tip and fits the unit box", () => {
  const points = triples(heartSurface(3000));
  points.forEach((point) => point.forEach((value) => assert.ok(Math.abs(value) <= 1.2)));
  const widthNear = (y) => Math.max(...points.filter(([, py]) => Math.abs(py - y) < 0.05).map(([x]) => Math.abs(x)));
  assert.ok(widthNear(0.3) > widthNear(-0.6) * 1.5);
});

test("Faba's ribbons close into loops and Iris's fibres run from pupil to rim", () => {
  const loop = triples(ribbonLoop(100, 0.8, 0.3, 0.5));
  assert.ok(Math.hypot(loop[0][0] - loop[99][0], loop[0][1] - loop[99][1], loop[0][2] - loop[99][2]) < 1e-5);
  const fibres = triples(irisFibres(60, 0.34, 0.85));
  for (let i = 0; i < fibres.length; i += 2) {
    assert.ok(Math.abs(Math.hypot(fibres[i][0], fibres[i][1]) - 0.34) < 1e-5);
    assert.ok(Math.hypot(fibres[i + 1][0], fibres[i + 1][1]) > 0.7);
  }
});

test("the particle budget follows the frame clock's quality, with a floor", () => {
  assert.equal(particleBudget(1000, 1), 1000);
  assert.equal(particleBudget(1000, 0.5), 500);
  assert.equal(particleBudget(1000, 0.1), 350);
  assert.equal(particleBudget(1000, undefined), 1000);
});
