// Three "room" dots that orbit the Nova core on the home view. Additive overlay: it reads the core's box and draws
// around it, but never touches the orb itself. Each room is a button (keyboard + screen-reader friendly); the faint
// rings and motion trails are drawn on a canvas behind the buttons. Hidden whenever a full-screen view covers the stage.

// A point on an ellipse of radii rx/ry, rotated by `tilt`, centred at cx,cy. Pure, so the geometry can be tested.
export function orbitPoint(cx, cy, rx, ry, tilt, angle) {
  const x = rx * Math.cos(angle);
  const y = ry * Math.sin(angle);
  return [cx + x * Math.cos(tilt) - y * Math.sin(tilt), cy + x * Math.sin(tilt) + y * Math.cos(tilt)];
}

const TRAIL = 9;          // fading dots behind each room
const TILT = -0.07;       // every ring shares one tilt, so nested rings never cross
const INNER = [2.3, 1.55];  // the innermost ring's half-width and half-height, in orb radii: clear of the orb and its glow
const MIN_GAP = 24;       // px between neighbouring rings on the short axis; below this the orb shrinks instead
const MAX_GAP = 0.34;     // in orb radii: on a huge window the rings stop spreading here
const MIN_SCALE = 0.55;   // the orb never shrinks below this to make room
const EDGE_MARGIN = 44;   // room for a dot and its name inside the window

// The gold orb's radius, the same formula core.js uses (core.js is never modified; this only mirrors it).
export function orbRadius(width, height) {
  return Math.max(60, Math.min(165, Math.min(width / 2.8, height / 2.6) * 0.62));
}

const clamp = (value, low, high) => Math.max(low, Math.min(high, value));

// Ring `index` of `count`: concentric ellipses with one shared tilt, the innermost INNER orb radii out, each next one
// at least MIN_GAP further, spread evenly over whatever space the window gives. Concentric and equally tilted, so no
// two rings ever cross, and none crosses the orb.
export function ringGeometry(index, count, radius, spaceX, spaceY) {
  const innerX = radius * INNER[0], innerY = radius * INNER[1];
  const steps = Math.max(1, count - 1);
  const gapY = clamp((spaceY - innerY) / steps, MIN_GAP, Math.max(MIN_GAP, radius * MAX_GAP));
  const gapX = clamp((spaceX - innerX) / steps, gapY, gapY * 2.5);
  return { rx: innerX + index * gapX, ry: innerY + index * gapY, tilt: TILT };
}

// How much to shrink the orb's box (width x height) so `count` rings fit in `spaceY` with MIN_GAP between them.
// 1 when they already fit; never below MIN_SCALE.
export function orbScale(width, height, count, spaceY) {
  const fits = (scale) => orbRadius(width * scale, height * scale) * INNER[1] + Math.max(0, count - 1) * MIN_GAP <= spaceY;
  let scale = 1;
  while (scale > MIN_SCALE && !fits(scale)) scale -= 0.01;
  return Math.max(MIN_SCALE, Math.round(scale * 100) / 100);
}

export function createOrbits(layer, anchor, rooms, { onEnter, reduced = false } = {}) {
  const canvas = document.createElement("canvas");
  canvas.className = "orbit-rings";
  canvas.setAttribute("aria-hidden", "true");
  layer.append(canvas);
  const context = canvas.getContext("2d");

  const items = rooms.map((room, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "orbit-room";
    button.style.setProperty("--room", room.rgb);
    button.setAttribute("aria-label", `Open the ${room.label} room (${room.name})`);
    button.innerHTML = `<span class="orbit-dot"></span><span class="orbit-name">${room.name}<small>${room.label}</small></span>`;
    button.addEventListener("click", () => onEnter?.(room.id));
    layer.append(button);
    return { room, button, index, angle: index * ((Math.PI * 2) / rooms.length) + 0.4,
      speed: (index % 2 ? -1 : 1) * Math.max(0.08, 0.24 - index * 0.025) };
  });

  let visible = false, running = false, active = false, last = 0, scale = 1, asleep = 1;

  // Shrinks the orb (a CSS scale on the core canvas, which core.js reads back as a smaller box) when the window is too
  // short for every ring to keep its gap. Only while the rings show; full size otherwise.
  function setScale(next) {
    if (Math.abs(next - scale) < 0.01) return;
    scale = next;
    anchor.style.transform = scale < 1 ? `scale(${scale})` : "";
  }

  // The layer covers the window so the wide rings can reach past the orb's own box; its centre follows the orb every
  // frame, so the orbits stay aligned even when the stage slides (drawer open). The core canvas is only read.
  function fitToAnchor() {
    const box = anchor.getBoundingClientRect();
    const width = window.innerWidth || box.left + box.width, height = window.innerHeight || box.top + box.height;
    layer.style.left = "0px";
    layer.style.top = "0px";
    layer.style.width = `${width}px`;
    layer.style.height = `${height}px`;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    const cx = box.left + box.width / 2, cy = box.top + box.height / 2 - Math.min(26, box.height * 0.04);
    return { width, height, cx, cy, radius: orbRadius(box.width, box.height), halfWidth: (anchor.offsetWidth || box.width) / 2 };
  }

  function frame(now) {
    if (!visible) { running = false; setScale(1); return; }
    const { width, height, cx, cy, radius, halfWidth } = fitToAnchor();
    // sideways the rings stay inside the orb's own column (the panels beside it stay clear); up and down they may use
    // the window, since the orb's box is often shorter than the rings need
    const spaceX = Math.max(radius * 1.8, halfWidth - EDGE_MARGIN);
    const spaceY = Math.max(radius * 1.4, Math.min(cy, height - cy) - EDGE_MARGIN);
    setScale(orbScale(anchor.offsetWidth || width, anchor.offsetHeight || height, items.length, spaceY));
    const dt = Math.min(0.05, (now - last) / 1000 || 0);
    last = now;
    context.clearRect(0, 0, width, height);

    // Asleep, the core is only a thin line, easy to lose among six coloured rings: a faint gold shell keeps Nova there.
    asleep += ((active ? 0 : 1) - asleep) * Math.min(1, dt * 3);
    if (asleep > 0.02) {
      const shell = context.createRadialGradient(cx, cy, radius * 0.1, cx, cy, radius * 1.08);
      shell.addColorStop(0, `rgba(255, 178, 77, ${0.09 * asleep})`);
      shell.addColorStop(0.8, `rgba(255, 178, 77, ${0.04 * asleep})`);
      shell.addColorStop(1, "rgba(255, 178, 77, 0)");
      context.fillStyle = shell;
      context.beginPath(); context.arc(cx, cy, radius * 1.08, 0, Math.PI * 2); context.fill();
      context.strokeStyle = `rgba(255, 196, 120, ${0.22 * asleep})`;
      context.lineWidth = 1;
      context.beginPath(); context.arc(cx, cy, radius, 0, Math.PI * 2); context.stroke();
    }

    const glow = active ? 2 : 1;  // Nova awake -> brighter rings and trails (the dots themselves grow via CSS)
    for (const item of items) {
      if (!reduced) item.angle += item.speed * dt;
      const { rx, ry, tilt } = ringGeometry(item.index, items.length, radius, spaceX, spaceY);
      item.tilt = tilt;
      // the orbit path
      context.save();
      context.translate(cx, cy);
      context.rotate(item.tilt);
      context.strokeStyle = `rgba(${item.room.rgb}, ${0.12 * glow})`;
      context.lineWidth = active ? 1.5 : 1;
      context.beginPath();
      context.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
      context.stroke();
      context.restore();
      // the motion trail
      if (!reduced) {
        for (let step = 1; step <= TRAIL; step++) {
          const [tx, ty] = orbitPoint(cx, cy, rx, ry, item.tilt, item.angle - step * 0.07);
          context.fillStyle = `rgba(${item.room.rgb}, ${Math.min(0.5, 0.18 * glow) * (1 - step / (TRAIL + 1))})`;
          context.beginPath();
          context.arc(tx, ty, active ? 5 : 4, 0, Math.PI * 2);
          context.fill();
        }
      }
      // the room button rides the head of the trail
      const [x, y] = orbitPoint(cx, cy, rx, ry, item.tilt, item.angle);
      item.button.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%)`;
    }
    requestAnimationFrame(frame);
  }

  function start() { if (!running && visible) { running = true; last = performance.now(); requestAnimationFrame(frame); } }

  return {
    setVisible(next) {
      if (next === visible) return;
      visible = next;
      layer.classList.toggle("on", next);
      if (next) start();
    },
    isVisible() { return visible; },
    setActive(on) { if (on === active) return; active = Boolean(on); layer.classList.toggle("active", active); },
  };
}
