// The brainstorm map's tree: outline text ↔ nodes, moves and limits. Pure functions, tested in Node and shared
// by the full map (mindmap.js) and the map cards on the Workplace board.

export const LIMITS = { roots: 30, children: 12, depth: 4 };

/** Outline → tree. One idea per line; indent (2 spaces a level) or "A > B > C" for sub-ideas. */
export function parseOutline(outline) {
  const roots = [];
  let stack = [];
  String(outline).split("\n").forEach((raw, line) => {
    if (!raw.trim()) return;
    const indent = raw.match(/^[\t ]*/)[0].replace(/\t/g, "  ").length;
    const text = raw.replace(/^\s*(?:[-*•]|\d+[.)])\s*/, "").trim();
    const parts = text.split(">").map((part) => part.trim()).filter(Boolean);
    if (!parts.length) return;
    if (parts.length > 1) {
      let siblings = roots;
      stack = [];
      parts.forEach((label, depth) => {
        let node = siblings.find((candidate) => candidate.label.toLowerCase() === label.toLowerCase());
        if (!node) { node = { label, line, children: [] }; siblings.push(node); }
        if (depth === parts.length - 1) node.line = line;
        stack.push(node);
        siblings = node.children;
      });
      return;
    }
    const level = Math.min(Math.floor(indent / 2), stack.length);
    const node = { label: text, line, children: [] };
    (level === 0 ? roots : stack[level - 1].children).push(node);
    stack = [...stack.slice(0, level), node];
  });
  return limit(roots, 0);
}

function limit(list, depth) {
  const kept = list.slice(0, depth === 0 ? LIMITS.roots : LIMITS.children);
  kept.forEach((node) => { node.children = depth + 1 >= LIMITS.depth ? [] : limit(node.children, depth + 1); });
  return kept;
}

/** Tree → outline (two spaces per level). Also records each node's line, for the editor. */
export function serialize(roots) {
  const lines = [];
  const walk = (node, depth) => {
    node.line = lines.length;
    lines.push("  ".repeat(depth) + node.label);
    node.children.forEach((child) => walk(child, depth + 1));
  };
  roots.forEach((root) => walk(root, 0));
  return lines.join("\n");
}

/** Each node's path ("idea > sub-idea"), unique even for repeated names; used to save positions. */
export function pathsOf(roots) {
  const paths = new Map(), used = new Set();
  const walk = (node, prefix) => {
    let path = (prefix ? prefix + " > " : "") + node.label.toLowerCase();
    for (let n = 2; used.has(path); n++) path = `${path.replace(/ #\d+$/, "")} #${n}`;
    used.add(path);
    paths.set(node, path);
    node.children.forEach((child) => walk(child, path));
  };
  roots.forEach((root) => walk(root, ""));
  return paths;
}

export function parentOf(roots, target) {
  const find = (list, parent) => {
    for (const node of list) {
      if (node === target) return { parent, siblings: list };
      const found = find(node.children, node);
      if (found) return found;
    }
    return null;
  };
  return find(roots, null);
}

export const contains = (node, other) => node === other || node.children.some((child) => contains(child, other));

export function removeNode(roots, node) {
  const place = parentOf(roots, node);
  if (place) place.siblings.splice(place.siblings.indexOf(node), 1);
}

/** Move a node (with its sub-ideas) under another node, or to the top level when parent is null. */
export function moveNode(roots, node, parent) {
  if (parent && contains(node, parent)) return false; // not into itself
  removeNode(roots, node);
  (parent ? parent.children : roots).push(node);
  return true;
}

/** Text typed or pasted into the map: one idea per line (or separated by ";"); "A > B" puts B under A. */
export function typedIdeas(text) {
  return String(text).split(/\n|;/).map((line) => line.replace(/^\s*(?:[-*•]|\d+[.)])\s*/, "").trim()).filter(Boolean)
    .map((line) => line.split(">").map((part) => part.trim().slice(0, 80)).filter(Boolean)).filter((parts) => parts.length);
}
