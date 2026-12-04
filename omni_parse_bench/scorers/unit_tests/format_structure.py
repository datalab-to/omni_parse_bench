"""Structure tests of the format family: a numbered list keeps its numbers."""
from __future__ import annotations

import re
from typing import NamedTuple

from bs4 import Comment, Declaration, Doctype, NavigableString, ProcessingInstruction

from omni_parse_bench import tables
from omni_parse_bench.math import marks
from omni_parse_bench.reading import reader

Mark = tuple[bool, str]

# How far into a line an item's text may begin: room for a marker such as `(iii) ` or `[12] `.
MARKER_ROOM = 12
_SKIP = (Comment, Doctype, ProcessingInstruction, Declaration)
LINE_BREAKING = frozenset({"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd",
                           "table", "tr", "td", "th", "pre", "blockquote", "section", "article", "hr",
                           "figure", "figcaption", "caption", "header", "footer"})
_LABEL = r"(?:\d{1,3}|[A-Za-z]|[ivxlcdm]{2,6}|[IVXLCDM]{2,6})"
# A written marker: `1.`, `1)`, `(1)`, `[1]`, `a)`, `a.`, `(a)`, `iv.`; its value is never read.
MARKER = re.compile(rf"\({_LABEL}\)|{_LABEL}[.)]|\[\d{{1,3}}\]")
# A line break inside a block, before a written marker or a bullet: markdown writes a numbered list as one
# paragraph with a newline between the items, and the page draws it as a list of lines.
_ITEM_BREAK = re.compile(rf"\n(?=[ \t]*(?:{MARKER.pattern}|[-*+\u2022\u25cf\u25aa])[ \t])")


class ListMarkers(NamedTuple):
    items: tuple[str, ...]     # the texts of the list's items, without their markers, in reading order


def _soup(html: str):
    return tables._fresh_soup(reader.visible_html(html, hidden=True, alt=False))


def _lines(html: str) -> list[tuple[str | None, str]]:
    """The output's lines in reading order, each with the kind of list (`ol`, `ul`) when it is the first line
    of a list item, else None. A block element or `<br>` ends a line; white space is squeezed."""
    out: list[tuple[str | None, str]] = []
    cur: list[str] = []
    pending: list[str | None] = [None]

    def flush() -> None:
        s = " ".join("".join(cur).split())
        cur.clear()
        if s:
            out.append((pending[0], s))
            pending[0] = None

    def walk(node) -> None:
        for ch in node.children:
            if isinstance(ch, NavigableString):
                if not isinstance(ch, _SKIP):
                    for k, piece in enumerate(_ITEM_BREAK.split(str(ch))):
                        if k:
                            flush()
                        cur.append(piece)
            elif ch.name == "br":
                flush()
            elif ch.name not in ("script", "style"):
                block = ch.name in LINE_BREAKING
                if block:
                    flush()
                if ch.name == "li":
                    parent = ch.find_parent(["ol", "ul"])
                    pending[0] = parent.name if parent else "ul"
                walk(ch)
                if block:
                    flush()
                if ch.name == "li":
                    pending[0] = None

    walk(_soup(html))
    flush()
    return out


def _opens(prefix: str) -> bool:
    """Whether `prefix`, what stands before an item's text on its line, is no text: nothing, a bullet or other
    symbols, or a written marker."""
    return not any(c.isalnum() for c in prefix) or bool(MARKER.fullmatch(prefix.strip()))


def list_markers(t: ListMarkers, v) -> Mark:
    """Each item is found as a line, in order, and is numbered: the line is an `<li>` of an `<ol>`, or the
    text before the item's own text (within `MARKER_ROOM` characters) is a written marker (`MARKER`). An item
    in a `<ul>` or after a bullet or no marker fails. A marker's value is not read. See
    docs/scoring/list_markers.md."""
    lines = _lines(v.html)
    at = 0
    for n, item in enumerate(t.items, 1):
        want = marks.fold(item)
        for k in range(at, len(lines)):
            kind, text = lines[k]
            hit = next((i for i in range(min(MARKER_ROOM, len(text)) + 1)
                        if _opens(text[:i]) and marks.fold(text[i:]).startswith(want)), None)
            if hit is not None:
                break
        else:
            return False, f"item {n} {item[:40]!r} is not on a line after the previous item's"
        at = k + 1
        prefix = text[:hit].strip()
        if not (kind == "ol" or (prefix and MARKER.fullmatch(prefix))):
            how = "a bullet list item" if kind == "ul" else f"marked {prefix!r}" if prefix else "unmarked"
            return False, f"item {n} {item[:40]!r} is {how}, not numbered"
    return True, ""
