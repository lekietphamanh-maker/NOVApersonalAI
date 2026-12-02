// Three "room" dots that orbit the Nova core on the home view. Additive overlay: it reads the core's box and draws
// around it, but never touches the orb itself. Each room is a button (keyboard + screen-reader friendly); the faint
// rings and motion trails are drawn on a canvas behind the buttons. Hidden whenever a full-screen view covers the stage.

// A point on an ellipse of radii rx/ry, rotated by `tilt`, centred at cx,cy. Pure, so the geometry can be tested.
export function orbitPoint(cx, cy, rx, ry, tilt, angle) {
  const x = rx * Math.cos(angle);
  const y = ry * Math.sin(angle);
  return [cx + x * Math.cos(tilt) - y * Math.sin(tilt), cy + x * Math.sin(tilt) + y * Math.cos(tilt)];
}

const TRAIL = 9;              // fading dots behind each room
const RADIUS_SPAN = [0.52, 0.78]; // ring size as a fraction of the core box's smaller half-dimension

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
    // Spread the three rings in size and tilt so they read as distinct, crossing orbits like the reference sketch.
    const t = rooms.length > 1 ? index / (rooms.length - 1) : 0;
    return { room, button, angle: index * ((Math.PI * 2) / rooms.length) + 0.4,
      size: RADIUS_SPAN[0] + (RADIUS_SPAN[1] - RADIUS_SPAN[0]) * t,
      flat: 0.34 + index * 0.08, tilt: -0.5 + index * 0.9, speed: (index % 2 ? -1 : 1) * (0.26 - index * 0.04) };
  });

  let visible = false, running = false, active = false, last = 0;

  // Match the layer to the orb's on-screen box every frame, so the orbits sit around the orb and stay aligned even
  // when the stage slides (drawer open). The box is read from the core canvas, which is never modified.
  function fitToAnchor() {
    const box = anchor.getBoundingClientRect();
    layer.style.left = `${box.left}px`;
    layer.style.top = `${box.top}px`;
    layer.style.width = `${box.width}px`;
    layer.style.height = `${box.height}px`;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(box.width * ratio);
    canvas.height = Math.round(box.height * ratio);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    return { width: box.width, height: box.height };
  }

  function frame(now) {
    if (!visible) { running = false; return; }
    const { width, height } = fitToAnchor();
    const cx = width / 2, cy = height / 2;
    const unit = Math.min(width, height) / 2;
    const dt = Math.min(0.05, (now - last) / 1000 || 0);
    last = now;
    context.clearRect(0, 0, width, height);

    const glow = active ? 2 : 1;  // Nova awake -> brighter rings and trails (the dots themselves grow via CSS)
    for (const item of items) {
      if (!reduced) item.angle += item.speed * dt;
      const rx = unit * item.size, ry = unit * item.size * item.flat;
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
