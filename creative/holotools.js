// What you can do to a hologram beyond grabbing it, wired to creative mode's pointers (hands and the mouse):
// - throw: let go while moving fast and it flies, falls and bounces off the screen's edges until it rests; flung hard
//   at an edge it flies off the screen, and thrown into the bin it lands in it (both delete it)
// - touch: an open hand's fingertip on a hologram lights it up, with a ripple where it touched
// - the particle look's gravity well: a fist pulls the nearest hologram's points into a knot, an open palm lets go
// - edit (G): eight corner handles reshape the hologram, a colour wheel recolours it, a fist turns it
// - puppetry (R): grab and move a hologram while recording; let go and it repeats the path on a loop
import * as THREE from "three";
import {
  EXIT_SPEED, THROW_MIN_SPEED, boxCorners, createRecorder, createThrowTracker, hslToRgb, latticeCoordinates, poseAt, speedOf, stepBody,
  trilinear, wheelColor,
} from "./holomotion.js";
import { isFist, isOpenPalm, palmCenter } from "./holoar.js";
import { attachCloud, detachCloud, tintCloud, updateCloud } from "./particles.js";

const HANDLE_REACH_PX = 40;
const WHEEL_RADIUS = 62;
const DEPTH_RANGE = { back: -5, front: 3.5 };
const TOUCH_FADE = 4;            // per second
const EDGE_REBUILD_MS = 120;     // creases are recomputed this often while a corner is dragged
const FIST_TURN = 0.008;         // radians per screen pixel
const EDGE_ANGLE = 26;
const FLIGHT_STEP_S = 1 / 120;
const MAX_FLIGHT_ELAPSED_S = 0.5;
const WHITE = new THREE.Color(0xffffff);
const LATTICE_EDGES = [[0, 1], [2, 3], [4, 5], [6, 7], [0, 2], [1, 3], [4, 6], [5, 7], [0, 4], [1, 5], [2, 6], [3, 7]];

export function createHoloTools({ objects, project, screenToWorld, view, getFocus, getStyle, accent,
  inBin = () => false, discard = () => {} }) {
  const edit = { on: false, object: null, lattice: null, hover: -1, edgesAt: 0 };
  const record = { armed: false, object: null, pointer: null, recorder: null };
  const wells = new Map();   // hand key -> the hologram its fist is pulling in
  const lastFist = new Map();
  const ripples = [];
  const isGrabbed = (object, pointers) => [...pointers.values()].some((pointer) => pointer.grab?.object === object);

  // ---------- colour ----------
  function setHoloColor(object, hex) {
    object.traverse((node) => {
      if (!node.isMesh || node.userData.holoColor === undefined) return;
      node.userData.holoColor = hex;
      node.userData.pickedColor = true;
      node.material.color?.set(hex);
      node.material.emissive?.set(hex);
      node.children.find((child) => child.isLineSegments)?.material.color.set(hex);
    });
    tintCloud(object, hex);
  }

  function glow(object, amount) {
    object.traverse((node) => {
      if (!node.isMesh || node.userData.holoColor === undefined || !node.material.color) return;
      node.material.color.set(node.userData.holoColor).lerp(WHITE, amount * 0.6);
    });
    const cloud = object.userData.cloud;
    if (cloud) cloud.points.material.size = 0.045 * (1 + amount * 0.8);
  }

  // ---------- the particle look ----------
  function syncLook(object) {
    if (getStyle() === "particles") attachCloud(object, accentColor(object));
    else detachCloud(object);
  }
  const accentColor = (object) => {  // Nova's colour, or one picked on the wheel
    let picked = null;
    object.traverse((node) => { if (picked === null && node.isMesh && node.userData.pickedColor) picked = node.userData.holoColor; });
    return picked ?? new THREE.Color(`rgb(${accent})`);
  };

  // ---------- edit: a 2x2x2 lattice round the hologram ----------
  function partMatrixAtHome(part) {
    return new THREE.Matrix4().compose(part.userData.home ?? part.position, part.quaternion, part.scale);
  }

  function buildLattice(object) {
    const meshes = object.children.filter((child) => child.isMesh);
    const min = new THREE.Vector3(Infinity, Infinity, Infinity), max = new THREE.Vector3(-Infinity, -Infinity, -Infinity);
    const point = new THREE.Vector3();
    const entries = meshes.map((mesh) => {
      const matrix = partMatrixAtHome(mesh), positions = mesh.geometry.attributes.position;
      for (let i = 0; i < positions.count; i++) { point.fromBufferAttribute(positions, i).applyMatrix4(matrix); min.min(point); max.max(point); }
      return { mesh, matrix, inverse: matrix.clone().invert() };
    });
    if (!entries.length) return null;
    const pad = new THREE.Vector3(0.05, 0.05, 0.05);  // a flat shape still gets a box with some depth
    min.sub(pad); max.add(pad);
    for (const entry of entries) {
      const positions = entry.mesh.geometry.attributes.position;
      entry.uvw = new Float32Array(positions.count * 3);
      for (let i = 0; i < positions.count; i++) {
        point.fromBufferAttribute(positions, i).applyMatrix4(entry.matrix);
        const { u, v, w } = latticeCoordinates(point, min, max);
        entry.uvw.set([u, v, w], i * 3);
      }
    }
    return { corners: boxCorners(min, max), meshes: entries };
  }

  function applyLattice(final) {
    const { lattice } = edit;
    const point = new THREE.Vector3();
    for (const entry of lattice.meshes) {
      const positions = entry.mesh.geometry.attributes.position;
      for (let i = 0; i < positions.count; i++) {
        const moved = trilinear(lattice.corners, entry.uvw[i * 3], entry.uvw[i * 3 + 1], entry.uvw[i * 3 + 2]);
        point.set(moved.x, moved.y, moved.z).applyMatrix4(entry.inverse);
        positions.setXYZ(i, point.x, point.y, point.z);
      }
      positions.needsUpdate = true;
      entry.mesh.geometry.computeVertexNormals();
      entry.mesh.geometry.computeBoundingSphere();
    }
    const now = performance.now();
    if (final || now - edit.edgesAt > EDGE_REBUILD_MS) {
      edit.edgesAt = now;
      for (const { mesh } of lattice.meshes) {
        const lines = mesh.children.find((child) => child.isLineSegments);
        if (!lines) continue;
        lines.geometry.dispose();
        lines.geometry = new THREE.EdgesGeometry(mesh.geometry, EDGE_ANGLE);
      }
    }
  }

  function setEdit(on) {
    const object = on ? getFocus() : null;
    edit.on = Boolean(object);
    edit.object = object;
    edit.lattice = object ? buildLattice(object) : null;
    if (object) object.userData.explodeTarget = 0;  // reshape it whole
    if (!edit.lattice) { edit.on = false; edit.object = null; }
    document.getElementById("edit")?.classList.toggle("on", edit.on);
    return edit.on;
  }

  function handleScreens() {
    if (!edit.on || !objects.includes(edit.object)) return [];
    edit.object.updateMatrixWorld(true);
    return edit.lattice.corners.map((corner) => {
      const world = edit.object.localToWorld(new THREE.Vector3(corner.x, corner.y, corner.z));
      return { ...project(world), z: world.z };
    });
  }

  const wheelCenter = () => ({ x: 26 + WHEEL_RADIUS, y: view.height * 0.5 });

  // ---------- grabbing hooks ----------
  /** Before a normal grab: a pinch on a corner handle or the colour wheel takes it instead. */
  function grabSpecial(pointer) {
    if (!edit.on || !objects.includes(edit.object)) return false;
    if (wheelColor(pointer.point, wheelCenter(), WHEEL_RADIUS)) {
      pointer.grab = { object: edit.object, special: "wheel" };
      applySpecial(pointer);  // a tap picks at once; holding and moving keeps picking
      return true;
    }
    const handles = handleScreens();
    let best = -1, bestDistance = HANDLE_REACH_PX;
    handles.forEach((handle, index) => {
      const gap = Math.hypot(handle.x - pointer.point.x, handle.y - pointer.point.y);
      if (gap < bestDistance) { best = index; bestDistance = gap; }
    });
    if (best < 0) return false;
    pointer.grab = { object: edit.object, special: "corner", corner: best, depth: handles[best].z };
    return true;
  }

  /** A normal grab began: stop any flight or loop, and start remembering the motion. */
  function grabbed(pointer, object) {
    object.userData.flight = null;
    object.userData.path = null;
    pointer.grab.tracker = createThrowTracker();
    pointer.grab.tracker.add(performance.now() / 1000, object.position);  // where it started, even if no frame runs before the release
    if (record.armed && !record.recorder) {
      record.recorder = createRecorder();
      record.object = object;
      record.pointer = pointer;
    }
  }

  /** Corner and wheel grabs move here; true when handled. */
  function applySpecial(pointer) {
    const grab = pointer.grab;
    if (grab.special === "wheel") {
      const picked = wheelColor(pointer.point, wheelCenter(), WHEEL_RADIUS);
      if (picked) {
        const [r, g, b] = hslToRgb(picked.hue, picked.saturation, 0.62);
        setHoloColor(grab.object, (r << 16) | (g << 8) | b);
      }
      return true;
    }
    if (grab.special === "corner") {
      const local = grab.object.worldToLocal(screenToWorld(pointer.point, grab.depth));
      edit.lattice.corners = edit.lattice.corners.map((corner, index) => (index === grab.corner ? { x: local.x, y: local.y, z: local.z } : corner));
      applyLattice(false);
      return true;
    }
    return false;
  }

  const poseOf = (object) => ({ x: object.position.x, y: object.position.y, z: object.position.z,
    rx: object.rotation.x, ry: object.rotation.y, rz: object.rotation.z, s: object.scale.x });

  /** After a one-hand move of a grabbed hologram. */
  function moved(pointer, object, t) {
    pointer.grab.tracker?.add(t, object.position);
    if (record.recorder && record.pointer === pointer) record.recorder.add(t, poseOf(object));
  }

  /** A grab ended (`grab` as it was). True when it was a corner or wheel grab, so nothing else should happen. */
  function released(pointer, grab, t) {
    if (grab.special) {
      if (grab.special === "corner") {
        applyLattice(true);
        if (grab.object.userData.cloud) { detachCloud(grab.object); syncLook(grab.object); }  // points follow the new shape
      }
      return true;
    }
    const object = grab.object;
    if (record.recorder && record.pointer === pointer) {
      const path = record.recorder.finish();
      Object.assign(record, { armed: false, object: null, pointer: null, recorder: null });
      document.getElementById("record")?.classList.remove("on");
      if (path) { object.userData.path = { path, start: t }; return false; }
    }
    const velocity = grab.tracker?.velocity() ?? { x: 0, y: 0, z: 0 };
    if (speedOf(velocity) > THROW_MIN_SPEED && !object.userData.pair) {
      object.userData.flight = { x: object.position.x, y: object.position.y, z: object.position.z,
        vx: velocity.x, vy: velocity.y, vz: velocity.z };
      object.userData.spin = THREE.MathUtils.clamp(velocity.x * 0.6, -10, 10);
    }
    return false;
  }

  // ---------- every frame ----------
  function boundsAt(object, z) {
    const radius = new THREE.Box3().setFromObject(object).getBoundingSphere(new THREE.Sphere()).radius * 0.8;
    const topLeft = screenToWorld({ x: 0, y: 0 }, z), bottomRight = screenToWorld({ x: view.width, y: view.height }, z);
    const mid = (a, b) => (a + b) / 2;
    const left = Math.min(topLeft.x + radius, mid(topLeft.x, bottomRight.x)), right = Math.max(bottomRight.x - radius, left);
    const bottom = Math.min(bottomRight.y + radius, mid(topLeft.y, bottomRight.y)), top = Math.max(topLeft.y - radius, bottom);
    return { left, right, bottom, top, ...DEPTH_RANGE };
  }

  function updateFlights(elapsed, pointers) {
    const steps = Math.max(1, Math.ceil(elapsed / FLIGHT_STEP_S)), dt = elapsed / steps;
    for (const object of [...objects]) {  // a copy: discard() removes from objects
      let body = object.userData.flight;
      if (!body || isGrabbed(object, pointers)) continue;
      const bounds = boundsAt(object, body.z);
      for (let step = 0; step < steps && !body.resting && !body.escaped; step++) body = stepBody(body, dt, bounds, EXIT_SPEED);
      object.position.set(body.x, body.y, body.z);
      object.userData.flight = body.resting ? null : body;
      if (body.escaped) discard(object, "edge");
      else if (body.vy < 0 && inBin(project(object.position))) discard(object, "bin");  // falling in, not sliding past
    }
  }

  function updatePuppets(t, pointers) {
    for (const object of objects) {
      const loop = object.userData.path;
      if (!loop || isGrabbed(object, pointers)) continue;
      const pose = poseAt(loop.path, t - loop.start);
      object.position.set(pose.x, pose.y, pose.z);
      object.rotation.set(pose.rx, pose.ry, pose.rz);
      object.scale.setScalar(pose.s);
    }
  }

  function updateTouch(dt, hands) {
    const tips = hands.filter(([, pointer]) => !pointer.pinching && pointer.screen).map(([, pointer]) => pointer.screen[8]);
    for (const object of objects) {
      const center = project(object.position);
      const radius = new THREE.Box3().setFromObject(object).getBoundingSphere(new THREE.Sphere()).radius;
      const edge = project(object.position.clone().add(new THREE.Vector3(radius, 0, 0)));
      const reach = Math.hypot(edge.x - center.x, edge.y - center.y) * 0.8;
      const tip = tips.find((point) => Math.hypot(point.x - center.x, point.y - center.y) < reach);
      const before = object.userData.touch ?? 0;
      const touch = tip ? 1 : before * Math.exp(-dt * TOUCH_FADE);
      if (tip && before < 0.5) ripples.push({ x: tip.x, y: tip.y, at: performance.now() });
      object.userData.touch = touch < 0.01 ? 0 : touch;
      if (touch > 0 || before > 0) glow(object, object.userData.touch);
    }
  }

  function nearestTo(point) {
    let best = getFocus(), bestGap = Infinity;
    for (const object of objects) {
      const center = project(object.position), gap = Math.hypot(center.x - point.x, center.y - point.y);
      if (gap < bestGap) { best = object; bestGap = gap; }
    }
    return best;
  }

  function updateFists(hands) {
    for (const [key, pointer] of hands) {
      if (!pointer.landmarks || pointer.pinching) { lastFist.delete(key); continue; }
      const fist = isFist(pointer.landmarks), center = palmCenter(pointer.screen);
      if (fist && edit.on && objects.includes(edit.object)) {  // edit: a fist turns the hologram
        const last = lastFist.get(key);
        if (last) {
          edit.object.rotation.y += (center.x - last.x) * FIST_TURN;
          edit.object.rotation.x += (center.y - last.y) * FIST_TURN;
        }
        lastFist.set(key, center);
        continue;
      }
      lastFist.delete(key);
      if (getStyle() !== "particles") continue;
      if (fist && !wells.has(key)) {
        const object = nearestTo(center);
        if (object) { wells.set(key, object); object.userData.wellTarget = 1; }
      } else if (wells.has(key) && isOpenPalm(pointer.landmarks)) {
        wells.get(key).userData.wellTarget = 0;
        wells.delete(key);
      }
    }
    for (const key of [...wells.keys()]) if (!hands.some(([handKey]) => handKey === key)) wells.delete(key);  // hand left: the well stays until a palm opens
  }

  let lastUpdate = null;
  function update(t, dt, pointers, hands) {
    const elapsed = lastUpdate === null ? dt : Math.min(MAX_FLIGHT_ELAPSED_S, Math.max(0, t - lastUpdate));
    lastUpdate = t;
    updateFlights(elapsed, pointers);  // real time, sub-stepped: a throw flies as far on a slow PC
    updatePuppets(t, pointers);
    updateTouch(dt, hands);
    updateFists(hands);
    if (edit.on && !objects.includes(edit.object)) setEdit(false);
    for (const object of objects) updateCloud(object, t, dt);
  }

  // ---------- drawing on the HUD ----------
  function drawWheel(context) {
    const { x, y } = wheelCenter();
    if (context.createConicGradient) {
      const hues = context.createConicGradient(0, x, y);
      for (let stop = 0; stop <= 6; stop++) hues.addColorStop(stop / 6, `hsl(${stop * 60}, 90%, 60%)`);
      context.fillStyle = hues;
      context.beginPath(); context.arc(x, y, WHEEL_RADIUS, 0, Math.PI * 2); context.fill();
    }
    const middle = context.createRadialGradient(x, y, 0, x, y, WHEEL_RADIUS);
    middle.addColorStop(0, "rgba(255, 255, 255, 0.95)"); middle.addColorStop(1, "rgba(255, 255, 255, 0)");
    context.fillStyle = middle;
    context.beginPath(); context.arc(x, y, WHEEL_RADIUS, 0, Math.PI * 2); context.fill();
    context.strokeStyle = `rgba(${accent}, 0.8)`; context.lineWidth = 1.5;
    context.beginPath(); context.arc(x, y, WHEEL_RADIUS + 4, 0, Math.PI * 2); context.stroke();
    context.fillStyle = `rgba(${accent}, 0.9)`; context.font = "600 10px JetBrains Mono, Consolas, monospace"; context.textAlign = "center";
    context.fillText("PINCH A COLOUR", x, y + WHEEL_RADIUS + 18);
  }

  function drawEdit(context, pointers) {
    const handles = handleScreens();
    if (!handles.length) return;
    const dragged = new Set([...pointers.values()].filter((pointer) => pointer.grab?.special === "corner").map((pointer) => pointer.grab.corner));
    context.strokeStyle = `rgba(${accent}, 0.35)`; context.lineWidth = 1;
    context.beginPath();
    for (const [from, to] of LATTICE_EDGES) { context.moveTo(handles[from].x, handles[from].y); context.lineTo(handles[to].x, handles[to].y); }
    context.stroke();
    handles.forEach((handle, index) => {
      const size = dragged.has(index) ? 11 : 7;
      context.fillStyle = dragged.has(index) ? "#fff2d6" : `rgba(${accent}, 0.95)`;
      context.beginPath();
      context.moveTo(handle.x, handle.y - size); context.lineTo(handle.x + size, handle.y);
      context.lineTo(handle.x, handle.y + size); context.lineTo(handle.x - size, handle.y); context.closePath();
      context.fill();
    });
    drawWheel(context);
    banner(context, "EDIT · PINCH A CORNER TO RESHAPE · FIST TO TURN · G TO FINISH");
  }

  function banner(context, text) {
    context.font = "600 11px JetBrains Mono, Consolas, monospace"; context.textAlign = "center";
    const width = context.measureText(text).width + 24;
    context.fillStyle = "rgba(6, 9, 12, 0.7)";
    context.fillRect(view.width / 2 - width / 2, 74, width, 22);
    context.fillStyle = `rgb(${accent})`;
    context.fillText(text, view.width / 2, 89);
  }

  function draw(context, now, pointers) {
    context.save();
    for (let index = ripples.length - 1; index >= 0; index--) {
      const age = (now - ripples[index].at) / 600;
      if (age >= 1) { ripples.splice(index, 1); continue; }
      context.strokeStyle = `rgba(${accent}, ${1 - age})`; context.lineWidth = 2;
      context.beginPath(); context.arc(ripples[index].x, ripples[index].y, 8 + age * 40, 0, Math.PI * 2); context.stroke();
    }
    if (edit.on) drawEdit(context, pointers);
    if (record.armed) {
      const blink = Math.sin(now / 250) > 0;
      banner(context, record.recorder ? `${blink ? "●" : "○"} REC · LET GO TO LOOP IT` : `${blink ? "●" : "○"} REC · GRAB A HOLOGRAM AND MOVE IT`);
      if (record.object) {
        const at = project(record.object.position);
        context.fillStyle = blink ? "rgba(255, 70, 70, 0.95)" : "rgba(255, 70, 70, 0.4)";
        context.beginPath(); context.arc(at.x, at.y - 70, 6, 0, Math.PI * 2); context.fill();
      }
    }
    context.font = "600 10px JetBrains Mono, Consolas, monospace"; context.textAlign = "center";
    for (const object of objects) {
      if (!object.userData.path) continue;
      const at = project(object.position);
      context.fillStyle = `rgba(${accent}, 0.85)`;
      context.fillText("⟲ LOOP", at.x, at.y + 80);
    }
    context.restore();
  }

  // ---------- commands ----------
  function toggleRecord() {
    if (record.armed && !record.recorder) { record.armed = false; }
    else if (!record.armed) { record.armed = true; }
    document.getElementById("record")?.classList.toggle("on", record.armed);
    return record.armed;
  }

  function stopLoops(object) {
    for (const target of object ? [object] : objects) target.userData.path = null;
  }

  function setWell(object, on) {
    if (object) object.userData.wellTarget = on ? 1 : 0;
  }

  return {
    syncLook, setHoloColor, setEdit, toggleRecord, stopLoops, setWell, handles: handleScreens, wheelCenter,
    grabSpecial, grabbed, applySpecial, moved, released, update, draw,
    get state() {
      return { edit: edit.on, recording: record.armed, recordingNow: Boolean(record.recorder),
        flying: objects.filter((object) => object.userData.flight).length,
        looping: objects.filter((object) => object.userData.path).length,
        clouds: objects.filter((object) => object.userData.cloud).length };
    },
  };
}
