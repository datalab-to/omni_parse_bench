"""The table-cell test family: some table has a cell that matches the test's text, whose neighbours, headings,
section and row groups match too. Table topology and the relations between cells are here; every content
comparison of a whole cell is one chain equality (`_chain_cell`)."""
from __future__ import annotations

import functools
import html as html_lib
import re
from collections.abc import Callable, Sequence
from typing import Literal, NamedTuple

from rapidfuzz import fuzz

from omni_parse_bench.reading import normalize, views
from omni_parse_bench.reading.reader import htmltree as reading
from omni_parse_bench import tables
from omni_parse_bench.chain import equiv

Mark = tuple[bool, str]


# Note: a ratio test (`_cell_threshold`, the failure reasons) allowing k edits in an n-character string passes
# at ratio 1 - k/n, and rapidfuzz returns exactly that ratio for k substitutions, which in binary lands a
# hair under it.
EPS = 1e-9


TABLE_MIN_RATIO = 0.5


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


_STRUCK_ELEMENT = re.compile(r"<(s|strike|del)\b[^>]*>.*?</\1\s*>", re.I | re.S)
_STRUCK_LETTER = re.compile("[^\u0332\u0335\u0336][\u0332]*[\u0335\u0336][\u0332\u0335\u0336]*")
_STRUCK_LETTER_RUN = re.compile(f"(?:{_STRUCK_LETTER.pattern})+")


def _runs(spans: list[re.Match], html: str) -> list[list[re.Match]]:
    """The matches that touch (only blanks between them) as runs."""
    runs: list[list[re.Match]] = []
    for m in spans:
        if runs and not html[runs[-1][-1].end():m.start()].strip() and m.start() >= runs[-1][-1].end():
            runs[-1].append(m)
        else:
            runs.append([m])
    return runs


def _without_runs(html: str, pattern: re.Pattern, text_of) -> str:
    """`html` without the runs of matches of `pattern` that are at most two words and 20 characters (a longer
    struck run stays text, Hunter 2026-12-03)."""
    out, pos = [], 0
    for run in _runs(list(pattern.finditer(html)), html):
        gaps = [html[a.end():b.start()] for a, b in zip(run, run[1:], strict=False)] + [""]
        if reading.struck_run_dropped("".join(text_of(m) + gap for m, gap in zip(run, gaps, strict=True))):
            for m in run:
                out.append(html[pos:m.start()])
                pos = m.end()
    out.append(html[pos:])
    return "".join(out)


def without_struck(html: str) -> str | None:
    """The page without its struck-through text (`<s>`, `<strike>`, `<del>`, letters drawn with a strike
    overlay) as far as it is dropped: a struck run of at most two words and 20 characters, so that a longer
    one stays text; None when nothing is dropped."""
    bare = _without_runs(
        html, _STRUCK_ELEMENT, lambda m: html_lib.unescape(re.sub(r"<[^>]*>", "", m[0])),
    )
    bare = _without_runs(bare, _STRUCK_LETTER_RUN, lambda m: re.sub("[\u0332\u0335\u0336]", "", m[0]))
    return None if bare == html else bare


def table_cell(t: TableCell, v: views.Html) -> Mark:
    """`_table_cell` on the page as it is, else on the page without its struck-through text: struck text is
    optional, so a table read with it or without it may hold the cell."""
    mark = _table_cell(t, v)
    if mark[0] or (bare := without_struck(v.html)) is None:
        return mark
    again = _table_cell(t, views.html(bare))
    return again if again[0] else mark


def _table_cell(t: TableCell, v: views.Html) -> Mark:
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


def _fold_cell(s: str) -> str:
    return normalize.fold(s)


class _Threshold(float):
    """A cell's ratio threshold that also carries its edit budget `k` (the test's max_diffs), which the chain
    reads: the ratio and its floor are the folded-string reading only."""

    k: int = 0


def _cell_threshold(cell: str, max_diffs: int) -> float:
    thr = _Threshold(max(TABLE_MIN_RATIO, 1.0 - max_diffs / max(1, len(cell))))
    thr.k = max_diffs
    return thr


_TRAILING_NOTE = re.compile(r"<sup>\s*[A-Za-z*†‡§¶#]{1,3}\s*</sup>\s*$", re.I)


# what makes a line in a cell: a `<br>`, and the start or end of a block element (`<li>`, `<p>`, `<div>`),
# which the cell text writes as a paragraph separator
_LINE = re.compile(
    r"<br\s*/?>|</?(?:p|div|li|ul|ol|dl|dt|dd|h[1-6]|blockquote|pre|section|article|figure|figcaption)"
    r"(?:\s[^<>]*)?/?>", re.I)


_LINE_END = re.compile("[\n\u2029]")


def _lines_of(text: str) -> list[str]:
    """The lines of a cell's text: broken by `<br>` (a newline) and by block elements (U+2029)."""
    return _LINE_END.split(text)


def _chain_cell(want: str, got: str, k: int, markup: str = "", locator: bool = False) -> bool:
    """Spec §9.3: the cell text `got` is the gold `want` as a whole within `k` edits at Words, read
    through the chain and its shared laws (quantity roles, units, exponents, signs, enclosed glyphs), not by
    the ratio on the fold. The verdict is a pure function of the three strings, so
    one table's many comparisons (each cell against the anchor, each neighbour, each section run) are computed
    once per distinct pair. `locator`: the text is a relation's (a heading, a section, a row group, a
    neighbour), which locates the cell and is not scored as content: a blank is free both ways
    (`policy.RELATION`), except between digits."""
    # args.equiv: the test's own letters key the cache too
    return _chain_cell_cached(want, got, k, markup, locator, equiv.key())


@functools.lru_cache(maxsize=65536)
def _chain_cell_cached(want: str, got: str, k: int, markup: str = "", locator: bool = False,
                       declared: tuple | None = None) -> bool:
    from omni_parse_bench.chain import policy

    if _chain_cell_under(want, got, k, markup, None, not locator):
        return True
    # a locator is read a second time with blanks free: the first reading stands as it is (the relaxed
    # rule set reads a math span's cells differently), the second only adds the passes of a free blank
    if not locator:
        return False
    if _chain_cell_under(want, got, k, markup, policy.locator_rules(policy.RELATION)):
        return True
    # a leader run (three dots, `…`, with or without blanks between) ending the output's text is layout: a
    # word edge, as the chain's leader law has it, and free in a locator
    if (bare := _leader_gone(got)) != got:
        if _chain_cell_cached(want, bare, k, _leader_gone(markup) if markup else markup, True, declared):
            return True
    # a third reading: the quantity rules bind a number to its letters (`10 y`, `Stage 1 Pre-Op`, `300 m g`),
    # so a blank beside them is still charged under the relaxed rules. Every blank but the one between two
    # digits is dropped from both texts (the law: a blank is free, except between digits), and the two are
    # read as they are
    bare_want, bare_got = _blanks_free(want), _blanks_free(got)
    bare_markup = _blanks_free(markup, tags=True) if markup else markup
    return any(
        _chain_cell_under(bare_want, bare_got, k, bare_markup, rules)
        for rules in (None, policy.locator_rules(policy.RELATION))
    )


_TRAILING_LEADER = re.compile(r"(?:\s*(?:\.|\u2026))+(?=\s*(?:</[^>]+>\s*)*\Z)")


def _leader_gone(text: str) -> str:
    """`text` without a run of three or more dots (`…` counts three) that ends it, before any closing tags."""
    m = _TRAILING_LEADER.search(text)
    if m is None or sum(3 if ch == "\u2026" else 1 for ch in m[0] if not ch.isspace()) < 3:
        return text
    return text[:m.start()] + text[m.end():]


_BLANKS = re.compile(r"(?<![0-9]) +| +(?![0-9])")
_TAGS = re.compile(r"(<[^>]*>)")


def _blanks_free(text: str, tags: bool = False) -> str:
    """`text` without its blanks, except those between two digits (a locator's law). With `tags`, `text` is
    markup: the text between the tags is read, the tags stay as they are."""
    if not tags:
        return _BLANKS.sub("", text.strip())
    return "".join(x if x.startswith("<") else _BLANKS.sub("", x) for x in _TAGS.split(text))


def _spans_cell(chain, gold, out, k: int, rules, content: bool) -> bool:
    """Whether the gold matches the cell. A locator's text is compared as a whole unit (`chain.equal`). A
    cell's content is read as `present` reads a page, by the windows of the chain (`chain.match`), with the
    one constraint the cell rule adds (`chain.spanning`): a window must cover the cell's whole text. So a cell
    and a page agree on every reading (a block break before a unit, a split currency sign, a number inside a
    quantity), and the cell differs only in holding nothing else."""
    if not content or not any(t.cls in chain.CONTENT for t in gold):
        return chain.equal(gold, out, chain.WORDS, k, rules=rules)
    with chain.spanning():
        return chain.match(gold, out, chain.WORDS, k, rules=rules)


def _chain_cell_under(want: str, got: str, k: int, markup: str, rules: frozenset[str] | None,
                      content: bool = False) -> bool:
    from omni_parse_bench import chain

    if markup and "<math" in markup:
        # (6): a cell's MathML is read as the cell text view reads it (`$\\pm$`), also beside a <br/>
        markup = views._MATH.sub(views._math, markup)
    page = f"<div>{markup}</div>" if markup else f"<p>{html_lib.escape(got, quote=False)}</p>"
    gold = chain.tokens_of_gold(want, in_cell=True)
    out = chain.tokens_of_output(page, in_cell=True)
    if _spans_cell(chain, gold, out, k, rules, content):
        return True
    # a math span of the cell is read as it renders (`$Y = 0.26x + 84.30$` is `Y = 0.26x + 84.30`, `$9 0 . 8$`
    # is `90.8`): the reading of the page that folds each span, beside the one that keeps its `$`
    # (padded: `$ Total $` is `Total`, as present reads it, also with the span's own blanks kept)
    for folded in (getattr(out, "folded", None), getattr(out, "folded_blanks", None)):
        if folded is not None and _spans_cell(chain, gold, folded, k, rules, content):
            return True
    # a footnote letter or symbol written as the cell's last superscript is not content (`2023<sup>a</sup>`),
    # as present's window leaves it
    bare = _TRAILING_NOTE.sub("", markup) if markup else markup
    if (
        bare != markup
        and _spans_cell(chain, gold, chain.tokens_of_output(f"<div>{bare}</div>", in_cell=True), k, rules,
                        content)
    ):
        return True
    # plain text written as inline LaTeX, padded (`$ Total $`, `\\(1 000\\)`), is the text it renders, as
    # present reads it: the delimiters of the span are no text beside the gold
    if content and "$" not in want and "\\(" not in want:
        plain_page = _unpadded(page)
        return plain_page != page and _spans_cell(
            chain, gold, chain.tokens_of_output(plain_page, in_cell=True), k, rules, content)
    return False


_PADDED_SPAN = re.compile(r"(?<![\\$])\$(?!\$)([^$\n<]+?)(?<!\\)\$(?!\$)|\\\(([^\n<]*?)\\\)")


_PRICE_EDGE = re.compile(r"^[-+\u2212\u2013]?[.,]?\d|\d$")


def _unpadded(page: str) -> str:
    """`page` without the delimiters of its inline LaTeX spans that are padded (`$ Total $`, `$ Total$`) or
    written `\\(..\\)`: the body they hold is the text."""
    def body(m: re.Match) -> str:
        if m[2] is not None:
            return m[2]
        inner = m[1].strip()
        # a body that opens or ends on a digit could be two prices (`$ 5 - 3 $`): a price, as present reads it
        if (m[1][0].isspace() or m[1][-1].isspace()) and inner and not _PRICE_EDGE.search(inner):
            return m[1]
        return m[0]
    return _PADDED_SPAN.sub(body, page)


_UNIT_SPACE = re.compile(r"(?<=\d) (?=[%\u2030\u00b0$\u20ac\u00a3\u00a5])|(?<=[$\u20ac\u00a3\u00a5]) (?=\d)")


_SPACED_WORD = re.compile(r"(?<=\d) ([^\W\d_]+)(?![^\W_])")


_UNITS_FOLDED = None


def _unit_spaces_gone(cell: str) -> str:
    """The cell without the space between a number and a listed unit, `%` or currency sign (spec R19, E4b); a
    space before any other word stays (`5 cats` is not `5cats`)."""
    global _UNITS_FOLDED
    if _UNITS_FOLDED is None:
        from omni_parse_bench.math import quantity

        _UNITS_FOLDED = frozenset(u.lower() for u in quantity.UNITS)
    cell = _UNIT_SPACE.sub("", cell)
    return _SPACED_WORD.sub(lambda m: m[1] if m[1].lower() in _UNITS_FOLDED else m[0], cell)


def _cell_ratio(a: str, b: str) -> float:
    """How alike two folded cells are, also with their spaces removed ("1: 1" and "1:1")."""
    # spec E4b: a space the cell gains or loses is an edit of the whole cell, except the one between a
    # number and its unit, percent or currency sign, which is free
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
        if any(_one_of(want, table.text[c], thr, raw, lines=False, locator=True) for c in cells):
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
    if _one_of(want, got, thr, raw, lines=False, locator=True):
        return True
    cell_lines = [x for x in _lines_of(cell_got) if x.strip()]
    lines = [x for x in _lines_of(got) if x.strip()]
    if not lines:
        return False
    whole = len(cell_lines) <= 1 or _one_of(cell, cell_got, cell_thr, cell_raw, lines=False)
    if kind in ("up", "down"):
        edge = 0 if kind == "down" else -1      # the neighbour's line that touches the cell
        if not whole:
            mine = len(cell_lines) - 1 if kind == "down" else 0     # the cell's line that touches it
            if not _one_of(cell, cell_lines[mine], cell_thr, cell_raw, lines=False):
                return False
        return _one_of(want, lines[edge], thr, raw, lines=False, locator=True)
    if whole:
        return _one_of(want, got, thr, raw, locator=True)
    for i, x in enumerate(cell_lines):
        if _one_of(cell, x, cell_thr, cell_raw, lines=False):
            j = i if len(lines) == len(cell_lines) else 0 if i == 0 else None
            if j is not None and _one_of(want, lines[j], thr, raw, lines=False, locator=True):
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


def _one_of(want: str, got: str, thr: float, raw: str = "", lines: bool = True,
            locator: bool = False) -> bool:
    """Whether cell text `got`, or one of its lines (unless `lines` is False), matches the folded `want`; or,
    given `raw` (the gold as written), is it with a hyphen a line broke after read kept or dropped
    (`_hyphenated_cell`, the folded-string reading; the chain's wrap law alone decides). `locator`: `want` is
    a relation's text, read with blanks free (`_chain_cell`)."""
    parts = [x for x in {got, *(_lines_of(got) if lines else ())} if x.strip()]
    k = getattr(thr, "k", 0)
    # a hyphen that ends a source line of the cell is read as the page reads a wrap (`Me-\net`), as well
    if (wrapped := getattr(got, "wrapped", "")) and _chain_cell(raw or want, got, k, wrapped, locator):
        return True
    # a line-broken hyphen is read by the chain's signed wrap law only, as `present` reads it:
    # no fallback of its own
    k = getattr(thr, "k", 0)
    # a cell with <sup>/<sub>/<br> is read with its markup, as present reads a paragraph
    markup = getattr(got, "html", "")
    if markup:
        pieces = [markup, *(_LINE.split(markup) if lines else ())]   # a line (<br>, <li>, <p>) reads alone
        return any(
            _chain_cell(raw or want, got, k, h, locator)
            for h in dict.fromkeys(pieces) if _LINE.sub("", h).strip()
        )
    return any(_chain_cell(raw or want, f, k, "", locator) for f in parts)


def _located(want: str, got: str, thr: float, raw: str = "") -> bool:
    """`_one_of` for a relation's text, which locates the cell: blanks free, except between digits."""
    return _one_of(want, got, thr, raw, locator=True)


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
            if _one_of(joined, g, _cell_threshold(joined, max_diffs), raw if wrapped else "", locator=True):
                i += n
                break
    return i == len(want)


def _line_pieces(text: str) -> list[str]:
    """The non-blank lines of a cell as `_one_of` reads them (each a string that carries its markup when the
    cell has any): by the cell's markup when it has any, else by its text."""
    markup = getattr(text, "html", "")
    if not markup:
        return [x for x in _lines_of(text) if x.strip()]
    out = []
    for h in _LINE.split(markup):
        if _LINE.sub("", h).strip():
            line = tables.CellText(re.sub(r"<[^>]*>", "", h))
            line.html = h
            out.append(line)
    return out


def _heading_cells(t: TableCell, table: tables.Table, rc: tables.Cell) -> list[list[tables.Cell]]:
    """The readings of the cells over `rc`, any one of which may hold the test's headings. A cell that
    spans k > 1 columns and matches by one line of several (not as a whole) has its lines mapped to columns
    by position when it has exactly k lines (line i is under column start + i); with any other count of lines
    its lines sit only under the headings that cover its whole span, not under one spanned column."""
    cols = table.covers[rc][1]
    if len(cols) < 2:
        return [tables.above(table, rc)]
    cell = _fold_cell(t.cell)
    thr = _cell_threshold(cell, t.max_diffs)
    text = table.text[rc]
    lines = _line_pieces(text)
    if len(lines) < 2 or _one_of(cell, text, thr, t.cell, lines=False):
        return [tables.above(table, rc)]
    if len(lines) != len(cols):
        return [tables.above_all(table, rc)]
    return [tables.above(table, rc, cols[i:i + 1]) for i, x in enumerate(lines)
            if _one_of(cell, x, thr, t.cell, lines=False)]


def _structure(t: TableCell, table: tables.Table, rc: tables.Cell) -> list[str]:
    """Why the cell at `rc` isn't under `headings`, in `section` or in `row_groups`."""
    if not (t.headings or t.section or t.row_groups): return []
    out = []
    left = [table.text[c] for c in tables.beside(table, rc)]
    if t.headings and not any(_in_order(t.headings, [table.text[c] for c in cells], t.max_diffs)
                              for cells in _heading_cells(t, table, rc)):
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
        runs = [run, tables.section(table, rc, repeated=lambda x: _located(want, x, thr, t.section))]
        groups = [table.text[c] for c in tables.beside(table, rc) if tables.spanning_rows(table, c)]
        # Note: a section label printed on its own line above its row may fairly be written as that row's
        # first cell instead ("ADH-I intron 5 | 851 (703) | 306"): a long label set on a line of its own
        # still names the row below it.
        first = next((c for c in table.grid[min(table.covers[rc][0])] if c is not None), None)
        groups += [table.text[first]] if first is not None and first != rc else []
        in_run = any(_located(want, " ".join(r[i:]), thr, t.section) for r in runs for i in range(len(r)))
        if not in_run and not any(_located(want, g, thr, t.section) for g in groups):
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
