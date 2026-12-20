"""The one reading of an output (docs/scoring/reader.md, "One reading").

`read(output)` returns the output's `Reading`, built once; a test type's scorer takes it and reaches the page
only through its facets. The html of the output stays inside: a facet is a question the reader answers (the
tokens, the base reading, the text a count reads, the characters a reader sees, the tables), never a string of
the page for the scorer to parse or read again."""

from __future__ import annotations

import bisect
from typing import NamedTuple

from omni_parse_bench import chain
from omni_parse_bench.reading import classes, reader, views
from omni_parse_bench.reading.fold import Marked, fold_chars as _fold_chars, tokens_to_marked
from omni_parse_bench.reading.reader import BREAK, BULLET, MARK, SPACE, SYM, WRAP, Token, itemmarks


Reading = views.Html
"""The one reading of an output: `views.Html` with the facets below (its methods delegate here)."""


def tokens(r: Reading, *, in_cell: bool = False, bare_lines: bool = False) -> list[reader.Token]:
    return chain.tokens_of_output(r.html, in_cell=in_cell, bare_lines=bare_lines)


HEADING_LEVELS = (1, 2, 3, 4, 5, 6)


def marked(r: Reading) -> Marked:
    """The per-character `Marked` stream of the one reading (`Token.marks`)."""
    return tokens_to_marked(tokens(r))


_SPACE_THEN_MARK_STEP = 2


class MarkedIndex(NamedTuple):
    """Per-page reader tokens and alphanumeric index over `marked(r)` for format-mark location."""

    toks: list[Token]
    flat: Marked
    pos: list[int]
    low: list[str]
    owner: list[int]
    tok_span: dict[int, tuple[int, int]]


def prepare_marked(r: Reading) -> MarkedIndex:
    """Build (and cache per page run) the alphanumeric index over `tokens(r)` and `marked(r)`."""
    pc = chain.page_cache()
    key = ("marked_index", r)
    if pc is not None and (cached := pc.get(key)) is not None:
        return cached
    toks = tokens(r)
    flat = marked(r)
    pos = [k for k, c in enumerate(flat.text) if classes.is_alnum(c)]
    low = [flat.text[k] for k in pos]
    owner = [flat.char_tok[k] for k in pos]
    tok_span: dict[int, tuple[int, int]] = {}
    for k, ti in enumerate(flat.char_tok):
        if ti in tok_span:
            tok_span[ti] = (tok_span[ti][0], k + 1)
        else:
            tok_span[ti] = (k, k + 1)
    idx = MarkedIndex(toks, flat, pos, low, owner, tok_span)
    if pc is not None:
        pc[key] = idx
    return idx


def _past_accents(text: str, end: int) -> int:
    """Move `end` past any combining accents written right after the span's last letter."""
    while end < len(text) and classes.is_nonspacing_mark(text[end]):
        end += 1
    return end


def _tokens_letters(toks: list[Token]) -> str:
    """The folded alphanumeric characters of `toks` in one reading (maths as the text it renders)."""
    return "".join(c for t in toks for c in fold_chars(t.text) if classes.is_alnum(c))


def _subsequence(
    low: list[str], start: int, end: int, want: str, skip: set[int] | frozenset[int] = frozenset()
) -> list[int] | None:
    """Indices in `low[start:end]` of `want` in order, skipping any index in `skip`."""
    out: list[int] = []
    i = start
    for c in want:
        while i < end and (i in skip or low[i] != c):
            i += 1
        if i >= end:
            return None
        out.append(i)
        i += 1
    return out


def _exact_edges(
    located: list[tuple[Marked, tuple[int, int, int, int]]],
    before: str | None,
    span: str,
    after: str | None,
) -> list[tuple[Marked, tuple[int, int, int, int]]]:
    """Filter located places to those that also match leading/trailing non-alnum edge symbols when any."""
    context = "".join(x or "" for x in (before, span, after))
    text = "".join(fold_chars(c) for c in context if not classes.is_blank(c))
    lo = next((k for k, c in enumerate(text) if classes.is_alnum(c)), len(text))
    hi = next((k for k in range(len(text), 0, -1) if classes.is_alnum(text[k - 1])), 0)
    lead, trail = text[:lo], text[hi:] if hi >= lo else ""
    if not (lead or trail):
        return located
    kept = []
    for flat, x in located:
        c0, _i, _j, c1 = x
        if flat.text[max(0, c0 - len(lead)) : c0] == lead and flat.text[c1 : c1 + len(trail)] == trail:
            kept.append((flat, x))
    return kept or located


def _locate_symbol_span(
    idx: MarkedIndex,
    windows: list,
    before: str | None,
    span: str,
    after: str | None,
) -> dict[tuple[int, int], tuple[Marked, tuple[int, int, int, int]]]:
    """Locate a footnote-symbol-only span inside `windows` on `idx.flat`."""
    b, s, a = fold_chars(before or ""), fold_chars(span), fold_chars(after or "")
    ctx = b + s + a
    found: dict[tuple[int, int], tuple[Marked, tuple[int, int, int, int]]] = {}
    for w in windows:
        c0 = min((idx.tok_span[ti][0] for ti in range(w.first, w.last + 1) if ti in idx.tok_span), default=0)
        c1 = max((idx.tok_span[ti][1] for ti in range(w.first, w.last + 1) if ti in idx.tok_span), default=0)
        pos = idx.flat.text.find(ctx, c0, c1)
        while pos >= 0:
            place = (pos, pos + len(b), pos + len(b) + len(s), pos + len(ctx))
            found[place[0], place[3]] = (idx.flat, place)
            pos = idx.flat.text.find(ctx, pos + 1, c1)
    return found


def _locate_alnum_span(
    idx: MarkedIndex,
    windows: list,
    gold: list[Token],
    before: str | None,
    span: str,
) -> dict[tuple[int, int], tuple[Marked, tuple[int, int, int, int]]]:
    """Locate an alphanumeric span inside `windows` on `idx.flat`."""
    gb = len(_tokens_letters(chain.tokens_of_gold(before))) if before else 0
    gs = len(_tokens_letters(chain.tokens_of_gold(span))) if span else 0
    want_ctx = _tokens_letters(gold)
    found: dict[tuple[int, int], tuple[Marked, tuple[int, int, int, int]]] = {}
    toks, flat, pp, low, owner = idx.toks, idx.flat, idx.pos, idx.low, idx.owner
    for w in windows:
        first_tok, last_tok = w.first, w.last
        while last_tok + 1 < len(toks):
            if toks[last_tok].end == toks[last_tok + 1].start and toks[last_tok + 1].cls in (MARK, SYM):
                last_tok += 1
            elif (
                toks[last_tok + 1].cls == SPACE
                and last_tok + _SPACE_THEN_MARK_STEP < len(toks)
                and toks[last_tok + _SPACE_THEN_MARK_STEP].cls == MARK
            ):
                last_tok += _SPACE_THEN_MARK_STEP
            else:
                break
        start = bisect.bisect_left(owner, first_tok)
        end = bisect.bisect_right(owner, last_tok)
        skip_pos = {k for k in range(start, end) if flat.marks[pp[k]] & classes.STRIKE_MARKUP}
        pos_idx = _subsequence(low, start, end, want_ctx, skip_pos) if skip_pos else None
        if pos_idx is None:
            pos_idx = _subsequence(low, start, end, want_ctx)
        if pos_idx is None:
            non_skip = [k for k in range(start, end) if k not in skip_pos]
            if len(non_skip) == len(want_ctx):
                pos_idx = non_skip
        if pos_idx is None or gs == 0 or len(pos_idx) < gb + gs:
            continue
        e0, e1, e2, e3 = pos_idx[0], pos_idx[gb] if gb else pos_idx[0], pos_idx[gb + gs - 1], pos_idx[-1]
        place = (pp[e0], pp[e1] if gb else pp[e0], _past_accents(flat.text, pp[e2] + 1), pp[e3] + 1)
        found[place[0], place[3]] = (flat, place)
    return found


def locate_marked_context(
    idx: MarkedIndex,
    windows: list,
    gold: list[Token],
    before: str | None,
    span: str,
    after: str | None,
) -> list[tuple[Marked, tuple[int, int, int, int]]]:
    """Locate `(before, span, after)` character bounds inside `windows` on `idx.flat`
    (`docs/scoring/format.md`)."""
    has_alnum = any(classes.is_alnum(c) for c in fold_chars(span or ""))
    if not has_alnum:
        found = _locate_symbol_span(idx, windows, before, span, after)
    else:
        found = _locate_alnum_span(idx, windows, gold, before, span)
    ordered = [found[k] for k in sorted(found)]
    return _exact_edges(ordered, before, span, after)


def fold_chars(s: str) -> str:
    """The one fold (`reading/fold.py`), case-folded, with no whitespace."""
    return _fold_chars(s)


def line_reading(r: Reading, line: Line):
    """The reading of one line of the page: the stretch of the one reading its tokens are."""
    return chain.view(tokens(r), line.first, line.last + 1)


def tables(r: Reading):
    """The tables of the one reading, each with its cells' token ranges (`first`, `last`). The ranges index
    `table_tokens(r)`."""
    return tokens(r).tables


def table_tokens(r: Reading):
    """The token list the ranges of `tables(r)` index: the page's tokens."""
    return tokens(r)


SEGMENT_SCOPES = ("text", "table", "all")
# the number a browser draws for a list item is no text of the page
_NOT_TEXT = frozenset({"enumerator"})


def segments(r: Reading, scope: str = "all", *, base: bool = False) -> list[str]:
    """The text of the one reading's blocks and cells, in order, each as one string, a figure's caption but
    not its body, empty ones dropped. `scope`: `text` the blocks outside tables, `table` the cells of tables
    (a nested table with the table that holds it), `all` both. `base` leaves the struck tokens out (optional
    sites of the one reading)."""
    if scope not in SEGMENT_SCOPES:
        raise ValueError(f"segments' scope is one of {SEGMENT_SCOPES}, not {scope!r}")
    toks = tokens(r)
    out: dict[int, list[str]] = {}
    for t in toks:
        if t.in_figure or t.markup & _NOT_TEXT or (base and chain.is_struck(t)):
            continue
        if scope != "all" and (t.cell is None and not t.in_table_caption) != (scope == "text"):
            continue
        out.setdefault(t.block, []).append(t.text)
    return [s for s in map("".join, out.values()) if s.strip()]


class Line(NamedTuple):
    """One line of the one reading: the tokens `first..last` (inclusive, indexes into `tokens(r)`), the kind
    of list (`ol`, `ul`) when it is the first line of a list item, and its text (blanks squeezed)."""

    kind: str | None
    text: str
    first: int
    last: int
    line: int = -1  # the page line (`Token.line`) it opens


def lines(r: Reading) -> list[Line]:
    """The lines of the one reading in order: the tokens that share a line of the page, a list item's number
    (an `<ol>`'s) drawn by the browser and no text, a typed marker (`1.`, `-`) text. A line break inside an
    item that opens no item of its own is a blank, as in every type, and a word wrapped at a break is one
    word (`WRAP` token)."""
    read = tokens(r)
    kinds = read.item_kinds
    toks = table_tokens(r)  # the list the ranges index, as the tables do
    groups: dict[int, list[int]] = {}
    for i, t in enumerate(toks):
        groups.setdefault(t.line, []).append(i)
    out: list[Line] = []
    for line, idx in groups.items():
        first_i = next((i for i in idx if toks[i].cls != BREAK), None)
        if first_i is None:
            continue
        last_i = idx[-1]
        kind = kinds.get(line)
        parts = []
        for i in idx:
            t = toks[i]
            if t.cls == BULLET:  # what a browser draws for a list item is no text; a typed marker is
                parts.append("" if kind is not None and i == first_i else t.canon)
            elif t.cls != BREAK:
                parts.append(t.text)
        text = " ".join("".join(parts).split())
        if not text:
            continue
        if out and kind is None and toks[out[-1].last].cls == WRAP:
            k0, t0, f0, _, l0 = out[-1]
            out[-1] = Line(k0, t0 + " " + text, f0, last_i, l0)
        else:
            out.append(Line(kind, text, first_i, last_i, line))
    return out


def item_lines(r: Reading) -> list[Line]:
    """The item lines of the one reading: each `<li>` or marker-opening line extended across following lines
    in the same block that open no item of their own (`<br>` inside an item is a blank)."""
    read = table_tokens(r)
    out: list[Line] = []
    for ln in lines(r):
        if (
            out
            and ln.kind is None
            and read[ln.first].block == read[out[-1].first].block
            and read[ln.first].cls != BULLET
            and not itemmarks.starts_item(ln.text)
        ):
            k0, t0, f0, _, l0 = out[-1]
            out[-1] = Line(k0, t0 + " " + ln.text, f0, ln.last, l0)
        else:
            out.append(ln)
    return out


def opens_item_text(prefix: str) -> bool:
    """Whether `prefix` (what stands before an item's text) is a run of markers an item may open with."""
    return itemmarks.opens_item_text(prefix)


def opens_heading_text(prefix: str) -> bool:
    """Whether `prefix` (what stands before a heading's text) is a run of markers: symbols, written markers,
    section numbers."""
    return itemmarks.opens(prefix, sections=True)


def is_marker_run(prefix: str) -> bool:
    """Whether `prefix` is nothing but written markers."""
    return itemmarks.is_marker_run(prefix)


def headings(r: Reading) -> list[tuple[int, Line]]:
    """The headings of the one reading in order: the level (1 to 6) and the first line of each one that holds
    text, as one `Line`: the run of its element before its first nested block (a `<br>` inside it is a line
    break within the heading, not its end)."""
    toks = table_tokens(r)
    starts = [t.start for t in toks]
    out = []
    for level, lo, hi in tokens(r).heading_spans:
        first = bisect.bisect_left(starts, lo)
        last = first
        while last < len(toks) and toks[last].start < hi and toks[last].block == toks[first].block:
            last += 1
        shown = [t.canon if t.cls == BULLET else " " if t.cls == BREAK else t.text for t in toks[first:last]]
        text = " ".join("".join(shown).split())
        if text:
            out.append((level, Line(None, text, first, last - 1, toks[first].line)))
    return out


def heading_texts(html: str) -> list[tuple[int, str]]:
    """The output's headings in reading order: `(level, text)` for each `<h1>`–`<h6>` with visible text."""
    return [(level, ln.text) for level, ln in headings(read(html))]


def writes_tex(r: Reading) -> bool:
    return any(c in r.html for c in "$\\")


def writes_display(r: Reading) -> bool:
    return "$$" in r.html or "\\[" in r.html or "\\begin" in r.html


def read(output: str) -> Reading:
    """The `Reading` of an HTML output (`views.html` is the reader's one parse)."""
    return views.html(output)


def split_cells(text: str) -> list[str]:
    """The cells of one folded text: a run of letters and digits is one (`5^2` is `5` and `2`), a Han or kana
    character one of its own."""
    out, cur = [], []
    for c in text:
        if classes.script_class(c) == classes.CHARACTER:
            if cur:
                out.append("".join(cur))
                cur = []
            out.append(c)
        elif classes.is_word_char(c):
            cur.append(c)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out


def reading_of(page: Reading | str) -> Reading:
    """`page` as a `Reading`: a `Reading` itself, an HTML string read once."""
    return page if isinstance(page, Reading) else read(page)


def with_item_number(out: list[Token], w):
    """Extend a stop window left to include a printed item number (`9`, `12.`, `9B.`, `3a`, `١٢.`) standing
    directly before the stop on the same line/cell (nothing else between, never crossing a block break or
    table cell). Uses `itemmarks.is_item_number` (one home with list markers)."""
    if w.first < 0 or w.last >= len(out) or out[w.first].cell != out[w.last].cell:
        return w
    idx = w.first - 1
    while idx >= 0 and out[idx].cls == SPACE:
        idx -= 1
    if idx < 0 or out[idx].cell != out[w.first].cell:
        return w
    has_closer = False
    if out[idx].cls == SYM and itemmarks.is_number_closer(out[idx].text):
        dot_start = out[idx].start
        idx -= 1
        if idx < 0 or out[idx].end != dot_start:
            return w
        has_closer = True
    text = out[idx].text
    if not has_closer and itemmarks.ends_with_number_closer(text):
        has_closer = True
    if not itemmarks.is_item_number(text):
        return w
    before = out[idx - 1] if idx > 0 else None
    if before is not None and before.cls == SYM and before.text == "(" and before.end == out[idx].start:
        return w  # `(1)` is a written marker, no item number: it stays in the gap
    # Without `.` or `)`, require line/cell start so a bare number (`Date: 12 Place:`) is not a stop.
    at_start = idx == 0 or out[idx - 1].cls in (BREAK, WRAP) or out[idx - 1].cell != out[idx].cell
    if not (has_closer or at_start):
        return w
    return chain.Window(idx, w.last, w.cost, out[idx].start, w.hi)
