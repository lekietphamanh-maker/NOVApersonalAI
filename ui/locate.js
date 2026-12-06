// Geo's Locate drawer, on the globe: drop, paste or pick a photo (JPG, PNG or WEBP) and Geo says where it was taken.
// The photo goes to Nova on this PC and is kept in memory only; the answer comes back as "locate" events: the place,
// how sure (exact, nearby, area or unknown), the evidence cards, and a warning when the photo carried GPS. The globe
// flies to the place and draws the confidence circle.
import { h } from "./lab.js";

const TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 20_000_000;
const TIER_TEXT = { exact: "Exact", nearby: "Nearby", area: "Area", unknown: "Unknown" };

/** Which file of a drop or paste to use: the first JPG, PNG or WEBP. */
export function pickPhoto(files) {
  return [...(files || [])].find((file) => TYPES.includes(file.type)) || null;
}

/** "±250 m" or "±12 km". */
export function radiusText(km) {
  if (!Number.isFinite(km)) return "";
  return km < 1 ? `±${Math.round(km * 1000)} m` : `±${km >= 100 ? Math.round(km) : Number(km.toFixed(1))} km`;
}

export function createLocate(world, { act }) {
  const input = h("input", { type: "file", accept: TYPES.join(","), hidden: true });
  const preview = h("img", { class: "locate-photo", alt: "", hidden: true });
  const status = h("p", { class: "locate-status", role: "status", "aria-live": "polite" }, "Drop a photo here, paste it, or pick one.");
  const warning = h("p", { class: "locate-warning", role: "alert", hidden: true });
  const result = h("div", { class: "locate-result", hidden: true });
  const cards = h("ul", { class: "locate-cards", "aria-label": "Evidence" });
  const history = h("ol", { class: "locate-history", "aria-label": "Photos located this session" });
  const drop = h("button", { type: "button", class: "locate-drop", onclick: () => input.click() }, preview,
    h("span", {}, "Drop, paste or pick a photo"), h("small", { class: "muted" }, "JPG, PNG or WEBP · stays on this PC"));
  const drawer = h("aside", { class: "locate-drawer", hidden: true, "aria-label": "Locate a photo" },
    h("header", {}, h("b", {}, "LOCATE"), h("span", { class: "muted small" }, "Geo · where was this taken?"),
      h("button", { type: "button", class: "box small", onclick: () => hide() }, "Close")),
    drop, input, status, warning, result, cards,
    h("p", { class: "muted small" }, "Geo reads the place, never the people: faces, bodies and number plates are not used. ",
      "GPS and camera details are removed first. The vision model on this PC looks; Claude only if you say yes."),
    h("h3", { class: "locate-sub" }, "History"), history);
  const root = document.getElementById("world");
  root.append(drawer);

  async function send(file) {
    if (!file) { status.textContent = "That isn't a JPG, PNG or WEBP photo."; return; }
    if (file.size > MAX_BYTES) { status.textContent = "That photo is over 20 MB."; return; }
    result.hidden = true; cards.replaceChildren(); warning.hidden = true;
    world.setPin(null);
    status.textContent = "Sending it to Geo…";
    const image = await new Promise((done, fail) => {
      const reader = new FileReader();
      reader.onload = () => done(reader.result); reader.onerror = () => fail(reader.error);
      reader.readAsDataURL(file);
    }).catch(() => null);
    if (image) { Object.assign(preview, { src: image, hidden: false }); drop.classList.add("has-photo"); }  // a data: URL: the HUD's CSP allows no blob: images
    const answer = image ? await act("locate_photo", { image }) : null;
    if (!answer || answer.ok === false) status.textContent = `Geo couldn't take it: ${answer?.error || "the photo didn't load"}.`;
  }

  function showResult(found, said) {
    const tier = found.tier || "unknown";
    result.hidden = false;
    result.replaceChildren(...[
      h("span", { class: `locate-tier ${tier}` }, TIER_TEXT[tier]),
      h("b", {}, found.place || found.guess || "No place found"),
      Number.isFinite(found.lat) && tier !== "unknown"
        ? h("span", { class: "muted small" }, `${found.lat.toFixed(4)}, ${found.lon.toFixed(4)} · ${radiusText(found.radius_km)}`) : null,
      found.widened ? h("span", { class: "muted small" }, "Only one kind of clue: widened from a closer pin.") : null,
      found.dropped ? h("span", { class: "muted small" }, `${found.dropped} clue${found.dropped === 1 ? "" : "s"} set aside (people, plates or unclear).`) : null,
      h("span", { class: "muted small" }, `Looked by ${found.brain || "Geo"}.`)].filter(Boolean));
    cards.replaceChildren(...(found.evidence || []).map((item) => h("li", { class: "locate-card" },
      h("span", { class: "locate-kind" }, item.label), h("b", {}, item.clue), h("span", { class: "muted small" }, item.suggests))));
    status.textContent = said || "";
    if (tier !== "unknown") world.setPin({ lat: found.lat, lon: found.lon, radius_km: found.radius_km });
    history.prepend(h("li", {}, h("span", { class: `locate-tier ${tier}` }, TIER_TEXT[tier]), " ",
      found.place || found.guess || "no place", tier !== "unknown" ? ` ${radiusText(found.radius_km)}` : ""));
    while (history.children.length > 12) history.lastChild.remove();
  }

  function event(message) {
    if (message.warning) { warning.textContent = message.warning; warning.hidden = false; }
    if (message.stage === "held") {
      status.textContent = message.source === "telegram" ? "A photo came on Telegram: ask Geo where it was taken." : "Geo has the photo.";
    } else if (message.stage === "looking") status.textContent = `Looking: ${message.by}…`;
    else if (message.stage === "note") status.textContent = message.text;
    else if (message.stage === "failed") status.textContent = "Geo can't see pictures yet: get the vision model in SETTINGS → Downloads.";
    else if (message.stage === "done") { if (!isOpen()) open(); showResult(message.result || {}, message.say); }
  }

  const isOpen = () => !drawer.hidden && world.isOpen();
  function open() { world.open(); drawer.hidden = false; root.classList.add("locating"); }
  function hide() { drawer.hidden = true; root.classList.remove("locating"); world.setPin(null); }

  input.addEventListener("change", () => { send(pickPhoto(input.files)); input.value = ""; });
  root.addEventListener("dragover", (dragged) => { if (!drawer.hidden) { dragged.preventDefault(); drop.classList.add("over"); } });
  root.addEventListener("dragleave", () => drop.classList.remove("over"));
  root.addEventListener("drop", (dropped) => {
    if (drawer.hidden) return;
    dropped.preventDefault();
    drop.classList.remove("over");
    send(pickPhoto(dropped.dataTransfer?.files));
  });
  window.addEventListener("paste", (pasted) => {
    if (!isOpen()) return;
    const file = pickPhoto([...(pasted.clipboardData?.items || [])].map((item) => item.getAsFile()).filter(Boolean));
    if (file) { pasted.preventDefault(); send(file); }
  });

  return { open, hide, isOpen, event };
}
