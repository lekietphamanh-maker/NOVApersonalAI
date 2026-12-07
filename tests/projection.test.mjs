import { test } from "node:test";
import assert from "node:assert/strict";
import { eyeFromFace, screenAxes, screenFrustum, slotsBehindScreens } from "../creative/projection.js";

const close = (actual, expected, message, tolerance = 1e-6) =>
  assert.ok(Math.abs(actual - expected) < tolerance, `${message}: ${actual} vs ${expected}`);

// A 0.6 x 0.34 m screen in z = 0, centred on the origin.
const flat = { pa: [-0.3, -0.17, 0], pb: [0.3, -0.17, 0], pc: [-0.3, 0.17, 0] };
// The same width turned 30 degrees inward, hinged on the flat screen's right edge.
const angle = Math.PI / 6;
const wing = { pa: [0.3, -0.17, 0], pb: [0.3 + 0.6 * Math.cos(angle), -0.17, 0.6 * Math.sin(angle)], pc: [0.3, 0.17, 0] };

test("an eye straight in front of a flat screen gets a symmetric frustum facing it", () => {
  const frustum = screenFrustum(flat, [0, 0, 0.6], 0.1);
  close(frustum.left, -frustum.right, "left/right mirror");
  close(frustum.bottom, -frustum.top, "top/bottom mirror");
  close(frustum.right, 0.3 * 0.1 / 0.6, "half width scaled to the near plane");
  assert.deepEqual(frustum.axes.normal.map((v) => Math.round(v * 1e6) / 1e6), [0, 0, 1]);
});

test("moving the eye to the right leans the frustum left, like looking through a window", () => {
  const frustum = screenFrustum(flat, [0.2, 0, 0.6], 0.1);
  assert.ok(Math.abs(frustum.left) > Math.abs(frustum.right), "more of the room to the left comes into view");
  close(frustum.left, (-0.3 - 0.2) * 0.1 / 0.6, "left edge");
  close(frustum.right, (0.3 - 0.2) * 0.1 / 0.6, "right edge");
});

test("an inward-turned side screen faces back toward the middle", () => {
  const { normal, right } = screenAxes(wing);
  assert.ok(normal[0] < 0 && normal[2] > 0, "the normal points toward the viewer and to the left");
  close(normal[0], -Math.sin(angle), "normal x");
  close(right[2], Math.sin(angle), "its far edge comes forward");
});

test("two screens share an edge: a point on the seam projects to the same place in both", () => {
  const eye = [0.05, 0.02, 0.55];
  const seam = [0.3, 0.05, 0];  // on both screens' shared edge
  for (const screen of [flat, wing]) {
    const frustum = screenFrustum(screen, eye, 0.1);
    const toPoint = seam.map((v, i) => v - eye[i]);
    const depth = -toPoint.reduce((sum, v, i) => sum + v * frustum.axes.normal[i], 0);
    const x = toPoint.reduce((sum, v, i) => sum + v * frustum.axes.right[i], 0) * 0.1 / depth;
    const isLeftScreen = screen === flat;
    close(x, isLeftScreen ? frustum.right : frustum.left, "the seam is the frustum's shared edge", 1e-9);
  }
});

test("an eye behind or on the screen has no frustum", () => {
  assert.equal(screenFrustum(flat, [0, 0, 0], 0.1), null);
  assert.equal(screenFrustum(flat, [0, 0, -0.5], 0.1), null);
});

test("the face's size sets the distance and its place sets the side", () => {
  const camera = [0, 0.18, 0];
  const centred = eyeFromFace({ noseX: 0.5, noseY: 0.5, width: 0.15 }, camera, 16 / 9, 66);
  close(centred[0], 0, "straight ahead");
  close(centred[1], 0.18, "at the camera's height");
  const nearer = eyeFromFace({ noseX: 0.5, noseY: 0.5, width: 0.3 }, camera, 16 / 9, 66);
  close(nearer[2] * 2, centred[2], "a face twice as wide is half as far", 1e-9);
  const toTheirRight = eyeFromFace({ noseX: 0.3, noseY: 0.5, width: 0.15 }, camera, 16 / 9, 66);
  assert.ok(toTheirRight[0] > 0, "the owner's right is the image's left");
  const lower = eyeFromFace({ noseX: 0.5, noseY: 0.7, width: 0.15 }, camera, 16 / 9, 66);
  assert.ok(lower[1] < camera[1], "lower in the image is lower in the room");
  assert.equal(eyeFromFace(null, camera, 16 / 9), null);
  assert.equal(eyeFromFace({ noseX: 0.5, noseY: 0.5, width: 0 }, camera, 16 / 9), null);
  assert.ok(eyeFromFace({ noseX: 0.5, noseY: 0.5, width: 0.9 }, camera, 16 / 9)[2] >= 0.25, "never closer than 25 cm");
});

test("slots spread across every screen, behind the glass, facing out of it", () => {
  const slots = slotsBehindScreens([wing, flat], 4, 0.3);
  assert.equal(slots.length, 4);
  assert.ok(slots[0].position[0] < 0 && slots[0].position[2] < 0, "the first sits behind the main screen");
  const last = slots.at(-1);
  close(last.normal[0], -Math.sin(angle), "the last faces out of the side screen");
  const back = screenAxes(wing).normal.map((v) => -v);
  const onWing = [0.3 + 0.75 * 0.6 * Math.cos(angle), 0, 0.75 * 0.6 * Math.sin(angle)];
  last.position.forEach((v, i) => close(v, onWing[i] + back[i] * 0.3, `behind the wing, axis ${i}`, 1e-9));
  assert.deepEqual(slotsBehindScreens([flat], 0, 0.3), []);
});
