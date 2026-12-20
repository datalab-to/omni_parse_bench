"""The typed claim contract as one table: what each test type reads, claims, compares, quantifies over and
requires of an output. `tests.py` reads this table for a test's roles, and `docs/scoring/schema.md` is
rendered from it (`render`); a test fails when they differ.

A row is a small record:

    reads       the output the test grades (`vocab.READS`)
    roles       the roles of its args; `required` are the ones a test must give
    projection  what the test sees of the output: flat text, the grid, blocks, marks, math
    point       the point of the normalizer chain its claim is read at (`chain.py`); locators read Words
    relation    how witnesses are built from the args
    quantifier  over the witnesses: exists, unique, all, not_exists, count, or a locator and no claim
    budget      where the edit budget comes from
    gate        what an empty (supplied) output means: `fail`, `blank` (a bare negative test: it passes an
                output with nothing in it, as it passes any output without the reading it forbids) or `count`
                (the statistic decides)
    unit        what a window of the claim may cross

A missing output (`html` or `blocks` absent or null) fails every row. Rows of one type that differ in a
setting (`present` with `absent`, `blank_after`) are listed separately; `variant` names a test's row.
"""

from typing import Any, NamedTuple

from omni_parse_bench.reading import classes, views
from omni_parse_bench.reading.classes import FOOTNOTE_MARKS


def is_content_tag(tag: str) -> bool:
    """`tag` is a language, script, century or region tag."""
    return any(
        r.fullmatch(tag)
        for r in (classes.LANG_TAG, classes.SCRIPT_TAG, classes.CENTURY_TAG, classes.REGION_TAG)
    )


class Mark(NamedTuple):
    """One test's verdict on one output: whether it passed, and why not."""

    passed: bool
    why: str


def mark(passed: bool, why: str = "") -> Mark:
    """Build a `Mark`, keeping `why` only when the test fails."""
    return Mark(passed, "" if passed else why)


class Text(NamedTuple):
    """A text claim arg: `text`, edit budget `max_diffs`, optional `place`, and `exact_case`."""
    text: str
    max_diffs: int
    place: tuple[views.Box, ...] = ()
    exact_case: bool = False


class Number(NamedTuple):
    """A number claim arg as printed, e.g. `"1,240.00"` or `"-4.8%"`."""
    number: str


class Latex(NamedTuple):
    """An equation claim arg, as LaTeX."""
    latex: str


Arg = Text | Number | Latex


class Present(NamedTuple):
    content: Arg


class Absent(NamedTuple):
    content: Text


class BlankField(NamedTuple):
    content: Text
    printed: Text | None = None
    stops: tuple[Text, ...] = ()


# Guard and absent-claim defaults (docs/scoring/laws.md#the-text-guards-judge-the-page-outside-figure-regions,
# docs/scoring/present-absent.md).
ABSENT_MIN_WORDS = 2
ABSENT_MIN_CHARS = 8
ABSENT_MAX_DIFFS_SHARE = 0.25

DEFAULTS: dict[str, dict[str, int]] = {
    "no_excess_repeats": {"min_run": 16},
    "no_invented_text": {"run": 40, "min_span": 10, "edit_rate": 10},
    "page_near_empty": {"max_cells": 0},
    "empty_cell_ratio": {"min_cells": 20},
}

EXISTS, UNIQUE, ALL, NOT_EXISTS, COUNT, LOCATOR_NOT = (
    "exists",
    "unique",
    "all",
    "not_exists",
    "count",
    "locator_and_not_exists",
)
QUANTIFIERS = (EXISTS, UNIQUE, ALL, NOT_EXISTS, COUNT, LOCATOR_NOT)
FAIL, BLANK, COUNTED = "fail", "blank", "count"
GATES = (FAIL, BLANK, COUNTED)


class Row(NamedTuple):
    type: str  # the test type
    name: str  # the row's name: the type, or `type.setting`
    family: str
    reads: str
    roles: tuple[str, ...]
    required: tuple[str, ...]
    projection: str
    point: str
    relation: str
    quantifier: str
    budget: str
    gate: str


RELATIONS = ("up", "down", "left", "right", "top_heading", "left_heading", "right_heading")


def _row(
    type,
    name,
    family,
    reads,
    roles,
    required,
    projection,
    point,
    relation,
    quantifier,
    budget,
    gate,
) -> Row:
    return Row(
        type,
        name,
        family,
        reads,
        tuple(roles),
        tuple(required),
        projection,
        point,
        relation,
        quantifier,
        budget,
        gate,
    )


def _rows_text_claims() -> tuple[Row, ...]:
    return (
        _row(
            "present",
            "present",
            "text",
            "html",
            ("content",),
            ("content",),
            "flat",
            "Words (Cased with exact_case)",
            "match_k(content)",
            EXISTS,
            "content",
            FAIL,
        ),
        _row(
            "present",
            "present.number",
            "text",
            "html",
            ("content",),
            ("content",),
            "flat",
            "Words",
            "match_0(one Qty)",
            EXISTS,
            "0",
            FAIL,
        ),
        _row(
            "present",
            "present.latex",
            "text",
            "html",
            ("content",),
            ("content",),
            "math, then flat with math as symbols",
            "off chain (KaTeX)",
            "contiguous symbol sequence at symbol edges",
            EXISTS,
            "0",
            FAIL,
        ),
    _row(
        "absent",
        "absent",
        "text",
        "html",
        ("content",),
        ("content",),
        "flat",
        "Words",
        "match_k(content)",
        NOT_EXISTS,
        "at most a quarter of the content",
        BLANK,
    ),
    _row(
        "blank_field",
        "blank_field",
        "text",
        "html",
        ("label", "printed", "stops"),
        ("label",),
        "flat",
        "Words",
        "anchors = copies of the label; region(label to next stop) eq_0 empty or printed",
        ALL,
        "0",
        FAIL,
    ),
    )


def _rows_order_and_guards() -> tuple[Row, ...]:
    return (
        _row(
            "order",
            "order",
            "text",
        "html",
        ("before", "after"),
        ("before", "after"),
        "flat",
        "Words",
        "(w_b, w_a), w_b before w_a, each match at its own budget",
        EXISTS,
        "before, after",
        FAIL,
    ),
    _row(
        "repeat",
        "repeat",
        "text",
        "html",
        ("content", "count"),
        ("content", "count"),
        "flat",
        "Words",
        "match_0(content); selection",
        COUNT,
        "0",
        COUNTED,
    ),
    _row(
        "page_near_empty",
        "page_near_empty",
        "text",
        "html",
        ("max",),
        ("max",),
        "flat outside figure regions",
        "Id",
        "content cells (letters and digits)",
        COUNT,
        "",
        COUNTED,
    ),
    _row(
        "no_excess_repeats",
        "no_excess_repeats",
        "text",
        "html",
        ("content",),
        ("content",),
        "flat outside figure regions",
        "Words",
        "min_run-cell runs written twice, each cell over its gold count; spaced scripts only",
        NOT_EXISTS,
        "0",
        BLANK,
    ),
    _row(
        "no_invented_text",
        "no_invented_text",
        "text",
        "html",
        ("content", "extra"),
        ("content",),
        "flat outside figure regions, outside tables or only tables by scope",
        "Words (the roles of present swapped: output spans located in the gold)",
        "runs of content cells of the output that no covered window holds",
        NOT_EXISTS,
        "one edit per edit_rate content cells of a window",
        BLANK,
    ),
    )


def _rows_tables() -> tuple[Row, ...]:
    return (
        _row(
            "table_cell",
            "table_cell",
            "tables",
            "html",
            ("cell", "headings", "section", "row_groups", *RELATIONS),
            ("cell",),
            "grid",
            "Words",
            "anchor line eq_k cell; every role has a witness line",
            EXISTS,
            "one, shared by the cell and its roles",
            FAIL,
        ),
        _row(
            "table_cell",
            "table_cell.shape",
            "tables",
            "html",
            ("cell", "headings", "section", "row_groups", *RELATIONS),
            ("cell",),
            "grid",
            "Words",
            "as table_cell, plus a blank side (`empty`) or no text beyond (`end`) for each anchor",
            ALL,
            "one, shared by the cell and its roles",
            FAIL,
        ),
    _row(
        "layout_kind",
        "layout_kind",
        "layout",
        "blocks",
        ("content", "kind"),
        ("content", "kind"),
        "blocks",
        "off chain (label order)",
        "the holder of place has label <= expected",
        UNIQUE,
        "",
        FAIL,
    ),
    _row(
        "layout_absent",
        "layout_absent",
        "layout",
        "blocks",
        ("kinds",),
        ("kinds",),
        "blocks",
        "off chain (label order)",
        "a block whose label <= a forbidden kind",
        NOT_EXISTS,
        "",
        BLANK,
    ),
    _row(
        "max_tables",
        "max_tables",
        "tables",
        "html",
        ("max",),
        ("max",),
        "markup",
        "off chain",
        "table elements",
        NOT_EXISTS,
        "",
        BLANK,
    ),
    )


def _rows_format_and_stats() -> tuple[Row, ...]:
    return (
        _row(
            "empty_cell_ratio",
            "empty_cell_ratio",
            "tables",
            "html",
            ("max",),
            ("max",),
            "grid",
            "off chain",
            "blank slots over all slots of a table (min_cells or more, 20 when unset)",
            NOT_EXISTS,
            "",
            BLANK,
        ),
        _row(
            "no_block_in_cell",
            "no_block_in_cell",
            "tables",
            "html",
            (),
            (),
            "markup",
            "off chain",
            "block markup in a cell",
            NOT_EXISTS,
            "",
            BLANK,
        ),
        _row(
            "table_shape",
            "table_shape",
            "tables",
            "html",
            ("anchors", "cols", "rows"),
            ("anchors", "cols", "rows"),
            "grid",
            "Words",
            "the tables holding the most anchors (cell claims) have a column count and a row count in range",
            ALL,
            "one, shared by the anchors",
            FAIL,
        ),
        _row(
            "list_markers",
            "list_markers",
            "format",
            "html",
            ("items",),
            ("items",),
            "markup lines",
            "Words (text located by the chain; levels and bullets are markup)",
            "each item is a line, in order, of an ol item or after a written bullet",
            ALL,
            "0",
            FAIL,
        ),
        _row(
            "heading_levels",
            "heading_levels",
            "format",
            "html",
            ("headings", "depths"),
            ("headings", "depths"),
            "markup headings",
            "Words (text located by the chain; levels and bullets are markup)",
            "each text is a heading element; the levels order as the gold's depths",
            ALL,
            "0",
            FAIL,
        ),
    )


def _rows_figures_and_layout() -> tuple[Row, ...]:
    return (
        _row(
            "figure_text",
            "figure_text",
            "figure",
        "html",
        ("content",),
        ("content",),
        "flat with image alt text",
        "Words (Cased with exact_case)",
        "match_k(content), as present; a number or latex as present reads it",
        EXISTS,
        "content",
        FAIL,
    ),
    _row(
        "alt_text",
        "alt_text",
        "figure",
        "html",
        (),
        (),
        "markup",
        "off chain",
        "an image with no alt text that draws",
        NOT_EXISTS,
        "",
        BLANK,
    ),
    _row(
        "format",
        "format",
        "format",
        "html",
        ("before", "span", "after", "marks"),
        ("span", "marks"),
        "marks",
        "Words (the context located by the chain; marks are markup)",
        "context match; the span carries the marks; no spill",
        EXISTS,
        "0",
        FAIL,
    ),
    _row(
        "format",
        "format.absent",
        "format",
        "html",
        ("before", "span", "after", "marks"),
        ("span", "marks"),
        "marks",
        "Words (the context located by the chain; marks are markup)",
        "context match (locator); the span carries a mark the test says is off (claim)",
        LOCATOR_NOT,
        "0",
        FAIL,
    ),
    )


ROWS: tuple[Row, ...] = (
    *_rows_text_claims(),
    *_rows_order_and_guards(),
    *_rows_tables(),
    *_rows_format_and_stats(),
    *_rows_figures_and_layout(),
)

# The reader-uniformity law (docs/scoring/reader.md, "Who reads how"): a row that reads text reads it on the
# chain, or says here why not, from this fixed list. Any text a row locates goes through chain matching.
MATH, STRUCTURE = "math-semantics", "structure-only"
REASONS = {
    MATH: "equations are compared by what KaTeX renders, not as text",
    STRUCTURE: "reads markup, counts or labels, not text",
}
OFF_CHAIN: dict[str, str] = {
    "present.latex": MATH,
    "layout_kind": STRUCTURE,
    "layout_absent": STRUCTURE,
    "max_tables": STRUCTURE,
    "empty_cell_ratio": STRUCTURE,
    "no_block_in_cell": STRUCTURE,
    "alt_text": STRUCTURE,
}

# Regimes inside a row that is on the chain: by design, a part of its reading is not the chain's word-level
# window (docs/scoring/format.md). Each names its row and the rule it follows instead.
REGIMES: dict[str, tuple[str, str]] = {
    "format span edges inside a word": (
        "format",
        "the span of a format test may start or end inside a word of the page (`con<b>cat</b>enate`): the "
        "context only locates it, blanks free, and the span's own text is a claim, read as present reads a "
        "text with its word edges relaxed (a sign, a digit separator, a currency sign, a blank between "
        "digits "
        "and a footnote dagger of the span must be on the page as written)",
    ),
    "format symbol span": (
        "format",
        f"a span made only of footnote symbols ({', '.join(f'`{c}`' for c in FOOTNOTE_MARKS)}) has no "
        "letter or "
        "digit: it is read on the symbols themselves, located by the context around it",
    ),
}

SCHEMA: dict[str, Row] = {r.name: r for r in ROWS}
TYPES = tuple(dict.fromkeys(r.type for r in ROWS))
BASE: dict[str, Row] = {r.type: r for r in reversed(ROWS)}  # the type's first row


# Label order: `list` and `form` are at most `text`; `caption` and `footnote` are their own roles.
LABEL_BELOW = {"text": frozenset({"list", "form"})}


def label_le(label: str, kind: str) -> bool:
    return label == kind or label in LABEL_BELOW.get(kind, frozenset())


def below(kind: str) -> frozenset[str]:
    """Every label at most `kind`, itself included."""
    return LABEL_BELOW.get(kind, frozenset()) | {kind}


def variant(test_type: str, params: Any) -> Row:
    """The row of a test: the type's row, or the one its setting selects."""
    if isinstance(params, Absent):
        return SCHEMA["absent"]
    if isinstance(params, BlankField):
        return SCHEMA["blank_field"]
    if isinstance(params, Present):
        if isinstance(params.content, Number):
            return SCHEMA["present.number"]
        if isinstance(params.content, Latex):
            return SCHEMA["present.latex"]
        return SCHEMA["present"]
    if test_type == "table_cell" and params.shapes:
        return SCHEMA["table_cell.shape"]
    if test_type == "format" and params.absent:
        return SCHEMA["format.absent"]
    return BASE[test_type]


def roles() -> dict[str, tuple[str, ...]]:
    return {t: BASE[t].roles for t in TYPES}


def required() -> dict[str, tuple[str, ...]]:
    return {t: BASE[t].required for t in TYPES}


def _level_term(point: str) -> str:
    """The name the pages give a match level: the chain's `Words` is the folded level, `Cased` the cased."""
    return point.replace("Words", "Folded").replace("Cased", "cased")


def render() -> str:
    """docs/scoring/schema.md's table, one line per row."""
    head = (
        "| row | reads | projection | match level | relation | quantifier | budget | "
        "page check on an empty output |",
        "|---|---|---|---|---|---|---|---|",
    )
    body = (
        f"| {r.name} | {r.reads} | {r.projection} | {_level_term(r.point)} | {r.relation} | "
        f"{r.quantifier} | "
        f"{r.budget or '-'} | {r.gate} |"
        for r in ROWS
    )
    return "\n".join((*head, *body)) + "\n"
