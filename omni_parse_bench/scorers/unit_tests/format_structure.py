"""Structure tests of the format family: a numbered list keeps its numbers, and code is set as code."""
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


class ListMarkers(NamedTuple):
    items: tuple[str, ...]     # the texts of the list's items, without their markers, in reading order


class CodeBlock(NamedTuple):
    first: str      # the first line of the code
    last: str       # its last line
    min_lines: int
    max_lines: int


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
                    cur.append(str(ch))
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


def _code_text(node, in_pre: bool) -> str:
    """A code element's text with its lines: `<br>` and the newlines of a `<pre>` break lines; a newline
    elsewhere is white space, as the page draws it."""
    out = []
    for ch in node.children:
        if isinstance(ch, NavigableString):
            if not isinstance(ch, _SKIP):
                out.append(str(ch) if in_pre else re.sub(r"\s+", " ", str(ch)))
        elif ch.name == "br":
            out.append("\n")
        else:
            out.append(_code_text(ch, in_pre or ch.name == "pre"))
    return "".join(out)


def code_block(t: CodeBlock, v) -> Mark:
    """Some `<pre>` or `<code>` (a markdown fence is one; the outermost of a `<code>` inside a `<pre>`) has a
    line that is `first`; the lines from it to the element's end, blank lines at its end left out, number from
    `min_lines` to `max_lines`, and the last is `last`. Lines compare as `marks.fold` leaves them (case,
    white space and the character forms unified). See docs/scoring/code_block.md."""
    first, last = marks.fold(t.first), marks.fold(t.last)
    why = f"no <pre> or <code> element has {t.first[:40]!r} as a line"
    for el in _soup(v.html).find_all(["pre", "code"]):
        if el.name == "code" and el.find_parent("pre") is not None:
            continue
        lines = _code_text(el, el.name == "pre").split("\n")
        while lines and not lines[-1].strip():
            lines.pop()
        start = next((i for i, x in enumerate(lines) if marks.fold(x) == first), None)
        if start is None:
            continue
        span = lines[start:]
        if not t.min_lines <= len(span) <= t.max_lines:
            why = f"the code has {len(span)} lines, not {t.min_lines} to {t.max_lines}"
        elif marks.fold(span[-1]) != last:
            why = f"its last line is {span[-1].strip()[:60]!r}, not {t.last[:60]!r}"
        else:
            return True, ""
    return False, why
