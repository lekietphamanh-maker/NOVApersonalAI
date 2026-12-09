// Run: node --test tests/creative_gestures.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import {
  GESTURE_TUNING, angleDelta, createCooldown, createDwell, createHandFilter, createObjectTracker, createPinch, createPoseConfirm,
  grabChange, iou, isCurled, isPinching, lockToAxis, pickNearest, ringPositions, rollAngle, twoHandChange, videoToScreen,
} from "../creative/gestures.js";

/** A flat hand: wrist at (0.5, 0.8), middle knuckle 0.2 above it, thumb and index tips `gap` apart. */
function hand(gap) {
  const points = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.6, z: 0 }));
  points[0] = { x: 0.5, y: 0.8, z: 0 };
  points[9] = { x: 0.5, y: 0.6, z: 0 };
  points[4] = { x: 0.5 - gap / 2, y: 0.5, z: 0 };
  points[8] = { x: 0.5 + gap / 2, y: 0.5, z: 0 };
  return points;
}

/** hand() with all four fingers folded back toward the wrist, thumb and index still `gap` apart. */
function fist(gap) {
  const points = hand(gap);
  for (const [tip, joint] of [[8, 6], [12, 10], [16, 14], [20, 18]]) {
    points[joint] = { x: points[tip].x, y: 0.55, z: 0 };
    points[tip] = { x: points[tip].x, y: 0.7, z: 0 };
  }
  return points;
}

test("pinch has wide hysteresis so it doesn't flicker at the edge", () => {
  assert.equal(isPinching(hand(0.08), false), true);   // 0.40 of palm: closed
  assert.equal(isPinching(hand(0.1), false), false);   // 0.50: not yet closed
  assert.equal(isPinching(hand(0.12), true), true);    // 0.60: stays closed
  assert.equal(isPinching(hand(0.16), true), false);   // 0.80: opens
});

test("a closed fist is never a pinch, even with thumb and index touching", () => {
  assert.equal(isCurled(fist(0.02)), true);
  assert.equal(isCurled(hand(0.02)), false);
  assert.equal(isPinching(fist(0.02), false), false);
  assert.equal(isPinching(fist(0.02), true), false);
});

test("the shared pinch holds through a short open flicker and lets go after the release hold", () => {
  const pinch = createPinch();
  assert.deepEqual(pinch.update(hand(0.04), 0), { pinching: true, started: true, ended: false });
  assert.equal(pinch.update(hand(0.3), 0.05).pinching, true);   // open for one frame: still held
  assert.equal(pinch.update(hand(0.04), 0.1).started, false);   // closed again: the same pinch, no new grab
  pinch.update(hand(0.3), 0.2);
  assert.equal(pinch.update(hand(0.3), 0.2 + GESTURE_TUNING.releaseHoldS - 0.01).pinching, true);
  assert.deepEqual(pinch.update(hand(0.3), 0.2 + GESTURE_TUNING.releaseHoldS), { pinching: false, started: false, ended: true });
});

test("the shared pinch survives a short tracking loss but not a long one, and a fist lets go at once", () => {
  const pinch = createPinch();
  pinch.update(hand(0.04), 0);
  assert.equal(pinch.update(null, 0.1).pinching, true);
  assert.equal(pinch.update(hand(0.04), 0.2).started, false);   // back in time: still the same pinch
  pinch.update(null, 0.3);
  assert.equal(pinch.update(null, 0.3 + GESTURE_TUNING.lostHoldS).ended, true);
  pinch.update(hand(0.04), 1);
  assert.equal(pinch.update(fist(0.02), 1.01).ended, true);
});

test("a pose fires only after it holds for the confirm frames", () => {
  const confirm = createPoseConfirm(5);
  const results = ["fist", "fist", "fist", "fist", "fist", "fist"].map((pose) => confirm(pose));
  assert.deepEqual(results, [null, null, null, null, "fist", "fist"]);
  assert.equal(confirm(null), null);
  assert.equal(confirm("fist"), null);  // a break starts the count again
});

test("gesture creation is one per cooldown", () => {
  const cooldown = createCooldown(1000);
  assert.deepEqual([cooldown.take(0), cooldown.take(500), cooldown.take(999), cooldown.take(1000)], [true, false, false, true]);
});

test("grab modes turn, resize or spin from the hand's movement", () => {
  const start = { x: 100, y: 100 };
  assert.deepEqual(grabChange("move", start, { x: 150, y: 80 }), {});
  assert.deepEqual(grabChange("rotate", start, { x: 150, y: 80 }), { turnY: 0.5, turnX: -0.2 });
  assert.ok(grabChange("scale", start, { x: 100, y: 0 }).scale > 1);    // up grows
  assert.ok(grabChange("scale", start, { x: 100, y: 200 }).scale < 1);  // down shrinks
  assert.equal(grabChange("spin", start, { x: 10000, y: 100 }).spin, 12);  // clamped like a swipe
});

test("axis lock waits for a clear direction, then keeps to it", () => {
  const start = { x: 0, y: 0 };
  assert.deepEqual(lockToAxis(start, { x: 5, y: 5 }), { axis: null, point: { x: 0, y: 0 } });
  const locked = lockToAxis(start, { x: 30, y: 10 });
  assert.deepEqual(locked, { axis: "x", point: { x: 30, y: 0 } });
  assert.deepEqual(lockToAxis(start, { x: 5, y: 80 }, locked.axis), { axis: "x", point: { x: 5, y: 0 } });  // stays on x
});

test("mirrored cover mapping puts the camera's left on the screen's right", () => {
  const video = { width: 1280, height: 720 };
  const view = { width: 1280, height: 720 };
  assert.deepEqual(videoToScreen({ x: 0, y: 0 }, video, view), { x: 1280, y: 0 });
  assert.deepEqual(videoToScreen({ x: 0.25, y: 0.5 }, video, view), { x: 960, y: 360 });
  // Taller window: the video is scaled up and cropped left and right.
  const tall = videoToScreen({ x: 0.5, y: 0.5 }, video, { width: 600, height: 720 });
  assert.deepEqual(tall, { x: 300, y: 360 });
});

test("nearest pick respects the radius", () => {
  const objects = [{ id: "a", x: 100, y: 100 }, { id: "b", x: 300, y: 100 }];
  assert.equal(pickNearest({ x: 280, y: 110 }, objects, 120).id, "b");
  assert.equal(pickNearest({ x: 700, y: 700 }, objects, 120), null);
});

test("two hands: spreading scales, turning rotates", () => {
  const change = twoHandChange({ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 0, y: 0 }, { x: 0, y: 200 });
  assert.equal(change.scale, 2);
  assert.ok(Math.abs(change.turn - Math.PI / 2) < 1e-9);
});

test("angles wrap across ±π and roll follows the knuckle line", () => {
  assert.ok(Math.abs(angleDelta(Math.PI - 0.1, -Math.PI + 0.1) - 0.2) < 1e-9);
  const knuckles = Array.from({ length: 21 }, () => ({ x: 0, y: 0 }));
  knuckles[5] = { x: 0, y: 0 };
  knuckles[17] = { x: 10, y: 10 };
  assert.ok(Math.abs(rollAngle(knuckles) - Math.PI / 4) < 1e-9);
});


test("control ring starts at the top and goes clockwise", () => {
  const [top, right, bottom, left] = ringPositions({ x: 100, y: 100 }, 50, 4).map((p) => ({ x: Math.round(p.x), y: Math.round(p.y) }));
  assert.deepEqual([top, right, bottom, left], [{ x: 100, y: 50 }, { x: 150, y: 100 }, { x: 100, y: 150 }, { x: 50, y: 100 }]);
});

test("a control fires after the finger rests on it; volume repeats, play/pause doesn't", () => {
  const dwell = createDwell({ hold: 0.4, repeat: 0.25 });
  assert.equal(dwell.update("volume_up", 0, true).fire, null);
  assert.ok(Math.abs(dwell.update("volume_up", 0.2, true).progress - 0.5) < 1e-9);
  assert.equal(dwell.update("volume_up", 0.41, true).fire, "volume_up");
  assert.equal(dwell.update("volume_up", 0.5, true).fire, null);
  assert.equal(dwell.update("volume_up", 0.67, true).fire, "volume_up"); // held: repeats
  assert.equal(dwell.update(null, 0.7).fire, null);                      // finger left
  assert.equal(dwell.update("play_pause", 0.8).fire, null);
  assert.equal(dwell.update("play_pause", 1.25).fire, "play_pause");
  assert.equal(dwell.update("play_pause", 2.5).fire, null);              // no repeat
});

test("object tracker: steady name and box, ignores one-frame ghosts, survives a short miss", () => {
  const tracker = createObjectTracker({ keepFor: 0.5 });
  const cup = (x, label = "cup", score = 0.8) => ({ label, score, box: { x, y: 100, w: 100, h: 120 } });
  assert.deepEqual(tracker.update([cup(100)], 0), []);                                  // one frame: not shown yet
  const [seen] = tracker.update([cup(110), { label: "kite", score: 0.5, box: { x: 600, y: 0, w: 20, h: 20 } }], 0.1);
  assert.equal(seen.label, "cup");
  assert.equal(seen.box.x, 105);                                                        // smoothed halfway
  assert.equal(tracker.update([cup(112, "vase", 0.55)], 0.2)[0].label, "cup");           // one odd label doesn't flip it
  assert.equal(tracker.update([], 0.5).length, 1);                                      // hand covered it a moment
  assert.equal(tracker.update([], 0.9).length, 0);                                      // gone
  assert.equal(iou({ x: 0, y: 0, w: 10, h: 10 }, { x: 5, y: 0, w: 10, h: 10 }), 50 / 150);
});

test("the hand filter steadies a still hand and keeps up with a fast one", () => {
  const filter = createHandFilter();
  let shake = 0, raw = 0;
  for (let frame = 0; frame < 60; frame++) {  // a still hand, with the tracker's ±0.004 jitter, at 30 fps
    const jitter = frame % 2 ? 0.004 : -0.004;
    const [point] = filter([{ x: 0.5 + jitter, y: 0.5, z: 0 }], frame / 30);
    if (frame > 10) { shake += Math.abs(point.x - 0.5); raw += Math.abs(jitter); }
  }
  assert.ok(shake < raw * 0.4, `still hand: ${shake} vs raw ${raw}`);
  let point;
  for (let frame = 60; frame < 66; frame++) [point] = filter([{ x: 0.5 + (frame - 59) * 0.05, y: 0.5, z: 0 }], frame / 30);
  assert.ok(Math.abs(point.x - 0.8) < 0.03, `fast move lags only ${Math.abs(point.x - 0.8)}`);
  const [fresh] = filter([{ x: 0.1, y: 0.1, z: 0 }], 10);  // back after a gap: no slide from the old place
  assert.deepEqual(fresh, { x: 0.1, y: 0.1, z: 0 });
});
