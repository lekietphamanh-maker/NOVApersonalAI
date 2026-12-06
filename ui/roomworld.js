// Living rooms: each Roommaster lives in its own room the way Nova lives on the home screen. Its avatar floats in the
// middle (breathing, drifting, leaning toward you; pulsing as you talk, spinning its rings while it thinks, sending
// waves while it speaks). Its functions are satellites flying on orbit rings around it; when it uses one, that
// satellite flares and a beam links it to the avatar. Opening a satellite flies it into the avatar and opens the full
// view; the avatar shrinks to a corner and stays with you, and comes back when the view closes. On a link the
// Roommasters share the screen, each with its satellites. Everything here is a view: the agent (Python) decides.
import { h } from "./lab.js";
import { createAvatar, avatarId } from "./avatars.js";
import { orbitPoint, ringGeometry } from "./orbits.js";
import { drawScene, satelliteSlot } from "./roomscenes.js";

const STEPS_KEPT = 14, THREAD_KEPT = 12, POSTS_KEPT = 6, STEPS_SHOWN = 6;
const FLARE_MS = 2600, LAUNCH_MS = 520, DOCK_GRACE_MS = 900, WAVE_PERIOD = 0.9;
const MODE_LABEL = { idle: "IDLE", armed: "LISTENING FOR YOU", listen: "LISTENING", think: "THINKING", speak: "SPEAKING",
                     offline: "OFFLINE", working: "WORKING ON IT", posted: "POSTED" };
const BRAIN_MODES = [["nova", "Same as Nova"], ["local", "This PC only"], ["auto", "Auto (balanced)"], ["online", "Online brain"]];
const NOVA = { id: "nova", name: "Nova", title: "The core", rgb: "255, 178, 77" };

export function createRoomWorld(root, { act, getState, rooms, ask, onClose, isCovered, closeViews, onVision }) {
  const steps = {}, threads = {};
  let room = null, satellites = [], turnRoom = null, mode = "idle", link = null, posts = [], helperState = {};
  let lastUser = null, liveReply = "", avatars = [], back = null;
  let canvas = null, context = null, running = false, level = 0, pointer = { x: 0.5, y: 0.5 };
  let docked = false, dockedAt = 0, launch = null, started = 0;
  const flares = {};       // satellite id -> time it flared
  const held = new Set();  // satellites under the pointer or focused hold still, so they are easy to tap
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const settingsOf = (id) => ((getState().roommasters || {}).rooms || {})[id] || {};
  const add = (store, id, item, keep) => { store[id] = [...(store[id] || []), item].slice(-keep); };
  window.addEventListener("pointermove", (event) => { pointer = { x: event.clientX / innerWidth, y: event.clientY / innerHeight }; });

  function brainLabel(id) {
    const brain = settingsOf(id), model = getState().model || {};
    if (brain.mode === "local") return `This PC · ${brain.model || model.name || "local"}`;
    if (brain.mode === "auto") return "Auto · balanced";
    if (brain.mode === "online") {
      const chosen = ((getState().roommasters || {}).online || []).find((item) => item.id === brain.online);
      return chosen ? `Online · ${chosen.label}` : "Online · Nova's";
    }
    return "Nova's brain";
  }
  const voiceLabel = (id) => (settingsOf(id).voice || "Nova's voice").split("(")[0].trim();

  function stopAvatars() { avatars.forEach((avatar) => avatar.stop()); avatars = []; }
  function avatar(info, size) {
    const art = h("canvas", { class: "rs-avatar", "aria-hidden": "true" });
    const video = info.id === "vision" ? h("video", { class: "iris-pupil", muted: true, autoplay: true, playsinline: true }) : null;
    const wrap = h("div", { class: `rs-core rw-core ${size}`, "data-room": info.id, style: `--room: ${info.rgb}` },
      h("div", { class: "rw-art" }, video, art), h("div", { class: "rs-state", "aria-live": "polite" }));
    if (size === "big") {
      wrap.tabIndex = 0;
      wrap.setAttribute("role", "button");
      wrap.setAttribute("aria-label", `${info.name}. Back to the room when a view is open`);
      wrap.addEventListener("click", () => { if (docked) { closeViews(); undock(); } });
    }
    requestAnimationFrame(() => avatars.push(createAvatar(avatarId(info.id), art, info.rgb)));
    return wrap;
  }

  // ---------- panels ----------

  function threadView(id) {
    const items = threads[id] || [];
    const lines = items.map((item) => h("p", { class: `rs-line ${item.role}` },
      h("b", {}, item.role === "user" ? "You" : rooms[id]?.name || "Nova"), item.text));
    if (liveReply && turnRoom === id) lines.push(h("p", { class: "rs-line assistant live" }, h("b", {}, rooms[id]?.name), liveReply));
    return h("div", { class: "rs-thread-lines" }, lines.length ? lines.slice(-4) : h("p", { class: "rs-empty" }, "Talk to me, or tap one of my functions."));
  }

  function statusView() {
    const rows = satellites.map((sat) => {
      const live = performance.now() - (flares[sat.id] || -1e9) < FLARE_MS;
      return h("li", { class: live ? "live" : "" }, h("span", {}, sat.label), h("b", {}, live ? "LIVE" : sat.ask ? "ASK" : "READY"));
    });
    const mind = (steps[room.id] || []).slice(-STEPS_SHOWN).reverse();
    return [h("h3", {}, `${room.name} · Functions`), h("ul", { class: "rw-rows" }, rows),
      h("h3", {}, "Mind"), h("ol", { class: "rs-steps" }, mind.length
        ? mind.map((step) => h("li", {}, h("b", {}, step.tool.replace(/_/g, " ")), h("span", {}, step.text)))
        : h("li", { class: "rs-empty" }, "Nothing run yet."))];
  }

  // Dia keeps her day on screen beside her: what's next, tasks and headlines.
  function dayView() {
    const state = getState();
    const next = [...(state.timers || []).filter((timer) => !timer.done).map((timer) => `Timer · ${timer.label || "running"}`),
                  ...(state.reminders || []).map((item) => `Reminder · ${item.text}`)];
    const block = (title, items, empty) => h("div", { class: "rs-block" }, h("h4", {}, title),
      items.length ? h("ul", {}, items.map((text) => h("li", {}, text))) : h("p", { class: "rs-empty" }, empty));
    return [h("h3", {}, "Today"),
      state.weather_now ? h("div", { class: "rs-block rs-weather" }, h("h4", {}, state.weather_now.label),
                            h("p", {}, (state.weather_now.lines || [])[0] || "")) : null,
      block("Up next", next.slice(0, 4), "Nothing timed."),
      block("Tasks", (state.tasks || []).slice(0, 5), "No tasks."),
      block("Headlines", ((state.brief || {}).headlines || []).slice(0, 3).map((item) => item.title), "The brief isn't loaded yet.")]
      .filter(Boolean);
  }

  function tunePanel(id) {
    const brain = settingsOf(id), state = getState(), info = state.roommasters || {};
    const select = (name, options, value) => h("select", { name, onchange: (event) =>
      act("roommaster", { id, [name]: event.target.value }) }, options.map(([key, label]) =>
        h("option", { value: key, selected: key === value }, label)));
    const models = [["", "Nova's model"], ...((state.model || {}).installed || []).map((name) => [name, name])];
    const online = [["", "Nova's online brain"], ...(info.online || []).map((item) => [item.id, item.label])];
    return h("details", { class: "rs-tune" }, h("summary", {}, "Brain & voice"), h("div", { class: "rs-tune-body" },
      h("label", {}, "Thinks with", select("mode", BRAIN_MODES, brain.mode || "nova")),
      h("label", {}, "Model on this PC", select("model", models, brain.model || "")),
      h("label", {}, "Online brain", select("online", online, brain.online || "")),
      h("label", {}, "Voice", select("voice", (info.voices || []).map((name) => [name, name.split("(")[0].trim()]), brain.voice)),
      h("label", { class: "rs-check" }, h("input", { type: "checkbox", checked: info.delegate !== false,
        onchange: (event) => act("roommasters_delegate", { on: event.target.checked }) }), "Nova hands jobs to Roommasters"),
      brain.online && brain.online_ready === false ? h("p", { class: "rs-warn" }, "That online brain isn't set up: Nova's is used.") : null));
  }

  function satelliteButton(sat) {
    const orb = sat.avatar ? h("canvas", { class: "rw-sat-orb", "aria-hidden": "true" }) : h("span", { class: "rw-sat-dot" });
    const button = h("button", { type: "button", class: `rw-sat${sat.ask ? " ask" : ""}`, "data-sat": sat.id,
      style: sat.rgb ? `--room: ${sat.rgb}` : "", "aria-label": `${sat.label}: ${sat.hint || "open"}`, title: sat.hint || "",
      onclick: () => openSatellite(sat.id), onpointerenter: () => { held.add(sat.id); }, onpointerleave: () => held.delete(sat.id),
      onfocus: () => held.add(sat.id), onblur: () => held.delete(sat.id) }, orb, h("span", { class: "rw-sat-name" }, sat.label));
    if (sat.avatar) requestAnimationFrame(() => avatars.push(createAvatar(sat.avatar, orb, sat.rgb)));
    return button;
  }

  function renderRoom() {
    stopAvatars();
    canvas = h("canvas", { class: "rw-scene", "aria-hidden": "true" });
    context = canvas.getContext("2d");
    root.className = "room-stage rs rw";
    root.dataset.room = room.id;
    root.style.setProperty("--room", room.rgb);
    root.replaceChildren(...[canvas,
      h("header", { class: "rs-top" },
        h("h2", { class: "rs-name" }, room.name), h("span", { class: "rs-title" }, room.title),
        h("span", { class: "rs-badge", title: "Its brain" }, brainLabel(room.id)),
        h("span", { class: "rs-badge", title: "Its voice" }, voiceLabel(room.id)), tunePanel(room.id)),
      room.id === "today" ? h("aside", { class: "rw-day", "aria-label": "Today" }, dayView()) : null,
      h("aside", { class: "rw-status", "aria-label": `${room.name}'s functions and mind` }, statusView()),
      avatar(room, "big"),
      h("nav", { class: "rw-sats", "aria-label": `${room.name}'s functions` }, satellites.map(satelliteButton)),
      h("section", { class: "rs-thread", "aria-label": "Conversation" }, h("h3", {}, `Talking with ${room.name}`), threadView(room.id)),
      back].filter(Boolean));  // replaceChildren would print a null as the text "null"
    if (room.id === "vision") onVision?.(root.querySelector(".iris-pupil"));
    paintModes();
    startLoop();
  }

  function renderLink() {
    stopAvatars();
    docked = false;
    const ids = [link.lead || "nova", ...link.helpers];
    const panels = [];
    ids.forEach((id, index) => {
      const info = rooms[id] || NOVA;
      if (index) panels.push(h("div", { class: "rs-beam", "aria-hidden": "true" }, h("i"), h("i"), h("i")));
      panels.push(h("section", { class: "rs-panel", "data-id": id, style: `--room: ${info.rgb}` },
        avatar(info, "small"), h("h2", { class: "rs-name" }, info.name),
        h("span", { class: "rs-title" }, index ? "helping" : "leads"),
        h("span", { class: "rs-badge" }, rooms[id] ? brainLabel(id) : "Nova's brain"),
        h("ol", { class: "rs-steps" }, (steps[id] || []).slice(-4).map((step) =>
          h("li", {}, h("b", {}, step.tool.replace(/_/g, " ")), h("span", {}, step.text))))));
    });
    const board = posts.length
      ? posts.map((post) => h("p", { class: "rs-post", style: `--room: ${rooms[post.id]?.rgb}` },
          h("b", {}, rooms[post.id]?.name || post.id), post.text))
      : [h("p", { class: "rs-empty" }, "The board fills as each one does its part.")];
    canvas = h("canvas", { class: "rw-scene", "aria-hidden": "true" });
    context = canvas.getContext("2d");
    root.className = "room-stage rs rw rs-linked";
    root.replaceChildren(canvas,
      h("header", { class: "rs-top" }, h("h2", { class: "rs-name" }, "Link"),
        h("span", { class: "rs-title" }, ids.map((id) => rooms[id]?.name || "Nova").join(" + ")),
        h("button", { class: "rs-end", type: "button", onclick: () => act("link_end") }, "End link")),
      h("div", { class: "rs-panels" }, panels),
      h("section", { class: "rs-board", "aria-label": "Link board" }, h("h3", {}, "Board"), board,
        h("p", { class: "rs-post live", hidden: !liveReply, style: `--room: ${rooms[link.lead]?.rgb || NOVA.rgb}` },
          h("b", {}, rooms[link.lead]?.name || "Nova"), h("span", {}, liveReply))));
    root.hidden = false;
    paintModes();
    startLoop();
  }

  function modeFor(id) {
    if (helperState[id]) return helperState[id];
    if (mode === "listen" || mode === "armed" || mode === "offline") return mode;
    return turnRoom === id || (link && (link.lead || "nova") === id && turnRoom === link.lead) ? mode : "idle";
  }
  function paintModes() {
    root.querySelectorAll(".rs-core").forEach((core) => {
      const current = modeFor(core.dataset.room);
      core.dataset.mode = current;
      core.querySelector(".rs-state").textContent = MODE_LABEL[current] || "";
    });
  }
  const redraw = () => { if (link) renderLink(); else if (room) renderRoom(); };

  // ---------- satellites: flare, open, dock ----------

  function flare(tool) {
    const sat = satellites.find((item) => (item.tools || []).includes(tool));
    if (!sat) return;
    flares[sat.id] = performance.now();
    root.querySelector(`.rw-sat[data-sat="${sat.id}"]`)?.classList.add("flare");
    setTimeout(() => root.querySelector(`.rw-sat[data-sat="${sat.id}"]`)?.classList.remove("flare"), FLARE_MS);
  }

  function openSatellite(id) {
    const sat = satellites.find((item) => item.id === id);
    if (!sat || launch) return false;
    flares[sat.id] = performance.now();
    if (sat.ask) { ask(sat.ask); refreshStatus(); return true; }  // a question for the Roommaster: it answers right here
    if (sat.stay) { sat.open(); refreshStatus(); return true; }   // runs at once; the room stays up
    if (reduced) { dock(); sat.open(); return true; }
    launch = { sat, start: performance.now() };  // the satellite flies into the avatar, then the view opens
    return true;
  }

  // Docked, the avatar has its own rail down the left edge and the full-screen views move over to make room for it.
  function setDocked(on) {
    docked = on;
    root.classList.toggle("rw-docked", on);
    document.documentElement.classList.toggle("room-docked", on);
  }
  function dock() {
    setDocked(true); dockedAt = performance.now();
    if (room?.id === "vision") onVision?.(null);
  }
  function undock() {
    if (!docked) return;
    setDocked(false);
    if (room?.id === "vision") onVision?.(root.querySelector(".iris-pupil"));
    refreshStatus();
  }
  function refreshStatus() { if (room && !link) root.querySelector(".rw-status")?.replaceChildren(...statusView()); }

  // ---------- the living loop ----------

  function geometry() {
    const width = innerWidth, height = innerHeight;
    const side = room?.id === "today" ? 0.21 : 0.17;  // the panels beside the avatar
    const cx = width / 2, cy = height * 0.47;
    const radius = Math.max(70, Math.min(width * 0.13, height * 0.19, 190));
    return { width, height, cx, cy, radius, spaceX: Math.max(radius * 1.8, width * (0.5 - side) - 40),
             spaceY: Math.max(radius * 1.3, Math.min(cy - 90, height * 0.72 - cy)) };
  }

  function fitCanvas(width, height) {
    const ratio = Math.min(devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
      canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio);
    }
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, height);
  }

  function placeAvatar(core, geo, t) {
    const live = modeFor(room.id);
    const drift = reduced ? [0, 0] : [Math.sin(t * 0.6) * 7, Math.cos(t * 0.45) * 9];
    const lean = reduced ? [0, 0] : [(pointer.x - 0.5) * 26, (pointer.y - 0.5) * 16];
    const swell = 1 + (live === "listen" ? level * 0.09 : 0) + (live === "speak" ? Math.sin(t * 7) * 0.015 : 0);
    let zoom = 1, fade = 1;
    if (launch) {  // the satellite dives in and the avatar zooms toward you, like entering the globe
      const k = Math.min(1, (performance.now() - launch.start) / LAUNCH_MS);
      zoom = 1 + k * k * 1.6; fade = 1 - k * 0.7;
    }
    core.style.left = `${geo.cx}px`; core.style.top = `${geo.cy}px`;
    core.style.width = `${geo.radius * 2}px`;
    core.style.opacity = String(fade);
    core.style.transform = `translate(-50%, -50%) translate(${drift[0] + lean[0]}px, ${drift[1] + lean[1]}px) scale(${swell * zoom})`;
  }

  function drawOrbits(geo, t, dt) {
    const live = modeFor(room.id), speed = live === "think" || live === "working" ? 3.5 : 1;
    const out = [];
    satellites.forEach((sat, index) => {
      const slot = satelliteSlot(index, satellites.length);
      const ring = ringGeometry(slot.ring, slot.rings, geo.radius * 0.82, geo.spaceX, geo.spaceY);
      if (!reduced && !held.has(sat.id)) sat.angle = (sat.angle ?? slot.angle) + dt * speed * (slot.ring % 2 ? -0.11 : 0.14);
      const angle = sat.angle ?? slot.angle;
      if (index < slot.rings) {  // each ring drawn once
        context.save(); context.translate(geo.cx, geo.cy); context.rotate(ring.tilt);
        context.strokeStyle = `rgba(${room.rgb}, ${speed > 1 ? 0.3 : 0.14})`; context.lineWidth = 1;
        context.beginPath(); context.ellipse(0, 0, ring.rx, ring.ry, 0, 0, Math.PI * 2); context.stroke();
        context.restore();
      }
      let [x, y] = orbitPoint(geo.cx, geo.cy, ring.rx, ring.ry, ring.tilt, angle);
      const flaring = performance.now() - (flares[sat.id] || -1e9) < FLARE_MS;
      if (!reduced) for (let step = 1; step <= 7; step++) {  // the motion trail
        const [tx, ty] = orbitPoint(geo.cx, geo.cy, ring.rx, ring.ry, ring.tilt, angle - step * 0.06 * Math.sign(slot.ring % 2 ? -1 : 1));
        context.fillStyle = `rgba(${sat.rgb || room.rgb}, ${(flaring ? 0.5 : 0.22) * (1 - step / 8)})`;
        context.beginPath(); context.arc(tx, ty, 3.5, 0, Math.PI * 2); context.fill();
      }
      if (launch?.sat === sat) {
        const k = Math.min(1, (performance.now() - launch.start) / LAUNCH_MS), ease = k * k * (3 - 2 * k);
        x += (geo.cx - x) * ease; y += (geo.cy - y) * ease;
      }
      if (flaring) beam(geo, x, y, sat.rgb || room.rgb, t);
      out.push({ sat, x, y, flare: flaring });
    });
    return out;
  }

  function beam(geo, x, y, rgb, t) {
    context.strokeStyle = `rgba(${rgb}, 0.55)`; context.lineWidth = 2;
    context.beginPath(); context.moveTo(geo.cx, geo.cy); context.lineTo(x, y); context.stroke();
    for (let spark = 0; spark < 3; spark++) {
      const u = (t * 1.4 + spark / 3) % 1;
      context.fillStyle = "rgba(255, 255, 255, 0.85)";
      context.beginPath(); context.arc(geo.cx + (x - geo.cx) * u, geo.cy + (y - geo.cy) * u, 2.5, 0, Math.PI * 2); context.fill();
    }
  }

  function waves(geo, t) {  // speaking: rings roll out of the avatar
    if (modeFor(room.id) !== "speak" || reduced) return;
    for (let wave = 0; wave < 3; wave++) {
      const phase = ((t / WAVE_PERIOD) + wave / 3) % 1;
      context.strokeStyle = `rgba(${room.rgb}, ${(1 - phase) * 0.35})`; context.lineWidth = 2;
      context.beginPath(); context.arc(geo.cx, geo.cy, geo.radius * (0.9 + phase * 1.1), 0, Math.PI * 2); context.stroke();
    }
  }

  function roomFrame(now, t, dt) {
    const geo = geometry();
    fitCanvas(geo.width, geo.height);
    if (docked) {
      if (now - dockedAt > DOCK_GRACE_MS && !isCovered()) undock();  // the view closed: back to the room
      return;
    }
    const placed = drawOrbits(geo, t, dt);
    drawScene(room.id, context, { ...geo, t, level, mode: modeFor(room.id), rgb: room.rgb, satellites: placed });
    waves(geo, t);
    for (const { sat, x, y } of placed) {
      const button = root.querySelector(`.rw-sat[data-sat="${sat.id}"]`);
      if (button) button.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%)`;
    }
    const core = root.querySelector(".rw-core.big");
    if (core) placeAvatar(core, geo, t);
    if (launch && now - launch.start >= LAUNCH_MS) {
      const { sat } = launch;
      launch = null;
      dock();
      sat.open();
    }
  }

  // On a link each Roommaster keeps a few of its satellites circling it, so the pair reads as two rooms joined.
  function linkFrame(t) {
    fitCanvas(innerWidth, innerHeight);
    root.querySelectorAll(".rs-panel").forEach((panel, index) => {
      const art = panel.querySelector(".rs-avatar")?.getBoundingClientRect();
      if (!art) return;
      const cx = art.left + art.width / 2, cy = art.top + art.height / 2, rgb = rooms[panel.dataset.id]?.rgb || NOVA.rgb;
      for (let dot = 0; dot < 4; dot++) {
        const [x, y] = orbitPoint(cx, cy, art.width * 0.72, art.height * 0.28, (index % 2 ? 0.25 : -0.25),
          t * (0.5 + dot * 0.08) + (dot / 4) * Math.PI * 2);
        context.fillStyle = `rgba(${rgb}, 0.75)`;
        context.beginPath(); context.arc(x, y, 4, 0, Math.PI * 2); context.fill();
      }
    });
  }

  let last = 0;
  function frame(now) {
    if (!running || !canvas?.isConnected) { running = false; return; }
    const t = (now - started) / 1000, dt = Math.min(0.05, (now - last) / 1000 || 0);
    last = now;
    level *= 0.92;
    if (link) linkFrame(t); else if (room) roomFrame(now, t, dt);
    requestAnimationFrame(frame);
  }
  function startLoop() {
    if (running) return;
    running = true; started = started || performance.now(); last = performance.now();
    requestAnimationFrame(frame);
  }

  // ---------- public ----------

  return {
    open(roomInfo, roomSatellites, backButton) {
      room = roomInfo; satellites = roomSatellites.map((sat) => ({ ...sat })); back = backButton; held.clear();
      setDocked(false); launch = null;
      if (!link) renderRoom();
    },
    close() {
      if (room?.id === "vision") onVision?.(null);
      room = null; setDocked(false); launch = null; stopAvatars();
      if (link) renderLink(); else { running = false; root.removeAttribute("data-room"); }
    },
    openSatellite,
    isOpen: () => Boolean(room || link),
    isDocked: () => docked,
    hasLink: () => Boolean(link),
    setMode(value) { mode = value; paintModes(); },
    setLevel(value) { level = Math.max(level, Math.min(1, Number(value) || 0)); avatars.forEach((item) => item.setLevel(value)); },
    setGaze(x) { avatars.forEach((item) => item.setGaze(x)); },
    refresh() {  // the HUD state changed: Dia's day, the status rows and the brain/voice badges follow it
      if (!room || link) return;
      root.querySelector(".rw-day")?.replaceChildren(...dayView());
      refreshStatus();
      const [brain, voice] = root.querySelectorAll(".rs-top .rs-badge");
      if (brain) brain.textContent = brainLabel(room.id);
      if (voice) voice.textContent = voiceLabel(room.id);
    },
    event(event) {
      if (event.type === "room_turn") {
        turnRoom = event.id; liveReply = "";
        if (lastUser && event.id) add(threads, event.id, lastUser, THREAD_KEPT);
        lastUser = null;
      } else if (event.type === "room_step") {
        if (!event.id) return;
        add(steps, event.id, { tool: event.tool, text: event.text }, STEPS_KEPT);
        if (room?.id === event.id && !link) { flare(event.tool); refreshStatus(); return; }
      } else if (event.type === "link_start") {
        link = { lead: event.lead, helpers: event.helpers }; posts = []; helperState = {};
      } else if (event.type === "link_post") {
        helperState[event.id] = event.state;
        if (event.state === "posted") posts = [...posts, { id: event.id, text: event.text }].slice(-POSTS_KEPT);
      } else if (event.type === "link_end") {
        link = null; posts = []; helperState = {};
        if (!room) { stopAvatars(); running = false; root.hidden = true; onClose(); return; }
      }
      // a room is redrawn only when a link starts or ends; a new turn just repaints the states (the avatars keep going)
      if (link || event.type === "link_end") redraw(); else paintModes();
    },
    chat(item) {
      if (item.role === "user") { lastUser = { role: "user", text: item.text }; return; }
      if (item.role === "assistant" && turnRoom) add(threads, turnRoom, { role: "assistant", text: item.text }, THREAD_KEPT);
      liveReply = ""; helperState = {};
      if (link) renderLink();
      else if (room) root.querySelector(".rs-thread")?.replaceChildren(h("h3", {}, `Talking with ${room.name}`), threadView(room.id));
    },
    reply(text) {
      liveReply = text;
      if (link) {
        const live = root.querySelector(".rs-board .live");
        if (live) { live.hidden = !text; live.querySelector("span").textContent = text; }
        return;
      }
      if (room && turnRoom === room.id) root.querySelector(".rs-thread")?.replaceChildren(h("h3", {}, `Talking with ${room.name}`), threadView(room.id));
    },
  };
}
