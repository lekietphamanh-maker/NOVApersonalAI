// How holograms move beyond a grab: a fast release flings them and they fall and bounce inside the screen; the
// particle look spreads points over the surface and a fist's well pulls them in; the lattice reshapes the hologram
// from its corners; the colour wheel picks a colour; a recorded path loops.
import assert from "node:assert/strict";
import test from "node:test";
import {
  EXIT_SPEED, THROW_MIN_SPEED, boxCorners, createRecorder, createThrowTracker, hslToRgb, latticeCoordinates, poseAt, sampleSurface,
  speedOf, stepBody, trilinear, wellPosition, wheelColor,
} from "../creative/holomotion.js";

const BOX = { left: -4, right: 4, bottom: -2, top: 2, back: -3, front: 2 };

test("the release velocity is how fast the hologram moved just before it was let go", () => {
  const tracker = createThrowTracker();
  tracker.add(0, { x: 0, y: 0, z: 0 });
  tracker.add(0.5, { x: 0, y: 0, z: 0 });      // held still a while
  tracker.add(0.55, { x: 0.25, y: 0, z: 0 });
  tracker.add(0.6, { x: 0.5, y: 0.1, z: 0 });  // then flicked right
  const velocity = tracker.velocity();
  assert.ok(Math.abs(velocity.x - 5) < 1e-9 && velocity.y > 0);
  assert.ok(speedOf(velocity) > THROW_MIN_SPEED);
  tracker.clear();
  assert.equal(speedOf(tracker.velocity()), 0);
});

test("a flick from rest reads at full speed, and a slow PC's frames still read as a throw", () => {
  const flick = createThrowTracker();
  flick.add(0, { x: 0, y: 0, z: 0 });            // at rest, just outside the window
  flick.add(0.15, { x: 0.4, y: 0, z: 0 });
  flick.add(0.2, { x: 0.8, y: 0, z: 0 });
  assert.ok(Math.abs(flick.velocity().x - 8) < 1e-9, "the rest before the flick does not slow it");
  const slow = createThrowTracker();             // 3 fps, and two frames landing 2 ms apart
  slow.add(0, { x: 0, y: 0, z: 0 });
  slow.add(0.3, { x: 1.5, y: 0, z: 0 });
  slow.add(0.302, { x: 1.5, y: 0, z: 0 });
  assert.ok(Math.abs(slow.velocity().x - 1.5 / 0.302) < 1e-9, "a window of next to no time reaches back a frame");
});

test("a thrown hologram falls, bounces off the walls and comes to rest on the bottom edge", () => {
  let body = { x: 0, y: 1, z: 0, vx: 12, vy: 3, vz: 0 };
  let hitWall = false, resting = false;
  for (let step = 0; step < 600 && !resting; step++) {
    body = stepBody(body, 1 / 60, BOX);
    if (body.x >= BOX.right) hitWall = true;
    resting = body.resting;
    assert.ok(body.x >= BOX.left && body.x <= BOX.right && body.y >= BOX.bottom && body.y <= BOX.top);
  }
  assert.ok(hitWall, "bounced off the right edge");
  assert.ok(resting, "settled");
  assert.ok(Math.abs(body.y - BOX.bottom) < 1e-6);
});

test("a hard fling flies off the edge it hits; a gentle one bounces back", () => {
  const fling = (vx) => {
    let body = { x: 3.9, y: 0, z: 0, vx, vy: 0, vz: 0 };
    for (let step = 0; step < 30 && !body.escaped; step++) body = stepBody(body, 1 / 60, BOX, EXIT_SPEED);
    return body;
  };
  const hard = fling(EXIT_SPEED * 2);
  assert.equal(hard.escaped, true);
  assert.ok(hard.x > BOX.right, "it left through the right edge");
  const gentle = fling(EXIT_SPEED / 2);
  assert.ok(!gentle.escaped);
  assert.ok(gentle.vx < 0 && gentle.x <= BOX.right, "it bounced back in");
  assert.ok(!stepBody({ x: 3.99, y: 0, z: 0, vx: 99, vy: 0, vz: 0 }, 1 / 60, BOX).escaped, "without an exit speed nothing escapes");
});

test("surface points land on the surface, spread by area", () => {
  // two triangles making a 2x1 rectangle in z = 0, plus a tiny one far away that should get almost nothing
  const positions = new Float32Array([0, 0, 0, 2, 0, 0, 2, 1, 0, 0, 0, 0, 2, 1, 0, 0, 1, 0, 9, 9, 9, 9.01, 9, 9, 9, 9.01, 9]);
  let seed = 1;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const points = sampleSurface(positions, null, 500, random);
  let far = 0;
  for (let i = 0; i < 500; i++) {
    const [x, y, z] = [points[i * 3], points[i * 3 + 1], points[i * 3 + 2]];
    if (x > 8) { far++; continue; }
    assert.ok(x >= -1e-6 && x <= 2 + 1e-6 && y >= -1e-6 && y <= 1 + 1e-6 && Math.abs(z) < 1e-6);
  }
  assert.ok(far <= 2);
  const indexed = sampleSurface(new Float32Array([0, 0, 0, 1, 0, 0, 0, 1, 0]), new Uint16Array([0, 1, 2]), 10, random);
  assert.equal(indexed.length, 30);
});

test("a fist's well pulls the particles into a knot; open, they are home", () => {
  const home = { x: 1, y: 0.5, z: 0 };
  const free = wellPosition(home, 0, 0, 0.3);
  assert.ok(Math.abs(free.x - 1) < 0.02 && Math.abs(free.y - 0.5) < 0.02);
  const pulled = wellPosition(home, 1, 2, 0.3);
  assert.ok(Math.hypot(pulled.x, pulled.y, pulled.z) < 0.3 * Math.hypot(1, 0.5));
});

test("the lattice reshapes from its corners: unmoved it is the identity, a dragged corner pulls its side", () => {
  const min = { x: -1, y: -1, z: -1 }, max = { x: 1, y: 1, z: 1 };
  const corners = boxCorners(min, max);
  const point = { x: 0.5, y: -0.25, z: 0.75 };
  const { u, v, w } = latticeCoordinates(point, min, max);
  const same = trilinear(corners, u, v, w);
  for (const axis of ["x", "y", "z"]) assert.ok(Math.abs(same[axis] - point[axis]) < 1e-9);
  const pulled = corners.map((corner, i) => (i === 7 ? { x: 3, y: 3, z: 3 } : corner));  // the max corner
  assert.deepEqual(trilinear(pulled, 1, 1, 1), { x: 3, y: 3, z: 3 });
  assert.deepEqual(trilinear(pulled, 0, 0, 0), { x: -1, y: -1, z: -1 });  // the far corner stays
  assert.ok(trilinear(pulled, u, v, w).x > point.x);
});

test("the colour wheel: hue round, saturation out, nothing outside", () => {
  const center = { x: 100, y: 100 };
  assert.equal(wheelColor({ x: 300, y: 100 }, center, 50), null);
  const right = wheelColor({ x: 150, y: 100 }, center, 50);
  assert.ok(Math.abs(right.hue) < 1e-9 && Math.abs(right.saturation - 1) < 1e-9);
  assert.ok(Math.abs(wheelColor({ x: 100, y: 150 }, center, 50).hue - 0.25) < 1e-9);
  assert.deepEqual(hslToRgb(0, 1, 0.5), [255, 0, 0]);
  assert.deepEqual(hslToRgb(1 / 3, 1, 0.5), [0, 255, 0]);
});

test("a recorded path loops, in between keyframes too", () => {
  const recorder = createRecorder();
  recorder.add(10, { x: 0, s: 1 });
  recorder.add(10.01, { x: 5, s: 1 });  // too soon after the last: dropped
  recorder.add(10.5, { x: 1, s: 2 });
  recorder.add(11, { x: 0, s: 1 });
  assert.equal(recorder.length, 3);
  const path = recorder.finish();
  assert.equal(path.duration, 1);
  assert.deepEqual(poseAt(path, 0.25), { x: 0.5, s: 1.5 });
  assert.deepEqual(poseAt(path, 1.25), { x: 0.5, s: 1.5 });  // looped
  const short = createRecorder();
  short.add(0, { x: 0 }); short.add(0.1, { x: 1 });
  assert.equal(short.finish(), null);  // a twitch is not a path
});
