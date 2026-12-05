// The particle look: each hologram becomes a cloud of glowing points spread over its surface. The points stream out
// of the centre when the look turns on, follow the parts when the hologram is taken apart, and a fist's gravity well
// (holomotion.wellPosition) swirls them into a knot until an open palm lets them go.
import * as THREE from "three";
import { sampleSurface, surfaceArea, wellPosition } from "./holomotion.js";

const POINTS_PER_HOLOGRAM = 6000;
const MORPH_RATE = 5;   // per second: how fast points stream to where they belong
const WELL_RATE = 3;

let glowSprite = null;
function sprite() {
  if (glowSprite) return glowSprite;
  const canvas = Object.assign(document.createElement("canvas"), { width: 64, height: 64 });
  const context = canvas.getContext("2d");
  const glow = context.createRadialGradient(32, 32, 0, 32, 32, 32);
  glow.addColorStop(0, "rgba(255, 255, 255, 1)"); glow.addColorStop(0.35, "rgba(255, 255, 255, 0.55)"); glow.addColorStop(1, "rgba(255, 255, 255, 0)");
  context.fillStyle = glow; context.fillRect(0, 0, 64, 64);
  glowSprite = new THREE.CanvasTexture(canvas);
  return glowSprite;
}

const partsOf = (group) => group.children.filter((child) => child.isMesh);

/** Where a part sits inside its hologram, ignoring how far it has been pushed apart. */
function partMatrix(part, home) {
  return new THREE.Matrix4().compose(home ? part.userData.home ?? part.position : part.position, part.quaternion, part.scale);
}

/** Give a hologram its particle cloud (once), and hide its surfaces. */
export function attachCloud(group, color) {
  if (group.userData.cloud) return group.userData.cloud;
  const parts = partsOf(group);
  const areas = parts.map((part) => {
    const geometry = part.geometry;
    return surfaceArea(geometry.attributes.position.array, geometry.index?.array ?? null);
  });
  const total = areas.reduce((sum, area) => sum + area, 0) || 1;
  const local = [], owner = [];
  parts.forEach((part, index) => {
    const count = Math.round((areas[index] / total) * POINTS_PER_HOLOGRAM);
    const geometry = part.geometry;
    const points = sampleSurface(geometry.attributes.position.array, geometry.index?.array ?? null, count);
    for (let i = 0; i < count; i++) { local.push(points[i * 3], points[i * 3 + 1], points[i * 3 + 2]); owner.push(index); }
  });
  const count = owner.length;
  const positions = new Float32Array(count * 3);  // they start in the centre and stream out
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  const material = new THREE.PointsMaterial({ color, size: 0.045, map: sprite(), transparent: true, depthWrite: false,
    blending: THREE.AdditiveBlending, sizeAttenuation: true });
  const points = new THREE.Points(geometry, material);
  points.frustumCulled = false;
  const seeds = Float32Array.from({ length: count }, () => Math.random());
  const cloud = { points, parts, local: Float32Array.from(local), owner: Uint16Array.from(owner), seeds, well: 0 };
  group.add(points);
  group.userData.cloud = cloud;
  group.userData.wellTarget ??= 0;
  for (const part of parts) part.visible = false;
  return cloud;
}

/** Back to surfaces. */
export function detachCloud(group) {
  const cloud = group.userData.cloud;
  if (!cloud) return;
  group.remove(cloud.points);
  cloud.points.geometry.dispose();
  cloud.points.material.dispose();
  for (const part of cloud.parts) part.visible = true;
  group.userData.cloud = null;
}

/** The cloud's colour follows the hologram's (the colour wheel). */
export function tintCloud(group, color) {
  group.userData.cloud?.points.material.color.set(color);
}

/** Move every point a step toward where it belongs this frame. */
export function updateCloud(group, t, dt) {
  const cloud = group.userData.cloud;
  if (!cloud) return;
  cloud.well += ((group.userData.wellTarget ?? 0) - cloud.well) * Math.min(1, dt * WELL_RATE);
  const matrices = cloud.parts.map((part) => partMatrix(part, false).elements);
  const positions = cloud.points.geometry.attributes.position.array;
  const morph = Math.min(1, dt * MORPH_RATE), home = { x: 0, y: 0, z: 0 };
  for (let i = 0; i < cloud.owner.length; i++) {
    const m = matrices[cloud.owner[i]], x = cloud.local[i * 3], y = cloud.local[i * 3 + 1], z = cloud.local[i * 3 + 2];
    home.x = m[0] * x + m[4] * y + m[8] * z + m[12];
    home.y = m[1] * x + m[5] * y + m[9] * z + m[13];
    home.z = m[2] * x + m[6] * y + m[10] * z + m[14];
    const target = wellPosition(home, cloud.well, t, cloud.seeds[i]);
    positions[i * 3] += (target.x - positions[i * 3]) * morph;
    positions[i * 3 + 1] += (target.y - positions[i * 3 + 1]) * morph;
    positions[i * 3 + 2] += (target.z - positions[i * 3 + 2]) * morph;
  }
  cloud.points.geometry.attributes.position.needsUpdate = true;
}
