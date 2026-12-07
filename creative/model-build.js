// A build from build_video.model_spec as three.js meshes: { version, title, parts: [{ name, shape, size:[x,y,z],
// pos:[x,y,z], color, qty }] }. Shared by the Workplace's model card (ui/model-viewer.js) and the immersive room, so
// both draw the same build the same way. THREE comes from the caller: the two pages load it from different places.

const SHAPES = new Set(["box", "cylinder", "sphere", "cone", "tube", "plate", "wheel", "rod"]);
export const MAX_PARTS = 48;

function geometryFor(THREE, shape, [x, y, z]) {
  const radius = Math.max(0.05, Math.min(x, z) / 2);
  switch (SHAPES.has(shape) ? shape : "box") {
    case "sphere": return new THREE.SphereGeometry(Math.max(x, y, z) / 2, 24, 16);
    case "cone": return new THREE.ConeGeometry(radius, y, 24);
    case "cylinder": case "rod": return new THREE.CylinderGeometry(radius, radius, y, 24);
    case "tube": return new THREE.CylinderGeometry(radius, radius, y, 24, 1, true);
    case "wheel": return new THREE.TorusGeometry(Math.max(x, z) / 2, Math.max(0.05, y / 2), 16, 28);
    default: return new THREE.BoxGeometry(x, y, z);  // box, plate (a flat box by its own size)
  }
}

/** The build as a group centred on the origin, and how big it is overall (the length of its bounding box). */
export function buildModelGroup(THREE, spec) {
  const parts = Array.isArray(spec?.parts) ? spec.parts.slice(0, MAX_PARTS) : [];
  const group = new THREE.Group();
  const box = new THREE.Box3();
  for (const part of parts) {
    const size = (Array.isArray(part.size) ? part.size : [1, 1, 1]).map((value) => Math.max(0.05, Number(value) || 1));
    const color = new THREE.Color(part.color || "#8fe9d0");
    const mesh = new THREE.Mesh(geometryFor(THREE, String(part.shape || "box"), size),
      new THREE.MeshStandardMaterial({ color, metalness: 0.25, roughness: 0.55, emissive: color.clone().multiplyScalar(0.12) }));
    const pos = Array.isArray(part.pos) ? part.pos : [0, 0, 0];
    mesh.position.set(Number(pos[0]) || 0, Number(pos[1]) || 0, Number(pos[2]) || 0);
    group.add(mesh);
    box.expandByObject(mesh);
  }
  const center = box.isEmpty() ? new THREE.Vector3() : box.getCenter(new THREE.Vector3());
  group.children.forEach((mesh) => mesh.position.sub(center));
  return { group, span: box.isEmpty() ? 4 : Math.max(box.getSize(new THREE.Vector3()).length(), 1) };
}
