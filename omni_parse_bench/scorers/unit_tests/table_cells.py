"""The table-cell test family: some table has a cell that matches the test's text, whose neighbors, headings,
section and row groups match too. Table topology and the relations between cells are here; every content
comparison of a whole cell is one chain equality (`_chain_cell`)."""

import functools
import html as html_lib
import re
from collections.abc import Callable, Sequence
from typing import Literal, NamedTuple


from omni_parse_bench.math import katexread, mathread
from omni_parse_bench.reading import fold, leaders, reader, views
from omni_parse_bench.reading.reader import htmlquery
from omni_parse_bench.reading.reader.qtyscan import is_short_letter_run
from omni_parse_bench import tables
from omni_parse_bench.chain import equiv
from omni_parse_bench.reading.classes import ARITHMETIC_SIGNS, DASH_FAMILY, FOOTNOTE_MARKS, GROUP_MARKS

Mark = tuple[bool, str]


class TableCell(NamedTuple):
    cell: str
    relations: dict[
        Literal["up", "down", "left", "right", "top_heading", "left_heading", "right_heading"], str
    ]
    max_diffs: int
    headings: tuple[str, ...] = ()  # the headings over its column, top to bottom
    section: str | None = None  # the section row nearest above it
    row_groups: tuple[str, ...] = ()  # the cells to its left that span its rows, left to right
    # {"empty": true} or {"end": true} on a side: nothing beside it, nothing in that direction
    shapes: dict[Literal["up", "down", "left", "right"], Literal["empty", "end"]] = {}


def table_cell(t: TableCell, v: views.Html) -> Mark:
    """`_table_cell` on the page as it is, else on the page without its struck-through text: struck text is
    optional, so a table read with it or without it may hold the cell."""
    from omni_parse_bench.reading.reader.htmltree import strike_free_html

    mark = _table_cell(t, v)
    if mark[0] or (bare := strike_free_html(v.html)) is None:
        return mark
    again = _table_cell(t, views.html(bare))
    return again if again[0] else mark


def _table_cell(t: TableCell, v: views.Html) -> Mark:
    """Some table has a cell matching `cell` whose neighbors and headings match `relations`, and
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
    why_count = [0]
    cell = t.cell
    thr = _cell_threshold(cell, t.max_diffs)
    expected = {k: x for k, x in t.relations.items() if x}

    def is_anchor(table: tables.Table, rc: tables.Cell) -> bool:
        """Whether the cell matches `cell` and holds the test's relations, headings, section, row groups."""
        return (
            _one_of(cell, table.text[rc], thr, t.cell)
            and not [
                1
                for k, want in expected.items()
                if _relation(table, rc, k, want, t.max_diffs, t.relations[k], (cell, thr, t.cell), why_count)
            ]
            and not _structure(t, table, rc, ts)
        )

    def again(other: tables.Table) -> bool:
        """Whether a table holds a second full anchor candidate: a cell that is the anchor."""
        return not other.hidden and any(is_anchor(other, rc) for rc in other.text)

    reasons: list[str] = []  # why a cell is not the anchor
    held: list[str] = []  # why an anchor has something beside it
    anchors = 0
    seen_match: dict[tuple[str, str, str], bool] = {}
    for i, table in enumerate(ts):
        if t.shapes and table.hidden:
            continue  # a shape guard reads what the page draws
        matched_rcs = []
        for rc, x in table.text.items():
            key = (x, getattr(x, "html", ""), getattr(x, "line_break_html", ""))
            hit = seen_match.get(key)
            if hit is None:
                hit = _one_of(cell, x, thr, t.cell)
                seen_match[key] = hit
            if hit:
                matched_rcs.append(rc)
        for rc in matched_rcs:
            failed = [
                why
                for k, want in expected.items()
                if (
                    why := _relation(
                        table, rc, k, want, t.max_diffs, t.relations[k], (cell, thr, t.cell), why_count
                    )
                )
            ]
            # Note: a cell that fails a relation already fails: the structure (headings, section, row
            # groups) is read for it only to give a reason, and only for the first `WHY_LIMIT` reasons of a
            # test (a diagnostic, not a verdict); reading it costs the cells above and beside the cell
            if not failed or len(reasons) < WHY_LIMIT:
                failed += _structure(t, table, rc, ts)
            if failed:
                reasons += failed
                continue
            if not t.shapes:
                return True, ""
            anchors += 1
            # a shape guard says nothing was invented beside the cell, so every such cell must hold it
            if not _one_of(cell, table.text[rc], thr, t.cell, lines=False):
                held.append(f"the cell holds more than {t.cell!r}: {fold.fold_cached(table.text[rc])!r}")
            held += [why for k, shape in t.shapes.items() if (why := _shape(ts, i, rc, k, shape, again))]
    if anchors and not held:
        return True, ""
    if not (reasons or held):
        return False, f"no cell matching {t.cell!r} in any table"
    return False, f"cells matching {t.cell!r} found, but: {'; '.join(held or reasons)}"


class _Threshold(float):
    """A cell's ratio threshold that also carries its edit budget `k` (the test's max_diffs), which the chain
    reads: the ratio and its floor are the folded-string reading only."""

    k: int = 0


def _cell_threshold(cell: str, max_diffs: int) -> float:
    thr = _Threshold(max(0.0, 1.0 - max_diffs / max(1, len(cell))))
    thr.k = max_diffs
    return thr


_DECIMAL_END = re.compile(rf"\d[{re.escape(GROUP_MARKS)}]\d+$")


_LINE_END = re.compile("[\n\u2029]")


def _lines_of(text: str) -> list[str]:
    """The lines of a cell's text: broken by `<br>` (a newline) and by block elements (U+2029)."""
    return _LINE_END.split(text)


def _chain_cell(want: str, got: str, k: int, markup: str = "", locator: bool = False) -> bool:
    """Spec §9.3: the cell text `got` is the gold `want` as a whole within `k` edits at Words, read
    through the chain and its shared laws (quantity roles, units, exponents, signs, enclosed glyphs), not by
    the ratio on the fold. The verdict is a pure function of the three strings, so
    one table's many comparisons (each cell against the anchor, each neighbor, each section run) are computed
    once per distinct pair. `locator`: the text is a relation's (a heading, a section, a row group, a
    neighbor), which locates the cell and is not scored as content: a blank is free both ways
    (`policy.RELATION`), except between digits."""
    # args.equiv: the test's own letters key the cache too
    return _chain_cell_cached(want, got, k, markup, locator, equiv.key())


@functools.lru_cache(maxsize=65536)
def _chain_cell_cached(
    want: str, got: str, k: int, markup: str = "", locator: bool = False, declared: tuple | None = None
) -> bool:
    from omni_parse_bench.chain import policy

    if _chain_cell_under(want, got, k, markup, None, not locator):
        return True
    # a locator is read a second time with blanks free: the first reading stands as it is (the relaxed
    # rule set reads a math span's cells differently), the second only adds the passes of a free blank
    if not locator:
        return False
    if _chain_cell_under(want, got, k, markup, policy.locator_rules(policy.RELATION)):
        return True
    # a run of dots or dashes ending a locator's text, on the page's side or the gold's, is layout at any
    # length
    # (a row label `10...`, a heading `Hettinger ---`): a word edge, free in a locator; a content claim keeps
    # the
    # leader law (four or more layout, three text)
    if (bare := _run_gone(got)) != got:
        if _chain_cell_cached(want, bare, k, _run_gone(markup) if markup else markup, True, declared):
            return True
    if (bare_want := _run_gone(want)) != want:
        if _chain_cell_cached(bare_want, got, k, markup, True, declared):
            return True
    # a third reading: the quantity rules bind a number to its letters (`10 y`, `Stage 1 Pre-Op`, `300 m g`),
    # so a blank beside them is still charged under the relaxed rules. Every blank but the one between two
    # digits is dropped from both texts (the law: a blank is free, except between digits), and the two are
    # read as they are
    bare_want, bare_got = _blanks_free(want), _blanks_free(got)
    # (the blanks gone, a unit's letters run into the words around it: read as written, or free of a case
    # change)
    units_kept = not _unit_case_differs(bare_want, bare_got)
    bare_markup = _blanks_free(markup, tags=True) if markup else markup
    if units_kept and any(
        _chain_cell_under(bare_want, bare_got, k, bare_markup, rules)
        for rules in (None, policy.locator_rules(policy.RELATION))
    ):
        return True
    # a footnote mark that ends the text is free, as `present` reads it (law `footnote_marks_are_free`): the
    # text is read again without the marks that end it
    bare, bare_markup = _marks_gone(got), _marks_gone(markup) if markup else markup
    if (bare, bare_markup) != (got, markup):
        return _chain_cell_cached(want, bare, k, bare_markup, True, declared)
    return False


# the footnote marks present reads as free at the end of a text (present-text.md, "Footnote markers"):
# a raised run (`<sup>`, Unicode superscripts), raised TeX (`$^{a}$`) or a symbol mark; a letter is text
def _is_trailing_mark(t: reader.Token) -> bool:
    if t.cls in (reader.SPACE, reader.BREAK, reader.MARK):
        return True
    if t.cls == reader.MATH:
        shape = katexread.script_shape(t.text)
        return shape is not None and shape[0] == "sup" and not shape[1] and 1 <= len(shape[2]) <= 12
    if t.marks and all(mk & {"sup", "sub"} for mk in t.marks) and len(t.text) <= 12:
        return True
    if t.text and len(t.text) <= 3 and all(ch in FOOTNOTE_MARKS for ch in t.text):
        return True
    return False


def _marks_gone(text: str) -> str:
    """`text` without the footnote marks that end it (law `footnote_marks_are_free`), read via `reader.read`
    and `katexread.script_shape`."""
    if not text:
        return text
    doc = reader.read(text)
    toks = doc.tokens
    k = len(toks)
    while k > 0 and _is_trailing_mark(toks[k - 1]):
        k -= 1
    if k == 0:
        return text
    last = toks[k - 1]
    cut = last.end
    # A trailing raised run glued onto the last token (e.g. `1<sup>a</sup>` -> Word('1a')): strip its raised
    # suffix.
    if last.cls != reader.MATH and last.marks and (last.marks[-1] & {"sup", "sub"}):
        trim = len(last.text)
        while trim > 0 and (last.marks[trim - 1] & {"sup", "sub"}):
            trim -= 1
        if 0 < trim < len(last.text) and len(last.text) - trim <= 12:
            cut = last.start + trim
    if cut == len(doc.text) and k == len(toks):
        return text
    return doc.text[:cut].rstrip()


_TRAILING_RUN = re.compile(
    rf"(?<![\s{re.escape(leaders.GLYPHS)}])(?:\s*[{re.escape(leaders.GLYPHS)}])++(?=\s*(?:</[^>]+>\s*)*\Z)"
)


def _run_gone(text: str) -> str:
    """`text` without the run of leader glyphs (dots, `…`, the middle dot, dashes: `reading/leaders.py`) that
    ends
    it, before any closing tags, of any length: a locator's reading (a content claim keeps
    `leaders.MIN_WEIGHT`)."""
    m = _TRAILING_RUN.search(text)
    if m is None or m.start() == 0 and not text[m.end() :].strip():
        return text
    return text[: m.start()] + text[m.end() :]


_AFTER_DIGIT = re.compile(r"\d([^\W\d_]+)")


def _unit_case_differs(a: str, b: str) -> bool:
    """Whether two blank-free texts write the letters that follow a digit (`775nM`, `775nm`) alike but for
    their
    case: a unit's case is another unit, and a blank-free reading, which no longer sees the quantity, must not
    read one for the other."""
    la, lb = _AFTER_DIGIT.findall(a), _AFTER_DIGIT.findall(b)
    return la != lb and [fold.fold_case(x) for x in la] == [fold.fold_case(x) for x in lb]


_BLANKS = re.compile(r"(?<![0-9]) +| +(?![0-9])")


def _blanks_free(text: str, tags: bool = False) -> str:
    """`text` without its blanks, except those between two digits (a locator's law). With `tags`, `text` is
    markup: the text between the tags is read, the tags stay as they are."""
    if not tags:
        return _BLANKS.sub("", text.strip())
    return htmlquery.strip_blanks_in_text(text, _BLANKS)


def _spans_cell(chain, gold, out, k: int, rules, content: bool) -> bool:
    """Whether the gold matches the cell. A locator's text is compared as a whole unit (`chain.equal`). A
    cell's content is read as `present` reads a page, by the windows of the chain (`chain.match`), with the
    one constraint the cell rule adds (`chain.spanning`): a window must cover the cell's whole text. So a cell
    and a page agree on every reading (a block break before a unit, a split currency sign, a number inside a
    quantity), and the cell differs only in holding nothing else."""
    if not content or not any(t.cls in chain.CONTENT for t in gold):
        if chain.equal(gold, out, chain.WORDS, k, rules=rules):
            return True
        # a gold of marks only (`[25]`) is read as `present` reads it: the page's other readings (struck text
        # out, a raised run a mark) are in the windows of `match`, which `equal` does not read
        if not content or not gold or any(t.cls != chain.MARK for t in gold):
            return False
    with chain.spanning():
        return chain.match(gold, out, chain.WORDS, k, rules=rules)


# the markup a cell may hold for the early exit below: tags that draw nothing but their text (no raised,
# struck,
# listed, hidden, math or image text, no style), with at most the attributes of a table
_PLAIN_TAGS = re.compile(
    r"</?(?:table|thead|tbody|tfoot|tr|td|th|p|div|br|b|i|em|strong|span)"
    r"(?:\s+(?:colspan|rowspan|class|id)=\"[^\"<>]*\")*\s*/?>"
)


_NON_ASCII_ALPHA = re.compile(r"[^A-Za-z]+")


def _too_many_letters(chain, gold, got: str, markup: str, k: int, rules) -> bool:
    """The early exit (docs/scoring/chain.md, "Edit cost bound"): whether the cell holds more letters than
    the gold has cells and `k` edits can make up, so no reading of it matches. In a cell of plain markup
    (`_PLAIN_TAGS`: no raised, struck, listed, hidden, math or image text) each letter of the cell text is a
    cell of its own that no reading leaves out for free, and a window that takes in the whole cell pays 1 for
    every cell the gold does not match (`chain.align.too_long`): a cell of `L` letters is not within `k` edits
    of a gold of `m` cells when `L - m > k`. The count is of the text the cell holds, so a cell that is a
    nested table of thousands of words costs a scan of it, not a reading."""
    if (
        chain.equiv.current() is not None
        or len(got) <= 64
        or "$" in got
        or "\\" in got
        or "$" in markup
        or "\\" in markup
    ):
        return False
    if markup and "<" in _PLAIN_TAGS.sub("", markup):
        return False
    if "<" in got or "\u200b" in got:
        return False
    if got.isascii():
        letters = len(_NON_ASCII_ALPHA.sub("", got))
    else:
        letters = chain.word_letters(
            got
        )  # (a cell for each grapheme cluster that holds a letter: an Indic conjunct is one)
    if letters <= k:
        return False
    return letters - len(chain.cells(gold, chain.WORDS, gold=True, rules=rules)) > k


def _chain_cell_under(
    want: str, got: str, k: int, markup: str, rules: frozenset[str] | None, content: bool = False
) -> bool:
    from omni_parse_bench import chain

    if (
        k == 0
        and content
        and not markup
        and want.isascii()
        and want.isalpha()
        and got.isascii()
        and got.isalnum()
        and fold.fold_case(got) != fold.fold_case(want)
        and chain.equiv.current() is None
    ):
        return False
    if markup and "<math" in markup:
        # (6): a cell's MathML is read as the cell text view reads it (`$\\pm$`), also beside a <br/>
        from omni_parse_bench.reading.reader import htmltext

        markup = htmltext.math_tags_to_tex(markup)
    gold = chain.tokens_of_gold(want, in_cell=True)
    if _too_many_letters(chain, gold, got, markup, k, rules):
        return False
    page = f"<div>{markup}</div>" if markup else f"<p>{html_lib.escape(got, quote=False)}</p>"
    out = chain.tokens_of_output(page, in_cell=True)
    if _spans_cell(chain, gold, out, k, rules, content):
        return True
    # a math span of the cell is read as it renders (`$Y = 0.26x + 84.30$` is `Y = 0.26x + 84.30`, `$9 0 . 8$`
    # is `90.8`): the reading of the page that folds each span, beside the one that keeps its `$`
    # (padded: `$ Total $` is `Total`, as present reads it, also with the span's own blanks kept)
    for folded in (getattr(out, "folded", None), getattr(out, "folded_blanks", None)):
        if folded is not None and _spans_cell(chain, gold, folded, k, rules, content):
            return True
    # a footnote letter or symbol written as the cell's last superscript is not content (`0.003<sup>a</sup>`,
    # `2023<sup>*</sup>`), as present's window leaves it; 1-3 raised letters glued after a whole number
    # (`2023<sup>a</sup>`, `1<sup>st</sup>`) are glued word letters per reader.md:179, never stripped here
    bare = (
        htmlquery.strip_trailing_sup(
            markup,
            footnote_marks=FOOTNOTE_MARKS,
            is_short_letter_run=is_short_letter_run,
            decimal_end=_DECIMAL_END,
        )
        if markup
        else None
    )
    if bare is not None:
        if _spans_cell(
            chain, gold, chain.tokens_of_output(f"<div>{bare}</div>", in_cell=True), k, rules, content
        ):
            return True
    # plain text written as inline LaTeX, padded (`$ Total $`, `\\(1 000\\)`), is the text it renders, as
    # present reads it: the delimiters of the span are no text beside the gold
    if content and "$" not in want and "\\(" not in want:
        plain_page = _unpadded(page)
        return plain_page != page and _spans_cell(
            chain, gold, chain.tokens_of_output(plain_page, in_cell=True), k, rules, content
        )
    return False


_PRICE_EDGE = re.compile(rf"^[{re.escape(ARITHMETIC_SIGNS + DASH_FAMILY)}]?[{re.escape(GROUP_MARKS)}]?\d|\d$")


def _unpadded(page: str) -> str:
    """`page` without the delimiters of its inline LaTeX spans that are padded (`$ Total $`, `$ Total$`) or
    written `\\(..\\)`: the body they hold is the text (located via `mathread.spans`)."""
    if "$" not in page and "\\(" not in page:
        return page
    out: list[str] = []
    pos = 0
    for a, b in mathread.spans(page):
        if a < pos:
            continue
        span = page[a:b]
        if span.startswith("\\(") and span.endswith("\\)") and "<" not in span and "\n" not in span:
            out.append(page[pos:a])
            out.append(span[2:-2])
            pos = b
        elif (
            span.startswith("$")
            and not span.startswith("$$")
            and span.endswith("$")
            and len(span) >= 3
            and "<" not in span
            and "\n" not in span
        ):
            inner_raw = span[1:-1]
            inner = inner_raw.strip()
            if (
                (inner_raw[0].isspace() or inner_raw[-1].isspace())
                and inner
                and not _PRICE_EDGE.search(inner)
            ):
                out.append(page[pos:a])
                out.append(inner_raw)
                pos = b
    if pos == 0:
        return page
    out.append(page[pos:])
    return "".join(out)


REASON_EDITS = 8  # the most edits the failure reason looks for


def _edits_needed(want: str, got: str, raw: str) -> int | None:
    """The fewest edits (up to `REASON_EDITS`) with which the chain reads the relation text `got` as `want`
    (`_one_of`, the verdict's own reading), or None: the nearest a failing relation came, for the reason."""
    for k in range(REASON_EDITS + 1):
        if _one_of(want, got, _cell_threshold(want, k), raw, lines=False, locator=True):
            return k
    return None


# how many reasons of one test name the closest heading (the walk that finds it is one per failing cell)
WHY_LIMIT = 20


def _relation(
    table: tables.Table,
    rc: tables.Cell,
    kind: str,
    want: str,
    max_diffs: int,
    raw: str = "",
    anchor: tuple[str, float, str] | None = None,
    why_count: list[int] | None = None,
) -> str:
    """Why the cell at `rc` fails one relation, or "" when it holds. `raw` is the gold as written, for the
    hyphen fallback (`_hyphenated_cell`). `anchor` is the test's folded cell, its threshold and its raw text:
    a neighbor is read by lines as the cell was matched (`_neighbour_ok`)."""
    thr = _cell_threshold(want, max_diffs)
    if kind.endswith("_heading"):
        walk = {"top_heading": "up", "left_heading": "left", "right_heading": "right"}
        cells = tables.heading(table, rc, walk[kind])
        if any(_one_of(want, table.text[c], thr, raw, lines=False, locator=True) for c in cells):
            return ""
        if why_count is not None:
            if why_count[0] >= WHY_LIMIT:
                return f"{kind} cells don't match {want!r}"
            why_count[0] += 1
    else:
        # Note: an empty neighbor stands for the value written over it, above for left and right,
        # beside for up and down: a value over empty cells spans them.
        over = "up" if kind in ("left", "right") else "left"
        cells = {_stand_in(table, c, over) for c in getattr(table, kind)[rc]}
    # Note: the numbers of a neighbor or heading are exact too (`_one_of`). A neighbor may match by one of
    # its lines (`<br>`), aligned with the line the cell matched by (`_neighbour_ok`); a heading is read
    # whole.
    if kind.endswith("_heading") or anchor is None:
        if any(_one_of(want, table.text[c], thr, raw, lines=False, locator=True) for c in cells):
            return ""
    elif any(_neighbour_ok(want, table.text[c], thr, raw, kind, table.text[rc], *anchor) for c in cells):
        return ""
    if not cells:
        return f"no {kind} cell"
    # the nearest cell is the one the chain reads in the fewest edits, not a second matcher's ratio
    need = {c: _edits_needed(want, table.text[c], raw) for c in sorted(cells)}
    best = min(need, key=lambda c: REASON_EDITS + 1 if need[c] is None else need[c])
    text = fold.fold_cached(table.text[best])
    if need[best] is None:
        return f"{kind} {text!r} doesn't match {want!r} (over {REASON_EDITS} edits)"
    return f"{kind} {text!r} doesn't match {want!r} ({need[best]} edits, {thr.k} allowed)"


def _neighbour_ok(
    want: str,
    got: str,
    thr: float,
    raw: str,
    kind: str,
    cell_got: str,
    cell: str,
    cell_thr: float,
    cell_raw: str,
) -> bool:
    """Whether the neighbor text `got`, on side `kind` of the cell holding `cell_got` (which matches the
    test's `cell` whole or by some of its lines), matches `want`. The neighbor matches whole. Beyond that it
    matches by a line, blank lines left out.

    Beside (`left`, `right`): any line when the cell matched whole or is one line; when it matched by line
    i of several, line i of a neighbor of as many lines, else (a neighbor of other length) line 0 for
    i = 0 and nothing for i > 0. So `A<br>B` beside `5<br>50` reads `A` with `5` and `B` with `50`, and
    `5 50` joined by a space is one line. Above and below (`up`, `down`): the lines that touch, the last
    line of the cell and the first of the neighbor below it, the first line of the cell and the last of
    the neighbor above it."""
    if _one_of(want, got, thr, raw, lines=False, locator=True):
        return True
    cell_lines = [x for x in _lines_of(cell_got) if x.strip()]
    lines = [x for x in _lines_of(got) if x.strip()]
    if not lines:
        return False
    whole = len(cell_lines) <= 1 or _one_of(cell, cell_got, cell_thr, cell_raw, lines=False)
    if kind in ("up", "down"):
        edge = 0 if kind == "down" else -1  # the neighbor's line that touches the cell
        if not whole:
            mine = len(cell_lines) - 1 if kind == "down" else 0  # the cell's line that touches it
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
    return c is None or (c not in table.figures and not fold.fold_cached(table.text[c]).strip())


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


def _shape(
    ts: tuple[tables.Table, ...],
    i: int,
    rc: tables.Cell,
    kind: str,
    shape: str,
    again: Callable[[tables.Table], bool] = lambda _: False,
) -> str:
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
                return f"{kind} {fold.fold_cached(table.text[x]) or 'an image'!r} isn't empty"
        return ""
    if dr:
        lines = range(max(rows) + 1, height) if dr > 0 else range(min(rows) - 1, -1, -1)
        found = [(r, [x for x in dict.fromkeys(table.grid[r]) if not _blank(table, x)]) for r in lines]
        word = "row"
    else:
        lines = range(max(cols) + 1, width) if dc > 0 else range(min(cols) - 1, -1, -1)
        found = [
            (c, [x for x in dict.fromkeys(row[c] for row in table.grid) if not _blank(table, x)])
            for c in lines
        ]
        word = "column"
    for n, cells in found:
        if cells:
            held = ", ".join(repr(fold.fold_cached(table.text[x]) or "an image") for x in cells[:3])
            return f"{kind}: {word} {n + 1} holds {held}{', ' + '...' if len(cells) > 3 else ''}"
    for other in _continuations(ts, i, kind, again):
        for row in other.grid:
            if cells := [x for x in dict.fromkeys(row) if not _blank(other, x)]:
                held = ", ".join(repr(fold.fold_cached(other.text[x]) or "an image") for x in cells[:3])
                return (
                    f"{kind}: a table continuing this one holds {held}"
                    f"{', ' + '...' if len(cells) > 3 else ''}"
                )
    return ""


def _continuations(
    ts: tuple[tables.Table, ...], i: int, kind: str, again: Callable[[tables.Table], bool]
) -> list[tables.Table]:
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
        while (
            (j := before.get(k)) is not None
            and _goes_on(ts[j], cur, "down" if kind == "up" else "right")
            and not again(ts[j])
        ):
            out.append(ts[j])
            cur, k = ts[j], j
    return out


def _goes_on(a: tables.Table, b: tables.Table, kind: str) -> bool:
    """Whether `b`, written right after `a`, goes on from it below (`down`, as many columns) or to its right
    (as many rows), with no heading of its own. A table that prints its header again is not told from a
    second table of the same shape, so it is read as one."""
    same = len(a.grid[0]) == len(b.grid[0]) if kind == "down" else len(a.grid) == len(b.grid)
    return same and not b.column_headed


@functools.lru_cache(maxsize=4096)
def _pieces(markup: str, lines: bool) -> tuple[str, ...]:
    """The readings of a cell's markup: all of it, and (with `lines`) each line (`<br>`, `<li>`, `<p>`) alone,
    those that hold text. A cell is read once for every table around it, so its pieces are kept."""
    line_frags = htmlquery.split_cell_lines(markup)
    if not line_frags:
        return ()
    pieces = [markup, *line_frags] if lines else [markup]
    return tuple(dict.fromkeys(pieces))


def _one_of(
    want: str, got: str, thr: float, raw: str = "", lines: bool = True, locator: bool = False
) -> bool:
    """Whether cell text `got`, or one of its lines (unless `lines` is False), matches the folded `want`; or,
    given `raw` (the gold as written), is it with a hyphen a line broke after read kept or dropped
    (`_hyphenated_cell`, the folded-string reading; the chain's wrap law alone decides). `locator`: `want` is
    a relation's text, read with blanks free (`_chain_cell`)."""
    k = getattr(thr, "k", 0)
    # a cell with <sup>/<sub>/<br> is read with its markup, as present reads a paragraph; a hyphen that ends a
    # source line of the cell (`Me-\net`) is read as the page reads a wrap, and the flat reading (`Me- et`,
    # hyphen free) is no second way to read it
    markup = getattr(got, "line_break_html", "") or getattr(got, "html", "")
    if markup:
        return any(_chain_cell(raw or want, got, k, h, locator) for h in _pieces(markup, lines))
    if not lines or ("\n" not in got and "\u2029" not in got):
        return bool(got.strip()) and _chain_cell(raw or want, got, k, "", locator)
    parts = [x for x in {got, *_lines_of(got)} if x.strip()]
    return any(_chain_cell(raw or want, f, k, "", locator) for f in parts)


def _located(want: str, got: str, thr: float, raw: str = "") -> bool:
    """`_one_of` for a relation's text, which locates the cell: blanks free, except between digits."""
    return _one_of(want, got, thr, raw, locator=True)


def _in_order(want: Sequence[str], got: Sequence[str], max_diffs: int) -> bool:
    """Whether `want` appears in `got` in order, others between allowed; one cell of `got` may hold
    several consecutive items of `want` joined."""
    joins: dict[tuple[int, int], tuple[str, float]] = {}
    reachable: set[int] = {0}
    for g in got:
        nxt = set(reachable)
        for i in reachable:
            for n in range(1, len(want) - i + 1):
                if i + n in nxt:
                    continue
                if (i, n) not in joins:
                    raw = " ".join(want[i : i + n])
                    joins[i, n] = (raw, _cell_threshold(raw, max_diffs))
                raw, thr = joins[i, n]
                if _one_of(raw, g, thr, raw, locator=True):
                    nxt.add(i + n)
        reachable = nxt
        if len(want) in reachable:
            return True
    return len(want) in reachable


def _line_pieces(text: str) -> list[str]:
    """The non-blank lines of a cell as `_one_of` reads them (each a string that carries its markup when the
    cell has any): by the cell's markup when it has any, else by its text."""
    markup = getattr(text, "html", "")
    if not markup:
        return [x for x in _lines_of(text) if x.strip()]
    out = []
    for h in htmlquery.split_cell_lines(markup):
        line = tables.CellText(views.text(h, alt=False))
        line.html = h
        out.append(line)
    return out


def _under(t: TableCell, table: tables.Table, cells: list[tables.Cell]) -> bool:
    """`_in_order(t.headings, texts of cells)`."""
    return _in_order(t.headings, [table.text[c] for c in cells], t.max_diffs)


def _heading_cells(t: TableCell, table: tables.Table, rc: tables.Cell) -> list[list[tables.Cell]]:
    """The readings of the cells over `rc`, any one of which may hold the test's headings. A cell that
    spans k > 1 columns and matches by one line of several (not as a whole) has its lines mapped to columns
    by position when it has exactly k lines (line i is under column start + i); with any other count of lines
    its lines sit only under the headings that cover its whole span, not under one spanned column."""
    cols = table.covers[rc][1]
    if len(cols) < 2:
        return [tables.above(table, rc)]
    cell = t.cell
    thr = _cell_threshold(cell, t.max_diffs)
    text = table.text[rc]
    lines = _line_pieces(text)
    if len(lines) < 2 or _one_of(cell, text, thr, t.cell, lines=False):
        return [tables.above(table, rc)]
    if len(lines) != len(cols):
        return [tables.above_all(table, rc)]
    return [
        tables.above(table, rc, cols[i : i + 1])
        for i, x in enumerate(lines)
        if _one_of(cell, x, thr, t.cell, lines=False)
    ]


def _outer_headings(table: tables.Table, ts: tuple[tables.Table, ...]) -> list[str]:
    """The headings a nested table inherits: the cells over the cell that holds it, in the table around it,
    and what
    that table inherits in turn, outermost first (the tables around are walked outward, not by recursion: a
    page
    nests them thousands deep)."""
    out: list[list[str]] = []
    seen: set[int] = set()
    while table.parent is not None and id(table) not in seen:
        seen.add(id(table))
        k, holder = table.parent
        table = ts[k]
        out.append([table.text[c] for c in tables.above(table, holder)])
    return [h for level in reversed(out) for h in level]


def _structure(
    t: TableCell,
    table: tables.Table,
    rc: tables.Cell,
    ts: tuple[tables.Table, ...] = (),
) -> list[str]:
    """Why the cell at `rc` isn't under `headings`, in `section` or in `row_groups`."""
    if not (t.headings or t.section or t.row_groups):
        return []
    out = []
    if (
        t.headings
        and not any(_under(t, table, cells) for cells in _heading_cells(t, table, rc))
        and not (
            table.parent is not None
            and ts
            and (lead := _outer_headings(table, ts))
            and any(
                _in_order(t.headings, [*lead, *(table.text[c] for c in cells)], t.max_diffs)
                for cells in _heading_cells(t, table, rc)
            )
        )
    ):
        out.append(f"not under the headings {' > '.join(t.headings)!r}")
    if t.row_groups:
        beside = [table.text[c] for c in tables.beside(table, rc)]
        if not _in_order(t.row_groups, beside, t.max_diffs):
            # Note: a group written as a row of its own over the rows it groups (one cell across the table, or
            # the only text of its row: a section row) is the outermost row group, before the cells beside
            above = tables.section(table, rc)
            if not above or not _in_order(t.row_groups, [*above, *beside], t.max_diffs):
                out.append(f"not in the row groups {' > '.join(t.row_groups)!r}")
    if t.section:
        want = t.section
        thr = _cell_threshold(want, t.max_diffs)
        run = tables.section(table, rc)
        # Note: a row that writes the test's section in every cell is that section row written without a
        # merge, in a second reading (the first still passes what it passed); another repeated row
        # (`Yes Yes`) is data. So a test that names `Yes` passes on a `Yes | Yes` row, which tests do not:
        # they name section labels.
        runs = [
            run,
            tables.section(
                table,
                rc,
                repeated=lambda x: _located(want, x, thr, t.section),
                key=(want, thr + 0.0, thr.k, t.section),
            ),
        ]
        groups = [table.text[c] for c in tables.beside_spanning(table, rc)]
        # Note: a section label printed on its own line above its row may fairly be written as that row's
        # first cell instead ("ADH-I intron 5 | 851 (703) | 306"): a long label set on a line of its own
        # still names the row below it.
        first = next((c for c in table.grid[min(table.covers[rc][0])] if c is not None), None)
        groups += [table.text[first]] if first is not None and first != rc else []
        in_run = any(_located(want, _joined(r[i:]), thr, t.section) for r in runs for i in range(len(r)))
        if not in_run and not any(_located(want, g, thr, t.section) for g in groups):
            out.append(f"not in the section {t.section!r} (nearest above: {' '.join(run) or 'none'!r})")
    return out


def _joined(cells: Sequence[str]) -> str:
    """The texts of `cells` joined by a space, each keeping its markup (`CellText.html`): a footnote mark in
    a section row is as free as one in a heading or a neighbour, which are read with their markup."""
    text = " ".join(cells)
    if not any(getattr(c, "html", "") for c in cells):
        return text
    joined = tables.CellText(text)
    joined.html = " ".join(getattr(c, "html", "") or html_lib.escape(c, quote=False) for c in cells)
    return joined


def _stand_in(table: tables.Table, c: tables.Cell, over: str) -> tables.Cell:
    """`c`, or when it's empty, the first non-empty cell walking `over` from it."""
    seen = {c}
    while not table.text.get(c, "").strip() and (nxt := getattr(table, over).get(c)):
        c = min(nxt)
        if c in seen:
            break
        seen.add(c)
    return c
