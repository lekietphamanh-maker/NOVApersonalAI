// The room agents' avatars: Memo's stardust has somewhere to land (a head, neck and shoulders), Max's heart beats
// lub-dub, and every avatar draws a frame without throwing on a stubbed canvas, with level and gaze applied.
import { test } from "node:test";
import assert from "node:assert/strict";

let rafCb = null;
globalThis.requestAnimationFrame = (cb) => { rafCb = cb; return 1; };
globalThis.performance ??= { now: () => 0 };
globalThis.window ??= globalThis;
globalThis.devicePixelRatio = 1;
globalThis.addEventListener ??= () => {};
globalThis.removeEventListener ??= () => {};
globalThis.innerWidth ??= 1000;

const { createAvatar, avatarId, humanoidTargets, heartbeat } = await import("../ui/avatars.js");

function stubCanvas() {
  const gradient = { addColorStop() {} };
  const context = new Proxy({}, { get: (target, key) => (key in target ? target[key]
    : key === "createRadialGradient" ? () => gradient : () => {}), set: (target, key, value) => { target[key] = value; return true; } });
  return { getContext: () => context, getBoundingClientRect: () => ({ width: 200, height: 200 }), parentElement: null, width: 0, height: 0 };
}

test("Memo's humanoid has head, neck and shoulders inside the frame", () => {
  const points = humanoidTargets();
  assert.ok(points.length > 800, `only ${points.length} motes`);
  assert.ok(points.some(([, , kind]) => kind === 0) && points.some(([, , kind]) => kind === 1));
  for (const [x, y] of points) assert.ok(x > 0 && x < 1 && y > 0 && y < 1);
});

test("each room gets its own avatar: Dia's neurons for today, Memo for brain", () => {
  assert.equal(avatarId("today"), "dia");
  assert.equal(avatarId("brain"), "memo");
  assert.equal(avatarId("world"), "world");
});

test("Max's heart beats twice per cycle and rests between", () => {
  assert.ok(heartbeat(0.02 / 1.1) > 0.9, "lub");
  assert.ok(heartbeat(0.2 / 1.1) > 0.5, "dub");
  assert.ok(heartbeat(0.6 / 1.1) < 0.05, "rest");
});

test("every avatar draws a frame, takes the voice level and the hand's gaze", () => {
  for (const room of ["today", "brain", "world", "vision", "forge", "max", "sentry", "nova"]) {
    const avatar = createAvatar(avatarId(room), stubCanvas(), "255, 0, 0");
    avatar.setLevel(0.7);
    avatar.setGaze(0.9);
    assert.doesNotThrow(() => rafCb(1500), room);  // mid-assembly for Memo
    assert.doesNotThrow(() => rafCb(5000), room);  // fully assembled
    avatar.stop();
  }
});
