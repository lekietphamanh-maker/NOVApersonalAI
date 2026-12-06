// Where the 3D Roommaster avatars put their points: pure numbers (no three.js, no DOM) so `node --test` checks them.
// Every shape is a flat [x, y, z, ...] array in a unit space (about -1..1), seeded so an avatar looks the same each time.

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

/** Dia's web: nodes scattered through a ball, each wired to its nearest neighbours (no wire twice). */
export function neuralWeb(nodeCount, links = 3, seed = 7) {
  const random = seeded(seed), nodes = new Float32Array(nodeCount * 3);
  for (let i = 0; i < nodeCount; i++) {
    const r = Math.cbrt(random()) * 0.95, a = random() * TAU, y = random() * 2 - 1, ring = Math.sqrt(1 - y * y);
    nodes.set([Math.cos(a) * ring * r, y * r, Math.sin(a) * ring * r], i * 3);
  }
  const seen = new Set(), edges = [];
  const gap = (i, j) => Math.hypot(nodes[i * 3] - nodes[j * 3], nodes[i * 3 + 1] - nodes[j * 3 + 1], nodes[i * 3 + 2] - nodes[j * 3 + 2]);
  for (let i = 0; i < nodeCount; i++) {
    const nearest = [...Array(nodeCount).keys()].filter((j) => j !== i).sort((a, b) => gap(i, a) - gap(i, b)).slice(0, links);
    for (const j of nearest) {
      const key = i < j ? `${i}-${j}` : `${j}-${i}`;
      if (!seen.has(key)) { seen.add(key); edges.push([Math.min(i, j), Math.max(i, j)]); }
    }
  }
  return { nodes, edges };
}

/** Memo's stardust figure: the 2D humanoid targets given depth (a rounded head and a curved chest). */
export function humanoid3d(targets) {
  const out = new Float32Array(targets.length * 3), kinds = new Uint8Array(targets.length);
  targets.forEach(([x, y, kind], i) => {
    const px = (x - 0.5) * 2, py = (0.5 - y) * 2;
    const depth = kind === 0
      ? Math.sqrt(Math.max(0, 1 - ((x - 0.5) / 0.13) ** 2 - ((y - 0.34) / 0.17) ** 2)) * 0.28
      : Math.sqrt(Math.max(0, 1 - ((x - 0.5) / 0.4) ** 2)) * 0.16;
    out.set([px, py, depth], i * 3);
    kinds[i] = kind;
  });
  return { positions: out, kinds };
}

/** Max's heart: points on the classic heart surface, scaled to about -1..1. Most sit on the skin so the outline reads;
 * `inside` of them fill the body. Rounded in depth: thickest in the middle. */
export function heartSurface(count, seed = 11, inside = 0.3) {
  const random = seeded(seed), out = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    const t = random() * TAU, depth = random() * 2 - 1;
    const x = 16 * Math.sin(t) ** 3, y = 13 * Math.cos(t) - 5 * Math.cos(2 * t) - 2 * Math.cos(3 * t) - Math.cos(4 * t);
    const fill = random() < inside ? Math.sqrt(random()) : 0.94 + random() * 0.06;
    const swell = Math.sqrt(1 - depth * depth);
    out.set([(x / 17) * fill * (0.75 + 0.25 * swell), ((y + 2.5) / 17) * fill * (0.75 + 0.25 * swell), depth * 0.38 * fill], i * 3);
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
