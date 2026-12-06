// Iris's air pen and air sigils. Pinch and move to write on the screen over the camera; a circle, square or triangle
// drawn as one stroke can be cast into a hologram (sphere, cube, cone) with a fist. Also how many fingers a hand
// holds up, which morphs a held hologram. The pure part (recognizer, finger count) runs under `node --test`; the ink
// layer only touches a canvas when it is used.
// Ideas from gprem09/air-pen (write with a fingertip), Anusha3002/sigyl (draw a sigil, fist to lock it in; the shape
// matters, not where you start or which way you go) and Ramazanm1nd3R/hands-detect-figer-motion (finger count picks
// the shape). None of them has a license, so no code is taken from them; this is Nova's own.
import { HAND, distance, palmSize } from "./gestures.js";

const POINTS = 64;            // every stroke and template is resampled to this many points
const MIN_STROKE_PX = 90;     // shorter strokes are writing, not a sigil
const CLOSED_GAP = 0.3;       // a closed shape ends within this share of its size from where it began
const TILTS = [-20, -10, 0, 10, 20].map((degrees) => (degrees * Math.PI) / 180);  // a slightly tilted shape still counts
const START_STEP = 4;         // closed shapes: try a start at every 4th point
const ACCEPT = 0.8;           // match score (1 = perfect) a stroke needs to be a sigil
// How much of its box a closed shape fills picks which one it is: a triangle about half, a circle about 0.79 (pi/4),
// a square all of it. Hand-drawn corners are round, so this tells a rough square from a circle where the outline can't.
const FILL_BANDS = [["triangle", 0, 0.64], ["circle", 0.64, 0.88], ["square", 0.88, Infinity]];
export const SIGIL_SHAPES = { circle: "sphere", square: "cube", triangle: "cone" };

const pathLength = (points) => points.slice(1).reduce((sum, point, i) => sum + Math.hypot(point.x - points[i].x, point.y - points[i].y), 0);

/** `count` points evenly spaced along the path. */
export function resample(points, count = POINTS) {
  if (points.length < 2) return points.length ? Array.from({ length: count }, () => ({ ...points[0] })) : [];
  const step = pathLength(points) / (count - 1), out = [{ ...points[0] }];
  let carried = 0;
  for (let i = 1; i < points.length; i++) {
    let from = points[i - 1];
    const to = points[i];
    let gap = Math.hypot(to.x - from.x, to.y - from.y);
    while (carried + gap >= step && gap > 0) {
      const t = (step - carried) / gap;
      const point = { x: from.x + (to.x - from.x) * t, y: from.y + (to.y - from.y) * t };
      out.push(point);
      from = point;
      gap = Math.hypot(to.x - from.x, to.y - from.y);
      carried = 0;
    }
    carried += gap;
  }
  while (out.length < count) out.push({ ...points.at(-1) });
  return out.slice(0, count);
}

/** The stroke's box: {x, y, width, height, cx, cy}. */
export function bounds(points) {
  const xs = points.map((point) => point.x), ys = points.map((point) => point.y);
  const x = Math.min(...xs), y = Math.min(...ys), width = Math.max(...xs) - x, height = Math.max(...ys) - y;
  return { x, y, width, height, cx: x + width / 2, cy: y + height / 2 };
}

/** Centred in its box and stretched to a 1 x 1 box: only the shape is left, so an oval is a circle and a
 * rectangle a square. */
function normalize(points) {
  const box = bounds(points), width = Math.max(box.width, 1e-6), height = Math.max(box.height, 1e-6);
  return points.map((point) => ({ x: (point.x - box.cx) / width, y: (point.y - box.cy) / height }));
}

/** The closed stroke's area over its box's area (shoelace formula). */
export function fillRatio(points) {
  const box = bounds(points);
  const twiceArea = points.reduce((sum, point, i) => {
    const next = points[(i + 1) % points.length];
    return sum + point.x * next.y - next.x * point.y;
  }, 0);
  return Math.abs(twiceArea) / 2 / Math.max(1e-6, box.width * box.height);
}

const rotate = (points, angle) => points.map(({ x, y }) =>
  ({ x: x * Math.cos(angle) - y * Math.sin(angle), y: x * Math.sin(angle) + y * Math.cos(angle) }));
const meanGap = (a, b) => a.reduce((sum, point, i) => sum + Math.hypot(point.x - b[i].x, point.y - b[i].y), 0) / a.length;

function polygon(corners) {  // a closed outline through `corners`, back to the first
  return resample([...corners, corners[0]]);
}

// Upright, as you'd draw them on a screen (y grows downwards): the triangle's point is at the top.
const TEMPLATES = {
  circle: resample(Array.from({ length: 65 }, (_, i) => ({ x: Math.cos((i / 64) * Math.PI * 2), y: Math.sin((i / 64) * Math.PI * 2) }))),
  square: polygon([{ x: -1, y: -1 }, { x: 1, y: -1 }, { x: 1, y: 1 }, { x: -1, y: 1 }]),
  triangle: polygon([{ x: 0, y: -1 }, { x: 1, y: 0.73 }, { x: -1, y: 0.73 }]),
};
// Each closed template in both directions and from every START_STEP-th point, so neither matters when you draw it.
const VARIANTS = Object.fromEntries(Object.entries(TEMPLATES).map(([name, points]) => {
  const loop = normalize(points).slice(0, -1);  // the last point repeats the first
  const variants = [];
  for (const direction of [loop, [...loop].reverse()]) {
    for (let start = 0; start < direction.length; start += START_STEP) {
      const turned = [...direction.slice(start), ...direction.slice(0, start)];
      variants.push(normalize(resample([...turned, turned[0]])));
    }
  }
  return [name, variants];
}));

/** Which sigil one stroke is: {name, shape, score} with `shape` the hologram it casts, or null for plain writing. */
export function recognize(points) {
  if (points.length < 8 || pathLength(points) < MIN_STROKE_PX) return null;
  const box = bounds(points), size = Math.max(box.width, box.height);
  const gap = Math.hypot(points[0].x - points.at(-1).x, points[0].y - points.at(-1).y);
  if (gap > CLOSED_GAP * size || Math.min(box.width, box.height) < 0.25 * size) return null;  // open, or a line
  const stroke = normalize(resample([...points, points[0]]));
  const fill = fillRatio(stroke);
  const [name] = FILL_BANDS.find(([, low, high]) => fill >= low && fill < high);
  let score = -Infinity;
  for (const tilt of TILTS) {
    const tilted = normalize(rotate(stroke, tilt));
    for (const variant of VARIANTS[name]) score = Math.max(score, 1 - meanGap(tilted, variant) / 0.5);
  }
  return score >= ACCEPT ? { name, shape: SIGIL_SHAPES[name], score } : null;
}

// ---------- how many fingers a hand holds up ----------
const FINGER_JOINTS = [[5, 6, 8], [9, 10, 12], [13, 14, 16], [17, 18, 20]];  // knuckle, middle joint, tip
export const MORPHS = { 1: "cylinder", 2: "torus", 3: "cone", 4: "cube" };      // a line, a ring, a point, a box

/** Raised fingers, thumb included (0-5). A finger is up when its tip is clearly past its middle joint, seen from
 * both the wrist and the knuckle; the thumb when its tip is well away from the little finger's knuckle. */
export function raisedFingers(landmarks) {
  const wrist = landmarks[HAND.WRIST];
  let count = FINGER_JOINTS.filter(([knuckle, joint, tip]) =>
    distance(landmarks[tip], wrist) > 1.12 * distance(landmarks[joint], wrist)
    && distance(landmarks[tip], landmarks[knuckle]) > 1.25 * distance(landmarks[joint], landmarks[knuckle])).length;
  if (distance(landmarks[HAND.THUMB_TIP], landmarks[HAND.PINKY_MCP])
      > 1.4 * Math.max(1e-6, distance(landmarks[HAND.INDEX_MCP], landmarks[HAND.PINKY_MCP]))) count += 1;
  return count;
}

/** The count once it has held for `frames` frames running, so a hand passing through 2 on its way to 4 changes nothing.
 * update(count) returns the new steady count when it changes, else null. */
export function createSteadyCount({ frames = 8 } = {}) {
  let candidate = null, seen = 0, steady = null;
  return {
    update(count) {
      if (count !== candidate) { candidate = count; seen = 0; }
      seen += 1;
      if (seen < frames || count === steady) return null;
      steady = count;
      return count;
    },
    reset() { candidate = null; seen = 0; steady = null; },
  };
}

// ---------- the ink: glowing strokes on a canvas over the camera ----------
const MIN_STEP_PX = 2;  // a new point only once the pen has moved this far

/** Strokes on `canvas` (sized by the caller). begin/extend/end per pen (a hand or the mouse); end returns the stroke. */
export function createInk(canvas, colour) {
  const context = canvas.getContext("2d");
  const strokes = [], open = new Map();
  const style = () => Object.assign(context, { lineCap: "round", lineJoin: "round", lineWidth: 4, strokeStyle: `rgb(${colour})`,
    shadowColor: `rgba(${colour}, 0.9)`, shadowBlur: 14 });
  function segment(from, to) {
    style();
    context.beginPath();
    context.moveTo(from.x, from.y);
    context.lineTo(to.x, to.y);
    context.stroke();
  }
  function redraw() {
    context.clearRect(0, 0, canvas.width, canvas.height);
    for (const stroke of [...strokes, ...open.values()]) stroke.slice(1).forEach((point, i) => segment(stroke[i], point));
  }
  return {
    begin(pen, point) { open.set(pen, [{ x: point.x, y: point.y }]); },
    extend(pen, point) {
      const stroke = open.get(pen), last = stroke?.at(-1);
      if (!stroke || Math.hypot(point.x - last.x, point.y - last.y) < MIN_STEP_PX) return;
      stroke.push({ x: point.x, y: point.y });
      segment(last, point);
    },
    end(pen) {
      const stroke = open.get(pen);
      open.delete(pen);
      if (stroke && stroke.length > 1) { strokes.push(stroke); return stroke; }
      return null;
    },
    drawing: (pen) => open.has(pen),
    remove(stroke) { const at = strokes.indexOf(stroke); if (at >= 0) { strokes.splice(at, 1); redraw(); } },
    undo() { strokes.pop(); redraw(); },
    clear() { strokes.length = 0; open.clear(); redraw(); },
    redraw,
    canvas,
    get count() { return strokes.length; },
  };
}
