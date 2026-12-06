// How holograms move beyond a plain grab, the pure part (no DOM, no three.js, so it runs under `node --test`):
// throwing (release velocity, flight, falling and bouncing off the screen's edges), the particle look (points sampled
// over a shape's surface, a fist's gravity well), two-handed editing (a 2x2x2 lattice whose corners reshape the whole
// hologram, a colour wheel) and puppetry (a hand's path recorded as keyframes and looped).
// Ideas from rnnh-code/object-pick-with-hands, VOLL3Y/Hand-controlled-hologram, collidingScopes/iron-interface,
// collidingScopes/3D-editor (MIT) and 404soulnotfound/gesture-3d-studio; the code here is Nova's own.

const TAU = Math.PI * 2;

// ---------- throwing ----------
const SAMPLE_WINDOW_S = 0.12;   // release velocity: the average over the last moment of the grab
const MIN_SPAN_S = 0.03;       // ...unless the window holds less time than this
const STALE_S = 0.5;            // ...stretched back to the sample before it on a slow PC, but never past a pause
export const THROW_MIN_SPEED = 3;  // world units/s: a slower release just lets go and the hologram floats there
const GRAVITY = -9;
const BOUNCE = 0.55;            // share of speed kept on a bounce
const AIR_DRAG = 0.35;          // per second
const FLOOR_FRICTION = 3;       // per second, while sliding on the bottom edge
const REST_SPEED = 0.25;
export const EXIT_SPEED = 16;   // world units/s: a hologram reaching a screen edge faster than this flies off it for good

/** Remembers where a grabbed hologram was a moment ago, so letting go can fling it. */
export function createThrowTracker() {
  let samples = [];
  return {
    add(t, position) {
      const recent = samples.filter((sample) => t - sample.t <= SAMPLE_WINDOW_S);
      const before = samples.filter((sample) => t - sample.t > SAMPLE_WINDOW_S && t - sample.t <= STALE_S).at(-1);
      samples = [...(before ? [before] : []), ...recent, { t, x: position.x, y: position.y, z: position.z }];
    },
    velocity() {
      if (samples.length < 2) return { x: 0, y: 0, z: 0 };
      // The older sample only when the window spans next to no time (one slow frame): otherwise it can be the hand
      // still at rest before a flick, and the throw would read slow.
      const last = samples.at(-1), recent = samples.find((sample) => last.t - sample.t <= SAMPLE_WINDOW_S);
      const first = last.t - recent.t >= MIN_SPAN_S ? recent : samples[0], span = Math.max(1e-3, last.t - first.t);
      return { x: (last.x - first.x) / span, y: (last.y - first.y) / span, z: (last.z - first.z) / span };
    },
    clear() { samples = []; },
  };
}

export const speedOf = (v) => Math.hypot(v.x, v.y, v.z);

/**
 * One step of a thrown hologram's flight: gravity, air drag, bouncing off the box it lives in
 * (`bounds` = {left, right, bottom, top, back, front} in world units). Returns a new body; `resting` once it has
 * settled on the bottom edge; `escaped` when it hit an edge faster than `exitSpeed` and flew off the screen.
 */
export function stepBody(body, dt, bounds, exitSpeed = Infinity) {
  let { x, y, z, vx, vy, vz } = body;
  vy += GRAVITY * dt;
  const drag = Math.exp(-AIR_DRAG * dt);
  vx *= drag; vy *= drag; vz *= drag;
  x += vx * dt; y += vy * dt; z += vz * dt;
  // a hard fling leaves through the edge it hits instead of bouncing back (the caller deletes it)
  const leaving = (x < bounds.left && vx < -exitSpeed) || (x > bounds.right && vx > exitSpeed)
    || (y < bounds.bottom && vy < -exitSpeed) || (y > bounds.top && vy > exitSpeed);
  if (leaving) return { x, y, z, vx, vy, vz, resting: false, escaped: true };
  const bounce = (value, velocity, low, high) => {
    if (value < low) return [low, Math.abs(velocity) * BOUNCE];
    if (value > high) return [high, -Math.abs(velocity) * BOUNCE];
    return [value, velocity];
  };
  [x, vx] = bounce(x, vx, bounds.left, bounds.right);
  [y, vy] = bounce(y, vy, bounds.bottom, bounds.top);
  [z, vz] = bounce(z, vz, bounds.back, bounds.front);
  const onFloor = y <= bounds.bottom + 1e-3 && Math.abs(vy) < 1;
  if (onFloor) {
    vy = 0;
    const slide = Math.exp(-FLOOR_FRICTION * dt);
    vx *= slide; vz *= slide;
  }
  return { x, y, z, vx, vy, vz, resting: onFloor && Math.hypot(vx, vz) < REST_SPEED };
}

// ---------- the particle look ----------

/** A triangle mesh's surface area, from its position array and optional index. */
export function surfaceArea(positions, index) {
  const corner = (triangle, k) => (index ? index[triangle * 3 + k] : triangle * 3 + k) * 3;
  const triangles = Math.floor((index ? index.length : positions.length / 3) / 3);
  let total = 0;
  for (let t = 0; t < triangles; t++) {
    const a = corner(t, 0), b = corner(t, 1), c = corner(t, 2);
    const ux = positions[b] - positions[a], uy = positions[b + 1] - positions[a + 1], uz = positions[b + 2] - positions[a + 2];
    const vx = positions[c] - positions[a], vy = positions[c + 1] - positions[a + 1], vz = positions[c + 2] - positions[a + 2];
    total += Math.hypot(uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx) / 2;
  }
  return total;
}

/**
 * `count` points spread evenly over a triangle mesh's surface (area-weighted), from its position array (x, y, z per
 * vertex) and optional index. `random` returns 0..1. Returns a Float32Array of x, y, z.
 */
export function sampleSurface(positions, index, count, random = Math.random) {
  const corner = (triangle, k) => (index ? index[triangle * 3 + k] : triangle * 3 + k) * 3;
  const triangles = Math.floor((index ? index.length : positions.length / 3) / 3);
  const cumulative = new Float64Array(triangles);
  let total = 0;
  for (let t = 0; t < triangles; t++) {
    const a = corner(t, 0), b = corner(t, 1), c = corner(t, 2);
    const ux = positions[b] - positions[a], uy = positions[b + 1] - positions[a + 1], uz = positions[b + 2] - positions[a + 2];
    const vx = positions[c] - positions[a], vy = positions[c + 1] - positions[a + 1], vz = positions[c + 2] - positions[a + 2];
    total += Math.hypot(uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx) / 2;
    cumulative[t] = total;
  }
  const out = new Float32Array(count * 3);
  if (!triangles || total <= 0) return out;
  for (let p = 0; p < count; p++) {
    const pick = random() * total;
    let low = 0, high = triangles - 1;
    while (low < high) { const mid = (low + high) >> 1; if (cumulative[mid] < pick) low = mid + 1; else high = mid; }
    let s = random(), r = random();
    if (s + r > 1) { s = 1 - s; r = 1 - r; }
    const a = corner(low, 0), b = corner(low, 1), c = corner(low, 2);
    for (let axis = 0; axis < 3; axis++) {
      out[p * 3 + axis] = positions[a + axis] + s * (positions[b + axis] - positions[a + axis]) + r * (positions[c + axis] - positions[a + axis]);
    }
  }
  return out;
}

/**
 * Where a particle sits: on its home spot at `well` 0, swirling into a small knot at the centre at `well` 1
 * (a fist's gravity well), shimmering a little either way. `seed` is the particle's own 0..1.
 */
export function wellPosition(home, well, t, seed) {
  const pull = well * well * (3 - 2 * well);  // ease in and out
  const swirl = pull * (2.5 + seed * 3) + t * pull * 2;
  const cos = Math.cos(swirl), sin = Math.sin(swirl);
  const knot = 0.08 + seed * 0.12;
  const keep = 1 - pull * (1 - knot);
  const jitter = 0.012 * Math.sin(t * 3 + seed * TAU);
  return {
    x: (home.x * cos - home.z * sin) * keep + jitter,
    y: home.y * keep + jitter,
    z: (home.x * sin + home.z * cos) * keep,
  };
}

// ---------- two-handed editing ----------

/** The 8 corners of a box, in lattice order (index = x + 2y + 4z, 0 = min and 1 = max on that axis). */
export function boxCorners(min, max) {
  return Array.from({ length: 8 }, (_, i) => ({ x: i & 1 ? max.x : min.x, y: i & 2 ? max.y : min.y, z: i & 4 ? max.z : min.z }));
}

/** Where a point at lattice coordinates (u, v, w ∈ 0..1) lands when the 8 corners have moved. */
export function trilinear(corners, u, v, w) {
  const lerp = (a, b, k) => ({ x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, z: a.z + (b.z - a.z) * k });
  const c00 = lerp(corners[0], corners[1], u), c10 = lerp(corners[2], corners[3], u);
  const c01 = lerp(corners[4], corners[5], u), c11 = lerp(corners[6], corners[7], u);
  return lerp(lerp(c00, c10, v), lerp(c01, c11, v), w);
}

/** A point's lattice coordinates inside the box it started in. */
export function latticeCoordinates(point, min, max) {
  const share = (value, low, high) => (high - low > 1e-9 ? (value - low) / (high - low) : 0.5);
  return { u: share(point.x, min.x, max.x), v: share(point.y, min.y, max.y), w: share(point.z, min.z, max.z) };
}

/** The colour wheel: hue round the circle, saturation out from the middle. Null outside it. */
export function wheelColor(point, center, radius) {
  const dx = point.x - center.x, dy = point.y - center.y, reach = Math.hypot(dx, dy) / radius;
  if (reach > 1) return null;
  return { hue: ((Math.atan2(dy, dx) / TAU) + 1) % 1, saturation: reach };
}

/** HSL (all 0..1) to "r, g, b" with 0..255 channels. */
export function hslToRgb(hue, saturation, lightness) {
  const k = (n) => (n + hue * 12) % 12, a = saturation * Math.min(lightness, 1 - lightness);
  const channel = (n) => Math.round(255 * (lightness - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1))));
  return [channel(0), channel(8), channel(4)];
}

// ---------- puppetry ----------
const MIN_KEYFRAME_GAP_S = 1 / 30;
const MIN_PATH_S = 0.4;

/** Records a hologram's pose ({x, y, z, rx, ry, rz, s}) over time; `finish()` returns a loopable path or null. */
export function createRecorder() {
  let keys = [];
  return {
    add(t, pose) { if (!keys.length || t - keys.at(-1).t >= MIN_KEYFRAME_GAP_S) keys = [...keys, { t, pose: { ...pose } }]; },
    get length() { return keys.length; },
    finish() {
      if (keys.length < 2 || keys.at(-1).t - keys[0].t < MIN_PATH_S) return null;
      const start = keys[0].t;
      return { duration: keys.at(-1).t - start, keys: keys.map((key) => ({ t: key.t - start, pose: key.pose })) };
    },
  };
}

/** The pose `t` seconds into a looping path, interpolated between keyframes. */
export function poseAt(path, t) {
  const local = ((t % path.duration) + path.duration) % path.duration;
  let low = 0, high = path.keys.length - 1;
  while (high - low > 1) { const mid = (low + high) >> 1; if (path.keys[mid].t <= local) low = mid; else high = mid; }
  const a = path.keys[low], b = path.keys[high], k = b.t > a.t ? Math.min(1, (local - a.t) / (b.t - a.t)) : 0;
  return Object.fromEntries(Object.keys(a.pose).map((name) => [name, a.pose[name] + (b.pose[name] - a.pose[name]) * k]));
}
