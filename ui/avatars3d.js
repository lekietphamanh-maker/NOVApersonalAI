// The six Roommasters in real 3D (three.js, the copy creative mode already ships, served at /three/): Dia's neural
// web, Memo's stardust figure, Geo's globe, Iris's eye, Faba's orb and ribbons, Max's heart. Same handle as the flat
// avatars ({ setLevel, setGaze, stop }); avatars.js falls back to those when WebGL or this module is missing.
// Particle counts follow the HUD frame clock's quality, so a slow PC draws fewer points instead of dropping frames.
import * as THREE from "/three/three.module.js";
import { heartbeat, humanoidTargets, createGaze } from "./avatars.js";
import {
  fibonacciSphere, graticule, heartSurface, humanoid3d, irisFibres, neuralWeb, particleBudget, ribbonLoop, seeded,
} from "./avatarshapes.js";

const TAU = Math.PI * 2;
const CAMERA_Z = 4.2;  // with a 35° view the unit shapes fill about three quarters of the canvas

let dotTexture = null;
function dot() {  // one soft round sprite for every point cloud
  if (dotTexture) return dotTexture;
  const canvas = Object.assign(document.createElement("canvas"), { width: 64, height: 64 });
  const context = canvas.getContext("2d"), glow = context.createRadialGradient(32, 32, 0, 32, 32, 32);
  glow.addColorStop(0, "rgba(255,255,255,1)"); glow.addColorStop(0.35, "rgba(255,255,255,0.55)"); glow.addColorStop(1, "rgba(255,255,255,0)");
  context.fillStyle = glow; context.fillRect(0, 0, 64, 64);
  dotTexture = new THREE.CanvasTexture(canvas);
  return dotTexture;
}

const glowing = { transparent: true, depthWrite: false, blending: THREE.AdditiveBlending };
const pointsOf = (positions, color, size, opacity = 1) => {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  return new THREE.Points(geometry, new THREE.PointsMaterial({ color, size, map: dot(), opacity, sizeAttenuation: true, ...glowing }));
};
const linesOf = (positions, color, opacity, Kind = THREE.LineSegments) => {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  return new Kind(geometry, new THREE.LineBasicMaterial({ color, opacity, ...glowing }));
};
const circle = (radius, steps = 96) => {
  const out = new Float32Array((steps + 1) * 3);
  for (let i = 0; i <= steps; i++) out.set([Math.cos((i / steps) * TAU) * radius, Math.sin((i / steps) * TAU) * radius, 0], i * 3);
  return out;
};
const budget = (points, total, quality) => points.geometry.setDrawRange(0, particleBudget(total, quality));

// ---------- Dia: a firing neural web; pulses run the wires, brighter as she talks ----------
function dia(color, root) {
  const { nodes, edges } = neuralWeb(64, 3);
  const wires = new Float32Array(edges.length * 6);
  edges.forEach(([a, b], i) => { wires.set(nodes.subarray(a * 3, a * 3 + 3), i * 6); wires.set(nodes.subarray(b * 3, b * 3 + 3), i * 6 + 3); });
  const web = linesOf(wires, color, 0.22), cells = pointsOf(nodes, color, 0.11);
  const random = seeded(3), PULSES = 90;
  const pulses = Array.from({ length: PULSES }, () => ({ edge: Math.floor(random() * edges.length), at: random(), speed: 0.4 + random() }));
  const sparks = pointsOf(new Float32Array(PULSES * 3), 0xffffff, 0.07);
  root.add(web, cells, sparks);
  return (t, level, gaze, quality, dt) => {
    root.rotation.set(Math.sin(t * 0.3) * 0.25, t * 0.22 + (gaze - 0.5) * 0.8, 0);
    web.material.opacity = 0.14 + 0.3 * level;
    cells.material.size = 0.09 + 0.05 * (0.5 + 0.5 * Math.sin(t * 3)) + 0.08 * level;
    const at = sparks.geometry.attributes.position;
    pulses.forEach((pulse, i) => {
      pulse.at += dt * pulse.speed * (1 + level * 2);
      if (pulse.at > 1) Object.assign(pulse, { at: 0, edge: Math.floor(random() * edges.length) });
      const [a, b] = edges[pulse.edge];
      for (let k = 0; k < 3; k++) at.array[i * 3 + k] = nodes[a * 3 + k] + (nodes[b * 3 + k] - nodes[a * 3 + k]) * pulse.at;
    });
    at.needsUpdate = true;
    budget(sparks, PULSES, quality);
  };
}

// ---------- Memo: stardust pours out of a small orb and assembles into a figure; his head turns to you ----------
function memo(color, root) {
  const { positions: targets, kinds } = humanoid3d(humanoidTargets());
  const count = kinds.length, random = seeded(42);
  const delay = Float32Array.from({ length: count }, () => random() * 1.8);
  const swing = Float32Array.from({ length: count }, () => (random() - 0.5) * 1.6);
  const dust = pointsOf(new Float32Array(count * 3), color, 0.035);
  const ORB = [0, -0.85, 0], FLIGHT = 1.4, HEAD = [0, 0.32];
  const orb = pointsOf(new Float32Array(ORB), 0xffffff, 0.5);
  const core = pointsOf(new Float32Array([0, 0.27, 0.3]), 0xffd9a0, 0.32);
  const ring = linesOf(circle(0.4), color, 0, THREE.Line);
  ring.position.set(0, HEAD[1], 0);
  root.add(dust, orb, core, ring);
  return (t, level, gaze, quality) => {
    const turn = (gaze - 0.5) * 1.1, c = Math.cos(turn), s = Math.sin(turn), at = dust.geometry.attributes.position.array;
    for (let i = 0; i < count; i++) {
      let x = targets[i * 3], y = targets[i * 3 + 1], z = targets[i * 3 + 2];
      if (kinds[i] === 0) [x, z] = [x * c + z * s, -x * s + z * c];  // the head turns, the body stays
      const fly = Math.min(1, Math.max(0, (t - delay[i]) / FLIGHT)), ease = 1 - (1 - fly) ** 3;
      const arc = Math.sin(fly * Math.PI) * swing[i];
      const jitter = level * 0.02 * Math.sin(t * 20 + i);
      at[i * 3] = ORB[0] + (x - ORB[0]) * ease + arc * 0.4 + jitter;
      at[i * 3 + 1] = ORB[1] + (y - ORB[1]) * ease;
      at[i * 3 + 2] = ORB[2] + (z - ORB[2]) * ease + arc * 0.3;
    }
    dust.geometry.attributes.position.needsUpdate = true;
    budget(dust, count, quality);
    const assembled = Math.min(1, t / 3.3);
    orb.material.opacity = 0.9 - assembled * 0.6;
    core.material.opacity = assembled * (0.6 + 0.4 * Math.sin(t * 2.2) ** 2);
    ring.material.opacity = assembled * level * 0.9;
    ring.scale.setScalar(1 + 0.4 * ((t * 1.5) % 1));
    root.rotation.y = Math.sin(t * 0.4) * 0.15;
  };
}

// ---------- Geo: a turning globe of dots and grid lines, a satellite on its orbit, places pinging ----------
function geo(color, root) {
  const globe = new THREE.Group(), DOTS = 1100;
  const dots = pointsOf(fibonacciSphere(DOTS, 0.9), color, 0.03, 0.75), grid = linesOf(graticule(0.9), color, 0.16);
  const random = seeded(9), PINGS = 6;
  const places = Array.from({ length: PINGS }, () => {
    const lat = (random() - 0.5) * 2.4, lon = random() * TAU;
    return [Math.cos(lat) * Math.cos(lon) * 0.91, Math.sin(lat) * 0.91, Math.cos(lat) * Math.sin(lon) * 0.91];
  });
  const pings = places.map((place) => {
    const ping = linesOf(circle(0.06, 32), 0xffffff, 0.8, THREE.Line);
    ping.position.set(...place);
    ping.lookAt(0, 0, 0);
    return ping;
  });
  globe.add(dots, grid, ...pings);
  const orbit = new THREE.Group(), path = linesOf(circle(1.15), color, 0.35, THREE.Line);
  const satellite = pointsOf(new Float32Array([1.15, 0, 0]), 0xffffff, 0.16);
  orbit.add(path, satellite);
  orbit.rotation.set(1.2, 0.3, 0.4);
  root.add(globe, orbit);
  root.rotation.z = 0.41;  // the Earth's tilt
  return (t, level, gaze, quality) => {
    globe.rotation.y = t * 0.25 + (gaze - 0.5) * 0.6;
    satellite.geometry.attributes.position.array.set([Math.cos(t * 0.8) * 1.15, Math.sin(t * 0.8) * 1.15, 0]);
    satellite.geometry.attributes.position.needsUpdate = true;
    pings.forEach((ping, i) => {
      const phase = (t * 0.6 + i / PINGS) % 1;
      ping.scale.setScalar(0.4 + phase * 2.2 * (1 + level));
      ping.material.opacity = (1 - phase) * 0.9;
    });
    grid.material.opacity = 0.12 + 0.25 * level;
    budget(dots, DOTS, quality);
  };
}

// ---------- Iris: an eye; the pupil is the live camera when there is one, the fibres ripple as she talks ----------
function iris(color, root, canvas) {
  const eye = new THREE.Group(), FIBRES = 220;
  const fibres = linesOf(irisFibres(FIBRES, 0.34, 0.85), color, 0.5);
  const rim = linesOf(circle(0.87), color, 0.9, THREE.Line), inner = linesOf(circle(0.34), color, 0.9, THREE.Line);
  const lid = new Float32Array(130 * 3);  // the almond outline: two arcs meeting at the corners
  for (let i = 0; i < 130; i++) {
    const top = i < 65, u = ((top ? i : i - 65) / 64) * 2 - 1, x = top ? u : -u;
    lid.set([x * 1.3, (top ? 1 : -1) * 0.62 * (1 - x * x), -0.05], i * 3);
  }
  const outline = linesOf(lid, color, 0.75, THREE.LineLoop);
  const pupil = new THREE.Mesh(new THREE.CircleGeometry(0.34, 48), new THREE.MeshBasicMaterial({ color: 0x02070b }));
  pupil.position.z = 0.13;
  const glint = pointsOf(new Float32Array([0.12, 0.12, 0.2]), 0xffffff, 0.22);
  const reticle = linesOf(circle(1.0, 96).subarray(0, 18 * 3), color, 0.8, THREE.Line);
  eye.add(fibres, rim, inner, pupil, glint);
  root.add(outline, eye, reticle);
  const video = () => canvas.parentElement?.querySelector("video");
  return (t, level, gaze) => {
    const live = (video()?.readyState ?? 0) >= 2;
    pupil.visible = glint.visible = !live;  // with the camera on, the pupil is a hole the live picture shows through
    eye.rotation.set(Math.sin(t * 0.7) * 0.08, (gaze - 0.5) * 0.7, t * 0.15);
    fibres.scale.setScalar(1 + 0.05 * Math.sin(t * 5) * (1 + level * 3));
    fibres.material.opacity = 0.35 + 0.4 * level;
    reticle.rotation.z = t * 1.2;
  };
}

// ---------- Faba: a bright orb with ribbons looping around it, sparks flying off ----------
function faba(color, root) {
  const random = seeded(17), CORE = 600, SPARKS = 160, STEPS = 140;
  const base = fibonacciSphere(CORE, 0.4), orb = pointsOf(base.slice(), color, 0.065);
  const sparkFrom = Array.from({ length: SPARKS }, () => ({ dir: [random() - 0.5, random() - 0.5, random() - 0.5], at: random(), speed: 0.3 + random() * 0.7 }));
  const sparks = pointsOf(new Float32Array(SPARKS * 3), 0xffffff, 0.04);
  const ribbons = Array.from({ length: 6 }, (_, i) => ({
    line: linesOf(ribbonLoop(STEPS, 0.7 + random() * 0.25, 0.25 + random() * 0.25, i * 0.55), color, 0.55, THREE.Line),
    rx: 0.7 + random() * 0.25, ry: 0.25 + random() * 0.25, tilt: i * 0.55, spin: (random() - 0.5) * 0.8,
  }));
  root.add(orb, sparks, ...ribbons.map((ribbon) => ribbon.line));
  return (t, level, gaze, quality, dt) => {
    const breathe = 1 + 0.06 * Math.sin(t * 2) + 0.2 * level, at = orb.geometry.attributes.position.array;
    for (let i = 0; i < CORE * 3; i++) at[i] = base[i] * breathe * (1 + 0.04 * Math.sin(t * 3 + i));
    orb.geometry.attributes.position.needsUpdate = true;
    budget(orb, CORE, quality);
    const spark = sparks.geometry.attributes.position.array;
    sparkFrom.forEach((item, i) => {
      item.at = (item.at + dt * item.speed * (1 + level * 2)) % 1;
      const reach = 0.4 + item.at * 0.8, n = Math.hypot(...item.dir) || 1;
      spark.set(item.dir.map((v) => (v / n) * reach), i * 3);
    });
    sparks.geometry.attributes.position.needsUpdate = true;
    budget(sparks, SPARKS, quality);
    ribbons.forEach((ribbon, i) => {
      ribbon.line.geometry.attributes.position.array.set(ribbonLoop(STEPS, ribbon.rx, ribbon.ry, ribbon.tilt, 0.08 + level * 0.1, t * 1.5 + i));
      ribbon.line.geometry.attributes.position.needsUpdate = true;
      ribbon.line.rotation.y = t * ribbon.spin;
    });
    root.rotation.y = (gaze - 0.5) * 0.6;
  };
}

// ---------- Max: a beating heart of light, a white core, rings that keep moving, dust around ----------
function max(color, root) {
  const HEART = 1500, DUST = 320;
  const heart = pointsOf(heartSurface(HEART), color, 0.05), core = pointsOf(heartSurface(260, 4, 1).map((v) => v * 0.4), 0xffffff, 0.05);
  const dust = pointsOf(fibonacciSphere(DUST, 1.25).map((v, i) => v * (0.85 + ((i * 7919) % 100) / 300)), color, 0.025, 0.6);
  const rings = [0.3, 1.35, 2.4].map((turn, i) => {  // like an atom: each ring tilted away, at its own angle round you
    const ring = linesOf(circle(1.05 + i * 0.08), color, 0.4, THREE.Line), tilt = new THREE.Group(), around = new THREE.Group();
    tilt.rotation.x = 1.15;
    around.rotation.z = turn;
    tilt.add(ring); around.add(tilt); root.add(around);
    return ring;
  });
  root.add(dust, heart, core);
  return (t, level, gaze, quality) => {
    const beat = heartbeat(t);
    heart.scale.setScalar(0.9 + 0.12 * beat + 0.08 * level);
    core.scale.setScalar(0.9 + 0.25 * beat);
    core.material.opacity = 0.5 + 0.5 * beat;
    heart.rotation.y = Math.sin(t * 0.5) * 0.5 + (gaze - 0.5) * 0.6;
    core.rotation.y = heart.rotation.y;
    rings.forEach((ring, i) => { ring.rotation.z = t * (0.2 + i * 0.12) * (i % 2 ? -1 : 1); ring.material.opacity = 0.25 + 0.3 * beat; });
    dust.rotation.y = t * 0.05;
    budget(heart, HEART, quality);
    budget(dust, DUST, quality);
  };
}

const SCENES = { dia, memo, world: geo, vision: iris, forge: faba, nova: faba, max };  // keep in step with AVATARS_3D in avatars.js

/** Start `id`'s 3D avatar on `canvas`. Throws when WebGL can't start, so the caller can draw it flat instead. */
export function createAvatar3d(id, canvas, rgb) {
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "low-power" });
  renderer.setClearColor(0x000000, 0);
  canvas.dataset.avatar = "3d";
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(35, 1, 0.1, 20);
  camera.position.z = CAMERA_Z;
  const [r, g, b] = rgb.split(",").map((part) => Number(part.trim()) / 255);
  const root = new THREE.Group();
  scene.add(root);
  const update = SCENES[id](new THREE.Color(r, g, b), root, canvas);
  const gaze = createGaze(id === "memo" || id === "vision");
  let running = true, level = 0, last = performance.now(), width = 0, height = 0;
  const start = last;

  function frame(now) {
    if (!running) return;
    const box = canvas.getBoundingClientRect();
    if (box.width && (box.width !== width || box.height !== height)) {
      width = box.width; height = box.height;
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
    }
    level *= 0.9;
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    update((now - start) / 1000, level, gaze.value(now), window.novaFrames?.quality ?? 1, dt);
    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  return {
    setLevel(value) { level = Math.max(level, Math.min(1, Number(value) || 0)); },
    setGaze(value) { gaze.fromHand(value); },
    stop() {
      running = false;
      gaze.stop();
      scene.traverse((object) => { object.geometry?.dispose(); object.material?.dispose(); });
      renderer.dispose();
      renderer.forceContextLoss();
    },
  };
}
