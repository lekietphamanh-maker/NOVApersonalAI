// Max Footprint's graph: the subject in the middle, identifiers on a ring, findings outside them; confidence bands;
// and every label is escaped before it reaches the SVG.
import { test } from "node:test";
import assert from "node:assert/strict";
import { confidenceBand, graphSvg, layoutGraph } from "../ui/footprint.js";

const graph = { nodes: [{ id: "you", label: "You", kind: "subject", confidence: 100 },
  { id: "handle:ada", label: "@ada", kind: "handle", confidence: 100 },
  { id: "account:a", label: "<img src=x onerror=alert(1)>", kind: "account", confidence: 82 },
  { id: "account:b", label: "Forum", kind: "account", confidence: 30 }],
  links: [{ from: "you", to: "handle:ada" }, { from: "handle:ada", to: "account:a" }, { from: "handle:ada", to: "account:b" }] };

test("the subject sits in the middle, identifiers on the inner ring, findings on the outer ring", () => {
  const places = layoutGraph(graph, 500);
  assert.deepEqual(places.you, { x: 250, y: 250 });
  const from = (id) => Math.hypot(places[id].x - 250, places[id].y - 250);
  assert.ok(Math.abs(from("handle:ada") - 100) < 1e-6);
  assert.ok(Math.abs(from("account:a") - 210) < 1e-6 && Math.abs(from("account:b") - 210) < 1e-6);
  assert.deepEqual(layoutGraph({ nodes: [], links: [] }), {});
});

test("labels are escaped and confidence reads as a band", () => {
  const svg = graphSvg(graph);
  assert.ok(!svg.includes("<img"));
  assert.ok(svg.includes("&lt;img"));
  assert.deepEqual([90, 70, 69, 40, 39].map(confidenceBand), ["high", "high", "medium", "medium", "low"]);
});
