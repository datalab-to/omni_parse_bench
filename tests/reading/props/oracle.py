"""What a page draws, as html5lib's tree gives it, read without the reader.

`drawn(source)` walks the WHATWG tree (the reader's parse: `scripting=True`, no namespaces) and returns the
page's characters in order, with a `SEP` where the page starts a new line or a new cell, and the cell each
character sits in. Visibility and line-breaking tags are implemented independently from `reader.md`
without importing `reading.reader`. It reads no token, no mark and no fold.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import html5lib

from omni_parse_bench.reading.classes import NONCHARACTER_DROP

SEP = "\x00sep"  # a line or cell edge in the drawn stream (a str no page character equals)

_DROP_TAGS = frozenset({"script", "style", "template", "noscript", "head", "title"})
_DRAWN_FIGURES = frozenset({"svg", "canvas", "object", "embed", "video"})
_LINE_BREAKING_TAGS = frozenset(
    {
        "p",
        "div",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "ul",
        "ol",
        "li",
        "blockquote",
        "pre",
        "table",
        "tr",
        "td",
        "th",
        "figcaption",
        "figure",
        "section",
        "article",
        "header",
        "footer",
        "nav",
        "aside",
        "main",
        "address",
        "dl",
        "dt",
        "dd",
        "hr",
        "option",
    }
)
_HIDDEN_STYLE_RE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!important)?\s*(?:;|$)", re.I
)


def _is_hidden(el) -> bool:
    """Independent visibility check from `docs/scoring/reader.md` (`visibility` rule)."""
    tag = el.tag
    if not isinstance(tag, str):
        return True
    if tag in _DROP_TAGS:
        return True
    attrib = el.attrib
    if "hidden" in attrib:
        return True
    if tag == "input" and attrib.get("type", "").strip().lower() == "hidden":
        return True
    style = attrib.get("style")
    return bool(style and _HIDDEN_STYLE_RE.search(style))


@dataclass
class Drawn:
    items: list[str]  # one character, or SEP, in order
    cells: list[list[str]]  # per table cell in document order: its own drawn characters (nested cells apart)


def tree(source: str):
    root = html5lib.parse(
        source.translate(NONCHARACTER_DROP), treebuilder="etree", namespaceHTMLElements=False, scripting=True
    )
    return root


def drawn(source: str) -> Drawn:
    out = Drawn([], [])
    _walk(tree(source), out, None)
    return out


def _text(s: str | None, out: Drawn, cell: list[str] | None) -> None:
    for c in (s or "").translate(NONCHARACTER_DROP):
        out.items.append(c)
        if cell is not None:
            cell.append(c)


def _walk(el, out: Drawn, cell: list[str] | None) -> None:
    tag = el.tag
    if not isinstance(tag, str):  # a comment or processing instruction draws nothing; its tail is text
        return
    if _is_hidden(el):
        return
    if tag == "img":
        # an image is one blank to the reader (an image mark where it keeps marks); its alt text is not text
        out.items.append(" ")
        if cell is not None:
            cell.append(" ")
        return
    if tag in _DRAWN_FIGURES and not (tag == "svg" and not len(el) and not (el.text or "").strip()):
        out.items.append(" ")
        if cell is not None:
            cell.append(" ")
    edge = tag in _LINE_BREAKING_TAGS or tag == "br"
    if tag in ("td", "th"):
        cell = []
        out.cells.append(cell)
    if edge:
        out.items.append(SEP)
    _text(el.text, out, cell)
    for kid in el:
        _walk(kid, out, cell)
        _text(kid.tail, out, cell)
    if edge:
        out.items.append(SEP)
