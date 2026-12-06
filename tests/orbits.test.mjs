// The orbit rooms overlay: the ellipse geometry is exact, createOrbits builds one button per room and routes a click
// to the right room id, and a frame places every room button on its ring. The orb itself is never touched here — this
// module only reads the core's box and draws beside it, so the test stubs just the DOM and a 2D context.
import { test } from "node:test";
import assert from "node:assert/strict";
import { orbitPoint, createOrbits, orbRadius, orbScale, ringGeometry } from "../ui/orbits.js";

globalThis.performance ??= { now: () => 0 };
let rafCb = null;
globalThis.requestAnimationFrame = (cb) => { rafCb = cb; return 1; };
globalThis.window ??= globalThis;
globalThis.matchMedia ??= () => ({ matches: false });
globalThis.devicePixelRatio = 1;

function makeContext() {
  return { setTransform() {}, clearRect() {}, save() {}, restore() {}, translate() {}, rotate() {},
    beginPath() {}, ellipse() {}, stroke() {}, arc() {}, fill() {}, createRadialGradient: () => ({ addColorStop() {} }), strokeStyle: "", fillStyle: "", lineWidth: 0 };
}
function makeEl(tag) {
  const el = { tag, className: "", type: "", innerHTML: "", children: [], listeners: {},
    style: { setProperty() {}, transform: "" },
    classList: { toggles: [], toggle(name, on) { this.toggles.push([name, on]); } },
    getContext: () => makeContext(),
    getBoundingClientRect: () => ({ left: 100, top: 60, width: 600, height: 400 }),
    setAttribute() {}, addEventListener(type, fn) { (el.listeners[type] ??= []).push(fn); },
    append(...c) { el.children.push(...c); }, width: 0, height: 0 };
  return el;
}
globalThis.document ??= { createElement: (tag) => makeEl(tag) };

test("orbitPoint is exact at the cardinal angles", () => {
  const [ex, ey] = orbitPoint(100, 50, 40, 20, 0, 0);          // angle 0, no tilt -> cx+rx, cy
  assert.equal(Math.round(ex), 140);
  assert.equal(Math.round(ey), 50);
  const [, qy] = orbitPoint(100, 50, 40, 20, 0, Math.PI / 2);   // quarter turn -> cy+ry
  assert.equal(Math.round(qy), 70);
});

const ROOMS = [
  { id: "today", name: "Dia", label: "Today", rgb: "255, 178, 77" },
  { id: "brain", name: "Memo", label: "Brain", rgb: "155, 123, 255" },
  { id: "world", name: "Geo", label: "World", rgb: "73, 182, 255" },
];

test("createOrbits builds one button per room and routes clicks by id", () => {
  const entered = [];
  const layer = makeEl("div");
  createOrbits(layer, makeEl("canvas"), ROOMS, { onEnter: (id) => entered.push(id) });
  const buttons = layer.children.filter((child) => child.tag === "button");
  assert.equal(buttons.length, 3);
  buttons[2].listeners.click[0]();   // click the World dot
  buttons[0].listeners.click[0]();   // click the Today dot
  assert.deepEqual(entered, ["world", "today"]);
});

test("a visible frame places every room button on its ring", () => {
  const layer = makeEl("div");
  const orbits = createOrbits(layer, makeEl("canvas"), ROOMS, { onEnter() {} });
  orbits.setVisible(true);
  assert.equal(orbits.isVisible(), true);
  assert.ok(layer.classList.toggles.some(([name, on]) => name === "on" && on));
  rafCb(16);  // run one frame
  const buttons = layer.children.filter((child) => child.tag === "button");
  for (const button of buttons) assert.match(button.style.transform, /translate\(/);
});

test("setActive marks the layer so the dots grow and brighten when Nova wakes", () => {
  const layer = makeEl("div");
  const orbits = createOrbits(layer, makeEl("canvas"), ROOMS, { onEnter() {} });
  orbits.setActive(true);
  assert.ok(layer.classList.toggles.some(([name, on]) => name === "active" && on));
  orbits.setActive(false);
  assert.ok(layer.classList.toggles.some(([name, on]) => name === "active" && !on));
});

test("six rings keep a clear gap from each other and from the orb on common window sizes", () => {
  for (const [width, height] of [[1280, 720], [1920, 1080], [1400, 800], [900, 600], [700, 520]]) {
    const spaceX = width / 2 - 44, spaceY = height / 2 - 70;
    const scale = orbScale(width, height, 6, spaceY);
    const radius = orbRadius(width * scale, height * scale);
    let previous = null;
    for (let index = 0; index < 6; index++) {
      const ring = ringGeometry(index, 6, radius, spaceX, spaceY);
      assert.ok(Math.min(ring.rx, ring.ry) >= radius * 1.5, `${width}x${height} ring ${index} touches the orb`);
      if (previous) {
        assert.ok(ring.ry - previous.ry > 23.99 && ring.rx - previous.rx > 23.99, `${width}x${height} rings ${index - 1}/${index} bunch up`);
        assert.equal(ring.tilt, previous.tilt, "one shared tilt, so nested rings never cross");
      }
      previous = ring;
    }
    if (scale > 0.55) assert.ok(previous.ry <= spaceY + 0.5, `${width}x${height}: the outer ring leaves the window`);
  }
});

test("a short window shrinks the orb instead of squeezing the rings together", () => {
  assert.equal(orbScale(1920, 1000, 6, 430), 1);
  const scale = orbScale(1400, 572, 6, 278);
  assert.ok(scale < 1 && scale >= 0.55);
  const radius = orbRadius(1400 * scale, 572 * scale);
  assert.ok(radius * 1.55 + 5 * 24 <= 278);
});
