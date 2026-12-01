"""One runner per test type, and the registry that maps a test's `test_type` to it (`TYPES`).

A test type is the structure a test checks (`present`: the content is found; `order`: found before;
`table_cell`: found in a cell, under its headings). It is a NamedTuple of parameters and a runner, a pure
function of the parameters and one output's view, returning whether the test passed and, if not, why.
HTML test types read a `views.Html`; layout test types read a tuple of `views.Block`s. A test type's
constants (a threshold, a fill ratio) are module constants here, never parameters.
"""
from __future__ import annotations

import functools
import html as html_lib
import re
import unicodedata
from collections.abc import Callable, Sequence
from typing import Any, Literal, NamedTuple

from rapidfuzz import fuzz

from omni_parse_bench import (
    marks, normalize, quantity, reader, tables, views,
)
from omni_parse_bench.scorers.unit_tests import (
    blank_fields, empty_page, layout_format, no_excess, schema, verbatim,
)
from omni_parse_bench.scorers.unit_tests.text_claims import (
    Number, Order, Present, Text, absent, found, order,
)

# Note: a ratio test (table_cell, or present's first pass) allowing k edits in an n-character string
# passes at ratio 1 - k/n, and rapidfuzz returns exactly that ratio for k substitutions, which in binary lands
# a hair under it.
EPS = 1e-9
TABLE_MIN_RATIO = 0.5
Box = views.Box
Block = views.Block
Mark = tuple[bool, str]                            # passed, and why not


# --------------------------------------------------------------------------- text




















def present(t: Present, v: views.Html) -> Mark:
    if t.absent:
        return absent(t, v)
    return blank_fields.blank_after(t, v) if t.blank_after else found(t.content, v)


# --------------------------------------------------------------------------- known-wrong readings









# --------------------------------------------------------------------------- blank form fields





































class Repeat(NamedTuple):
    content: Text | Number      # a `Text` is counted as whole words, a `Number` as `present` finds one
    expected_count: int


def repeat(t: Repeat, v: views.Html) -> Mark:
    """Count non-overlapping places where present finds the same claim."""
    from omni_parse_bench import chain

    text = t.content.number if isinstance(t.content, Number) else t.content.text
    point = chain.CASED if isinstance(t.content, Text) and t.content.exact_case else chain.WORDS
    gold, out = chain.tokens_of_gold(text), chain.tokens_of_output(v.html)
    windows = sorted(chain.windows(gold, out, point, 0), key=lambda w: (w.first, w.last))
    count, end = 0, -1
    for window in windows:
        if window.first > end:
            count += 1
            end = window.last
    return _mark(count == t.expected_count, f"{text[:50]!r} appears {count}x, not {t.expected_count}x")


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
    if n is None:
        raise ValueError(f"invalid repeat number: {text!r}")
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














# --------------------------------------------------------------------------- negative tests need an output


def negative(params: Any) -> bool:
    """Whether a test only says what the output must not hold, so that an empty output passes it by writing
    nothing: the rows of `schema` whose gate is `blank` (`present` with `{"absent": true}`,
    `no_excess_repeats`, `layout_absent`). Every other type needs a positive reading (its text, cell, anchor
    or kind) and fails an empty output already."""
    kinds = {Present: "present", no_excess.NoExcessRepeats: "no_excess_repeats",
             layout_format.LayoutAbsent: "layout_absent"}
    name = kinds.get(type(params))
    return name is not None and schema.variant(name, params).gate == schema.BLANK


def silent(view: Any) -> bool:
    """Whether the output holds nothing a reader sees: an html output with no characters outside image alt
    text (`page_near_empty` at 0, so an image alone is silent), a blocks output with no block."""
    return empty_page.characters(view) == 0 if isinstance(view, views.Html) else not view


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
































# --------------------------------------------------------------------------- repeated text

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








# --------------------------------------------------------------------------- layout












# --------------------------------------------------------------------------- format






# --------------------------------------------------------------------------- registry

Runner = Callable[[Any, Any], Mark]

TYPES: dict[str, tuple[type, Runner]] = {
    "present": (Present, present),
    "order": (Order, order),
    "repeat": (Repeat, repeat),
    "page_near_empty": (empty_page.PageNearEmpty, empty_page.page_near_empty),
    "verbatim": (verbatim.Verbatim, verbatim.verbatim),
    "no_excess_repeats": (no_excess.NoExcessRepeats, no_excess.no_excess_repeats),
    "table_cell": (TableCell, table_cell),
    "layout_kind": (layout_format.LayoutKind, layout_format.layout_kind),
    "layout_absent": (layout_format.LayoutAbsent, layout_format.layout_absent),
    "format": (layout_format.Format, layout_format.format_mark),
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




