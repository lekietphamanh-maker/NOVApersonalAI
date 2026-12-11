// Sigil accuracy harness: hundreds of hand-like strokes per sigil, plus writing that must stay ink, through Iris's
// recognizer, with a per-sigil confusion report. It measures the recognizer so tuning stops being guesswork (the
// idea of sigyl's evaluate_sigils.py; no code taken). The strokes are synthetic and seeded, so every run is the
// same: size, tilt, stretch, start point, direction, a wobbly hand and a loop that doesn't quite close.
import { test } from "node:test";
import assert from "node:assert/strict";
import { diagnose } from "../creative/airpen.js";

const PER_CLASS = 300;
const SIGILS = ["circle", "square", "triangle"];
const CLASSES = [...SIGILS, "writing"];

function random(seed) {  // mulberry32: small, seeded, good enough for test data
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const between = (rand, low, high) => low + rand() * (high - low);

function outline(name, count) {  // the shape as a closed path of `count` points on a unit box, starting top-left-ish
  if (name === "circle") return Array.from({ length: count }, (_, i) => ({ x: Math.cos((i / count) * 2 * Math.PI), y: Math.sin((i / count) * 2 * Math.PI) }));
  const corners = name === "square" ? [[-1, -1], [1, -1], [1, 1], [-1, 1]] : [[0, -1], [1, 0.73], [-1, 0.73]];
  return Array.from({ length: count }, (_, i) => {
    const along = (i / count) * corners.length, side = Math.floor(along), t = along - side;
    const [ax, ay] = corners[side], [bx, by] = corners[(side + 1) % corners.length];
    return { x: ax + (bx - ax) * t, y: ay + (by - ay) * t };
  });
}

function handDrawn(rand, points, { closed = true, closeGap = 0 } = {}) {
  const size = between(rand, 70, 180), tilt = between(rand, -0.26, 0.26), stretch = between(rand, 0.85, 1.18);
  const start = closed ? Math.floor(rand() * points.length) : 0, way = rand() < 0.5 ? 1 : -1;  // an open path only reverses
  const turned = closed ? Array.from({ length: points.length }, (_, i) => points[(start + way * i + points.length * 2) % points.length])
    : (way > 0 ? points : [...points].reverse());
  const kept = turned.slice(0, Math.max(8, Math.round(turned.length * (1 - closeGap))));
  const drift = [between(rand, 0, 6.3), between(rand, 0, 6.3)], sway = between(rand, 0.02, 0.06) * size;
  return kept.map(({ x, y }, i) => {
    const px = x * stretch * size, py = y * size;
    const slow = Math.sin(i / 9 + drift[0]) * sway, slow2 = Math.cos(i / 11 + drift[1]) * sway;
    return { x: 400 + px * Math.cos(tilt) - py * Math.sin(tilt) + slow + between(rand, -2, 2),
             y: 300 + px * Math.sin(tilt) + py * Math.cos(tilt) + slow2 + between(rand, -2, 2) };
  });
}

function writing(rand) {  // what a pen does between sigils: a zigzag word, an open arc, an S, a long flourish
  const kind = Math.floor(rand() * 4), count = 40 + Math.floor(rand() * 40);
  const path = Array.from({ length: count }, (_, i) => {
    const t = i / (count - 1);
    if (kind === 0) return { x: t * 4 - 2, y: (i % 6 < 3 ? -0.5 : 0.5) * between(rand, 0.6, 1) };
    if (kind === 1) return { x: Math.cos(t * between(rand, 3.4, 4.2)), y: Math.sin(t * 3.8) };
    if (kind === 2) return { x: Math.sin(t * 2 * Math.PI) * 0.8, y: t * 2 - 1 };
    return { x: t * 3 - 1.5, y: Math.sin(t * 9) * 0.4 };
  });
  return handDrawn(rand, path, { closed: false });
}

function stroke(rand, truth) {
  if (truth === "writing") return writing(rand);
  return handDrawn(rand, outline(truth, 50 + Math.floor(rand() * 40)), { closeGap: between(rand, 0, 0.08) });
}

function confusion() {
  const rand = random(2026);
  const table = Object.fromEntries(CLASSES.map((truth) => [truth, Object.fromEntries(CLASSES.map((seen) => [seen, 0]))]));
  for (const truth of CLASSES) {
    for (let n = 0; n < PER_CLASS; n++) {
      const found = diagnose(stroke(rand, truth));
      table[truth][found.ok ? found.name : "writing"] += 1;
    }
  }
  return table;
}

test("every sigil is recognized and writing stays ink, measured over hundreds of hand-like strokes", (t) => {
  const table = confusion();
  t.diagnostic(`drawn → seen  ${CLASSES.map((name) => name.padStart(9)).join("")}`);
  for (const truth of CLASSES) t.diagnostic(`${truth.padEnd(13)} ${CLASSES.map((seen) => String(table[truth][seen]).padStart(9)).join("")}`);
  const recall = (name) => table[name][name] / PER_CLASS;
  // Floors just under what the recognizer measured on 2026-12-11; a change that drops below one is a regression.
  const floors = { circle: 0.97, square: 0.95, triangle: 0.97 };  // measured: 100%, 98%, 99.7%
  for (const name of SIGILS) assert.ok(recall(name) >= floors[name], `${name}: ${(100 * recall(name)).toFixed(1)}% recognized, under ${100 * floors[name]}%`);
  for (const name of SIGILS) {
    const wrong = SIGILS.filter((other) => other !== name).reduce((sum, other) => sum + table[name][other], 0);
    assert.ok(wrong / PER_CLASS <= 0.02, `${name} cast as another sigil ${wrong} times out of ${PER_CLASS}`);
  }
  const falseCasts = PER_CLASS - table.writing.writing;
  assert.ok(falseCasts / PER_CLASS <= 0.02, `writing cast a sigil ${falseCasts} times out of ${PER_CLASS}`);
});
