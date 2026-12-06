// Each room agent's avatar, drawn on the room-stage sigil canvas: a Norse sign per Roommaster (avatarshapes.js holds the
// shapes), recolored to the agent's theme. These flat ones are pure canvas; avatars3d.js draws the Roommasters in 3D
// when WebGL works, and these are the fallback. createAvatar(id, canvas, rgb) returns
// { setLevel, setGaze, stop }: setLevel(0..1) is the live mic level so the avatar reacts when the owner talks;
// setGaze(0..1) is where the owner's hand is (left..right) from the webcam gesture tracker; stop() ends the animation.

import { IRIS_EYE, flappingRaven, irisCrest, lightningBolt, mjolnir, polylineSegments, ravenOutline, triquetra, valknut,
  wolfHead, yggdrasil } from "./avatarshapes.js";

function setup(canvas) {
  const context = canvas.getContext("2d");
  const resize = () => {
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    const box = canvas.getBoundingClientRect();
    const size = Math.max(1, Math.min(box.width, box.height));
    canvas.width = canvas.height = Math.round(size * ratio);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    return size;
  };
  return { context, resize };
}

const TAU = Math.PI * 2;
const rnd = (seed) => { let s = seed; return () => (s = (s * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff; };

const WORLD_SPAN = 2.648;  // the 3D avatars' camera sees 2.648 units top to bottom: the flat ones use the same scale

/** Segment pairs drawn flat: turned `spinY` round the vertical axis, centred, y up; brighter where they come forward. */
function drawSegments(context, size, segments, rgb, { alpha = 0.8, width = 1.4, spinY = 0, scale = 1, x = 0, y = 0, angle = 0 } = {}) {
  const unit = (size / WORLD_SPAN) * scale, c = Math.cos(spinY), s = Math.sin(spinY), ca = Math.cos(angle), sa = Math.sin(angle);
  const place = (i) => {
    const px = segments[i] * c + segments[i + 2] * s, py = segments[i + 1], depth = -segments[i] * s + segments[i + 2] * c;
    return [size / 2 + (x + px * ca - py * sa) * unit, size / 2 - (y + px * sa + py * ca) * unit, depth];
  };
  context.lineWidth = width;
  for (let i = 0; i < segments.length; i += 6) {
    const [x0, y0, d0] = place(i), [x1, y1, d1] = place(i + 3);
    context.strokeStyle = `rgba(${rgb}, ${Math.min(1, alpha * (0.75 + 0.5 * (d0 + d1)))})`;
    context.beginPath(); context.moveTo(x0, y0); context.lineTo(x1, y1); context.stroke();
  }
}
const glowAt = (context, x, y, radius, rgb, strength) => {
  const glow = context.createRadialGradient(x, y, 0, x, y, radius);
  glow.addColorStop(0, `rgba(255, 255, 255, ${strength})`); glow.addColorStop(0.4, `rgba(${rgb}, ${strength * 0.7})`);
  glow.addColorStop(1, `rgba(${rgb}, 0)`);
  context.fillStyle = glow; context.beginPath(); context.arc(x, y, radius, 0, TAU); context.fill();
};

// Dia — the triquetra: three loops woven through a circle, light running the knot.
function diaScene() {
  const { knot, ring } = triquetra(120), loops = polylineSegments(knot, true), circle = polylineSegments(ring, true);
  return (context, size, rgb, t, level) => {
    const spinY = Math.sin(t * 0.3) * 0.5;
    drawSegments(context, size, circle, rgb, { alpha: 0.35, spinY, angle: t * 0.12 });
    drawSegments(context, size, loops, rgb, { alpha: 0.65 + 0.35 * level, width: 2, spinY, angle: t * 0.12 });
    for (let i = 0; i < 6; i++) {
      const [px, py, pz] = knot[Math.floor(((t * 0.1 + i / 6) % 1) * knot.length)];
      const x = px * Math.cos(spinY) + pz * Math.sin(spinY), a = t * 0.12, unit = size / WORLD_SPAN;
      glowAt(context, size / 2 + (x * Math.cos(a) - py * Math.sin(a)) * unit, size / 2 - (x * Math.sin(a) + py * Math.cos(a)) * unit,
        6 + level * 6, rgb, 0.9);
    }
  };
}

// Memo — Huginn and Muninn, thought and memory, circling each other on a tilted ring.
function memoScene() {
  const outline = ravenOutline();
  return (context, size, rgb, t, level, gaze) => {
    for (const phase of [0, Math.PI]) {
      const a = t * (0.7 + level * 0.8) + phase, flap = Math.sin(t * 7 + phase);
      const bird = flappingRaven(outline, flap).map(([x, y, z]) => [x, y * (1 - 0.35 * Math.abs(flap)), z]);
      const x = Math.cos(a) * 0.62 + (gaze - 0.5) * 0.3, y = Math.sin(a) * 0.62 * 0.42;
      drawSegments(context, size, polylineSegments(bird, true), rgb, { alpha: 0.9, width: 1.6, scale: 0.62, x: x / 0.62, y: y / 0.62,
        angle: Math.atan2(Math.cos(a) * 0.42, -Math.sin(a)) });
    }
  };
}

// Geo — the globe itself, gold like the map's gold globe, before Yggdrasil: a wireframe sphere whose lat/long lines ripple
// when she talks, glowing into her room's colour. The dock zooms it to the real map.
const GEO_GOLD = "255, 196, 90";
const WORLD_TREE = yggdrasil();
function geo(context, size, rgb, t, level) {
  const cx = size / 2, cy = size / 2, r = size * 0.4;
  drawSegments(context, size, WORLD_TREE, rgb, { alpha: 0.32 + 0.2 * level, spinY: Math.sin(t * 0.2) * 0.25, scale: 1.1 });
  context.strokeStyle = `rgba(${GEO_GOLD}, 0.7)`; context.lineWidth = 1;
  for (let lat = -4; lat <= 4; lat++) {
    const a = (lat / 5) * Math.PI / 2, ry = Math.cos(a), yy = cy + r * Math.sin(a);
    const wob = 1 + 0.04 * Math.sin(t * 4 + lat) * (1 + level * 4);
    context.globalAlpha = 0.3 + 0.4 * ry; context.beginPath();
    context.ellipse(cx, yy, r * ry * wob, r * 0.12 * ry, 0, 0, TAU); context.stroke();
  }
  for (let lon = 0; lon < 6; lon++) {
    const spin = t * 0.3 + (lon / 6) * Math.PI;
    context.globalAlpha = 0.25; context.beginPath();
    context.ellipse(cx, cy, Math.abs(Math.cos(spin)) * r, r, 0, 0, TAU); context.stroke();
  }
  context.globalAlpha = 1;
  const glow = context.createRadialGradient(cx, cy, r * 0.2, cx, cy, r * (1 + level));
  glow.addColorStop(0, `rgba(${GEO_GOLD}, ${0.22 + level * 0.3})`); glow.addColorStop(0.6, `rgba(${rgb}, ${0.12 + level * 0.2})`);
  glow.addColorStop(1, `rgba(${rgb}, 0)`);
  context.fillStyle = glow; context.beginPath(); context.arc(cx, cy, r * (1 + level), 0, TAU); context.fill();
}

// Nova's orb (the room corner) — a bright ring, a sparkling core inside it and loose ribbons that swirl round it;
// everything brightens and swells with the voice.
function novaOrbScene() {
  const random = rnd(21);
  const sparks = Array.from({ length: 90 }, () => ({ a: random() * TAU, r: Math.sqrt(random()) * 0.17, speed: 0.2 + random() * 0.6 }));
  const ribbons = Array.from({ length: 6 }, (_, index) => ({ tilt: index * 0.55, rx: 0.3 + random() * 0.12, ry: 0.1 + random() * 0.12,
    speed: (index % 2 ? -1 : 1) * (0.15 + random() * 0.2), wobble: random() * TAU }));
  return (context, size, rgb, t, level) => {
    const cx = size / 2, cy = size / 2, swell = 1 + level * 0.25;
    context.lineWidth = 1.2;
    for (const ribbon of ribbons) {  // the ribbons, each a loose loop that keeps turning
      context.save(); context.translate(cx, cy); context.rotate(ribbon.tilt + t * ribbon.speed);
      for (let strand = 0; strand < 3; strand++) {
        context.strokeStyle = strand === 1 ? `rgba(255, 255, 255, ${0.18 + level * 0.3})` : `rgba(${rgb}, ${0.22 + level * 0.3})`;
        context.beginPath();
        for (let step = 0; step <= 64; step++) {
          const a = (step / 64) * TAU, wave = 1 + 0.08 * Math.sin(a * 3 + t * 1.3 + ribbon.wobble + strand);
          const x = Math.cos(a) * ribbon.rx * size * wave * swell, y = Math.sin(a) * (ribbon.ry + strand * 0.01) * size * wave * swell;
          if (step === 0) context.moveTo(x, y); else context.lineTo(x, y);
        }
        context.stroke();
      }
      context.restore();
    }
    const ringR = size * 0.2 * swell;  // the bright ring
    const halo = context.createRadialGradient(cx, cy, ringR * 0.7, cx, cy, ringR * 1.5);
    halo.addColorStop(0, `rgba(${rgb}, 0)`); halo.addColorStop(0.45, `rgba(${rgb}, ${0.55 + level * 0.35})`); halo.addColorStop(1, `rgba(${rgb}, 0)`);
    context.fillStyle = halo; context.beginPath(); context.arc(cx, cy, ringR * 1.5, 0, TAU); context.fill();
    context.strokeStyle = `rgba(255, 245, 235, ${0.75 + level * 0.25})`; context.lineWidth = 3;
    context.beginPath(); context.arc(cx, cy, ringR, 0, TAU); context.stroke();
    for (const spark of sparks) {  // the core: a cloud of sparks turning inside the ring
      const a = spark.a + t * spark.speed;
      context.fillStyle = `rgba(255, 255, 255, ${0.4 + 0.5 * Math.sin(t * 3 + spark.a * 7) ** 2})`;
      context.fillRect(cx + Math.cos(a) * spark.r * size * swell - 0.8, cy + Math.sin(a) * spark.r * size * swell - 0.8, 1.6, 1.6);
    }
  };
}

// Faba — Mjolnir turning slowly, lightning cracking off the head.
function fabaScene() {
  const hammer = mjolnir(), random = rnd(17);
  let bolts = [], nextStrike = 0;
  return (context, size, rgb, t, level) => {
    const spinY = t * 0.5;
    drawSegments(context, size, hammer, rgb, { alpha: 0.8 + 0.2 * level, width: 1.6, spinY, angle: 0.35 });
    if (t > nextStrike) {
      nextStrike = t + 0.15 + random() * (0.5 - level * 0.35);
      bolts = Array.from({ length: 3 }, () => {
        const from = [(random() - 0.5) * 1.1, 0.5, 0], angle = random() * TAU, reach = 0.4 + random() * 0.4;
        return random() < 0.45 + level * 0.5 ? lightningBolt(from, [from[0] + Math.cos(angle) * reach, 0.5 + Math.sin(angle) * reach, 0], random) : null;
      }).filter(Boolean);
    }
    for (const bolt of bolts) drawSegments(context, size, bolt, "255, 255, 255", { alpha: 0.9, angle: 0.35 });
  };
}

// Sentry — the valknut, three triangles through each other, round a hot core. It only shows in Max mode.
function sentryScene() {
  const knot = valknut();
  return (context, size, rgb, t, level) => {
    glowAt(context, size / 2, size / 2, size * (0.12 + level * 0.06), rgb, 0.5 + 0.3 * Math.sin(t * 2.2) ** 2);
    drawSegments(context, size, knot, rgb, { alpha: 0.95, width: 1.8, spinY: Math.sin(t * 0.6) * 0.6, angle: t * 0.15 });
  };
}

// A heartbeat: a strong "lub" and a softer "dub", about 66 beats a minute. 0..~1. Exported for the tests.
export function heartbeat(t) {
  const phase = (t * 1.1) % 1;
  return Math.exp(-(((phase - 0.02) / 0.045) ** 2)) + 0.65 * Math.exp(-(((phase - 0.2) / 0.05) ** 2));
}

// Max — Fenrir, the wolf's head: his eyes and breath keep the heartbeat; the chain rings round him never stop.
function maxScene() {
  const { edges, eyes } = wolfHead();
  const rings = [[0.43, 0.39, -0.3, 0.05], [0.4, 0.45, 0.4, -0.04], [0.47, 0.12, -0.15, 0.03]];
  return (context, size, rgb, t, level) => {
    const cx = size / 2, cy = size / 2, beat = heartbeat(t), spinY = Math.sin(t * 0.5) * 0.35;
    for (const [rx, ry, tilt, speed] of rings) {
      context.save(); context.translate(cx, cy); context.rotate(tilt + t * speed);
      context.strokeStyle = `rgba(${rgb}, ${0.14 + 0.12 * beat})`; context.lineWidth = 2;
      context.beginPath(); context.ellipse(0, 0, rx * size, ry * size, 0, 0, TAU); context.stroke();
      context.restore();
    }
    drawSegments(context, size, edges, rgb, { alpha: 0.65 + 0.3 * beat, width: 1.6, spinY, scale: 0.96 + 0.04 * beat });
    const unit = size / WORLD_SPAN;
    for (const [x, y, z] of eyes) {
      glowAt(context, cx + (x * Math.cos(spinY) + z * Math.sin(spinY)) * unit, cy - y * unit, 5 + 9 * beat + 6 * level, rgb, 0.95);
    }
  };
}

// Iris — the ravens' winged crest round a staff, the eye on top. Its pupil is the live camera when it is there (a
// <video> layered under the canvas, see .iris-pupil); without a camera the pupil is a drawn well.
const CREST = irisCrest();
function iris(context, size, rgb, t, level, hasVideo) {
  const unit = size / WORLD_SPAN, ex = size / 2, ey = size / 2 - IRIS_EYE.y * unit;
  drawSegments(context, size, CREST.wings, rgb, { alpha: 0.55 + 0.35 * level, scale: 1 + 0.02 * Math.sin(t * 1.6) });
  drawSegments(context, size, CREST.staff, rgb, { alpha: 0.85 });
  drawSegments(context, size, CREST.lid, rgb, { alpha: 0.9, width: 1.8 });
  for (let i = 0; i < 48; i++) {
    const a = (i / 48) * TAU + t * 0.15, wob = 1 + 0.06 * Math.sin(t * 5 + i) * (1 + level * 3);
    context.strokeStyle = `rgba(${rgb}, ${0.25 + 0.3 * (0.5 + 0.5 * Math.sin(i))})`; context.lineWidth = 1;
    context.beginPath(); context.moveTo(ex + Math.cos(a) * IRIS_EYE.pupil * unit, ey + Math.sin(a) * IRIS_EYE.pupil * unit);
    context.lineTo(ex + Math.cos(a) * IRIS_EYE.iris * unit * wob, ey + Math.sin(a) * IRIS_EYE.iris * unit * wob); context.stroke();
  }
  context.strokeStyle = `rgba(${rgb}, 0.9)`; context.lineWidth = 2;
  context.beginPath(); context.arc(ex, ey, IRIS_EYE.pupil * unit, 0, TAU); context.stroke();
  if (!hasVideo) {
    const well = context.createRadialGradient(ex, ey, 1, ex, ey, IRIS_EYE.pupil * unit);
    well.addColorStop(0, `rgba(${rgb}, 0.9)`); well.addColorStop(0.5, "#04121a"); well.addColorStop(1, "#02070b");
    context.fillStyle = well; context.beginPath(); context.arc(ex, ey, IRIS_EYE.pupil * unit, 0, TAU); context.fill();
  }
}

const HAND_FRESH_MS = 1500;  // a hand seen this recently steers the avatar; otherwise the mouse does

/** Where the owner is, left (0) to right (1): their hand from the webcam when fresh, else the mouse when `followMouse`. */
export function createGaze(followMouse) {
  let pointerGaze = 0.5, handGaze = 0.5, handAt = -Infinity;
  const onMove = (event) => { pointerGaze = Math.min(1, Math.max(0, event.clientX / window.innerWidth)); };
  if (followMouse) window.addEventListener("pointermove", onMove);
  return {
    fromHand(value) { handGaze = Math.min(1, Math.max(0, Number(value) || 0)); handAt = performance.now(); },
    value: (now) => (now - handAt < HAND_FRESH_MS ? handGaze : pointerGaze),
    stop() { if (followMouse) window.removeEventListener("pointermove", onMove); },
  };
}

let webglWorks;
function webglAvailable() {
  if (webglWorks === undefined) {
    try {
      const probe = document.createElement("canvas").getContext("webgl2");
      webglWorks = Boolean(probe);
      probe?.getExtension("WEBGL_lose_context")?.loseContext();
    } catch { webglWorks = false; }
  }
  return webglWorks;
}

const AVATARS_3D = new Set(["dia", "memo", "world", "vision", "forge", "nova", "max", "sentry"]);

/** The avatar for `id` on `canvas`: in 3D when WebGL works, drawn flat otherwise (or if three.js fails to load). */
export function createAvatar(id, canvas, rgb) {
  if (!AVATARS_3D.has(id) || !webglAvailable()) return createFlatAvatar(id, canvas, rgb);
  let inner = null, stopped = false;
  import("./avatars3d.js")
    .then((module) => module.createAvatar3d(id, canvas, rgb))
    .catch((error) => {
      console.warn(`3D avatar for ${id} could not start, drawing it flat:`, error);
      const flat = canvas.cloneNode();  // a canvas that tried WebGL can't give a 2D context any more
      canvas.replaceWith(flat);
      return createFlatAvatar(id, flat, rgb);
    })
    .then((made) => { inner = made; if (stopped) made.stop(); });
  return {
    setLevel(value) { inner?.setLevel(value); },
    setGaze(value) { inner?.setGaze(value); },
    stop() { stopped = true; inner?.stop(); },
  };
}

export function createFlatAvatar(id, canvas, rgb) {
  const { context, resize } = setup(canvas);
  const scenes = { dia: diaScene, memo: memoScene, max: maxScene, forge: fabaScene, sentry: sentryScene, nova: novaOrbScene };
  const scene = scenes[id]?.() || null;
  let running = true, level = 0;
  const start = performance.now(), gaze = createGaze(id === "memo");
  const hasVideo = () => {
    const video = canvas.parentElement && canvas.parentElement.querySelector("video");
    return Boolean(video && video.readyState >= 2);
  };

  function frame(now) {
    if (!running) return;
    const size = resize();
    const t = (now - start) / 1000;
    context.clearRect(0, 0, size, size);
    level *= 0.9;  // ease the level down between updates so it pulses, not flickers
    if (scene) scene(context, size, rgb, t, level, gaze.value(now));
    else if (id === "world") geo(context, size, rgb, t, level);
    else if (id === "vision") iris(context, size, rgb, t, level, hasVideo());
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  return {
    setLevel(value) { level = Math.max(level, Math.min(1, Number(value) || 0)); },
    setGaze(value) { gaze.fromHand(value); },
    stop() { running = false; gaze.stop(); },
  };
}

// The avatar id for a room — "today" is Dia, "brain" is Memo; the rest match their room id.
export function avatarId(roomId) {
  return { today: "dia", brain: "memo" }[roomId] || roomId;
}
