"""One linear scan of a raw output, before any parse: how much of it is markup, how deep the elements and
the TeX groups nest, how many elements it opens and how many formatting elements it leaves unbalanced.
The caps of `scorers/unit_tests/degenerate.py` read these numbers; nothing here reads the page's text."""

import collections
from typing import NamedTuple

from .. import fold
from ..caps import MAX_DEPTH, MAX_ELEMENTS, MAX_GROUPS, MAX_RAW, MAX_TEXT, MAX_UNCLOSED
from ..classes import READER_RAW_BRACE_RE, READER_RAW_COMMENT_RE, READER_RAW_TAG_RE
from .htmltree import FORMATTING_TAGS, VOID_TAGS

_COMMENT = READER_RAW_COMMENT_RE
_TAG = READER_RAW_TAG_RE
_BRACE = READER_RAW_BRACE_RE


class Markup(NamedTuple):
    """Per-page markup counts: (chars, elements, depth, peak_unclosed, stray_closes)."""

    chars: int
    elements: int
    depth: int
    peak_unclosed: int
    stray_closes: int


def markup(value: str) -> Markup:
    """The markup numbers of `value`, one pass."""
    depth = deepest = elements = peak_unclosed = stray_closes = 0
    unclosed: collections.Counter = collections.Counter()
    chars = sum(m.end() - m.start() for m in _COMMENT.finditer(value))
    for m in _TAG.finditer(value):
        chars += m.end() - m.start()
        close, name, selfclose = m[1], fold.fold_case(m[2]), m[3]
        if not close:
            elements += 1
        if name in FORMATTING_TAGS and not selfclose:
            if close:
                if unclosed[name] > 0:
                    unclosed[name] -= 1
                else:
                    stray_closes += 1
            else:
                unclosed[name] += 1
                peak_unclosed = max(peak_unclosed, unclosed[name])
        if close:
            depth = max(0, depth - 1)
        elif not selfclose and name not in VOID_TAGS:
            depth += 1
            deepest = max(deepest, depth)
    return Markup(chars, elements, deepest, peak_unclosed, stray_closes)


def group_depth(value: str) -> int:
    """The deepest nesting of `{ }` in `value`: one linear scan, no reading of the page."""
    depth = deepest = 0
    for m in _BRACE.finditer(value):
        c = m[0]
        if c == "{":
            depth += 1
            if depth > deepest:
                deepest = depth
        elif c == "}":
            depth = max(0, depth - 1)
    return deepest


def measure(h: str) -> tuple[int, int, int, int, int, int, str | None]:
    """Return `(raw_text_len, depth, peak_unclosed, stray_closes, elements, group_depth, over_cap)`."""
    raw_len = len(h)
    if "<" in h:
        stats = markup(h)
        raw_text_len = raw_len - stats.chars
        depth, peak_unclosed, stray_closes, elements = (
            stats.depth, stats.peak_unclosed, stats.stray_closes, stats.elements,
        )
    else:
        raw_text_len, depth, peak_unclosed, stray_closes, elements = raw_len, 0, 0, 0, 0
    g_depth = group_depth(h) if "{" in h else 0
    over_cap: str | None = None
    if raw_len > MAX_RAW:
        over_cap = f"raw output over {MAX_RAW:,} characters"
    elif raw_text_len > MAX_TEXT:
        over_cap = f"text over {MAX_TEXT:,} characters"
    elif depth > MAX_DEPTH:
        over_cap = f"nesting deeper than {MAX_DEPTH} elements"
    elif peak_unclosed > MAX_UNCLOSED or stray_closes > MAX_UNCLOSED:
        over_cap = f"more than {MAX_UNCLOSED:,} unbalanced formatting elements"
    elif g_depth > MAX_GROUPS:
        over_cap = f"braces nested deeper than {MAX_GROUPS} groups"
    elif elements > MAX_ELEMENTS:
        over_cap = f"more than {MAX_ELEMENTS:,} elements"
    return raw_text_len, depth, peak_unclosed, stray_closes, elements, g_depth, over_cap
