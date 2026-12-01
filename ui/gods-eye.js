// Nova's God's Eye: live things drawn on the satellite map. Flights from adsb.lol move between their reports along
// their heading (dead reckoning), satellites are placed every second from their orbital elements with satellite.js
// (SGP4), and the World feeds (quakes, storms, fires, news) are pins. Ideas from God's Eye View (MIT); Nova's server
// fetches everything, this file only draws it.
import { degreesLat, degreesLong, eciToGeodetic, gstime, propagate, twoline2satrec } from "./vendor/satellite.min.js";

export const EVENT_LAYERS = { quakes: "#ffb040", storms: "#3be4ff", fires: "#ff8a1f", news: "#f2e6c8", conflict: "#ff3b4e",
  disasters: "#ff6b3d", volcanoes: "#ff5fd2" };
const FLIGHT_SECONDS = 15;
const KNOTS_TO_DEGREES = 1 / 60 / 3600;  // nautical miles per hour → degrees of latitude per second
const ORBIT_MINUTES = 95;

const empty = () => ({ type: "FeatureCollection", features: [] });
const point = (lon, lat, properties) => ({ type: "Feature", geometry: { type: "Point", coordinates: [lon, lat] }, properties });

function planeIcon(color) {
  const size = 48, canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const pen = canvas.getContext("2d");
  pen.translate(size / 2, size / 2);
  pen.fillStyle = color; pen.strokeStyle = "rgba(0,0,0,0.6)"; pen.lineWidth = 2;
  pen.beginPath();  // nose up: MapLibre turns it to the heading
  [[0, -20], [4, -8], [18, 2], [18, 6], [4, 2], [3, 14], [8, 18], [8, 20], [0, 18], [-8, 20], [-8, 18], [-3, 14], [-4, 2], [-18, 6],
    [-18, 2], [-4, -8]].forEach(([x, y], index) => (index ? pen.lineTo(x, y) : pen.moveTo(x, y)));
  pen.closePath(); pen.stroke(); pen.fill();
  return pen.getImageData(0, 0, size, size);
}

export function createGodsEye(map, { act, onPick, onCount }) {
  let flights = [], flightsAt = 0, flightTimer = 0, satellites = {}, events = [];
  const on = new Set(), groups = new Set(["stations"]);

  map.addImage("plane", planeIcon("#e8f4ff"));
  map.addImage("plane-military", planeIcon("#ffb040"));
  map.addImage("plane-emergency", planeIcon("#ff3b4e"));
  for (const name of ["events", "flights", "satellites", "orbit"]) map.addSource(`god-${name}`, { type: "geojson", data: empty() });
  map.addLayer({ id: "god-orbit", type: "line", source: "god-orbit", paint: { "line-color": "#7fd3ff", "line-width": 1.4, "line-opacity": 0.75,
    "line-dasharray": [2, 2] } });
  map.addLayer({ id: "god-events", type: "circle", source: "god-events", paint: {
    "circle-radius": ["interpolate", ["linear"], ["zoom"], 1, 3.5, 8, 7], "circle-color": ["get", "color"],
    "circle-stroke-color": "rgba(0,0,0,0.7)", "circle-stroke-width": 1, "circle-opacity": 0.9 } });
  map.addLayer({ id: "god-satellites", type: "circle", source: "god-satellites", paint: {
    "circle-radius": ["case", ["get", "station"], 5, 2.6], "circle-color": ["case", ["get", "station"], "#ffffff", "#7fd3ff"],
    "circle-stroke-color": "#04121f", "circle-stroke-width": 0.8 } });
  map.addLayer({ id: "god-flights", type: "symbol", source: "god-flights", layout: {
    "icon-image": ["case", ["get", "emergency"], "plane-emergency", ["get", "military"], "plane-military", "plane"],
    "icon-size": ["interpolate", ["linear"], ["zoom"], 3, 0.28, 10, 0.55], "icon-rotate": ["get", "track"],
    "icon-rotation-alignment": "map", "icon-allow-overlap": true } });
  for (const layer of ["god-events", "god-satellites", "god-flights"]) {
    map.on("click", layer, (event) => onPick(event.features[0].properties, event.lngLat));
    map.on("mouseenter", layer, () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", layer, () => { map.getCanvas().style.cursor = ""; });
  }

  // ---------- flights: fetched around the middle of the view every 15 s, moved forward every second ----------
  function askFlights() {
    const center = map.getCenter(), bounds = map.getBounds();
    const radius = Math.min(250, Math.max(20, center.distanceTo(bounds.getNorthEast()) / 1852));
    act("god_flights", { lat: center.lat, lon: center.lng, radius });
  }
  function setFlights(found) { flights = found; flightsAt = performance.now(); drawFlights(); onCount("flights", flights.length); }
  function drawFlights() {
    const seconds = (performance.now() - flightsAt) / 1000;
    map.getSource("god-flights").setData({ type: "FeatureCollection", features: on.has("flights") ? flights.map((craft) => {
      const travelled = craft.speed * KNOTS_TO_DEGREES * Math.min(seconds, 60), heading = craft.track * Math.PI / 180;
      const lat = craft.lat + travelled * Math.cos(heading);
      const lon = craft.lon + travelled * Math.sin(heading) / Math.max(0.2, Math.cos(craft.lat * Math.PI / 180));
      return point(lon, lat, { kind: "flight", ...craft });
    }) : [] });
  }

  // ---------- satellites: where each one is now, from its TLE ----------
  function setSatellites(group, list) {
    satellites[group] = list.map((entry) => {
      try { return { name: entry.name, record: twoline2satrec(entry.line1, entry.line2), station: group === "stations" }; }
      catch { return null; }
    }).filter(Boolean);
    drawSatellites();
  }
  function whereIs(record, when) {
    const state = propagate(record, when);
    if (!state || !state.position || typeof state.position === "boolean") return null;
    const spot = eciToGeodetic(state.position, gstime(when));
    return { lon: degreesLong(spot.longitude), lat: degreesLat(spot.latitude), km: spot.height };
  }
  function drawSatellites() {
    const now = new Date(), features = [];
    if (on.has("satellites")) {
      for (const group of groups) {
        for (const satellite of satellites[group] || []) {
          const spot = whereIs(satellite.record, now);
          if (spot) features.push(point(spot.lon, spot.lat, { kind: "satellite", name: satellite.name, km: Math.round(spot.km),
            group, station: satellite.station }));
        }
      }
    }
    map.getSource("god-satellites").setData({ type: "FeatureCollection", features });
    onCount("satellites", features.length);
  }
  function showOrbit(name) {  // the next orbit and a half of one satellite, as a dashed line
    const satellite = Object.values(satellites).flat().find((entry) => entry.name === name);
    if (!satellite) { map.getSource("god-orbit").setData(empty()); return; }
    const segments = [[]], start = Date.now();
    for (let minute = 0; minute <= ORBIT_MINUTES * 1.5; minute += 1) {
      const spot = whereIs(satellite.record, new Date(start + minute * 60000));
      if (!spot) continue;
      const line = segments[segments.length - 1], last = line[line.length - 1];
      if (last && Math.abs(last[0] - spot.lon) > 180) segments.push([]);  // crossing the date line
      segments[segments.length - 1].push([spot.lon, spot.lat]);
    }
    map.getSource("god-orbit").setData({ type: "Feature", properties: {}, geometry: { type: "MultiLineString", coordinates: segments } });
  }

  // ---------- the World feeds as pins ----------
  function setEvents(list) { events = list || []; drawEvents(); }
  function drawEvents() {
    const shown = events.filter((event) => on.has(event.layer === "conflict" || event.layer === "disasters" ? "news"
      : event.layer === "volcanoes" ? "fires" : event.layer));
    map.getSource("god-events").setData({ type: "FeatureCollection", features: shown.map((event) =>
      point(event.lon, event.lat, { kind: "event", color: EVENT_LAYERS[event.layer] || "#fff", ...event })) });
    for (const layer of ["quakes", "storms", "fires", "news"]) onCount(layer, events.filter((event) => event.layer === layer).length);
  }

  function tick() { if (on.has("flights")) drawFlights(); if (on.has("satellites")) drawSatellites(); }
  const ticker = setInterval(tick, 1000);

  function setLayer(name, show) {
    if (show) on.add(name); else on.delete(name);
    if (name === "flights") {
      clearInterval(flightTimer);
      if (show) { askFlights(); flightTimer = setInterval(askFlights, FLIGHT_SECONDS * 1000); } else drawFlights();
    }
    if (name === "satellites") {
      if (show) { for (const group of groups) if (!satellites[group]) act("god_satellites", { group }); }
      drawSatellites();
    }
    if (["quakes", "storms", "fires", "news"].includes(name)) {
      if (show && !events.length) act("world", { days: 1 }).then((result) => result?.events && setEvents(result.events));
      drawEvents();
    }
  }
  function setGroup(group, show) {
    if (show) { groups.add(group); if (!satellites[group]) act("god_satellites", { group }); } else groups.delete(group);
    drawSatellites();
  }

  return {
    setLayer, setGroup, setFlights, setSatellites, setEvents, showOrbit, isOn: (name) => on.has(name),
    groups: () => [...groups],
    stop() { clearInterval(ticker); clearInterval(flightTimer); },
  };
}
