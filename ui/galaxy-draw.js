// The Second Brain galaxy's Planetary view, after the Neomas second-brain globe: a faceted crystal at the centre
// (you), topics, people and projects as planets on tilted orbits (newest year inside), their notes as moons, fans of
// light from the busiest ones, loose notes piled in a dome underneath, and cards that say "20 notes · 3 to link".
// Pure drawing on a 2D canvas: galaxy.js owns the camera, the data and the clicks.

const TAU = Math.PI * 2;
const HUB_KINDS = new Set(["wiki", "person", "project"]);
const MAX_HUBS = 36;
const RINGS = [[22, 0.05, 0], [33, 0.25, 0.12], [44, -0.18, -0.08], [55, 0.1, 0.2], [66, -0.3, 0.05], [77, 0.2, -0.15]];
const LIGHT_MS = 4000;

export const THEMES = {
  neomas: { name: "Neomas", accent: "#ff5d8f", core: [255, 120, 170], orbit: "255, 255, 255", beam: "255, 200, 210",
    dome: [235, 235, 240], links: "255, 214, 190", card: "rgba(20, 20, 24, 0.78)", wire: false,
    kinds: { wiki: "#ffd23f", person: "#ff5d8f", project: "#3d7bff", fact: "#ff3b3b", skill: "#ffffff", source: "#ff8a3d" } },
  gold: { name: "Nova Gold", accent: "#e8b44a", core: [240, 190, 90], orbit: "232, 180, 74", beam: "255, 215, 140",
    dome: [220, 200, 160], links: "240, 200, 120", card: "rgba(14, 11, 5, 0.82)", wire: false,
    kinds: { wiki: "#e8b44a", person: "#ffdd8a", project: "#8ca0ff", fact: "#5be0a0", skill: "#ffffff", source: "#c98a2a" } },
  hologram: { name: "Hologram", accent: "#2fc4ff", core: [80, 200, 255], orbit: "47, 196, 255", beam: "140, 220, 255",
    dome: [170, 220, 255], links: "110, 200, 255", card: "rgba(0, 16, 26, 0.8)", wire: true,
    kinds: { wiki: "#2fc4ff", person: "#a6ecff", project: "#5a7bff", fact: "#00ffd5", skill: "#ffffff", source: "#7fd3ff" } },
  crimson: { name: "Crimson", accent: "#ff2d55", core: [255, 50, 80], orbit: "255, 60, 90", beam: "255, 120, 140",
    dome: [255, 190, 200], links: "255, 110, 130", card: "rgba(24, 4, 8, 0.82)", wire: false,
    kinds: { wiki: "#ff2d55", person: "#ff8a9e", project: "#ff5a1f", fact: "#ffc2cc", skill: "#ffffff", source: "#b3002d" } },
  aurora: { name: "Aurora", accent: "#2dff9b", core: [150, 110, 255], orbit: "120, 255, 200", beam: "160, 255, 210",
    dome: [200, 255, 230], links: "150, 240, 210", card: "rgba(4, 16, 14, 0.8)", wire: false,
    kinds: { wiki: "#2dff9b", person: "#a874ff", project: "#5ee7ff", fact: "#ffe066", skill: "#ffffff", source: "#ff7ad9" } },
};

export const rgb = (hex) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16));

/** A theme the owner made (knowledge_galaxy.themes): a built-in one with some colours changed. */
export function ownTheme(spec) {
  const base = THEMES[spec.base] || THEMES.neomas, colors = spec.colors || {};
  const theme = { ...base, name: spec.name, kinds: { ...base.kinds } };
  if (colors.accent) theme.accent = colors.accent;
  if (colors.core) theme.core = rgb(colors.core);
  if (colors.dome) theme.dome = rgb(colors.dome);
  for (const key of ["orbit", "beam", "links"]) if (colors[key]) theme[key] = rgb(colors[key]).join(", ");
  if (colors.card) theme.card = `rgba(${rgb(colors.card).join(", ")}, 0.8)`;
  return theme;
}

function onRing(ring, angle) {
  const [radius, tilt, turn] = RINGS[ring];
  let x = Math.cos(angle) * radius, z = Math.sin(angle) * radius;
  const y = z * Math.sin(tilt);
  z *= Math.cos(tilt);
  return { x: x * Math.cos(turn) - y * Math.sin(turn), y: x * Math.sin(turn) + y * Math.cos(turn), z };
}

/** Where everything sits in the Planetary view (node.planet), and which nodes are planets (node.hub). */
export function layoutPlanetary(nodes, edges) {
  const neighbours = new Map(nodes.map((node) => [node.id, []]));
  for (const edge of edges) { neighbours.get(edge.source)?.push(edge.target); neighbours.get(edge.target)?.push(edge.source); }
  const hubs = nodes.filter((node) => HUB_KINDS.has(node.kind)).sort((a, b) => (b.notes || 0) - (a.notes || 0)).slice(0, MAX_HUBS);
  const years = [...new Set(hubs.map((node) => node.year).filter(Boolean))].sort((a, b) => b - a);
  const rings = RINGS.map(() => []);
  hubs.forEach((node, rank) => {
    const ring = node.year && years.length > 1 ? Math.min(years.indexOf(node.year), RINGS.length - 1) : rank % RINGS.length;
    rings[ring].push(node);
  });
  const hubIds = new Set(hubs.map((node) => node.id));
  rings.forEach((members, ring) => members.forEach((node, index) => {
    node.hub = true;
    node.ring = ring;
    node.planet = onRing(ring, (index / members.length) * TAU + ring * 0.9);
  }));
  let loose = 0;
  const moonsOf = new Map();
  for (const node of nodes) {
    if (hubIds.has(node.id)) continue;
    node.hub = false;
    const host = (neighbours.get(node.id) || []).map((id) => nodes.find((other) => other.id === id)).find((other) => other && hubIds.has(other.id));
    if (host) {
      const count = moonsOf.get(host.id) || 0;
      moonsOf.set(host.id, count + 1);
      const angle = count * 2.39996, reach = 2.4 + (count % 4) * 0.7;  // golden-angle spiral round the planet
      node.planet = { x: host.planet.x + Math.cos(angle) * reach, y: host.planet.y + Math.sin(angle * 0.7) * 1.2,
        z: host.planet.z + Math.sin(angle) * reach };
    } else {  // loose notes: the dome under the crystal
      const lat = 0.2 + ((loose * 0.13) % 1.1), lon = loose * 2.39996, radius = 26;
      node.planet = { x: Math.cos(lon) * Math.cos(lat) * radius, y: -6 - Math.sin(lat) * radius * 0.55, z: Math.sin(lon) * Math.cos(lat) * radius };
      node.loose = true;
      loose += 1;
    }
  }
  return rings.map((members) => members.length > 0);
}

/** Everything the light-up touches: the node, its links, and theirs (two hops). */
export function lightUp(startId, edges) {
  const lit = new Set([startId]);
  for (let hop = 0; hop < 2; hop++) {
    for (const edge of edges) {
      if (lit.has(edge.source) && !lit.has(edge.target)) lit.add(edge.target);
      else if (lit.has(edge.target) && !lit.has(edge.source)) lit.add(edge.source);
    }
  }
  return lit;
}

export function drawCrystal(ctx, cx, cy, size, time, theme) {
  const phi = (1 + Math.sqrt(5)) / 2, spinY = time / 6000, spinX = 0.35;
  let points = [[0, 1, phi], [0, -1, phi], [0, 1, -phi], [0, -1, -phi], [1, phi, 0], [-1, phi, 0], [1, -phi, 0], [-1, -phi, 0],
    [phi, 0, 1], [-phi, 0, 1], [phi, 0, -1], [-phi, 0, -1]];
  points = points.map(([x, y, z]) => {
    const x1 = x * Math.cos(spinY) + z * Math.sin(spinY), z1 = -x * Math.sin(spinY) + z * Math.cos(spinY);
    return [x1 * size, (y * Math.cos(spinX) - z1 * Math.sin(spinX)) * size * 1.1, (y * Math.sin(spinX) + z1 * Math.cos(spinX)) * size];
  });
  const halo = ctx.createRadialGradient(cx, cy, size * 0.2, cx, cy, size * 4);
  halo.addColorStop(0, `rgba(${theme.core.join(", ")}, 0.45)`);
  halo.addColorStop(1, `rgba(${theme.core.join(", ")}, 0)`);
  ctx.fillStyle = halo;
  ctx.beginPath(); ctx.arc(cx, cy, size * 4, 0, TAU); ctx.fill();
  const faces = [];
  const edge = 2.1 * size * 1.05;
  for (let a = 0; a < 12; a++) for (let b = a + 1; b < 12; b++) for (let c = b + 1; c < 12; c++) {
    const near = (i, j) => Math.hypot(...points[i].map((value, k) => value - points[j][k])) < edge * 1.1;
    if (near(a, b) && near(b, c) && near(a, c)) faces.push([a, b, c]);
  }
  faces.map((face) => [face, face.reduce((sum, i) => sum + points[i][2], 0)]).sort((one, two) => two[1] - one[1]).forEach(([face]) => {
    const [A, B, C] = face.map((i) => points[i]);
    const u = B.map((v, k) => v - A[k]), v = C.map((w, k) => w - A[k]);
    const normal = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
    const light = Math.abs((normal[0] * -0.4 + normal[1] * -0.6 + normal[2] * -0.7) / (Math.hypot(...normal) || 1));
    ctx.beginPath();
    [A, B, C].forEach(([x, y], i) => (i ? ctx.lineTo(cx + x, cy + y) : ctx.moveTo(cx + x, cy + y)));
    ctx.closePath();
    if (theme.wire) {
      ctx.fillStyle = `rgba(${theme.core.join(", ")}, ${0.05 + light * 0.12})`; ctx.fill();
      ctx.strokeStyle = `rgba(${theme.core.join(", ")}, 0.9)`; ctx.lineWidth = 1; ctx.stroke();
    } else {
      ctx.fillStyle = `rgba(${theme.core.map((value) => Math.min(255, Math.round(value * (0.45 + light * 0.75) + light * 60))).join(", ")}, 0.92)`;
      ctx.fill();
      ctx.strokeStyle = "rgba(255, 255, 255, 0.35)"; ctx.lineWidth = 0.6; ctx.stroke();
    }
  });
}

function card(ctx, x, y, title, detail, theme, lit, taken, always) {
  ctx.font = "600 11px 'Segoe UI', system-ui, sans-serif";
  const titleWidth = ctx.measureText(title).width;
  ctx.font = "10px 'Segoe UI', system-ui, sans-serif";
  const width = Math.max(titleWidth, ctx.measureText(detail).width) + 18;
  const box = { left: x, right: x + width, top: y - 15, bottom: y + 17 };
  if (!always && taken.some((other) => box.left < other.right && box.right > other.left && box.top < other.bottom && box.bottom > other.top)) return;
  taken.push(box);  // cards never print over each other: a hidden one shows on hover or when selected
  ctx.fillStyle = theme.card;
  ctx.strokeStyle = lit ? theme.accent : "rgba(255, 255, 255, 0.14)";
  ctx.lineWidth = 1;
  ctx.beginPath(); ctx.roundRect?.(x, y - 15, width, 32, 5); ctx.fill(); ctx.stroke();
  ctx.textAlign = "left";
  ctx.fillStyle = "#ffffff"; ctx.font = "600 11px 'Segoe UI', system-ui, sans-serif"; ctx.fillText(title, x + 9, y - 1);
  ctx.fillStyle = "rgba(200, 200, 210, 0.8)"; ctx.font = "10px 'Segoe UI', system-ui, sans-serif"; ctx.fillText(detail, x + 9, y + 12);
}

/** One frame of the Planetary view. view: { project, nodes, edges, rings, theme, now, selected, hovered, lit, ripples, labels }. */
export function drawPlanetary(ctx, view) {
  const { project, nodes, edges, theme, now, labels } = view;
  const byId = new Map(nodes.map((node) => [node.id, node]));
  view.rings.forEach((used, ring) => {  // the orbits
    if (!used) return;
    ctx.strokeStyle = `rgba(${theme.orbit}, ${ring === 2 ? 0.3 : 0.16})`;
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let step = 0; step <= 96; step++) {
      const at = onRing(ring, (step / 96) * TAU), p = project(at.x, at.y, at.z);
      if (!p) continue;
      if (step) ctx.lineTo(p.sx, p.sy); else ctx.moveTo(p.sx, p.sy);
    }
    ctx.stroke();
  });
  const fade = view.lit ? Math.max(0, 1 - (now - view.lit.at) / LIGHT_MS) : 0;
  for (const edge of edges) {  // links show when lit (gold, fading) or for the selected planet (faint)
    const a = byId.get(edge.source), b = byId.get(edge.target);
    if (!a || !b || a._hidden || b._hidden) continue;
    const lit = fade > 0 && view.lit.ids.has(a.id) && view.lit.ids.has(b.id);
    const chosen = view.selected && (a.id === view.selected || b.id === view.selected);
    if (!lit && !chosen) continue;
    const p1 = project(a.planet.x, a.planet.y, a.planet.z), p2 = project(b.planet.x, b.planet.y, b.planet.z);
    if (!p1 || !p2) continue;
    ctx.strokeStyle = lit ? `rgba(255, 200, 80, ${0.9 * fade})` : `rgba(${theme.links}, 0.35)`;
    ctx.lineWidth = lit ? 1.8 : 1;
    ctx.beginPath(); ctx.moveTo(p1.sx, p1.sy);
    ctx.quadraticCurveTo((p1.sx + p2.sx) / 2, (p1.sy + p2.sy) / 2 - 50, p2.sx, p2.sy); ctx.stroke();
  }
  const center = project(0, 0, 0);
  const shown = nodes.filter((node) => !node._hidden).map((node) => ({ node, p: project(node.planet.x, node.planet.y, node.planet.z) }))
    .filter((item) => item.p).sort((a, b) => b.p.z - a.p.z);
  shown.filter(({ node }) => node.hub).sort((a, b) => (b.node.notes || 0) - (a.node.notes || 0)).slice(0, 3).forEach(({ node, p }) => {
    if (!center) return;  // a fan of light from the three busiest planets, pointing away from the crystal
    const away = Math.atan2(p.sy - center.sy, p.sx - center.sx), reach = 90 + Math.min(120, (node.notes || 0) * 6);
    for (let ray = 0; ray < Math.min(30, 6 + (node.notes || 0)); ray++) {
      const angle = away + (ray / 29 - 0.5) * 0.4, length = reach * (0.6 + ((ray * 37) % 10) / 25);
      const grad = ctx.createLinearGradient(p.sx, p.sy, p.sx + Math.cos(angle) * length, p.sy + Math.sin(angle) * length);
      grad.addColorStop(0, `rgba(${theme.beam}, 0.5)`); grad.addColorStop(1, `rgba(${theme.beam}, 0)`);
      ctx.strokeStyle = grad; ctx.lineWidth = 0.7;
      ctx.beginPath(); ctx.moveTo(p.sx, p.sy); ctx.lineTo(p.sx + Math.cos(angle) * length, p.sy + Math.sin(angle) * length); ctx.stroke();
    }
  });
  if (center) drawCrystal(ctx, center.sx, center.sy, Math.min(60, Math.max(12, center.scale * 5)), now, theme);
  const taken = [];
  for (const { node, p } of shown) {
    const color = node.loose ? `rgb(${theme.dome.join(", ")})` : theme.kinds[node.kind] || theme.accent;
    const lit = fade > 0 && view.lit.ids.has(node.id);
    const depth = p.scale / 7;  // 1 at the crystal's distance, smaller further back
    const radius = node.hub ? Math.min(12, 3 + Math.sqrt(node.notes || 1) * 1.4) * depth : Math.max(1, (node.loose ? 3.2 : 2) * depth);
    const glow = ctx.createRadialGradient(p.sx - radius / 3, p.sy - radius / 3, 0.5, p.sx, p.sy, radius);
    glow.addColorStop(0, "#ffffff"); glow.addColorStop(node.hub ? 0.35 : 0.6, lit ? "#ffd27a" : color); glow.addColorStop(1, "rgba(0, 0, 0, 0.6)");
    ctx.fillStyle = glow;
    ctx.beginPath(); ctx.arc(p.sx, p.sy, radius, 0, TAU); ctx.fill();
    if (node.id === view.selected || node.id === view.hovered) {
      ctx.strokeStyle = theme.accent; ctx.lineWidth = 1.4;
      ctx.beginPath(); ctx.arc(p.sx, p.sy, radius + 6, 0, TAU); ctx.stroke();
    }
  }
  // Cards last, nearest and busiest first, so they sit on top and win the space.
  const cards = shown.filter(({ node }) => node.hub).sort((a, b) => a.p.z - b.p.z || (b.node.notes || 0) - (a.node.notes || 0));
  for (const { node, p } of cards) {
    const always = node.id === view.selected || node.id === view.hovered;
    if (!labels && !always) continue;
    const radius = Math.min(12, 3 + Math.sqrt(node.notes || 1) * 1.4) * p.scale / 7;
    card(ctx, p.sx + radius + 8, p.sy, node.label.length > 28 ? `${node.label.slice(0, 26)}…` : node.label,
      `${node.notes || 0} notes · ${node.to_link || 0} to link`, theme, (fade > 0 && view.lit.ids.has(node.id)) || node.id === view.selected,
      taken, always);
  }
  for (const ripple of view.ripples) {  // a new memory just joined
    const age = (now - ripple.at) / 3000;
    const p = ripple.node.planet && project(ripple.node.planet.x, ripple.node.planet.y, ripple.node.planet.z);
    if (!p || age > 1) continue;
    ctx.strokeStyle = `rgba(91, 224, 160, ${1 - age})`; ctx.lineWidth = 1.5;
    for (const ring of [6, 14, 24]) { ctx.beginPath(); ctx.arc(p.sx, p.sy, ring * (0.4 + age), 0, TAU); ctx.stroke(); }
  }
}
