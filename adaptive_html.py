"""Collectors that survive a site redesign: remember what the wanted elements looked like, and when the usual way of
finding them finds nothing, take the elements most like them.

The idea is Scrapling's adaptive selection (BSD-3-Clause, Karim Shoair, licenses/Scrapling-BSD-3-Clause.txt): an
element's tag, attributes, ancestor path, parent and siblings are saved while the selector works, and after a redesign
the element scoring closest on those is used instead. This is our own implementation, for lists (every search result
is wanted, not one element), and it compares structure only, never the words, since each result's words differ.
Nothing of Scrapling's fetchers or anti-bot parts is used.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable

from atomic_file import atomic_write
from data_folder import data_dir

MIN_SCORE = 0.7  # below this an element isn't the same kind of thing, however the page changed
TIE = 0.02  # elements within this of the best score are the same kind (every result on the page)
EXAMPLES_KEPT = 3
VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"})
# Tags a browser closes by themselves when the next one starts: <p>one<p>two, <li>a<li>b.
BLOCKS_CLOSING_P = frozenset({"p", "div", "ul", "ol", "dl", "table", "section", "article", "aside", "nav", "header",
                              "footer", "form", "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "h6"})
CLOSED_BY_SIBLING = {"li": {"li"}, "dt": {"dt", "dd"}, "dd": {"dt", "dd"}, "tr": {"tr"}, "td": {"td", "th"},
                     "th": {"td", "th"}, "option": {"option"}}


@dataclass(eq=False)
class Element:
    tag: str
    attrs: dict[str, str]
    parent: Element | None = None
    content: list[str | Element] = field(default_factory=list)  # text and child elements, in page order

    @property
    def children(self) -> list[Element]:
        return [item for item in self.content if isinstance(item, Element)]

    @property
    def text(self) -> str:
        return " ".join("".join(self._texts()).split())

    def _texts(self):
        for item in self.content:
            if isinstance(item, Element):
                yield from item._texts()
            else:
                yield item

    @property
    def classes(self) -> set[str]:
        return set(self.attrs.get("class", "").split())

    def fingerprint(self) -> dict[str, Any]:
        """What this element looks like, without its words: a redesign may rename one thing, rarely all of them."""
        parent = self.parent
        path, node = [], parent
        while node is not None and node.tag != "#root":
            path.append(node.tag)
            node = node.parent
        return {"tag": self.tag, "attrs": _shape(self.attrs), "path": path[::-1],
                "parent": parent.tag if parent else "", "parent_attrs": _shape(parent.attrs) if parent else {},
                "siblings": [child.tag for child in parent.children if child is not self] if parent else []}


def _shape(attrs: dict[str, str]) -> dict[str, str]:
    """Attributes as a page's layout has them: addresses and long values (data, tracking) dropped."""
    return {key: value for key, value in sorted(attrs.items())
            if key not in ("href", "src", "srcset", "alt", "title", "style") and len(value) <= 80}


def _ratio(first: Any, second: Any) -> float:
    return SequenceMatcher(None, first, second).ratio()


def _attrs_alike(first: dict[str, str], second: dict[str, str]) -> float:
    if not first and not second:
        return 1.0
    return 0.5 * _ratio(tuple(first), tuple(second)) + 0.5 * _ratio(tuple(first.values()), tuple(second.values()))


def similarity(saved: dict[str, Any], element: Element) -> float:
    """0-1: how much an element looks like a saved one (tag, attributes, path, parent, siblings, equally weighted)."""
    seen = element.fingerprint()
    scores = [1.0 if saved["tag"] == seen["tag"] else 0.0, _attrs_alike(saved["attrs"], seen["attrs"]),
              _ratio(saved["path"], seen["path"]), 1.0 if saved["parent"] == seen["parent"] else 0.0,
              _attrs_alike(saved["parent_attrs"], seen["parent_attrs"]), _ratio(saved["siblings"], seen["siblings"])]
    return sum(scores) / len(scores)


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Element("#root", {})
        self.open = self.root
        self.elements: list[Element] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if (self.open.tag == "p" and tag in BLOCKS_CLOSING_P) or tag in CLOSED_BY_SIBLING.get(self.open.tag, ()):
            self.open = self.open.parent or self.root
        element = Element(tag, {key: value or "" for key, value in attrs}, self.open)
        self.open.content.append(element)
        self.elements.append(element)
        if tag not in VOID:
            self.open = element

    def handle_startendtag(self, tag: str, attrs: Any) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.open = self.open.parent or self.root

    def handle_endtag(self, tag: str) -> None:
        node = self.open
        while node is not None and node.tag != tag:  # an unclosed tag inside is closed with it, as browsers do
            node = node.parent
        if node is not None and node is not self.root:
            self.open = node.parent or self.root

    def handle_data(self, data: str) -> None:
        self.open.content.append(data)


def parse(page: str) -> list[Element]:
    """Every element of the page in document order."""
    builder = _TreeBuilder()
    builder.feed(page)
    builder.close()
    return builder.elements


def shapes_file() -> Path:
    return data_dir() / "page_shapes.json"


class Adaptive:
    """What each named kind of element looked like the last time it was found, kept in a small JSON file."""

    def __init__(self, path: Path | None = None, seed: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.path = path  # None: nothing is kept between pages (the built-in examples still work)
        self.seed = seed or {}

    def _load(self) -> dict[str, list[dict[str, Any]]]:
        if self.path is None:
            return {}
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            return saved if isinstance(saved, dict) else {}
        except (OSError, ValueError):
            return {}

    def select(self, elements: list[Element], name: str, find: Callable[[Element], bool]) -> list[Element]:
        """The elements `find` picks; when it picks none (the site changed), the ones most like those found before."""
        found = [element for element in elements if find(element)]
        saved = self._load()
        if found:
            examples = [element.fingerprint() for element in found[:EXAMPLES_KEPT]]
            if self.path is not None and saved.get(name) != examples:
                try:
                    atomic_write(self.path, json.dumps({**saved, name: examples}, indent=1))
                except OSError:
                    pass  # it still worked this time; only the memory of it wasn't saved
            return found
        examples = saved.get(name) or self.seed.get(name) or []
        if not examples:
            return []
        scored = [(max(similarity(example, element) for example in examples), element) for element in elements]
        best = max((score for score, _element in scored), default=0.0)
        if best < MIN_SCORE:
            return []
        return [element for score, element in scored if score >= best - TIE]
