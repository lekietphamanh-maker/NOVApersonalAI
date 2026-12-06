// Iris's holo AR: an open palm (not a fist or a pinch) is found, a hologram stands above the palm toward the fingers,
// the palm menu opens only after the palm is held still and closes after it goes, and the hand silhouette covers it.
import assert from "node:assert/strict";
import test from "node:test";
import {
  PALM_MENU, createFingerPicker, createPalmHold, handSilhouette, isFist, isOpenPalm, objectAnchor, palmAnchor, palmCenter,
  touchedItem,
} from "../creative/holoar.js";

/** An upright hand (y grows downward): wrist at the bottom, knuckles above it, fingertips `reach` above the knuckles. */
function hand(reach, thumbGap = 0.15) {
  const points = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.5 }));
  points[0] = { x: 0.5, y: 0.9 };
  [[5, 0.42], [9, 0.5], [13, 0.58], [17, 0.66]].forEach(([knuckle, x]) => {
    points[knuckle] = { x, y: 0.6 };
    points[knuckle + 1] = { x, y: 0.6 - reach * 0.4 };  // the middle joint
    points[knuckle + 2] = { x, y: 0.6 - reach * 0.7 };
    points[knuckle + 3] = { x, y: 0.6 - reach };        // the tip
  });
  points[4] = { x: points[8].x - thumbGap, y: points[8].y + 0.05 };
  return points;
}
const toScreen = (points) => points.map((point) => ({ x: point.x * 1000, y: point.y * 1000 }));

test("an open hand is a palm; a fist and a pinch are not", () => {
  assert.equal(isOpenPalm(hand(0.25)), true);
  assert.equal(isOpenPalm(hand(-0.05)), false);       // fingers curled back into the palm
  assert.equal(isOpenPalm(hand(0.25, 0.01)), false);  // thumb on the index tip: a pinch
});

test("a fist is a fist; an open hand and a pinch are not", () => {
  assert.equal(isFist(hand(-0.05)), true);
  assert.equal(isFist(hand(0.25)), false);
  assert.equal(isFist(hand(0.25, 0.01)), false);
});

test("a palm-anchored hologram floats above the palm, toward the fingers, sized by the hand", () => {
  const screen = toScreen(hand(0.25));
  const center = palmCenter(screen), anchor = palmAnchor(screen);
  assert.ok(anchor.y < center.y, "above the palm");
  assert.ok(Math.abs(anchor.tilt) < 1e-9, "upright hand, upright hologram");
  assert.ok(Math.abs(anchor.size - 300) < 1e-6);
  const boxed = objectAnchor({ x: 100, y: 200, w: 80, h: 120 });
  assert.equal(boxed.x, 140);
  assert.ok(boxed.y < 200, "above the object");
});

test("the palm menu waits for a still palm and closes after it is gone", () => {
  const hold = createPalmHold({ hold: 0.7, grace: 0.5, still: 40 });
  const palm = { x: 500, y: 500 };
  assert.equal(hold.update(palm, 0).open, false);
  assert.equal(hold.update({ x: 600, y: 500 }, 0.5).open, false);  // moved: the clock restarts
  assert.equal(hold.update({ x: 605, y: 500 }, 1.0).open, false);
  assert.equal(hold.update({ x: 605, y: 502 }, 1.25).open, true);
  assert.equal(hold.update(null, 1.5).open, true);                  // a missed frame keeps it open
  assert.equal(hold.update(null, 1.9).open, false);
});

test("the palm menu sits on the four fingers: the thumb touching one picks it, once per touch", () => {
  assert.deepEqual(PALM_MENU.map((item) => item.id), ["anchor", "spin", "add", "window"]);
  assert.deepEqual(PALM_MENU.map((item) => item.finger), [8, 12, 16, 20]);
  const open = hand(0.25);
  assert.equal(touchedItem(open), null, "an open hand touches nothing");
  for (const item of PALM_MENU) {
    const touching = open.map((point) => ({ ...point }));
    touching[4] = { ...touching[item.finger], x: touching[item.finger].x + 0.005 };
    assert.equal(touchedItem(touching), item.id);
  }
  const picker = createFingerPicker({ frames: 2 });
  assert.equal(picker.update("spin"), null, "one frame could be noise");
  assert.equal(picker.update("spin"), "spin");
  assert.equal(picker.update("spin"), null, "holding the touch does not repeat it");
  assert.equal(picker.update(null), null);
  assert.equal(picker.update("spin"), null);
  assert.equal(picker.update("spin"), "spin", "a new touch picks again");
});

test("the silhouette has every bone, the palm and a width that grows with the hand", () => {
  const near = handSilhouette(toScreen(hand(0.25)));
  assert.equal(near.bones.length, 21);
  assert.equal(near.palm.length, 6);
  const far = handSilhouette(toScreen(hand(0.25)).map((point) => ({ x: point.x / 2, y: point.y / 2 })));
  assert.ok(near.width > far.width);
});
