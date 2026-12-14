// IWT (I Want This), in Faba: paste a repo, a link or an idea; Nova dry-runs what self update would do with it and
// says whether to add it. Nothing is installed here: "Enter self update" only queues it for auto mode (iwt.py).
import { h, screen, when } from "./lab.js";

const VERDICTS = {
  "add it": ["Add it", "go"],
  "add as an idea": ["Add as an idea", "go"],
  "your call": ["Your call", "warn"],
  skip: ["Skip it", "stop"],
  refused: ["Refused", "stop"],
};

export function verdictLabel(verdict) {
  return VERDICTS[verdict] || [verdict || "?", "warn"];
}

export function createIwt(root, { act, onOpenChange }) {
  const view = screen(root, { onOpenChange, onOpen: () => loadPast() });
  let built = false, input, checkButton, reportBox, pastBox;

  function build() {
    if (built) return;
    built = true;
    const head = h("header", { class: "lib-head" },
      h("div", { class: "lib-title" }, h("span", { class: "lib-mark", "aria-hidden": "true" }),
        h("b", {}, "IWT"), h("span", { class: "lib-crumb" }, "I want this")),
      h("button", { class: "box small", type: "button", title: "Esc", onclick: () => view.close() }, "Close"));
    input = h("textarea", { class: "field iwt-input", rows: "3", maxlength: "2000", spellcheck: "false",
      placeholder: "A GitHub repo, a link (an article, a post) or an idea in your own words",
      "aria-label": "What you want" });
    checkButton = h("button", { class: "box on", type: "submit" }, "Check it");
    const form = h("form", { class: "iwt-ask", onsubmit: (event) => { event.preventDefault(); check(); } },
      input, h("div", { class: "iwt-ask-row" },
        h("p", { class: "muted small" }, "Nova reads it the way self update would, runs the checks that can run before any code exists, and tells you whether it's worth it."),
        checkButton));
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); check(); }
    });
    reportBox = h("section", { class: "iwt-report", "aria-live": "polite" });
    pastBox = h("nav", { class: "iwt-past", "aria-label": "Past checks" });
    root.append(head, h("div", { class: "iwt-body" }, form, reportBox, pastBox));
  }

  async function check() {
    const text = input.value.trim();
    if (!text) { input.focus(); return; }
    checkButton.disabled = true;
    reportBox.replaceChildren(h("p", { class: "chg-note" }, "Reading it and running the checks… (a repo takes a few seconds, the local brain's summary a few more)"));
    const answer = await act("iwt", { action: "check", text });
    checkButton.disabled = false;
    if (!answer?.ok) { reportBox.replaceChildren(h("p", { class: "lab-problem" }, answer?.error || "Nova didn't answer.")); return; }
    show(answer.report);
    loadPast();
  }

  function list(title, items, tone) {
    return h("div", { class: `iwt-col ${tone}` }, h("h4", {}, title),
      items.length ? h("ul", {}, items.map((item) => h("li", {}, item))) : h("p", { class: "muted small" }, "None found."));
  }

  function show(report) {
    const [label, tone] = verdictLabel(report.verdict);
    const send = h("button", { class: "box on", type: "button", disabled: report.verdict === "refused" || report.queued,
      onclick: () => enter(report, send, note) }, report.queued ? "Sent to self update" : "Enter self update");
    const note = h("p", { class: "iwt-note", role: "status" },
      report.verdict === "refused" ? "Self update won't take this one." : "");
    reportBox.replaceChildren(
      h("div", { class: `iwt-verdict ${tone}` }, h("b", {}, label), h("span", {}, report.why)),
      h("h3", { class: "iwt-title" }, report.title),
      report.summary ? h("p", { class: "iwt-summary" }, report.summary) : null,
      h("div", { class: "iwt-cols" }, list("Pros", report.pros || [], "pro"), list("Cons", report.cons || [], "con")),
      h("h4", { class: "iwt-plan-title" }, "What self update would do"),
      h("ol", { class: "iwt-plan" }, (report.plan || []).map((step) => h("li", {}, step))),
      h("div", { class: "iwt-actions" }, send, h("button", { class: "box", type: "button",
        onclick: () => { input.value = ""; reportBox.replaceChildren(); input.focus(); } }, "Check another")),
      note);
  }

  async function enter(report, button, note) {
    button.disabled = true;
    const answer = await act("iwt", { action: "send", id: report.id });
    if (!answer?.ok) { button.disabled = false; note.textContent = answer?.error || "Nova didn't answer."; return; }
    button.textContent = "Sent to self update";
    note.textContent = answer.message;
    loadPast();
  }

  async function loadPast() {
    if (!built) return;
    const answer = await act("iwt", { action: "list" });
    const reports = answer?.ok ? answer.reports || [] : [];
    pastBox.replaceChildren(...(reports.length ? reports.map((report) => h("button", {
      type: "button", class: `lab-chip ${verdictLabel(report.verdict)[1]}`, title: report.input,
      onclick: () => show(report),
    }, h("b", {}, report.title), h("small", {}, `${when(report.at)} · ${verdictLabel(report.verdict)[0]}${report.queued ? " · sent" : ""}`)))
      : [h("span", { class: "muted small" }, "Your past checks show here, and in the Changes tab in Memo's Library.")]));
  }

  return {
    open() { build(); view.open(); input.focus(); },
    close: () => view.close(),
    isOpen: view.isOpen,
    handleKey(event) {
      if (event.key !== "Escape") return false;
      if (document.activeElement === input && input.value) { input.blur(); return true; }
      view.close();
      return true;
    },
  };
}
