// Iris's dimensions: a sigil casts a flat 2D form, and holding up 1–5 fingers morphs it up and down the dimensions —
// 1D a line, 2D flat, 3D solid, 4D and 5D the rotating shadow a higher shape throws into our space. Three regular
// polytope families exist in every dimension, so one wireframe grows cleanly all the way up:
//   cube      the hypercube  (segment, square, cube, tesseract, penteract)      ← the square sigil
//   simplex   the simplex    (segment, triangle, tetrahedron, 5-cell, 5-simplex) ← the triangle sigil
//   orthoplex the cross-polytope (segment, diamond, octahedron, 16-cell, …)      ← the circle sigil (its roundest kin)
// Pure maths only: vertices in n-D, which edges join them, and the perspective projection down to 3-D that `creative.js`
// turns into glowing lines. Runs under `node --test`.

export const MIN_DIMENSION = 1;
export const MAX_DIMENSION = 5;
export const SIGIL_FAMILIES = { circle: "orthoplex", square: "cube", triangle: "simplex" };
export const FAMILIES = ["cube", "simplex", "orthoplex"];
const VIEWER_DISTANCE = 2.6;  // how far the eye sits past the shape on each extra axis, for the perspective shrink

export function dimensionName(dimension) { return `${clampDimension(dimension)}D`; }
export function clampDimension(dimension) { return Math.max(MIN_DIMENSION, Math.min(MAX_DIMENSION, Math.round(dimension))); }

function hypercube(dimension) {
  const vertices = [];
  for (let mask = 0; mask < (1 << dimension); mask++) {
    vertices.push(Array.from({ length: dimension }, (_, axis) => (mask & (1 << axis) ? 1 : -1)));
  }
  const edges = [];
  for (let a = 0; a < vertices.length; a++) {
    for (let b = a + 1; b < vertices.length; b++) {
      if ((a ^ b) && ((a ^ b) & ((a ^ b) - 1)) === 0) edges.push([a, b]);  // differ in exactly one axis (one bit)
    }
  }
  return { vertices, edges };
}

function simplex(dimension) {
  // A regular simplex: `dimension + 1` points all the same distance apart. Build it from the standard basis corners in
  // one more coordinate, then drop that coordinate's mean so it sits centred in `dimension` dims.
  const count = dimension + 1, raw = [];
  for (let i = 0; i < count; i++) raw.push(Array.from({ length: count }, (_, axis) => (axis === i ? 1 : 0)));
  const mean = Array.from({ length: count }, (_, axis) => raw.reduce((sum, point) => sum + point[axis], 0) / count);
  const centred = raw.map((point) => point.map((value, axis) => value - mean[axis]));
  const scale = Math.SQRT2 / Math.hypot(...centred[0]);  // longest axis back to about ±1
  const vertices = centred.map((point) => point.slice(0, dimension).map((value) => value * scale));
  const edges = [];
  for (let a = 0; a < count; a++) for (let b = a + 1; b < count; b++) edges.push([a, b]);  // every pair
  return { vertices, edges };
}

function orthoplex(dimension) {
  const vertices = [];
  for (let axis = 0; axis < dimension; axis++) {
    for (const sign of [1, -1]) vertices.push(Array.from({ length: dimension }, (_, i) => (i === axis ? sign : 0)));
  }
  const edges = [];
  for (let a = 0; a < vertices.length; a++) {
    for (let b = a + 1; b < vertices.length; b++) {
      if ((a >> 1) !== (b >> 1)) edges.push([a, b]);  // joined unless they are the two ends of the same axis
    }
  }
  if (dimension === 1) edges.push([0, 1]);  // the one axis: a plain segment
  return { vertices, edges };
}

const BUILDERS = { cube: hypercube, simplex, orthoplex };

/** A family's vertices (each an array of `dimension` numbers, about ±1) and the edges joining them. */
export function polytope(family, dimension) {
  return (BUILDERS[family] ?? hypercube)(clampDimension(dimension));
}

const rotate = (point, i, j, angle) => {
  if (point[i] === undefined || point[j] === undefined) return;
  const cos = Math.cos(angle), sin = Math.sin(angle), a = point[i], b = point[j];
  point[i] = a * cos - b * sin;
  point[j] = a * sin + b * cos;
};

/** n-D vertices as {x, y, z} in our space: tumble the extra axes by `time`, then project each one away in turn with a
 * perspective shrink (points farther out on a hidden axis come in smaller), leaving three coordinates to draw. */
export function project(vertices, { time = 0, distance = VIEWER_DISTANCE } = {}) {
  return vertices.map((vertex) => {
    const point = vertex.slice();
    rotate(point, 0, 3, time * 0.52);  // the 4th axis turns against x
    rotate(point, 1, 4, time * 0.37);  // the 5th against y
    rotate(point, 2, 3, time * 0.23);
    for (let axis = point.length - 1; axis >= 3; axis--) {
      const shrink = distance / Math.max(0.35, distance - point[axis]);
      for (let k = 0; k < axis; k++) point[k] *= shrink;
    }
    return { x: point[0] ?? 0, y: point[1] ?? 0, z: point[2] ?? 0 };
  });
}
