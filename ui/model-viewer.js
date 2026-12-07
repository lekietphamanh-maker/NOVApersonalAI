// A small self-contained three.js viewer for a Workplace "model" item: the rough 3D build Nova laid out from a video
// (meshes from the shared creative/model-build.js). It frames the whole thing, turns slowly, and lets the owner drag
// to orbit. The loop stops by itself once the canvas leaves the page (the board redraws its cards), so nothing leaks.
import * as THREE from "/three/three.module.js";
import { buildModelGroup } from "/shared/model-build.js";

export function createModelViewer(canvas, spec) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, globalThis.devicePixelRatio || 1));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1000);
  scene.add(new THREE.HemisphereLight(0xdfefff, 0x20303a, 1.1));
  const key = new THREE.DirectionalLight(0xffffff, 1.3);
  key.position.set(4, 8, 6);
  scene.add(key);

  // The build comes centred; pull the camera back to fit it and keep that as the orbit distance.
  const { group, span } = buildModelGroup(THREE, spec);
  scene.add(group);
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
