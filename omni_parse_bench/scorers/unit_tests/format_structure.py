"""Structure tests of the format family: a numbered list keeps its numbers."""

import re
from typing import NamedTuple

import html as _html

from omni_parse_bench import chain
from omni_parse_bench.math import katexread
from omni_parse_bench.reading import reader
from omni_parse_bench.reading.classes import BULLETS, MARKDOWN_LIST_MARKERS
from omni_parse_bench.reading.reader import htmltree
from omni_parse_bench.reading.reader import wraps as _reader_wraps

Mark = tuple[bool, str]

# How far into a line an item's text may begin: room for a marker such as `(iii) ` or `[12] `.
MARKER_ROOM = 12
LINE_BREAKING = reader.CELL_BLOCK_TAGS | frozenset(
    {"article", "caption", "figcaption", "figure", "footer", "header", "section", "td", "th", "tr"}
)
_LABEL = r"(?:\d{1,3}|[A-Za-z]|[ivxlcdm]{2,6}|[IVXLCDM]{2,6})"
# A written marker: `1.`, `1)`, `(1)`, `[1]`, `a)`, `a.`, `(a)`, `iv.`; its value is never read.
MARKER = re.compile(rf"\({_LABEL}\)|{_LABEL}[.)]|\[\d{{1,3}}\]")
# A line break inside a block, before a written marker or a bullet: markdown writes a numbered list as one
# paragraph with a newline between the items, and the page draws it as a list of lines.
_ITEM_BREAK = re.compile(
    rf"\n(?=[ \t]*(?:{MARKER.pattern}|[{re.escape(MARKDOWN_LIST_MARKERS + BULLETS)}])[ \t])"
)


_OPENS_ITEM = re.compile(rf"(?:{MARKER.pattern}|[{re.escape(MARKDOWN_LIST_MARKERS + BULLETS)}])(?:\s|$)")


class ListMarkers(NamedTuple):
    items: tuple[str, ...]  # the texts of the list's items, without their markers, in reading order


def visible_tree(html: str):
    return htmltree.parse_readonly(reader.visible_html(html, hidden=True, alt=False))


def reading(fragment: str, *, gold: bool = False) -> tuple[str, ...]:
    """What a heading or a list item says, read as every text claim reads (the chain's reader and Text fold):
    a word broken at a line end is joined, a footnote mark inside the text is dropped (one that opens it is
    kept: it is a written marker, `[12] `), a short struck run is read both ways. White space is squeezed.
    `fragment` is html, or the gold's plain text with `gold`."""
    tokens = chain.tokens_of_gold(fragment) if gold else chain.tokens_of_output(fragment)
    readings = [tokens]
    if (bare := getattr(tokens, "bare", None)) is not None:
        readings.append(bare)
    out = []
    for toks in readings:
        parts: list[str] = []
        written = False
        for t in toks:
            if t.cls == "Wrap":
                continue
            if t.cls == "Mark" and written:
                continue
            if t.cls in ("Space", "Break"):
                parts.append(" ")
                continue
            written = written or t.cls != "Mark"
            parts.append(t.canon)
        out.append(" ".join("".join(parts).split()))
    return tuple(dict.fromkeys(out))


def _raised_math(t) -> bool:
    """A math token that only raises or lowers (`$_2$`, `\\( ^{14} \\)`): a footnote mark written in TeX."""
    return t.cls == "Math" and (shape := katexread.script_shape(t.text)) is not None and not shape[1]


def opens_with(fragment: str, gold_text: str, ok) -> str | None:
    """The text before the gold's match, when the html `fragment` (a heading or a line) begins with
    `gold_text` as `present` finds it: the same chain, rules and Words point on both sides (a footnote mark,
    a wrapped word, math, a fold are read as everywhere), a window with at most `MARKER_ROOM` characters of
    tokens before it and `ok(those characters)` true. None when there is none."""
    from omni_parse_bench.scorers.unit_tests import text_claims

    with chain.slash_bounds(gold_text):
        gold, out = chain.tokens_of_gold(gold_text), chain.tokens_of_output(fragment)
    rules = text_claims.claim_rules(gold_text)
    for toks in (out, chain.unstruck(out)):
        for w in chain.windows(gold, toks, chain.WORDS, 0, rules=rules) if toks else ():
            # a footnote mark before the match is no text, as inside it: read with it and without it
            # (a raised math span is the footnote mark a page writes in TeX)
            before = toks[: w.first]
            for prefix in (
                "".join(t.text for t in before),
                "".join(t.text for t in before if t.cls != "Mark" and not _raised_math(t)),
            ):
                if len(prefix.strip()) <= MARKER_ROOM and ok(prefix):
                    return prefix
    return None


def _lines(html: str) -> list[tuple[str | None, str]]:
    """The output's lines in reading order, each with the kind of list (`ol`, `ul`) when it is the first line
    of a list item, else None. A block element or `<br>` ends a line; white space is squeezed."""
    return [(kind, text) for kind, text, _ in lines_html(html)]


def lines_html(html: str) -> list[tuple[str | None, str, str]]:
    """`_lines`, each line also with its html (the inline markup it holds), for reading it as a claim does."""
    out: list[tuple[str | None, str, str]] = []
    cur: list[str] = []
    cur_h: list[str] = []
    pending: list[str | None] = [None]
    after_br = [False]  # the last line ended at a `<br>`: a line that opens no item continues it

    def flush() -> None:
        s = " ".join("".join(cur).split())
        h = "".join(cur_h) or _html.escape(s, quote=False)
        cur.clear()
        cur_h.clear()
        if s:
            if after_br[0] and out and pending[0] is None and not _OPENS_ITEM.match(s):
                kind, text, html0 = out[-1]  # a line break inside an item is a blank, as in every type
                out[-1] = (kind, text + " " + s, html0 + "<br>" + h)
            else:
                out.append((pending[0], s, h))
            pending[0] = None
            after_br[0] = False

    # iterative, not recursive: a page nested past the recursion limit is read like any other
    root = visible_tree(html)
    stack: list = [("el", root, True, None)]
    while stack:
        kind_op = stack.pop()
        op = kind_op[0]
        if op == "text":
            _, piece_str, track = kind_op
            for k, piece in enumerate(_ITEM_BREAK.split(piece_str)):
                if k:
                    flush()
                cur.append(piece)
                if track:
                    cur_h.append(_html.escape(piece, quote=False))
        elif op == "leave":
            _, el = kind_op
            if el.tag in LINE_BREAKING:
                flush()
                after_br[0] = False
            if el.tag == "li":
                pending[0] = None
        else:
            _, el, track, list_kind = kind_op
            tag = el.tag
            if not isinstance(tag, str):
                continue
            if tag == "br":
                flush()
                after_br[0] = bool(out)
                continue
            if tag in ("script", "style"):
                continue
            block = tag in LINE_BREAKING
            if block:
                flush()
                after_br[0] = False
            if tag == "li":
                pending[0] = list_kind or "ul"
            inline = not block and tag not in ("html", "body", "head")
            if inline and track:
                cur_h.append(htmltree.serialize(el))  # an inline element: its markup, once, whole
            child_track = track and not inline
            child_list = tag if tag in ("ol", "ul") else list_kind
            stack.append(("leave", el))
            for child in reversed(list(el)):
                if child.tail:
                    stack.append(("text", child.tail, child_track))
                stack.append(("el", child, child_track, child_list))
            if el.text:
                stack.append(("text", el.text, child_track))
    flush()
    return _reader_wraps.unwrapped(out)


def opens(prefix: str) -> bool:
    """Whether `prefix`, what stands before an item's text on its line, is no text: nothing, a bullet or other
    symbols, or a written marker."""
    return not any(c.isalnum() for c in prefix) or bool(MARKER.fullmatch(prefix.strip()))


def list_markers(t: ListMarkers, v) -> Mark:
    """Each item is found as a line, in order, and is numbered: the line is an `<li>` of an `<ol>`, or the
    text before the item's own text (within `MARKER_ROOM` characters) is a written marker (`MARKER`). An item
    in a `<ul>` or after a bullet or no marker fails. A marker's value is not read. See
    docs/scoring/list_markers.md."""
    lines = lines_html(v.html)
    at = 0
    for n, item in enumerate(t.items, 1):
        for k in range(at, len(lines)):
            kind, _, line = lines[k]
            hit = opens_with(line, item, opens)
            if hit is not None:
                break
        else:
            return False, f"item {n} {item[:40]!r} is not on a line after the previous item's"
        at = k + 1
        prefix = hit.strip()
        if not (kind == "ol" or (prefix and MARKER.fullmatch(prefix))):
            how = "a bullet list item" if kind == "ul" else f"marked {prefix!r}" if prefix else "unmarked"
            return False, f"item {n} {item[:40]!r} is {how}, not numbered"
    return True, ""
