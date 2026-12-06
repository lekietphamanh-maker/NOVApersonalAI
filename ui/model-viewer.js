// A small self-contained three.js viewer for a Workplace "model" item: the rough 3D build Nova laid out from a video.
// The spec is primitives (build_video.model_spec): { version, title, parts: [{ name, shape, size:[x,y,z], pos:[x,y,z],
// color, qty }] }. It draws them, frames the whole thing, turns slowly, and lets the owner drag to orbit. The loop
// stops by itself once the canvas leaves the page (the board redraws its cards), so nothing leaks.
import * as THREE from "/three/three.module.js";

const SHAPES = new Set(["box", "cylinder", "sphere", "cone", "tube", "plate", "wheel", "rod"]);

function geometryFor(shape, [x, y, z]) {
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

export function createModelViewer(canvas, spec) {
  const parts = Array.isArray(spec?.parts) ? spec.parts.slice(0, 48) : [];
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, globalThis.devicePixelRatio || 1));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1000);
  scene.add(new THREE.HemisphereLight(0xdfefff, 0x20303a, 1.1));
  const key = new THREE.DirectionalLight(0xffffff, 1.3);
  key.position.set(4, 8, 6);
  scene.add(key);

  const group = new THREE.Group();
  const box = new THREE.Box3();
  for (const part of parts) {
    const size = (Array.isArray(part.size) ? part.size : [1, 1, 1]).map((value) => Math.max(0.05, Number(value) || 1));
    const mesh = new THREE.Mesh(geometryFor(String(part.shape || "box"), size),
      new THREE.MeshStandardMaterial({ color: new THREE.Color(part.color || "#8fe9d0"), metalness: 0.25, roughness: 0.55,
        emissive: new THREE.Color(part.color || "#8fe9d0").multiplyScalar(0.12) }));
    const pos = Array.isArray(part.pos) ? part.pos : [0, 0, 0];
    mesh.position.set(Number(pos[0]) || 0, Number(pos[1]) || 0, Number(pos[2]) || 0);
    group.add(mesh);
    box.expandByObject(mesh);
  }
  scene.add(group);

  // Frame the whole build: centre it, pull the camera back to fit, and keep that as the orbit distance.
  const center = box.isEmpty() ? new THREE.Vector3() : box.getCenter(new THREE.Vector3());
  const span = box.isEmpty() ? 4 : Math.max(box.getSize(new THREE.Vector3()).length(), 1);
  group.position.sub(center);
  const distance = span * 1.4;
  let yaw = 0.6, pitch = 0.5, dragging = false, last = null, spin = true;

  function place() {
    camera.position.set(distance * Math.cos(pitch) * Math.sin(yaw), distance * Math.sin(pitch),
      distance * Math.cos(pitch) * Math.cos(yaw));
    camera.lookAt(0, 0, 0);
  }
  function resize() {
    const width = canvas.clientWidth || 280, height = canvas.clientHeight || 180;
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
  }

  const down = (event) => { dragging = true; spin = false; last = [event.clientX, event.clientY]; canvas.setPointerCapture?.(event.pointerId); };
  const move = (event) => {
    if (!dragging || !last) return;
    yaw -= (event.clientX - last[0]) * 0.01;
    pitch = Math.max(-1.4, Math.min(1.4, pitch + (event.clientY - last[1]) * 0.01));
    last = [event.clientX, event.clientY];
  };
  const up = () => { dragging = false; last = null; };
  canvas.addEventListener("pointerdown", down);
  canvas.addEventListener("pointermove", move);
  globalThis.addEventListener("pointerup", up);

  let running = true;
  function frame() {
    if (!running || !canvas.isConnected) { stop(); return; }  // the board redrew its cards: let this one go
    if (spin) yaw += 0.004;
    resize();
    place();
    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }
  function stop() {
    if (!running) return;
    running = false;
    canvas.removeEventListener("pointerdown", down);
    canvas.removeEventListener("pointermove", move);
    globalThis.removeEventListener("pointerup", up);
    renderer.dispose();
  }
  requestAnimationFrame(frame);
  return { stop };
}
