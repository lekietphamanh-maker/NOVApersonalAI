// One monitor's window into the immersive room (immersive.py opens one per monitor). Every window draws the same room
// through its own screen's real-world rectangle from the same eye (projection.js), so together they read as one space
// behind the glass. The main screen's window (track=1) watches your face and shares the eye; the others follow it.
import * as THREE from "./vendor/three.module.js";
import { FaceLandmarker, FilesetResolver } from "./vendor/mediapipe/vision_bundle.mjs";
import { requestCamera } from "./camera.js";
import { buildModelGroup } from "./model-build.js";
import { FAR, NEAR, eyeFromFace, screenFrustum, slotsBehindScreens } from "./projection.js";

const params = new URLSearchParams(location.search);
const SCREEN = Number(params.get("screen")) || 0;
const TRACKS = params.get("track") === "1";
document.title = `Nova Immersive ${SCREEN + 1}`;

const ROOM_DEPTH_M = 1.6;          // how far the room goes back behind the glass
const ROOM_MARGIN_M = 0.25;        // beyond the outermost screens' edges
const GRID_M = 0.1;
const DUST = 700;                  // specks of light in the air: the strongest cue that space has depth
const MODEL_SIZE_M = 0.3, MODEL_DEPTH_M = 0.22;
const PICTURE_WIDTH_M = 0.22, CARD_WIDTH_M = 0.2, PANEL_DEPTH_M = 0.55;
const PANEL_DEPTHS = [0, 0.3, -0.15, 0.45, 0.12, -0.05];   // layered: some panels near the glass, some far back
const PANEL_RISE = [0.04, -0.05, 0.08, -0.02, 0.0, 0.06];
const TRACKER_EASE = 0.35, FOLLOWER_EASE = 0.45;
const SEND_EVERY_MS = 33;          // ~30 eye updates a second to the other screens (also the "still open" heartbeat)
const NO_FACE_MS = 1200;           // then the eye drifts back to where you usually sit
const NOSE_TIP = 1;
const ACCENT = 0x4fd8ff, GOLD = "#ffd27a";

const canvas = document.getElementById("view");
const hint = document.getElementById("hint");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(Math.min(1.5, globalThis.devicePixelRatio || 1));
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x03070b);
scene.fog = new THREE.Fog(0x03070b, 1.0, 3.4);
scene.add(new THREE.HemisphereLight(0xcfefff, 0x0b1820, 1.0));
const sun = new THREE.DirectionalLight(0xffffff, 1.1);
sun.position.set(0.6, 1.2, 0.8);
scene.add(sun);
const camera = new THREE.PerspectiveCamera();  // projection set by hand every frame from the eye and this screen
const world = new THREE.Group();
scene.add(world);
const basis = new THREE.Matrix4();

let room = null;                    // the scene from Nova: screens, webcam, rest (eye), items
let screen = null;                  // this window's screen
let spinning = [];
let dust = null;
const eye = { now: null, target: null };

// ---------- talking to Nova ----------

function post(path, body) {
  return fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    keepalive: true }).catch(() => {});
}

let hintTimer = 0;
function say(text, ms = 7000) {
  hint.textContent = text;
  hint.classList.remove("gone");
  clearTimeout(hintTimer);
  hintTimer = setTimeout(() => hint.classList.add("gone"), ms);
}

async function loadRoom() {
  const response = await fetch("/immersive/scene", { cache: "no-store" });
  if (!response.ok) return;
  room = await response.json();
  screen = room.screens.find((entry) => entry.index === SCREEN) ?? room.screens[0];
  if (!eye.now) { eye.now = [...room.rest]; eye.target = [...room.rest]; }
  rebuild();
}

const events = new EventSource("/immersive/stream");
events.onmessage = (message) => {
  const event = JSON.parse(message.data);
  if (event.type === "eye" && !TRACKS && Array.isArray(event.eye)) eye.target = event.eye;
  else if (event.type === "scene") loadRoom();
  else if (event.type === "close") { events.close(); globalThis.close(); }
};

// ---------- the room ----------

function lines(points, opacity) {
  const geometry = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
  return new THREE.LineSegments(geometry, new THREE.LineBasicMaterial({ color: ACCENT, transparent: true, opacity }));
}

/** A box of grid lines behind the screens, a little wider and taller than all of them together. */
function buildRoom(screens) {
  const corners = screens.flatMap((entry) => [entry.pa, entry.pb, entry.pc]);
  const left = Math.min(...corners.map((p) => p[0])) - ROOM_MARGIN_M, right = Math.max(...corners.map((p) => p[0])) + ROOM_MARGIN_M;
  const floor = Math.min(...corners.map((p) => p[1])) - 0.12, ceiling = Math.max(...corners.map((p) => p[1])) + 0.12;
  const back = -ROOM_DEPTH_M, front = Math.max(0, ...corners.map((p) => p[2]));
  const floorLines = [], wallLines = [];
  for (let x = left; x <= right + 1e-6; x += GRID_M) {
    floorLines.push(x, floor, back, x, floor, front);
    wallLines.push(x, floor, back, x, ceiling, back);
  }
  for (let z = back; z <= front + 1e-6; z += GRID_M) {
    floorLines.push(left, floor, z, right, floor, z);
    wallLines.push(left, floor, z, left, ceiling, z, right, floor, z, right, ceiling, z);
  }
  for (let y = floor; y <= ceiling + 1e-6; y += GRID_M) {
    wallLines.push(left, y, back, right, y, back, left, y, back, left, y, front, right, y, back, right, y, front);
  }
  world.add(lines(floorLines, 0.32), lines(wallLines, 0.16));

  const positions = new Float32Array(DUST * 3);
  for (let i = 0; i < DUST; i++) {
    positions.set([left + Math.random() * (right - left), floor + Math.random() * (ceiling - floor),
      back + Math.random() * (front + 0.25 - back)], i * 3);
  }
  dust = new THREE.Points(new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(positions, 3)),
    new THREE.PointsMaterial({ color: 0xbfefff, size: 0.0045, transparent: true, opacity: 0.65, depthWrite: false }));
  dust.userData = { floor, ceiling };
  world.add(dust);
}

function cardTexture(title, text) {
  const width = 512, pad = 28, lineHeight = 30;
  const scratch = document.createElement("canvas").getContext("2d");
  scratch.font = "22px Segoe UI, system-ui, sans-serif";
  const wrapped = [];
  for (const paragraph of String(text).split("\n")) {
    let line = "";
    for (const word of paragraph.split(/\s+/)) {
      const next = line ? `${line} ${word}` : word;
      if (scratch.measureText(next).width > width - pad * 2 && line) { wrapped.push(line); line = word; } else line = next;
    }
    wrapped.push(line);
  }
  const shown = wrapped.slice(0, 14);
  const height = pad * 2 + (title ? 44 : 0) + shown.length * lineHeight;
  const card = document.createElement("canvas");
  card.width = width;
  card.height = height;
  const context = card.getContext("2d");
  context.fillStyle = "rgba(8, 20, 28, 0.86)";
  context.strokeStyle = "rgba(79, 216, 255, 0.7)";
  context.lineWidth = 3;
  context.beginPath();
  context.roundRect(2, 2, width - 4, height - 4, 18);
  context.fill();
  context.stroke();
  let y = pad;
  if (title) {
    context.fillStyle = GOLD;
    context.font = "bold 26px Segoe UI, system-ui, sans-serif";
    context.fillText(title.slice(0, 34), pad, y + 26);
    y += 44;
  }
  context.fillStyle = "#d8f4ff";
  context.font = "22px Segoe UI, system-ui, sans-serif";
  shown.forEach((line, i) => context.fillText(line, pad, y + 22 + i * lineHeight));
  const texture = new THREE.CanvasTexture(card);
  texture.colorSpace = THREE.SRGBColorSpace;
  return { texture, aspect: height / width };
}

function panel(texture, width, aspect) {
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(width, width * aspect),
    new THREE.MeshBasicMaterial({ map: texture, transparent: true, side: THREE.DoubleSide }));
  const frame = lines(new THREE.EdgesGeometry(mesh.geometry).attributes.position.array, 0.55);
  mesh.add(frame);
  return mesh;
}

function pictureMesh(item) {
  const holder = new THREE.Group();
  new THREE.TextureLoader().load(item.image, (texture) => {
    texture.colorSpace = THREE.SRGBColorSpace;
    const aspect = texture.image.height / texture.image.width || 0.75;
    holder.add(panel(texture, PICTURE_WIDTH_M, Math.min(1.6, aspect)));
  });
  return holder;
}

/** A build on a glowing pad, sized to fit about 30 cm, turning slowly just behind the main screen. */
function modelMesh(item) {
  const { group, span } = buildModelGroup(THREE, item.spec);
  const holder = new THREE.Group();
  group.scale.setScalar(MODEL_SIZE_M / span);
  holder.add(group);
  const pad = new THREE.Mesh(new THREE.RingGeometry(MODEL_SIZE_M * 0.42, MODEL_SIZE_M * 0.5, 64),
    new THREE.MeshBasicMaterial({ color: ACCENT, transparent: true, opacity: 0.55, side: THREE.DoubleSide }));
  pad.rotation.x = -Math.PI / 2;
  pad.position.y = -MODEL_SIZE_M * 0.42;
  holder.add(pad);
  spinning.push(group);
  return holder;
}

function emptyRoom(main) {
  const orb = new THREE.Mesh(new THREE.IcosahedronGeometry(0.07, 2),
    new THREE.MeshBasicMaterial({ color: ACCENT, wireframe: true, transparent: true, opacity: 0.8 }));
  orb.position.set(0, (main.pa[1] + main.pc[1]) / 2, -0.4);
  spinning.push(orb);
  const { texture, aspect } = cardTexture("Immersive view",
    "Open the Workplace and put notes, pictures or a build on it: they appear here, around you.");
  const card = panel(texture, CARD_WIDTH_M * 1.3, aspect);
  card.position.set(0, orb.position.y - 0.14, -0.3);
  world.add(orb, card);
}

function dispose(object) {
  object.traverse((part) => {
    part.geometry?.dispose();
    for (const material of [].concat(part.material || [])) { material.map?.dispose(); material.dispose(); }
  });
}

function rebuild() {
  dispose(world);
  world.clear();
  spinning = [];
  buildRoom(room.screens);
  const main = room.screens.find((entry) => entry.primary) ?? room.screens[0];
  const models = room.items.filter((item) => item.kind === "model");
  const panels = room.items.filter((item) => item.kind !== "model");
  if (!room.items.length) { emptyRoom(main); return; }

  const middle = (main.pa[1] + main.pc[1]) / 2;
  models.forEach((item, i) => {
    const mesh = modelMesh(item);
    const spread = (i - (models.length - 1) / 2) * MODEL_SIZE_M * 1.2;
    mesh.position.set((main.pa[0] + main.pb[0]) / 2 + spread, middle - 0.04, -MODEL_DEPTH_M);
    world.add(mesh);
  });

  const lift = models.length ? 0.08 : 0;  // panels clear the builds in the middle
  slotsBehindScreens(room.screens, panels.length, PANEL_DEPTH_M).forEach((slot, i) => {
    const item = panels[i];
    let mesh;
    if (item.kind === "picture") mesh = pictureMesh(item);
    else {
      const { texture, aspect } = cardTexture(item.name, item.text);
      mesh = panel(texture, CARD_WIDTH_M, aspect);
    }
    const push = PANEL_DEPTHS[i % PANEL_DEPTHS.length];
    mesh.position.set(slot.position[0] + slot.normal[0] * push, slot.position[1] + lift + PANEL_RISE[i % PANEL_RISE.length],
      slot.position[2] + slot.normal[2] * push);
    mesh.lookAt(...room.rest);  // each panel turns to face where you sit
    world.add(mesh);
  });
}

// ---------- your head ----------

const video = document.getElementById("camera");
let landmarker = null, lastFrameTime = -1, lastSeen = 0, lastSent = 0;

async function startTracking() {
  try {
    await requestCamera(video, (constraints) => navigator.mediaDevices.getUserMedia(constraints));
  } catch {
    say("The webcam didn't start, so the view stays still. Close other apps using it and open the immersive view again.", 12000);
    return;
  }
  const vision = await FilesetResolver.forVisionTasks("./vendor/mediapipe/wasm");
  const options = { baseOptions: { modelAssetPath: "./vendor/models/face_landmarker.task", delegate: "GPU" }, runningMode: "VIDEO", numFaces: 1 };
  try {
    landmarker = await FaceLandmarker.createFromOptions(vision, options);
  } catch {
    landmarker = await FaceLandmarker.createFromOptions(vision, { ...options, baseOptions: { ...options.baseOptions, delegate: "CPU" } });
  }
}

function trackFace(now) {
  if (!landmarker || !room || video.readyState < 2 || video.currentTime === lastFrameTime) return;
  lastFrameTime = video.currentTime;
  const face = landmarker.detectForVideo(video, now).faceLandmarks[0];
  if (face) {
    const xs = face.map((point) => point.x);
    const found = eyeFromFace({ noseX: face[NOSE_TIP].x, noseY: face[NOSE_TIP].y, width: Math.max(...xs) - Math.min(...xs) },
      room.webcam, video.videoWidth / video.videoHeight);
    if (found) { eye.target = found; lastSeen = now; }
  } else if (now - lastSeen > NO_FACE_MS) {
    eye.target = [...room.rest];
  }
}

// ---------- every frame ----------

function frame(now) {
  requestAnimationFrame(frame);
  if (!room || !screen) return;
  if (TRACKS) {
    trackFace(now);
    if (now - lastSent > SEND_EVERY_MS) { lastSent = now; post("/immersive/eye", { eye: eye.now }); }
  }
  const ease = TRACKS ? TRACKER_EASE : FOLLOWER_EASE;
  eye.now = eye.now.map((value, i) => value + (eye.target[i] - value) * ease);
  const frustum = screenFrustum(screen, eye.now, NEAR);
  if (!frustum) return;
  const { right, up, normal } = frustum.axes;
  camera.position.set(...eye.now);
  camera.quaternion.setFromRotationMatrix(basis.makeBasis(new THREE.Vector3(...right), new THREE.Vector3(...up),
    new THREE.Vector3(...normal)));
  camera.updateMatrixWorld(true);
  camera.projectionMatrix.makePerspective(frustum.left, frustum.right, frustum.top, frustum.bottom, NEAR, FAR);
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
  for (const object of spinning) object.rotation.y += 0.004;
  if (dust) {
    const positions = dust.geometry.attributes.position;
    const { floor, ceiling } = dust.userData;
    for (let i = 1; i < positions.array.length; i += 3) {
      positions.array[i] += 0.00012;
      if (positions.array[i] > ceiling) positions.array[i] = floor;
    }
    positions.needsUpdate = true;
  }
  renderer.render(scene, camera);
}

function resize() {
  renderer.setSize(globalThis.innerWidth, globalThis.innerHeight, false);
}

// ---------- keys and the pointer ----------

globalThis.addEventListener("keydown", (event) => {
  if (event.key === "Escape") post("/immersive/exit", {});
  else if ((event.key === "[" || event.key === "]") && screen) {
    if (screen.primary) { say("This is the main screen. Turn a side screen from its own window: click it, then [ or ]."); return; }
    const step = event.key === "]" ? 1 : -1;
    post("/immersive/turn", { screen: SCREEN, step });
    say(`This screen is now turned ${Math.max(0, Math.min(60, screen.angle + step * 5))}° toward you.`, 3000);
  }
});

let idleTimer = 0;
globalThis.addEventListener("pointermove", () => {
  document.body.classList.remove("idle");
  clearTimeout(idleTimer);
  idleTimer = setTimeout(() => document.body.classList.add("idle"), 2000);
});

globalThis.addEventListener("resize", resize);
resize();
await loadRoom();
say(TRACKS || screen?.primary ? "Move your head: the room is behind the glass. Esc or \"exit immersive\" to leave."
  : `Side screen. If your monitor is angled, click here and press [ or ] until the room lines up (now ${screen?.angle ?? 0}°).`);
requestAnimationFrame(frame);
if (TRACKS) startTracking();
