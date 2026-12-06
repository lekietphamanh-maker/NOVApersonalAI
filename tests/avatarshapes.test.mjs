// The Roommaster avatars' shapes: points land where each avatar needs them, and the particle budget follows quality.
import assert from "node:assert/strict";
import test from "node:test";
import {
  IRIS_EYE, fibonacciSphere, flappingRaven, graticule, irisCrest, irisFibres, lightningBolt, mjolnir, particleBudget,
  polylineSegments, ravenOutline, ribbonLoop, seeded, triquetra, valknut, wolfHead, yggdrasil,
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

const inUnitSpace = (segments, limit = 1.25) => [...segments].every((value) => Number.isFinite(value) && Math.abs(value) <= limit);

test("Dia's triquetra: three loops that cross over and under, inside a circle", () => {
  const { knot, ring } = triquetra(240);
  const angles = knot.map(([x, y]) => Math.atan2(y, x)), radii = knot.map(([x, y]) => Math.hypot(x, y));
  const lobes = radii.filter((r, i) => r > radii[(i + 1) % radii.length] && r > radii[(i - 1 + radii.length) % radii.length]);
  assert.equal(lobes.length, 3, "three lobes");
  assert.ok(knot.some(([, , z]) => z > 0.15) && knot.some(([, , z]) => z < -0.15), "it weaves in depth");
  ring.forEach(([x, y]) => assert.ok(Math.abs(Math.hypot(x, y - 0.04) - 0.5) < 1e-6));
  assert.ok(angles.length === 240);
});

test("Memo's ravens: a closed, mirrored outline whose wingtips beat and whose body stays put", () => {
  const outline = ravenOutline();
  assert.ok(outline.length > 20);
  for (const [x, y] of outline) assert.ok(outline.some(([mx, my]) => Math.abs(mx - x) < 1e-9 && Math.abs(my + y) < 1e-9), "symmetric");
  const up = flappingRaven(outline, 1), down = flappingRaven(outline, -1);
  const tip = outline.findIndex(([, y]) => y === Math.max(...outline.map(([, v]) => v)));
  assert.ok(up[tip][2] > 0.3 && down[tip][2] < -0.3, "the wingtip moves the most");
  assert.equal(up[0][2], 0, "the beak doesn't flap");
});

test("Iris's crest: two wings round a staff, the eye above them", () => {
  const { wings, staff, lid } = irisCrest();
  const xs = [...wings].filter((_, i) => i % 3 === 0);
  assert.ok(Math.min(...xs) < -0.8 && Math.max(...xs) > 0.8, "a wing each side");
  const lidYs = [...lid].filter((_, i) => i % 3 === 1);
  assert.ok(Math.min(...lidYs) > IRIS_EYE.y - 0.25 && Math.max(...lidYs) < IRIS_EYE.y + 0.25, "the eye sits on top");
  const staffYs = [...staff].filter((_, i) => i % 3 === 1);
  assert.ok(Math.max(...staffYs) <= IRIS_EYE.y - IRIS_EYE.iris, "the staff stops under the eye");
  assert.ok(IRIS_EYE.pupil < IRIS_EYE.iris);
});

test("Faba's Mjolnir: a wide head above a long handle; a bolt runs from where it starts to where it ends", () => {
  const segments = mjolnir();
  assert.ok(inUnitSpace(segments));
  const points = triples(segments), head = points.filter(([, y]) => y > 0.28), handle = points.filter(([, y]) => y < 0.28);
  assert.ok(Math.max(...head.map(([x]) => Math.abs(x))) > 0.5, "the head is wide");
  assert.ok(Math.max(...handle.filter(([, y]) => y > -0.65).map(([x]) => Math.abs(x))) < 0.1, "the handle is narrow");
  const bolt = triples(lightningBolt([0, 0, 0], [1, 0, 0], seeded(3)));
  assert.deepEqual(bolt[0], [0, 0, 0]);
  assert.deepEqual(bolt.at(-1), [1, 0, 0]);
});

test("Max's Fenrir: a mirrored wolf's head, ears up, snout toward you, two eyes", () => {
  const { edges, eyes } = wolfHead();
  assert.ok(inUnitSpace(edges));
  const points = triples(edges);
  for (const [x, y, z] of points) assert.ok(points.some(([mx, my, mz]) => Math.abs(mx + x) < 1e-6 && my === y && mz === z), "mirrored");
  assert.ok(Math.max(...points.map(([, y]) => y)) > 0.9, "ears up");
  const nose = points.reduce((best, point) => (point[2] > best[2] ? point : best));
  assert.ok(nose[1] < 0, "the snout reaches out below the eyes");
  assert.equal(eyes.length, 2);
  assert.ok(eyes[0][0] < 0 && eyes[1][0] > 0);
});

test("Sentry's valknut and Geo's Yggdrasil fit the frame; the tree has a crown and roots", () => {
  const knot = valknut();
  assert.equal(knot.length % 6, 0);
  assert.ok(inUnitSpace(knot));
  const tree = triples(yggdrasil());
  assert.ok(tree.some(([, y]) => y > 0.6) && tree.some(([, y]) => y < -0.6), "crown above, roots below");
  assert.deepEqual([...yggdrasil()], [...yggdrasil()], "seeded: the same tree every time");
  assert.equal(polylineSegments([[0, 0, 0], [1, 0, 0], [1, 1, 0]], true).length, 18);
});

test("Nova's ribbons close into loops and Iris's fibres run from pupil to rim", () => {
  const loop = triples(ribbonLoop(100, 0.8, 0.3, 0.5));
  assert.ok(Math.hypot(loop[0][0] - loop[99][0], loop[0][1] - loop[99][1], loop[0][2] - loop[99][2]) < 1e-5);
  const fibres = triples(irisFibres(60, IRIS_EYE.pupil, IRIS_EYE.iris));
  for (let i = 0; i < fibres.length; i += 2) {
    assert.ok(Math.abs(Math.hypot(fibres[i][0], fibres[i][1]) - IRIS_EYE.pupil) < 1e-5);
    assert.ok(Math.hypot(fibres[i + 1][0], fibres[i + 1][1]) > IRIS_EYE.pupil);
  }
});

test("the particle budget follows the frame clock's quality, with a floor", () => {
  assert.equal(particleBudget(1000, 1), 1000);
  assert.equal(particleBudget(1000, 0.5), 500);
  assert.equal(particleBudget(1000, 0.1), 350);
  assert.equal(particleBudget(1000, undefined), 1000);
});
