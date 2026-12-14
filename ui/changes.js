// The Changes tab in Memo's Library: every change to Nova and every failure, newest first. Nova reads NOSA's own
// records (nova_changes.py); this only draws them.
import { h, when } from "./lab.js";

export const FILTERS = { all: "Everything", change: "Changes", failure: "Failures", alert: "Alerts" };
const KIND_LABEL = { watching: "Added · watching", kept: "Kept", "rolled back": "Rolled back", stuck: "Stuck",
  proposal: "Proposal", rejected: "Rejected", alert: "Alert", "shannon due": "Shannon due", iwt: "IWT",
  "failed request": "Failed request" };

export function visibleItems(items, filter, query) {
  const words = String(query || "").toLowerCase();
  return (items || []).filter((item) => (filter === "all" || item.group === filter)
    && (!words || `${item.title} ${item.detail}`.toLowerCase().includes(words)));
}

function autoStatus(name, paused, watching, at) {
  const state = paused ? `auto mode paused: ${paused}` : "auto mode on";
  const watch = watching ? ` · ${watching} change${watching === 1 ? "" : "s"} on 24 h watch` : "";
  return `${name}${state}${watch}${at ? ` · updated ${when(at)}` : ""}`;
}

// Whose auto mode the tab is showing: this PC's, the other PC's (through the shared folder), or neither.
export function statusLines(data) {
  const lines = data.runs_auto ? [{ text: autoStatus("", data.paused, data.watching), paused: !!data.paused }] : [];
  for (const other of data.others || []) {
    if (other.runs_auto) lines.push({ text: autoStatus(`${other.pc}: `, other.paused, other.watching, other.at), paused: !!other.paused });
  }
  return lines.length ? lines : [{ text: "Auto mode doesn't run on this PC", paused: true }];
}

export function createChanges(box, { act, query }) {
  let data = null, filter = "all";

  async function load() {
    box.replaceChildren(h("p", { class: "chg-note" }, "Reading NOSA's records…"));
    data = await act("changes");
    render();
  }

  function render() {
    if (!data) return;
    if (data.ok === false) { box.replaceChildren(h("p", { class: "chg-note" }, data.error || "Nova didn't answer.")); return; }
    const counts = data.counts || {};
    const total = (data.items || []).length;
    const status = h("div", { class: "chg-statuses" }, statusLines(data).map((line) =>
      h("p", { class: `chg-status${line.paused ? " paused" : ""}` }, line.text)));
    const filters = h("nav", { class: "chg-filters", "aria-label": "Show" }, Object.entries(FILTERS).map(([key, label]) =>
      h("button", { type: "button", class: `lib-state${key === filter ? " on" : ""}`, "aria-pressed": String(key === filter),
        onclick: () => { filter = key; render(); } }, `${label} ${key === "all" ? total : counts[key] || 0}`)));
    const items = visibleItems(data.items, filter, query());
    const list = items.length ? h("ol", { class: "chg-list" }, items.map((item) =>
      h("li", { class: `chg-row ${item.group}` },
        h("time", { datetime: item.at }, when(item.at)),
        h("span", { class: "chg-kind" }, `${KIND_LABEL[item.kind] || item.kind}${item.pc ? ` · ${item.pc}` : ""}`),
        h("div", { class: "chg-text" }, h("b", {}, item.title), item.detail ? h("p", {}, item.detail) : null))))
      : h("p", { class: "chg-note" }, total
        ? "Nothing matches."
        : `Nothing yet. Auto mode and self-coding write here once they run, and requests Nova gets wrong show up as they happen. Reading ${data.vault}. If auto mode runs on your other PC, turn on Settings → Share with my other PC on both.`);
    box.replaceChildren(h("header", { class: "chg-head" }, status, filters), list);
  }

  return { load, render };
}
