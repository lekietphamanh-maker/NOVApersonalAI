// Max → Footprint: what the public internet shows about you (self-audit) and, when you ask, the public accounts that
// match a name, username or email (person search). The searching is footprint.py on this PC; this screen starts a
// search, shows the graph (each finding with its confidence), the timeline and the fix checklist, and keeps past cases.
// It never shows an address, a location, leaked data, or who owns a phone number: the backend never returns them.
import { h, screen, escapeHtml } from "./lab.js";

const KIND_COLOUR = { subject: "#fff", handle: "#ff8a8a", email: "#ffb547", phone: "#7fd4ff", domain: "#a3f7bf",
  ip: "#a3f7bf", account: "#ff3b5c", breach: "#ffb547" };
const MAX_OUTER = 64;

/** "high" (70+), "medium" (40-69) or "low": how a confidence reads. */
export const confidenceBand = (value) => (value >= 70 ? "high" : value >= 40 ? "medium" : "low");

/** Where each node of {nodes, links} sits: the subject in the middle, what it is linked to on a ring, and their
 * findings on an outer ring beside them. Returns {id: {x, y}} in a size × size box. */
export function layoutGraph(graph, size = 520) {
  const centre = size / 2, places = {};
  const nodes = graph?.nodes || [], links = graph?.links || [];
  const childrenOf = (id) => links.filter((link) => link.from === id).map((link) => link.to);
  const subject = nodes.find((node) => node.kind === "subject");
  if (!subject) return places;
  places[subject.id] = { x: centre, y: centre };
  // Each identifier gets a slice of the circle sized to its findings, sits in the middle of it, and its findings
  // spread across the same slice outside it, so no link crosses the graph.
  const inner = childrenOf(subject.id);
  const kids = inner.map((id) => childrenOf(id).filter((child) => child !== subject.id));
  let budget = MAX_OUTER;
  const shown = kids.map((list) => { const keep = list.slice(0, Math.max(0, budget)); budget -= keep.length; return keep; });
  const weights = shown.map((list) => Math.max(1, list.length)), total = weights.reduce((sum, weight) => sum + weight, 0) || 1;
  let start = -Math.PI / 2;
  inner.forEach((id, index) => {
    const slice = (weights[index] / total) * Math.PI * 2, middle = start + slice / 2;
    places[id] = { x: centre + Math.cos(middle) * size * 0.2, y: centre + Math.sin(middle) * size * 0.2 };
    shown[index].forEach((child, n) => {
      if (places[child]) return;
      const angle = start + ((n + 0.5) / shown[index].length) * slice;
      places[child] = { x: centre + Math.cos(angle) * size * 0.42, y: centre + Math.sin(angle) * size * 0.42 };
    });
    start += slice;
  });
  return places;
}

/** The graph as an SVG string (labels escaped): node size and brightness follow the confidence. */
export function graphSvg(graph, size = 520) {
  const places = layoutGraph(graph, size);
  const at = (id) => places[id];
  const lines = (graph?.links || []).filter((link) => at(link.from) && at(link.to)).map((link) =>
    `<line x1="${at(link.from).x.toFixed(1)}" y1="${at(link.from).y.toFixed(1)}" x2="${at(link.to).x.toFixed(1)}" `
    + `y2="${at(link.to).y.toFixed(1)}" stroke="rgba(255,255,255,0.16)"/>`).join("");
  const dots = (graph?.nodes || []).filter((node) => at(node.id)).map((node) => {
    const { x, y } = at(node.id), confidence = Number(node.confidence) || 0;
    const radius = node.kind === "subject" ? 14 : 4 + confidence / 20, colour = KIND_COLOUR[node.kind] || "#fff";
    return `<g><title>${escapeHtml(node.label)} · ${node.kind}${node.kind === "account" ? ` · ${confidence}` : ""}</title>`
      + `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${radius.toFixed(1)}" fill="${colour}" `
      + `fill-opacity="${(0.3 + confidence / 150).toFixed(2)}"/>`
      + `<text x="${x.toFixed(1)}" y="${(y + radius + 11).toFixed(1)}" text-anchor="middle" fill="#cfd3da" font-size="9.5" `
      + `font-family="monospace">${escapeHtml(String(node.label).slice(0, 22))}</text></g>`;
  }).join("");
  return `<svg viewBox="0 0 ${size} ${size}" width="100%" role="img" aria-label="Footprint graph">${lines}${dots}</svg>`;
}

export function createFootprint(root, { act, confirm, onOpenChange }) {
  const view = screen(root, { onOpenChange, onOpen: () => refresh() });
  let built = false, status, cases, result, personInput, purposeSelect, selfSummary;

  function build() {
    if (built) return;
    built = true;
    root.classList.add("world", "lab", "lab-footprint");
    personInput = h("input", { class: "field", maxlength: 120, placeholder: "A name, username or email", autocomplete: "off" });
    purposeSelect = h("select", { class: "field", "aria-label": "Why you are searching" },
      h("option", { value: "" }, "Why are you searching? (kept with the case)"));
    selfSummary = h("p", { class: "muted small" });
    status = h("p", { class: "footprint-status", role: "status", "aria-live": "polite" });
    result = h("div", { class: "footprint-result" });
    cases = h("ol", { class: "footprint-cases", "aria-label": "Past cases" });
    root.append(
      h("header", { class: "lib-head" },
        h("div", { class: "lib-title" }, h("span", { class: "lib-mark", "aria-hidden": "true" }),
          h("b", {}, "FOOTPRINT"), h("span", { class: "lib-crumb" }, "Max · public sources")),
        h("button", { class: "box small", type: "button", title: "Esc", onclick: () => view.close() }, "Close")),
      h("div", { class: "footprint-body" },
        h("aside", { class: "footprint-side" },
          h("section", { class: "footprint-box" }, h("h3", {}, "You"),
            h("p", { class: "muted small" }, "Your usernames, emails, phone and domains, set in Settings → Footprint."),
            selfSummary,
            h("button", { type: "button", class: "box on", onclick: () => start("footprint_self", {}) }, "Audit my footprint")),
          h("section", { class: "footprint-box" }, h("h3", {}, "Person"), personInput, purposeSelect,
            h("button", { type: "button", class: "box", onclick: () => startPerson() }, "Search public accounts"),
            h("p", { class: "muted small" }, "Public accounts only, each with a confidence. Never an address or a "
              + "location, never who owns a phone number, never leaked data. It stops if the profiles point to a child.")),
          h("section", { class: "footprint-box" }, h("h3", {}, "Cases"), cases,
            h("p", { class: "muted small" }, "Site list: Sherlock (MIT). Idea after OsintHunter (MIT)."))),
        h("main", { class: "footprint-main" }, status, result)));
  }

  async function refresh() {
    const answer = await act("footprint_state", {});
    if (!answer?.ok) return;
    if (purposeSelect.options.length === 1) {
      purposeSelect.append(...answer.purposes.map((purpose) => h("option", { value: purpose }, purpose)));
    }
    const ids = answer.ids || {};
    const count = ["usernames", "emails", "phones", "domains"].map((key) => (ids[key] || []).length);
    selfSummary.textContent = count.some(Boolean)
      ? `${count[0]} usernames · ${count[1]} emails · ${count[2]} phones · ${count[3]} domains/IPs${ids.authorized ? "" : count[3] ? " (not ticked as yours)" : ""}`
      : "Nothing set yet.";
    if (!answer.max) status.textContent = "Footprint is part of Max mode: turn Max mode on first.";
    renderCases(answer.cases || []);
  }

  function renderCases(list) {
    cases.replaceChildren(...(list.length ? list.map((item) => h("li", {},
      h("button", { type: "button", class: "footprint-case", onclick: () => openCase(item.id) },
        h("b", {}, item.kind === "self" ? "Self-audit" : item.subject),
        h("small", {}, `${item.when}${item.purpose ? ` · ${item.purpose}` : ""}${item.stopped ? " · stopped" : ` · ${item.accounts} accounts`}`)),
      h("button", { type: "button", class: "box small", "aria-label": "Delete case",
        onclick: async () => renderCases((await act("footprint_delete", { id: item.id }))?.cases || []) }, "✕")))
      : [h("li", { class: "muted small" }, "Past searches show here. Each is also in your Library.")]));
  }

  async function start(action, args) {
    let answer = await act(action, args);
    if (answer?.confirm && await confirm(answer.confirm, answer.text, "I agree")) answer = await act(action, { ...args, confirmed: true });
    if (answer?.ok) { status.textContent = "Starting…"; result.replaceChildren(); }
    else if (answer?.error) status.textContent = answer.error;
  }

  function startPerson() {
    if (!purposeSelect.value) { status.textContent = "Pick why you are searching first; it is kept with the case."; return; }
    start("footprint_person", { text: personInput.value, purpose: purposeSelect.value });
  }

  async function openCase(id) {
    const answer = await act("footprint_case", { id });
    if (answer?.ok) show(answer.case);
  }

  function show(data) {
    status.textContent = data.stopped || `${data.kind === "self" ? "Self-audit" : `Person: ${data.subject}`} · ${data.when}`
      + (data.purpose ? ` · ${data.purpose}` : "");
    if (data.stopped) { result.replaceChildren(); return; }
    const graphBox = h("figure", { class: "footprint-graph" });
    graphBox.innerHTML = graphSvg(data.graph);  // built from escaped labels only
    const section = (title, items, render) => items?.length
      ? h("section", { class: "footprint-section" }, h("h3", {}, title), h("ul", {}, items.map(render))) : null;
    result.replaceChildren(...[
      ...(data.notes || []).map((note) => h("p", { class: "footprint-note" }, note)),
      section("Fix first", data.checklist, (item) => h("li", { class: `footprint-fix ${item.level}` },
        h("b", {}, item.fix), h("span", { class: "muted small" }, item.why))),
      graphBox,
      section("Accounts", data.accounts, (item) => h("li", { class: "footprint-account" },
        h("span", { class: `footprint-score ${confidenceBand(item.confidence)}`, title: item.why }, String(item.confidence)),
        h("b", {}, item.site), h("span", { class: "muted small" }, item.url))),
      section("Breaches (names and dates only)", Object.entries(data.breaches || {}).flatMap(([email, list]) =>
        list.map((item) => ({ email, ...item }))), (item) => h("li", {}, h("b", {}, item.name),
        h("span", { class: "muted small" }, ` ${item.date || "date unknown"} · ${item.email}`))),
      section("Phone", Object.entries(data.phones || {}), ([number, info]) => h("li", {}, h("b", {}, number),
        h("span", { class: "muted small" }, ` ${info.country || "?"} · ${info.carrier || "carrier unknown"} · ${info.line}`))),
      section("Domains", data.domains, (item) => h("li", {}, h("b", {}, item.domain), h("span", { class: "muted small" },
        ` registered ${item.registered || "?"} · expires ${item.expires || "?"} · ${item.subdomains.length} subdomains · `
        + `SPF ${item.spf ? "yes" : "no"} · DMARC ${item.dmarc ? "yes" : "no"} · `
        + item.hosts.map((host) => `${host.ip}: ports ${host.ports.join(", ") || "none"}`).join("; ")))),
      section("Timeline", data.timeline, (item) => h("li", {}, h("b", {}, item.date), ` ${item.text}`)),
    ].filter(Boolean));
  }

  function event(message) {
    if (message.stage === "progress") status.textContent = message.text;
    else if (message.stage === "failed") status.textContent = message.text;
    else if (message.stage === "done") { show(message.case); refresh(); }
  }

  return {
    open() { build(); view.open(); },
    close: () => view.close(),
    isOpen: view.isOpen,
    event,
    handleKey(keyEvent) {
      if (keyEvent.key !== "Escape") return false;
      if (/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "")) document.activeElement.blur();
      else view.close();
      return true;
    },
  };
}
