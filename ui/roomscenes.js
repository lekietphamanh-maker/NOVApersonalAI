// Each Roommaster's room scenery, drawn behind its avatar and satellites, after the owner's reference pictures:
// Dia — the neural web (Z.E.R.O.): filaments burst out of her and wire into each function like labelled clusters.
// Memo — the stardust humanoid stands over glowing wave mountains inside a ring frame.
// Geo — the globe sits inside a HUD dial: tick rings and turning arcs that ripple when she talks.
// Iris — a scan grid and a sweeping scan line, with reticle brackets around the eye.
// Faba — the orb's ribbons flow out across the whole room.
// Max — crimson dust drifting through a slow radar sweep.
// Pure canvas; `scene` = { width, height, cx, cy, radius, t, level, mode, rgb, satellites: [{ x, y, flare }] }.

const TAU = Math.PI * 2;
const seeded = (seed) => { let s = seed; return () => (s = (s * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff; };

const FILAMENTS = (() => {
  const random = seeded(11);
  return Array.from({ length: 46 }, () => ({ angle: random() * TAU, reach: 0.9 + random() * 1.6, bend: (random() - 0.5) * 0.9,
    phase: random() * TAU, warm: random() < 0.25 }));
})();

function dia(context, scene) {
  const { cx, cy, radius, t, level, rgb, satellites } = scene;
  context.lineWidth = 1;
  for (const filament of FILAMENTS) {  // the burst of nerve fibres around her
    const sway = Math.sin(t * 0.7 + filament.phase) * 0.12;
    const angle = filament.angle + sway * 0.3, reach = radius * filament.reach * (1 + level * 0.25);
    const ex = cx + Math.cos(angle) * reach, ey = cy + Math.sin(angle) * reach;
    const mx = cx + Math.cos(angle + filament.bend + sway) * reach * 0.55, my = cy + Math.sin(angle + filament.bend + sway) * reach * 0.55;
    const color = filament.warm ? "255, 120, 150" : rgb;
    context.strokeStyle = `rgba(${color}, ${0.08 + 0.1 * (0.5 + 0.5 * Math.sin(t * 2 + filament.phase)) + level * 0.15})`;
    context.beginPath(); context.moveTo(cx, cy); context.quadraticCurveTo(mx, my, ex, ey); context.stroke();
  }
  satellites.forEach((sat, index) => {  // a nerve wired to every function, a pulse running along it
    const mx = (cx + sat.x) / 2 + Math.sin(index * 2.3) * radius * 0.4, my = (cy + sat.y) / 2 + Math.cos(index * 1.7) * radius * 0.3;
    context.strokeStyle = `rgba(${rgb}, ${sat.flare ? 0.7 : 0.2})`;
    context.lineWidth = sat.flare ? 2 : 1;
    context.beginPath(); context.moveTo(cx, cy); context.quadraticCurveTo(mx, my, sat.x, sat.y); context.stroke();
    const u = (t * 0.35 + index / satellites.length) % 1;
    const px = (1 - u) * (1 - u) * cx + 2 * (1 - u) * u * mx + u * u * sat.x;
    const py = (1 - u) * (1 - u) * cy + 2 * (1 - u) * u * my + u * u * sat.y;
    context.fillStyle = `rgba(255, 255, 255, ${0.5 + level * 0.5})`;
    context.beginPath(); context.arc(px, py, 2, 0, TAU); context.fill();
  });
}

function memo(context, scene) {
  const { width, height, cx, cy, radius, t, level, rgb } = scene;
  context.strokeStyle = `rgba(${rgb}, ${0.35 + level * 0.4})`;  // the ring frame around him
  context.lineWidth = 2;
  context.beginPath(); context.arc(cx, cy, radius * 1.12, 0, TAU); context.stroke();
  context.lineWidth = 1;
  context.strokeStyle = `rgba(${rgb}, 0.12)`;
  context.beginPath(); context.arc(cx, cy, radius * 1.24, 0, TAU); context.stroke();
  for (let ridge = 0; ridge < 4; ridge++) {  // the glowing mountains below, slowly rolling
    const base = height * (0.74 + ridge * 0.06), amplitude = height * (0.09 - ridge * 0.015);
    context.strokeStyle = `rgba(${ridge % 2 ? "255, 170, 80" : rgb}, ${0.22 - ridge * 0.04 + level * 0.2})`;
    context.lineWidth = 1.4;
    context.beginPath();
    for (let x = 0; x <= width; x += 8) {
      const u = x / width, gap = Math.min(1, Math.abs(x - cx) / (radius * 1.3));  // the valley opens under him
      const y = base - amplitude * gap * (0.6 + 0.4 * Math.sin(u * 9 + ridge * 1.7 + t * 0.15)) * (0.7 + 0.3 * Math.sin(u * 23 + ridge));
      if (x === 0) context.moveTo(x, y); else context.lineTo(x, y);
    }
    context.stroke();
  }
}

function geo(context, scene) {
  const { cx, cy, radius, t, level, rgb, mode } = scene;
  const ripple = (mode === "speak" ? 0.04 : 0) + level * 0.06;
  for (const [scale, ticks, speed] of [[1.14, 72, 0.05], [1.32, 120, -0.03]]) {  // the dial's tick rings
    const r = radius * scale * (1 + Math.sin(t * 6) * ripple);
    context.save(); context.translate(cx, cy); context.rotate(t * speed);
    for (let tick = 0; tick < ticks; tick++) {
      const a = (tick / ticks) * TAU, long = tick % 6 === 0;
      context.strokeStyle = `rgba(${rgb}, ${long ? 0.55 : 0.22})`; context.lineWidth = long ? 1.5 : 1;
      context.beginPath(); context.moveTo(Math.cos(a) * r, Math.sin(a) * r);
      context.lineTo(Math.cos(a) * (r + (long ? 10 : 5)), Math.sin(a) * (r + (long ? 10 : 5))); context.stroke();
    }
    context.restore();
  }
  context.lineWidth = 3;
  for (let arc = 0; arc < 3; arc++) {  // turning arc segments, faster while she thinks
    const spin = t * (mode === "think" ? 1.2 : 0.35) * (arc % 2 ? -1 : 1) + arc * 2.1;
    context.strokeStyle = `rgba(${rgb}, ${0.45 + level * 0.4})`;
    context.beginPath(); context.arc(cx, cy, radius * (1.22 + arc * 0.035), spin, spin + 0.7); context.stroke();
  }
}

function iris(context, scene) {
  const { width, height, cx, cy, radius, t, rgb } = scene;
  context.strokeStyle = `rgba(${rgb}, 0.05)`; context.lineWidth = 1;
  const step = 48;
  for (let x = (cx % step); x < width; x += step) { context.beginPath(); context.moveTo(x, 0); context.lineTo(x, height); context.stroke(); }
  for (let y = (cy % step); y < height; y += step) { context.beginPath(); context.moveTo(0, y); context.lineTo(width, y); context.stroke(); }
  const scan = (t * 0.18 % 1) * height;  // the scan line
  const band = context.createLinearGradient(0, scan - 40, 0, scan);
  band.addColorStop(0, `rgba(${rgb}, 0)`); band.addColorStop(1, `rgba(${rgb}, 0.12)`);
  context.fillStyle = band; context.fillRect(0, scan - 40, width, 40);
  const box = radius * 1.25, arm = radius * 0.3;  // reticle brackets
  context.strokeStyle = `rgba(${rgb}, 0.6)`; context.lineWidth = 2;
  for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
    context.beginPath(); context.moveTo(cx + sx * box, cy + sy * (box - arm)); context.lineTo(cx + sx * box, cy + sy * box);
    context.lineTo(cx + sx * (box - arm), cy + sy * box); context.stroke();
  }
}

function faba(context, scene) {
  const { width, cx, cy, radius, t, level, rgb } = scene;
  for (let ribbon = 0; ribbon < 5; ribbon++) {  // the flowing ribbons, thin strands that breathe with the voice
    for (let strand = 0; strand < 4; strand++) {
      context.strokeStyle = `rgba(${ribbon % 2 ? "255, 255, 255" : rgb}, ${0.05 + strand * 0.025 + level * 0.12})`;
      context.lineWidth = 1;
      context.beginPath();
      for (let x = 0; x <= width; x += 10) {
        const u = (x - cx) / width, fall = Math.exp(-u * u * 6);  // the ribbons swell where they pass through the orb
        const y = cy + Math.sin(u * 7 + t * (0.3 + ribbon * 0.07) + ribbon * 1.3) * radius * (0.35 + 0.5 * fall)
          * (1 + level * 0.6) + (strand - 1.5) * 5 * (1 - fall);
        if (x === 0) context.moveTo(x, y); else context.lineTo(x, y);
      }
      context.stroke();
    }
  }
}

const DUST = (() => {
  const random = seeded(5);
  return Array.from({ length: 90 }, () => ({ x: random(), y: random(), speed: 0.004 + random() * 0.012, size: 0.6 + random() * 1.8 }));
})();

function max(context, scene) {
  const { width, height, cx, cy, radius, t, rgb } = scene;
  for (const mote of DUST) {
    const y = (mote.y - t * mote.speed + 10) % 1;
    context.fillStyle = `rgba(${rgb}, 0.45)`;
    context.beginPath(); context.arc(mote.x * width, y * height, mote.size, 0, TAU); context.fill();
  }
  const sweep = t * 0.6;  // the radar sweep
  const beam = context.createConicGradient ? context.createConicGradient(sweep, cx, cy) : null;
  if (beam) {
    beam.addColorStop(0, `rgba(${rgb}, 0.12)`); beam.addColorStop(0.08, `rgba(${rgb}, 0)`); beam.addColorStop(1, `rgba(${rgb}, 0)`);
    context.fillStyle = beam; context.beginPath(); context.arc(cx, cy, radius * 2.2, 0, TAU); context.fill();
  }
  context.strokeStyle = `rgba(${rgb}, 0.1)`; context.lineWidth = 1;
  for (let ring = 1; ring <= 3; ring++) { context.beginPath(); context.arc(cx, cy, radius * (0.8 + ring * 0.5), 0, TAU); context.stroke(); }
}

const SCENES = { today: dia, brain: memo, world: geo, vision: iris, forge: faba, max };

/** The room's own scenery. Unknown rooms draw nothing. */
export function drawScene(roomId, context, scene) {
  SCENES[roomId]?.(context, scene);
}

/** Satellites share at most three rings; `index` of `count` gets its ring and its starting angle on it. */
export function satelliteSlot(index, count) {
  const rings = Math.min(3, count), ring = index % rings;
  const onRing = Math.ceil((count - ring) / rings), place = Math.floor(index / rings);
  return { ring, rings, angle: (place / Math.max(1, onRing)) * TAU + ring * 0.9 };
}
