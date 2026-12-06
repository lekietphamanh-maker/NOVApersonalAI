// Iris's holo AR, the pure part: where an anchored hologram sits (on your open palm, or above an object you show),
// when an open palm opens the palm menu, and the hand silhouette that hides holograms behind your hand. No DOM and no
// three.js, so it runs under `node --test`. Landmarks are MediaPipe's 21 hand points; `screen` ones are in pixels.
import { HAND, HAND_CONNECTIONS, distance, palmSize } from "./gestures.js";

const PALM_POINTS = [0, 5, 9, 13, 17];   // wrist and the four knuckles
const FINGERS = [[8, 6], [12, 10], [16, 14], [20, 18]];  // tip and middle joint of each finger
const REACHED = 1.2;                     // a finger is straight when its tip is this much farther from the wrist than its joint
const LIFT = 0.65;                       // an anchored hologram floats this many palm lengths above the palm, toward the fingers
const TOUCH = 0.3;                       // thumb tip within this many palm sizes of a fingertip: they touch
// The palm menu lives on the fingers of the hand that opened it: touch the thumb to a finger to pick its item. It has
// layers: the root, a "control" tab (anchor, spin, 3D) and an "add" tab (one shape per finger). An item with a `hold`
// does one thing on a quick tap and another when the thumb is held on it (ADD taps to add, holds to open the shape tab;
// UNDO taps to undo, holds to clear everything). (Taking a hologram apart stays on two quick pinches, E and "take it apart".)
export const PALM_MENUS = {
  root: [
    { id: "control", label: "CONTROL", finger: 8 }, { id: "add", label: "ADD", finger: 12, hold: "add-layer" },
    { id: "pen", label: "PEN", finger: 16 }, { id: "undo", label: "UNDO", finger: 20, hold: "clear" },
  ],
  control: [
    { id: "anchor", label: "ANCHOR", finger: 8 }, { id: "spin", label: "SPIN", finger: 12 },
    { id: "window", label: "3D", finger: 16 }, { id: "back", label: "BACK", finger: 20 },
  ],
  add: [
    { id: "sphere", label: "SPHERE", finger: 8 }, { id: "cube", label: "CUBE", finger: 12 },
    { id: "cone", label: "CONE", finger: 16 }, { id: "cylinder", label: "CYLINDER", finger: 20 },
  ],
};

/** Which menu item the thumb is touching on this hand: the nearest fingertip within TOUCH, else null. `items` is the
 * current layer (default root), so the same thumb touch means different things in each tab. */
export function touchedItem(landmarks, items = PALM_MENUS.root) {
  const thumb = landmarks[HAND.THUMB_TIP], size = Math.max(1e-6, palmSize(landmarks));
  let best = null, bestGap = TOUCH;
  for (const item of items) {
    const gap = distance(thumb, landmarks[item.finger]) / size;
    if (gap < bestGap) { best = item.id; bestGap = gap; }
  }
  return best;
}

/** Thumb tap/hold recognizer for the palm menu. Feed it the touched id each frame and how many frames a hold on it
 * needs (`Infinity` for an item with no hold). It returns {event, progress}: {type:"tap"} on a quick release, and
 * {type:"hold"} once the thumb has rested long enough — so a drawn-out hold never also fires a tap. `progress` (0..1)
 * fills the warning ring while a holdable item is held. */
export function createTouchPicker({ tapFrames = 2 } = {}) {
  let current = null, frames = 0, held = false;
  return {
    update(id, holdFrames = Infinity) {
      let event = null;
      if (id !== current) {
        if (current !== null && !held && frames >= tapFrames) event = { type: "tap", id: current };
        current = id; frames = id === null ? 0 : 1; held = false;  // this frame is the first of the new contact
      } else if (id !== null) {
        frames += 1;
        if (!held && frames >= holdFrames) { held = true; event = { type: "hold", id }; }
      }
      const progress = held ? 1 : current !== null && holdFrames !== Infinity ? Math.min(1, frames / holdFrames) : 0;
      return { event, progress, id: current };
    },
  };
}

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
