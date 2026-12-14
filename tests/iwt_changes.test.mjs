// IWT's verdict labels and the Changes tab's filter, without a page.
import test from "node:test";
import assert from "node:assert/strict";
import { verdictLabel } from "../ui/iwt.js";
import { visibleItems } from "../ui/changes.js";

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
