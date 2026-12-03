// Three "room" dots that orbit the Nova core on the home view. Additive overlay: it reads the core's box and draws
// around it, but never touches the orb itself. Each room is a button (keyboard + screen-reader friendly); the faint
// rings and motion trails are drawn on a canvas behind the buttons. Hidden whenever a full-screen view covers the stage.

// A point on an ellipse of radii rx/ry, rotated by `tilt`, centred at cx,cy. Pure, so the geometry can be tested.
export function orbitPoint(cx, cy, rx, ry, tilt, angle) {
  const x = rx * Math.cos(angle);
  const y = ry * Math.sin(angle);
  return [cx + x * Math.cos(tilt) - y * Math.sin(tilt), cy + x * Math.sin(tilt) + y * Math.cos(tilt)];
}

const TRAIL = 9;               // fading dots behind each room
const CLEARANCE = [1.5, 2.1];  // each ring's nearest point to the orb's centre, in orb radii (inner ring -> outer ring)
const REACH = [2.0, 3.3];      // each ring's widest point, in orb radii; the screen is wide, so the rings spread sideways
const EDGE_MARGIN = 44;        // room for a dot and its name inside the window

// The gold orb's radius, the same formula core.js uses (core.js is never modified; this only mirrors it).
export function orbRadius(width, height) {
  return Math.max(60, Math.min(165, Math.min(width / 2.8, height / 2.6) * 0.62));
}

const lerp = (from, to, t) => from + (to - from) * t;

// Ring `index` of `count`: a wide, gently tilted ellipse whose nearest point stays at least CLEARANCE[0] orb radii from
// the centre, so no dot or trail crosses the orb. The rings spread evenly between that inner edge and whatever space
// the window has (up to CLEARANCE[1] / REACH[1]), so on a small window they stay apart instead of bunching up.
export function ringGeometry(index, count, radius, spaceX, spaceY) {
  const t = count > 1 ? index / (count - 1) : 0;
  const innerY = radius * CLEARANCE[0], innerX = radius * REACH[0];
  const outerY = Math.max(innerY, Math.min(radius * CLEARANCE[1], spaceY));
  const outerX = Math.max(innerX, Math.min(radius * REACH[1], spaceX));
  const rx = lerp(innerX, outerX, t);
  const ry = Math.min(lerp(innerY, outerY, t), rx * 0.85);
  const tilt = (index % 2 ? 1 : -1) * (0.08 + 0.03 * index);
  return { rx, ry, tilt };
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

  let visible = false, running = false, active = false, last = 0;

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
    return { width, height, cx, cy, radius: orbRadius(box.width, box.height), halfWidth: box.width / 2 };
  }

  function frame(now) {
    if (!visible) { running = false; return; }
    const { width, height, cx, cy, radius, halfWidth } = fitToAnchor();
    // sideways the rings stay inside the orb's own column (the panels beside it stay clear); up and down they may use
    // the window, since the orb's box is often shorter than the rings need
    const spaceX = Math.max(radius * 1.8, halfWidth - EDGE_MARGIN);
    const spaceY = Math.max(radius * 1.4, Math.min(cy, height - cy) - EDGE_MARGIN);
    const dt = Math.min(0.05, (now - last) / 1000 || 0);
    last = now;
    context.clearRect(0, 0, width, height);

    const glow = active ? 2 : 1;  // Nova awake -> brighter rings and trails (the dots themselves grow via CSS)
    for (const item of items) {
      if (!reduced) item.angle += item.speed * dt;
      const { rx, ry, tilt } = ringGeometry(item.index, items.length, radius, spaceX, spaceY);
      item.tilt = tilt;
      // the orbit path
      context.save();
      context.translate(cx, cy);
      context.rotate(item.tilt);
      context.strokeStyle = `rgba(${item.room.rgb}, ${0.16 * glow})`;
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
