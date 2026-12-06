import { test } from "node:test";
import assert from "node:assert/strict";
import { bounds, createSteadyCount, diagnose, makeTemplate, matchTemplate, raisedFingers, recognize, resample } from "../creative/airpen.js";

// A hand-drawn stroke: a wobble on every point, so nothing matches a template exactly.
let seed = 7;
const wobble = (amount) => { seed = (seed * 16807) % 2147483647; return ((seed / 2147483647) - 0.5) * 2 * amount; };
const shaky = (points, amount = 6) => points.map(({ x, y }) => ({ x: x + wobble(amount), y: y + wobble(amount) }));
const along = (corners, each = 20) => corners.slice(1).flatMap((to, i) => Array.from({ length: each }, (_, k) => ({
  x: corners[i].x + (to.x - corners[i].x) * (k / each), y: corners[i].y + (to.y - corners[i].y) * (k / each) }))).concat(corners.at(-1));
const circle = (cx, cy, r, start = 0, way = 1, sx = 1) => Array.from({ length: 60 }, (_, i) => {
  const a = start + way * (i / 59) * Math.PI * 2;
  return { x: cx + sx * r * Math.cos(a), y: cy + r * Math.sin(a) };
});

test("a circle, a square and a triangle are their sigils however they are drawn", () => {
  assert.equal(recognize(shaky(circle(300, 200, 90)))?.name, "circle");
  assert.equal(recognize(shaky(circle(300, 200, 60, 2, -1)))?.name, "circle", "the other way round, from another point");
  assert.equal(recognize(shaky(circle(300, 200, 90, 0, 1, 1.25)))?.name, "circle", "a slightly wide circle is still one");
  const square = [{ x: 100, y: 100 }, { x: 300, y: 100 }, { x: 300, y: 300 }, { x: 100, y: 300 }, { x: 100, y: 100 }];
  assert.equal(recognize(shaky(along(square)))?.name, "square");
  assert.equal(recognize(shaky(along([...square].reverse())))?.name, "square", "anticlockwise");
  assert.equal(recognize(shaky(along([square[2], square[3], square[0], square[1], square[2]])))?.name, "square", "from another corner");
  const rounded = [{ x: 100, y: 130 }, { x: 110, y: 100 }, { x: 290, y: 100 }, { x: 300, y: 130 }, { x: 300, y: 280 },
    { x: 290, y: 300 }, { x: 110, y: 300 }, { x: 100, y: 280 }, { x: 100, y: 130 }];
  assert.equal(recognize(shaky(along(rounded, 10), 3))?.name, "square", "a hand-drawn square has round corners");
  const wide = [{ x: 100, y: 100 }, { x: 400, y: 100 }, { x: 400, y: 250 }, { x: 100, y: 250 }, { x: 100, y: 100 }];
  assert.equal(recognize(along(wide))?.name, "square", "a rectangle is a box too");
  const triangle = [{ x: 200, y: 80 }, { x: 320, y: 290 }, { x: 80, y: 290 }, { x: 200, y: 80 }];
  assert.equal(recognize(shaky(along(triangle)))?.name, "triangle");
  assert.equal(recognize(shaky(along([triangle[1], triangle[2], triangle[0], triangle[1]])))?.name, "triangle");
});

test("a near miss gives a hint while a true sigil glows, and plain writing gives neither", () => {
  const good = diagnose(along([{ x: 100, y: 100 }, { x: 300, y: 100 }, { x: 300, y: 300 }, { x: 100, y: 300 }, { x: 100, y: 100 }]));
  assert.equal(good.ok, true);
  assert.equal(good.hint, null, "a clean sigil needs no hint");
  // a square almost all the way round, stopping short of the start: a closed-shape attempt, not quite closed
  const open = diagnose(along([{ x: 100, y: 100 }, { x: 300, y: 100 }, { x: 300, y: 300 }, { x: 100, y: 300 }, { x: 100, y: 180 }]));
  assert.equal(open.ok, false);
  assert.match(open.hint, /close the loop/i, "an unclosed attempt is told to close it");
  assert.equal(diagnose(along([{ x: 0, y: 0 }, { x: 300, y: 10 }])).hint, null, "a plain line is just writing, no hint");
});

test("a recorded mark casts however it is later drawn, and a different mark does not match it", () => {
  const triangle = [{ x: 200, y: 80 }, { x: 320, y: 290 }, { x: 80, y: 290 }, { x: 200, y: 80 }];
  const templates = [{ name: "tri", action: { shape: "cone" }, points: makeTemplate(along(triangle)) }];
  const again = matchTemplate(shaky(along([triangle[1], triangle[2], triangle[0], triangle[1]])), templates);
  assert.equal(again?.name, "tri");
  assert.equal(again?.action.shape, "cone");
  const circleStroke = circle(300, 200, 90);
  assert.equal(matchTemplate(circleStroke, templates), null, "a circle is not the recorded triangle");
  assert.equal(matchTemplate(circleStroke, []), null, "no templates, no match");
});

test("writing is not a sigil: open strokes, lines, tiny marks and scribbles stay ink", () => {
  assert.equal(recognize(along([{ x: 0, y: 0 }, { x: 300, y: 10 }])), null, "a line");
  assert.equal(recognize(shaky(circle(300, 200, 90).slice(0, 35))), null, "an open arc");
  assert.equal(recognize(shaky(circle(300, 200, 10), 1)), null, "too small");
  const zigzag = along([{ x: 0, y: 0 }, { x: 60, y: 120 }, { x: 120, y: 0 }, { x: 180, y: 120 }, { x: 240, y: 0 }, { x: 10, y: 20 }]);
  assert.equal(recognize(zigzag), null, "a scribble that happens to close");
  const upsideDown = [{ x: 200, y: 290 }, { x: 320, y: 80 }, { x: 80, y: 80 }, { x: 200, y: 290 }];
  assert.notEqual(recognize(along(upsideDown))?.name, "triangle", "the triangle's point is at the top");
});

test("strokes are resampled evenly and boxed", () => {
  const points = resample([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 100, y: 0 }], 11);
  assert.equal(points.length, 11);
  points.forEach((point, i) => assert.ok(Math.abs(point.x - i * 10) < 1e-6));
  assert.deepEqual(bounds([{ x: 10, y: 20 }, { x: 30, y: 60 }]), { x: 10, y: 20, width: 20, height: 40, cx: 20, cy: 40 });
});

// A right hand, palm to the camera, fingers up (y grows downwards). `up` lists the raised fingers, 0 = thumb.
function hand(up) {
  const points = Array.from({ length: 21 }, () => ({ x: 0, y: 0, z: 0 }));
  points[0] = { x: 0, y: 0, z: 0 };
  [[5, -30], [9, -10], [13, 10], [17, 30]].forEach(([knuckle, x], finger) => {
    const raised = up.includes(finger + 1);
    points[knuckle] = { x, y: -80, z: 0 };
    points[knuckle + 1] = { x, y: -110, z: 0 };                                    // middle joint
    points[knuckle + 2] = raised ? { x, y: -130, z: 0 } : { x, y: -95, z: 0 };
    points[knuckle + 3] = raised ? { x, y: -150, z: 0 } : { x: x, y: -75, z: 0 };  // tip curled back down
  });
  points[1] = { x: -25, y: -20, z: 0 };
  points[2] = { x: -40, y: -40, z: 0 };
  points[3] = up.includes(0) ? { x: -60, y: -55, z: 0 } : { x: -20, y: -60, z: 0 };
  points[4] = up.includes(0) ? { x: -85, y: -70, z: 0 } : { x: 5, y: -70, z: 0 };
  return points;
}

test("raised fingers are counted, thumb included", () => {
  assert.equal(raisedFingers(hand([])), 0);
  assert.equal(raisedFingers(hand([1])), 1);
  assert.equal(raisedFingers(hand([1, 2])), 2);
  assert.equal(raisedFingers(hand([1, 2, 3])), 3);
  assert.equal(raisedFingers(hand([1, 2, 3, 4])), 4);
  assert.equal(raisedFingers(hand([0, 1, 2, 3, 4])), 5);
});

test("a count changes only once it holds, so passing through 2 on the way to 4 does nothing", () => {
  const steady = createSteadyCount({ frames: 3 });
  assert.deepEqual([2, 2, 4, 4, 4].map((count) => steady.update(count)), [null, null, null, null, 4]);
  assert.deepEqual([4, 4, 4].map((count) => steady.update(count)), [null, null, null], "the same count again fires nothing");
  steady.reset();
  assert.deepEqual([4, 4, 4].map((count) => steady.update(count)), [null, null, 4]);
});
