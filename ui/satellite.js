// Nova's satellite map: real satellite photos from the whole Earth down to houses (MapLibre GL, globe view), with
// God's Eye layers beside it. Tiles come from Nova's own server (satellite_tiles.py), which keeps Wilmington, NC on
// this PC so it works offline there. The gold globe and the route map stay as two more modes of the same screen.
import { h } from "./lab.js";
import { EVENT_LAYERS, createGodsEye } from "./gods-eye.js";

const LOOKS = { normal: "Normal", flir: "FLIR", nvg: "Night vision", crt: "CRT" };
const LAYERS = { flights: "Flights", satellites: "Satellites", quakes: "Earthquakes", storms: "Storms", fires: "Fires",
  news: "News & conflict", radar: "Weather radar (US)", daily: "NASA daily picture", labels: "Place & road names" };
const DEEP_LAYERS = ["flights", "satellites", "quakes", "storms", "fires", "news", "radar"];  // Deep view turns these on together
const GROUPS = { stations: "Space stations", visual: "Brightest", resource: "Earth imaging", weather: "Weather", "gps-ops": "GPS",
  starlink: "Starlink" };
const DAILY_DAYS = 30;

let library = null;  // MapLibre, loaded the first time the map opens (it's 1 MB)
async function maplibre() {
  if (!library) {
    document.head.append(h("link", { rel: "stylesheet", href: "vendor/maplibre-gl.css" }));
    library = await import("./vendor/maplibre-gl.mjs");
    library.setWorkerUrl(new URL("vendor/maplibre-gl-worker.mjs", location.href).href);
  }
  return library;
}

function tiles(token, source, extra = "") {
  return [`${location.origin}/tiles/${source}/{z}/{x}/{y}?t=${encodeURIComponent(token)}${extra}`];
}

function style(token, day) {
  const raster = (source, maxzoom, extra = "") => ({ type: "raster", tiles: tiles(token, source, extra), tileSize: 256, maxzoom });
  return {
    version: 8, projection: { type: "globe" },
    sky: { "atmosphere-blend": ["interpolate", ["linear"], ["zoom"], 0, 1, 6, 0.4, 9, 0] },
    sources: { imagery: raster("imagery", 19), labels: raster("labels", 19), roads: raster("roads", 19),
      radar: raster("radar", 12), daily: raster("daily", 9, `&day=${day}`) },
    layers: [
      { id: "space", type: "background", paint: { "background-color": "#02040a" } },
      { id: "imagery", type: "raster", source: "imagery" },
      { id: "daily", type: "raster", source: "daily", layout: { visibility: "none" }, paint: { "raster-opacity": 0.92 } },
      { id: "roads", type: "raster", source: "roads", layout: { visibility: "none" } },
      { id: "labels", type: "raster", source: "labels", layout: { visibility: "none" } },
      { id: "radar", type: "raster", source: "radar", layout: { visibility: "none" }, paint: { "raster-opacity": 0.7 } },
    ],
  };
}

function isoDay(daysAgo) {
  const day = new Date(Date.now() - daysAgo * 86400000);
  return day.toISOString().slice(0, 10);
}

export function createSatellite(root, { act, token, onOpenChange, onMode }) {
  const $ = (selector) => root.querySelector(selector);
  const stage = $("#sat-map"), card = $("#sat-card"), side = $("#sat-side");
  let map = null, eye = null, opened = false, look = "normal", day = isoDay(1), packs = [], credits = {}, pending = null;
  const counts = {};

  async function build() {
    const lib = await maplibre();
    const state = await act("satellite_state");
    packs = state.packs || []; credits = state.credits || {};
    map = new lib.Map({ container: stage, style: style(token, day), center: state.home || [-77.89, 34.21], zoom: 2.2,
      attributionControl: false, maxPitch: 75 });
    map.addControl(new lib.NavigationControl({ visualizePitch: true }), "bottom-right");
    map.addControl(new lib.ScaleControl({ unit: "imperial" }), "bottom-left");
    await new Promise((resolve) => map.once("load", resolve));
    map.addSource("route", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({ id: "route-glow", type: "line", source: "route", paint: { "line-color": "#ffb040", "line-width": 9, "line-opacity": 0.25,
      "line-blur": 4 } });
    map.addLayer({ id: "route", type: "line", source: "route", paint: { "line-color": "#ffd27a", "line-width": 3.2 } });
    eye = createGodsEye(map, { act, onPick: showCard, onCount: (layer, count) => { counts[layer] = count; renderSide(); } });
    renderSide();
    if (pending) { const command = pending; pending = null; command(); }
  }

  // ---------- the side panel: layers, satellite groups, the NASA day, the offline area ----------
  function renderSide() {
    const layerRows = Object.entries(LAYERS).map(([name, label]) => h("label", { class: "sat-layer" },
      h("input", { type: "checkbox", checked: isOn(name), onchange: (event) => setLayer(name, event.target.checked) }),
      h("i", { style: `background:${EVENT_LAYERS[name] || "var(--holo)"}` }), label,
      counts[name] !== undefined && isOn(name) ? h("span", { class: "sat-count" }, String(counts[name])) : null));
    const groupRows = isOn("satellites") ? [h("div", { class: "sat-groups" }, ...Object.entries(GROUPS).map(([group, label]) =>
      h("label", {}, h("input", { type: "checkbox", checked: eye?.groups().includes(group),
        onchange: (event) => eye.setGroup(group, event.target.checked) }), label)))] : [];
    const dayRow = isOn("daily") ? [h("label", { class: "sat-day" }, `NASA picture of ${day}`,
      h("input", { type: "range", min: 1, max: DAILY_DAYS, value: Math.round((Date.now() - Date.parse(day)) / 86400000),
        oninput: (event) => setDay(isoDay(Number(event.target.value))) }))] : [];
    const packRows = packs.map((pack) => h("div", { class: "sat-pack" },
      h("b", {}, pack.name), h("span", { class: "muted small" }, pack.have >= pack.tiles ? "Kept on this PC: works offline"
        : pack.running ? `Downloading… ${Math.floor(pack.have / pack.tiles * 100)}%`
        : pack.have ? `${Math.floor(pack.have / pack.tiles * 100)}% kept${pack.error ? ` · ${pack.error}` : ""}`
        : `Keep it on this PC (about ${(pack.megabytes / 1024).toFixed(1)} GB of USGS aerial photos + its roads)`),
      pack.have >= pack.tiles ? h("button", { class: "box small", type: "button", onclick: () => flyTo(...pack.center, 12) }, "Go there")
        : h("button", { class: "box small on", type: "button", onclick: () => act("satellite_pack", { id: pack.id, stop: pack.running }) },
          pack.running ? "Pause" : pack.have ? "Carry on" : "Download")));
    // Deep view: Nova's own God's Eye, every native layer at once, no Docker. Only in Advance (Max) mode.
    const deepOn = DEEP_LAYERS.every((name) => isOn(name));
    const deepRow = document.body.classList.contains("advance")
      ? [h("button", { class: `box small sat-deep${deepOn ? " on" : ""}`, type: "button",
          title: "Nova's own God's Eye — flights, satellites, quakes, storms, fires, news and radar together, on this PC",
          onclick: () => { DEEP_LAYERS.forEach((name) => setLayer(name, !deepOn)); } },
          deepOn ? "◉ Deep view on" : "◉ Deep view (native)")]
      : [];
    side.replaceChildren(h("h4", {}, "GOD'S EYE"), ...deepRow, ...layerRows, ...groupRows, ...dayRow, h("h4", {}, "OFFLINE AREAS"), ...packRows,
      h("p", { class: "muted small sat-credits" }, visibleCredits()));
  }
  function isOn(name) {
    if (["radar", "daily", "labels"].includes(name)) return map?.getLayoutProperty(name, "visibility") === "visible";
    return Boolean(eye?.isOn(name));
  }
  function setLayer(name, show) {
    if (!map) { pending = () => setLayer(name, show); return; }
    if (["radar", "daily", "labels"].includes(name)) {
      for (const layer of name === "labels" ? ["labels", "roads"] : [name]) map.setLayoutProperty(layer, "visibility", show ? "visible" : "none");
    } else eye.setLayer(name, show);
    renderSide();
  }
  function setDay(value) {
    day = value;
    map.getSource("daily").setTiles(tiles(token, "daily", `&day=${day}`));
    renderSide();
  }
  function visibleCredits() {
    const used = ["imagery", isOn("labels") && "labels", isOn("radar") && "radar", isOn("daily") && "daily",
      packs.some((pack) => pack.have) && "usgs"].filter(Boolean);
    return [...new Set(used.map((name) => credits[name]))].join(" · ") + (isOn("flights") ? " · Flights: adsb.lol" : "")
      + (isOn("satellites") ? " · Orbits: CelesTrak" : "");
  }

  // ---------- the card for what was clicked ----------
  function showCard(item) {
    card.hidden = !item;
    if (!item) return;
    eye.showOrbit(item.kind === "satellite" ? item.name : "");
    const rows = item.kind === "flight" ? [h("b", {}, item.call || item.reg || item.id),
      h("span", {}, [item.type, item.reg, item.military === true || item.military === "true" ? "military" : ""].filter(Boolean).join(" · ")),
      h("span", { class: "muted small" }, `${Math.round(item.alt).toLocaleString()} ft · ${Math.round(item.speed)} kt · heading ${Math.round(item.track)}°`)]
      : item.kind === "satellite" ? [h("b", {}, item.name), h("span", { class: "muted small" }, `${GROUPS[item.group] || item.group} · ${item.km} km up`),
        h("span", { class: "muted small" }, "Dashed line: where it goes next")]
      : [h("b", {}, item.title), h("span", { class: "muted small" }, [item.place, item.source].filter(Boolean).join(" · ")),
        item.url ? h("button", { class: "box small", type: "button", onclick: () => act("open_url", { url: item.url }) }, "Open the source") : null];
    card.replaceChildren(h("button", { class: "wp-x", type: "button", onclick: () => showCard(null) }, "✕"), ...rows);
  }

  // ---------- looks, flying, routes ----------
  function setLook(name) {
    look = LOOKS[name] ? name : "normal";
    stage.dataset.look = look;
    root.querySelectorAll("[data-sat-look]").forEach((button) => button.classList.toggle("on", button.dataset.satLook === look));
  }
  function flyTo(lon, lat, zoom = 13) {
    if (!map) { pending = () => flyTo(lon, lat, zoom); return; }
    map.flyTo({ center: [lon, lat], zoom, pitch: zoom > 12 ? 45 : 0, speed: 1.2, curve: 1.6, essential: true });
  }
  function showRoute(route) {
    if (!map || !route?.line) return;
    const lines = route.line.map((leg) => leg.reduce((points, value, index) => (index % 2 ? points : [...points, [value, leg[index + 1]]]), []));
    map.getSource("route").setData({ type: "Feature", properties: {}, geometry: { type: "MultiLineString", coordinates: lines } });
    const all = lines.flat();
    if (all.length) map.fitBounds([[Math.min(...all.map((p) => p[0])), Math.min(...all.map((p) => p[1]))],
      [Math.max(...all.map((p) => p[0])), Math.max(...all.map((p) => p[1]))]], { padding: 80, duration: 1600 });
  }

  async function open() {
    if (opened) return;
    opened = true;
    root.hidden = false;
    onOpenChange?.(true);
    if (!map) await build(); else map.resize();
  }
  function close() {
    if (!opened) return;
    opened = false;
    root.hidden = true;
    onOpenChange?.(false);
  }

  /** Nova's satellite_map tool: fly somewhere, switch layers, looks or modes. */
  async function command(event) {
    if (event.mode && event.mode !== "satellite") { onMode(event.mode); return; }
    await open();
    if (Number.isFinite(event.lat)) flyTo(event.lon, event.lat, 12);
    for (const layer of event.layers || []) setLayer(layer, true);
    if (event.look) setLook(event.look);
  }

  $("#sat-search").addEventListener("submit", async (event) => {
    event.preventDefault();
    const box = $("#sat-place"), place = box.value.trim();
    if (!place) return;
    const found = await act("satellite_find", { place });
    if (found.ok) flyTo(found.lon, found.lat, 14); else $("#sat-status").textContent = found.error;
  });
  root.querySelectorAll("[data-sat-look]").forEach((button) => button.addEventListener("click", () => setLook(button.dataset.satLook)));
  root.querySelectorAll("[data-sat-mode]").forEach((button) => button.addEventListener("click", () => onMode(button.dataset.satMode)));
  $("#sat-close").addEventListener("click", close);
  setLook("normal");

  return {
    open, close, isOpen: () => opened, command, showRoute, flyTo,
    setFlights(event) { eye?.setFlights(event.flights || []); if (event.error) $("#sat-status").textContent = event.error; },
    setSatellites(event) { eye?.setSatellites(event.group, event.satellites || []); if (event.error) $("#sat-status").textContent = event.error; },
    setEvents(list) { eye?.setEvents(list); },
    setPacks(list) { packs = list; renderSide(); },
  };
}
