// Where the Roommaster avatars put their points and lines: pure numbers (no three.js, no DOM) so `node --test` checks
// them, and both the 3D avatars and the flat fallback draw the same shapes. Every shape is a flat [x, y, z, ...] array in
// a unit space (about -1..1; y up), seeded so an avatar looks the same each time. Segment arrays hold pairs of points,
// ready for a LineSegments mesh.

const TAU = Math.PI * 2;
export const seeded = (seed) => { let s = seed; return () => (s = (s * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff; };

/** `count` points spread evenly over a sphere of `radius` (the golden-angle spiral). */
export function fibonacciSphere(count, radius = 1) {
  const out = new Float32Array(count * 3), golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < count; i++) {
    const y = 1 - (2 * (i + 0.5)) / count, r = Math.sqrt(1 - y * y), a = i * golden;
    out.set([Math.cos(a) * r * radius, y * radius, Math.sin(a) * r * radius], i * 3);
  }
  return out;
}

/** A ribbon: a tilted loop around the centre as a polyline of `steps` points, wobbling in and out. */
export function ribbonLoop(steps, radiusX, radiusY, tilt, wobble = 0.08, phase = 0) {
  const out = new Float32Array(steps * 3), c = Math.cos(tilt), s = Math.sin(tilt);
  for (let i = 0; i < steps; i++) {
    const a = (i / (steps - 1)) * TAU, w = 1 + wobble * Math.sin(a * 3 + phase);
    const x = Math.cos(a) * radiusX * w, y = Math.sin(a) * radiusY * w, z = Math.sin(a * 2 + phase) * wobble;
    out.set([x, y * c - z * s, y * s + z * c], i * 3);
  }
  return out;
}

/** Geo's graticule: lines of latitude and longitude as segment pairs, for a LineSegments mesh. */
export function graticule(radius = 1, every = 30, steps = 48) {
  const segments = [];
  const at = (lat, lon) => {
    const phi = (lat * Math.PI) / 180, theta = (lon * Math.PI) / 180;
    return [Math.cos(phi) * Math.cos(theta) * radius, Math.sin(phi) * radius, Math.cos(phi) * Math.sin(theta) * radius];
  };
  for (let lat = -90 + every; lat < 90; lat += every) {
    for (let i = 0; i < steps; i++) segments.push(...at(lat, (i / steps) * 360), ...at(lat, ((i + 1) / steps) * 360));
  }
  for (let lon = 0; lon < 360; lon += every) {
    for (let i = 0; i < steps; i++) segments.push(...at(-90 + (i / steps) * 180, lon), ...at(-90 + ((i + 1) / steps) * 180, lon));
  }
  return new Float32Array(segments);
}

/** Iris's fibres: radial strands from the pupil's edge to the iris's, each a segment pair, bowed toward the viewer. */
export function irisFibres(count, inner, outer, seed = 5) {
  const random = seeded(seed), out = new Float32Array(count * 6);
  for (let i = 0; i < count; i++) {
    const a = (i / count) * TAU + (random() - 0.5) * 0.05, reach = outer * (0.85 + random() * 0.15);
    out.set([Math.cos(a) * inner, Math.sin(a) * inner, 0.12, Math.cos(a) * reach, Math.sin(a) * reach, 0], i * 6);
  }
  return out;
}

/** How many of `total` particles to draw at frame-clock quality `quality` (0.35..1), never fewer than `floor`. */
export const particleBudget = (total, quality = 1, floor = 0.35) =>
  Math.max(1, Math.round(total * Math.min(1, Math.max(floor, Number(quality) || 1))));

// ---------- the Norse symbols ----------
/** Segment pairs along a polyline of [x, y, z] points (closed: back to the first). */
export function polylineSegments(points, closed = false) {
  const count = closed ? points.length : points.length - 1, out = new Float32Array(count * 6);
  for (let i = 0; i < count; i++) out.set([...points[i], ...points[(i + 1) % points.length]], i * 6);
  return out;
}
const join = (...arrays) => {
  const out = new Float32Array(arrays.reduce((sum, array) => sum + array.length, 0));
  arrays.reduce((at, array) => { out.set(array, at); return at + array.length; }, 0);
  return out;
};
const mirrorX = (segments) => segments.map((value, i) => (i % 3 === 0 ? -value : value));

/** Dia's triquetra: the trefoil knot (three interlaced loops, over and under in depth) and the circle woven through. */
export function triquetra(steps = 240) {
  const knot = Array.from({ length: steps }, (_, i) => {
    const t = (i / steps) * TAU;
    return [(Math.sin(t) + 2 * Math.sin(2 * t)) * 0.29, (Math.cos(t) - 2 * Math.cos(2 * t)) * 0.29, -Math.sin(3 * t) * 0.22];
  });
  const ring = Array.from({ length: 120 }, (_, i) => {
    const t = (i / 120) * TAU;
    return [Math.cos(t) * 0.5, Math.sin(t) * 0.5 + 0.04, Math.sin(3 * t + Math.PI / 2) * 0.16];
  });
  return { knot, ring };
}

/** A raven seen from above, beak to +x, wings spread along y (span about 1): the outline as [x, y] points. */
export function ravenOutline() {
  const half = [[0.42, 0], [0.36, 0.04], [0.28, 0.06], [0.14, 0.07], [0.06, 0.2], [-0.02, 0.36], [-0.06, 0.5], [-0.1, 0.45],
    [-0.13, 0.5], [-0.16, 0.42], [-0.19, 0.46], [-0.21, 0.35], [-0.17, 0.2], [-0.12, 0.08], [-0.27, 0.06], [-0.41, 0.1], [-0.45, 0.03]];
  return [...half, ...half.slice(1, -1).reverse().map(([x, y]) => [x, -y]), [-0.45, -0.03]];
}

/** Where a raven's outline is this instant: wings beat up and down (z) with `flap` -1..1, more toward the tips. */
export function flappingRaven(outline, flap) {
  return outline.map(([x, y]) => [x, y, Math.max(0, Math.abs(y) - 0.08) * flap * 0.9]);
}

// Iris's crest (after the "ravens, wisdom watchers" mark): two raven wings curving up round a staff, the eye on top.
export const IRIS_EYE = { y: 0.5, iris: 0.22, pupil: 0.14 };  // the live camera fills the pupil: keep .iris-pupil in step
export function irisCrest() {
  const wing = (from, to, rx, ry, cx, cy, steps = 40) => Array.from({ length: steps + 1 }, (_, i) => {
    const a = ((from + (to - from) * (i / steps)) * Math.PI) / 180;
    return [cx + Math.cos(a) * rx, cy + Math.sin(a) * ry, 0];
  });
  const outer = wing(-86, 58, 0.84, 0.98, 0, -0.08), inner = wing(52, -78, 0.52, 0.8, 0.12, -0.12);
  const feathers = Array.from({ length: 9 }, (_, k) => {
    const a = ((-70 + k * 14) * Math.PI) / 180, b = a - 0.28;
    return [[Math.cos(a) * 0.84, Math.sin(a) * 0.98 - 0.08, 0.02], [0.12 + Math.cos(b) * 0.55, Math.sin(b) * 0.84 - 0.12, 0.02]];
  });
  const right = join(polylineSegments([...outer, ...inner]), ...feathers.map((pair) => polylineSegments(pair)));
  const staff = join(polylineSegments([[0, -0.96, 0], [0, IRIS_EYE.y - 0.24, 0]]),
    polylineSegments([[-0.09, 0.02, 0], [0.09, 0.2, 0]]), polylineSegments([[0.09, 0.02, 0], [-0.09, 0.2, 0]]),  // the bind rune
    polylineSegments([[-0.07, -0.32, 0], [0, -0.24, 0], [0.07, -0.32, 0]]));
  const lid = Array.from({ length: 64 }, (_, i) => {
    const top = i < 32, u = ((top ? i : i - 32) / 31) * 2 - 1, x = top ? u : -u;
    return [x * 0.42, IRIS_EYE.y + (top ? 1 : -1) * 0.24 * (1 - x * x), 0.04];
  });
  return { wings: join(right, mirrorX(right)), staff, lid: polylineSegments(lid, true) };
}

/** Faba's Mjolnir: a hammer head (a box with a knot on its face), a bound handle and the pommel, as segments. */
export function mjolnir() {
  const box = (x0, x1, y0, y1, z0, z1) => {
    const corners = [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]];
    const edges = [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]];
    return join(...edges.map(([a, b]) => polylineSegments([corners[a], corners[b]])));
  };
  const knot = Array.from({ length: 4 }, (_, k) => {  // a four-lobed knot pressed into the front of the head
    const a = (k / 4) * TAU;
    return polylineSegments(Array.from({ length: 17 }, (_, i) => {
      const t = a + ((i / 16) - 0.5) * 1.9;
      return [Math.cos(t) * 0.13 + Math.cos(a) * 0.08, 0.5 + Math.sin(t) * 0.1 + Math.sin(a) * 0.06, 0.231];
    }));
  });
  const bands = [0.12, -0.08, -0.28, -0.48].map((y) => polylineSegments([[-0.075, y, 0.075], [0.075, y - 0.06, 0.075]]));
  return join(box(-0.56, 0.56, 0.28, 0.72, -0.23, 0.23), box(-0.62, -0.56, 0.32, 0.68, -0.19, 0.19),
    box(0.56, 0.62, 0.32, 0.68, -0.19, 0.19), box(-0.07, 0.07, -0.7, 0.28, -0.07, 0.07), ...knot, ...bands,
    box(-0.11, 0.11, -0.84, -0.7, -0.11, 0.11),
    polylineSegments(Array.from({ length: 25 }, (_, i) => [Math.sin((i / 24) * TAU) * 0.08, -0.92 - (1 - Math.cos((i / 24) * TAU)) * 0.07, 0]), true));
}

/** A jagged bolt from `from` to `to` (3D points), `steps` kinks, each knocked sideways by up to `jitter`. */
export function lightningBolt(from, to, random, steps = 7, jitter = 0.09) {
  return polylineSegments(Array.from({ length: steps + 1 }, (_, i) => {
    const k = i / steps, off = i === 0 || i === steps ? 0 : jitter;
    return from.map((value, axis) => value + (to[axis] - value) * k + (random() - 0.5) * 2 * off);
  }));
}

// Max's Fenrir: a low-poly wolf's head facing you, the snout toward the camera. Left half; the right is its mirror.
const WOLF_LEFT = {
  earTip: [-0.56, 0.98, -0.05], earOuter: [-0.76, 0.34, -0.12], earInner: [-0.26, 0.56, 0.05], brow: [-0.3, 0.26, 0.2],
  eye: [-0.25, 0.1, 0.27], cheek: [-0.72, -0.04, -0.06], jowl: [-0.52, -0.42, 0.04], muzzle: [-0.17, -0.36, 0.42], jaw: [-0.3, -0.72, 0.1],
};
const WOLF_MIDDLE = { crown: [0, 0.5, 0.16], snout: [0, -0.04, 0.42], nose: [0, -0.56, 0.58], chin: [0, -0.88, 0.2] };
const WOLF_EDGES = [["earTip", "earOuter"], ["earTip", "earInner"], ["earInner", "earOuter"], ["earInner", "crown"], ["earOuter", "cheek"],
  ["earInner", "brow"], ["crown", "brow"], ["brow", "eye"], ["brow", "cheek"], ["eye", "cheek"], ["eye", "snout"], ["eye", "muzzle"],
  ["cheek", "jowl"], ["jowl", "muzzle"], ["muzzle", "nose"], ["snout", "nose"], ["jowl", "jaw"], ["jaw", "chin"], ["muzzle", "jaw"],
  ["brow", "snout"], ["crown", "snout"]];
export function wolfHead() {
  const at = (name, side) => WOLF_MIDDLE[name] ?? (side < 0 ? WOLF_LEFT[name] : [-WOLF_LEFT[name][0], ...WOLF_LEFT[name].slice(1)]);
  const seen = new Set(), pairs = [];
  for (const side of [-1, 1]) for (const [a, b] of WOLF_EDGES) {
    const key = [a, b].map((name) => (WOLF_MIDDLE[name] ? name : `${name}${side}`)).sort().join("|");
    if (!seen.has(key)) { seen.add(key); pairs.push(polylineSegments([at(a, side), at(b, side)])); }
  }
  return { edges: join(...pairs), eyes: [at("eye", -1), at("eye", 1)].map(([x, y, z]) => [x, y - 0.02, z + 0.02]) };
}

/** Sentry's valknut: three triangles, each through the other two (they pass over and under in depth). */
export function valknut() {
  return join(...[90, 210, 330].map((degrees, k) => {
    const a = (degrees * Math.PI) / 180, cx = Math.cos(a) * 0.26, cy = Math.sin(a) * 0.26;
    const corners = [90, 210, 330].map((corner) => {
      const b = (corner * Math.PI) / 180;
      return [cx + Math.cos(b) * 0.62, cy + Math.sin(b) * 0.62];
    });
    return polylineSegments(Array.from({ length: 48 }, (_, i) => {
      const side = Math.floor(i / 16), u = (i % 16) / 16, [x0, y0] = corners[side], [x1, y1] = corners[(side + 1) % 3];
      return [x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, Math.sin((i / 48) * TAU * 3 + k * 2.1) * 0.08];
    }), true);
  }));
}

/** Yggdrasil behind Geo's globe: a trunk forking into a crown above and roots below, as segments. */
export function yggdrasil(seed = 13) {
  const random = seeded(seed), out = [];
  const grow = (from, angle, length, depth, spread) => {
    const to = [from[0] + Math.cos(angle) * length, from[1] + Math.sin(angle) * length, (random() - 0.5) * 0.3];
    out.push(polylineSegments([from, to]));
    if (depth === 0) return;
    const forks = depth > 2 ? 3 : 2;
    for (let i = 0; i < forks; i++) {
      const turn = (i / (forks - 1) - 0.5) * spread + (random() - 0.5) * 0.25;
      grow(to, angle + turn, length * (0.68 + random() * 0.12), depth - 1, spread);
    }
  };
  grow([0, -0.25, 0], Math.PI / 2, 0.5, 4, 1.7);    // the crown
  grow([0, -0.25, 0], -Math.PI / 2, 0.32, 3, 2.2);  // the roots
  return join(...out);
}
