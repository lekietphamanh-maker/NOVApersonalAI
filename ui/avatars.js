// Each room agent's avatar, drawn on the room-stage sigil canvas. One renderer per agent, from the owner's references,
// recolored to the agent's theme. These flat ones are pure canvas; avatars3d.js draws the Roommasters in 3D when WebGL
// works, and these are the fallback. createAvatar(id, canvas, rgb) returns
// { setLevel, setGaze, stop }: setLevel(0..1) is the live mic level so the avatar reacts when the owner talks;
// setGaze(0..1) is where the owner's hand is (left..right) from the webcam gesture tracker; stop() ends the animation.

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

// Dia — a firing neural web: nodes wired to their neighbours, pulses running the wires, the whole net brighter as she talks.
function dia(context, size, rgb, t, level) {
  const random = rnd(7), n = 34, nodes = [];
  for (let i = 0; i < n; i++) nodes.push([0.1 + random() * 0.8, 0.1 + random() * 0.8, random()]);
  const px = (v) => v * size;
  context.lineWidth = 1;
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
    const dx = nodes[i][0] - nodes[j][0], dy = nodes[i][1] - nodes[j][1], d = Math.hypot(dx, dy);
    if (d > 0.26) continue;
    const pulse = 0.5 + 0.5 * Math.sin(t * 2 + (nodes[i][2] + nodes[j][2]) * 9);
    context.strokeStyle = `rgba(${rgb}, ${(0.05 + 0.18 * pulse) * (0.6 + level)})`;
    context.beginPath(); context.moveTo(px(nodes[i][0]), px(nodes[i][1])); context.lineTo(px(nodes[j][0]), px(nodes[j][1])); context.stroke();
  }
  for (const [x, y, seed] of nodes) {
    const fire = 0.5 + 0.5 * Math.sin(t * 3 + seed * 20);
    context.fillStyle = `rgba(${rgb}, ${0.5 + 0.5 * fire})`;
    context.beginPath(); context.arc(px(x), px(y), (1.4 + 2.4 * fire) * (1 + level), 0, TAU); context.fill();
  }
}

// Where Memo's stardust settles: horizontal scan-lines across the head (like the reference), the head's outline, the
// neck and the shoulders. Normalized 0..1; kind 0 = head (turns with the hand), 1 = body. Exported for the tests.
export function humanoidTargets() {
  const targets = [];
  const hx = 0.5, hy = 0.34, rx = 0.13, ry = 0.17;
  for (let row = 0; row <= 22; row++) {
    const v = -1 + (2 * row) / 22, y = hy + v * ry, w = rx * Math.sqrt(Math.max(0, 1 - v * v));
    const n = Math.max(4, Math.round(w * 260));
    for (let i = 0; i <= n; i++) { const u = -1 + (2 * i) / n; targets.push([hx + u * w, y + Math.sin(u * 3) * 0.004, 0]); }
  }
  for (let i = 0; i < 90; i++) { const a = (i / 90) * TAU; targets.push([hx + Math.cos(a) * rx * 1.03, hy + Math.sin(a) * ry * 1.03, 0]); }
  for (let row = 0; row <= 5; row++) {
    for (let i = 0; i <= 12; i++) targets.push([0.455 + (0.09 * i) / 12, 0.52 + row * 0.014, 1]);
  }
  for (let row = 0; row <= 14; row++) {
    const f = row / 14, y = 0.6 + f * 0.26, w = 0.07 + Math.min(1, f * 1.6) * 0.3, n = Math.round(w * 220);
    for (let i = 0; i <= n; i++) { const u = -1 + (2 * i) / n; targets.push([0.5 + u * w, y + u * u * 0.05 * (1 - f * 0.3), 1]); }
  }
  return targets;
}

// Memo — stardust pours out of a small orb and assembles into a humanoid each time he is called; a warm core glows in
// his face, listening rings pulse when the owner talks, and his head turns toward the owner's hand.
function memoScene() {
  const random = rnd(42);
  const dust = humanoidTargets().map(([x, y, kind]) => ({
    x, y, kind, delay: random() * 1.8, side: (random() - 0.5) * 0.9, twinkle: random() * TAU,
    warm: kind === 0 && Math.hypot((x - 0.5) / 0.1, (y - 0.37) / 0.11) < 1,
  }));
  const ORB_X = 0.5, ORB_Y = 0.9, FLIGHT = 1.4;
  return (context, size, rgb, t, level, gaze) => {
    const assembled = Math.min(1, t / 3.3), turn = gaze - 0.5;
    // the orb the dust comes out of: bright while assembling, a faint ember after
    const orbR = size * (0.05 + 0.03 * (1 - assembled));
    const orb = context.createRadialGradient(ORB_X * size, ORB_Y * size, 1, ORB_X * size, ORB_Y * size, orbR * 2.4);
    orb.addColorStop(0, `rgba(255, 255, 255, ${0.9 - assembled * 0.6})`); orb.addColorStop(0.35, `rgba(${rgb}, ${0.8 - assembled * 0.5})`);
    orb.addColorStop(1, `rgba(${rgb}, 0)`);
    context.fillStyle = orb; context.beginPath(); context.arc(ORB_X * size, ORB_Y * size, orbR * 2.4, 0, TAU); context.fill();
    // listening rings around the head once he is whole
    if (assembled > 0.9) for (let ring = 1; ring <= 3; ring++) {
      const phase = (t * 0.45 + ring / 3) % 1;
      context.strokeStyle = `rgba(${rgb}, ${(1 - phase) * (0.06 + level * 0.45)})`; context.lineWidth = 1.5;
      context.beginPath(); context.arc(size * 0.5, size * 0.34, size * (0.2 + phase * 0.28), 0, TAU); context.stroke();
    }
    for (const mote of dust) {
      const k = Math.min(1, Math.max(0, (t - mote.delay) / FLIGHT));
      if (k <= 0) continue;
      const eased = 1 - Math.pow(1 - k, 3);
      let tx = mote.x;
      if (mote.kind === 0) tx = 0.5 + (tx - 0.5) * (1 - Math.abs(turn) * 0.2) + turn * 0.07;  // the head turns to the hand
      const cx = (ORB_X + tx) / 2 + mote.side * 0.35, cy = Math.min(ORB_Y, mote.y) - 0.15;
      const u = eased;
      const x = (1 - u) * (1 - u) * ORB_X + 2 * (1 - u) * u * cx + u * u * tx;
      const y = (1 - u) * (1 - u) * ORB_Y + 2 * (1 - u) * u * cy + u * u * mote.y;
      const shimmer = k >= 1 ? 0.55 + 0.45 * Math.sin(t * 2.4 + mote.twinkle + mote.y * 18) : 0.9;
      context.fillStyle = mote.warm ? `rgba(255, 170, 80, ${shimmer})` : `rgba(${rgb}, ${shimmer})`;
      const dot = mote.warm ? 1.8 : 1.3;
      context.fillRect(x * size - dot / 2, y * size - dot / 2, dot, dot);
    }
    if (assembled > 0.6) {  // the warm core in his face breathes with the voice
      const face = context.createRadialGradient(size * (0.5 + turn * 0.07), size * 0.37, 1, size * 0.5, size * 0.37, size * 0.11);
      face.addColorStop(0, `rgba(255, 175, 85, ${(0.35 + level * 0.5) * assembled})`); face.addColorStop(1, "rgba(255, 140, 60, 0)");
      context.fillStyle = face; context.beginPath(); context.arc(size * 0.5, size * 0.37, size * 0.11, 0, TAU); context.fill();
    }
  };
}

// Geo — the globe itself, gold like the map's gold globe: a wireframe sphere whose lat/long lines ripple when she talks,
// glowing into her room's colour. The dock zooms it to the real map.
const GEO_GOLD = "255, 196, 90";
function geo(context, size, rgb, t, level) {
  const cx = size / 2, cy = size / 2, r = size * 0.4;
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

// Faba — the glowing orb from the owner's reference: a bright ring, a sparkling core inside it and loose ribbons that
// swirl round it; everything brightens and swells with the voice.
function fabaScene() {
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

// Sentry — the orange orb that only shows in Max mode: a dotted sphere of linked points turning round a hot core.
function sentryScene() {
  const points = Array.from({ length: 160 }, (_, i) => {  // evenly spread over the sphere
    const y = 1 - (2 * (i + 0.5)) / 160, r = Math.sqrt(1 - y * y), a = i * 2.39996;
    return [Math.cos(a) * r, y, Math.sin(a) * r];
  });
  return (context, size, rgb, t, level) => {
    const cx = size / 2, cy = size / 2, R = size * 0.38, spin = t * 0.3, c = Math.cos(spin), s = Math.sin(spin);
    const glow = context.createRadialGradient(cx, cy, 1, cx, cy, R * (0.6 + level * 0.3));
    glow.addColorStop(0, "rgba(255, 235, 200, 0.95)"); glow.addColorStop(0.35, `rgba(${rgb}, 0.75)`); glow.addColorStop(1, `rgba(${rgb}, 0)`);
    context.fillStyle = glow; context.beginPath(); context.arc(cx, cy, R * (0.6 + level * 0.3), 0, TAU); context.fill();
    const projected = points.map(([x, y, z]) => [cx + (x * c + z * s) * R, cy + y * R, (-x * s + z * c + 1) / 2]);
    context.lineWidth = 0.6;
    for (let i = 0; i < projected.length - 1; i++) {
      const a = projected[i], b = projected[i + 1];
      context.strokeStyle = `rgba(${rgb}, ${0.08 + 0.2 * a[2]})`;
      context.beginPath(); context.moveTo(a[0], a[1]); context.lineTo(b[0], b[1]); context.stroke();
    }
    for (const [x, y, depth] of projected) {
      context.fillStyle = `rgba(${rgb}, ${0.25 + 0.7 * depth})`;
      context.beginPath(); context.arc(x, y, 0.7 + 1.5 * depth, 0, TAU); context.fill();
    }
  };
}

// A heartbeat: a strong "lub" and a softer "dub", about 66 beats a minute. 0..~1. Exported for the tests.
export function heartbeat(t) {
  const phase = (t * 1.1) % 1;
  return Math.exp(-(((phase - 0.02) / 0.045) ** 2)) + 0.65 * Math.exp(-(((phase - 0.2) / 0.05) ** 2));
}

// Max — the crimson neural sphere: a white tangle at the heart that beats, a turning shell of linked nodes, drifting
// dust, tilted outer rings that keep moving, and a few diamond markers floating at the edge.
function maxScene() {
  const random = rnd(9);
  const core = Array.from({ length: 70 }, () => { const a = random() * TAU, r = Math.sqrt(random()) * 0.09; return [Math.cos(a) * r, Math.sin(a) * r]; });
  const coreLinks = Array.from({ length: 150 }, () => [Math.floor(random() * 70), Math.floor(random() * 70)]);
  const shell = Array.from({ length: 220 }, () => {
    const u = random() * 2 - 1, th = random() * TAU, r = 0.18 + random() * 0.15, s = Math.sqrt(1 - u * u);
    return [Math.cos(th) * s * r, u * r, Math.sin(th) * s * r, random()];
  });
  const links = [];
  for (let i = 0; i < shell.length; i++) {
    let made = 0;
    for (let j = i + 1; j < shell.length && made < 2; j++) {
      const [a, b] = [shell[i], shell[j]];
      if (Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]) < 0.085) { links.push([i, j]); made++; }
    }
  }
  const dust = Array.from({ length: 130 }, () => ({ r: 0.12 + random() * 0.33, a: random() * TAU, speed: (random() - 0.5) * 0.5,
    squash: 0.6 + random() * 0.4, white: random() < 0.4, size: 1 + random() * 2 }));
  const rings = [[0.43, 0.39, -0.3, 0.05], [0.4, 0.45, 0.4, -0.04], [0.47, 0.12, -0.15, 0.03], [0.36, 0.43, 1.2, 0.06], [0.45, 0.31, 2.2, -0.05]];
  const diamonds = Array.from({ length: 7 }, () => ({ a: random() * TAU, r: 0.41 + random() * 0.07, speed: (random() - 0.5) * 0.15, s: 0.012 + random() * 0.008 }));
  return (context, size, rgb, t, level) => {
    const cx = size / 2, cy = size / 2, beat = heartbeat(t), pump = 1 + (0.08 + level * 0.14) * beat;
    for (const [rx, ry, tilt, speed] of rings) {  // the outer rings, always turning
      context.save(); context.translate(cx, cy); context.rotate(tilt + t * speed);
      context.strokeStyle = `rgba(${rgb}, ${0.14 + 0.1 * beat})`; context.lineWidth = 2.5;
      context.beginPath(); context.ellipse(0, 0, rx * size, ry * size, 0, 0, TAU); context.stroke();
      context.strokeStyle = `rgba(${rgb}, ${0.35 + 0.2 * beat})`; context.lineWidth = 3;
      context.beginPath(); context.ellipse(0, 0, rx * size, ry * size, 0, t * speed * 6, t * speed * 6 + 0.6); context.stroke();
      context.restore();
    }
    const spin = t * 0.15, c = Math.cos(spin), s = Math.sin(spin);
    const projected = shell.map(([x, y, z, seed]) => [cx + (x * c + z * s) * size, cy + y * size, (-x * s + z * c + 0.35) / 0.7, seed]);
    context.lineWidth = 0.7;
    for (const [i, j] of links) {
      const a = projected[i], b = projected[j];
      context.strokeStyle = `rgba(190, 185, 195, ${0.05 + 0.12 * (a[2] + b[2]) / 2})`;
      context.beginPath(); context.moveTo(a[0], a[1]); context.lineTo(b[0], b[1]); context.stroke();
    }
    for (const [x, y, depth, seed] of projected) {
      const twinkle = 0.5 + 0.5 * Math.sin(t * 2 + seed * 30);
      context.fillStyle = seed < 0.35 ? `rgba(255, 235, 240, ${0.3 + 0.6 * depth * twinkle})` : `rgba(${rgb}, ${0.3 + 0.6 * depth * twinkle})`;
      context.beginPath(); context.arc(x, y, 0.8 + 1.6 * depth, 0, TAU); context.fill();
    }
    for (const mote of dust) {  // the dust keeps drifting round
      const a = mote.a + t * mote.speed;
      context.fillStyle = mote.white ? "rgba(255, 240, 245, 0.7)" : `rgba(${rgb}, 0.75)`;
      context.beginPath(); context.arc(cx + Math.cos(a) * mote.r * size, cy + Math.sin(a) * mote.r * size * mote.squash, mote.size, 0, TAU); context.fill();
    }
    const glowR = size * 0.17 * pump;  // the heart
    const glow = context.createRadialGradient(cx, cy, 1, cx, cy, glowR);
    glow.addColorStop(0, `rgba(255, 200, 210, ${0.55 + 0.35 * beat})`); glow.addColorStop(0.45, `rgba(${rgb}, ${0.45 + 0.3 * beat})`);
    glow.addColorStop(1, `rgba(${rgb}, 0)`);
    context.fillStyle = glow; context.beginPath(); context.arc(cx, cy, glowR, 0, TAU); context.fill();
    context.strokeStyle = `rgba(255, 245, 248, ${0.35 + 0.4 * beat})`; context.lineWidth = 0.8;
    for (const [i, j] of coreLinks) {
      context.beginPath();
      context.moveTo(cx + core[i][0] * size * pump, cy + core[i][1] * size * pump);
      context.lineTo(cx + core[j][0] * size * pump, cy + core[j][1] * size * pump); context.stroke();
    }
    context.strokeStyle = "rgba(235, 235, 240, 0.65)"; context.lineWidth = 1;
    for (const d of diamonds) {
      const a = d.a + t * d.speed, x = cx + Math.cos(a) * d.r * size, y = cy + Math.sin(a) * d.r * size, h = d.s * size;
      context.beginPath(); context.moveTo(x, y - h); context.lineTo(x + h, y); context.lineTo(x, y + h); context.lineTo(x - h, y); context.closePath(); context.stroke();
    }
  };
}

// Iris — the Living Eye: a mint aperture whose pupil is the live camera when it is there (a <video> layered under the
// canvas); the iris fibres ripple as she talks and a reticle sweeps. Without a camera the pupil is a drawn well.
function iris(context, size, rgb, t, level, hasVideo) {
  const cx = size / 2, cy = size / 2, r = size * 0.38, pupil = r * (0.34 + level * 0.1);
  context.strokeStyle = `rgba(${rgb}, 0.8)`; context.lineWidth = 2; context.beginPath();
  context.ellipse(cx, cy, r * 1.25, r * 0.8, 0, 0, TAU); context.stroke();
  for (let i = 0; i < 60; i++) {
    const a = (i / 60) * TAU, wob = 1 + 0.06 * Math.sin(t * 5 + i) * (1 + level * 3);
    context.strokeStyle = `rgba(${rgb}, ${0.2 + 0.3 * (0.5 + 0.5 * Math.sin(i))})`; context.lineWidth = 1;
    context.beginPath(); context.moveTo(cx + Math.cos(a) * pupil, cy + Math.sin(a) * pupil);
    context.lineTo(cx + Math.cos(a) * r * wob, cy + Math.sin(a) * r * wob); context.stroke();
  }
  if (!hasVideo) {
    const well = context.createRadialGradient(cx, cy, 1, cx, cy, pupil);
    well.addColorStop(0, `rgba(${rgb}, 0.9)`); well.addColorStop(0.5, "#04121a"); well.addColorStop(1, "#02070b");
    context.fillStyle = well; context.beginPath(); context.arc(cx, cy, pupil, 0, TAU); context.fill();
  } else {  // a thin rim so the live picture reads as the pupil
    context.strokeStyle = `rgba(${rgb}, 0.9)`; context.lineWidth = 2;
    context.beginPath(); context.arc(cx, cy, size * 0.13, 0, TAU); context.stroke();
  }
  const sweep = t * 1.2;
  context.strokeStyle = `rgba(${rgb}, 0.7)`; context.lineWidth = 1.5; context.beginPath();
  context.arc(cx, cy, r + 4, sweep, sweep + 0.5); context.stroke();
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

const AVATARS_3D = new Set(["dia", "memo", "world", "vision", "forge", "nova", "max"]);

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
  const scenes = { memo: memoScene, max: maxScene, forge: fabaScene, sentry: sentryScene, nova: fabaScene };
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
    else if (id === "dia") dia(context, size, rgb, t, level);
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

// The avatar id for a room — "today" is Dia's neuron renderer, "brain" is Memo; the rest match their room id.
export function avatarId(roomId) {
  return { today: "dia", brain: "memo" }[roomId] || roomId;
}
