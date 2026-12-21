// IWT's verdict labels and the Changes tab's filter, without a page.
import test from "node:test";
import assert from "node:assert/strict";
import { verdictLabel } from "../ui/iwt.js";
import { statusLines, upgradeLines, visibleItems } from "../ui/changes.js";

test("each verdict gets a label and a tone, unknown ones a neutral tone", () => {
  assert.deepEqual(verdictLabel("add it"), ["Add it", "go"]);
  assert.deepEqual(verdictLabel("refused"), ["Refused", "stop"]);
  assert.deepEqual(verdictLabel("later"), ["later", "warn"]);
});

test("the Changes filter keeps one group and matches words in the title or detail", () => {
  const items = [{ group: "failure", title: "open obs", detail: "" },
    { group: "change", title: "Volume step", detail: "music.py" },
    { group: "alert", title: "Rolled back", detail: "obs crashed" }];
  assert.equal(visibleItems(items, "all", "").length, 3);
  assert.deepEqual(visibleItems(items, "failure", "").map((item) => item.title), ["open obs"]);
  assert.deepEqual(visibleItems(items, "all", "OBS").map((item) => item.title), ["open obs", "Rolled back"]);
});

test("the status shows whichever PC runs auto mode", () => {
  assert.deepEqual(statusLines({ runs_auto: false, others: [] }), [{ text: "Auto mode doesn't run on this PC", paused: true }]);
  assert.deepEqual(statusLines({ runs_auto: true, paused: "stopped by you", watching: 0 }),
    [{ text: "auto mode paused: stopped by you", paused: true }]);
  const lines = statusLines({ runs_auto: false, others: [{ pc: "LAPTOP", runs_auto: true, paused: "", watching: 2, at: "" }] });
  assert.deepEqual(lines, [{ text: "LAPTOP: auto mode on · 2 changes on 24 h watch", paused: false }]);
});

test("an upgrade waiting for an answer shows the owner's words, what changed and the checks it passed", () => {
  const upgrade = { words: "make the timer say minutes", changed: "2 files changed", summary: "Timer speaks minutes.",
    checks: ["tests", "brain"] };
  assert.deepEqual(upgradeLines(upgrade),
    ["make the timer say minutes", "2 files changed · Timer speaks minutes.", "Every check passed: tests, brain"]);
  assert.deepEqual(upgradeLines({ words: "add a dark mode toggle", changed: "", summary: "", checks: [] }),
    ["add a dark mode toggle"]);
});
