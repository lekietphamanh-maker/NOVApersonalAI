import { test } from "node:test";
import assert from "node:assert/strict";
import { SIGIL_FAMILIES, clampDimension, dimensionName, polytope, project } from "../creative/dimensions.js";

test("each family has the right vertices and edges at every dimension", () => {
  // hypercube: 2^d vertices, each joined to d neighbours (d * 2^d / 2 edges)
  for (const d of [1, 2, 3, 4, 5]) {
    const { vertices, edges } = polytope("cube", d);
    assert.equal(vertices.length, 2 ** d, `cube ${d}D vertices`);
    assert.equal(edges.length, (d * 2 ** d) / 2, `cube ${d}D edges`);
    assert.ok(vertices.every((vertex) => vertex.length === d), "vertices carry d coordinates");
  }
  // simplex: d+1 vertices, every pair joined
  for (const d of [1, 2, 3, 4, 5]) {
    const { vertices, edges } = polytope("simplex", d);
    assert.equal(vertices.length, d + 1, `simplex ${d}D vertices`);
    assert.equal(edges.length, ((d + 1) * d) / 2, `simplex ${d}D edges`);
  }
  // cross-polytope: 2d vertices, joined to all but their opposite (edges = 2d(2d-2)/2)
  for (const d of [2, 3, 4, 5]) {
    const { vertices, edges } = polytope("orthoplex", d);
    assert.equal(vertices.length, 2 * d, `orthoplex ${d}D vertices`);
    assert.equal(edges.length, (2 * d * (2 * d - 2)) / 2, `orthoplex ${d}D edges`);
  }
});

test("a 2D form is flat, a 3D one has depth", () => {
  const flat = project(polytope("square", 2).vertices);
  assert.ok(flat.every((point) => Math.abs(point.z) < 1e-9), "2D sits in the z=0 plane");
  const solid = project(polytope("cube", 3).vertices);
  assert.ok(solid.some((point) => Math.abs(point.z) > 0.5), "3D has points off the plane");
});

test("4D and higher turn over time; lower dimensions hold still", () => {
  const vertices = polytope("cube", 4).vertices;
  const still = project(vertices, { time: 0 });
  const later = project(vertices, { time: 1.5 });
  const moved = still.some((point, i) => Math.hypot(point.x - later[i].x, point.y - later[i].y, point.z - later[i].z) > 0.01);
  assert.ok(moved, "a tesseract projection changes as it rotates");
  const square = polytope("square", 2).vertices;
  const a = project(square, { time: 0 }), b = project(square, { time: 1.5 });
  assert.deepEqual(a, b, "a flat square has no hidden axis to turn");
});

test("dimension names and clamping stay in range", () => {
  assert.equal(dimensionName(1), "1D");
  assert.equal(dimensionName(5), "5D");
  assert.equal(clampDimension(0), 1, "below the floor clamps up");
  assert.equal(clampDimension(9), 5, "above the ceiling clamps down");
  assert.deepEqual(SIGIL_FAMILIES, { circle: "orthoplex", square: "cube", triangle: "simplex" });
});
