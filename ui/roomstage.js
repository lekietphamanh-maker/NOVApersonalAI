// Room stage v2: a Roommaster as a living AI. Its avatar in the middle shows what it is doing (idle, listening,
// thinking, speaking); its mind stream (left) shows each function it runs; its workspace (right) shows its own data;
// its own thread runs along the bottom. On a link, the Roommasters share the screen: one panel each, a beam between
// them and the board of what each found. Everything here is a view: the agent (Python) decides; this only shows it.
import { h } from "./lab.js";
import { createAvatar, avatarId } from "./avatars.js";

const STEPS_KEPT = 14, THREAD_KEPT = 12, POSTS_KEPT = 6;
const MODE_LABEL = { idle: "IDLE", armed: "LISTENING FOR YOU", listen: "LISTENING", think: "THINKING", speak: "SPEAKING",
                     offline: "OFFLINE", working: "WORKING ON IT", posted: "POSTED" };
const BRAIN_MODES = [["nova", "Same as Nova"], ["local", "This PC only"], ["auto", "Auto (balanced)"], ["online", "Online brain"]];

export function createRoomStage(root, { act, getState, rooms, onClose }) {
  const steps = {}, threads = {};
  let room = null, turnRoom = null, mode = "idle", link = null, posts = [], helperState = {}, lastUser = null;
  let avatars = [], liveReply = "";

  const settingsOf = (id) => ((getState().roommasters || {}).rooms || {})[id] || {};
  const add = (store, id, item, keep) => { store[id] = [...(store[id] || []), item].slice(-keep); };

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
  function avatar(roomInfo, size) {
    const canvas = h("canvas", { class: "rs-avatar", "aria-hidden": "true" });
    const wrap = h("div", { class: `rs-core ${size}`, "data-room": roomInfo.id }, canvas,
                   h("div", { class: "rs-state", "aria-live": "polite" }));
    requestAnimationFrame(() => avatars.push(createAvatar(avatarId(roomInfo.id), canvas, roomInfo.rgb)));
    return wrap;
  }

  function stepList(id) {
    const items = steps[id] || [];
    return h("ol", { class: "rs-steps" }, items.length
      ? items.map((step) => h("li", {}, h("b", {}, step.tool.replace(/_/g, " ")), h("span", {}, step.text)))
      : h("li", { class: "rs-empty" }, "Nothing run yet. Ask me something."));
  }

  function threadView(id) {
    const items = threads[id] || [];
    const lines = items.map((item) => h("p", { class: `rs-line ${item.role}` },
      h("b", {}, item.role === "user" ? "You" : rooms[id]?.name || "Nova"), item.text));
    if (liveReply && turnRoom === id) lines.push(h("p", { class: "rs-line assistant live" }, h("b", {}, rooms[id]?.name), liveReply));
    return h("div", { class: "rs-thread-lines" }, lines.length ? lines : h("p", { class: "rs-empty" }, "Your conversation with me shows here."));
  }

  // Dia's own data. The other rooms get their workspaces once Dia's design is approved.
  function workspace(id) {
    const state = getState();
    if (id !== "today") return h("div", { class: "rs-empty" }, "Workspace coming next.");
    const next = [
      ...(state.timers || []).filter((timer) => !timer.done).map((timer) => `Timer · ${timer.label || "running"}`),
      ...(state.reminders || []).map((item) => `Reminder · ${item.text}`)];
    const tasks = state.tasks || [];
    const headlines = ((state.brief || {}).headlines || []).slice(0, 3);
    const block = (title, items, empty) => h("div", { class: "rs-block" }, h("h4", {}, title),
      items.length ? h("ul", {}, items.map((text) => h("li", {}, text))) : h("p", { class: "rs-empty" }, empty));
    return h("div", { class: "rs-work-grid" },
      state.weather_now ? h("div", { class: "rs-block rs-weather" }, h("h4", {}, state.weather_now.label),
                            h("p", {}, (state.weather_now.lines || [])[0] || "")) : null,
      block("Up next", next.slice(0, 5), "Nothing timed. Say \"remind me at 5 to call mom\"."),
      block("Tasks", tasks.slice(0, 6), "No tasks. Say \"add a task: …\"."),
      block("Headlines", headlines.map((item) => item.title), "The brief isn't loaded yet."));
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

  function renderRoom(dock, back) {
    stopAvatars();
    root.className = "room-stage rs";
    root.replaceChildren(
      h("header", { class: "rs-top" },
        h("h2", { class: "rs-name" }, room.name), h("span", { class: "rs-title" }, room.title),
        h("span", { class: "rs-badge", title: "Its brain" }, brainLabel(room.id)),
        h("span", { class: "rs-badge", title: "Its voice" }, voiceLabel(room.id)), tunePanel(room.id)),
      h("section", { class: "rs-mind", "aria-label": "Mind stream" }, h("h3", {}, "Mind"), stepList(room.id)),
      avatar(room, "big"),
      h("section", { class: "rs-work", "aria-label": "Workspace" }, h("h3", {}, "Workspace"), workspace(room.id)),
      h("section", { class: "rs-thread", "aria-label": "Conversation" }, h("h3", {}, `Talking with ${room.name}`), threadView(room.id)),
      h("nav", { class: "rs-dock" }, dock), back);
    paintModes();
  }

  function renderLink() {
    stopAvatars();
    const ids = [link.lead || "nova", ...link.helpers];
    const panels = [];
    ids.forEach((id, index) => {
      const info = rooms[id] || { id: "nova", name: "Nova", title: "The core", rgb: "255, 178, 77" };
      if (index) panels.push(h("div", { class: "rs-beam", "aria-hidden": "true" }, h("i"), h("i"), h("i")));
      panels.push(h("section", { class: "rs-panel", "data-id": id, style: `--room: ${info.rgb}` },
        avatar(info, "small"), h("h2", { class: "rs-name" }, info.name),
        h("span", { class: "rs-title" }, index ? "helping" : "leads"),
        h("span", { class: "rs-badge" }, rooms[id] ? brainLabel(id) : "Nova's brain"), stepList(id)));
    });
    const board = posts.length
      ? posts.map((post) => h("p", { class: "rs-post", style: `--room: ${rooms[post.id]?.rgb}` },
          h("b", {}, rooms[post.id]?.name || post.id), post.text))
      : [h("p", { class: "rs-empty" }, "The board fills as each one does its part.")];
    root.className = "room-stage rs rs-linked";
    root.replaceChildren(
      h("header", { class: "rs-top" }, h("h2", { class: "rs-name" }, "Link"),
        h("span", { class: "rs-title" }, ids.map((id) => rooms[id]?.name || "Nova").join(" + ")),
        h("button", { class: "rs-end", type: "button", onclick: () => act("link_end") }, "End link")),
      h("div", { class: "rs-panels" }, panels),
      h("section", { class: "rs-board", "aria-label": "Link board" }, h("h3", {}, "Board"), board,
        h("p", { class: "rs-post live", hidden: !liveReply, style: `--room: ${rooms[link.lead]?.rgb || "255, 178, 77"}` },
          h("b", {}, rooms[link.lead]?.name || "Nova"), h("span", {}, liveReply))));
    root.hidden = false;
    paintModes();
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

  let lastDock = [], lastBack = null;
  const redraw = () => { if (link) renderLink(); else if (room) renderRoom(lastDock, lastBack); };

  return {
    open(roomInfo, dock, back) { room = roomInfo; lastDock = dock; lastBack = back; if (!link) renderRoom(dock, back); },
    close() { room = null; stopAvatars(); if (link) renderLink(); },
    isOpen: () => Boolean(room || link),
    hasLink: () => Boolean(link),
    setMode(value) { mode = value; paintModes(); },
    setLevel(level) { avatars.forEach((avatar) => avatar.setLevel(level)); },
    setGaze(x) { avatars.forEach((avatar) => avatar.setGaze(x)); },
    refresh() {  // the HUD state changed: the workspace data and the brain/voice badges follow it
      if (!room || link) return;
      root.querySelector(".rs-work")?.replaceChildren(h("h3", {}, "Workspace"), workspace(room.id));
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
        const list = link ? root.querySelector(`.rs-panel[data-id="${event.id}"] .rs-steps`)
          : room?.id === event.id ? root.querySelector(".rs-mind .rs-steps") : null;
        list?.replaceWith(stepList(event.id));
        return;
      } else if (event.type === "link_start") {
        link = { lead: event.lead, helpers: event.helpers }; posts = []; helperState = {};
      } else if (event.type === "link_post") {
        helperState[event.id] = event.state;
        if (event.state === "posted") posts = [...posts, { id: event.id, text: event.text }].slice(-POSTS_KEPT);
      } else if (event.type === "link_end") {
        link = null; posts = []; helperState = {};
        if (!room) { stopAvatars(); root.hidden = true; onClose(); return; }
      }
      redraw();
    },
    chat(item) {
      if (item.role === "user") { lastUser = { role: "user", text: item.text }; return; }
      if (item.role === "assistant" && turnRoom) add(threads, turnRoom, { role: "assistant", text: item.text }, THREAD_KEPT);
      liveReply = ""; helperState = {};
      if (room || link) redraw();
    },
    reply(text) {
      liveReply = text;
      if (link) {
        const live = root.querySelector(".rs-board .live");
        if (live) { live.hidden = !text; live.querySelector("span").textContent = text; }
        return;
      }
      const thread = root.querySelector(".rs-thread");
      if (thread && turnRoom === room?.id) thread.replaceChildren(h("h3", {}, `Talking with ${room.name}`), threadView(room.id));
    },
  };
}
