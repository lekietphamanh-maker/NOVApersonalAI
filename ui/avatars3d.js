// The Roommasters in real 3D (three.js, the copy creative mode already ships, served at /three/), each a Norse sign:
// Dia's triquetra, Memo's ravens Huginn and Muninn, Geo's globe before Yggdrasil, Iris's winged crest with the eye on
// top, Faba's Mjolnir, Max's wolf Fenrir and Sentry's valknut. Nova keeps her orb. Same handle as the flat avatars
// ({ setLevel, setGaze, stop }); avatars.js falls back to those when WebGL or this module is missing.
// Particle counts follow the HUD frame clock's quality, so a slow PC draws fewer points instead of dropping frames.
import * as THREE from "/three/three.module.js";
import { heartbeat, createGaze } from "./avatars.js";
import {
  IRIS_EYE, fibonacciSphere, flappingRaven, graticule, irisCrest, irisFibres, lightningBolt, mjolnir, particleBudget,
  polylineSegments, ravenOutline, ribbonLoop, seeded, triquetra, valknut, wolfHead, yggdrasil,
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

const flat = (points) => Float32Array.from(points.flat());

// ---------- Dia: the triquetra, three loops woven through a circle; light runs the knot, faster as she talks ----------
function dia(color, root) {
  const { knot, ring } = triquetra(), PULSES = 24;
  const loops = linesOf(polylineSegments(knot, true), color, 0.85), circleLine = linesOf(polylineSegments(ring, true), color, 0.45);
  const glow = pointsOf(flat(knot), color, 0.05, 0.5);
  const sparks = pointsOf(new Float32Array(PULSES * 3), 0xffffff, 0.12);
  root.add(circleLine, loops, glow, sparks);
  return (t, level, gaze) => {
    root.rotation.set(Math.sin(t * 0.4) * 0.3, Math.sin(t * 0.3) * 0.45 + (gaze - 0.5) * 0.8, t * 0.12);
    loops.material.opacity = 0.6 + 0.4 * level;
    circleLine.material.opacity = 0.3 + 0.3 * (0.5 + 0.5 * Math.sin(t * 1.5));
    const at = sparks.geometry.attributes.position.array;
    for (let i = 0; i < PULSES; i++) {
      const point = knot[Math.floor(((t * (0.08 + level * 0.15) + i / PULSES) % 1) * knot.length)];
      at.set(point, i * 3);
    }
    sparks.geometry.attributes.position.needsUpdate = true;
  };
}

// ---------- Memo: Huginn and Muninn, thought and memory, circling each other and leaving stardust behind ----------
function memo(color, root) {
  const outline = ravenOutline(), TRAIL = 140, random = seeded(42);
  const ravens = [0, Math.PI].map((phase) => {
    const body = linesOf(new Float32Array(outline.length * 3), color, 0.95, THREE.LineLoop);
    const fill = pointsOf(new Float32Array(outline.length * 3), 0xffffff, 0.035, 0.7);
    const bird = new THREE.Group();
    bird.add(body, fill);
    bird.scale.setScalar(0.62);
    root.add(bird);
    return { bird, body, fill, phase, trail: Array.from({ length: TRAIL }, () => [0, 0, 0]) };
  });
  const dust = pointsOf(new Float32Array(TRAIL * 2 * 3), color, 0.03, 0.8);
  const path = linesOf(circle(0.62), color, 0.14, THREE.Line);
  const jitter = Float32Array.from({ length: TRAIL * 6 }, () => (random() - 0.5) * 0.06);
  root.add(dust, path);
  root.rotation.x = -0.9;  // the orbit is a tilted ring, so you see them fly round
  return (t, level, gaze, quality) => {
    root.rotation.y = (gaze - 0.5) * 0.9;
    const speed = 0.7 + level * 0.8;
    ravens.forEach((raven, k) => {
      const a = t * speed + raven.phase, wobble = 0.08 * Math.sin(t * 1.3 + k);
      raven.bird.position.set(Math.cos(a) * 0.62, Math.sin(a) * 0.62, wobble);
      raven.bird.rotation.z = a + Math.PI / 2;  // beak along the orbit
      const shape = flat(flappingRaven(outline, Math.sin(t * 7 + k * 1.7)));
      raven.body.geometry.attributes.position.array.set(shape);
      raven.fill.geometry.attributes.position.array.set(shape);
      raven.body.geometry.attributes.position.needsUpdate = raven.fill.geometry.attributes.position.needsUpdate = true;
      raven.trail.pop();
      raven.trail.unshift([raven.bird.position.x, raven.bird.position.y, raven.bird.position.z]);
    });
    const at = dust.geometry.attributes.position.array;
    ravens.forEach((raven, k) => raven.trail.forEach((point, i) => {
      const spread = 1 + i * 0.04, o = (k * TRAIL + i) * 3;
      at.set([point[0] + jitter[o] * spread, point[1] + jitter[o + 1] * spread, point[2] + jitter[o + 2] * spread], o);
    }));
    dust.geometry.attributes.position.needsUpdate = true;
    budget(dust, TRAIL * 2, quality);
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
  const tree = linesOf(yggdrasil(), color, 0.38);  // the world tree stands behind the world
  tree.position.set(0, 0.05, -0.9);
  tree.scale.setScalar(1.25);
  globe.rotation.z = orbit.rotation.z = 0.41;  // the Earth's tilt; the tree stays upright
  root.add(tree, globe, orbit);
  return (t, level, gaze, quality) => {
    globe.rotation.y = t * 0.25 + (gaze - 0.5) * 0.6;
    tree.rotation.y = Math.sin(t * 0.2) * 0.25;
    tree.material.opacity = 0.3 + 0.25 * level + 0.08 * Math.sin(t * 0.9);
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

// ---------- Iris: the ravens' wings round a staff, her eye on top; the pupil is the live camera when there is one ----------
function iris(color, root, canvas) {
  const crest = irisCrest(), eye = new THREE.Group(), FIBRES = 120;
  const wings = linesOf(crest.wings, color, 0.75), staff = linesOf(crest.staff, color, 0.85), lid = linesOf(crest.lid, color, 0.9);
  const fibres = linesOf(irisFibres(FIBRES, IRIS_EYE.pupil, IRIS_EYE.iris), color, 0.55);
  const rim = linesOf(circle(IRIS_EYE.iris), color, 0.9, THREE.Line), inner = linesOf(circle(IRIS_EYE.pupil), color, 0.9, THREE.Line);
  const pupil = new THREE.Mesh(new THREE.CircleGeometry(IRIS_EYE.pupil, 40), new THREE.MeshBasicMaterial({ color: 0x02070b }));
  pupil.position.z = 0.13;
  const glint = pointsOf(new Float32Array([0.05, 0.05, 0.2]), 0xffffff, 0.14);
  eye.add(fibres, rim, inner, pupil, glint);
  eye.position.y = IRIS_EYE.y;
  root.add(wings, staff, lid, eye);
  const video = () => canvas.parentElement?.querySelector("video");
  return (t, level, gaze) => {
    const live = (video()?.readyState ?? 0) >= 2;
    pupil.visible = glint.visible = !live;  // with the camera on, the pupil is a hole the live picture shows through
    eye.rotation.set(Math.sin(t * 0.7) * 0.06, (gaze - 0.5) * 0.5, t * 0.15);
    fibres.scale.setScalar(1 + 0.05 * Math.sin(t * 5) * (1 + level * 3));
    fibres.material.opacity = 0.4 + 0.4 * level;
    wings.scale.x = 1 + 0.03 * Math.sin(t * 1.6) + 0.05 * level;  // the wings breathe, opening as she talks
    wings.material.opacity = 0.55 + 0.35 * level;
  };
}

// ---------- Nova's own orb: a bright core with ribbons looping around it, sparks flying off ----------
function orb(color, root) {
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

// ---------- Faba: Mjolnir, turning slowly; lightning cracks off the head, more of it as she talks ----------
function faba(color, root) {
  const hammer = linesOf(mjolnir(), color, 0.9), random = seeded(17), BOLTS = 4;
  const bolts = Array.from({ length: BOLTS }, () => linesOf(new Float32Array(7 * 6), 0xffffff, 0));
  const glow = pointsOf(fibonacciSphere(220, 0.3).map((v, i) => v * (1 + (i % 7) * 0.2) + (i % 3 === 1 ? 0.5 : 0)), color, 0.04, 0.5);
  hammer.rotation.z = -0.35;
  root.add(glow, hammer, ...bolts);
  let nextStrike = 0;
  return (t, level, gaze) => {
    hammer.rotation.y = t * 0.5 + (gaze - 0.5) * 0.6;
    glow.rotation.y = -t * 0.3;
    if (t > nextStrike) {  // new bolts from the head out into the air
      nextStrike = t + 0.12 + random() * (0.5 - level * 0.35);
      bolts.forEach((bolt) => {
        const from = [(random() - 0.5) * 1.1, 0.5 + (random() - 0.5) * 0.4, (random() - 0.5) * 0.4];
        const angle = random() * TAU, reach = 0.4 + random() * 0.4;
        const to = [from[0] + Math.cos(angle) * reach, from[1] + Math.sin(angle) * reach, from[2]];
        bolt.geometry.attributes.position.array.set(lightningBolt(from, to, random));
        bolt.geometry.attributes.position.needsUpdate = true;
        bolt.material.opacity = random() < 0.45 + level * 0.5 ? 0.95 : 0;
        bolt.rotation.copy(hammer.rotation);
      });
    }
    bolts.forEach((bolt) => { bolt.material.opacity *= 0.88; });
    hammer.material.opacity = 0.75 + 0.25 * level;
  };
}

// ---------- Max: Fenrir, the wolf's head; his eyes and breath keep the heartbeat, the chain rings keep turning ----------
function max(color, root) {
  const { edges, eyes } = wolfHead(), DUST = 260;
  const head = linesOf(edges, color, 0.85), joints = pointsOf(edges, color, 0.05, 0.8);
  const eyeGlow = pointsOf(flat(eyes), 0xffffff, 0.22);
  const dust = pointsOf(fibonacciSphere(DUST, 1.25).map((v, i) => v * (0.85 + ((i * 7919) % 100) / 300)), color, 0.025, 0.6);
  const wolf = new THREE.Group();
  wolf.add(head, joints, eyeGlow);
  const rings = [0.3, 1.35, 2.4].map((turn, i) => {  // Gleipnir, the binding: rings that never stop moving
    const ring = linesOf(circle(1.08 + i * 0.07), color, 0.3, THREE.Line), tilt = new THREE.Group(), around = new THREE.Group();
    tilt.rotation.x = 1.15;
    around.rotation.z = turn;
    tilt.add(ring); around.add(tilt); root.add(around);
    return ring;
  });
  root.add(dust, wolf);
  return (t, level, gaze, quality) => {
    const beat = heartbeat(t);
    wolf.scale.setScalar(0.96 + 0.04 * beat + 0.05 * level);
    wolf.rotation.y = Math.sin(t * 0.5) * 0.35 + (gaze - 0.5) * 0.7;
    wolf.rotation.x = Math.sin(t * 0.35) * 0.08;
    eyeGlow.material.size = 0.14 + 0.16 * beat + 0.1 * level;
    head.material.opacity = 0.65 + 0.3 * beat;
    rings.forEach((ring, i) => { ring.rotation.z = t * (0.2 + i * 0.12) * (i % 2 ? -1 : 1); ring.material.opacity = 0.2 + 0.25 * beat; });
    dust.rotation.y = t * 0.05;
    budget(dust, DUST, quality);
  };
}

// ---------- Sentry: the valknut, three triangles through each other, turning on its own axis ----------
function sentry(color, root) {
  const knot = linesOf(valknut(), color, 0.95), corners = pointsOf(valknut(), color, 0.03, 0.5);
  const core = pointsOf(new Float32Array([0, 0, 0]), 0xfff1dc, 0.7);
  root.add(core, knot, corners);
  return (t, level, gaze) => {
    knot.rotation.y = corners.rotation.y = Math.sin(t * 0.6) * 0.6 + (gaze - 0.5) * 0.6;
    knot.rotation.z = corners.rotation.z = t * 0.15;
    core.material.opacity = 0.35 + 0.35 * (0.5 + 0.5 * Math.sin(t * 2.2)) + 0.3 * level;
  };
}

const SCENES = { dia, memo, world: geo, vision: iris, forge: faba, nova: orb, max, sentry };  // keep in step with AVATARS_3D in avatars.js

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
    const dt = Math.min(0.1, Math.max(0, (now - last) / 1000));  // the first rAF timestamp can precede `start`/`last`
    last = now;
    update(Math.max(0, (now - start) / 1000), level, gaze.value(now), window.novaFrames?.quality ?? 1, dt);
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
