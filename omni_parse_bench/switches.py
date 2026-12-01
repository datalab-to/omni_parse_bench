"""Named switches: each rule of the scorer that changes a verdict can be turned on or off by name, so a
regrade of saved outputs can say which rule moved which verdict.

A switch is on when, in this order of precedence:

1. a `using(...)` block (or `set_all`) in this process says so;
2. the `OPB_SWITCHES` environment variable says so: `all`, `none`, or a comma list of names where `-name`
   turns one off (`all,-alt_text_out`; `visibility,cell_windows`);
3. its default says so.

Every default is off until the rules are released together; that is one change, to `DEFAULT_ON` below. A rule
that is off behaves as the scorer did before it.

    with switches.using(visibility=True): ...
    switches.on("visibility")

This module is the test and compatibility interface. The immutable policy value, the release path (every
switch on) and the frozen table of what each `OPB_SWITCHES` combination means are in `policy.py`.
"""

from __future__ import annotations

import contextlib
import contextvars
import functools
import os
from collections.abc import Iterable, Iterator, Mapping
from types import MappingProxyType
from typing import NamedTuple

# Set to True when the rules ship: every switch then defaults to on.
DEFAULT_ON = False


class Switch(NamedTuple):
    name: str
    what: str  # the rule, in a sentence
    step: int  # the step of the work that makes it do something (1 reader, 2 chain, 3 contract)
    wired: bool  # True when the scorer in this tree consults it; False when only the reader library does


_SWITCHES = (
    Switch(
        "visibility",
        "Text the page hides (`hidden`, `display:none`, `visibility:hidden`, `<template>`, "
        "`<noscript>`, `<input type=hidden>`) is not read.",
        1,
        True,
    ),
    Switch(
        "alt_text_out", "Image alt text is not page text; a figure contributes only its caption.", 1, True
    ),
    Switch(
        "cell_windows", "A window of text stops at a table cell: two cells never form one window.", 1, False
    ),
    Switch(
        "row_windows",
        "With `cell_windows`, a present or order window may still run across adjacent cells of ONE table "
        "row, "
        "the seam read as one blank (an empty cell between adds one); never across rows, never skipping a "
        "cell.",
        2,
        True,
    ),
    Switch(
        "sup_exponent",
        "A `<sup>` (or Unicode superscript) right after a digit is an exponent, part of "
        "the quantity, never a footnote mark.",
        1,
        False,
    ),
    Switch(
        "tokens",
        "Text is read as tokens at grapheme-cluster edges, by script class (Word, Qty, Sym, "
        "Mark, Wrap, ...), not as characters.",
        1,
        False,
    ),
    Switch(
        "leading_dot",
        "A decimal written without its integer part (`.5`, `-.5`, `$.50`) is one quantity, so a budget "
        "cannot drop its point; it equals only its own spelling (`.5` is not `0.5`).",
        4,
        False,
    ),
    Switch(
        "digit_exact",
        "A digit inside a word (`FY2023`, `COVID19`, `INDB0000161`, `CO₂`) is kept exact at any budget, as a "
        "quantity is: no edit inserts, deletes or changes it.",
        4,
        True,
    ),
    Switch(
        "marks_compared",
        "A bracket mark (`[12]`) that the gold and the page both carry is compared: `[12]` is not `[13]`. A "
        "mark only the page carries, or one the page lacks, is still free (`marks_free`).",
        4,
        True,
    ),
    Switch(
        "dash_signs",
        "An en dash, figure dash or other dash variant before a number is a minus sign as `-` and `−` are: "
        "the dashes are folded before the quantities are read, so `–3.31` is not a bare `3.31`.",
        4,
        False,
    ),
    Switch(
        "sup_digits",
        "A superscript digit written right after a letter in the page (`m<sup>2</sup>`, `Leng<sup>1</sup>`) "
        "is free to leave out, as a footnote mark is, and also serves as the digit of the gold's `m²` or "
        "`Leng¹`; a different digit is never matched.",
        4,
        True,
    ),
    Switch(
        "gold_glued_units",
        "A gold that spaces a number and its unit, `%` or currency sign (`10 kg`, `45 %`, `$ 45`) is also "
        "read glued (`10kg`): a page that glues them is faithful. A gold that glues them is not matched by "
        "a page that spaces them.",
        4,
        True,
    ),
    Switch(
        "unit_after_number",
        "A percent sign or a unit written after a number with one space or no-break space (`4.8 %`, "
        "`4.8 kg`, `4.8 °C`) is part of the quantity, as when glued: a gold `4.8` is not found in them, and "
        "the space inside costs one edit when the output adds it. Ambiguous words (`in`) bind only glued.",
        4,
        True,
    ),
    Switch(
        "number_on_chain",
        "A `number` argument is found as a text argument of no budget is, on the chain: the same reader, the "
        "same quantity, sign, unit and edge rules. The two paths give one verdict on one claim.",
        4,
        True,
    ),
    Switch(
        "anchor_wrap_joined",
        "A verbatim anchor that holds a wrapped word is found joined, not spaced: `Date of selfaware birth:` "
        "in `Date of self-<br>aware birth:`, never `Date of self aware birth:`.",
        4,
        True,
    ),
    Switch(
        "digit_runs",
        "The digits of a whole number are cells of their own, as the digits of a word are, so `12` and the "
        "digits of `A12` compare cell by cell: a number is found as the complete run of digits, never inside "
        "a longer one, and a space between two digits is neither inserted nor deleted.",
        4,
        True,
    ),
    Switch(
        "qty_space_free",
        "One space or no-break space inside a quantity (a number and its unit or percent sign) is no edit in "
        "either direction: `-4.8%` is found in `-4.8 %`, as `4.8 kg` is found in `4.8kg`.",
        4,
        True,
    ),
    Switch(
        "stray_lt",
        "A `<` before a letter that no `>` closes before the next `<` (or the end) is text, not a tag: the "
        "text after it stays visible (`if x <y then`, `p <q and Total due`).",
        4,
        True,
    ),
    Switch(
        "fullwidth_marks",
        "A full-width or ideographic full stop between two digits, or a comma before three digits (`12。34`, "
        "`1，234`, `1､234`), is the ASCII mark: the number reads as `12.34`, `1,234`.",
        4,
        True,
    ),
    Switch(
        "mark_space",
        "The space that follows a footnote mark left out of the reading is free: `Smith [12] and Jones` is "
        "`Smith and Jones` at Cased and Words, as when the mark and its space are one.",
        4,
        True,
    ),
    Switch(
        "gold_marks_kept",
        "A bracket footnote mark in the gold (`x[2] and y`) is part of its text: a page without it, or with "
        "another, does not hold it. A mark only the page carries stays free.",
        4,
        True,
    ),
    Switch(
        "bullet_free",
        "A bullet glyph that starts a line of the page is text, not dropped: a gold with it finds it, and "
        "a gold without it still finds the line (the bullet is free to leave out). An inline bullet stays "
        "text.",
        4,
        True,
    ),
    Switch(
        "math_across_markup",
        "A math span is read across inline markup: `$<b>U</b>$` and `<b>$</b>U$` are the span `$U$`; "
        "its markup is what its parts share.",
        4,
        True,
    ),
    Switch(
        "quantity_spec",
        "Numbers, dates, fractions, units and identifiers are read as the signed quantity spec v1 says, by "
        "`quantity.py`; off reads as the earlier scorer does.",
        4,
        True,
    ),
    Switch(
        "wrap_flat",
        "A word broken at a hyphen and a space on one line (`develop- ers`, `self- aware`) is read as a word "
        "wrapped at a line end: the hyphen is free to keep or drop, in the gold and in the output.",
        4,
        True,
    ),
    Switch(
        "final_sigma",
        "At Words the Greek final sigma `ς` is the sigma `σ`, as the capital `Σ` has one lower case: "
        "`ΚΟΣΜΟΣ` is `κοσμος`.",
        4,
        True,
    ),
    Switch(
        "wrap_edge",
        "The two halves of a word wrapped at a hyphen (`non-⏎toxic`) are not word edges: `toxic` is not "
        "found in it, as it is not in `non-toxic`.",
        4,
        True,
    ),
    Switch(
        "glue_edges",
        "A window may start or end inside an output word at the seam of two glued non-Latin words (a "
        "lower-case letter then an upper-case one): a missing space at the gold's own boundary does not hide "
        "it. Latin camel case, a letter next to a digit and any other cut inside a word still fail "
        "(`word_edges`).",
        4,
        True,
    ),
    Switch(
        "cjk_latin_space",
        "A space between a Han, kana or Hangul character and a Latin letter or digit is free in the output "
        "from Cased on (as the gold's spaces are), like the inner spaces of a Hangul phrase; Text keeps it.",
        4,
        True,
    ),
    Switch(
        "qty_spaced_suffix",
        "One space between a number and a CJK magnitude (`万`, `萬`, `億`, `亿`, ...) does not change the "
        "quantity (`2100 万` and `2100万` are one spelling); a spaced Latin unit stays a word.",
        4,
        False,
    ),
    Switch(
        "qty_suffix_across_sup",
        "After the exponent of a unit (`M-1s-1`, `M<sup>-1</sup>s<sup>-1</sup>`) a unit word is the next "
        "unit, not a suffix of the exponent: both spellings read `M`, `-1`, `s`, `-1`.",
        4,
        False,
    ),
    Switch(
        "unit_exponent_dash",
        "The minus of a unit exponent (`kg-1`, `kg{-1}`, `kg^{-1}`, `kg<sup>-1</sup>`) is a symbol, as in "
        "`kg-1`, and the exponent keeps its sign: `kg{-1}` is never `kg{1}`.",
        4,
        False,
    ),
    Switch(
        "math_spans",
        "A math span written in the text of an output (`$..$`, `$$..$$`, `\\(..\\)`, `\\[..\\]`) "
        "is one `Math` "
        "token carrying its source, as a `<math>` element is, not a run of words and symbols.",
        4,
        False,
    ),
    Switch(
        "region_blank",
        "A blank field's label outside a table cell is read on the chain's region relation: each copy of the "
        "label opens a region to the next stop or label, blank when it holds only white space and "
        "placeholder "
        "symbols (the printed mask once). Cells keep the grid reading.",
        4,
        True,
    ),
    Switch(
        "text_fold",
        "The Id to Text fold (compatibility forms, typography, invisible characters, leaders, look-alike "
        "symbols) is applied once, between the quantity scan and word tokenization.",
        2,
        False,
    ),
    Switch(
        "chain",
        "A `present` text test and an `order` test are matched on the normalizer chain (Id, Text, Cased, "
        "Words) by the one "
        "distance, in place of the old fold, squeeze retries and number guard. The rules below are the "
        "chain's own; with `chain` off none of them is read.",
        2,
        True,
    ),
    Switch(
        "label_order",
        "`layout_absent` reads the label order: a block whose label is at most a forbidden kind counts "
        "(`list` and `form` are at most `text`). Off: a label is compared as written.",
        3,
        True,
    ),
    Switch(
        "region",
        "`verbatim` reads its region on the chain: anchors are copies at token edges, each opening anchor "
        "pairs "
        "with the first end after it (another opening anchor before it leaves the first unclosed), and the "
        "region equals the content as a whole at Text, case kept, across table cells.",
        3,
        True,
    ),
    Switch(
        "region_underscore",
        "In a `verbatim` region (with `region` on) a run of underscores that touches no word or number is "
        "not compared, in the region or the content: a line printed to write on, a printed mask.",
        3,
        True,
    ),
    Switch(
        "region_bullet",
        "In a `verbatim` region (with `region` on) a bullet glyph before a space is not compared, in the "
        "region or the content: a list's mark.",
        3,
        True,
    ),
    Switch("word_edges", "A match starts and ends at token edges: `Total` is not in `Totally`.", 2, False),
    Switch(
        "space_one_sided",
        "From Cased on a space of the gold is free, a space of the output is not: `Total Due` matches "
        "`TotalDue`, `therapist` does not match `the rapist`. Off: spaces are free on both sides.",
        2,
        False,
    ),
    Switch(
        "space_charged",
        "Every space edit costs one at every level, deleting a gold space as "
        "inserting one (`Total Due` does not match `TotalDue` at k0); free stay a space beside a Mark, "
        "between or "
        "beside unspaced scripts and Han/kana/Hangul, a space inside a quantity, a line break and a line-end "
        "wrap.",
        2,
        True,
    ),
    Switch(
        "space_charged_words",
        "The space charge reads only at a seam whose two sides are letters or digits of any script "
        "(`Total Due`, `30 price` cost one at k0); a space beside punctuation, a bracket or a "
        "symbol (`M (SD)`, `8.8 \u00b1 9.7`, `( n = 2878)`) is free both ways at every "
        "point. Alone it turns this narrower law on; with `space_charged` it wins.",
        2,
        True,
    ),
    Switch(
        "window_edges",
        "Inside a Code a window may start or end at a letter|non-letter boundary, never inside a digit run: "
        "the part "
        "between two edges is read by its own roles (`-5` holds in `x-5`, `\u00be` in `a\u00be`); a fraction "
        "glyph glued "
        "to a letter keeps its glyph in the reading. Off: a window edge is a token edge.",
        4,
        True,
    ),
    Switch(
        "separator_dash",
        "A `-`, U+2010 or U+2011 with a blank on both sides, after a Word or a Number, is a separator, not a "
        "Sign "
        "(`D - 1/NRMC` matches `D-1/NRMC` at a small k; `D - 1` and `D -1` stay two roles). Off: the spaced "
        "Sign of SS1.",
        1,
        True,
    ),
    Switch(
        "osa",
        "A swap of two neighbouring characters is one edit (OSA); off: it is two (Levenshtein).",
        2,
        False,
    ),
    Switch(
        "qty_atomic",
        "A quantity is atomic: any edit that touches one costs more than any budget, so `10kg` never "
        "matches `10mg`. Off: its characters are edited like any others.",
        2,
        False,
    ),
    Switch(
        "order_own_diffs",
        "The two args of an `order` test may carry different `max_diffs`, each arg keeping its own budget. "
        "Off: the args of one test share `max_diffs` and a test whose args differ is refused, as at 1.9.0.",
        3,
        True,
    ),
    Switch("marks_free", "From Cased on a footnote mark is deleted from gold and output.", 2, False),
    Switch(
        "wrap_free", "A hyphen wrapped over a line end is free in the output, or equals a gold `-`.", 2, False
    ),
    Switch(
        "break_free",
        "A line or block break matches a gold space at no cost, and from Cased on may be deleted.",
        2,
        False,
    ),
    Switch(
        "table_grid_whatwg",
        "A table's grid follows the WHATWG table model: a cell takes the first free slot, and where it "
        "overlaps an earlier cell that cell keeps its slots and its rowspan is never cut short. Off: a later "
        "colspan cuts an earlier rowspan short.",
        3,
        True,
    ),
    Switch(
        "table_html5_parse",
        "Tables are built from the one WHATWG (html5lib) parse the reader uses, so a stray `<` "
        "(`<td><High school</td>`) cuts the same cells there as in the page. Off: a lenient html.parser "
        "read.",
        3,
        True,
    ),
    Switch(
        "table_newline_space",
        "A raw newline in a table cell's source is whitespace, not a line break: only `<br>` and block "
        "elements "
        "make lines in a cell (T1.2). Off: the newline is kept as a line break in the cell's text.",
        3,
        True,
    ),
    Switch(
        "table_section_own_cells",
        "A section row is read from the cells that start in the row, not the cells a rowspan carries into "
        "it: "
        "one own cell over two or more columns reaching the last, or an own first cell with the only text "
        "beside "
        "empty own cells. Off: a carried cell hides the row's label.",
        3,
        True,
    ),
)
SWITCHES: dict[str, Switch] = {s.name: s for s in _SWITCHES}
# measurement-only switches (never part of `all`, asked for by name): none now, `space_charged` and
# `space_charged_words` joined `all` in 1.10.0
MEASUREMENT: frozenset[str] = frozenset()

_override: contextvars.ContextVar[Mapping[str, bool]] = contextvars.ContextVar(
    "opb_switches", default=MappingProxyType({})
)


def _environment() -> dict[str, bool]:
    """The state `OPB_SWITCHES` asks for; names it does not mention are absent (they keep their default)."""
    return _parsed(os.environ.get("OPB_SWITCHES", ""))


@functools.lru_cache(maxsize=32)
# keyed by the string: `on()` runs in the scorer's inner loop (never mutated)
def _parsed(text: str) -> dict[str, bool]:
    out: dict[str, bool] = {}
    for part in text.replace(" ", "").split(","):
        if not part:
            continue
        if part in ("all", "none"):
            out = {n: part == "all" and n not in MEASUREMENT for n in SWITCHES}
            continue
        name = part.removeprefix("-")
        if name not in SWITCHES:
            raise ValueError(f"OPB_SWITCHES: unknown switch {name!r}; known: {sorted(SWITCHES)}")
        out[name] = not part.startswith("-")
    return out


_pinned: contextvars.ContextVar[Mapping[str, bool]] = contextvars.ContextVar(
    "opb_switches_pinned", default=MappingProxyType({}),
)


@contextlib.contextmanager
def pinned(**named: bool) -> Iterator[None]:
    """Like `using`, but beaten by nothing inside the block (not by `set_all`): a test of an older reading of
    one rule."""
    for name in named:
        if name not in SWITCHES:
            raise KeyError(f"unknown switch {name!r}; known: {sorted(SWITCHES)}")
    token = _pinned.set({**_pinned.get(), **named})
    try:
        yield
    finally:
        _pinned.reset(token)


def on(name: str) -> bool:
    """Whether the rule `name` is in force."""
    if name not in SWITCHES:
        raise KeyError(f"unknown switch {name!r}; known: {sorted(SWITCHES)}")
    if name in _pinned.get():
        return _pinned.get()[name]
    state = _override.get()
    if name in state:
        return state[name]
    env = _environment()
    if name in env:
        return env[name]
    return DEFAULT_ON and name not in MEASUREMENT


def enabled(names: Iterable[str]) -> frozenset[str]:
    """The ones of `names` that are in force: `on` for each, with the pinned, override and environment states
    read once (a rule set is asked for in the scorer's inner loop)."""
    pinned, state = _pinned.get(), _override.get()
    if not pinned and not state and isinstance(names, tuple):
        return _enabled_by_environment(names, os.environ.get("OPB_SWITCHES", ""), DEFAULT_ON)
    return _enabled(names, pinned, state, _environment(), DEFAULT_ON)


@functools.lru_cache(maxsize=256)
# no pin, no override: the string decides
def _enabled_by_environment(names: tuple[str, ...], text: str, default: bool) -> frozenset[str]:
    return _enabled(names, {}, {}, _parsed(text), default)


def _enabled(
    names: Iterable[str],
    pinned: Mapping[str, bool],
    state: Mapping[str, bool],
    env: Mapping[str, bool],
    default: bool,
) -> frozenset[str]:
    out = []
    for name in names:
        if name not in SWITCHES:
            raise KeyError(f"unknown switch {name!r}; known: {sorted(SWITCHES)}")
        if name in pinned:
            hit = pinned[name]
        elif name in state:
            hit = state[name]
        elif name in env:
            hit = env[name]
        else:
            hit = default and name not in MEASUREMENT
        if hit:
            out.append(name)
    return frozenset(out)


def state() -> dict[str, bool]:
    """Every switch and whether it is on."""
    return {name: on(name) for name in SWITCHES}


@contextlib.contextmanager
def using(**named: bool) -> Iterator[None]:
    """Sets the named switches for the block; the others keep their state."""
    for name in named:
        if name not in SWITCHES:
            raise KeyError(f"unknown switch {name!r}; known: {sorted(SWITCHES)}")
    token = _override.set({**_override.get(), **named})
    try:
        yield
    finally:
        _override.reset(token)


@contextlib.contextmanager
def set_all(value: bool) -> Iterator[None]:
    """Every switch on (or off) for the block."""
    with using(**{n: value and n not in MEASUREMENT for n in SWITCHES}):
        yield
