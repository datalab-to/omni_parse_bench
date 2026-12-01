"""One runner per test type, and the registry that maps a test's `test_type` to it (`TYPES`).

A test type is the structure a test checks (`present`: the content is found; `order`: found before;
`table_cell`: found in a cell, under its headings). It is a NamedTuple of parameters and a runner, a pure
function of the parameters and one output's view, returning whether the test passed and, if not, why.
HTML test types read a `views.Html`; layout test types read a tuple of `views.Block`s. A test type's
constants (a threshold, a fill ratio) are module constants here, never parameters.
"""
from __future__ import annotations

import collections
import dataclasses
import functools
import html as html_lib
import itertools
import os
import re
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from typing import Any, Literal, NamedTuple

import fuzzysearch
from fuzzysearch.common import group_matches
from fuzzysearch.levenshtein import find_near_matches_levenshtein
from rapidfuzz import fuzz

from omni_parse_bench import (
    markdown, marks, mathspans, normalize, policy, quantity, reader, tables, views,
)
from omni_parse_bench.scorers.unit_tests import hyphenation, quantifiers, regions, schema

# Note: a ratio test (table_cell, or present's first pass) allowing k edits in an n-character string
# passes at ratio 1 - k/n, and rapidfuzz returns exactly that ratio for k substitutions, which in binary lands
# a hair under it.
EPS = 1e-9
TABLE_MIN_RATIO = 0.5
MIN_PLACE_COVER = 0.5
# Note: a block covering exactly half a place has a coverage of 0.5 in exact arithmetic and a hair under or
# over it in floats (areas of boxes that were scaled or summed), so the threshold gets the slack `EPS` gives.
COVER_EPS = 1e-9
# Note: two blocks of equal area in exact arithmetic can differ by a hair in floats ([0.2, 0.15, 0.4, 0.25]
# and [0.2, 0.2, 0.6, 0.25] are both 0.02), so a block must be smaller by more than this to hold the place
# instead of one listed before it. It is relative to the area, so scaled boxes give the same verdict.
AREA_EPS = 1e-9
# Note: a list item or a key-value field is running text for a `text` test; vendors differ in whether they
# give each such line a block of its own, and the test asks only that it isn't a heading or a table.
AS_TEXT = frozenset({"text", "list", "form"})

Box = views.Box
Block = views.Block
Mark = tuple[bool, str]                            # passed, and why not


# --------------------------------------------------------------------------- text


class Text(NamedTuple):
    text: str
    max_diffs: int      # edits allowed, after `normalize.fold` (`normalize.fold_cased` with exact_case)
    place: tuple[Box, ...] = ()     # where it is printed: a box per line, page fractions; () when not pinned
    exact_case: bool = False    # compare with case kept (`normalize.fold_cased`); a `present` content only


class Number(NamedTuple):
    number: str         # as printed, e.g. "1,240.00" or "-4.8%"


class Latex(NamedTuple):
    latex: str          # the equation, as LaTeX


# A piece of content a test compares; its kind says how (`found`).
Arg = Text | Number | Latex


def found(a: Arg, v: views.Html) -> Mark:
    """Whether one piece of content is in the output, compared as its kind says, never by its test type: a
    `Text` within its `max_diffs` edits, after `normalize.fold` on both sides; a `Number` digit for digit
    (`_number_found`); and `Latex` by what it renders, or by its plain text when plain text writes it without
    loss (`_latex_found`).

        present(Present(Text("Total due", max_diffs=1)), views.html("<p>Total due: 40</p>"))
        # -> (True, "")"""
    if isinstance(a, Number):
        # a number claim is a text claim with no budget (row R17)
        return _chain_found(Text(a.number, 0), v)
    if isinstance(a, Latex): return _latex_found(a.latex, v)
    return _chain_found(a, v)


def _blame(gold, out, point: str, k: int) -> str:
    """The `[rule]` code of a chain failure. Finding it re-runs the match once per rule in force, so it is
    computed only when asked for (`OPB_EXPLAIN=1`: the review and explain tools, the test suite); a grade run
    says `[chain]`."""
    from omni_parse_bench import chain
    if os.environ.get("OPB_EXPLAIN") != "1":
        return "chain"
    return ",".join(chain.blame(gold, out, point, k)) or "chain"


def _chain_found(a: Text, v: views.Html) -> Mark:
    """A text claim on the normalizer chain (`chain.py`): Words, or Cased with `exact_case`. A failure
    names the rules whose removal alone would have passed it, as `[word_edges]`, else `[chain]`."""
    from omni_parse_bench import chain
    point = chain.CASED if a.exact_case else chain.WORDS
    gold, out = chain.tokens_of_gold(a.text), chain.tokens_of_output(v.html)
    if chain.match(gold, out, point, a.max_diffs):
        return True, ""
    code = _blame(gold, out, point, a.max_diffs)
    return False, f"[{code}] {a.text[:60]!r} not found within {a.max_diffs} edits at {point}"


class Present(NamedTuple):
    content: Arg
    # `{"blank_after": true}`: the content is a form field's label, and nothing follows it (`blank_after`)
    blank_after: bool = False
    printed: Text | None = None     # the field's printed placeholder (`__/__/____`), allowed once
    stops: tuple[Text, ...] = ()    # every other field label on the page: where a field's region ends
    # `{"absent": true}`: the content is a reading the page does not print, and is not found (`absent`)
    absent: bool = False


def present(t: Present, v: views.Html) -> Mark:
    if t.absent:
        return absent(t, v)
    return blank_after(t, v) if t.blank_after else found(t.content, v)


# --------------------------------------------------------------------------- known-wrong readings

# Note: the loader refuses an absent text (a present test with `{"absent": true}`) shorter than this, so
# that a test names a specific reading (a name with its initial, a whole line). It is a floor, not a
# certificate: an absent test is authored only where the reading is not found in any reading of the page
# (`absent_collisions`).
ABSENT_MIN_CHARS = 20
# Note: an absent text's edit budget is at most this share of its folded length, so that the budget catches a
# near copy without reaching the page's own text; the loader refuses a larger one.
ABSENT_MAX_DIFFS_SHARE = 0.25
# An image in html or markdown: an absent test does not read its description.
_IMAGE = re.compile(rf"<img\b{views._ATTRS}>|{views._MD_IMAGE.pattern}", re.I)


def absent(t: Present, v: views.Html) -> Mark:
    """A present test with `{"absent": true}`: the content, a reading the page does not print, is not in the
    visible output. The test fails exactly where the same test without the setting passes (`found`) on the
    output with its images left out, wherever the output writes it (a duplicate, a table, markdown), within
    its `max_diffs` edits. An image description is not read: a figure's alt may say what it likes. See
    docs/scoring/present-absent.md."""
    ok, _ = found(t.content, _visible(v))
    return _mark(not ok, f"{t.content.text[:60]!r} found, a reading the page does not print")


def _visible(v: views.Html) -> views.Html:
    """The output without its images, so that no view of it holds an image description."""
    return views.html(_IMAGE.sub(" ", v.html)) if _IMAGE.search(v.html) else v


def absent_collisions(readings: Iterable[str], content: Text) -> list[int]:
    """Which readings of a page hold `content` as a present test with `{"absent": true}` finds it: the
    indexes of those in which `found` finds it, each reading a plain text of the page's visible text (a line
    per line or block) in one order and flow a system may write it. An absent test is authored only where
    this is empty for every reading the page admits (docs/scoring/present-absent.md, Building an absent
    test)."""
    pages = ("".join(f"<p>{html_lib.escape(line)}</p>" for line in r.split("\n")) for r in readings)
    return [i for i, page in enumerate(pages) if found(content, views.html(page))[0]]


# --------------------------------------------------------------------------- blank form fields

_PLACEHOLDER = re.compile(r"[\s_.\u00b7\u2026]*")    # what a blank field may show: white space, _ . · …
_TABLE_OPEN, _TABLE_CLOSE = "\u00a7opb-table\u00a7", "\u00a7opb-table-end\u00a7"    # marks round a table
_TABLE_TAG = re.compile(r"<(/?)table\b[^<>]*>", re.I)
_TABLE_MARK = re.compile(f"{_TABLE_OPEN}|{_TABLE_CLOSE}")


def blank_after(t: Present, v: views.Html) -> Mark:
    """Every occurrence of the label `t.content` is followed by nothing but white space and placeholder
    characters, up to the next stop or the end of the page, and has nothing before it (in its paragraph,
    line or cell, when no other stop comes first). A label in a table cell reads the rest of its cell, then
    every cell to its right up to another field's label, then, down its column, the cells below up to
    another field's label (or the table's end, and then the text after the table up to the next stop); and
    the cells to its left, back to another field's label. Passes only when plain `present` passes too. See
    docs/scoring/present-text.md, "Blank fields".

    The page is the text view without image descriptions, nothing for an element that holds nothing (as
    `page_near_empty`); a table is read by `tables.parse`, so a label in one is judged by its cells, not by
    the text that comes after it in reading order."""
    ok, why = found(t.content, v)
    if not ok:
        return False, why
    label = t.content.text
    html = _unmangled(t, v.html)
    flow, spans, loose, chunks = _flow(html)
    reasons: list[str] = []
    copies = 0
    chained = all(parsed for _, _, parsed in spans)
    if chained:    # a page with a table the cell reader cannot parse keeps the plain reading
        # the text outside a table, on the chain's region relation
        copies, reasons = _chain_blank_flat(t, html)
    else:
        for start, region, cut in _regions(t, flow):
            if any(a <= start < b and parsed for a, b, parsed in spans):
                continue    # in a table the cell reader parses: its cells judge it
            copies += 1
            if why := _in_text(label, t, region, cut):
                reasons.append(why)
        for line in re.split(r"[\u2029\n]", loose):
            hay = normalize.fold(line)
            reasons += [why for start, _, _ in _regions(t, hay) if (why := _before(label, t, hay, start))]
    for (_, end, parsed), chunk in zip(spans, chunks, strict=True):
        for n, table in enumerate(tables.parse(chunk) if parsed else ()):
            for rc, text in table.text.items():
                cell = _fold_cell(text)
                for start, region, _cut in _regions(t, cell):
                    copies += 1
                    if rest := _rest(t, region):
                        reasons.append(f"{label[:60]!r} is followed by {rest[:60]!r} in its cell")
                    elif why := _before(label, t, cell, start):
                        reasons.append(why)
                    else:
                        why, at_end = _value_cell(t, table, rc)
                        if why:
                            reasons.append(f"{label[:60]!r} cell's {why}")
                        elif at_end and n == 0 and (why := _after_table(t, flow, end)):
                            reasons.append(f"{label[:60]!r} {why}")
    if not copies:
        return False, f"{label[:60]!r} not found whole, at a word edge, in one paragraph or one table cell"
    if not reasons:
        return True, ""
    return False, "; ".join(reasons[:2]) + (f" (and {len(reasons) - 2} more)" if len(reasons) > 2 else "")


_PLACEHOLDER_SYMS = frozenset("_.\u00b7\u2026")


def _chain_blank_flat(t: Present, html: str) -> tuple[int, list[str]]:
    """The blank-field relation on the chain for the text outside table cells (the cells keep the
    grid reading):
    each copy of the label (a copy at Words, k = 0, token edges; not one inside a longer stop) opens a region
    that runs to the next stop or the next copy of the label, or the end of the text; the region is blank when
    it holds nothing but white space and placeholder symbols, once the printed mask (if the test has one) is
    taken out once; and what comes before the label in its block is blank, or another label or stop. Returns
    the number of copies judged and why each failed."""
    from omni_parse_bench import chain

    out = chain.tokens_of_output(_NOTHING.sub("", html))
    free = policy.locator_rules(policy.SCOPED)  # a locator ends at a token edge: no seam rule
    # 02:58: anchors and locators are LOCATED, not scored: a gold space deleted in one stays free (R4)
    anchored = policy.locator_rules(policy.ANCHORED)

    def copies(text: str) -> list:
        ws = chain.windows(chain.tokens_of_gold(text), out, chain.WORDS, 0, rules=anchored)  # one cell
        return quantifiers.select(ws)

    stops = [w for x in t.stops for w in copies(x.text)]
    every = copies(t.content.text)
    labels = [w for w in every if out[w.first].cell is None]
    labels = [lw for lw in labels if not any(s.lo <= lw.lo and lw.hi <= s.hi and s.hi - s.lo > lw.hi - lw.lo
                                              for s in stops)]
    ends = sorted([s.first for s in stops] + [lw.first for lw in every])
    flat = [i for i, x in enumerate(out) if x.cell is None]
    reasons: list[str] = []
    printed = chain.tokens_of_gold(t.printed.text) if t.printed is not None else None
    label = t.content.text
    for k, lw in enumerate(labels):
        cut = next((e for e in ends if e > lw.last), None)
        region = [x for i, x in enumerate(out) if i > lw.last and (cut is None or i < cut)]
        if printed:
            for w in chain.windows(printed, region, chain.TEXT, 0, rules=free)[:1]:
                keep = {id(x) for x in region[w.first : w.last + 1]}
                region = [x for x in region if id(x) not in keep]
        rest = "".join(x.text for x in region if not _blank_token(x)).strip()
        if rest:
            where = "before the next field" if cut is not None else "to the end of the page"
            reasons.append(f"{label[:60]!r} is followed by {rest[:60]!r} {where}")
            continue
        block = [out[i] for i in flat if out[i].block == out[lw.first].block and i < lw.first]
        prior = "".join(x.text for x in block if not _blank_token(x)).strip()
        if prior and not any(s.last < lw.first and out[s.first].block == out[lw.first].block
                             for s in [*stops, *labels[:k]]):
            reasons.append(f"{label[:60]!r} has {prior[:60]!r} before it")
    return len(labels), reasons


def _blank_token(x) -> bool:
    return x.cls in ("Space", "Break") or (x.cls == "Sym" and x.text in _PLACEHOLDER_SYMS)


def _before(label: str, t: Present, hay: str, start: int) -> str:
    """Why the text before the label that starts at `start` in the folded `hay` (a paragraph, a line or a
    cell) holds a value, or "" when it is blank, or when another field's label comes first (what follows
    that label is its value)."""
    prior = hay[:start]
    if _PLACEHOLDER.fullmatch(prior):
        return ""
    for x in [*t.stops, t.content]:    # an earlier copy of the label is judged by its own region
        if (f := normalize.fold(x.text)) and any(b <= start for _, b in _copies(f, hay, False)):
            return ""
    return f"{label[:60]!r} has {prior.strip()[:60]!r} before it"


def _after_table(t: Present, flow: str, end: int) -> str:
    """Why the text after a label's table, up to the next stop, holds a value (a value written past the
    table), or "" when it is blank."""
    stops = sorted(a for x in [*t.stops, t.content] if (f := normalize.fold(x.text))
                   for a, _ in _copies(f, flow, False))
    cut = next((a for a in stops if a >= end), None)
    if not (rest := _rest(t, _TABLE_MARK.sub("", flow[end:cut]))):
        return ""
    return (f"is followed by {rest[:60]!r} after its table, "
            f"{'before the next field' if cut is not None else 'to the end of the page'}")


def _in_text(label: str, t: Present, region: str, cut: bool) -> str:
    """Why the text region after a label holds a value, or "" when it is blank."""
    if not (rest := _rest(t, _TABLE_MARK.sub("", region))):
        return ""
    return (f"{label[:60]!r} is followed by {rest[:60]!r} "
            f"{'before the next field' if cut else 'to the end of the page'}")


def _flow(html: str) -> tuple[str, list[tuple[int, int, bool]], str, list[str]]:
    """The folded text view of a page for `blank_after`, with a mark round each outermost table, and the
    stretches the tables take in it, each with whether the cell reader parses it (`tables.parse`): one it
    cannot parse (`<td>` outside a `<tr>`) is read as text. Also the text view (not folded) of the page
    without the tables the cell reader parses, and the html of each outermost table."""
    parts, loose, chunks, last, depth, begun, wholes = [], [], [], 0, 0, 0, []
    for m in _TABLE_TAG.finditer(html):
        if m[1]:
            if depth:
                depth -= 1
                if depth == 0:
                    parts += [html[last:m.end()], f"<p>{_TABLE_CLOSE}</p>"]
                    chunks.append(html[begun:m.end()])
                    wholes.append(bool(tables.parse(chunks[-1])))
                    loose += [] if wholes[-1] else [chunks[-1]]
                    last = m.end()
        else:
            if depth == 0:
                parts += [html[last:m.start()], f"<p>{_TABLE_OPEN}</p>"]
                loose.append(html[last:m.start()])
                last = begun = m.start()
            depth += 1
    parts.append(html[last:])
    if depth:
        chunks.append(html[begun:])
        wholes.append(bool(tables.parse(chunks[-1])))
        loose += [] if wholes[-1] else [chunks[-1]]
    else:
        loose.append(html[last:])
    flow = normalize.fold(views.text(_NOTHING.sub("", "".join(parts)), alt=False))
    opens = [m.start() for m in re.finditer(re.escape(_TABLE_OPEN), flow)]
    closes = [m.end() for m in re.finditer(re.escape(_TABLE_CLOSE), flow)]
    closes += [len(flow)] * (len(opens) - len(closes))
    return (flow, [(a, b, ok) for (a, b), ok in zip(zip(opens, closes, strict=True), wholes, strict=True)],
            views.text(_NOTHING.sub("", "".join(loose)), alt=False), chunks)


def _edge(want: str, hay: str, i: int, j: int) -> bool:
    """Whether `hay[i:j]`, a copy of the folded `want`, starts and ends at a word edge and is not cut out of
    a longer number."""
    return not ((_WORD_CHAR.match(want[0]) and i and _WORD_CHAR.match(hay[i - 1]))
                or (_WORD_CHAR.match(want[-1]) and _WORD_CHAR.match(hay[j:j + 1]))
                or _glued(hay, i, j))


def _copies(want: str, hay: str, squeezed: bool) -> list[tuple[int, int]]:
    """The copies of the folded `want` in the folded `hay` at a word edge, as spans of `hay`, or of its
    squeezed text (no spaces) when `squeezed`."""
    kept = [k for k, c in enumerate(hay) if c != " "] if squeezed else None
    w, h = (want.replace(" ", ""), hay.replace(" ", "")) if squeezed else (want, hay)
    out = []
    for m in re.finditer(f"(?={re.escape(w)})", h):
        i, j = m.start(), m.start() + len(w)
        if _edge(want, hay, *_folded_span(i, j, kept)):
            out.append((i, j))
    return out


def _regions(t: Present, hay: str) -> list[tuple[int, str, bool]]:
    """Each occurrence of the label in the folded `hay`: where it starts (in `hay`), the text after it up to
    the next stop or the end (in `hay`, or squeezed when the label is found only with its spaces removed),
    and whether a stop ended it. A copy inside a longer stop (`Name:` in `Last Name:`) is that stop."""
    label = normalize.fold(t.content.text)
    squeezed = not (spans := _copies(label, hay, False))
    if squeezed:
        spans = _copies(label, hay, True)
    kept = [k for k, c in enumerate(hay) if c != " "] if squeezed else None
    w = hay.replace(" ", "") if squeezed else hay
    stops = sorted(s for x in t.stops if (f := normalize.fold(x.text)) for s in _copies(f, hay, squeezed))
    ends = sorted([a for a, _ in stops] + [i for i, _ in spans])    # the next copy of the label ends one too
    out = []
    for i, j in spans:
        if any(a <= i and j <= b and b - a > j - i for a, b in stops):
            continue
        cut = next((a for a in ends if a >= j), None)
        out.append((_folded_span(i, j, kept)[0], w[j:cut], cut is not None))
    return out


def _unmangled(t: Present, html: str) -> str:
    """The html with the printed placeholder that markdown lost to bold (`__/__/____` comes out as
    `<strong>/</strong>/____`, text `//`) written as printed, wherever the converter's own html for it stands,
    so that it is the mask there only: `//` written in html, or beside another label, stays a value."""
    if t.printed is None or "_" not in t.printed.text:
        return html
    inner = re.sub(r"^<p>|</p>$", "", markdown.to_html(t.printed.text).strip())
    return html if inner == t.printed.text else html.replace(inner, html_lib.escape(t.printed.text))


def _rest(t: Present, region: str) -> str:
    """What a field's region shows besides one copy of its printed placeholder and the characters a blank
    shows; "" when it is blank."""
    if t.printed is not None:
        printed = normalize.fold(t.printed.text)
        for mask in (printed, printed.replace(" ", "")):
            if mask.strip() and mask in region:
                region = region.replace(mask, "", 1)
                break
    return "" if _PLACEHOLDER.fullmatch(region) else region.strip()


def _value_cell(t: Present, table: tables.Table, rc: tables.Cell) -> tuple[str, bool]:
    """Why a cell beside the label cell `rc` holds a value ("" when none does), and whether nothing in the
    table comes after the label (no other field's label below it), so that its region goes on past the table.

    Read, besides the rest of the label's own cell: every cell to its right, up to another field's label
    (its whole text is a stop); then, in a table of several columns, the cells below it in its columns, up
    to another field's label (a header-row layout, a label in the last column, a blank cell to the right);
    and the cells to its left, back to another field's label (the value of that field, not this one's). An
    image is a value. Neighbors are read raw (no stand-in)."""
    # another field's label, or another copy of this one, ends a region
    stops = [f for x in [*t.stops, t.content] if (f := normalize.fold(x.text))]
    def is_label(x: tables.Cell) -> bool:
        """Whether the cell's whole text is a field's label."""
        return _fold_cell(table.text[x]) in stops
    def has_label(x: tables.Cell) -> bool:
        """Whether a field's label is written in the cell."""
        hay = _fold_cell(table.text[x])
        return any(_copies(f, hay, False) for f in stops)
    def value(x: tables.Cell | None) -> str:
        """What the cell shows: "" for a blank one or a field's label."""
        if x is None or is_label(x):
            return ""
        return _rest(t, _fold_cell(table.text[x])) or ("an image" if x in table.figures else "")
    rows, cols = table.covers[rc]
    width = len(table.grid[0])
    for r in rows:    # to the left, back to a field's label
        seen = list(dict.fromkeys(x for x in reversed(table.grid[r][:min(cols)]) if x is not None))
        held = [v for x in seen if (v := value(x))]
        if held and not any(has_label(x) for x in seen):
            return f"value cell (left) holds {held[0][:60]!r}", False
    value_cols: set[int] = set(cols)    # the columns the value may be written in, below
    for r in rows:    # to the right, up to a field's label
        for c in range(max(cols) + 1, width):
            if (x := table.grid[r][c]) is None:
                continue
            if is_label(x):
                break
            if v := value(x):
                return f"value cell (right) holds {v[:60]!r}", False
            value_cols.add(c)
    for r in range(max(rows) + 1, len(table.grid)):    # below, down to a field's label in the label's columns
        if any(x is not None and is_label(x) for x in (table.grid[r][c] for c in cols)):
            return "", False
        if width > 1 and (held := [v for x in dict.fromkeys(table.grid[r][c] for c in sorted(value_cols))
                                   if (v := value(x))]):
            return f"value cell (below) holds {held[0][:60]!r}", False
    return "", True


class Order(NamedTuple):
    before: str
    after: str
    max_diffs: int                  # the budget of `before`, and of `after` unless `after_diffs` is given
    after_diffs: int | None = None  # the budget of `after`, when it differs

    @property
    def budgets(self) -> tuple[int, int]:
        return self.max_diffs, self.max_diffs if self.after_diffs is None else self.after_diffs


def order(t: Order, v: views.Html) -> Mark:
    """`before` comes before `after`, found as `contains` finds them: after `fold`, then, if either has
    no exact match there, both again after `squeeze`, whose positions keep the folded text's
    order. An exact match counts only if it is not cut out of a longer number (`_edges_ok`).

    Note: whether to retry does not depend on the budget: with an edit to spend, both can be found in the
    folded text out of order while the squeezed text, which passed with fewer edits, holds them in order."""
    return _chain_order(t, v)


def _chain_order(t: Order, v: views.Html) -> Mark:
    """`before` and `after` are two claims on the chain at Words, each within the test's budget, and some copy
    of `before` ends before some copy of `after` begins (exists over copies, decision 2). A pass that needs a
    copy other than the first of either is marked `[copy]`; a failure names the claim that is missing, or the
    rules whose removal alone would have found it, as `present` does."""
    from omni_parse_bench import chain
    out = chain.tokens_of_output(v.html)
    gold = [chain.tokens_of_gold(x) for x in (t.before, t.after)]
    wins = [chain.windows(g, out, chain.WORDS, d) for g, d in zip(gold, t.budgets, strict=True)]
    for name, w, g, x, d in zip(("before", "after"), wins, gold, (t.before, t.after), t.budgets, strict=True):
        if not w:
            code = _blame(g, out, chain.WORDS, d)
            return False, f"[{code}] {name!r} text {x[:40]!r} not found within {d} edits"
    pairs = [(b, a) for b in wins[0] for a in wins[1] if chain.before(b, a)]
    if not pairs:
        return False, f"[order] {t.before[:34]!r} does not appear before {t.after[:34]!r}"
    first = (min(wins[0], key=lambda w: w.first), min(wins[1], key=lambda w: w.first))
    if chain.before(first[0], first[1]):
        return True, ""
    return True, "[copy] ordered by a copy other than the first"


class Repeat(NamedTuple):
    content: Text | Number      # a `Text` is counted as whole words, a `Number` as `present` finds one
    expected_count: int


def repeat(t: Repeat, v: views.Html) -> Mark:
    """The content appears exactly N times. A `Text` is counted as a whole run of words: a longer word doesn't
    count. When the count is not N, it is counted again with each hyphen a line broke after, on the page or in
    the line, read kept or dropped (`_hyphenated_count`), and N copies there pass too. A `Number` is counted
    as `present` finds one, digit for digit, line by line (`_number_copies`); the hyphen reading does not
    apply to it. Neither counts image descriptions."""
    if isinstance(t.content, Number):
        n = _number_copies(t.content.number, v)
        return _mark(n == t.expected_count, f"{t.content.number!r} appears {n}x, not {t.expected_count}x")
    text = t.content.text
    n = _text_copies(text, v.seen)
    if n == t.expected_count:
        return True, ""
    if _text_copies(text, v.seen, drop_marks=True) == t.expected_count:
        return True, ""  # the page's footnote marks and the spaces they leave are no part of the text
    h = _hyphenated_count(text, v.seen)
    if h == t.expected_count:
        return True, ""
    how = "" if h is None else " (reading line-end hyphens kept or dropped)"
    return False, f"{text[:50]!r} appears {n if h is None else h}x{how}, not {t.expected_count}x"


# Note: scripts written without spaces between words: Han, kana, Hangul, Thai, Lao, Khmer, Myanmar, Tibetan. A
# letter of one beside a match does not glue it, as no space is there to end a word (Hangul is spaced in
# modern Korean, but a copy followed by a particle is still a copy, so it is listed).
_UNSPACED = ("\u0e00-\u0eff\u0f00-\u0fff\u1000-\u109f\u1100-\u11ff\u1780-\u17ff\u19e0-\u19ff"
             "\u2e80-\u2fdf\u3005\u3007\u3021-\u3029\u3038-\u303b\u3041-\u30ff\u3130-\u318f\u31f0-\u31ff"
             "\u3400-\u4dbf\u4e00-\u9fff\ua960-\ua97f\ua9e0-\ua9ff\uaa60-\uaa7f\uac00-\ud7ff\uf900-\ufaff"
             "\uff66-\uff9f\uffa0-\uffdc\U0001b000-\U0001b16f\U00020000-\U0003134f")
_GLUED = rf"(?!(?:[{_UNSPACED}]))[^\W_]"    # a letter or digit that is not of an unspaced script


_RAISED_MARK = re.compile(
    r"(?<=[^\W\d_])(?:[\u2070\u00b9\u00b2\u00b3\u2074-\u2079]+|\\?\(\s*\^\{?\d+\}?\s*\\?\)|\$\s*\^\{?\d+\}?\s*\$)|(?<=[^\W\d_]\})\^\{?\d+\}?|(?<=[^\W\d_]{2})\^\{?\d+\}?(?=\s*(?:\$|\\?\)))"
)


def _unit_before(page: str, at: int) -> bool:
    """Whether the word that ends at `at` is a listed unit (its raised digit is its exponent, not a Mark)."""
    word = re.search(r"[^\W\d_]+$", page[:at].rstrip("}"))
    return bool(word) and word[0] in quantity.UNITS


def _text_copies(text: str, page: str, drop_marks: bool = False) -> int:
    """How many whole-word copies of `text` the page holds, after `normalize.fold` on both: no letter or digit
    glued to either end, unless it is of a script written without spaces (`_UNSPACED`)."""
    folded = normalize.fold(text)
    chars = [c for c in folded if not c.isspace()]
    # 1117 11:47 (a): a cell seam, a paragraph or a line break is a BLANK: two glued letters or digits of
    # the gold meet no blank on the page (`Card</td><td>iac` is no `Cardiac`)
    spaced = [x for x, c in enumerate(folded) if c.isspace()]
    glue_at = {len(re.sub(r"\s", "", folded[:x])) for x in spaced}  # a gold blank sits before this char
    parts = []
    for k, c in enumerate(chars):
        if k:
            strict = k not in glue_at and re.fullmatch(_GLUED, c) and re.fullmatch(_GLUED, chars[k - 1])
            parts.append("" if strict else r"\s*")
        parts.append(re.escape(c))
    pattern = rf"(?<!{_GLUED})" + "".join(parts) + rf"(?!{_GLUED})"
    # 1117 (3): a raised digit run glued after a word (glyph or math form) is a Mark, as `<sup>02</sup>`
    # already is
    page = _RAISED_MARK.sub(lambda m: m[0] if _unit_before(page, m.start()) else "", page)
    return len(re.findall(pattern, normalize.unmarked(page) if drop_marks else normalize.fold(page)))


@functools.lru_cache(maxsize=64)
def _number_lines(html: str, marks: bool = False) -> tuple[str, ...]:
    """The lines a page shows without alt text, for counting numbers: its text view with each block and each
    <br> a line of its own, a footnote marker (`<sup>2</sup>`, `[2]`) and a list's numbers left out, each line
    folded. A line is the unit because a space groups digits ("12 500") and a block break is a space to
    fold. With `marks`, a footnote marker is kept, as `present` reads it (a spaced number)."""
    page = re.sub(r"<br\s*/?>", views.BREAK, re.sub(r"<(/?)ol\b", r"<\1ul", html, flags=re.I), flags=re.I)
    q = views.reading(views.Seq(page), alt=False, marks=marks)
    # case kept: an ISO code is upper case
    return tuple(line if marks else normalize.unmarked_cased(line) for line in q.s.split(views.BREAK))


def _number_copies(text: str, v: views.Html) -> int:
    """How many copies of the number `text` the page holds: the places `_number_found` accepts, each counted
    once (a copy is a match of `_number_pattern` with the gold's sign and, if the gold has one, its percent
    sign), counted line by line (`_number_lines`). Matches never overlap and are bounded by non-digits, so
    12.5 is not a copy inside 12.5.7. A gold of plain or space-grouped digits ("500", "12 500") is also no
    copy where a group of digits continues across a space: 500 is not a copy in "12 500" and neither is 12 (a
    gold of three digits is not preceded by a number of up to three digits and a space, a gold is not followed
    by a space and three digits). `present` is more lenient on both counts."""
    n = number(text)
    assert n is not None, text
    given = _NUMBER.match(text.strip())
    written = given["body"]
    pattern, plain = _number_pattern(written), re.sub(r"\s", " ", written)
    # digits that a further group could continue, and ones that are themselves a group to continue
    grouped = bool(re.fullmatch(r"\d{1,3}(?: \d{3})*", plain))
    starts_group = grouped and bool(re.match(r"\d{3}(?: |$)", plain))
    copies = 0
    gold_currency = bool(given["cur"])  # a gold `$1` counts the qualified copies of itself
    # Note: a gold written with spaces ("12 500") has a place between its groups where a footnote marker could
    # be dropped and join two numbers that `present` reads as two ("12<sup>2</sup> 500"), so it is counted on
    # the lines with their markers kept; a marker after it ("12 500<sup>1</sup>") is still not a group
    for line in _number_lines(v.html, " " in plain):
        line = line.translate(_NUM_CLEAN)
        for m in pattern.finditer(line):
            if ((m["pre"] or "").strip() == "-") != n.negative or not (m["pct"] or not n.percent):
                continue
            if (
                
                    bool(m["pct"]) != n.percent or _unit_follows(line, m.end())
                    or (
                        bool(_CURRENCY_FIRST.match(m[0])) or _currency_around(line, m.start(), m.end())
                    ) != gold_currency
                
            ):
                # 1117 real1 (R17): a bare Number is no copy of a qualified quantity (`$1,500`, `100%`, `100
                # kg`), as `present` finds it
                continue
            if (
                re.match(r"[/\u2044]\d", line[m.end():])
                and not re.search(r"\d[/\u2044]$", line[:m.start()])
            ):
                # 1117 (A): the numerator of a fraction (`(102/635)`) is no copy of the Number; only a glued
                # a/b is a Fraction (`6351 / 409` is Number, Sym, Number)
                continue
            if _glued_to_letters(line, m):
                # fix list (4): digits inside a glued code (`SNUVR220803`) or a glued quantity (`75亿`) are no
                # copy, as the reader's tokens have it
                continue
            if (starts_group and re.search(r"(?<![\w.,])\d{1,3}(?: \d{3})* $", line[:m.start()])
                    or grouped and re.match(r" \d{3}(?!\w)", line[m.end():])):
                continue
            copies += 1
    return copies


def _unit_follows(line: str, at: int) -> bool:
    """Whether a unit or percent sign follows the number that ends at `at` (R17: the number is then no bare
    Number). A unit after a blank that the reader leaves a word (`spaced_end`, spec 2.5:
    `as`, `am`, `pm`; a chain glued to more letters or digits, `428 ml min1`) is no unit (`P < 0.05 as
    compared`)."""
    if not _UNIT_AFTER_CASED.match(line, at):
        return False
    if at < len(line) and line[at] in " \u00a0\u202f\u2009" and reader._spec_spaced_end(line, at) is None:
        word = line[at + 1 : at + 1 + len(_UNIT_AFTER_CASED.match(line, at)[0].strip())]
        # only a lower-case P word the reader leaves a word is no unit (`as`); a unit outside P cut by the
        # identifier guard (`428 ml min1`) still binds (2.5 item 5), an upper-case member of P (`123 ET`)
        # stays one, as the pinned test has it
        return word not in quantity.RESERVED or not word.islower()
    return True


def _glued_to_letters(line: str, m: re.Match) -> bool:
    """Whether the number of the match has a letter glued right before its digits (a code: `SNUVR220803`) or
    right after them (`75亿`)."""
    body_start = m.start() + len(m.group("pre") or "")
    before = line[body_start - 1] if body_start > 0 else ""
    after = line[m.end()] if m.end() < len(line) else ""
    cur = m[0][:1] in "$€£¥" if m[0] else False
    return (bool(before) and before.isalpha() and not cur) or bool(after) and after.isalpha()


_WORD_CHAR = re.compile(r"[^\W_]")


def _hyphenated_count(text: str, page: str) -> int | None:
    """How many copies of `text` the page holds as whole words when each hyphen a line broke after, on the
    page or in `text`, may be read kept or dropped; None when no copy reads such a hyphen (the count is then
    the main one's to give).

    Each copy is counted once, read with or without its hyphen, and copies that overlap are counted as a scan
    from the start takes them, as the main count does: a page that writes the word once whole and once broken
    holds two copies, never three."""
    if not hyphenation.optional(text, page):
        return None
    copies = hyphenation.copies(text, page, lambda s, i: i > 0 and bool(_WORD_CHAR.match(s, i - 1)),
                                lambda s, j: bool(_WORD_CHAR.match(s, j)))
    if not any(c.continued for c in copies):
        return None
    ends: dict[int, int] = {}
    for c in copies:
        ends[c.end] = min(c.first, ends.get(c.end, c.first))
    n, taken = 0, 0
    for first, end in sorted((first, end) for end, first in ends.items()):
        if first >= taken:
            n, taken = n + 1, end
    return n


class PageNearEmpty(NamedTuple):
    max_chars: int


# Note: marks the text view writes for an element that holds nothing: the `$$` of an empty <math>, the
# number of an empty list item, the value of a hidden input.
_NOTHING = re.compile(
    r"<math\b[^<>]*>\s*</math>|<li\b[^<>]*>\s*</li>|<input\b[^<>]*\btype=[\"']?hidden\b[^<>]*>", re.I)


def page_near_empty(t: PageNearEmpty, v: views.Html) -> Mark:
    """A blank page yields at most `max_chars` characters a reader sees outside image alt text: no white
    space, no invisible format character (a zero-width space, a byte-order mark, a soft hyphen), and none of
    the marks the text view writes for an element that holds nothing."""
    n = _characters(v)
    return _mark(n <= t.max_chars, f"{n} non-space characters (limit {t.max_chars})")


def _characters(v: views.Html) -> int:
    """How many characters a reader sees outside image alt text (`page_near_empty` counts them)."""
    seen = views.text(_NOTHING.sub("", v.html), alt=False).replace("\x00", "\ufffd")
    # 03:20/04:41: blanks, controls and invisibles after the reader (a NUL is already U+FFFD, visible)
    return sum(unicodedata.category(c) not in ("Cf", "Cc", "Zs", "Zl", "Zp") for c in re.sub(r"\s", "", seen))


# --------------------------------------------------------------------------- negative tests need an output


def negative(params: Any) -> bool:
    """Whether a test only says what the output must not hold, so that an empty output passes it by writing
    nothing: the rows of `schema` whose gate is `blank` (`present` with `{"absent": true}`,
    `no_excess_repeats`, `layout_absent`). Every other type needs a positive reading (its text, cell, anchor
    or kind) and fails an empty output already."""
    kinds = {Present: "present", NoExcessRepeats: "no_excess_repeats", LayoutAbsent: "layout_absent"}
    name = kinds.get(type(params))
    return name is not None and schema.variant(name, params).gate == schema.BLANK


def silent(view: Any) -> bool:
    """Whether the output holds nothing a reader sees: an html output with no characters outside image alt
    text (`page_near_empty` at 0, so an image alone is silent), a blocks output with no block."""
    return _characters(view) == 0 if isinstance(view, views.Html) else not view


SILENT = ("no output: a test of what the page does not hold passes only an output that writes something, "
          "unless the page is blank (a page_near_empty test)")


def run(test_type: str, params: Any, view: Any, blank: bool = False) -> Mark:
    """One test's verdict on its output's view: its runner's, except that a negative test fails an empty
    output (`SILENT`) unless `blank`, the page's gold holding a `page_near_empty` test. See
    docs/scoring/README.md, "Empty output"."""
    if not blank and negative(params) and silent(view):
        return False, SILENT
    return TYPES[test_type][1](params, view)


# --------------------------------------------------------------------------- closed regions


class Verbatim(NamedTuple):
    start: str | None       # the text the region follows, matched exactly; None: the page start
    end: str | None         # the text that ends it, matched exactly; None: the page end
    content: str | None     # everything the page prints between them; None: nothing
    max_diffs: int          # edits allowed over the whole content; 0 when there is none


# Note: where fold joins a hyphen a line broke after ("self-" then "aware"), a region writes this mark
# instead, so that the hyphen can be read either way: kept ("self-aware") or joined ("selfaware"), never as a
# space. A page's own NUL is read as U+FFFD, as an HTML parser reads it, and the loader refuses one in a
# verbatim test's text, so the mark is only ever a joined hyphen.
_WRAP = "\x00"
# A hyphen after a letter in a folded anchor: where a line breaks after it, fold joins the word
# ("Self-<br>aware" reads "selfaware"), so an exact anchor holding one is not found on a faithful page. The
# loader refuses it.
_WRAPS = re.compile(r"[^\W\d_]-")


def verbatim(t: Verbatim, v: views.Html) -> Mark:
    """The text between `start` and `end` is `content` as a whole, within `max_diffs` edits, for every copy
    of `start` on the page: a closed world, so anything written there that the page does not print fails.
    See docs/scoring/verbatim.md.

    The page is the text view without image descriptions, nothing for an element that holds nothing (as
    `page_near_empty`), folded as a region reads it (`_verbatim_fold`), in the html's order: a table is read
    cell by cell, row by row, and a region runs on across it. An anchor is a copy of its text at a word edge,
    under fold (`_anchors`). Each copy of `start` opens a region that runs to the first copy of `end` after it
    (or to the page end); without a `start`, one region opens at the page start."""
    return _chain_verbatim(t, v)


def _chain_verbatim(t: Verbatim, v: views.Html) -> Mark:
    """The closed region on the chain (`chain.py`): anchors are copies of `start` and `end` at Words, at token
    edges, budget 0; each anchor of `start` pairs with the first copy of `end` after it, and is closed only if
    no other anchor comes between; the region between them equals `content` as a whole at Text, within
    `max_diffs` (a region runs across table cells). For all anchors: every one must be closed and right."""
    from omni_parse_bench import chain
    # K: a page's own NUL is read as U+FFFD, as the text path reads it
    out = chain.tokens_of_output(_NOTHING.sub("", v.html).replace(_WRAP, "\ufffd"))
    free = policy.locator_rules(policy.SCOPED)  # an anchor ends at a token edge: no seam rule
    # 02:58: anchors are LOCATED, not scored: a gold space deleted in one stays free (R4); the content between
    # them is scored
    located = policy.locator_rules(policy.LOCATED)
    literal, folded = getattr(out, "literal", None), getattr(out, "folded", None)
    out = _cut_quantities_at_anchors(out, [a for a in (t.start, t.end) if a])  # spec R20
    if literal is not None:
        out = chain.with_literal(out, literal, folded)

    if t.start is None:
        opens = [(-1, -1)]
    elif not (anchors := _anchor_copies(out, located, t.start, t.end)):
        return False, f"start {t.start[:60]!r} not found whole, at a word edge"
    else:
        opens = [(a.first, a.last) for a in anchors]
    ends = None
    if t.end is not None:
        ends = _anchor_copies(out, located, t.end)
        if not ends:
            return False, f"end {t.end[:60]!r} not found whole, at a word edge"
    gold = _uncompared(chain.tokens_of_gold(t.content or ""))
    anchored = t.start is not None or t.end is not None
    reasons = []
    for k, c in enumerate(regions.pair(t.start, t.end, opens, ends, len(out))):
        if c.stop is None:
            reasons.append(regions.label(k, len(opens), c.why))
            continue
        region = regions.trim(_dots_blank(_marks_as_content(_uncompared(out[c.last + 1:c.stop])), anchored))
        # the page's other reading of its math (v1.5n-R): add-only
        lit = chain.literal_slice(out, c.last + 1, c.stop, gold)
        lit = None if lit is None else regions.trim(
            _dots_blank(_marks_as_content(_uncompared(lit)), anchored))
        if not chain.equal(gold, region, chain.TEXT, t.max_diffs, rules=free) and not (
            lit is not None and chain.equal(gold, lit, chain.TEXT, t.max_diffs, rules=free)
        ):
            have = re.sub(r"\s+", " ", "".join(x.text for x in region)).strip()
            want = re.sub(r"\s+", " ", "".join(x.text for x in gold)).strip()
            shown, wanted = _difference(have, want)
            why = f"{_where(t)} holds {shown} where the gold has {wanted} (max_diffs {t.max_diffs})"
            reasons.append(regions.label(k, len(opens), why))
    return regions.summary(reasons)


def _anchor_copies(out: list, located: Any, text: str, longer: str | None = None) -> list:
    """The copies of the anchor `text` in the output's tokens: windows at Words, token edges, budget 0, under
    the LOCATED rules; not those spaced across a wrapped word, nor (with `longer`) those inside a copy of the
    longer text."""
    from omni_parse_bench import chain
    gold_tokens = chain.tokens_of_gold(text)
    ws = chain.windows(gold_tokens, out, chain.WORDS, 0, rules=located)
    ws = [w for w in ws if not _spaced_across_wrap(gold_tokens, out[w.first : w.last + 1])]
    if longer is not None and len(longer) > len(text):
        outer = chain.windows(chain.tokens_of_gold(longer), out, chain.WORDS, 0, rules=located)
        ws = [w for w in ws if not any(o.first <= w.first and w.last <= o.last for o in outer)]
    return quantifiers.select(ws)


def _cut_quantities_at_anchors(out: list, anchors: list[str]) -> list:
    """Spec R20 (v1.5f): an anchor may cut between a number and its unit (`nm)` after `795 nm`). A quantity
    with a unit is cut into its number, the blank and the unit word where an anchor starts with the unit's
    letters or ends with the number's digits; the content between then reads the number alone."""
    from omni_parse_bench import chain, quantity
    if not any(x.cls == chain.QTY for x in out):
        return out
    folded = [chain.tokens_of_gold(a) for a in anchors]
    texts = ["".join(x.text for x in f) for f in folded]
    res: list = []
    for tok in out:
        if tok.cls != chain.QTY:
            res.append(tok)
            continue
        head, blank, unit = quantity.split_unit(tok.canon)
        if not unit or not tok.text.startswith(head) or len(tok.text) != len(head) + len(blank) + len(unit):
            res.append(tok)
            continue
        if not any(a.startswith(unit) or a.rstrip().endswith(head) for a in texts):
            res.append(tok)
            continue
        e = tok.start + len(head)
        res.append(dataclasses.replace(tok, cls=chain.QTY, text=head, canon=head, end=e))
        if blank:
            res.append(
                dataclasses.replace(
                    tok, cls=chain.SPACE, text=blank, canon=blank, start=e, end=e + len(blank),
                )
            )
        res.append(
            dataclasses.replace(
                tok, cls=chain.WORD, text=unit, canon=unit, start=e + len(blank), end=tok.end, script="",
            )
        )
    return res


def _where(t: Verbatim) -> str:
    return (f"between {t.start[:40]!r} and {t.end[:40]!r}" if t.start is not None and t.end is not None
            else f"after {t.start[:40]!r} to the page end" if t.start is not None
            else f"from the page start to {t.end[:40]!r}" if t.end is not None else "the page")


_BULLETS = frozenset("•‣◦▪▶∙●")


def _dots_blank(tokens: list, anchored: bool = True) -> list:
    """11:40 (space_charged): a stretch whose whole content is dots or ellipses (`…`, `...`, `. . .`, any
    count) is blank: the blank-field rule, apart from the leader law."""
    from omni_parse_bench import chain
    # 1117 12:50: a region with no anchor is the whole page, and a page of only dots is no blank field
    if anchored and tokens and all(
            x.cls in (chain.SPACE, chain.BREAK)
            or (x.cls == chain.SYM and x.text in ".\u2026\u00b7") for x in tokens):
        return []
    return tokens


def _marks_as_content(tokens: list) -> list:
    """A footnote mark in the region is content, as the text view writes it: a word of its own
    (`parsing.<sup>1</sup>` reads `parsing. 1`), a number when it is digits. The chain frees an output-only
    mark at every point, so the region's marks are read as that word, after a blank, before comparing."""
    import dataclasses

    from omni_parse_bench import chain
    out: list = []
    for t in tokens:
        if t.cls == chain.MARK:
            if out and out[-1].cls not in (chain.SPACE, chain.BREAK):
                out.append(dataclasses.replace(t, cls=chain.SPACE, text=" ", canon=" ", markup=frozenset()))
            t = dataclasses.replace(t, cls=chain.QTY if t.text.isdigit() else chain.WORD, canon=t.text)
        out.append(t)
    return out


def _uncompared(tokens: list) -> list:
    """What the region relation leaves out of both the region and the content, as `verbatim` always has: a run
    of underscores that touches no word or number (a line printed to write on) and a bullet glyph before a
    space (a list's mark). A parameter of the relation (`schema.py`, row `verbatim`), applied to the tokens of
    both sides. A footnote mark is not
    touched: it is a kept `Mark` at Text, never equal to a quantity."""
    from omni_parse_bench import chain
    keep: list = []
    n = len(tokens)
    for i, tok in enumerate(tokens):
        if tok.cls == chain.SYM and tok.text == "_":
            j, k = i, i
            while j > 0 and tokens[j - 1].cls == chain.SYM and tokens[j - 1].text == "_":
                j -= 1
            while k + 1 < n and tokens[k + 1].cls == chain.SYM and tokens[k + 1].text == "_":
                k += 1
            before = tokens[j - 1].cls if j > 0 else None
            after = tokens[k + 1].cls if k + 1 < n else None
            if before not in (chain.WORD, chain.QTY) and after not in (chain.WORD, chain.QTY):
                continue
        if tok.cls == chain.SYM and tok.text in _BULLETS and (
                i + 1 == n or tokens[i + 1].cls in (chain.SPACE, chain.BREAK)):
            continue
        if tok.cls in (chain.SPACE, chain.BREAK) and keep and keep[-1].cls in (chain.SPACE, chain.BREAK):
            continue    # a dropped glyph leaves one space, as a run of white space is one
        keep.append(tok)
    return keep


def _spaced_across_wrap(gold: list, window: list) -> bool:
    """Whether an anchor reads a space where the page breaks a word at a line end: the halves of a wrapped
    word are one word (`selfaware`), so a gold with a space at the very place of the wrap (`self aware`) is no
    copy. The place is the count of letters before it, which a copy shares with the gold whatever spaces the
    gold deletes elsewhere (R4); the same halves elsewhere in the text do not matter."""

    def letters(tokens: list) -> int:
        return sum(len(t.canon) for t in tokens if t.cls in (reader.WORD, reader.QTY))

    places = {letters(window[:x]) for x, t in enumerate(window) if t.cls == reader.WRAP}
    if not places:
        return False
    seen = 0
    for t in gold:
        if t.cls == reader.SPACE and seen in places:
            return True
        seen += letters([t])
    return False


def verbatim_anchor_copies(page_text: str, anchor: str) -> int:
    """How many copies of `anchor` the scorer finds in `page_text` (a page's full text, as a gold author holds
    it): a `verbatim` anchor must have exactly one. See docs/scoring/verbatim.md, Building a verbatim test."""
    return len(_anchors(anchor, _verbatim_fold(page_text)))


def _verbatim_fold(s: str) -> str:
    """`normalize.fold`, with two things kept that it would lose: `_WRAP` where it joins a hyphen a line broke
    after, and a run of underscores that touches a letter or a digit on either side ("foo___bar", "token____",
    "____init"), which it would fold as a leader."""
    return normalize._cased(s, line_mark=_WRAP, keep_word_underscores=True).lower()


def _anchors(text: str, page: str, inside: str | None = None) -> list[tuple[int, int]]:
    """The copies of `text` in the region-folded `page` at a word edge (not inside a longer word, not cut out
    of a longer number), as spans of `page`. They are found with every `_WRAP` removed from both, so a hyphen
    a line broke after is joined as fold joins it: one equivalence, with no retry without spaces. A copy
    inside a copy of the longer text `inside` (the start `Table 3` inside the end `Table 3 (continued)`) is
    that text's, not a copy."""
    want = _verbatim_fold(text).replace(_WRAP, "")
    kept = [k for k, c in enumerate(page) if c != _WRAP]
    flat = page.replace(_WRAP, "")
    spans = [(kept[i], kept[j - 1] + 1) for i, j in _copies(want, flat, False)]
    if inside and len(_verbatim_fold(inside).replace(_WRAP, "")) > len(want):
        outer = _anchors(inside, page)
        spans = [(i, j) for i, j in spans if not any(a <= i and j <= b for a, b in outer)]
    return spans


def _difference(got: str, want: str, n: int = 60) -> tuple[str, str]:
    """The two texts as a failure shows them: whole when short, else from a little before where they first
    differ; "nothing" for an empty one."""
    i = next((k for k, (x, y) in enumerate(zip(got, want, strict=False)) if x != y), min(len(got), len(want)))
    a = max(0, i - 20) if max(len(got), len(want)) > n else 0
    def show(s: str) -> str:
        part = s[a:a + n]
        return "nothing" if not s else repr(("…" if a else "") + part + ("…" if a + n < len(s) else ""))
    return show(got), show(want)


# --------------------------------------------------------------------------- repeated text

# A run of this many words written twice is a repeat (`no_excess_repeats`). Measured on the saved public runs
# of 27 systems against the text layers of 1,830 pages: shorter runs catch more phrases a page really prints
# twice (a figure's ticks, a shared clause), longer ones miss a duplicated sentence (docs/scoring/
# no_excess_repeats.md).
REPEAT_RUN = 16


class NoExcessRepeats(NamedTuple):
    content: str    # the page's full text, in any order: what it prints, and how often


# Note: a word is a run of letters, digits and marks; a character of a script written without spaces (Han,
# kana) is a word of its own, so a run of them can repeat as words do.
_SPACELESS = re.compile(r"[぀-ヿ㐀-䶿一-鿿豈-﫿]")
# Scripts written without spaces between words (Thai, Lao, Tibetan, Myanmar, Khmer, kana, Han, Hangul): a gold
# in one has no words to count without a segmenter, so the loader refuses one.
UNSEGMENTED = re.compile("[\u0e00-\u0eff\u0f00-\u0fff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u4dbf"
                         "\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff]")
# Note: math is read by the latex tests, and a page's own repeated symbols (x, i, =) are no loop. A dollar
# span is math only where `mathspans` pairs it as math (never a price); the other delimiters carry their own.
_MATH_DELIMITED = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]", re.S)
# Note: a hyphen between two letters, in the word or at a line end with the line broken after it, joins
# them ("self-aware", "self-<br>aware" and "selfaware" are one word), on the gold and the output alike.
_JOINED = re.compile(r"(?<=[^\W\d_])[-\u2010\u2011]\s*(?=[^\W\d_])")


def no_excess_repeats(t: NoExcessRepeats, v: views.Html) -> Mark:
    """No run of `REPEAT_RUN` words is written twice where the page does not print its words that often: a
    run that appears two or more times fails when each of its words appears more times in the output than in
    the page's full text (`content`). It catches loops and duplicated passages without a list of them, and
    the page's order does not matter, so a gold from a text layer read out of order serves. Reads the text
    view, tables read as text, without image descriptions (as `repeat`), figures but their caption, and math.
    See docs/scoring/no_excess_repeats.md."""
    page = _words(_repeat_text(v.html))
    runs = collections.Counter(tuple(page[i:i + REPEAT_RUN]) for i in range(len(page) - REPEAT_RUN + 1))
    if not (twice := [r for r, n in runs.items() if n >= 2]):
        return True, ""
    gold, got = collections.Counter(_words(t.content)), collections.Counter(page)
    excess = [(r, runs[r]) for r in twice if all(got[w] > gold[w] for w in set(r))]
    if not excess:
        return True, ""
    run, n = max(excess, key=lambda x: (x[1], x[0]))
    w = max(set(run), key=lambda x: (got[x] - gold[x], x))
    return False, (f"{' '.join(run)[:80]!r} appears {n}x, and its words more often than the page prints them "
                   f"(e.g. {w!r} {got[w]}x, the page {gold[w]}x)")


def _words(s: str) -> list[str]:
    """The words of `s` after `normalize.fold`, in order (`_SPACELESS`), a hyphen between two letters joining
    them (`_JOINED`)."""
    out, cur = [], []
    for c in _JOINED.sub("", normalize.fold(_JOINED.sub("", s))):
        if _SPACELESS.match(c):
            if cur:
                out.append("".join(cur))
                cur = []
            out.append(c)
        elif unicodedata.category(c)[0] in "LNM":
            cur.append(c)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out


def _repeat_text(html: str) -> str:
    """The text `no_excess_repeats` reads: the text view, a table's cells as text, without image descriptions,
    without `<math>` and figures but their caption (elements of the parsed html, so a tag in a comment or an
    attribute is text), and without math spans (`\\(..\\)`, `\\[..\\]`,
    and the dollar spans `mathspans` pairs as math)."""
    soup = tables._fresh_soup(html)
    for el in soup.find_all("math"):
        el.decompose()
    for el in soup.find_all("figure"):
        caption = el.find("figcaption")
        el.replace_with(caption.extract() if caption else "")
    s = _MATH_DELIMITED.sub(" ", views.text(str(soup), alt=False))
    for m in reversed(mathspans.find(s)):
        s = s[:m.start] + " " + s[m.end:]
    return s


# --------------------------------------------------------------------------- tables


class TableCell(NamedTuple):
    cell: str
    relations: dict[Literal["up", "down", "left", "right",
                            "top_heading", "left_heading", "right_heading"], str]
    max_diffs: int
    headings: tuple[str, ...] = ()      # the headings over its column, top to bottom
    section: str | None = None          # the section row nearest above it
    row_groups: tuple[str, ...] = ()    # the cells to its left that span its rows, left to right
    # {"empty": true} or {"end": true} on a side: nothing beside it, nothing in that direction
    shapes: dict[Literal["up", "down", "left", "right"], Literal["empty", "end"]] = {}


def table_cell(t: TableCell, v: views.Html) -> Mark:
    """Some table has a cell matching `cell` whose neighbours and headings match `relations`, and
    which sits under `headings`, in `section` and in `row_groups`. With `{"empty": true}` or `{"end": true}`
    on a side, every such cell (every cell that matches `cell` and holds the relations, headings, section and
    row groups, in every table) must have nothing beside it or past it, and must hold nothing but `cell`.

    `headings` must appear in order among the cells over its column, other cells between them
    allowed: a heading written merged, repeated in each column it covers, or once beside empty cells
    (as a printed table shows a merged heading) is over the column (a row whose only text is in its
    first column is a section label, over every column); one cell may hold two headings the gold
    splits over two rows. `section` is the nearest section row above it (a row of one label, or one
    cell across the table; consecutive ones read together), a cell to its left that spans rows, or
    the first cell of its own row (a long label printed on its own line above, written beside
    instead). `row_groups` must appear in order among the cells to its left in its rows, a label
    written once above empty cells covering them. A cell may be one line of a multi-line cell (dates
    written one per line in one cell rather than one per row)."""
    ts = tables.parse(v.html)
    if not ts:
        return False, "no tables found"
    cell = _fold_cell(t.cell)
    thr = _cell_threshold(cell, t.max_diffs)
    expected = {k: _fold_cell(x) for k, x in t.relations.items() if x}
    def is_anchor(table: tables.Table, rc: tables.Cell) -> bool:
        """Whether the cell matches `cell` and holds the test's relations, headings, section, row groups."""
        return (_one_of(cell, table.text[rc], thr, t.cell)
                and not [1 for k, want in expected.items()
                         if _relation(table, rc, k, want, t.max_diffs, t.relations[k], (cell, thr, t.cell))]
                and not _structure(t, table, rc))
    def again(other: tables.Table) -> bool:
        """Whether a table holds a second full anchor candidate: a cell that is the anchor."""
        return not other.hidden and any(is_anchor(other, rc) for rc in other.text)
    reasons: list[str] = []    # why a cell is not the anchor
    held: list[str] = []       # why an anchor has something beside it
    anchors = 0
    for i, table in enumerate(ts):
        if t.shapes and table.hidden:
            continue    # a shape guard reads what the page draws
        for rc in [rc for rc, x in table.text.items() if _one_of(cell, x, thr, t.cell)]:
            failed = [why for k, want in expected.items()
                      if (why := _relation(table, rc, k, want, t.max_diffs, t.relations[k],
                                          (cell, thr, t.cell)))]
            failed += _structure(t, table, rc)
            if failed:
                reasons += failed
                continue
            if not t.shapes:
                return True, ""
            anchors += 1
            # a shape guard says nothing was invented beside the cell, so every such cell must hold it
            if not _one_of(cell, table.text[rc], thr, t.cell, lines=False):
                held.append(f"the cell holds more than {t.cell!r}: {_fold_cell(table.text[rc])!r}")
            held += [why for k, shape in t.shapes.items() if (why := _shape(ts, i, rc, k, shape, again))]
    if anchors and not held:
        return True, ""
    if not (reasons or held):
        return False, f"no cell matching {t.cell!r} in any table"
    return False, f"cells matching {t.cell!r} found, but: {'; '.join(held or reasons)}"


def _latex_found(latex: str, v: views.Html) -> Mark:
    """The equation is in the output's math, compared by what KaTeX renders (`equations`); or, for an
    equation plain text writes without loss (`plain`), its text reading is in the output's text, as a
    text test would find it."""
    from omni_parse_bench import equations

    ok, why = equations.appears(latex, v.html)
    # Note: "3σ" and "α = 0.05" are faithful transcriptions of $3\sigma$ and $\alpha = 0.05$, as a text
    # test already accepts $3\sigma$ for "3σ"; a fraction or a root written as text loses its structure.
    if ok or not plain(latex): return ok, why
    return (True, "") if equations.in_text(latex, v.html) else (False, why)


# LaTeX commands whose rendering plain text writes exactly: letters, operators, relations, spacing.
_PLAIN_COMMANDS = frozenset("""
    alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi varpi
    rho varrho sigma varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma
    Upsilon Phi Psi Omega
    pm mp times cdot div ast star circ bullet le leq ge geq neq ne approx sim simeq equiv propto ll gg
    in notin subset subseteq supset supseteq cup cap infty partial nabla prime degree ldots cdots dots
    to rightarrow leftarrow leftrightarrow Rightarrow Leftarrow mid
    left right big Big bigl bigr Bigl Bigr quad qquad mathrm text textrm operatorname
""".split())
_COMMAND = re.compile(r"\\([A-Za-z]+)")
# A command-free script or symbol: what makes a span mathematics rather than a plain word or number.
_MATH_MARK = re.compile(r"[\\^_=<>+±×·−]")


def plain(latex: str) -> bool:
    """Whether plain text writes the equation without loss: every command is a symbol (`_PLAIN_COMMANDS`),
    its scripts are single characters or braced plain text, and it is more than a bare word or number."""
    # A transpose command inside a superscript has a faithful plain-text T spelling.
    def transpose(m: re.Match) -> str:
        return re.sub(r"\\(?:top|intercal)(?![A-Za-z])", "T", m.group())
    latex = re.sub(r"\^(?:\{[^{}]*\}|\\(?:top|intercal)(?![A-Za-z]))", transpose, latex)
    if any(c not in _PLAIN_COMMANDS for c in _COMMAND.findall(latex)): return False
    if re.search(r"[\^_]\{[^{}]*[\\{^_]", latex): return False
    return bool(_MATH_MARK.search(latex)) and len(normalize.squeeze(f"${latex}$")) >= 2


# --------------------------------------------------------------------------- layout


class LayoutKind(NamedTuple):
    content: Text   # its place says where; its text is shown to a reader, never compared
    kind: str       # one of views.LABELS


def layout_kind(t: LayoutKind, blocks: Sequence[Block]) -> Mark:
    """The block that holds the content's place (`holder`) is labelled `kind`; for `text`, a list or
    form block is text too (`AS_TEXT`)."""
    b = holder(t.content.place, blocks)
    if b is None: return _mark(False, f"no block covers {MIN_PLACE_COVER:.0%} of its place")
    ok = b.label in AS_TEXT if t.kind == "text" else b.label == t.kind
    return _mark(ok, f"its block is labelled {b.label!r}, not {t.kind!r}: {b.text[:60]!r}")


class LayoutAbsent(NamedTuple):
    kinds: tuple[str, ...]  # labels of views.LABELS no block may carry; never "text"


def layout_absent(t: LayoutAbsent, blocks: Sequence[Block]) -> Mark:
    """No block of the output, anywhere on the page, is labelled one of `kinds`. A label is compared as
    written: `AS_TEXT` is not applied (a list block is a list here), and `text` is never a kind, since
    `page_near_empty` reads text. Every other block, its text and its box are ignored. See
    docs/scoring/layout_absent.md."""
    bad = [b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds)]
    if not bad:
        return True, ""
    b = bad[0]
    box = ", ".join(f"{x:.2f}" for x in b.bbox)
    more = f" (and {len(bad) - 1} more)" if len(bad) > 1 else ""
    article = "an" if b.label[0] in "aeiou" else "a"
    return False, f"{article} {b.label} block at [{box}]: {b.text[:60]!r}{more}"


def holder(place: Sequence[Box], blocks: Sequence[Block]) -> Block | None:
    """The smallest block covering at least MIN_PLACE_COVER of the place's area, or None; of blocks of equal
    area (within a relative `AREA_EPS`), the first listed.

    Note: coverage of the place, not IoU, since a vendor's block may rightly be larger than our place (a list
    for an item), and the smallest is the most specific."""
    total = sum(_area(x) for x in place)
    if total <= 0: return None
    held = [b for b in blocks
            if sum(_area(_intersection(x, b.bbox)) for x in place) / total >= MIN_PLACE_COVER - COVER_EPS]
    best = None
    for b in held:
        if best is None or _area(b.bbox) < _area(best.bbox) * (1 - AREA_EPS): best = b
    return best


# --------------------------------------------------------------------------- format


class Format(NamedTuple):
    # Note: before and after are context only, None when the test gives none; the context (before + span +
    # after) is found exactly, so max_diffs is always 0 (a test's args carry it, and the loader refuses more);
    # marks is what every letter or digit of the span must carry (and the ones next to it must not), absent
    # what none of them may.
    before: str | None
    span: str
    after: str | None
    max_diffs: int
    marks: tuple[str, ...]
    absent: tuple[str, ...]


def format_mark(p: Format, v: views.Html) -> Mark:
    """Whether the span carries the marks the page prints on it (`marks`), and not the words around it, or
    none of the marks in `absent`. Reads the output's markup (`marks.read`), never the text view. See
    docs/scoring/format.md."""
    return marks.check(marks.read(v.html), p.before or "", p.span, p.after or "", p.marks, p.absent)


# --------------------------------------------------------------------------- registry

Runner = Callable[[Any, Any], Mark]

TYPES: dict[str, tuple[type, Runner]] = {
    "present": (Present, present),
    "order": (Order, order),
    "repeat": (Repeat, repeat),
    "page_near_empty": (PageNearEmpty, page_near_empty),
    "verbatim": (Verbatim, verbatim),
    "no_excess_repeats": (NoExcessRepeats, no_excess_repeats),
    "table_cell": (TableCell, table_cell),
    "layout_kind": (LayoutKind, layout_kind),
    "layout_absent": (LayoutAbsent, layout_absent),
    "format": (Format, format_mark),
}


# What a test type's parameters must satisfy beyond their types, checked when a test is loaded.
VALID: dict[str, tuple[Callable[[Any], bool], str]] = {
    "present": (lambda t: not isinstance(t.content, Number) or number(t.content.number) is not None,
                "a number must read as one number, e.g. 1,240.00 or -4.8%"),
    "repeat": (lambda t: t.expected_count > 0, "expected_count must be a positive whole number"),
    "page_near_empty": (lambda t: t.max_chars >= 0, "max_chars must be a whole number, 0 or more"),
    "format": (lambda t: t.max_diffs == 0 and marks.letters(t.span) > 0 and bool(t.marks) != bool(t.absent)
               and len(set(t.marks)) == len(t.marks) and len(set(t.absent)) == len(t.absent)
               and not (set(t.marks) | set(t.absent)) - set(marks.KINDS)
               and not {"sup", "sub"} <= set(t.marks)
               and (marks.letters(t.span) >= 3 or marks.letters((t.before or "") + (t.after or "")) > 0),
               "a format test has no edit budget (max_diffs 0), a span with a letter or digit, exactly one "
               "of "
               f"marks and absent, distinct kinds of {marks.KINDS} (a span is not both superscript and "
               "subscript), and a context with a letter or digit when its span has fewer than 3"),
    "layout_kind": (lambda t: bool(t.content.place) and t.kind in views.LABELS,
                    f"its content needs a place, and its kind must be one of {views.LABELS}"),
}


# --------------------------------------------------------------------------- numbers


class Digits(NamedTuple):
    core: str        # digits, and "." as the decimal point
    negative: bool
    percent: bool


_NUMBER = re.compile(
    r"^(?P<open>\()?(?P<sign>[-−–])?(?P<cur>[$€£¥])?"
    r"(?P<body>\d{1,3}(?:[,.\u202f ]\d{3})*(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
    r"(?P<pct>%)?(?P<close>\))?[.,;:]?$")
def _unit_pattern(flags: int = re.I) -> re.Pattern[str]:
    """What may follow a number as its unit: `%` or `‰`, a unit of two letters or more after one space or
    none, any unit of the glued table right after it."""
    units = reader.QTY_SUFFIX
    long_ = sorted((re.escape(u) for u in units if len(u) >= 2 and u != "in"), key=lambda x: -len(x))
    every = sorted((re.escape(u) for u in units), key=lambda x: -len(x))
    # the text is folded (lower case), so the units are read in any case
    return re.compile(rf" ?(?:[%‰]|(?:{'|'.join(long_)})(?!\w))|(?:{'|'.join(every)})(?!\w)", flags)


# a line that keeps its case binds a unit as the reader does: `123 et` is no `123 ET`
_UNIT_AFTER_CASED = _unit_pattern(0)
_CURRENCY_FIRST = re.compile(r"(?:-|\(\s?)?[$€£¥]")
_CODE_BEFORE = re.compile(r"(?<![^\W\d_])([A-Z]{3})\s?$")
_CODE_AFTER = re.compile(r"\s?([A-Z]{3})(?![^\W\d_])")


def _currency_around(line: str, start: int, end: int) -> bool:
    """Whether the number at `line[start:end]` is a quantity of money as the reader reads one: a currency
    symbol before it (`$100`, `-$5`, `₹100`, `$ 100`) or after it (`100€`), an ISO 4217 code before it
    (`USD100`, `USD 100`) or after it (`100USD`, `100 USD`)."""
    before, after = line[:start], line[end:]
    head = before.rstrip()[-1:] if before[-1:] in " \u00a0" else before[-1:]
    if head and unicodedata.category(head) == "Sc":
        return True
    tail = after.lstrip(" \u00a0")[:1] if after[:1] in " \u00a0" else after[:1]
    if tail == "$" and before.count("$") % 2 == 1:
        # 1117 (2): the '$' that closes a math span (`$ (p = 0.03) $`) is no currency sign of the number
        # inside it
        tail = ""
    if tail and unicodedata.category(tail) == "Sc":
        return True
    b, a = _CODE_BEFORE.search(before), _CODE_AFTER.match(after)
    return bool(b and b[1] in quantity.ISO4217) or bool(a and a[1] in quantity.ISO4217)
_NUM_CLEAN = str.maketrans({"\u00a0": " ", "\u202f": " ", "−": "-", "–": "-", "—": "-"})


def number(text: str) -> Digits | None:
    """The number a token writes, or None when it isn't one or its separators are ambiguous.

    The decimal point is the last "." or "," followed by 1-2 digits (or any count after a "."), and
    every other separator is a thousands mark. One separator followed by exactly three digits is a
    thousands mark after a ",", and a decimal point after a "." ("8.455"). One "," followed by one or
    two digits is ambiguous: "16,17" may be two numbers. Parentheses aren't a sign.
    """
    m = _NUMBER.match(text.strip())
    if not m: return None
    core = m["body"].replace(" ", "").replace("\u202f", "")
    seps = [i for i, ch in enumerate(core) if ch in ".,"]
    if len(seps) == 1:
        i = seps[0]
        whole, frac = core[:i], core[i + 1:]
        if core[i] == "," and len(frac) == 3 and whole != "0":
            core = whole + frac
        elif core[i] == "," and len(frac) <= 2:
            return None
        else:
            core = whole + "." + frac
    elif seps:
        last = seps[-1]
        frac, others = core[last + 1:], {core[i] for i in seps[:-1]}
        decimal = core[last] not in others or len(frac) in (1, 2)
        core = re.sub(r"[.,]", "", core[:last]) + "." + frac if decimal else re.sub(r"[.,]", "", core)
    return Digits(core, bool(m["sign"]), bool(m["pct"]))


def _number_pattern(written: str) -> re.Pattern[str]:
    """The number anywhere in a text, its digits and separators as `written` ("1,240" is not in "1240",
    "1 240" nor "1.240"; a space of any width is a space).

    A number starts after anything but a digit or a digit's separator, so "No.12345" holds 12345, and
    ends before anything but a digit or a separator and a digit, so "12.5" is not in "12.5.7" nor
    "12.5,3", but is in "12.5. Next"; a "-" is its sign only after a non-word character, so "E-4065"
    and "COVID-19" are positive."""
    return re.compile(r"(?<!\d)(?<!\d[.,])(?P<pre>(?<!\w)-(?=[\d$€£¥])|\(\s?)?(?:[$€£¥]\s?)?"
                      + re.escape(written.translate(_NUM_CLEAN)) + r"(?![.,]\d)(?P<pct>\s?%)?\)?(?![\d])")


# --------------------------------------------------------------------------- helpers


def _mark(passed: bool, why: str) -> Mark:
    """`why` is kept only when the test fails."""
    return passed, "" if passed else why


def _edits_scan(needle: str, hay: str) -> int:
    """`_edits` by one pass over the whole of `hay`: Hyyrö's bit-parallel form of Myers' algorithm, with the
    transposition term, in its search form (a match may start anywhere in `hay`). One bit per character of
    `needle`."""
    m = len(needle)
    full, top = (1 << m) - 1, 1 << (m - 1)
    peq: dict[str, int] = {}
    for i, c in enumerate(needle):
        peq[c] = peq.get(c, 0) | 1 << i
    vp, vn, d0, prev = full, 0, 0, 0
    score = best = m
    for c in hay:
        eq = peq.get(c, 0)
        tr = (((~d0) & eq) << 1) & prev
        d0 = ((((eq & vp) + vp) ^ vp) | eq | vn | tr) & full
        hp = (vn | ~(d0 | vp)) & full
        hn = d0 & vp
        if hp & top:
            score += 1
        elif hn & top:
            score -= 1
        x = (hp << 1) & full
        vn = x & d0
        vp = ((hn << 1) | ~(x | d0)) & full
        prev = eq
        if score < best:
            best = score
    return best


def _partial(needle: str, hay: str) -> float:
    """How well `needle` matches its best window of `hay`, from 0 to 1.

    Note: rapidfuzz's partial_ratio slides the shorter string over the longer, so when `hay` is the shorter,
    the whole of each is compared instead."""
    return (fuzz.partial_ratio(needle, hay) if len(hay) >= len(needle) else fuzz.ratio(needle, hay)) / 100.0


def _folded_span(i: int, j: int, kept: list[int] | None) -> tuple[int, int]:
    """Span [i, j) of the squeezed text as a span of the folded text; `kept`: its non-space indices."""
    return (i, j) if kept is None else (kept[i], kept[j - 1] + 1)


def _glued(hay: str, i: int, j: int) -> bool:
    """Whether the span hay[i:j] is cut out of a longer number: a leading digit glued to a digit, a sign or
    a separator after a digit, a trailing digit glued to a digit or to a separator before one. A hyphen
    after a letter or digit is a hyphen, not a sign."""
    return j > i and (_cut_before(hay, i) or _cut_after(hay, j))


def _cut_before(hay: str, i: int) -> bool:
    """`_glued`'s leading edge, for a match starting at i."""
    before = hay[i - 1:i]
    return hay[i].isdigit() and bool(before) and (
        before.isdigit()
        or (before in ".," and hay[i - 2:i - 1].isdigit())
        or (before in "-\u2212+" and not hay[i - 2:i - 1].isalnum()))


def _cut_after(hay: str, j: int) -> bool:
    """`_glued`'s trailing edge, for a match ending before j."""
    after = hay[j:j + 1]
    return hay[j - 1].isdigit() and bool(after) and (
        after.isdigit() or (after in ".," and hay[j + 1:j + 2].isdigit()))


def _near(want: str, hay: str, max_diffs: int) -> list:
    """`want`'s matches in `hay` within `max_diffs` edits: every exact copy, and the best matches of each
    run of overlapping ones at each budget from 1 to `max_diffs`, so a larger budget keeps every match a
    smaller one found.

    Note: with an edit to spend, fuzzysearch keeps one match per run of overlapping ones, and a larger budget
    makes longer runs: an exact copy overlapping another match ("a a" in "a a a a"), or a match one budget
    found, would lose its start to a match that spends more edits.
    Note: fuzzysearch picks that one match as the min of a set by (edits, -length); on a tie the pick
    followed set order, i.e. the string hash, so a verdict changed with PYTHONHASHSEED. Every match tied
    for best in its run is kept instead, which no hash order can change."""
    if not max_diffs or not want: return fuzzysearch.find_near_matches(want, hay, max_l_dist=max_diffs)
    found: dict[tuple[int, int], fuzzysearch.Match] = {}
    for k in range(1, max_diffs + 1):
        for run in group_matches(find_near_matches_levenshtein(want, hay, k)):
            best = min((m.dist, m.start - m.end) for m in run)
            for m in run:
                if (m.dist, m.start - m.end) == best: found.setdefault((m.start, m.end), m)
    for i in (m.start() for m in re.finditer(f"(?={re.escape(want)})", hay)):
        found[i, i + len(want)] = fuzzysearch.Match(i, i + len(want), 0, want)
    return sorted(found.values())


def _unglue(want: str, hay: str, folded: str = "", kept: list[int] | None = None) -> str:
    """`hay` with each exact copy of `want` cut out of a longer number (`_glued`) blanked out, so no window of
    a rejected copy matches while a fuzzy match elsewhere still can (`kept`: see `_edges_ok`)."""
    out = list(hay)
    for m in re.finditer(f"(?={re.escape(want)})", hay):
        i = m.start()
        if _glued(folded or hay, *_folded_span(i, i + len(want), kept)):
            out[i:i + len(want)] = "\0" * len(want)
    return "".join(out)


# Note: `_tokens` writes a number as one character from plane 15's private use area. Fold keeps those (it
# drops only the BMP's), so it first replaces any the text holds; `_within` reads a character from
# `_NUMBER_CHAR` up as a number.
_NUMBER_CHAR = "\U000F0000"
_PLANE_15_16 = re.compile("[\U000F0000-\U0010FFFF]")


def _joins_hyphen(c: str) -> bool:
    """Whether a `-` after `c` is a hyphen: `c` is a letter or a digit, other than a character of a script
    written without spaces (Chinese, Japanese, Korean: such a text puts no space before its minus)."""
    cjk = "\u2e80" <= c <= "\u9fff" or "\uac00" <= c <= "\ud7af" or "\uf900" <= c <= "\ufaff"
    return c.isalnum() and not cjk


def _exponent(s: str, i: int) -> bool:
    """Whether the `-` at `s[i]` is the sign of an exponent: `1e-3`, `2.5E-4`."""
    return s[i - 1:i] in ("e", "E") and s[i - 2:i - 1].isdigit()


def _operator(s: str, i: int) -> bool:
    """Whether the `+` or `±` at `s[i]` stands between two values (`6% ± 2%`, `1 +2`), not before a number."""
    return s[i] != "-" and _after_value(s, i)


def _after_value(s: str, i: int) -> bool:
    """Whether a value (a digit, `%` or `)`) comes before `s[i]`, white space apart."""
    before = s[:i].rstrip()[-1:]
    return before.isdigit() or before in ("%", ")")


def _unit_signed(s: str) -> set[str]:
    """The signed numbers of the folded `s` written after a letter and a space (`dm -3`, `kg -1`): a text that
    does not space the minus (`dm-3`) holds the same number."""
    return {"".join(s[a:b].split()) for a, b, number in _number_pieces(s, spaced=True)
            if number and s[a] == "-" and s[a - 1:a] == " " and s[a - 2:a - 1].isalpha()}


def _hyphened(s: str) -> set[str]:
    """The numbers of the folded `s` that have a hyphen directly before them (`A-12`, `kg-1`): spaced, as in
    `kg -1`, that hyphen reads as a sign, and a text that spaces it is not holding a different number."""
    after = [("".join(s[a:b].split()), s[a - 1:a] == "-") for a, b, number in _number_pieces(s)
             if number and s[a] != "-"]
    bare = {n for n, hyphen in after if not hyphen}
    return {n for n, hyphen in after if hyphen and n not in bare}


# What may stand before the leading point of `.5`: white space, a bracket, an operator or a sign.
_BEFORE_POINT = frozenset(" \t\n\xa0([{<>=:;|/±+-")


def _exponent_of(s: str, nums: list[list[int]], pos: int, end: int) -> bool:
    """Whether the digits `s[pos:end]` are the exponent of the number `nums[-1]`: an `e` or `E`, then an
    optional sign, joins them to it (`1e-3`, `2.5E+4`, `6.02e23`). A letter glued before or after (`x1e3`,
    `1e3m`) does not split it, as a letter beside a number never does."""
    if not nums:
        return False
    mark = pos - 1 - (s[pos - 1:pos] in ("-", "+"))
    return nums[-1][1] == mark and s[mark:mark + 1] in ("e", "E")


def _number_pieces(s: str, spaced: bool = False) -> list[tuple[int, int, bool]]:
    """`s` as spans (start, end, is_number) that tile it. A number is digit runs (`str.isdigit`) joined by a
    single `.` between digits, or by a single `,` before exactly three digits (`1.2`, `1,240`, `12.05.2021`;
    a comma before one, two or four digits is a list comma: `0.39, 1.56`, `1,2`, `7,2016`): its separators
    are part of it, so a `,` for a `.` is another number, as is `1000` for `1,000`. A leading `.` (`.5`)
    after white space, a bracket or an operator is part of it, and so is its sign: a `-`, `+` or `±`
    directly before it (`-5`, `+1.55`, `x = -5`, `(-5)`, `3 -5`) unless a letter or a digit comes before the
    sign, so `A-12`, `2026-11-26` and `1-2` hold a hyphen (as `_number_pattern` reads one), and `1e-3` has
    the exponent's sign. A `-` before a number after white space, as in `3 -5`, is a sign; `3 - 5` has none.
    A `- `, `+ ` or `± ` with a space is a sign too when `spaced` and no value comes before it (a table cell
    `\u2212 0.756`, `to \u2212 23.4`; a page that starts a list item `- 12` is not a negative number). A
    number in scientific notation is one number, its exponent included (`_exponent_of`)."""
    nums: list[list[int]] = []
    pos = 0
    for digits, run in itertools.groupby(s, str.isdigit):
        end = pos + len(list(run))
        if digits:
            sep = s[pos - 1] if nums and nums[-1][1] == pos - 1 else ""
            if sep == "." or sep == "," and end - pos == 3 or _exponent_of(s, nums, pos, end):
                nums[-1][1] = end
            else:
                nums.append([pos, end])
        pos = end
    spans: list[tuple[int, int, bool]] = []
    last = 0
    for a, b in nums:
        if s[a - 1:a] == "." and a > last and (a == 1 or s[a - 2] in _BEFORE_POINT):
            a -= 1
        # the sign stands before a currency symbol too (`-$1,234`), which then belongs to the number
        p = a - 1 if a - 1 > last and unicodedata.category(s[a - 1]) == "Sc" else a
        if s[p - 1:p] in ("-", "+", "±") and p - 1 >= last and not _operator(s, p - 1) and (
                not _joins_hyphen(s[p - 2:p - 1]) or _exponent(s, p - 1)):
            a = p - 1
        elif (spaced and s[a - 1:a] == " " and s[a - 2:a - 1] in ("-", "+", "±") and a - 2 >= last
              and not _after_value(s, a - 2)):
            a -= 2
        if a > last:
            spans.append((last, a, False))
        spans.append((a, b, True))
        last = b
    if last < len(s):
        spans.append((last, len(s), False))
    return spans


def _encode(want: str, hay: str, copies: int = 1) -> tuple[str, str, list[int]] | None:
    """`want` and `hay` with each number (`_number_pieces`) made `copies` characters, all alike: a private-use
    code point of its own for each distinct number of `want`, and one shared by every number of `hay` that
    `want` lacks (no edit may touch a number, so those never need telling apart). With them, the index in
    `hay` of what each character of the encoded `hay` stands for. None when a number of `want` is missing
    from `hay`, which no stretch can then match."""
    codes: dict[str, str] = {}
    hyphened = _hyphened(want)
    unit_signed = _unit_signed(want)

    def encode(s: str, gold: bool) -> tuple[str, list[int]]:
        s = _PLANE_15_16.sub("\ufffd", s)
        out, index = [], []
        for a, b, number in _number_pieces(s):
            if number:
                key = "".join(s[a:b].split())
                if not gold and s[a] == "-" and s[a + 1:b] in hyphened and key not in codes:
                    out.append("-")           # a spaced hyphen in front of a number the gold hyphenates
                    index.append(a)
                    a += 1
                    key = "".join(s[a:b].split())
                elif (not gold and s[a - 1:a] == "-" and s[a - 2:a - 1].isalpha() and "-" + key in unit_signed
                      and out and out[-1][-1:] == "-" and index[-1] == a - 1):
                    out[-1] = out[-1][:-1]    # a hyphen in front of a number the gold writes with a minus
                    index.pop()
                    key = "-" + key
                elif (not gold and s[a - 1:a] == " " and s[a - 2:a - 1] in ("-", "+", "±")
                      and s[a - 2] + key in codes and out and out[-1][-2:] == s[a - 2:a]
                      and index[-1] == a - 1):
                    key = s[a - 2] + key      # a spaced sign in front of a number the gold writes with one
                    out[-1] = out[-1][:-2]
                    del index[-2:]
                key = "".join(key.split())
                if gold:
                    codes.setdefault(key, chr(ord(_NUMBER_CHAR) + 1 + len(codes)))
                out.append(codes.get(key, _NUMBER_CHAR) * copies)
                index += [a] * copies
            else:
                out.append(s[a:b])
                index += range(a, b)
        return "".join(out), index

    want, _ = encode(want, True)
    hay, index = encode(hay, False)
    return None if any(c not in hay for c in codes.values()) else (want, hay, index)


def _tokens(want: str, hay: str) -> tuple[str, str] | None:
    """`want` and `hay` with each number one character (`_encode`), or None."""
    encoded = _encode(want, hay)
    return None if encoded is None else encoded[:2]


def _numbers_kept(needle: str, text: str, max_diffs: int, fold_page: Callable[[str], str] = normalize.fold,
                  fold_needle: Callable[[str], str] = normalize.fold) -> bool:
    """Whether some stretch of the folded `text` is within `max_diffs` edits of the folded `needle` with every
    number (a maximal run of digits) kept whole and exact: as `_contains` counts edits, but an edit that
    changes, adds or drops a number costs more than the budget (`_within`). Tried on the folded strings,
    then on the squeezed ones, squeezed after the numbers are made one character each, so a squeeze never
    joins two numbers. An exact copy cut out of a longer number, in either, is blanked out first (`_unglue`),
    as `_contains` does, so the rule and `_contains` never pass on two different stretches of one glued
    copy and one other."""
    want, hay = fold_needle(needle), fold_page(text)
    if not want.replace(" ", ""):
        return False
    encoded = _tokens(want, _unglued_both(want, hay))
    if encoded is None:
        return False
    want, hay = encoded
    return (_within(want, hay, max_diffs)
            or _within(want.replace(" ", ""), hay.replace(" ", ""), max_diffs))


def _unglued_both(want: str, hay: str) -> str:
    """`hay` with each exact copy of `want` cut out of a longer number blanked out, in it and in its squeezed
    form (`_unglue`), the squeezed copies blanked at their places in `hay`."""
    kept = [i for i, c in enumerate(hay) if c != " "]
    blanked = list(_unglue(want, hay))
    for i, c in enumerate(_unglue(want.replace(" ", ""), hay.replace(" ", ""), hay, kept)):
        if c == "\0":
            blanked[kept[i]] = "\0"
    return "".join(blanked)


def _within(want: str, hay: str, k: int) -> bool:
    """Whether at most k edits turn `want` into some stretch of `hay`, both encoded by `_tokens`. An edit is
    a character substituted, inserted or deleted, or two adjacent ones swapped (as `_edits` counts), and
    costs 1, except one that touches a number character, which costs k + 1; a number matched to the same
    number costs 0. A stretch starts and ends anywhere in `hay`, so never inside a number (one character).

    Note: a dynamic program over `hay` one column at a time, each column a list of the costs of matching each
    prefix of `want` ending there, cut after its last row within k (Ukkonen's cutoff): a row beyond holds
    more than k, and a cost above k is stored as k + 1. Time O(len(hay) * rows within k); memory
    O(len(want))."""
    over = k + 1

    def number(c: str) -> bool:
        return c >= _NUMBER_CHAR

    drop = [over if number(c) else 1 for c in want]
    col = [0]
    for d in drop:      # the empty stretch: every character of `want` deleted
        if col[-1] + d > k:
            break
        col.append(col[-1] + d)
    if len(col) > len(want):
        return True
    before: list[int] = []
    for j, h in enumerate(hay):
        add = over if number(h) else 1
        last = max(len(col), len(before) + 1)     # no row from here on can come within k from a column before
        cur = [0]
        for i in range(1, len(want) + 1):
            g = want[i - 1]
            best = cur[i - 1] + drop[i - 1]
            if i - 1 < len(col):
                best = min(best, col[i - 1] + (0 if g == h else over if number(g) or number(h) else 1))
            if i < len(col):
                best = min(best, col[i] + add)
            if (i >= 2 and i - 2 < len(before) and g == hay[j - 1] and want[i - 2] == h and g != h
                    and not number(g) and not number(h)):
                best = min(best, before[i - 2] + 1)
            if best > k and i >= last:
                break
            cur.append(min(best, over))
        while cur[-1] > k:
            cur.pop()
        if len(cur) > len(want):
            return True
        before, col = col, cur
    return False


def _fold_cell(s: str) -> str:
    return normalize.fold(s)


def _numbers_of(s: str) -> list[str]:
    """The numbers of a folded string, signs included (`_number_pieces`), in order."""
    return ["".join(s[a:b].split()) for a, b, number in _number_pieces(s, spaced=True) if number]


class _Threshold(float):
    """A cell's ratio threshold that also carries its edit budget `k` (the test's max_diffs), which the chain
    reads: the ratio and its floor are the folded-string reading only."""

    k: int = 0


def _cell_threshold(cell: str, max_diffs: int) -> float:
    thr = _Threshold(max(TABLE_MIN_RATIO, 1.0 - max_diffs / max(1, len(cell))))
    thr.k = max_diffs
    return thr


_TRAILING_NOTE = re.compile(r"<sup>\s*[A-Za-z*†‡§¶#]{1,3}\s*</sup>\s*$", re.I)
_BR = re.compile(r"<br\s*/?>", re.I)


def _chain_cell(want: str, got: str, k: int, markup: str = "") -> bool:
    """Spec §9.3 (N1): the cell text `got` is the gold `want` as a whole within `k` edits at Words, read
    through the chain and its shared laws (quantity roles, units, exponents, signs, enclosed glyphs), not by
    the ratio on the fold. The verdict is a pure function of the three strings, so
    one table's many comparisons (each cell against the anchor, each neighbour, each section run) are computed
    once per distinct pair."""
    return _chain_cell_cached(want, got, k, markup)


@functools.lru_cache(maxsize=65536)
def _chain_cell_cached(want: str, got: str, k: int, markup: str = "") -> bool:
    from omni_parse_bench import chain

    if markup and "<math" in markup:
        # 1117 (6): a cell's MathML is read as the cell text view reads it (`$\\pm$`), also beside a <br/>
        markup = views._MATH.sub(views._math, markup)
    page = f"<div>{markup}</div>" if markup else f"<p>{html_lib.escape(got, quote=False)}</p>"
    gold = chain.tokens_of_gold(want, in_cell=True)
    if chain.equal(gold, chain.tokens_of_output(page, in_cell=True), chain.WORDS, k):
        return True
    # a footnote letter or symbol written as the cell's last superscript is not content (`2023<sup>a</sup>`),
    # as present's window leaves it
    bare = _TRAILING_NOTE.sub("", markup) if markup else markup
    return (
        bare != markup
        and chain.equal(gold, chain.tokens_of_output(f"<div>{bare}</div>", in_cell=True), chain.WORDS, k)
    )


_UNIT_SPACE = re.compile(r"(?<=\d) (?=[%\u2030\u00b0$\u20ac\u00a3\u00a5])|(?<=[$\u20ac\u00a3\u00a5]) (?=\d)")
_SPACED_WORD = re.compile(r"(?<=\d) ([^\W\d_]+)(?![^\W_])")
_UNITS_FOLDED = None


def _unit_spaces_gone(cell: str) -> str:
    """The cell without the space between a number and a listed unit, `%` or currency sign (spec R19, E4b); a
    space before any other word stays (`5 cats` is not `5cats`)."""
    global _UNITS_FOLDED
    if _UNITS_FOLDED is None:
        from omni_parse_bench import quantity

        _UNITS_FOLDED = frozenset(u.lower() for u in quantity.UNITS)
    cell = _UNIT_SPACE.sub("", cell)
    return _SPACED_WORD.sub(lambda m: m[1] if m[1].lower() in _UNITS_FOLDED else m[0], cell)


def _cell_ratio(a: str, b: str) -> float:
    """How alike two folded cells are, also with their spaces removed ("1: 1" and "1:1")."""
    # spec E4b: a space the cell gains or loses is an edit of the whole cell, except the one between a
    # number and its unit, percent or currency sign (R19), which is free
    a2, b2 = _unit_spaces_gone(a), _unit_spaces_gone(b)
    return max(fuzz.ratio(a, b), fuzz.ratio(a2, b2)) / 100.0


def _relation(table: tables.Table, rc: tables.Cell, kind: str, want: str, max_diffs: int,
              raw: str = "", anchor: tuple[str, float, str] | None = None) -> str:
    """Why the cell at `rc` fails one relation, or "" when it holds. `raw` is the gold as written, for the
    hyphen fallback (`_hyphenated_cell`). `anchor` is the test's folded cell, its threshold and its raw text:
    a neighbour is read by lines as the cell was matched (`_neighbour_ok`)."""
    thr = _cell_threshold(want, max_diffs)
    if kind.endswith("_heading"):
        walk = {"top_heading": "up", "left_heading": "left", "right_heading": "right"}
        cells = tables.heading(table, rc, walk[kind])
    else:
        # Note: an empty neighbour stands for the value written over it, above for left and right,
        # beside for up and down: a value over empty cells spans them.
        over = "up" if kind in ("left", "right") else "left"
        cells = {_stand_in(table, c, over) for c in getattr(table, kind)[rc]}
    texts = [_fold_cell(table.text[c]) for c in cells]
    # Note: the numbers of a neighbor or heading are exact too (`_one_of`). A neighbour may match by one of
    # its lines (`<br>`), aligned with the line the cell matched by (`_neighbour_ok`); a heading is read
    # whole.
    if kind.endswith("_heading") or anchor is None:
        if any(_one_of(want, table.text[c], thr, raw, lines=False) for c in cells):
            return ""
    elif any(_neighbour_ok(want, table.text[c], thr, raw, kind, table.text[rc], *anchor) for c in cells):
        return ""
    if not texts:
        return f"no {kind} cell"
    best = max(texts, key=lambda x: _cell_ratio(want, x))
    if _cell_ratio(want, best) >= thr - EPS:
        return f"{kind} {best!r} has other numbers than {want!r}"
    return f"{kind} {best!r} doesn't match {want!r} ({_cell_ratio(want, best):.2f})"


def _neighbour_ok(want: str, got: str, thr: float, raw: str, kind: str, cell_got: str, cell: str,
                  cell_thr: float, cell_raw: str) -> bool:
    """Whether the neighbour text `got`, on side `kind` of the cell holding `cell_got` (which matches the
    test's `cell` whole or by some of its lines), matches `want`. The neighbour matches whole. Beyond that it
    matches by a line, blank lines left out.

    Beside (`left`, `right`): any line when the cell matched whole or is one line; when it matched by line
    i of several, line i of a neighbour of as many lines, else (a neighbour of other length) line 0 for
    i = 0 and nothing for i > 0. So `A<br>B` beside `5<br>50` reads `A` with `5` and `B` with `50`, and
    `5 50` joined by a space is one line. Above and below (`up`, `down`): the lines that touch, the last
    line of the cell and the first of the neighbour below it, the first line of the cell and the last of
    the neighbour above it."""
    if _one_of(want, got, thr, raw, lines=False):
        return True
    cell_lines = [x for x in cell_got.split("\n") if x.strip()]
    lines = [x for x in got.split("\n") if x.strip()]
    if not lines:
        return False
    whole = len(cell_lines) <= 1 or _one_of(cell, cell_got, cell_thr, cell_raw, lines=False)
    if kind in ("up", "down"):
        edge = 0 if kind == "down" else -1      # the neighbour's line that touches the cell
        if not whole:
            mine = len(cell_lines) - 1 if kind == "down" else 0     # the cell's line that touches it
            if not _one_of(cell, cell_lines[mine], cell_thr, cell_raw, lines=False):
                return False
        return _one_of(want, lines[edge], thr, raw, lines=False)
    if whole:
        return _one_of(want, got, thr, raw)
    for i, x in enumerate(cell_lines):
        if _one_of(cell, x, cell_thr, cell_raw, lines=False):
            j = i if len(lines) == len(cell_lines) else 0 if i == 0 else None
            if j is not None and _one_of(want, lines[j], thr, raw, lines=False):
                return True
    return False


def _blank(table: tables.Table, c: tables.Cell | None) -> bool:
    """Whether a slot shows nothing: no cell (a short row's missing `<td>`), or a cell with no figure whose
    folded text is empty (`&nbsp;`, `<br>`, invisible characters and leaders fold away). An image draws
    something, with an alt text or without."""
    return c is None or (c not in table.figures and not _fold_cell(table.text[c]).strip())


def _slots(table: tables.Table, rc: tables.Cell, kind: str) -> list[tables.Cell | None] | None:
    """The cells (None for a short row's missing one) in the slots touching one side of the cell at `rc`, read
    raw; None when that side is past the table's edge."""
    rows, cols = table.covers[rc]
    dr, dc = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}[kind]
    r0, c0 = (min(rows) if dr < 0 else max(rows)) + dr, (min(cols) if dc < 0 else max(cols)) + dc
    slots = [(r0, c) for c in cols] if dr else [(r, c0) for r in rows]
    if not all(0 <= r < len(table.grid) and 0 <= c < len(table.grid[0]) for r, c in slots):
        return None
    return [table.grid[r][c] for r, c in slots]


def _shape(ts: tuple[tables.Table, ...], i: int, rc: tables.Cell, kind: str, shape: str,
           again: Callable[[tables.Table], bool] = lambda _: False) -> str:
    """Why the cell at `rc` of table `ts[i]` fails `{"empty": true}` or `{"end": true}` on one side, or ""
    when it holds.

    `empty`: every slot touching that side of the cell is blank, read raw (no stand-in, unlike a text arg:
    a copy of the value above or beside must not pass); a missing trailing cell counts as blank, the table's
    edge does not (`no right cell`). `end`: no cell in any row below (any column to the right, ...) has
    text, in the table or in a table that continues it (`_continues`)."""
    table = ts[i]
    rows, cols = table.covers[rc]
    dr, dc = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}[kind]
    height, width = len(table.grid), len(table.grid[0])
    if shape == "empty":
        if (slots := _slots(table, rc, kind)) is None:
            return f"no {kind} cell"
        for x in slots:
            if not _blank(table, x):
                return f"{kind} {_fold_cell(table.text[x]) or 'an image'!r} isn't empty"
        return ""
    if dr:
        lines = range(max(rows) + 1, height) if dr > 0 else range(min(rows) - 1, -1, -1)
        found = [(r, [x for x in dict.fromkeys(table.grid[r]) if not _blank(table, x)]) for r in lines]
        word = "row"
    else:
        lines = range(max(cols) + 1, width) if dc > 0 else range(min(cols) - 1, -1, -1)
        found = [(c, [x for x in dict.fromkeys(row[c] for row in table.grid) if not _blank(table, x)])
                 for c in lines]
        word = "column"
    for n, cells in found:
        if cells:
            held = ", ".join(repr(_fold_cell(table.text[x]) or "an image") for x in cells[:3])
            return f"{kind}: {word} {n + 1} holds {held}{', ...' if len(cells) > 3 else ''}"
    for other in _continuations(ts, i, kind, again):
        for row in other.grid:
            if cells := [x for x in dict.fromkeys(row) if not _blank(other, x)]:
                held = ", ".join(repr(_fold_cell(other.text[x]) or "an image") for x in cells[:3])
                return f"{kind}: a table continuing this one holds {held}{', ...' if len(cells) > 3 else ''}"
    return ""


def _continuations(ts: tuple[tables.Table, ...], i: int, kind: str,
                   again: Callable[[tables.Table], bool]) -> list[tables.Table]:
    """The tables that go on from `ts[i]` past the side `kind`: a table written right after it
    (`Table.follower`) that has as many columns (`down`) or rows (`right`) and no heading, and does not hold
    the anchor again (then it is a copy, judged as the anchor's table is). One written right before it, with
    this table as the continuation, serves `up` and `left`. A continuation may be continued."""
    out: list[tables.Table] = []
    if kind in ("down", "right"):
        cur = ts[i]
        while cur.follower is not None and _goes_on(cur, nxt := ts[cur.follower], kind) and not again(nxt):
            out.append(nxt)
            cur = nxt
    else:
        before = {t.follower: k for k, t in enumerate(ts) if t.follower is not None}
        cur, k = ts[i], i
        while ((j := before.get(k)) is not None and _goes_on(ts[j], cur, "down" if kind == "up" else "right")
               and not again(ts[j])):
            out.append(ts[j])
            cur, k = ts[j], j
    return out


def _goes_on(a: tables.Table, b: tables.Table, kind: str) -> bool:
    """Whether `b`, written right after `a`, goes on from it below (`down`, as many columns) or to its right
    (as many rows), with no heading of its own. A table that prints its header again is not told from a
    second table of the same shape, so it is read as one."""
    same = len(a.grid[0]) == len(b.grid[0]) if kind == "down" else len(a.grid) == len(b.grid)
    return same and not b.column_headed


def _one_of(want: str, got: str, thr: float, raw: str = "", lines: bool = True) -> bool:
    """Whether cell text `got`, or one of its lines (unless `lines` is False), matches the folded `want`; or,
    given `raw` (the gold as written), is it with a hyphen a line broke after read kept or dropped
    (`_hyphenated_cell`, the folded-string reading; the chain's wrap law alone decides)."""
    parts = [x for x in {got, *(got.split("\n") if lines else ())} if x.strip()]
    # a line-broken hyphen is read by the chain's signed wrap law only (v1.5j/l), as `present` reads it:
    # no fallback of its own
    k = getattr(thr, "k", 0)
    # a cell with <sup>/<sub>/<br> is read with its markup, as present reads a paragraph
    markup = getattr(got, "html", "")
    if markup:
        pieces = [markup, *(_BR.split(markup) if lines else ())]   # a line (<br>) is a reading of its own
        return any(
            _chain_cell(raw or want, got, k, h) for h in dict.fromkeys(pieces) if _BR.sub("", h).strip()
        )
    return any(_chain_cell(raw or want, f, k) for f in parts)


def _in_order(want: Sequence[str], got: Sequence[str], max_diffs: int) -> bool:
    """Whether `want` appears in `got` in order, others between allowed; one cell of `got` may hold
    several consecutive items of `want` joined. A cell may also match through the hyphen fallback, but only
    when the plain reading fails: a cell that takes several items through a broken hyphen must not leave an
    item to a later cell that the plain reading would have matched."""
    return _greedy(want, got, max_diffs, False) or _greedy(want, got, max_diffs, True)


def _greedy(want: Sequence[str], got: Sequence[str], max_diffs: int, wrapped: bool) -> bool:
    i = 0
    for g in got:
        for n in range(len(want) - i, 0, -1):
            raw = " ".join(want[i:i + n])
            joined = _fold_cell(raw)
            if _one_of(joined, g, _cell_threshold(joined, max_diffs), raw if wrapped else ""):
                i += n
                break
    return i == len(want)


def _structure(t: TableCell, table: tables.Table, rc: tables.Cell) -> list[str]:
    """Why the cell at `rc` isn't under `headings`, in `section` or in `row_groups`."""
    if not (t.headings or t.section or t.row_groups): return []
    out = []
    over = [table.text[c] for c in tables.above(table, rc)]
    left = [table.text[c] for c in tables.beside(table, rc)]
    if t.headings and not _in_order(t.headings, over, t.max_diffs):
        out.append(f"not under the headings {' > '.join(t.headings)!r}")
    if t.row_groups and not _in_order(t.row_groups, left, t.max_diffs):
        out.append(f"not in the row groups {' > '.join(t.row_groups)!r}")
    if t.section:
        want = _fold_cell(t.section)
        thr = _cell_threshold(want, t.max_diffs)
        run = tables.section(table, rc)
        # Note: a row that writes the test's section in every cell is that section row written without a
        # merge, in a second reading (the first still passes what it passed); another repeated row
        # (`Yes Yes`) is data. So a test that names `Yes` passes on a `Yes | Yes` row, which tests do not:
        # they name section labels.
        runs = [run, tables.section(table, rc, repeated=lambda x: _one_of(want, x, thr, t.section))]
        groups = [table.text[c] for c in tables.beside(table, rc) if tables.spanning_rows(table, c)]
        # Note: a section label printed on its own line above its row may fairly be written as that row's
        # first cell instead ("ADH-I intron 5 | 851 (703) | 306"): a long label set on a line of its own
        # still names the row below it.
        first = next((c for c in table.grid[min(table.covers[rc][0])] if c is not None), None)
        groups += [table.text[first]] if first is not None and first != rc else []
        in_run = any(_one_of(want, " ".join(r[i:]), thr, t.section) for r in runs for i in range(len(r)))
        if not in_run and not any(_one_of(want, g, thr, t.section) for g in groups):
            out.append(f"not in the section {t.section!r} (nearest above: {' '.join(run) or 'none'!r})")
    return out


def _stand_in(table: tables.Table, c: tables.Cell, over: str) -> tables.Cell:
    """`c`, or when it's empty, the first non-empty cell walking `over` from it."""
    seen = {c}
    while not table.text.get(c, "").strip() and (nxt := getattr(table, over).get(c)):
        c = min(nxt)
        if c in seen: break
        seen.add(c)
    return c


def _area(b: Sequence[float]) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _intersection(a: Sequence[float], b: Sequence[float]) -> Box:
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
