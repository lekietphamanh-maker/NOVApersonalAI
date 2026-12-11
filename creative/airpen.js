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
const CLOSED_GAP = 0.35;      // a closed shape ends within this share of its size from where it began
const HINT_GAP = 0.6;         // further out than this isn't a closed-shape attempt at all, just writing
const TILTS = [-20, -10, 0, 10, 20].map((degrees) => (degrees * Math.PI) / 180);  // a slightly tilted shape still counts
const START_STEP = 4;         // closed shapes: try a start at every 4th point
export const ACCEPT = 0.8;    // match score (1 = perfect) a stroke needs to be a sigil
const HINT = 0.62;            // a near miss down to here is "almost a <shape>", a hand drew it on purpose
// How much of its box a closed shape fills picks which one it is: a triangle about half, a circle about 0.79 (pi/4),
// a square all of it. Hand-drawn corners are round, so this tells a rough square from a circle where the outline can't.
// The box is the tightest one over a sweep of angles: a square drawn 10 degrees off fills only ~0.7 of an upright box.
const FILL_BANDS = [["triangle", 0, 0.64], ["circle", 0.64, 0.88], ["square", 0.88, Infinity]];
const FILL_ANGLES = Array.from({ length: 18 }, (_, i) => ((i * 5 - 45) * Math.PI) / 180);
export const SIGIL_NAMES = ["circle", "square", "triangle"];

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

/** A light three-point moving average that keeps the ends, so hand jitter along the stroke smooths out. */
export function smooth(points) {
  if (points.length < 3) return points.map((point) => ({ ...point }));
  return points.map((point, i) => {
    if (i === 0 || i === points.length - 1) return { ...point };
    const a = points[i - 1], b = points[i + 1];
    return { x: (a.x + 2 * point.x + b.x) / 4, y: (a.y + 2 * point.y + b.y) / 4 };
  });
}

/** Trim the jerk at the pinch and the tail at the release: the first and last points of a long stroke that double back
 * on the ones next to them (the fingers settling, then letting go) are dropped. Then smooth the rest. */
export function cleanStroke(points) {
  if (points.length < 12) return smooth(points);
  const doublesBack = (edge, next) => edge.x * next.x + edge.y * next.y < 0;  // the two segments point opposite ways
  let head = 0, tail = points.length - 1;
  for (let step = 0; step < 2 && tail - head > 8; step++) {
    const he = { x: points[head + 1].x - points[head].x, y: points[head + 1].y - points[head].y };
    const hn = { x: points[head + 2].x - points[head + 1].x, y: points[head + 2].y - points[head + 1].y };
    if (doublesBack(he, hn)) head += 1;
    const te = { x: points[tail - 1].x - points[tail].x, y: points[tail - 1].y - points[tail].y };
    const tn = { x: points[tail - 2].x - points[tail - 1].x, y: points[tail - 2].y - points[tail - 1].y };
    if (doublesBack(te, tn)) tail -= 1;
  }
  return smooth(points.slice(head, tail + 1));
}

/** Close a loop cleanly: if the stroke comes back near its start and then overshoots past it, cut the overshooting tail
 * at the point nearest the start, so a circle drawn a little too far still reads as closed. */
export function trimLoop(points) {
  if (points.length < 8) return points;
  const start = points[0], size = Math.max(1e-6, Math.max(...points.map((p) => Math.hypot(p.x - start.x, p.y - start.y))));
  let bestAt = points.length - 1, best = Infinity;
  for (let i = Math.floor(points.length * 0.6); i < points.length; i++) {
    const gap = Math.hypot(points[i].x - start.x, points[i].y - start.y);
    if (gap < best) { best = gap; bestAt = i; }
  }
  const endGap = Math.hypot(points.at(-1).x - start.x, points.at(-1).y - start.y);
  return best < endGap - 0.05 * size ? points.slice(0, bestAt + 1) : points;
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

/** The best match for one stroke against the built-in sigils, whether or not it is good enough to cast:
 * {name, score, ok, hint}. `ok` is true once `score` clears ACCEPT (draw it right and it glows); otherwise `hint`
 * says what to fix, or is null when the stroke is plainly just writing. `recognize` returns the sigil only when ok. */
export function diagnose(points) {
  if (points.length < 8 || pathLength(points) < MIN_STROKE_PX) return { name: null, score: 0, ok: false, hint: null };
  const cleaned = trimLoop(cleanStroke(points));
  const box = bounds(cleaned), size = Math.max(box.width, box.height);
  const gap = Math.hypot(cleaned[0].x - cleaned.at(-1).x, cleaned[0].y - cleaned.at(-1).y) / Math.max(1e-6, size);
  if (Math.min(box.width, box.height) < 0.25 * size) return { name: null, score: 0, ok: false, hint: null };  // a line
  if (gap > CLOSED_GAP) {  // not closed: an attempt only if it nearly comes back
    const hint = gap <= HINT_GAP ? "Close the loop back to where you started." : null;
    return { name: null, score: 0, ok: false, hint };
  }
  const stroke = normalize(resample([...cleaned, cleaned[0]]));
  const fill = Math.max(...FILL_ANGLES.map((angle) => fillRatio(rotate(stroke, angle))));
  const [name] = FILL_BANDS.find(([, low, high]) => fill >= low && fill < high);
  let score = -Infinity;
  for (const tilt of TILTS) {
    const tilted = normalize(rotate(stroke, tilt));
    for (const variant of VARIANTS[name]) score = Math.max(score, 1 - meanGap(tilted, variant) / 0.5);
  }
  if (score >= ACCEPT) return { name, score, ok: true, hint: null };
  const hint = score >= HINT ? `Almost a ${name} — steady the ${name === "circle" ? "curve" : "sides"}.` : null;
  return { name, score, ok: false, hint };
}

/** Which sigil one stroke is: {name, score}, or null for plain writing. */
export function recognize(points) {
  const found = diagnose(points);
  return found.ok ? { name: found.name, score: found.score } : null;
}

/** One stroke boiled down to a shape-only template (resampled, centred, unit box), for a custom sigil the owner records. */
export function makeTemplate(points) {
  if (points.length < 8) return null;
  return normalize(resample(points)).map(({ x, y }) => ({ x: Number(x.toFixed(4)), y: Number(y.toFixed(4)) }));
}

/** The best custom template a stroke matches: {index, name, action, score} at or above ACCEPT, else null. Each template
 * is {name, action, points} from `makeTemplate`; direction and start don't matter, so a drawn mark casts however held. */
export function matchTemplate(points, templates) {
  if (points.length < 8 || pathLength(points) < MIN_STROKE_PX || !templates?.length) return null;
  const base = normalize(resample(points));
  let best = null;
  templates.forEach((template, index) => {
    if (!template?.points?.length) return;
    for (const way of [base, [...base].reverse()]) {
      for (let start = 0; start < way.length; start += START_STEP) {  // a closed mark drawn from another point still matches
        const shifted = [...way.slice(start), ...way.slice(0, start)];
        for (const tilt of TILTS) {
          const score = 1 - meanGap(normalize(rotate(shifted, tilt)), template.points) / 0.5;
          if (score >= ACCEPT && (!best || score > best.score)) best = { index, name: template.name, action: template.action, score };
        }
      }
    }
  });
  return best;
}

// ---------- how many fingers a hand holds up ----------
const FINGER_JOINTS = [[5, 6, 8], [9, 10, 12], [13, 14, 16], [17, 18, 20]];  // knuckle, middle joint, tip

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
