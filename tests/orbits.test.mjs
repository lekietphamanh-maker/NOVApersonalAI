// The orbit rooms overlay: the ellipse geometry is exact, createOrbits builds one button per room and routes a click
// to the right room id, and a frame places every room button on its ring. The orb itself is never touched here — this
// module only reads the core's box and draws beside it, so the test stubs just the DOM and a 2D context.
import { test } from "node:test";
import assert from "node:assert/strict";
import { orbitPoint, createOrbits, orbRadius, ringGeometry } from "../ui/orbits.js";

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

test("every ring keeps its nearest point well clear of the orb on common window sizes", () => {
  for (const [width, height] of [[1280, 720], [1920, 1080], [900, 600], [700, 520]]) {
    const radius = orbRadius(width, height);
    for (let index = 0; index < 6; index++) {
      const { rx, ry } = ringGeometry(index, 6, radius, width / 2 - 44, height / 2 - 44);
      assert.ok(Math.min(rx, ry) >= radius * 1.4, `${width}x${height} ring ${index}: ${Math.min(rx, ry)} vs orb ${radius}`);
    }
  }
});

test("rings grow outward and stay inside the space they are given", () => {
  const radius = 140;
  let previous = 0;
  for (let index = 0; index < 6; index++) {
    const { rx, ry } = ringGeometry(index, 6, radius, 2000, 2000);
    assert.ok(ry > previous);
    previous = ry;
    assert.ok(rx > ry);
  }
  const squeezed = ringGeometry(5, 6, radius, 330, 250);  // little space: the outer ring takes what there is
  assert.ok(squeezed.rx <= 330 && squeezed.ry <= 250);
  const inner = ringGeometry(0, 6, radius, 330, 250);
  assert.ok(squeezed.ry - inner.ry > 20, "rings stay apart even when squeezed");
});
