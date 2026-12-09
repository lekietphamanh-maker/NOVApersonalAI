// Creative mode: a mirrored webcam view with 3D holograms you move with your hands.
// Everything runs in this page: the camera picture is processed locally by MediaPipe and never uploaded.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OBJLoader } from "three/addons/loaders/OBJLoader.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";
import { FaceLandmarker, FilesetResolver, HandLandmarker, ObjectDetector } from "./vendor/mediapipe/vision_bundle.mjs";
import {
  GRAB_MODES, HAND_CONNECTIONS, angleDelta, createCooldown, createDwell, createHandFilter, createObjectTracker, createPinch,
  createPoseConfirm, grabChange, isPeaceSign, lockToAxis, palmSize, pickNearest, pinchPoint, ringPositions, rollAngle,
  twoHandChange, videoToScreen,
} from "./gestures.js";
import { LENSES, LENS_NAMES, createKissCam, createLensRenderer } from "./lenses.js";
import { describeCameraError, requestCamera } from "./camera.js";
import { createHandMusicInstrument, createZoneEngine } from "./handmusic.js";
import { HandMusicSynth, VOICES } from "./handmusic-audio.js";
import { createDistanceBaseline, eyeFromHead, screenHalfSize, windowFrustum } from "./window3d.js";
import { PALM_MENUS, createPalmHold, createTouchPicker, handSilhouette, isFist, isOpenPalm, objectAnchor, palmAnchor, palmCenter,
  touchedItem } from "./holoar.js";
import { createHoloTools } from "./holotools.js";
import { bounds, createInk, createSteadyCount, diagnose, makeTemplate, matchTemplate, raisedFingers } from "./airpen.js";
import { SIGIL_FAMILIES, clampDimension, dimensionName, polytope, project as projectND } from "./dimensions.js";
import { detachCloud } from "./particles.js";

// Holograms take the room's color, passed as #accent=r, g, b; creative mode is Iris's screen, so her mint by default.
const ACCENT_RGB = (() => {
  const value = new URLSearchParams(location.hash.slice(1)).get("accent");
  return value && /^\d{1,3}, \d{1,3}, \d{1,3}$/.test(value) ? value : "76, 245, 181";
})();
const CYAN = ACCENT_RGB.split(", ").reduce((hex, part) => hex * 256 + Number(part), 0);
const LIGHT = 0xffe2a8;
const NOSE_TIP = 1;
const video = document.getElementById("camera");
const hud = document.getElementById("hud");
const hudContext = hud.getContext("2d");
const statusLine = document.getElementById("status");
const trash = document.getElementById("trash");
const lensCanvas = document.getElementById("lens");
const view = { width: innerWidth, height: innerHeight };

// ---------- 3D scene ----------
const renderer = new THREE.WebGLRenderer({ canvas: document.getElementById("scene"), alpha: true, antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 100);
camera.position.set(0, 0, 8);
scene.add(new THREE.AmbientLight(0x88ccff, 0.7));
const keyLight = new THREE.DirectionalLight(0xffffff, 1.6);
keyLight.position.set(3, 4, 6);
scene.add(keyLight);
const rimLight = new THREE.PointLight(CYAN, 40, 30);
rimLight.position.set(-4, 2, 3);
scene.add(rimLight);

const objects = []; // top-level groups the user can grab
let focus = null;   // the object last touched; explode acts on it

// ---------- undo ----------
// Each change pushes a closure that puts it back; the pinky's UNDO (or Ctrl+Z) runs the last one. Capped so a long
// session can't grow it without bound.
const undoStack = [];
const UNDO_CAP = 50;
function recordUndo(undo) {
  undoStack.push(undo);
  if (undoStack.length > UNDO_CAP) undoStack.shift();
}
function undoLast() {
  const undo = undoStack.pop();
  if (undo) undo();
  else if (ink.count) ink.undo();  // nothing hologram-side left: take back the last pen stroke
}

// Three looks: "wire" (glowing edges over faint faces with scan lines, the default), "solid" (lit, glassy surfaces) and
// "particles" (a cloud of glowing points over the surface; a fist pulls them in, an open palm lets them go).
const STYLES = ["wire", "solid", "particles"];
const STYLE_NAMES = { wire: "Wireframe", solid: "Solid", particles: "Particles" };
let style = (() => { try { return STYLES.includes(localStorage.getItem("nova-holo-style")) ? localStorage.getItem("nova-holo-style") : "wire"; } catch { return "wire"; } })();
const holoTime = { value: 0 };
const EDGE_ANGLE = 26; // degrees: only real creases become lines, not every triangle

function solidMaterial(color = CYAN) {
  return new THREE.MeshStandardMaterial({
    color, emissive: color, emissiveIntensity: 0.28, metalness: 0.35, roughness: 0.3, transparent: true, opacity: 0.85,
  });
}

// Faint faces with horizontal scan lines drifting upward, added to three's own basic material.
function wireMaterial(color = CYAN) {
  const material = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.1, depthWrite: false,
    side: THREE.DoubleSide, blending: THREE.AdditiveBlending });
  material.onBeforeCompile = (shader) => {
    shader.uniforms.holoTime = holoTime;
    shader.vertexShader = shader.vertexShader.replace("#include <common>", "#include <common>\nvarying float vHoloY;")
      .replace("#include <project_vertex>", "#include <project_vertex>\nvHoloY = (modelMatrix * vec4(transformed, 1.0)).y;");
    shader.fragmentShader = shader.fragmentShader.replace("#include <common>", "#include <common>\nvarying float vHoloY;\nuniform float holoTime;")
      .replace("#include <dithering_fragment>", "#include <dithering_fragment>\n"
        + "float scan = 0.55 + 0.45 * step(0.82, fract(vHoloY * 9.0 - holoTime * 0.6));\n"
        + "gl_FragColor.a *= scan;");
  };
  return material;
}

function hologramMaterial(color = CYAN) {
  return style === "solid" ? solidMaterial(color) : wireMaterial(color);
}

function edgeMaterial() {
  return new THREE.LineBasicMaterial({ color: style === "wire" ? CYAN : 0xbff8ff, transparent: true,
    opacity: style === "wire" ? 0.95 : 0.75, blending: style === "wire" ? THREE.AdditiveBlending : THREE.NormalBlending });
}

function edgeLines(geometry) {
  return new THREE.LineSegments(new THREE.EdgesGeometry(geometry, EDGE_ANGLE), edgeMaterial());
}

function hologramMesh(geometry, color) {
  const mesh = new THREE.Mesh(geometry, hologramMaterial(color));
  mesh.userData.holoColor = color ?? CYAN;
  mesh.add(edgeLines(geometry));
  return mesh;
}

/** Every hologram (and loaded model) in the current look; a model's own materials come back in "solid". */
function applyStyle(next) {
  style = STYLES.includes(next) ? next : STYLES[(STYLES.indexOf(style) + 1) % STYLES.length];
  try { localStorage.setItem("nova-holo-style", style); } catch { /* private window: the look just isn't remembered */ }
  document.getElementById("scene").classList.toggle("glow", style === "wire");
  const button = document.getElementById("style");
  if (button) button.textContent = `Look: ${STYLE_NAMES[style]}`;
  for (const object of objects) {
    object.traverse((node) => {
      if (!node.isMesh) return;
      node.userData.ownMaterial ??= node.userData.holoColor === undefined ? node.material : null;
      const own = node.userData.ownMaterial;
      node.material = style === "solid" && own ? own : hologramMaterial(node.userData.holoColor ?? CYAN);
      let lines = node.children.find((child) => child.isLineSegments);
      if (!lines && style === "wire") { lines = edgeLines(node.geometry); node.add(lines); }
      if (lines) {
        lines.visible = style === "wire" || node.userData.holoColor !== undefined;
        lines.material = edgeMaterial();
        if (node.userData.pickedColor) lines.material.color.set(node.userData.holoColor);  // a colour from the wheel stays
      }
    });
    holoTools.syncLook(object);
  }
}

const SHAPES = {
  cube: () => new THREE.BoxGeometry(1.4, 1.4, 1.4),
  sphere: () => new THREE.IcosahedronGeometry(0.95, 3),
  torus: () => new THREE.TorusKnotGeometry(0.7, 0.22, 160, 24),
  cone: () => new THREE.ConeGeometry(0.8, 1.6, 48),
  cylinder: () => new THREE.CylinderGeometry(0.7, 0.7, 1.5, 48),
};

/** A part-based model, so "explode" has something to take apart. */
function buildReactor() {
  const group = new THREE.Group();
  group.add(hologramMesh(new THREE.CylinderGeometry(0.35, 0.35, 0.3, 40).rotateX(Math.PI / 2), 0xe8ffff));
  group.add(hologramMesh(new THREE.TorusGeometry(0.72, 0.08, 16, 64)));
  group.add(hologramMesh(new THREE.TorusGeometry(1.2, 0.12, 16, 80), 0x2aa8c4));
  for (let index = 0; index < 10; index++) {
    const angle = (index / 10) * Math.PI * 2;
    const segment = hologramMesh(new THREE.BoxGeometry(0.22, 0.3, 0.16), LIGHT);
    segment.position.set(Math.cos(angle) * 0.96, Math.sin(angle) * 0.96, 0);
    segment.rotation.z = angle;
    group.add(segment);
  }
  return group;
}

function addShape(kind) {
  if (kind === "reactor") return addObject(buildReactor(), "reactor");
  const group = new THREE.Group();
  group.add(hologramMesh((SHAPES[kind] ?? SHAPES.cube)()));
  return addObject(group, SHAPES[kind] ? kind : "cube");
}

function addObject(group, name) {
  group.name = name;
  group.updateMatrixWorld(true);
  // Remember where each part sits, and which way it flies out when exploded.
  for (const part of group.children) {
    const center = new THREE.Box3().setFromObject(part).getCenter(new THREE.Vector3());
    part.userData.home = part.position.clone();
    part.userData.direction = center.lengthSq() > 1e-4 ? center.normalize() : new THREE.Vector3(0, 0, 1);
  }
  Object.assign(group.userData, { explode: 0, explodeTarget: 0, spin: 0 });
  group.position.set(((objects.length % 3) - 1) * 2.6, objects.length >= 3 ? -1.4 : 0.4, 0);
  scene.add(group);
  objects.push(group);
  focus = group;
  holoTools.syncLook(group);
  recordUndo(() => removeObject(group));
  return group;
}

function removeObject(object) {
  scene.remove(object);
  objects.splice(objects.indexOf(object), 1);
  if (focus === object) focus = objects.at(-1) ?? null;
}

/** Center a loaded model, size it to about two units, and flatten its parts so explode works. */
function normalizeModel(root) {
  const holder = new THREE.Group();
  holder.add(root);
  holder.updateMatrixWorld(true);
  const sphere = new THREE.Box3().setFromObject(root).getBoundingSphere(new THREE.Sphere());
  const scale = 1.2 / Math.max(sphere.radius, 1e-6);
  root.scale.multiplyScalar(scale);
  root.position.sub(sphere.center.multiplyScalar(scale));
  holder.updateMatrixWorld(true);
  const meshes = [];
  root.traverse((node) => { if (node.isMesh) meshes.push(node); });
  // shortcut: re-parenting bakes transforms but breaks skinned animation; fine for static models.
  for (const mesh of meshes) holder.attach(mesh);
  holder.remove(root);
  return holder;
}

async function loadModelFile(file) {
  const name = file.name.toLowerCase();
  const url = URL.createObjectURL(file);
  setStatus(`Loading ${file.name}…`);
  try {
    let root;
    if (name.endsWith(".glb") || name.endsWith(".gltf")) root = (await new GLTFLoader().loadAsync(url)).scene;
    else if (name.endsWith(".obj")) root = await new OBJLoader().loadAsync(url);
    else if (name.endsWith(".stl")) root = hologramMesh(await new STLLoader().loadAsync(url));
    else throw new Error("use a .glb, .gltf, .obj or .stl file");
    addObject(normalizeModel(root), file.name);
    applyStyle(style); // a loaded model takes the current look too

    setStatus(`Loaded ${file.name}`);
  } catch (error) {
    // shortcut: a .gltf that references separate .bin/texture files cannot load from one dropped file; use .glb.
    setStatus(`Could not load ${file.name}: ${error.message}`);
  } finally {
    URL.revokeObjectURL(url);
  }
}

function setExplode(object, exploded) {
  for (const target of object ? [object] : objects) target.userData.explodeTarget = exploded ? 1 : 0;
}

function updateObjects(dt) {
  for (const object of objects) {
    const data = object.userData;
    data.explode += (data.explodeTarget - data.explode) * Math.min(1, dt * 4);
    object.children.forEach((part, index) => {
      if (!part.userData.home) return;
      part.position.copy(part.userData.home).addScaledVector(part.userData.direction, data.explode * 1.3);
      part.position.z += data.explode * (index - object.children.length / 2) * 0.3; // layers apart in depth
    });
    object.rotation.y += data.spin * dt;
    data.spin *= Math.exp(-dt * 1.2);
  }
}

// ---------- screen <-> world ----------
function project(position) {
  const point = position.clone().project(camera);
  return { x: ((point.x + 1) / 2) * view.width, y: ((1 - point.y) / 2) * view.height };
}

function screenToWorld(point, depth) {
  const through = new THREE.Vector3((point.x / view.width) * 2 - 1, -(point.y / view.height) * 2 + 1, 0.5).unproject(camera);
  const direction = through.sub(camera.position).normalize();
  return camera.position.clone().addScaledVector(direction, (depth - camera.position.z) / direction.z);
}

const grabRadius = () => Math.max(140, view.height * 0.16);
const BIN_CATCH_PX = 80;      // a thrown hologram lands anywhere near the bin's mouth, not dead centre
const BIN_DROP_PX = 120;      // letting a held hologram go this near the bin drops it in
const BIN_DWELL_MS = 550;     // or just hold one inside the bin's reach this long: no release needed
const BIN_OPEN_RANGE_PX = 360; // the lid starts to lift when a hologram comes this close
const overTrash = (point, margin = 0) => {
  const box = trash.getBoundingClientRect();
  return point.x >= box.left - margin && point.x <= box.right + margin && point.y >= box.top - margin && point.y <= box.bottom + margin;
};
function discardObject(object) {
  const index = objects.indexOf(object);
  removeObject(object);
  recordUndo(() => {
    scene.add(object);
    objects.splice(Math.min(Math.max(0, index), objects.length), 0, object);
    focus = object;
    holoTools.syncLook(object);
  });
  trash.classList.remove("ate");
  void trash.offsetWidth;  // restart the gulp animation
  trash.classList.add("ate");
}
/** Wipe every hologram and all ink (the pinky's hold, or "Nova, clear"). One undo brings the holograms back. */
function clearAll() {
  const cleared = [...objects];
  if (!cleared.length && !ink.count) return;
  cleared.forEach(removeObject);
  erase();
  setStatus("Cleared everything.");
  recordUndo(() => {
    cleared.forEach((object) => { scene.add(object); objects.push(object); holoTools.syncLook(object); });
    focus = objects.at(-1) ?? null;
  });
}
const holoTools = createHoloTools({ objects, project, screenToWorld, view, getFocus: () => focus, getStyle: () => style,
  accent: ACCENT_RGB, inBin: (point) => overTrash(point, BIN_CATCH_PX), discard: discardObject });

/** Lift the bin's lid as the nearest held or flying hologram comes close. */
function updateBinLid() {
  const box = trash.getBoundingClientRect();
  const centre = { x: box.left + box.width / 2, y: box.top + box.height / 2 };
  const moving = [...pointers.values()].filter((p) => p.grab && !p.grab.special).map((p) => p.grab.object)
    .concat(objects.filter((object) => object.userData.flight));
  const nearest = Math.min(Infinity, ...moving.map((object) => {
    const point = project(object.position);
    return Math.hypot(point.x - centre.x, point.y - centre.y);
  }));
  const open = THREE.MathUtils.clamp(1 - (nearest - box.width / 2) / BIN_OPEN_RANGE_PX, 0, 1);
  trash.style.setProperty("--open", open.toFixed(3));
}

// ---------- grabbing: hands and the mouse share one code path ----------
// A "pointer" is {point, pinching, palm, roll, grab}. Hands come from MediaPipe; the mouse is one more.
const pointers = new Map();
const DOUBLE_PINCH_MS = 630;  // 450 ms plus the pinch's 180 ms release hold
// Voice picks what a one-hand grab does ("rotate it"); axis lock keeps a move to one direction.
const grabbing = { mode: "move", axisLock: false };
const gestureCreation = createCooldown();  // one hologram per gesture, then a pause

function startGrab(pointer) {
  if (orb.open && Math.hypot(pointer.point.x - orb.x, pointer.point.y - orb.y) < orb.ring + orb.size) return;
  if (holoTools.grabSpecial(pointer)) return;  // edit mode: a corner handle or the colour wheel
  const candidates = objects.map((object) => ({ object, ...project(object.position) }));
  const hit = pickNearest(pointer.point, candidates, grabRadius());
  if (!hit) return;
  const object = hit.object;
  focus = object;
  object.userData.spin = 0;
  // Two quick pinches (or a double-click) on a hologram take it apart, or put it back together.
  const now = performance.now();
  if (now - (object.userData.lastPinch || 0) < DOUBLE_PINCH_MS) {
    setExplode(object, !object.userData.explodeTarget);
    object.userData.lastPinch = 0;
  } else {
    object.userData.lastPinch = now;
  }
  const partner = [...pointers.values()].find((other) => other !== pointer && other.grab?.object === object);
  if (partner) {
    object.userData.pair = { first: partner, second: pointer, startA: { ...partner.point }, startB: { ...pointer.point },
      scale: object.scale.x, rotationZ: object.rotation.z };
  }
  // Dragging happens at the object's own depth (startZ): the offset is measured where it is drawn, so it doesn't jump.
  pointer.grab = { object, offset: { x: pointer.point.x - hit.x, y: pointer.point.y - hit.y }, startPoint: { ...pointer.point },
    startPalm: pointer.palm, startZ: object.position.z, startRoll: pointer.roll, startRotationZ: object.rotation.z,
    startRotationX: object.rotation.x, startRotationY: object.rotation.y, startScale: object.scale.x, axis: null };
  holoTools.grabbed(pointer, object);
}

function endGrab(pointer) {
  const grab = pointer.grab, object = grab?.object;
  pointer.grab = null;
  if (!object) return;
  if (holoTools.released(pointer, grab, performance.now() / 1000)) return;  // a corner or the colour wheel
  const pair = object.userData.pair;
  if (pair) {
    object.userData.pair = null;
    const remaining = pair.first === pointer ? pair.second : pair.first;
    if (remaining.grab) startGrab(remaining); // re-anchor so the object doesn't jump
  } else if (overTrash(pointer.point, BIN_DROP_PX)) {
    discardObject(object);
  }
}

function applyGrabs() {
  for (const pointer of pointers.values()) {
    const grab = pointer.grab;
    if (!grab || !objects.includes(grab.object)) continue;
    const object = grab.object;
    if (grab.special) { holoTools.applySpecial(pointer); continue; }
    const pair = object.userData.pair;
    if (pair) {
      if (pointer !== pair.first) continue;
      const change = twoHandChange(pair.startA, pair.startB, pair.first.point, pair.second.point);
      object.scale.setScalar(THREE.MathUtils.clamp(pair.scale * change.scale, 0.2, 6));
      object.rotation.z = pair.rotationZ - change.turn; // screen angles run clockwise, three.js counter-clockwise
      continue;
    }
    if (grabbing.mode === "move") moveGrabbed(pointer, grab, object);
    else {
      const change = grabChange(grabbing.mode, grab.startPoint, pointer.point);
      if (change.scale) object.scale.setScalar(THREE.MathUtils.clamp(grab.startScale * change.scale, 0.2, 6));
      if (change.spin !== undefined) object.userData.spin = change.spin;
      if (change.turnY !== undefined) {
        object.rotation.y = grab.startRotationY + change.turnY;
        object.rotation.x = grab.startRotationX + change.turnX;
      }
    }
    holoTools.moved(pointer, object, performance.now() / 1000);
  }
  // Hold a hologram inside the bin's reach (don't even let go) and it is swallowed after a short dwell.
  const now = performance.now();
  for (const pointer of pointers.values()) {
    const grab = pointer.grab;
    const inBin = grab && !grab.special && !grab.object.userData.pair && overTrash(pointer.point, BIN_DROP_PX);
    if (!inBin) { pointer.binSince = null; continue; }
    pointer.binSince ??= now;
    if (now - pointer.binSince > BIN_DWELL_MS) { discardObject(grab.object); pointer.grab = null; pointer.binSince = null; }
  }
  trash.classList.toggle("armed", [...pointers.values()].some((p) => p.grab && !p.grab.special && !p.grab.object.userData.pair && overTrash(p.point, BIN_DROP_PX)));
  updateBinLid();
}

function moveGrabbed(pointer, grab, object) {
  let point = pointer.point;
  if (grabbing.axisLock) ({ axis: grab.axis, point } = lockToAxis(grab.startPoint, pointer.point, grab.axis));
  // A hand coming toward the camera looks bigger: bring the object forward with it.
  const depth = THREE.MathUtils.clamp(grab.startZ + (pointer.palm / grab.startPalm - 1) * 5, -5, 3.5);
  object.position.copy(screenToWorld({ x: point.x - grab.offset.x, y: point.y - grab.offset.y }, depth));
  object.rotation.z = grab.startRotationZ - angleDelta(grab.startRoll, pointer.roll);
}

function setGrabMode(mode) {
  if (!GRAB_MODES.includes(mode)) return;
  grabbing.mode = mode;
  setStatus(mode === "move" ? "Pinch moves holograms again." : `Pinch now ${mode}s holograms. Say "move it" to go back.`);
}

function setAxisLock(on) {
  grabbing.axisLock = on;
  setStatus(on ? "Axis lock on: a move keeps to the direction you move most." : "Axis lock off.");
}

function swipeToSpin(pointer, dt) {
  // An open hand moving fast across an object spins it, the way you'd flick a globe.
  const tip = pointer.screen?.[8];
  if (!tip || pointer.pinching) return;
  if (pointer.lastTip && dt > 0) {
    const speed = (tip.x - pointer.lastTip.x) / dt;
    const hit = Math.abs(speed) > 1400 && pickNearest(tip, objects.map((object) => ({ object, ...project(object.position) })), grabRadius());
    if (hit) hit.object.userData.spin = THREE.MathUtils.clamp(speed * 0.004, -12, 12);
  }
  pointer.lastTip = { ...tip };
}

// ---------- air pen, air sigils and finger-count dimensions ----------
// Pen (P): a pinch writes on the screen instead of grabbing. A circle, square or triangle drawn as one stroke waits for
// a fist (or Enter) and casts a flat 2D form where it was drawn, at its size. Holding up 1–5 fingers on the other hand
// then morphs that form up and down the dimensions. A near miss glows a hint instead; the SIGILS tab records your own.
const ink = createInk(document.getElementById("ink"), ACCENT_RGB);
const pen = { on: false, sigil: null, hint: null };  // sigil: {stroke, name, family, box, at, custom?}; hint: {text, box, at}
const SIGIL_WAIT_MS = 8000;               // a drawn shape waits this long for its fist
const HINT_WAIT_MS = 2400;                // an attempt's hint fades after this
const TINY_STROKE_PX = 24;                // a fist closing can brush the thumb past the index: not a stroke
const CAST_RADIUS = 1.0;                  // a polytope's vertices sit about one unit from its centre

function setPen(on) {
  pen.on = on;
  if (on && handMusic.on) setHandMusic(false);  // both use the pinch
  for (const pointer of pointers.values()) if (on && pointer.grab) endGrab(pointer);
  document.getElementById("pen").classList.toggle("on", on);
  setStatus(on ? "Pen on: pinch to write. Draw a circle, square or triangle, then make a fist to cast it." : "Pen off.");
}

function penUp(key) {
  const stroke = ink.end(key);
  if (!stroke) return;
  const box = bounds(stroke);
  if (Math.max(box.width, box.height) < TINY_STROKE_PX) { ink.remove(stroke); return; }
  if (sigilRecorder.armed) { recordSigil(stroke); ink.remove(stroke); return; }
  const found = diagnose(stroke);
  if (found.ok) { pen.sigil = { stroke, name: found.name, family: SIGIL_FAMILIES[found.name], box, at: performance.now() }; pen.hint = null; return; }
  const custom = matchTemplate(stroke, customSigils);
  if (custom) { pen.sigil = { stroke, name: custom.name, box, at: performance.now(), custom: custom.action }; pen.hint = null; return; }
  pen.sigil = null;  // plain writing stays as ink
  pen.hint = found.hint ? { text: found.hint, box, at: performance.now() } : null;
}

function castSigil() {
  const sigil = pen.sigil;
  if (!sigil) return false;
  pen.sigil = null;
  ink.remove(sigil.stroke);
  const object = sigil.custom?.shape ? addShape(sigil.custom.shape)
    : addDimensioned(sigil.custom?.family ?? sigil.family, sigil.custom?.dimension ?? 2);  // a sigil casts a flat 2D form
  const centre = screenToWorld({ x: sigil.box.cx, y: sigil.box.cy }, 0);
  const edge = screenToWorld({ x: sigil.box.cx + Math.max(sigil.box.width, sigil.box.height) / 2, y: sigil.box.cy }, 0);
  object.position.copy(centre);
  object.scale.setScalar(THREE.MathUtils.clamp(centre.distanceTo(edge) / CAST_RADIUS, 0.3, 4));
  return true;
}

function erase() { ink.clear(); pen.sigil = null; pen.hint = null; }

const confirmCastFist = createPoseConfirm();  // a fist must hold a few frames to cast: a passing curl doesn't

function updatePen(now) {
  if (pen.sigil && now - pen.sigil.at > SIGIL_WAIT_MS) pen.sigil = null;  // the drawing stays; it just won't cast
  if (pen.hint && now - pen.hint.at > HINT_WAIT_MS) pen.hint = null;
  const fist = trackedHands().find(([, pointer]) => isFist(pointer.landmarks));
  const castingHand = confirmCastFist(pen.sigil && fist ? fist[0] : null);
  if (castingHand === null || !gestureCreation.take(now)) return;
  const brushed = ink.end(castingHand);  // a fist starting a pinch on its way closed
  if (brushed) ink.remove(brushed);
  castSigil();
}

/** Beside a stroke: a glowing "ready to cast" tag when it is a sigil, or a hint when it was a near miss. */
function drawSigilHint(now) {
  hudContext.font = "600 12px Segoe UI, system-ui, sans-serif";
  if (pen.sigil) {
    const { box, name, at } = pen.sigil;
    hudContext.globalAlpha = Math.min(1, (SIGIL_WAIT_MS - (now - at)) / 1000);
    hudContext.save();
    hudContext.shadowColor = `rgba(${ACCENT_RGB}, 0.9)`;
    hudContext.shadowBlur = 16;
    hudContext.strokeStyle = `rgba(${ACCENT_RGB}, 0.95)`;
    hudContext.lineWidth = 3;
    hudContext.strokeRect(box.x - 6, box.y - 6, box.width + 12, box.height + 12);  // the stroke lights up when it reads right
    hudContext.restore();
    hudContext.fillStyle = `rgba(${ACCENT_RGB}, 0.95)`;
    hudContext.fillText(`${name.toUpperCase()} · MAKE A FIST TO CAST`, box.x, box.y - 12);
    hudContext.globalAlpha = 1;
  } else if (pen.hint) {
    const { box, text, at } = pen.hint;
    hudContext.globalAlpha = Math.min(1, (HINT_WAIT_MS - (now - at)) / 600);
    hudContext.fillStyle = `rgba(255, 226, 168, 0.95)`;
    hudContext.fillText(text, box.x, box.y - 12);
    hudContext.globalAlpha = 1;
  }
}

// ---------- dimensions: a cast form, and 1–5 fingers morphing it through the dimensions ----------
const FAMILY_FOR_SHAPE = { cube: "cube", sphere: "orthoplex", cone: "simplex", cylinder: "cube", torus: "orthoplex" };

function writeEdges(lines, projected) {
  const { edges } = lines.userData.nd;
  const position = lines.geometry.getAttribute("position");
  edges.forEach(([a, b], i) => { position.setXYZ(i * 2, projected[a].x, projected[a].y, projected[a].z);
    position.setXYZ(i * 2 + 1, projected[b].x, projected[b].y, projected[b].z); });
  position.needsUpdate = true;
  const dots = lines.userData.dots.geometry.getAttribute("position");
  projected.forEach((point, i) => dots.setXYZ(i, point.x, point.y, point.z));
  dots.needsUpdate = true;
}

/** A glowing wireframe of a polytope family at a dimension, as a LineSegments (edges) with vertex dots, ready to reproject. */
function buildPolytopeChild(family, dimension) {
  const { vertices, edges } = polytope(family, dimension);
  const lineGeometry = new THREE.BufferGeometry();
  lineGeometry.setAttribute("position", new THREE.BufferAttribute(new Float32Array(edges.length * 6), 3));
  const lines = new THREE.LineSegments(lineGeometry, new THREE.LineBasicMaterial({ color: CYAN, transparent: true, opacity: 0.92 }));
  const dotGeometry = new THREE.BufferGeometry();
  dotGeometry.setAttribute("position", new THREE.BufferAttribute(new Float32Array(vertices.length * 3), 3));
  const dots = new THREE.Points(dotGeometry, new THREE.PointsMaterial({ color: LIGHT, size: 0.1, sizeAttenuation: true, transparent: true, opacity: 0.95 }));
  lines.add(dots);
  lines.userData.nd = { family, dimension, vertices, edges };
  lines.userData.dots = dots;
  writeEdges(lines, projectND(vertices, { time: 0 }));
  return lines;
}

/** Rebuild `object` as the same family at a new dimension (1 line, 2 flat, 3 solid, 4/5 a rotating projection). */
function setDimension(object, dimension) {
  const dim = clampDimension(dimension);
  const family = object.userData.family ?? FAMILY_FOR_SHAPE[object.name] ?? "cube";
  detachCloud(object);
  for (const part of [...object.children]) object.remove(part);
  object.add(buildPolytopeChild(family, dim));
  object.name = family;
  Object.assign(object.userData, { family, dimension: dim, dimLabel: dimensionName(dim), explode: 0, explodeTarget: 0 });
  holoTools.syncLook(object);
}

function addDimensioned(family, dimension) {
  const dim = clampDimension(dimension);
  const group = new THREE.Group();
  group.userData.family = family;
  group.add(buildPolytopeChild(family, dim));
  const object = addObject(group, family);
  Object.assign(object.userData, { family, dimension: dim, dimLabel: dimensionName(dim) });
  return object;
}

/** The 4D/5D forms turn: reproject their vertices each frame so the higher shape tumbles through our space. */
function updateDimensions(now) {
  const time = now / 1000;
  for (const object of objects) {
    if ((object.userData.dimension ?? 0) < 4) continue;
    object.traverse((node) => { if (node.userData.nd) writeEdges(node, projectND(node.userData.nd.vertices, { time })); });
  }
}

function drawDimLabels() {
  hudContext.font = "700 12px Segoe UI, system-ui, sans-serif";
  hudContext.fillStyle = `rgba(${ACCENT_RGB}, 0.95)`;
  for (const object of objects) {
    if (!object.userData.dimLabel) continue;
    const at = project(object.position);
    hudContext.fillText(object.userData.dimLabel, at.x + 16, at.y - 16);
  }
}

// While one hand holds a form, the other hand's raised fingers set its dimension: 1 a line, 2 flat, 3 solid, 4/5 the
// turning shadow of a 4D/5D shape. A fist (0) means the particle well, so it changes nothing.
const morphCount = createSteadyCount();

function updateMorph() {
  const hands = trackedHands();
  const lead = hands.find(([, pointer]) => pointer.grab && !pointer.grab.special && !pointer.grab.object.userData.pair);
  const tool = lead && hands.find(([key, pointer]) => key !== lead[0] && !pointer.grab && !pointer.pinching);
  if (!tool || holoTools.state.edit) { morphCount.reset(); return; }
  const fingers = morphCount.update(raisedFingers(tool[1].landmarks));
  const object = lead[1].grab.object;
  if (fingers !== null && fingers >= 1 && fingers <= 5 && object.userData.dimension !== fingers) setDimension(object, fingers);
}

// ---------- custom sigils: record your own mark and bind it to a shape (kept in this browser) ----------
const SIGIL_STORE = "nova-sigils";
let customSigils = loadCustomSigils();
const sigilRecorder = { armed: false, name: "", shape: "sphere" };

function loadCustomSigils() {
  try { const saved = JSON.parse(localStorage.getItem(SIGIL_STORE) || "[]"); return Array.isArray(saved) ? saved : []; }
  catch { return []; }  // private window or bad data: no custom sigils
}

function saveCustomSigils() {
  try { localStorage.setItem(SIGIL_STORE, JSON.stringify(customSigils)); } catch { /* private window: just this session */ }
}

function recordSigil(stroke) {
  const points = makeTemplate(stroke);
  if (!points) { setStatus("That mark was too small to record — draw it bigger."); return; }
  const name = sigilRecorder.name.trim() || `sigil ${customSigils.length + 1}`;
  customSigils = [...customSigils.filter((sigil) => sigil.name !== name), { name, action: { shape: sigilRecorder.shape }, points }];
  saveCustomSigils();
  sigilRecorder.armed = false;
  renderSigilList();
  setStatus(`Saved the sigil "${name}" → ${sigilRecorder.shape}. Draw it and make a fist to cast.`);
}

function deleteSigil(name) {
  customSigils = customSigils.filter((sigil) => sigil.name !== name);
  saveCustomSigils();
  renderSigilList();
}

function renderSigilList() {
  const list = document.getElementById("sigil-list");
  if (!list) return;
  list.textContent = "";
  for (const sigil of customSigils) {
    const item = document.createElement("li");
    const label = document.createElement("span");
    label.textContent = `${sigil.name} → ${sigil.action?.shape ?? "shape"}`;
    const remove = document.createElement("button");
    remove.textContent = "✕";
    remove.title = `Forget "${sigil.name}"`;
    remove.addEventListener("click", () => deleteSigil(sigil.name));
    item.append(label, remove);
    list.append(item);
  }
  const state = document.getElementById("sigil-state");
  if (state) state.textContent = sigilRecorder.armed ? "Draw your mark…" : `${customSigils.length} saved`;
}

function setupSigilPanel() {
  const panel = document.getElementById("sigils-panel");
  const name = document.getElementById("sigil-name");
  const shape = document.getElementById("sigil-shape");
  const record = document.getElementById("sigil-record");
  if (!panel || !name || !shape || !record) return;
  document.getElementById("sigils-button").addEventListener("click", () => {
    panel.hidden = !panel.hidden;
    if (!panel.hidden && !pen.on) setPen(true);  // you record by drawing, so the pen has to be on
    renderSigilList();
  });
  name.addEventListener("input", () => { sigilRecorder.name = name.value; });
  shape.addEventListener("change", () => { sigilRecorder.shape = shape.value; });
  record.addEventListener("click", () => {
    sigilRecorder.armed = !sigilRecorder.armed;
    sigilRecorder.name = name.value;
    sigilRecorder.shape = shape.value;
    record.classList.toggle("on", sigilRecorder.armed);
    setStatus(sigilRecorder.armed ? "Recording: draw your mark once as one stroke." : "Recording off.");
    renderSigilList();
  });
  renderSigilList();
}

// ---------- mouse fallback ----------
const mouse = { point: { x: 0, y: 0 }, pinching: false, palm: 1, roll: 0, grab: null };
pointers.set("mouse", mouse);
renderer.domElement.addEventListener("pointerdown", (event) => {
  mouse.point = { x: event.clientX, y: event.clientY };
  if (clickOrb(mouse.point) || clickPalmMenu(mouse.point)) return;
  mouse.pinching = true;
  if (pen.on) ink.begin("mouse", mouse.point);
  else startGrab(mouse);
});
addEventListener("pointermove", (event) => {
  mouse.point = { x: event.clientX, y: event.clientY };
  ink.extend("mouse", mouse.point);  // only while the mouse is writing
});
addEventListener("pointerup", () => {
  if (!mouse.pinching) return;
  if (ink.drawing("mouse")) { mouse.pinching = false; penUp("mouse"); return; }
  applyGrabs();  // a fling and its release can land between two frames: follow the pointer first, or a throw reads as still
  mouse.pinching = false;
  endGrab(mouse);
});
renderer.domElement.addEventListener("wheel", (event) => {
  const target = mouse.grab?.object ?? focus;
  if (target) target.scale.setScalar(THREE.MathUtils.clamp(target.scale.x * Math.exp(-event.deltaY * 0.001), 0.2, 6));
}, { passive: true });

// ---------- tracking ----------
let handLandmarker = null;
let faceLandmarker = null;
let objectDetector = null;
let detectObjects = true;
const objectTracker = createObjectTracker();
let shownObjects = [];
let face = null;       // the nearest face, in screen points
let faces = [];        // every face (up to two), in screen points
let faceWidth = 0;     // the nearest face's width as a share of the screen: how close you are
let head = { x: 0, y: 0 };

async function createLandmarker(Task, options, cpuOnly = false) {
  const vision = await FilesetResolver.forVisionTasks("./vendor/mediapipe/wasm");
  if (cpuOnly) return Task.createFromOptions(vision, { ...options, baseOptions: { ...options.baseOptions, delegate: "CPU" } });
  try {
    return await Task.createFromOptions(vision, { ...options, baseOptions: { ...options.baseOptions, delegate: "GPU" } });
  } catch {
    return await Task.createFromOptions(vision, { ...options, baseOptions: { ...options.baseOptions, delegate: "CPU" } });
  }
}

function stopCamera() {
  video.srcObject?.getTracks?.().forEach((track) => track.stop());
  video.srcObject = null;
}

// The camera error is a panel in the middle of the screen, not just the small status line at the
// bottom: when the camera fails, that is the whole point of this page, and the fix belongs next to it.
function showCameraError(problem) {
  const panel = document.getElementById("camera-error");
  if (!problem) { panel.hidden = true; return; }
  document.getElementById("camera-error-title").textContent = problem.title;
  document.getElementById("camera-error-detail").textContent = problem.detail;
  panel.hidden = false;
}

async function startTracking() {
  showCameraError(null);
  stopCamera(); // a retry must not leave the old stream holding the camera
  setStatus("Starting camera…");
  let camera;
  try {
    // A camera that is briefly busy (Nova's gesture reader letting go, another app holding it) is retried, not given up on.
    camera = await requestCamera(video, (constraints) => navigator.mediaDevices.getUserMedia(constraints));
  } catch (error) {
    const problem = describeCameraError(error);
    setStatus(`Camera unavailable (${error?.name || "unknown"}).`);
    showCameraError(problem);
    window.creative.trackingError = error?.name || String(error);
    return;
  }
  setStatus(`Camera ${camera.width}×${camera.height} · Loading hand and face tracking…`);
  try {
    // A higher tracking bar than the default keeps landmarks steady; detection stays quick to find a hand.
    [handLandmarker, faceLandmarker] = await Promise.all([
      createLandmarker(HandLandmarker, { baseOptions: { modelAssetPath: "./vendor/models/hand_landmarker.task" }, runningMode: "VIDEO",
        numHands: 2, minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.5, minTrackingConfidence: 0.6 }),
      createLandmarker(FaceLandmarker, { baseOptions: { modelAssetPath: "./vendor/models/face_landmarker.task" }, runningMode: "VIDEO", numFaces: 2 }),
    ]);
    // Objects you hold up (80 everyday kinds); people are left out, you're always in the picture.
    objectDetector = await createLandmarker(ObjectDetector, { baseOptions: { modelAssetPath: "./vendor/models/efficientdet_lite0.tflite" },
      runningMode: "VIDEO", scoreThreshold: 0.4, maxResults: 5, categoryDenylist: ["person"] }, true).catch(() => null);
    // CPU: on some GPUs the detector's GPU path silently finds nothing; it is small and runs every other frame.
    window.creative.tracking = true;
  } catch (error) {
    setStatus(`Tracking failed to load: ${error.message}. The mouse still works.`);
    window.creative.trackingError = String(error.message);
  }
}

let lastVideoTime = -1;
let frameCount = 0;

function track(now, dt) {
  if (!handLandmarker || video.readyState < 2 || video.currentTime === lastVideoTime) return;
  lastVideoTime = video.currentTime;
  const videoSize = { width: video.videoWidth, height: video.videoHeight };
  const result = handLandmarker.detectForVideo(video, now);
  const seen = new Set(["mouse"]);
  result.landmarks.forEach((raw, index) => {
    let key = result.handedness[index]?.[0]?.categoryName ?? `hand${index}`;
    if (seen.has(key)) key = `${key}${index}`; // both hands taken for the same side: still two hands
    seen.add(key);
    const pointer = pointers.get(key) ?? { pinching: false, grab: null, filter: createHandFilter(), pinch: createPinch() };
    pointer.landmarks = pointer.filter(raw, now / 1000);
    pointer.screen = pointer.landmarks.map((point) => videoToScreen(point, videoSize, view));
    pointer.point = videoToScreen(pinchPoint(pointer.landmarks), videoSize, view);
    pointer.palm = palmSize(pointer.landmarks);
    pointer.roll = rollAngle(pointer.screen);
    const change = pointer.pinch.update(pointer.landmarks, now / 1000);
    pointer.pinching = change.pinching;
    pointers.set(key, pointer);
    // While Hand Music is on, a pinch plays notes instead of grabbing holograms; with the pen on, it writes.
    if (pen.on) {
      if (pointer.pinching) {
        if (ink.drawing(key)) ink.extend(key, pointer.point); else ink.begin(key, pointer.point);
      } else if (ink.drawing(key)) penUp(key);
    } else if (!handMusic.on) {
      const pickingFromMenu = holoAr.menu.open && holoAr.menu.hand === key;  // its pinch picks ANCHOR, not a hologram
      if (change.started && !pickingFromMenu) startGrab(pointer);
      if (change.ended) endGrab(pointer);
      swipeToSpin(pointer, dt);
    }
  });
  for (const [key, pointer] of pointers) {
    if (seen.has(key)) continue;
    // A hand that drops out of tracking keeps what it holds for a moment, frozen where it was last seen.
    pointer.pinching = pointer.pinch.update(null, now / 1000).pinching;
    if (pointer.pinching) continue;
    penUp(key); endGrab(pointer); pointers.delete(key);  // hand left the picture
  }
  if (objectDetector && detectObjects && frameCount % 2 === 1) trackObjects(now, videoSize);
  if (faceLandmarker && frameCount++ % 3 === 0) {
    const found = faceLandmarker.detectForVideo(video, now).faceLandmarks;
    const width = (points) => Math.max(...points.map((point) => point.x)) - Math.min(...points.map((point) => point.x));
    const nearest = [...found].sort((a, b) => width(b) - width(a))[0]; // with two faces, the closer one leads
    faces = found.map((points) => points.map((point) => videoToScreen(point, videoSize, view)));
    face = nearest ? nearest.map((point) => videoToScreen(point, videoSize, view)) : null;
    faceWidth = face ? width(face) / view.width : 0;
    if (nearest) {
      const nose = nearest[NOSE_TIP];
      head = { x: head.x + ((0.5 - nose.x) - head.x) * 0.3, y: head.y + ((nose.y - 0.5) - head.y) * 0.3 };
    }
  }
  watchPeaceSign(now);
}

// ---------- Hand Music: play music with your hands ----------
//
// The logic lives in handmusic.js (zones, gesture mapping) and handmusic-audio.js (the synth),
// both adapted from the patterns in ewanqian/performable-music's hand-osc-lab. The input here is
// Nova's own webcam tracking (MediaPipe, 21 landmarks), never the lab's headset input.
// Sound goes to the default output — the same speaker Nova's voice uses.
const handMusic = {
  on: false, synth: new HandMusicSynth(),
  zones: createZoneEngine(), instrument: createHandMusicInstrument(),
  volume: (() => { try { return Math.min(100, Math.max(0, Number(localStorage.getItem("nova-handmusic-volume")) || 50)); } catch { return 50; } })(),
  lastParams: null,
};

async function setHandMusic(on) {
  const button = document.getElementById("handmusic-button");
  const panel = document.getElementById("handmusic-panel");
  const stateLine = document.getElementById("handmusic-state");
  if (on === handMusic.on) return;
  if (on) {
    try {
      await handMusic.synth.start();
    } catch (error) {
      setStatus(`Hand Music: audio failed to start (${error.message}).`);
      return;
    }
    handMusic.synth.setVolume(handMusic.volume / 100);
    handMusic.zones.reset(); handMusic.instrument.reset();
    for (const pointer of pointers.values()) endGrab(pointer); // the pinch plays notes now, it doesn't hold holograms
    handMusic.on = true;
    button.classList.add("on"); panel.hidden = false;
    stateLine.textContent = "Listening — pinch to play";
    setStatus("Hand Music on: pinch to play a note, move your index fingertip into a glowing circle to ring it.");
  } else {
    handMusic.on = false;
    handMusic.synth.panic(); // stop everything now: no drone may survive the mode being off
    handMusic.zones.reset(); handMusic.instrument.reset();
    button.classList.remove("on"); panel.hidden = true;
    stateLine.textContent = "Off";
    setStatus("Hand Music off.");
  }
}

/** Feed the tracked hands into the music logic, once per frame. Called from frame(). */
function updateHandMusic(now) {
  if (!handMusic.on) return;
  const aspect = view.width / Math.max(1, view.height);
  let left = null, right = null;
  for (const [key, pointer] of pointers) {
    if (key === "mouse" || !pointer.landmarks || !pointer.screen) continue;
    if (key.startsWith("Left") && !left) left = pointer;
    else if (key.startsWith("Right") && !right) right = pointer;
    else if (!left) left = pointer;
    else if (!right) right = pointer;
  }
  const zoneEvents = [];
  for (const [pointer, side] of [[left, "left"], [right, "right"]]) {
    // A missing hand is fed as null on purpose: the zone engine needs the null to report
    // TRACKING_LOST after its loss window. Skipping the side would leave a zone the vanished
    // hand was inside stuck "inside" forever, with no EXIT ever firing.
    const tip = pointer?.screen?.[8];
    zoneEvents.push(...handMusic.zones.update(side,
      tip ? { x: tip.x / view.width, y: tip.y / view.height } : null, now, aspect));
  }
  const { params, events } = handMusic.instrument.update({ left: left?.landmarks ?? null, right: right?.landmarks ?? null, zoneEvents, now });
  handMusic.lastParams = params;
  let lost = false;
  for (const event of events) {
    if (event.type === "ZONE_ENTER") handMusic.synth.triggerZone(event.zone);
    else if (event.type === "ZONE_LOST") lost = true; // hand vanished: fade, never invent a note-off
    else if (event.type === "TIMBRE_CHANGE") document.getElementById("handmusic-voice").value = String(event.value);
  }
  if (lost || !left && !right) handMusic.synth.release();
  handMusic.synth.update(params, now);
  const stateLine = document.getElementById("handmusic-state");
  stateLine.textContent = params.gate ? `Playing · ${VOICES[params.timbre].name}` : `Listening · ${VOICES[params.timbre].name}`;
}

function drawHandMusicZones() {
  if (!handMusic.on) return;
  const aspect = view.width / Math.max(1, view.height);
  for (const zone of handMusic.zones.zones) {
    const cx = zone.cx * view.width, cy = zone.cy * view.height, r = zone.r * view.height;
    const inside = handMusic.zones.isInside("left", zone.id) || handMusic.zones.isInside("right", zone.id);
    hudContext.beginPath();
    hudContext.arc(cx, cy, r, 0, Math.PI * 2);
    hudContext.strokeStyle = inside ? `rgba(${ACCENT_RGB}, 0.95)` : `rgba(${ACCENT_RGB}, 0.45)`;
    hudContext.lineWidth = inside ? 3 : 1.5;
    hudContext.stroke();
    hudContext.fillStyle = inside ? `rgba(${ACCENT_RGB}, 0.18)` : `rgba(${ACCENT_RGB}, 0.05)`;
    hudContext.fill();
    hudContext.fillStyle = `rgba(${ACCENT_RGB}, 0.9)`;
    hudContext.font = "600 11px Segoe UI, system-ui, sans-serif";
    hudContext.textAlign = "center";
    hudContext.fillText(`${zone.id} · ${zone.name}`, cx, cy - r - 8);
    hudContext.textAlign = "left";
  }
  if (handMusic.lastParams) {
    const p = handMusic.lastParams;
    hudContext.fillStyle = `rgba(${ACCENT_RGB}, 0.85)`;
    hudContext.font = "600 11px Segoe UI, system-ui, sans-serif";
    hudContext.fillText(`cutoff ${(p.cutoff * 100) | 0}% · resonance ${(p.resonance * 100) | 0}% · spread ${(p.spread * 100) | 0}% · energy ${(p.energy * 100) | 0}%`,
      26, view.height - 48);
  }
}

function trackObjects(now, videoSize) {
  const detections = objectDetector.detectForVideo(video, now).detections.map((detection) => {
    const { originX, originY, width, height } = detection.boundingBox;
    const a = videoToScreen({ x: originX / videoSize.width, y: originY / videoSize.height }, videoSize, view);
    const b = videoToScreen({ x: (originX + width) / videoSize.width, y: (originY + height) / videoSize.height }, videoSize, view);
    const category = detection.categories[0];
    return { label: category.categoryName, score: category.score,
      box: { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), w: Math.abs(b.x - a.x), h: Math.abs(b.y - a.y) } };
  });
  shownObjects = objectTracker.update(detections, now / 1000);
}

/** An object is "held" when one of your hands is inside its box. */
function heldBy(box) {
  return [...pointers.entries()].some(([key, pointer]) => key !== "mouse" && pointer.screen
    && pointer.screen.some((point) => point.x > box.x && point.x < box.x + box.w && point.y > box.y && point.y < box.y + box.h));
}

let lastSeenReport = 0;
function reportSeen(now) {
  if (now - lastSeenReport < 1000) return;
  lastSeenReport = now;
  const names = shownObjects.map((item) => `${item.label}${heldBy(item.box) ? " (held)" : ""}`);
  fetch("/seen", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(names) }).catch(() => {});
}

// ---------- the control orb: touch it with a fingertip and controls open around it ----------
const CONTROLS = [
  { id: "volume_up", label: "VOL +", icon: "+", repeat: true },
  { id: "next", label: "NEXT", icon: "⏭" },
  { id: "play_pause", label: "PLAY / PAUSE", icon: "⏯" },
  { id: "exit", label: "EXIT", icon: "✕" },
  { id: "previous", label: "PREV", icon: "⏮" },
  { id: "volume_down", label: "VOL −", icon: "−", repeat: true },
  { id: "scan", label: "WHAT IS THIS", icon: "🔍" },
  { id: "photo", label: "PHOTO", icon: "📸" },
];
const orb = { x: 0, y: 0, size: 40, ring: 110, open: 0, openUntil: 0, hover: null, progress: 0, flash: null, flashAt: 0 };
const dwell = createDwell();

function layoutOrb() {
  // Bottom-left corner, above the status line, with room for the ring: the middle stays free for holograms.
  orb.size = Math.max(26, Math.min(44, Math.min(view.width, view.height) * 0.045));
  orb.ring = orb.size * 3.6; // eight controls need the room
  const reach = orb.ring + orb.size * 0.62 + 16;
  orb.x = 26 + reach;
  orb.y = view.height - 48 - reach;
  orb.buttons = ringPositions(orb, orb.ring, CONTROLS.length);
}

function fireControl(id) {
  orb.flash = id;
  orb.flashAt = performance.now();
  if (id === "exit") return exitCreative();
  if (id === "scan") return sendSnapshot(true);
  if (id === "photo") return startPhoto();
  fetch("/control", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: id }) }).catch(() => {});
}

// ---------- a photo of what you show, for Nova's vision model ----------
let scanLabel = null; // { text, box, at }: what the vision model said, shown next to the object

/** What you are showing: the object in your hand, else the biggest one, else around your hand, else the middle. */
function snapshotBox() {
  const held = shownObjects.find((item) => heldBy(item.box));
  const biggest = [...shownObjects].sort((a, b) => b.box.w * b.box.h - a.box.w * a.box.h)[0];
  const object = held ?? biggest;
  let box = object?.box;
  if (!box) {
    const hand = [...pointers.entries()].find(([key, pointer]) => key !== "mouse" && pointer.screen)?.[1];
    if (hand) {
      const xs = hand.screen.map((point) => point.x), ys = hand.screen.map((point) => point.y);
      const size = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) * 1.8;
      const cx = (Math.max(...xs) + Math.min(...xs)) / 2, cy = (Math.max(...ys) + Math.min(...ys)) / 2;
      box = { x: cx - size / 2, y: cy - size / 2, w: size, h: size };
    } else {
      box = { x: view.width * 0.25, y: view.height * 0.2, w: view.width * 0.5, h: view.height * 0.6 };
    }
  }
  const pad = 0.15, x = Math.max(0, box.x - box.w * pad), y = Math.max(0, box.y - box.h * pad);
  return { guess: object?.label ?? "", box: { x, y, w: Math.min(view.width - x, box.w * (1 + 2 * pad)), h: Math.min(view.height - y, box.h * (1 + 2 * pad)) } };
}

function sendSnapshot(ask) {
  if (video.readyState < 2 || !video.videoWidth) return;
  const { box, guess } = snapshotBox();
  const scale = Math.min(1, 384 / Math.max(box.w, box.h)); // enough to name a thing; smaller is much faster
  const canvas = Object.assign(document.createElement("canvas"), { width: Math.round(box.w * scale), height: Math.round(box.h * scale) });
  const context = canvas.getContext("2d");
  // The screen shows the camera mirrored; the photo is not, so writing on the object reads the right way round.
  const fit = Math.max(view.width / video.videoWidth, view.height / video.videoHeight);
  const shownWidth = video.videoWidth * fit, shownHeight = video.videoHeight * fit;
  const left = (view.width - shownWidth) / 2, top = (view.height - shownHeight) / 2;
  context.scale(scale, scale);
  context.translate(-(2 * left + shownWidth - box.x - box.w), -box.y);
  context.drawImage(video, left, top, shownWidth, shownHeight);
  if (ask) scanLabel = { text: "Looking…", box, at: performance.now() };
  fetch("/snapshot", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ image: canvas.toDataURL("image/jpeg", 0.85), guess, ask }) }).catch(() => {});
}

function drawScanLabel(now) {
  if (!scanLabel || now - scanLabel.at > 12000) return;
  const { x, y, w, h } = scanLabel.box;
  hudContext.setLineDash([6, 6]);
  hudContext.strokeStyle = "rgba(255, 236, 200, 0.8)";
  hudContext.lineWidth = 1.5;
  hudContext.strokeRect(x, y, w, h);
  hudContext.setLineDash([]);
  const text = `🔍 ${scanLabel.text}`;
  hudContext.font = "600 15px Segoe UI, system-ui, sans-serif";
  hudContext.textAlign = "left";
  hudContext.textBaseline = "top";
  // Below the object, or above it when it reaches the bottom (the status line lives there).
  const width = hudContext.measureText(text).width + 20, labelY = y + h + 46 < view.height - 50 ? y + h + 8 : Math.max(60, y - 38);
  hudContext.fillStyle = "rgba(6, 9, 12, 0.85)";
  hudContext.fillRect(x, labelY, width, 30);
  hudContext.strokeStyle = `rgba(${ACCENT_RGB}, 0.9)`;
  hudContext.strokeRect(x, labelY, width, 30);
  hudContext.fillStyle = "#ffecc8";
  hudContext.fillText(text, x + 10, labelY + 7);
}

function exitCreative() {
  if (window.parent !== window) window.parent.postMessage("alfred:close-creative", "*");
  else {
    // Its own window: Nova closes it (a page can't always close the window it was opened in).
    fetch("/control", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "exit" }) })
      .catch(() => {}).finally(() => window.close());
  }
}

/** The mouse can use the orb too: click the orb to open it, click a control to press it. */
function clickOrb(point) {
  if (Math.hypot(point.x - orb.x, point.y - orb.y) < orb.size) { orb.openUntil = performance.now() + 4000; return true; }
  if (!orb.open) return false;
  const index = orb.buttons.findIndex((button) => Math.hypot(point.x - button.x, point.y - button.y) < orb.size * 0.8);
  if (index < 0) return false;
  fireControl(CONTROLS[index].id);
  orb.openUntil = performance.now() + 4000;
  return true;
}

function updateOrb(now, dt) {
  // Index fingertips of open (not pinching) hands are the "touch" points.
  const tips = [...pointers.entries()].filter(([key, pointer]) => key !== "mouse" && pointer.screen && !pointer.pinching)
    .map(([, pointer]) => pointer.screen[8]);
  const near = (point, radius) => Math.hypot(point.x - orb.x, point.y - orb.y) < radius;
  if (tips.some((tip) => near(tip, orb.size * 1.2))) orb.openUntil = now + 2500;
  if (orb.open > 0.5 && tips.some((tip) => near(tip, orb.ring + orb.size))) orb.openUntil = Math.max(orb.openUntil, now + 1500);
  const target = now < orb.openUntil ? 1 : 0;
  orb.open += (target - orb.open) * Math.min(1, dt * 9);
  let hovered = null;
  if (orb.open > 0.8) {
    for (const tip of tips) {
      const index = orb.buttons.findIndex((button) => Math.hypot(tip.x - button.x, tip.y - button.y) < orb.size * 0.85);
      if (index >= 0) { hovered = CONTROLS[index]; break; }
    }
  }
  const { fire, progress } = dwell.update(hovered?.id ?? null, now / 1000, hovered?.repeat);
  orb.hover = hovered?.id ?? null;
  orb.progress = progress;
  if (fire) fireControl(fire);
}

function drawOrb(now) {
  const t = now / 1000, open = orb.open;
  const glow = hudContext.createRadialGradient(orb.x, orb.y, 0, orb.x, orb.y, orb.size * 2.2);
  glow.addColorStop(0, `rgba(${ACCENT_RGB}, ${0.28 + open * 0.2})`);
  glow.addColorStop(1, `rgba(${ACCENT_RGB}, 0)`);
  hudContext.fillStyle = glow;
  hudContext.fillRect(orb.x - orb.size * 2.2, orb.y - orb.size * 2.2, orb.size * 4.4, orb.size * 4.4);
  hudContext.lineWidth = 2;
  hudContext.strokeStyle = `rgba(${ACCENT_RGB}, 0.9)`;
  hudContext.beginPath();
  hudContext.arc(orb.x, orb.y, orb.size * (0.92 + Math.sin(t * 2.2) * 0.04), 0, Math.PI * 2);
  hudContext.stroke();
  hudContext.lineWidth = 1.2;
  for (let index = 0; index < 3; index++) { // orbiting arcs
    hudContext.beginPath();
    hudContext.arc(orb.x, orb.y, orb.size * (0.55 + index * 0.14), t * (1.4 - index * 0.5) + index, t * (1.4 - index * 0.5) + index + 2.4);
    hudContext.strokeStyle = `rgba(${ACCENT_RGB}, ${0.5 - index * 0.12})`;
    hudContext.stroke();
  }
  hudContext.textAlign = "center";
  hudContext.textBaseline = "middle";
  hudContext.font = "600 9px JetBrains Mono, Consolas, monospace";
  hudContext.fillStyle = `rgba(255, 236, 200, ${0.75 - open * 0.5})`;
  hudContext.fillText("TOUCH", orb.x, orb.y);
  if (open < 0.02) return;
  hudContext.beginPath(); // the ring the controls sit on
  hudContext.arc(orb.x, orb.y, orb.ring * open, 0, Math.PI * 2);
  hudContext.strokeStyle = `rgba(${ACCENT_RGB}, ${0.25 * open})`;
  hudContext.stroke();
  CONTROLS.forEach((control, index) => {
    const spot = orb.buttons[index];
    const x = orb.x + (spot.x - orb.x) * open, y = orb.y + (spot.y - orb.y) * open, radius = orb.size * 0.62;
    const hot = orb.hover === control.id, flashing = orb.flash === control.id && now - orb.flashAt < 300;
    hudContext.beginPath();
    hudContext.arc(x, y, radius, 0, Math.PI * 2);
    hudContext.fillStyle = flashing ? `rgba(${ACCENT_RGB}, 0.85)` : hot ? `rgba(${ACCENT_RGB}, 0.3)` : "rgba(6, 9, 12, 0.72)";
    hudContext.fill();
    hudContext.lineWidth = hot ? 2 : 1.2;
    hudContext.strokeStyle = control.id === "exit" ? `rgba(255, 110, 130, ${open})` : `rgba(${ACCENT_RGB}, ${open})`;
    hudContext.stroke();
    if (hot && orb.progress < 1) { // fills while you hold your finger there
      hudContext.beginPath();
      hudContext.arc(x, y, radius + 5, -Math.PI / 2, -Math.PI / 2 + orb.progress * Math.PI * 2);
      hudContext.lineWidth = 3;
      hudContext.strokeStyle = "rgba(255, 236, 200, 0.95)";
      hudContext.stroke();
    }
    hudContext.fillStyle = flashing ? "#000" : `rgba(255, 244, 226, ${open})`;
    hudContext.font = `600 ${Math.round(radius * 0.8)}px Segoe UI Symbol, Segoe UI, sans-serif`;
    hudContext.fillText(control.icon, x, y + 1);
    hudContext.font = "600 8.5px JetBrains Mono, Consolas, monospace";
    hudContext.fillStyle = `rgba(${ACCENT_RGB}, ${open})`;
    hudContext.fillText(control.label, x, y + radius + 11);
  });
}

function drawObjects(now) {
  for (const item of shownObjects) {
    const { x, y, w, h } = item.box, held = heldBy(item.box), corner = Math.min(22, w / 4, h / 4);
    hudContext.strokeStyle = held ? "rgba(255, 236, 200, 0.95)" : `rgba(${ACCENT_RGB}, 0.85)`;
    hudContext.lineWidth = held ? 2.5 : 1.8;
    for (const [cx, cy, dx, dy] of [[x, y, 1, 1], [x + w, y, -1, 1], [x, y + h, 1, -1], [x + w, y + h, -1, -1]]) {
      hudContext.beginPath();
      hudContext.moveTo(cx + dx * corner, cy);
      hudContext.lineTo(cx, cy);
      hudContext.lineTo(cx, cy + dy * corner);
      hudContext.stroke();
    }
    const scan = y + ((now / 1000 * 0.6 + item.id * 0.3) % 1) * h; // a scan line sweeping the object
    hudContext.fillStyle = `rgba(${ACCENT_RGB}, 0.18)`;
    hudContext.fillRect(x, scan, w, 2);
    const text = `${item.label.toUpperCase()} ${Math.round(item.score * 100)}%${held ? " · HELD" : ""}${item.age > 1.5 ? " · LOCKED" : ""}`;
    hudContext.font = "600 11px JetBrains Mono, Consolas, monospace";
    hudContext.textAlign = "left";
    hudContext.textBaseline = "bottom";
    const width = hudContext.measureText(text).width + 12;
    hudContext.fillStyle = "rgba(6, 9, 12, 0.75)";
    hudContext.fillRect(x, y - 20, width, 18);
    hudContext.fillStyle = held ? "#ffecc8" : `rgb(${ACCENT_RGB})`;
    hudContext.fillText(text, x + 6, y - 5);
  }
}

// Window 3D (default): the screen is a window and the holograms sit behind it, seen from where your eyes are.
// Off: the old orbit, the camera circling the holograms a little as your head moves.
let windowView = (() => { try { return localStorage.getItem("nova-window-3d") !== "off"; } catch { return true; } })();
const distanceBaseline = createDistanceBaseline();
let smoothedFaceWidth = 0;

function setWindowView(on) {
  windowView = on;
  try { localStorage.setItem("nova-window-3d", on ? "on" : "off"); } catch { /* private window: not remembered */ }
  const button = document.getElementById("window3d");
  button.classList.toggle("on", on);
  button.textContent = on ? "3D: Window" : "3D: Orbit";
  if (!on) camera.updateProjectionMatrix();  // back to the plain, centred frustum
}

function updateParallax() {
  if (!windowView) {
    camera.position.set(head.x * 4, -head.y * 3, 8);
    camera.lookAt(0, 0, 0);
    return;
  }
  if (faceWidth > 0) {
    distanceBaseline.add(faceWidth);
    smoothedFaceWidth = smoothedFaceWidth ? smoothedFaceWidth + (faceWidth - smoothedFaceWidth) * 0.15 : faceWidth;
  }
  const half = screenHalfSize(camera.fov, camera.aspect);
  const eye = eyeFromHead(head, smoothedFaceWidth, distanceBaseline.value, half);
  const frustum = windowFrustum(eye, half, camera.near);
  camera.position.set(eye.x, eye.y, eye.z);
  camera.rotation.set(0, 0, 0);  // straight through the screen: the frustum leans, not the camera
  camera.updateMatrixWorld();
  camera.projectionMatrix.makePerspective(frustum.left, frustum.right, frustum.top, frustum.bottom, camera.near, camera.far);
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
}

// ---------- Iris's holo AR: holograms standing on your palm or an object, your hand in front of them, the palm menu ----------
const occluder = document.getElementById("occlude");
const occluderContext = occluder.getContext("2d");
const ANCHOR_DEPTH = 0.6;  // anchored holograms sit just behind the screen plane, where your hand appears to be
const ADD_ORDER = ["cube", "sphere", "torus", "cone", "cylinder", "reactor"];
const holoAr = { anchor: null, hand: null, object: null, menu: { open: false, hand: null, center: null, items: [], hover: null,
  thumb: null, charge: null, flash: null, flashAt: 0, layer: "root", layerAt: 0, hold: null, holdProgress: 0 },
  occlusion: (() => { try { return localStorage.getItem("nova-hand-occlusion") !== "off"; } catch { return true; } })() };
const palmHold = createPalmHold();
const touchPicker = createTouchPicker();
const MENU_HOLD_FRAMES = 20;      // ~0.7 s to open the shape tab by holding ADD
const CLEAR_HOLD_FRAMES = 34;     // a longer, deliberate hold on UNDO to wipe everything (the ring is the warning)
const MENU_IDLE_MS = 4000;        // a tab falls back to the root after this long untouched

/** "palm", "object" or null: the focused hologram stands on your open palm, above an object you show, or is free. */
function setAnchor(mode) {
  holoAr.anchor = mode && focus ? mode : null;
  holoAr.object = holoAr.anchor ? focus : null;
  holoAr.hand = null;
  if (holoAr.object) holoAr.object.userData.spin = 0;
  const button = document.getElementById("anchor");
  button.classList.toggle("on", Boolean(holoAr.anchor));
  button.textContent = `Anchor: ${holoAr.anchor === "palm" ? "Palm" : holoAr.anchor === "object" ? "Object" : "Off"}`;
}

function setOcclusion(on) {
  holoAr.occlusion = on;
  try { localStorage.setItem("nova-hand-occlusion", on ? "on" : "off"); } catch { /* private window */ }
  document.getElementById("occlusion").classList.toggle("on", on);
  if (!on) occluderContext.clearRect(0, 0, view.width, view.height);
}

const trackedHands = () => [...pointers.entries()].filter(([key, pointer]) => key !== "mouse" && pointer.screen);

function anchorTarget() {
  if (holoAr.anchor === "palm") {
    const hands = trackedHands();
    const hand = hands.find(([key]) => key === holoAr.hand) ?? hands.find(([, pointer]) => isOpenPalm(pointer.landmarks)) ?? hands[0];
    if (!hand) return null;
    holoAr.hand = hand[0];
    return palmAnchor(hand[1].screen);
  }
  const shown = shownObjects.find((item) => item.label !== "person") ?? null;
  return shown ? objectAnchor(shown.box) : null;
}

function updateAnchor(dt) {
  const object = holoAr.object;
  if (!holoAr.anchor) return;
  if (!object || !objects.includes(object)) { setAnchor(null); return; }
  if ([...pointers.values()].some((pointer) => pointer.grab?.object === object)) { setAnchor(null); return; }  // pinched off
  const target = anchorTarget();
  if (!target) return;
  const ease = (rate) => Math.min(1, dt * rate);
  object.position.lerp(screenToWorld(target, ANCHOR_DEPTH), ease(14));
  const size = THREE.MathUtils.clamp(target.size / (view.height * 0.11), 0.25, 3);
  object.scale.setScalar(object.scale.x + (size - object.scale.x) * ease(8));
  object.rotation.z += (-target.tilt - object.rotation.z) * ease(8);  // screen angles run clockwise, three.js the other way
  object.rotation.y += dt * 0.8;                                      // it turns slowly while it stands there
}

/** Paint each hand's silhouette, then fill it with the camera picture: the hand now sits over the holograms. The hand
 * holding an anchored hologram, and a hand that is pinching one, are left out (the hologram is in front of those). */
function drawOcclusion() {
  occluderContext.clearRect(0, 0, view.width, view.height);
  if (!holoAr.occlusion || !objects.length) return;
  const hands = trackedHands().filter(([key, pointer]) => !pointer.grab && !(holoAr.anchor === "palm" && key === holoAr.hand));
  const usingLens = lens !== "normal";
  if (!hands.length || (!usingLens && video.readyState < 2)) return;
  const context = occluderContext;
  context.save();
  context.lineCap = context.lineJoin = "round";
  context.strokeStyle = context.fillStyle = "#fff";
  for (const [, pointer] of hands) {
    const { bones, palm, width } = handSilhouette(pointer.screen);
    context.lineWidth = width;
    context.beginPath();
    for (const [from, to] of bones) { context.moveTo(from.x, from.y); context.lineTo(to.x, to.y); }
    context.stroke();
    context.beginPath();
    palm.forEach((point, index) => (index ? context.lineTo(point.x, point.y) : context.moveTo(point.x, point.y)));
    context.closePath();
    context.fill();
  }
  context.globalCompositeOperation = "source-in";
  if (usingLens) context.drawImage(lensCanvas, 0, 0, view.width, view.height);
  else {  // the camera picture exactly as #camera shows it: cover-fitted, centred and mirrored
    const scale = Math.max(view.width / video.videoWidth, view.height / video.videoHeight);
    const width = video.videoWidth * scale, height = video.videoHeight * scale;
    context.translate(view.width, 0);
    context.scale(-1, 1);
    context.drawImage(video, (view.width - width) / 2, (view.height - height) / 2, width, height);
  }
  context.restore();
}

// Where an item's label sits: just past its fingertip, along the finger.
function fingerLabelSpot(screen, tip) {
  const end = screen[tip], knuckle = screen[tip - 3];
  const length = Math.max(1, Math.hypot(end.x - knuckle.x, end.y - knuckle.y));
  return { x: end.x + ((end.x - knuckle.x) / length) * 34, y: end.y + ((end.y - knuckle.y) / length) * 34 };
}

// Hold an open palm still and the menu appears on its fingers; touch the thumb to a finger to pick that finger's item.
// The menu stays with that hand while it is in view (touching fingers is no longer an open palm); a fist closes it.
function updatePalmMenu(now) {
  const menu = holoAr.menu, t = now / 1000;
  const hands = trackedHands().filter(([, pointer]) => pointer.landmarks);
  const owner = menu.open ? hands.find(([key]) => key === menu.hand) : null;
  const open = owner ? (isFist(owner[1].landmarks) ? null : owner)
    : hands.find(([key, pointer]) => !pointer.pinching && !pointer.grab && isOpenPalm(pointer.landmarks)
      && !(holoAr.anchor === "palm" && key === holoAr.hand));  // the palm holding a hologram doesn't open the menu
  const state = palmHold.update(open ? palmCenter(open[1].screen) : null, t);
  const wasOpen = menu.open;
  menu.open = state.open;
  menu.center = state.center;
  menu.hand = state.open ? open?.[0] ?? menu.hand : null;
  menu.charge = !state.open && open && state.progress > 0.15 ? { center: palmCenter(open[1].screen), progress: state.progress } : null;
  if (menu.open && !wasOpen) { menu.layer = "root"; menu.layerAt = now; }  // a fresh open always starts on the root tab
  menu.items = [];
  menu.hover = null;
  menu.thumb = null;
  menu.hold = null;
  menu.holdProgress = 0;
  if (!menu.open || !open) { touchPicker.update(null); return; }
  if (menu.layer !== "root" && now - menu.layerAt > MENU_IDLE_MS) menu.layer = "root";  // a tab left untouched falls back
  const screen = open[1].screen, items = PALM_MENUS[menu.layer];
  menu.items = items.map((item) => ({ ...item, ...fingerLabelSpot(screen, item.finger) }));
  menu.thumb = screen[4];
  menu.hover = touchedItem(open[1].landmarks, items);
  if (menu.hover) menu.layerAt = now;  // touching a finger keeps the tab awake
  const item = items.find((candidate) => candidate.id === menu.hover);
  const holdFrames = item?.hold === "clear" ? CLEAR_HOLD_FRAMES : item?.hold ? MENU_HOLD_FRAMES : Infinity;
  const { event, progress } = touchPicker.update(menu.hover, holdFrames);
  menu.hold = item?.hold && progress > 0 ? { id: menu.hover, kind: item.hold } : null;
  menu.holdProgress = progress;
  if (event) firePalmMenu(event.id, event.type, now);
}

// id: the item picked; type: "tap" (quick touch) or "hold" (thumb rested on it). The root's ADD and UNDO do one thing
// tapped and another held; CONTROL and ADD open their tabs; a tab returns to the root after a pick or when left idle.
function firePalmMenu(id, type, now) {
  const menu = holoAr.menu;
  menu.flash = id;
  menu.flashAt = now;
  menu.layerAt = now;
  if (id === "control") menu.layer = "control";
  else if (id === "add") {
    if (type === "hold") menu.layer = "add";
    else { if (gestureCreation.take(now)) addShape(ADD_ORDER[objects.length % ADD_ORDER.length]); menu.layer = "root"; }
  }
  else if (id === "pen") setPen(!pen.on);
  else if (id === "undo") { if (type === "hold") clearAll(); else undoLast(); }
  else if (id === "anchor") { setAnchor(holoAr.anchor ? null : "palm"); menu.layer = "root"; }
  else if (id === "spin") { if (focus) focus.userData.spin = 6; menu.layer = "root"; }
  else if (id === "window") { setWindowView(!windowView); menu.layer = "root"; }
  else if (id === "back") menu.layer = "root";
  else if (SHAPES[id]) { addShape(id); menu.layer = "root"; }  // a shape picked from the add tab
}

function clickPalmMenu(point) {
  const item = holoAr.menu.items.find((candidate) => Math.hypot(point.x - candidate.x, point.y - candidate.y) < 40);
  if (item) firePalmMenu(item.id, "tap", performance.now());
  return Boolean(item);
}

function drawPalmMenu(now) {
  const menu = holoAr.menu, context = hudContext;
  context.lineWidth = 3;
  if (menu.charge) {  // the menu filling up while you hold the palm still
    context.strokeStyle = `rgba(${ACCENT_RGB}, 0.85)`;
    context.beginPath();
    context.arc(menu.charge.center.x, menu.charge.center.y, 48, -Math.PI / 2, -Math.PI / 2 + menu.charge.progress * Math.PI * 2);
    context.stroke();
  }
  if (holoAr.anchor === "palm" && holoAr.hand && pointers.get(holoAr.hand)?.screen) {  // the pad the hologram stands on
    const pad = palmCenter(pointers.get(holoAr.hand).screen);
    context.strokeStyle = `rgba(${ACCENT_RGB}, ${0.5 + 0.3 * Math.sin(now / 200)})`;
    context.beginPath(); context.ellipse(pad.x, pad.y, 46, 16, 0, 0, Math.PI * 2); context.stroke();
  }
  if (!menu.open) return;
  context.font = "600 9px JetBrains Mono, Consolas, monospace";
  context.textAlign = "center";
  for (const item of menu.items) {
    const hot = menu.hover === item.id, flashed = menu.flash === item.id && now - menu.flashAt < 500;
    const active = (item.id === "anchor" && holoAr.anchor) || (item.id === "window" && windowView);
    if (hot && menu.thumb) {  // the thumb's touch, drawn as a short bright link
      context.strokeStyle = `rgba(${ACCENT_RGB}, 0.9)`; context.lineWidth = 2;
      context.beginPath(); context.moveTo(menu.thumb.x, menu.thumb.y); context.lineTo(item.x, item.y); context.stroke();
    }
    context.fillStyle = flashed ? `rgba(${ACCENT_RGB}, 0.95)` : hot ? `rgba(${ACCENT_RGB}, 0.5)` : "rgba(0, 0, 0, 0.6)";
    context.strokeStyle = `rgba(${ACCENT_RGB}, ${active ? 1 : 0.7})`;
    context.lineWidth = active ? 3 : 1.5;
    context.beginPath(); context.arc(item.x, item.y, 24, 0, Math.PI * 2); context.fill(); context.stroke();
    context.fillStyle = flashed ? "#05080a" : "#e9eef2";
    context.fillText(item.label, item.x, item.y + 3);
    if (menu.hold && menu.hold.id === item.id) {  // the hold filling up: a warning ring, red when it will clear everything
      const clearing = menu.hold.kind === "clear", ring = clearing ? "255, 80, 90" : ACCENT_RGB;
      context.strokeStyle = `rgba(${ring}, 0.95)`; context.lineWidth = 4;
      context.beginPath();
      context.arc(item.x, item.y, 30, -Math.PI / 2, -Math.PI / 2 + menu.holdProgress * Math.PI * 2);
      context.stroke();
      context.fillStyle = `rgba(${ring}, 0.95)`;
      context.fillText(clearing ? "HOLD: CLEAR ALL" : "HOLD: SHAPES", item.x, item.y - 36);
    }
  }
  if (menu.layer !== "root" && menu.center) {  // which tab you are in, over the palm
    context.fillStyle = `rgba(${ACCENT_RGB}, 0.9)`;
    context.font = "700 11px JetBrains Mono, Consolas, monospace";
    context.fillText(menu.layer === "add" ? "ADD SHAPE" : "CONTROL", menu.center.x, menu.center.y);
  }
  context.textAlign = "start";
}

// ---------- lenses, photo booth and kiss cam (camera ideas from github.com/tigrisli/curious-machines) ----------
const lensRenderer = createLensRenderer(lensCanvas, ACCENT_RGB);
lensRenderer.setName(new URLSearchParams(location.hash.slice(1)).get("name") ?? "");
let lens = "normal";
let kissCamOn = false;
const kissCam = createKissCam();
let kiss = { hearts: false, progress: 0 };
// A held ✌ is also what opens creative mode (webcam gestures): the photo sign only counts after a moment.
const photo = { countdownFrom: 0, flashAt: 0, saved: "", count: 0, peaceSince: 0, quietUntil: performance.now() + 6000 };
const flash = document.getElementById("flash");
const shot = document.getElementById("shot");
let shotTimer = 0;

function setLens(name) {
  if (!LENSES.includes(name)) return;
  lens = name;
  lensRenderer.reset();
  document.body.classList.toggle("lensed", lens !== "normal");
  const button = document.getElementById("lens-button");
  button.textContent = `Lens: ${LENS_NAMES[lens]}`;
  button.classList.toggle("on", lens !== "normal");
}

function setKissCam(on) {
  kissCamOn = on;
  document.getElementById("kisscam").classList.toggle("on", on);
}

/** 3-2-1, then the photo. Again while counting does nothing. */
function startPhoto() {
  if (!photo.countdownFrom) photo.countdownFrom = performance.now();
}

function updatePhoto(now) {
  if (!photo.countdownFrom || now - photo.countdownFrom < 3000) return;
  if (video.readyState < 2 || !video.videoWidth) {
    if (now - photo.countdownFrom > 12000) { photo.countdownFrom = 0; setStatus("No camera picture to take a photo of."); }
    return; // the camera is still starting: wait for it
  }
  photo.countdownFrom = 0;
  takePhoto();
}

/** What you see, without Nova's dimming and HUD: the lens or the plain mirror, with the holograms on top. */
function takePhoto() {
  const scale = Math.min(1, 1600 / Math.max(view.width, view.height));
  const canvas = Object.assign(document.createElement("canvas"), { width: Math.round(view.width * scale), height: Math.round(view.height * scale) });
  const context = canvas.getContext("2d");
  if (lens !== "normal") {
    context.drawImage(lensCanvas, 0, 0, canvas.width, canvas.height);
  } else {
    const fit = Math.max(canvas.width / video.videoWidth, canvas.height / video.videoHeight);
    const width = video.videoWidth * fit, height = video.videoHeight * fit;
    context.setTransform(-1, 0, 0, 1, canvas.width, 0);
    context.drawImage(video, (canvas.width - width) / 2, (canvas.height - height) / 2, width, height);
    context.setTransform(1, 0, 0, 1, 0, 0);
  }
  renderer.render(scene, camera); // in the same task, so the 3D canvas still holds this frame
  context.drawImage(renderer.domElement, 0, 0, canvas.width, canvas.height);
  context.font = `600 ${Math.round(12 * scale + 4)}px "JetBrains Mono", Consolas, monospace`;
  context.fillStyle = `rgba(${ACCENT_RGB}, 0.85)`;
  context.fillText(`NOVA · ${new Date().toLocaleString()}`, 14, canvas.height - 14);
  photo.flashAt = performance.now();
  flash.style.transition = "none";
  flash.style.opacity = "0.85";
  requestAnimationFrame(() => { flash.style.transition = "opacity 0.5s ease-out"; flash.style.opacity = "0"; });
  const image = canvas.toDataURL("image/jpeg", 0.92);
  showShot(image, "SAVING…");
  fetch("/photo", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ image, lens }) })
    .then((response) => (response.ok ? response.json() : Promise.reject(new Error(String(response.status)))))
    .then(({ saved }) => { photo.saved = saved; photo.count += 1; showShot(image, `Saved · Pictures\\Nova\\${saved}`); })
    .catch(() => showShot(image, "COULDN'T SAVE THE PHOTO"));
}

function showShot(image, caption) {
  shot.querySelector("img").src = image;
  shot.querySelector("span").textContent = caption;
  shot.classList.add("show");
  clearTimeout(shotTimer);
  shotTimer = setTimeout(() => shot.classList.remove("show"), 4500);
}

/** Hold up a peace sign for a moment: a photo (once per hold, then a short pause). */
function watchPeaceSign(now) {
  const peace = [...pointers.entries()].some(([key, pointer]) => key !== "mouse" && pointer.landmarks && !pointer.grab
    && isPeaceSign(pointer.landmarks));
  if (!peace || now < photo.quietUntil) { photo.peaceSince = 0; return; }
  photo.peaceSince ||= now;
  if (now - photo.peaceSince > 700) {
    photo.peaceSince = 0;
    photo.quietUntil = now + 6000;
    startPhoto();
  }
}

function updateKissCam(now) {
  if (!kissCamOn) { kiss = { hearts: false, progress: 0 }; return; }
  kiss = kissCam.update(faces.length, now / 1000);
  if (kiss.shoot) startPhoto();
}

function heartPath(x, y, size) {
  hudContext.beginPath();
  hudContext.moveTo(x, y + size * 0.35);
  hudContext.bezierCurveTo(x - size * 1.1, y - size * 0.35, x - size * 0.45, y - size * 1.05, x, y - size * 0.45);
  hudContext.bezierCurveTo(x + size * 0.45, y - size * 1.05, x + size * 1.1, y - size * 0.35, x, y + size * 0.35);
  hudContext.closePath();
}

function drawKissCam(now) {
  if (!kissCamOn) return;
  hudContext.font = `700 14px "Rajdhani", "Segoe UI", sans-serif`;
  hudContext.textAlign = "center";
  if (faces.length !== 2) {
    hudContext.fillStyle = "rgba(255, 140, 170, 0.9)";
    hudContext.fillText("KISS CAM · WAITING FOR TWO FACES", view.width / 2, 74);
    hudContext.textAlign = "start";
    return;
  }
  const [a, b] = faces.map((points) => points[NOSE_TIP]);
  const x = (a.x + b.x) / 2, y = Math.min(a.y, b.y) - Math.abs(a.x - b.x) * 0.15;
  const size = Math.max(26, Math.abs(a.x - b.x) * 0.22) * (1 + 0.08 * Math.sin(now / 160));
  heartPath(x, y, size);
  hudContext.fillStyle = "rgba(255, 70, 120, 0.75)";
  hudContext.fill();
  hudContext.lineWidth = 3;
  hudContext.strokeStyle = "rgba(255, 210, 225, 0.9)";
  hudContext.stroke();
  if (kiss.progress > 0 && !photo.countdownFrom) {
    hudContext.beginPath();
    hudContext.arc(x, y - size * 0.25, size * 1.35, -Math.PI / 2, -Math.PI / 2 + kiss.progress * Math.PI * 2);
    hudContext.stroke();
  }
  hudContext.fillStyle = "rgba(255, 210, 225, 0.95)";
  hudContext.fillText("KISS CAM", x, y - size * 1.6);
  hudContext.textAlign = "start";
}

function drawCountdown(now) {
  if (!photo.countdownFrom) return;
  const elapsed = (now - photo.countdownFrom) / 1000;
  const number = Math.max(1, 3 - Math.floor(elapsed));
  const x = view.width / 2, y = view.height / 2, radius = Math.min(view.width, view.height) * 0.12;
  hudContext.lineWidth = 6;
  hudContext.strokeStyle = `rgba(${ACCENT_RGB}, 0.9)`;
  hudContext.beginPath();
  hudContext.arc(x, y, radius, -Math.PI / 2, -Math.PI / 2 + (elapsed % 1) * Math.PI * 2);
  hudContext.stroke();
  hudContext.fillStyle = "#fff";
  hudContext.shadowColor = `rgb(${ACCENT_RGB})`;
  hudContext.shadowBlur = 24;
  hudContext.font = `700 ${Math.round(radius * 1.2)}px "Rajdhani", "Segoe UI", sans-serif`;
  hudContext.textAlign = "center";
  hudContext.textBaseline = "middle";
  hudContext.fillText(String(number), x, y + 2);
  hudContext.shadowBlur = 0;
  hudContext.textAlign = "start";
  hudContext.textBaseline = "alphabetic";
}

// ---------- HUD ----------
function drawHud(now) {
  hudContext.clearRect(0, 0, view.width, view.height);
  drawObjects(now);
  drawScanLabel(now);
  drawOrb(now);
  drawKissCam(now);
  drawCountdown(now);
  drawHandMusicZones();
  drawPalmMenu(now);
  holoTools.draw(hudContext, now, pointers);
  drawDimLabels();
  drawSigilHint(now);
  hudContext.lineWidth = 2;
  for (const [key, pointer] of pointers) {
    if (key === "mouse" || !pointer.screen) continue;
    hudContext.strokeStyle = `rgba(${ACCENT_RGB}, 0.75)`;
    hudContext.beginPath();
    for (const [from, to] of HAND_CONNECTIONS) {
      hudContext.moveTo(pointer.screen[from].x, pointer.screen[from].y);
      hudContext.lineTo(pointer.screen[to].x, pointer.screen[to].y);
    }
    hudContext.stroke();
    hudContext.fillStyle = "#bff8ff";
    for (const point of pointer.screen) hudContext.fillRect(point.x - 2, point.y - 2, 4, 4);
    hudContext.beginPath();
    hudContext.arc(pointer.point.x, pointer.point.y, pointer.pinching ? 14 : 9, 0, Math.PI * 2);
    hudContext.fillStyle = pointer.grab ? `rgba(255, 226, 168, 0.85)` : pointer.pinching ? `rgba(${ACCENT_RGB}, 0.6)` : `rgba(${ACCENT_RGB}, 0.2)`;
    hudContext.fill();
    if (pointer.grab && !pointer.grab.special && (grabbing.mode !== "move" || grabbing.axisLock)) {
      hudContext.font = "600 11px JetBrains Mono, monospace";
      hudContext.fillText(`${grabbing.mode.toUpperCase()}${grabbing.axisLock && grabbing.mode === "move" ? ` · ${(pointer.grab.axis ?? "axis").toUpperCase()}` : ""}`,
        pointer.point.x + 18, pointer.point.y + 4);
    }
  }
  if (face) {
    hudContext.fillStyle = `rgba(255, 226, 168, 0.55)`;
    for (let index = 0; index < face.length; index += 7) hudContext.fillRect(face[index].x - 1, face[index].y - 1, 2, 2);
    const xs = face.map((point) => point.x);
    const ys = face.map((point) => point.y);
    const [left, right, top, bottom] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    hudContext.strokeStyle = `rgba(255, 226, 168, 0.8)`;
    for (const [x, y, dx, dy] of [[left, top, 1, 1], [right, top, -1, 1], [left, bottom, 1, -1], [right, bottom, -1, -1]]) {
      hudContext.beginPath();
      hudContext.moveTo(x + dx * 18, y);
      hudContext.lineTo(x, y);
      hudContext.lineTo(x, y + dy * 18);
      hudContext.stroke();
    }
    hudContext.fillStyle = `rgba(255, 226, 168, 0.9)`;
    hudContext.font = "600 11px Segoe UI, system-ui, sans-serif";
    hudContext.fillText("FACE LOCK", left, top - 8);
  }
}

// ---------- loop ----------
let lastTime = performance.now();
let fps = 0;
function frame(now) {
  requestAnimationFrame(frame);
  const elapsed = (now - lastTime) / 1000;
  const dt = Math.min(0.05, elapsed); // clamped for motion; the fps readout uses the real frame time
  lastTime = now;
  holoTime.value = now / 1000;
  fps += ((elapsed > 0 ? 1 / elapsed : 0) - fps) * 0.05;
  track(now, dt);
  updateHandMusic(now);
  if (lens !== "normal") lensRenderer.draw(lens, video, now, faceWidth);
  updateKissCam(now);
  updatePhoto(now);
  applyGrabs();
  updateAnchor(dt);
  holoTools.update(now / 1000, dt, pointers, trackedHands());
  updateObjects(dt);
  updateParallax();
  renderer.render(scene, camera);
  drawOcclusion();
  updateOrb(now, dt);
  updatePalmMenu(now);
  updatePen(now);
  updateMorph();
  updateDimensions(now);
  drawHud(now);
  if (objectDetector) reportSeen(now);
  if (frameCount % 15 === 0 && window.creative.tracking) {
    const hands = [...pointers.keys()].filter((key) => key !== "mouse").length;
    const seen = shownObjects.map((item) => item.label).join(", ") || "—";
    setStatus(`Hands ${hands} · face ${face ? "locked" : "—"} · sees ${seen} · ${objects.length} holograms${handMusic.on ? ` · 🎵 ${VOICES[handMusic.lastParams?.timbre ?? 0].name} · vol ${handMusic.volume}%` : ""} · ${fps.toFixed(0)} fps`);
  }
}

function resize() {
  view.width = innerWidth;
  view.height = innerHeight;
  renderer.setSize(view.width, view.height);
  hud.width = occluder.width = ink.canvas.width = view.width;
  hud.height = occluder.height = ink.canvas.height = view.height;
  ink.redraw();
  camera.aspect = view.width / view.height;
  camera.updateProjectionMatrix();
  lensRenderer.resize(view.width, view.height);
  layoutOrb();
}

function setStatus(text) { statusLine.textContent = text; }

// ---------- commands from Nova (voice or chat) ----------
function runCommand(command) {
  if (command.action === "add") addShape(command.shape);
  else if (command.action === "explode") setExplode(focus, true);
  else if (command.action === "assemble") setExplode(focus, false);
  else if (command.action === "clear") clearAll();
  else if (command.action === "undo") undoLast();
  else if (command.action === "pen") setPen(command.on !== false);
  else if (command.action === "erase") erase();
  else if (command.action === "cast") castSigil();
  else if (command.action === "snapshot") sendSnapshot(false); // "Hey Nova, what am I holding?"
  else if (command.action === "photo") startPhoto();             // "Hey Nova, take a photo"
  else if (command.action === "lens") setLens(command.lens);
  else if (command.action === "kiss_cam") setKissCam(command.on !== false);
  else if (command.action === "hand_music") setHandMusic(command.on !== false);
  else if (command.action === "style") applyStyle(command.style);
  else if (command.action === "spin" && focus) focus.userData.spin = 6;
  else if (command.action === "grab_mode") setGrabMode(command.mode);
  else if (command.action === "axis_lock") setAxisLock(command.on !== false);
  else if (command.action === "anchor") setAnchor(command.target === "off" ? null : command.target === "object" ? "object" : "palm");
  else if (command.action === "window_3d") setWindowView(command.on !== false);
  else if (command.action === "hand_occlusion") setOcclusion(command.on !== false);
  else if (command.action === "edit") holoTools.setEdit(command.on !== false);
  else if (command.action === "record") { if (!holoTools.state.recording) holoTools.toggleRecord(); }
  else if (command.action === "stop_loop") holoTools.stopLoops();
  else if (command.action === "implode") holoTools.setWell(focus, true);
  else if (command.action === "restore") holoTools.setWell(focus, false);
  else if (command.action === "label") {
    scanLabel = { text: command.text, box: scanLabel?.box ?? snapshotBox().box, at: performance.now() };
  }
}

async function pollCommands() {
  try {
    const response = await fetch("/commands", { cache: "no-store" });
    if (response.ok) for (const command of await response.json()) runCommand(command);
  } catch {
    // Opened without Nova's server: commands simply aren't available.
  }
  setTimeout(pollCommands, 600);
}

// ---------- controls ----------
document.querySelectorAll("[data-shape]").forEach((button) => button.addEventListener("click", () => addShape(button.dataset.shape)));
document.getElementById("explode").addEventListener("click", () => setExplode(focus, !(focus?.userData.explodeTarget)));
document.getElementById("style").addEventListener("click", () => applyStyle());
applyStyle(style);
document.getElementById("window3d").addEventListener("click", () => setWindowView(!windowView));
setWindowView(windowView);
document.getElementById("anchor").addEventListener("click", () => setAnchor(holoAr.anchor ? null : "palm"));
document.getElementById("occlusion").addEventListener("click", () => setOcclusion(!holoAr.occlusion));
document.getElementById("edit").addEventListener("click", () => holoTools.setEdit(!holoTools.state.edit));
document.getElementById("record").addEventListener("click", () => holoTools.toggleRecord());
document.getElementById("pen").addEventListener("click", () => setPen(!pen.on));
document.getElementById("clear").addEventListener("click", () => runCommand({ action: "clear" }));
setupSigilPanel();
document.getElementById("toggle-help").addEventListener("click", () => { document.getElementById("help").hidden ^= true; });
document.getElementById("exit").addEventListener("click", exitCreative);
document.getElementById("objects").addEventListener("click", (event) => {
  detectObjects = !detectObjects;
  event.currentTarget.classList.toggle("on", detectObjects);
  if (!detectObjects) shownObjects = [];
});
document.getElementById("file").addEventListener("change", (event) => { for (const file of event.target.files) loadModelFile(file); });
addEventListener("dragover", (event) => { event.preventDefault(); document.body.classList.add("dragging"); });
addEventListener("dragleave", () => document.body.classList.remove("dragging"));
addEventListener("drop", (event) => {
  event.preventDefault();
  document.body.classList.remove("dragging");
  for (const file of event.dataTransfer.files) loadModelFile(file);
});
// Inside Nova's window, Esc closes creative mode there.
document.documentElement.style.setProperty("--accent-rgb", ACCENT_RGB);
addEventListener("keydown", (event) => {
  if (event.key === "Escape" && window.parent !== window) window.parent.postMessage("alfred:close-creative", "*");
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") { event.preventDefault(); undoLast(); return; }
  const shapes = ["reactor", "cube", "sphere", "torus", "cone", "cylinder"];
  if (event.key >= "1" && event.key <= "6") addShape(shapes[Number(event.key) - 1]);
  else if (event.key.toLowerCase() === "e") setExplode(focus, !(focus?.userData.explodeTarget));
  else if (event.key.toLowerCase() === "w") applyStyle();
  else if (event.key.toLowerCase() === "h") setWindowView(!windowView);
  else if (event.key.toLowerCase() === "a") setAnchor(holoAr.anchor ? null : "palm");
  else if (event.key.toLowerCase() === "o") setOcclusion(!holoAr.occlusion);
  else if (event.key.toLowerCase() === "g") holoTools.setEdit(!holoTools.state.edit);
  else if (event.key.toLowerCase() === "r") holoTools.toggleRecord();
  else if (event.key.toLowerCase() === "c") runCommand({ action: "clear" });
  else if (event.key === " ") { event.preventDefault(); startPhoto(); }
  else if (event.key.toLowerCase() === "l") setLens(LENSES[(LENSES.indexOf(lens) + 1) % LENSES.length]);
  else if (event.key.toLowerCase() === "k") setKissCam(!kissCamOn);
  else if (event.key.toLowerCase() === "m") setHandMusic(!handMusic.on);
  else if (event.key.toLowerCase() === "p") setPen(!pen.on);
  else if (event.key === "Enter") castSigil();
  else if (event.key === "Backspace" && pen.on) { ink.undo(); pen.sigil = null; }
});
document.getElementById("photo").addEventListener("click", startPhoto);
document.getElementById("camera-retry").addEventListener("click", () => startTracking());
document.getElementById("lens-button").addEventListener("click", () => setLens(LENSES[(LENSES.indexOf(lens) + 1) % LENSES.length]));
document.getElementById("kisscam").addEventListener("click", () => setKissCam(!kissCamOn));
document.getElementById("handmusic-button").addEventListener("click", () => setHandMusic(!handMusic.on));
document.getElementById("handmusic-volume").value = String(handMusic.volume);
document.getElementById("handmusic-volume-value").textContent = `${handMusic.volume}%`;
document.getElementById("handmusic-voice").addEventListener("change", (event) => handMusic.instrument.setTimbre(event.target.value));
document.getElementById("handmusic-volume").addEventListener("input", (event) => {
  handMusic.volume = Number(event.target.value);
  document.getElementById("handmusic-volume-value").textContent = `${handMusic.volume}%`;
  handMusic.synth.setVolume(handMusic.volume / 100);
  try { localStorage.setItem("nova-handmusic-volume", String(handMusic.volume)); } catch { /* private mode */ }
});
document.getElementById("handmusic-test").addEventListener("click", async () => {
  try { await handMusic.synth.start(); handMusic.synth.setVolume(handMusic.volume / 100); handMusic.synth.soundCheck(); }
  catch (error) { setStatus(`Hand Music: audio failed to start (${error.message}).`); }
});
addEventListener("resize", resize);

window.creative = { objects, addShape, runCommand, pointers, tracking: false, trackingError: null, orb, fireControl,
  get shownObjects() { return shownObjects; }, get detector() { return Boolean(objectDetector); },
  get scanLabel() { return scanLabel; }, get lens() { return lens; }, get kissCamOn() { return kissCamOn; },
  get photo() { return { ...photo }; }, get faces() { return faces.length; }, setLens, startPhoto,
  get holoAr() { return { anchor: holoAr.anchor, occlusion: holoAr.occlusion, menu: holoAr.menu.open } }, setAnchor,
  holoTools, get style() { return style; }, applyStyle, get focus() { return focus; }, camera,
  get pen() { return { on: pen.on, strokes: ink.count, sigil: pen.sigil?.name ?? null }; }, setPen, castSigil, setDimension,
  get customSigils() { return customSigils.map((sigil) => ({ name: sigil.name, shape: sigil.action?.shape })); },
  get grabbing() { return { ...grabbing }; } };
resize();
addShape("reactor");
setOcclusion(holoAr.occlusion);
if (new URLSearchParams(location.hash.slice(1)).get("holo") === "1") {  // opened from Iris's Holo AR satellite
  setWindowView(true);
  setOcclusion(true);
  setAnchor("palm");
  const tip = document.getElementById("holo-tip");
  tip.hidden = false;
  setTimeout(() => tip.classList.add("gone"), 9000);
}
requestAnimationFrame(frame);
pollCommands();
startTracking();
