// Each room agent's avatar, drawn on the room-stage sigil canvas. One renderer per agent, from the owner's references,
// recolored to the agent's theme. All are pure canvas (no library); Iris and Memo reach for the webcam when it is
// there and fall back to a drawn stand-in when it is not. createAvatar(id, canvas, rgb) returns { setLevel, stop }:
// setLevel(0..1) is the live mic level so the avatar reacts when the owner talks; stop() ends its animation.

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
    const r = (1.4 + 2.4 * fire) * (1 + level);
    context.fillStyle = `rgba(${rgb}, ${0.5 + 0.5 * fire})`;
    context.beginPath(); context.arc(px(x), px(y), r, 0, TAU); context.fill();
  }
}

// Memo — a wireframe humanoid built from scan-lines with a glowing face core; listening rings pulse out as she talks.
// The head sways; on the real machine the hand-tracking layer turns the sway into following your hand.
function memo(context, size, rgb, t, level, gaze) {
  const cx = size / 2, cy = size * 0.46, turn = (gaze - 0.5) * 0.5;
  for (let ring = 1; ring <= 3; ring++) {
    const phase = (t * 0.5 + ring / 3) % 1;
    context.strokeStyle = `rgba(${rgb}, ${(1 - phase) * (0.1 + level * 0.5)})`;
    context.lineWidth = 2; context.beginPath();
    context.arc(cx, cy, size * (0.12 + phase * 0.42), 0, TAU); context.stroke();
  }
  context.save(); context.translate(cx, cy); context.rotate(turn * 0.12);
  context.strokeStyle = `rgba(${rgb}, 0.8)`; context.lineWidth = 1.4;
  for (let i = -10; i <= 10; i++) {
    const v = i / 10, w = Math.cos(v * 1.3) * size * 0.16;
    const y = v * size * 0.22 - size * 0.02;
    context.beginPath(); context.moveTo(-w, y); context.lineTo(w, y); context.globalAlpha = 0.5 + 0.5 * Math.cos(v);
    context.stroke();
  }
  context.globalAlpha = 1;
  const face = context.createRadialGradient(turn * 6, 0, 2, 0, 0, size * 0.1);
  face.addColorStop(0, `rgba(255, 180, 90, ${0.6 + level * 0.4})`); face.addColorStop(1, `rgba(${rgb}, 0)`);
  context.fillStyle = face; context.beginPath(); context.arc(turn * 6, 0, size * 0.1, 0, TAU); context.fill();
  // shoulders
  context.strokeStyle = `rgba(${rgb}, 0.7)`; context.beginPath();
  context.moveTo(-size * 0.22, size * 0.34); context.quadraticCurveTo(0, size * 0.2, size * 0.22, size * 0.34); context.stroke();
  context.restore();
}

// Geo — the globe itself: a wireframe sphere whose lat/long lines ripple when she talks. The dock zooms it to the real map.
function geo(context, size, rgb, t, level) {
  const cx = size / 2, cy = size / 2, r = size * 0.4;
  context.strokeStyle = `rgba(${rgb}, 0.6)`; context.lineWidth = 1;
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
  glow.addColorStop(0, `rgba(${rgb}, ${0.25 + level * 0.3})`); glow.addColorStop(1, `rgba(${rgb}, 0)`);
  context.fillStyle = glow; context.beginPath(); context.arc(cx, cy, r * (1 + level), 0, TAU); context.fill();
}

// A swirling orb (Faba, Max): concentric arcs and a core that breathes with the voice. Max's version adds node sparks.
function orb(context, size, rgb, t, level, sparks) {
  const cx = size / 2, cy = size / 2, r = size * 0.4;
  for (let i = 0; i < 5; i++) {
    const rr = r * (0.3 + i * 0.16), spin = t * (0.4 + i * 0.2) * (i % 2 ? -1 : 1);
    context.strokeStyle = `rgba(${rgb}, ${0.5 - i * 0.07 + level * 0.3})`; context.lineWidth = 2;
    context.beginPath(); context.arc(cx, cy, rr, spin, spin + 2.4 + level); context.stroke();
  }
  if (sparks) {
    const random = rnd(11);
    for (let i = 0; i < 24; i++) {
      const a = random() * TAU, rr = r * (0.2 + random() * 0.8);
      const fire = 0.5 + 0.5 * Math.sin(t * 3 + i);
      context.fillStyle = `rgba(${rgb}, ${0.3 + 0.6 * fire})`;
      context.beginPath(); context.arc(cx + Math.cos(a) * rr, cy + Math.sin(a) * rr, 1 + fire * (1 + level * 2), 0, TAU); context.fill();
    }
  }
  const core = context.createRadialGradient(cx, cy, 1, cx, cy, r * (0.5 + level * 0.5));
  core.addColorStop(0, "rgba(255, 255, 255, 0.9)"); core.addColorStop(0.3, `rgba(${rgb}, 0.8)`); core.addColorStop(1, `rgba(${rgb}, 0)`);
  context.fillStyle = core; context.beginPath(); context.arc(cx, cy, r * (0.5 + level * 0.5), 0, TAU); context.fill();
}

// Iris — the Living Eye: a mint aperture whose pupil is the live camera when it is there (drawn by the caller as a video
// layer); the iris fibres ripple as she talks and a reticle sweeps. Without a camera the pupil is a drawn well.
function iris(context, size, rgb, t, level, hasVideo) {
  const cx = size / 2, cy = size / 2, r = size * 0.38, pupil = r * (0.34 + level * 0.1);
  context.save();
  // eye almond
  context.strokeStyle = `rgba(${rgb}, 0.8)`; context.lineWidth = 2; context.beginPath();
  context.ellipse(cx, cy, r * 1.25, r * 0.8, 0, 0, TAU); context.stroke();
  // iris fibres
  for (let i = 0; i < 60; i++) {
    const a = (i / 60) * TAU, wob = 1 + 0.06 * Math.sin(t * 5 + i) * (1 + level * 3);
    context.strokeStyle = `rgba(${rgb}, ${0.2 + 0.3 * (0.5 + 0.5 * Math.sin(i))})`; context.lineWidth = 1;
    context.beginPath(); context.moveTo(cx + Math.cos(a) * pupil, cy + Math.sin(a) * pupil);
    context.lineTo(cx + Math.cos(a) * r * wob, cy + Math.sin(a) * r * wob); context.stroke();
  }
  // pupil well (only when no camera video is layered under the canvas)
  if (!hasVideo) {
    const well = context.createRadialGradient(cx, cy, 1, cx, cy, pupil);
    well.addColorStop(0, `rgba(${rgb}, 0.9)`); well.addColorStop(0.5, "#04121a"); well.addColorStop(1, "#02070b");
    context.fillStyle = well; context.beginPath(); context.arc(cx, cy, pupil, 0, TAU); context.fill();
  }
  // sweeping reticle
  const ra = t * 1.2;
  context.strokeStyle = `rgba(${rgb}, 0.7)`; context.lineWidth = 1.5; context.beginPath();
  context.arc(cx, cy, r + 4, ra, ra + 0.5); context.stroke();
  context.restore();
}

export function createAvatar(id, canvas, rgb) {
  const { context, resize } = setup(canvas);
  let running = true, level = 0, start = performance.now(), gaze = 0.5;
  const onMove = (event) => { gaze = Math.min(1, Math.max(0, event.clientX / window.innerWidth)); };
  if (id === "memo") window.addEventListener("pointermove", onMove);  // stand-in for hand-follow until the camera layer lands
  const hasVideo = () => Boolean(canvas.parentElement && canvas.parentElement.querySelector("video"));

  function frame(now) {
    if (!running) return;
    const size = resize();
    const t = (now - start) / 1000;
    context.clearRect(0, 0, size, size);
    const decay = level * 0.9;  // ease the level down between updates so it pulses, not flickers
    level = decay;
    if (id === "dia") dia(context, size, rgb, t, level);
    else if (id === "memo") memo(context, size, rgb, t, level, gaze);
    else if (id === "world") geo(context, size, rgb, t, level);
    else if (id === "forge") orb(context, size, rgb, t, level, false);
    else if (id === "max") orb(context, size, rgb, t, level, true);
    else if (id === "vision") iris(context, size, rgb, t, level, hasVideo());
    else orb(context, size, rgb, t, level, false);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  return {
    setLevel(value) { level = Math.max(level, Math.min(1, Number(value) || 0)); },
    stop() { running = false; if (id === "memo") window.removeEventListener("pointermove", onMove); },
  };
}

// The avatar id for a room — "today" uses the Dia neuron renderer; the rest match their room id.
export function avatarId(roomId) {
  return roomId === "today" ? "dia" : roomId;
}
