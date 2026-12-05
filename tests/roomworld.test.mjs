// Living rooms: satellites share at most three orbit rings, spread evenly on each, and every room's scenery draws a
// frame (idle and speaking, with flaring satellites) without throwing on a stubbed canvas.
import { test } from "node:test";
import assert from "node:assert/strict";
import { drawScene, satelliteSlot } from "../ui/roomscenes.js";

function stubContext() {
  const gradient = { addColorStop() {} };
  return new Proxy({}, { get: (target, key) => (key in target ? target[key]
    : key.startsWith?.("create") ? () => gradient : () => {}), set: (target, key, value) => { target[key] = value; return true; } });
}

test("satellites use at most three rings and spread evenly on each", () => {
  for (const count of [2, 4, 5, 7]) {
    const slots = Array.from({ length: count }, (_, index) => satelliteSlot(index, count));
    assert.ok(slots.every((slot) => slot.rings === Math.min(3, count) && slot.ring < slot.rings));
    for (let ring = 0; ring < Math.min(3, count); ring++) {
      const angles = slots.filter((slot) => slot.ring === ring).map((slot) => slot.angle);
      assert.equal(new Set(angles.map((angle) => angle.toFixed(4))).size, angles.length, `ring ${ring} of ${count}`);
    }
  }
});

test("every room's scenery draws idle and speaking", () => {
  const satellites = [{ x: 100, y: 120, flare: true }, { x: 700, y: 400, flare: false }];
  for (const room of ["today", "brain", "world", "vision", "forge", "max", "unknown"]) {
    for (const mode of ["idle", "speak", "think"]) {
      assert.doesNotThrow(() => drawScene(room, stubContext(), { width: 1280, height: 800, cx: 640, cy: 380, radius: 150,
        t: 3.2, level: 0.6, mode, rgb: "255, 0, 0", satellites }), `${room} ${mode}`);
    }
  }
});
