// Head-tracked window view (creative/window3d.js): the frustum leans through the screen as the eye moves.
import test from "node:test";
import assert from "node:assert/strict";
import { EYE_DISTANCE, SCREEN_Z, createDistanceBaseline, eyeFromHead, screenHalfSize, windowFrustum } from "../creative/window3d.js";

const half = screenHalfSize(50, 16 / 9);
const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} vs ${b}`);

test("sitting as usual gives the plain centred frame at the holograms' depth", () => {
  const eye = eyeFromHead({ x: 0, y: 0 }, 0.2, 0.2, half);
  assert.deepEqual([eye.x + 0, eye.y + 0, eye.z], [0, 0, SCREEN_Z + EYE_DISTANCE]);
  const frustum = windowFrustum(eye, half, 0.1);
  close(frustum.left, -frustum.right);
  close(frustum.top, -frustum.bottom);
  close(frustum.top / 0.1, Math.tan((50 * Math.PI) / 360));  // same field of view as the camera it replaces
});

test("moving right leans the frustum left, so the screen edges stay put", () => {
  const eye = eyeFromHead({ x: 0.2, y: 0 }, 0.2, 0.2, half);
  assert.ok(eye.x > 0);
  const frustum = windowFrustum(eye, half, 0.1);
  assert.ok(Math.abs(frustum.left) > Math.abs(frustum.right));
  // the screen's right edge, seen from the eye, lands exactly on the frustum's right side
  close((half.halfWidth - eye.x) / (eye.z - SCREEN_Z) * 0.1, frustum.right);
});

test("leaning in brings the eye closer, within limits", () => {
  assert.ok(eyeFromHead({ x: 0, y: 0 }, 0.3, 0.2, half).z < SCREEN_Z + EYE_DISTANCE);
  assert.equal(eyeFromHead({ x: 0, y: 0 }, 5, 0.2, half).z, SCREEN_Z + EYE_DISTANCE * 0.5);
  assert.equal(eyeFromHead({ x: 0, y: 0 }, 0.01, 0.2, half).z, SCREEN_Z + EYE_DISTANCE * 2);
  assert.equal(eyeFromHead({ x: 0, y: 0 }, 0, 0, half).z, SCREEN_Z + EYE_DISTANCE);  // no face yet
});

test("the distance baseline averages the first face sizes only", () => {
  const baseline = createDistanceBaseline();
  assert.equal(baseline.value, 0);
  for (let i = 0; i < 20; i++) baseline.add(0.2);
  baseline.add(0.9);
  baseline.add(0);
  close(baseline.value, 0.2);
});
