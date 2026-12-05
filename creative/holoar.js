// Iris's holo AR, the pure part: where an anchored hologram sits (on your open palm, or above an object you show),
// when an open palm opens the palm menu, and the hand silhouette that hides holograms behind your hand. No DOM and no
// three.js, so it runs under `node --test`. Landmarks are MediaPipe's 21 hand points; `screen` ones are in pixels.
import { HAND, HAND_CONNECTIONS, distance, palmSize } from "./gestures.js";

const PALM_POINTS = [0, 5, 9, 13, 17];   // wrist and the four knuckles
const FINGERS = [[8, 6], [12, 10], [16, 14], [20, 18]];  // tip and middle joint of each finger
const REACHED = 1.2;                     // a finger is straight when its tip is this much farther from the wrist than its joint
const LIFT = 0.65;                       // an anchored hologram floats this many palm lengths above the palm, toward the fingers
export const PALM_MENU = [
  { id: "anchor", label: "ANCHOR" }, { id: "spin", label: "SPIN" }, { id: "explode", label: "APART" },
  { id: "add", label: "ADD" }, { id: "window", label: "3D" },
];

/** All four fingers straight and the thumb away from the index tip: an open hand, not a pinch or a fist. */
export function isOpenPalm(landmarks) {
  const wrist = landmarks[HAND.WRIST];
  const straight = FINGERS.every(([tip, joint]) =>
    distance(wrist, landmarks[tip]) > REACHED * Math.max(1e-6, distance(wrist, landmarks[joint])));
  return straight && distance(landmarks[HAND.THUMB_TIP], landmarks[HAND.INDEX_TIP]) / palmSize(landmarks) > 0.5;
}

/** All four fingertips curled in nearer the wrist than their middle joints: a fist (the particle look's gravity well). */
export function isFist(landmarks) {
  const wrist = landmarks[HAND.WRIST];
  return FINGERS.every(([tip, joint]) => distance(wrist, landmarks[tip]) < distance(wrist, landmarks[joint]));
}

export function palmCenter(screen) {
  const sum = PALM_POINTS.reduce((total, index) => ({ x: total.x + screen[index].x, y: total.y + screen[index].y }), { x: 0, y: 0 });
  return { x: sum.x / PALM_POINTS.length, y: sum.y / PALM_POINTS.length };
}

/** Where a hologram anchored to this hand sits: above the palm toward the fingers, sized by the palm. */
export function palmAnchor(screen) {
  const center = palmCenter(screen), wrist = screen[HAND.WRIST], knuckle = screen[HAND.MIDDLE_MCP];
  const length = Math.max(1, distance(wrist, knuckle));
  const up = { x: (knuckle.x - wrist.x) / length, y: (knuckle.y - wrist.y) / length };
  return { x: center.x + up.x * length * LIFT, y: center.y + up.y * length * LIFT, size: length,
           tilt: Math.atan2(up.x, -up.y) };  // 0 with the fingers pointing up; leans as the hand leans
}

/** Where a hologram anchored to an object sits: just above the middle of its box, sized by the box. */
export function objectAnchor(box) {
  return { x: box.x + box.w / 2, y: box.y - box.h * 0.12, size: Math.max(box.w, box.h) * 0.45, tilt: 0 };
}

/** The palm menu opens after an open palm is held still for `hold` s and closes `grace` s after it is gone. */
export function createPalmHold({ hold = 0.7, grace = 0.5, still = 40 } = {}) {
  let since = null, lastSeen = -Infinity, open = false, anchor = null;
  return {
    update(center, now) {  // center: the open palm's centre in pixels, or null
      if (center) {
        const moved = anchor ? distance(anchor, center) : Infinity;
        if (!open && moved > still) { anchor = center; since = now; }  // still settling: the clock restarts
        if (!open && since !== null && now - since >= hold) open = true;
        if (open) anchor = center;
        lastSeen = now;
      } else if (now - lastSeen > grace) {
        open = false; since = null; anchor = null;
      }
      return { open, center: open ? anchor : null, progress: open ? 1 : since === null || !center ? 0 : Math.min(1, (now - since) / hold) };
    },
  };
}

/** The bones (as segments) and the palm (as a polygon) to paint the hand's silhouette with. */
export function handSilhouette(screen) {
  return { bones: HAND_CONNECTIONS.map(([from, to]) => [screen[from], screen[to]]),
           palm: [0, 1, 5, 9, 13, 17].map((index) => screen[index]),
           width: Math.max(8, distance(screen[HAND.WRIST], screen[HAND.MIDDLE_MCP]) * 0.42) };
}
