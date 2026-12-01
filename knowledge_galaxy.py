"""Build a graph of Nova's knowledge for the 3D galaxy view.

Reads the second brain wiki pages (topics, and people when a page's front matter says `type: person`) with their
[[links]], the raw notes, the Library's projects, memory facts and Archmancer skills, and returns a JSON-serializable
graph the UI renders as a star map. Each node carries how many notes it has, how many notes mention it without a
[[link]] yet ("to link"), and its year, for the Planetary view's rings and the year filter.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


LINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?]]")
FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---", re.S)
THEME_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
THEME_KEYS = ("accent", "core", "orbit", "beam", "dome", "links", "card")
BUILTIN_THEMES = ("neomas", "gold", "hologram", "crimson", "aurora")
MAX_EXCERPT = 200
GOLDEN_ANGLE = math.pi * (3 - math.sqrt(5))


@dataclass(frozen=True)
class Node:
    id: str
    label: str
    kind: str  # "wiki" (topic), "person", "project", "fact", "skill", "source"
    excerpt: str = ""
    weight: int = 1
    year: int = 0
    to_link: int = 0
    path: str = field(default="", compare=False)


@dataclass(frozen=True)
class Edge:
    source: str
    target: str


def _node_id(kind: str, label: str) -> str:
    return hashlib.sha1(f"{kind}:{label}".encode()).hexdigest()[:12]


def _excerpt(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]
    body = " ".join(lines)
    return body[:MAX_EXCERPT].rsplit(" ", 1)[0] + ("..." if len(body) > MAX_EXCERPT else "")


def _front_matter(text: str) -> dict[str, str]:
    found = FRONT_MATTER.match(text)
    if not found:
        return {}
    values = {}
    for line in found.group(1).splitlines():
        name, _, value = line.partition(":")
        if value:
            values[name.strip().lower()] = value.strip().strip("\"'").lower()
    return values


def _year(meta: dict[str, str], path: Path) -> int:
    """The year a note belongs to: its front matter's created/date, else when the file last changed."""
    for name in ("created", "date", "added"):
        found = re.match(r"(\d{4})-\d{2}", meta.get(name, ""))
        if found:
            return int(found.group(1))
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).year
    except OSError:
        return 0


def _is_person(meta: dict[str, str]) -> bool:
    return meta.get("type") in ("person", "people") or meta.get("kind") == "person" or "person" in meta.get("tags", "")


def _mentions(label: str, texts: list[str]) -> int:
    """How many notes name this topic without a [[link]] to it yet."""
    word = re.compile(rf"(?<!\w){re.escape(label)}(?!\w)", re.I)
    linked = re.compile(rf"\[\[{re.escape(label)}(?:[|#][^\]]*)?]]", re.I)
    return sum(1 for text in texts if word.search(text) and not linked.search(text))


def themes(folder: Path | None) -> list[dict[str, Any]]:
    """The owner's own galaxy themes: JSON files {"name", "base" (a built-in), "colors": {accent: "#rrggbb", …}}.
    Anything else in a file is ignored, so a theme can only ever change colours."""
    found: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.json"))[:20] if folder is not None and folder.is_dir() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        name = " ".join(str(data.get("name") or path.stem).split())[:30] if isinstance(data, dict) else ""
        colors = data.get("colors") if isinstance(data, dict) and isinstance(data.get("colors"), dict) else {}
        if name:
            found.append({"name": name, "base": data.get("base") if data.get("base") in BUILTIN_THEMES else "neomas",
                          "colors": {key: value for key, value in colors.items()
                                     if key in THEME_KEYS and isinstance(value, str) and THEME_COLOR.match(value)}})
    return found


def _spherical_spread(count: int, radius: float = 40.0) -> list[tuple[float, float, float]]:
    """Distribute points on a sphere using the Fibonacci lattice (even spacing)."""
    positions: list[tuple[float, float, float]] = []
    for i in range(count):
        y = 1 - (2 * i / max(count - 1, 1))
        r = math.sqrt(max(0, 1 - y * y))
        theta = GOLDEN_ANGLE * i
        x = math.cos(theta) * r * radius
        z = math.sin(theta) * r * radius
        positions.append((x, y * radius, z))
    return positions


def build_graph(vault_folder: Path | None = None,
                facts: list[dict[str, Any]] | None = None,
                projects: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Return ``{"nodes": [...], "edges": [...]}`` for the galaxy renderer."""
    nodes: dict[str, Node] = {}
    edges: list[Edge] = []
    links_by_page: dict[str, list[str]] = {}
    label_to_id: dict[str, str] = {}
    raw_texts: list[str] = []

    # --- wiki pages ---
    if vault_folder is not None:
        wiki = vault_folder / "wiki"
        if wiki.is_dir():
            for path in sorted(wiki.glob("*.md")):
                if path.stem == "index":
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                meta = _front_matter(text)
                outgoing = [match.group(1).strip() for match in LINK_RE.finditer(text)]
                nid = _node_id("wiki", path.stem)
                nodes[nid] = Node(id=nid, label=path.stem, kind="person" if _is_person(meta) else "wiki",
                                  excerpt=_excerpt(FRONT_MATTER.sub("", text)), weight=max(1, len(outgoing)),
                                  year=_year(meta, path), path=str(path))
                links_by_page[path.stem] = outgoing

        # build edges from [[links]]
        label_to_id = {node.label: node.id for node in nodes.values() if node.kind in ("wiki", "person")}
        for page_name, outgoing in links_by_page.items():
            source_id = label_to_id.get(page_name)
            if source_id is None:
                continue
            for target_label in outgoing:
                target_id = label_to_id.get(target_label)
                if target_id and target_id != source_id:
                    edges.append(Edge(source=source_id, target=target_id))

        # raw sources as smaller nodes
        raw = vault_folder / "raw"
        if raw.is_dir():
            for subfolder in ("clips", "notes"):
                folder = raw / subfolder
                if folder.is_dir():
                    for path in sorted(folder.glob("*.md"))[:50]:
                        nid = _node_id("source", path.stem)
                        full = path.read_text(encoding="utf-8", errors="replace")
                        raw_texts.append(full[:20_000])
                        text = full[:600]
                        nodes[nid] = Node(id=nid, label=path.stem, kind="source", excerpt=_excerpt(text),
                                          year=_year(_front_matter(full), path), path=str(path))
                        ref = f"raw/{subfolder}/{path.stem}"
                        for page_name, outgoing in links_by_page.items():
                            if any(ref in link for link in outgoing):
                                pid = label_to_id.get(page_name)
                                if pid:
                                    edges.append(Edge(source=pid, target=nid))

    # --- the Library's projects, each on its topic's page when there is one ---
    for project in (projects or [])[:60]:
        title = " ".join(str(project.get("title", "")).split())[:80]
        if not title:
            continue
        nid = _node_id("project", title)
        stamp = re.match(r"(\d{4})", str(project.get("updated") or project.get("added") or ""))
        nodes[nid] = Node(id=nid, label=title, kind="project", year=int(stamp.group(1)) if stamp else 0,
                          excerpt=" · ".join(str(project.get(key) or "") for key in ("status", "next", "note") if project.get(key))[:MAX_EXCERPT])
        topic_id = label_to_id.get(str(project.get("topic") or ""))
        if topic_id:
            edges.append(Edge(source=topic_id, target=nid))

    # --- memory facts ---
    if facts:
        for item in facts[:40]:
            text = item.get("fact", "") if isinstance(item, dict) else str(item)
            if not text.strip():
                continue
            nid = _node_id("fact", text)
            label = text[:60] + ("..." if len(text) > 60 else "")
            nodes[nid] = Node(id=nid, label=label, kind="fact", excerpt=text)
            words = set(re.findall(r"\w{4,}", text.lower()))
            for wiki_node in list(nodes.values()):
                if wiki_node.kind in ("wiki", "person"):
                    if any(w in wiki_node.label.lower() for w in words):
                        edges.append(Edge(source=wiki_node.id, target=nid))

    # --- archmancer skills ---
    try:
        import archmancer
        for skill_name in archmancer.SKILLS:
            nid = _node_id("skill", skill_name)
            info = archmancer.read_skill(skill_name)
            nodes[nid] = Node(id=nid, label=skill_name.replace("-", " ").title(),
                              kind="skill", excerpt=info[:MAX_EXCERPT])
    except ImportError:
        pass

    # --- notes per node, and notes that name a topic or person without linking it ---
    unique_pairs = {(e.source, e.target) for e in edges if e.source != e.target}
    degree: dict[str, int] = {}
    for source, target in unique_pairs:
        degree[source] = degree.get(source, 0) + 1
        degree[target] = degree.get(target, 0) + 1

    # --- assign positions (Fibonacci sphere) ---
    node_list = list(nodes.values())
    positions = _spherical_spread(len(node_list))
    result_nodes = []
    for i, node in enumerate(node_list):
        x, y, z = positions[i] if i < len(positions) else (0, 0, 0)
        size = {"wiki": 1.0, "fact": 0.5, "skill": 0.8, "source": 0.4}.get(node.kind, 0.6)
        size *= min(2.0, 0.6 + node.weight * 0.15)
        result_nodes.append({
            "id": node.id, "label": node.label, "kind": node.kind,
            "excerpt": node.excerpt, "x": round(x, 2), "y": round(y, 2), "z": round(z, 2),
            "size": round(size, 2), "notes": degree.get(node.id, 0), "year": node.year, "path": node.path,
            "to_link": _mentions(node.label, raw_texts) if node.kind in ("wiki", "person") and len(node.label) > 2 else 0,
        })

    result_edges = [{"source": s, "target": t} for s, t in unique_pairs]

    return {"nodes": result_nodes, "edges": result_edges}
