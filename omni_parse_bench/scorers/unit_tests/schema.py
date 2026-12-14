"""The typed claim contract as one table: what each test type reads, claims, compares, quantifies over and
requires of an output. The code reads this table (`tests.py` for a test's roles, `runners.py` for the gate on
an empty output), and docs/scoring/schema.md is rendered from it (`render`); a test fails when they differ.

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
from omni_parse_bench.reading.classes import FOOTNOTE_MARKS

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
    unit: str


_REL = ("up", "down", "left", "right", "top_heading", "left_heading", "right_heading")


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
    unit="block",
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
        unit,
    )


ROWS: tuple[Row, ...] = (
    _row(
        "present",
        "present",
        "text",
        "html",
        ("content", "printed", "stops"),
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
        ("content", "printed", "stops"),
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
        ("content", "printed", "stops"),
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
        "flat + grid",
        "Text",
        "anchors = copies of the label; region(label to next stop) eq_0 empty or printed",
        ALL,
        "0",
        FAIL,
    ),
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
        ("content",),
        ("content",),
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
        (),
        (),
        "flat",
        "Id",
        "visible characters",
        COUNT,
        "",
        COUNTED,
    ),
    _row(
        "verbatim",
        "verbatim",
        "text",
        "html",
        ("start", "end", "content"),
        (),
        "flat",
        "Text",
        "anchors = copies of start; region(start to its paired end) eq_k content",
        ALL,
        "content",
        FAIL,
    ),
    _row(
        "no_excess_repeats",
        "no_excess_repeats",
        "text",
        "html",
        ("content",),
        ("content",),
        "flat minus math",
        "Words (own run count)",
        "16-word runs repeated over their gold count; spaced scripts only",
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
        "flat, figures but their caption",
        "off chain (letters, after the Text fold)",
        "40-letter runs of the output that the page's text (content, extra) does not hold",
        NOT_EXISTS,
        "one edit per ten letters of a cell",
        BLANK,
    ),
    _row(
        "table_cell",
        "table_cell",
        "tables",
        "html",
        ("cell", "headings", "section", "row_groups", *_REL),
        ("cell",),
        "grid",
        "Words",
        "anchor line eq_k cell; every role has a witness line",
        EXISTS,
        "one, shared by the cell and its roles",
        FAIL,
        "cell",
    ),
    _row(
        "table_cell",
        "table_cell.shape",
        "tables",
        "html",
        ("cell", "headings", "section", "row_groups", *_REL),
        ("cell",),
        "grid",
        "Words",
        "as table_cell, plus a blank side (`empty`) or no text beyond (`end`) for each anchor",
        ALL,
        "one, shared by the cell and its roles",
        FAIL,
        "cell",
    ),
    _row(
        "layout_kind",
        "layout_kind",
        "layout",
        "blocks",
        ("content",),
        ("content",),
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
        (),
        (),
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
        (),
        (),
        "markup",
        "off chain",
        "table elements",
        NOT_EXISTS,
        "",
        BLANK,
        "cell",
    ),
    _row(
        "empty_cell_ratio",
        "empty_cell_ratio",
        "tables",
        "html",
        (),
        (),
        "grid",
        "off chain",
        "empty cells over all cells of a table (20 or more)",
        NOT_EXISTS,
        "",
        BLANK,
        "cell",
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
        "cell",
    ),
    _row(
        "list_markers",
        "list_markers",
        "format",
        "html",
        ("items",),
        ("items",),
        "markup lines",
        "Words (text located by the chain; levels and markers are markup)",
        "each item is a line, in order, of an ol item or after a written marker",
        ALL,
        "0",
        FAIL,
    ),
    _row(
        "heading_levels",
        "heading_levels",
        "format",
        "html",
        ("headings",),
        ("headings",),
        "markup headings",
        "Words (text located by the chain; levels and markers are markup)",
        "each text is a heading element; the levels order as the gold's depths",
        ALL,
        "0",
        FAIL,
    ),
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
        "min_alt_images",
        "min_alt_images",
        "figure",
        "html",
        (),
        (),
        "markup",
        "off chain",
        "images with non-blank alt text",
        COUNT,
        "",
        FAIL,
    ),
    _row(
        "format",
        "format",
        "format",
        "html",
        ("before", "span", "after"),
        ("span",),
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
        ("before", "span", "after"),
        ("span",),
        "marks",
        "Words (the context located by the chain; marks are markup)",
        "context match (locator); the span carries a mark the test says is off (claim)",
        LOCATOR_NOT,
        "0",
        FAIL,
    ),
)

# The reader-uniformity law (docs/scoring/reader.md, "Who reads how"): a row that reads text reads it on the
# chain, or says here why not, from this fixed list. Any text a row locates goes through chain matching.
MATH, REVERSE, STRUCTURE, PENDING = "math-semantics", "reverse-direction", "structure-only", "pending"
REASONS = {
    MATH: "equations are compared by what KaTeX renders, not as text",
    REVERSE: "asks what the page holds that the gold does not, so there is no gold text to locate",
    STRUCTURE: "reads markup, counts or labels, not text",
    PENDING: "a listed exception until its measurement decides (named in test_schema)",
}
OFF_CHAIN: dict[str, str] = {
    "present.latex": MATH,
    "no_invented_text": REVERSE,
    "layout_kind": STRUCTURE,
    "layout_absent": STRUCTURE,
    "max_tables": STRUCTURE,
    "empty_cell_ratio": STRUCTURE,
    "no_block_in_cell": STRUCTURE,
    "min_alt_images": STRUCTURE,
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


# The label order of the layout tests: a label is at most another when a block labeled the first is also one
# of the second. Only `list` and `form` are at most `text`; `caption` and `footnote` are reading roles of
# their own. Both layout tests apply it (`layout_kind` to the kind it expects, `layout_absent` to the kinds it
# forbids).
LABEL_BELOW = {"text": frozenset({"list", "form"})}


def label_le(label: str, kind: str) -> bool:
    return label == kind or label in LABEL_BELOW.get(kind, frozenset())


def below(kind: str) -> frozenset[str]:
    """Every label at most `kind`, itself included."""
    return LABEL_BELOW.get(kind, frozenset()) | {kind}


def variant(test_type: str, params: Any) -> Row:
    """The row of a test: the type's row, or the one its setting selects."""
    if test_type == "present":
        content = getattr(params, "content", None)
        kind = type(content).__name__
        if getattr(params, "absent", False):
            return SCHEMA["absent"]
        if getattr(params, "blank_after", False):
            return SCHEMA["blank_field"]
        if kind == "Number":
            return SCHEMA["present.number"]
        if kind == "Latex":
            return SCHEMA["present.latex"]
    if test_type == "table_cell" and getattr(params, "shapes", None):
        return SCHEMA["table_cell.shape"]
    if test_type == "format" and getattr(params, "absent", ()):
        return SCHEMA["format.absent"]
    return BASE[test_type]


def roles() -> dict[str, tuple[str, ...]]:
    return {t: BASE[t].roles for t in TYPES}


def required() -> dict[str, tuple[str, ...]]:
    return {t: BASE[t].required for t in TYPES}


def render() -> str:
    """docs/scoring/schema.md's table, one line per row."""
    head = (
        "| row | reads | projection | point | relation | quantifier | budget | gate on an empty output |",
        "|---|---|---|---|---|---|---|---|",
    )
    body = (
        f"| {r.name} | {r.reads} | {r.projection} | {r.point} | {r.relation} | {r.quantifier} | "
        f"{r.budget or '-'} | {r.gate} |"
        for r in ROWS
    )
    return "\n".join((*head, *body)) + "\n"
