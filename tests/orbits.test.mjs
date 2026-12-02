// The orbit rooms overlay: the ellipse geometry is exact, createOrbits builds one button per room and routes a click
// to the right room id, and a frame places every room button on its ring. The orb itself is never touched here — this
// module only reads the core's box and draws beside it, so the test stubs just the DOM and a 2D context.
import { test } from "node:test";
import assert from "node:assert/strict";
import { orbitPoint, createOrbits } from "../ui/orbits.js";

globalThis.performance ??= { now: () => 0 };
let rafCb = null;
globalThis.requestAnimationFrame = (cb) => { rafCb = cb; return 1; };
globalThis.window ??= globalThis;
globalThis.matchMedia ??= () => ({ matches: false });
globalThis.devicePixelRatio = 1;

function makeContext() {
  return { setTransform() {}, clearRect() {}, save() {}, restore() {}, translate() {}, rotate() {},
    beginPath() {}, ellipse() {}, stroke() {}, arc() {}, fill() {}, strokeStyle: "", fillStyle: "", lineWidth: 0 };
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
