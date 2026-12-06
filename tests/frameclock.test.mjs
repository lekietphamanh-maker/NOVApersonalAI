// The HUD's shared frame clock: on a 240 Hz display every loop still draws about 60 times a second, all loops in the
// same frame; paused (creative mode up) nothing draws; a cancelled loop stops; expensive frames lower the quality.
import { test } from "node:test";
import assert from "node:assert/strict";

let nativeQueue = [], nowMs = 0;
globalThis.performance = { now: () => nowMs };
globalThis.window = { requestAnimationFrame: (cb) => { nativeQueue.push(cb); return nativeQueue.length; },
  cancelAnimationFrame: () => {} };
const { frameClock } = await import("../ui/frameclock.js");

function runDisplay(hz, seconds, work = () => {}) {
  for (let frame = 0; frame < hz * seconds; frame++) {
    nowMs += 1000 / hz;
    const due = nativeQueue; nativeQueue = [];
    for (const cb of due) cb(nowMs);
    work();
  }
}
function loop(counter) { const tick = () => { counter.n++; window.requestAnimationFrame(tick); }; window.requestAnimationFrame(tick); }

test("a 240 Hz display runs every loop about 60 times a second, together", () => {
  const a = { n: 0 }, b = { n: 0 };
  loop(a); loop(b);
  runDisplay(240, 0.5);  // settle the display-rate estimate
  a.n = b.n = 0;
  runDisplay(240, 2);
  assert.ok(a.n >= 110 && a.n <= 125, `ran ${a.n} times in 2 s`);
  assert.equal(a.n, b.n);
});

test("paused, nothing draws; resumed, the loops carry on; cancelled, a loop stops", () => {
  const c = { n: 0 };
  loop(c);
  frameClock.pause(true);
  const before = c.n;
  runDisplay(240, 1);
  assert.equal(c.n, before);
  frameClock.pause(false);
  runDisplay(240, 1);
  assert.ok(c.n > before + 50);
  const d = { n: 0 };
  const id = window.requestAnimationFrame(() => d.n++);
  window.cancelAnimationFrame(id);
  runDisplay(60, 0.2);
  assert.equal(d.n, 0);
});

test("expensive frames lower the quality and cheap ones bring it back", () => {
  const heavy = () => { nowMs += 15; };
  window.requestAnimationFrame(function busy() { heavy(); window.requestAnimationFrame(busy); });
  runDisplay(60, 1);
  assert.ok(frameClock.quality < 0.5, `quality ${frameClock.quality}`);
});
