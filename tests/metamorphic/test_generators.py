"""Generated relations over the registries of the reader (M596 to M600): one witness per fold
operation (`reading.fold.FOLD`) and
per reader rule (`reading.reader.records.RULES`), each run through every text-reading test type, so
a new operation or rule is
either covered or the lint (M598) fails.

    M596  every fold op and reader rule: the 7 text-reading types agree with `present` on its
    witness, bar the documented exceptions
    M597  both directions: a witness written as text reads the same with gold and page swapped, bar
    the documented one-way rules
    M598  the generators cover every op and every rule of the registries
    M599  a window does not cross a row or a cell; M600  the gate-1 suite is marked by row and counted"""

import pytest

from metamorphic.common import HOLDS, relation
from metamorphic.test_reader_uniform import verdicts
from omni_parse_bench.reading import views
from omni_parse_bench.reading.fold import FOLD
from omni_parse_bench.reading.reader.records import RULES
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests

# name -> (gold, page, whether `present` finds the gold in the page). A negative witness (False) is
# a rule that keeps two spellings
# apart. Each witness is one pair the op or rule decides.
OPS = {
    "nfc": ("café", "café", True),
    "primes": ("x′ y", "x' y", True),
    "nfkc": ("ﬁnal due", "final due", True),
    "wingdings": ("☐ yes", " yes", True),
    "chillu": ("മൺ വൻ", "മണ്‍ വന്‍", True),
    "arabic_joining": ("كيف كتاب", "کیف کتاب", True),
    "invisible": ("Total due", "Tot​al due", True),
    "boxes": ("☐ yes", "[ ] yes", True),
    "bullets": ("• item one", "- item one", True),
    "leaders": ("Total .... 5", "Total 5", True),
    "typography": ("a–b c", "a-b c", True),
    "ellipsis_cjk": ("wait…  now", "wait...  now", True),
    "middot": ("3·5 kg", "3.5 kg", True),
    "aliases": ("a≦b c", "a≤b c", True),
    "whitespace": ("a  b", "a b", True),
    "nfkc_again": ("㎏ due", "kg due", True),
}
RULE_WITNESSES = {
    "sup_exponent": ("10² m", "10<sup>2</sup> m", True),
    "leading_dot": (".5 kg", "0.5 kg", False),
    "math_spans": ("x² y", "$x^2$ y", True),
    "qty_spaced_suffix": ("4.8 kg", "4.8kg", True),
    "dash_signs": ("-5 kg", "−5 kg", True),
    "unit_after_number": ("2100 万", "2100万", True),
    "wrap_flat": ("Introduction here", "Introduc-<br>tion here", True),
    "mark_space": ("word next", "word<sup>1</sup> next", True),
    "bullet_free": ("item one", "• item one", True),
    "separator_dash": ("1 - 2 kg", "1 – 2 kg", True),
    "space_charged": ("Total Due", "TotalDue", False),
    "window_edges": ("cat", "cats", False),
    "comb_runs": ("185 now", "1 8 5 now", True),
    "quantity_spec": ("1,000 kg", "1000 kg", False),
    "fullwidth_marks": (
        "12。34 kg",
        "12.34 kg",
        True,
    ),  # R3: an ideographic full stop between two digits is the decimal point
    "caret_exponent": ("10² m", "10^2 m", True),
    "qty_suffix_across_sup": ("M-1s-1 rate", "M<sup>-1</sup>s<sup>-1</sup> rate", True),
    "visibility": ("x here", "x <span hidden>y</span>here", True),
    "alt_text_out": ("x here", 'x <img alt="y">here', True),
    "tokens": ("don't stop", "don't  stop", True),
    "text_fold": ("“hi” there", '"hi" there', True),
    "stray_lt": ("1 < 2 here", "1 &lt; 2 here", True),
    "math_across_markup": ("x2 here", "$x$<sup>2</sup> here", True),
    "unit_exponent_dash": ("kg-1 rate", "kg<sup>-1</sup> rate", True),
}
# structure: a window does not cross a row or a cell (read by `present` alone: the table is the page)
STRUCTURE = {
    "row_windows": ("a b", "<table><tr><td>a</td></tr><tr><td>b</td></tr></table>", False),
    "cell_windows": ("a b", "a <table><tr><td>b</td></tr></table>", False),
}
# rules that are mappings of the reader's own tokens, with no gold/page spelling to witness on their
# own (the other witnesses use them)
# types that do not read the pair as `present` does, with why: (witness, type) -> reason
EXCEPT = {
    (
        "bullets",
        "table_cell",
    ): "a bullet is layout at a line start only: a table-cell section or a verbatim region holds it as text",
    ("bullets", "verbatim"): "same",
    ("mark_space", "verbatim"): "verbatim reads a footnote mark as text (verbatim.md, The comparison)",
    (
        "leading_dot",
        "no_invented_text",
    ): "no_invented_text reads runs of letters: a number's spelling is no letter",
    ("quantity_spec", "no_invented_text"): "same",
    ("fullwidth_marks", "no_invented_text"): "same",
    ("space_charged", "no_invented_text"): "same, letters but not words: a space between letters is not read",
    (
        "space_charged",
        "table_cell",
    ): "BY DESIGN: locators (section, headings, neighbours) only anchor which cell is graded and "
    "are read blanks-free; the cell's own text keeps its blanks (docs/scoring/table_cell.md rows "
    "cell-locator-digit-letter (I), cell-pivot-blank (P); v1.10.0 notes line 73; table_cells.py "
    "_chain_cell_cached)",
    (
        "caret_exponent",
        "blank_field",
    ): "OPEN: a blank_field label in a cell reads 10^2 apart from 10², unlike present",
    (
        "math_across_markup",
        "blank_field",
    ): "OPEN: a blank_field label in a cell reads a raised run apart from present",
    ("math_across_markup", "verbatim"): "verbatim reads a raised run as text (verbatim.md, The comparison)",
    ("unit_exponent_dash", "blank_field"): "OPEN: as qty_suffix_across_sup",
    (
        "qty_suffix_across_sup",
        "blank_field",
    ): "OPEN: a blank_field label in a cell reads a unit exponent in <sup> apart from present",
}
ALL = {**{f"op:{k}": v for k, v in OPS.items()}, **{f"rule:{k}": v for k, v in RULE_WITNESSES.items()}}
COVERED = set(RULE_WITNESSES) | set(STRUCTURE)


def parse(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": args,
        "settings": settings or {},
    }
    return _tests.parse("p", {"tests": [t]})[0].params


def present(gold: str, page: str) -> bool:
    return runners.run(
        "present",
        parse("present", {"content": {"text": gold, "max_diffs": 0}}),
        views.html(f"<p>{page}</p>" if "<table" not in page else page),
    )[0]


@pytest.mark.parametrize("key", sorted(ALL))
@relation(
    HOLDS,
    domain="one witness per fold op and reader rule x 7 text-reading types (present, no_invented_text, "
    "heading_levels, list_markers, a blank_field label in a cell, a table_cell section, verbatim)",
    pool=None,
)
def test_every_op_and_rule_is_read_alike_by_every_text_type(key):
    """For the witness pair of every fold operation of `reading.fold.FOLD` and every rule of
    `reading.reader.records.RULES`, the types that read text (`no_invented_text`, `heading_levels`,
    `list_markers`, a `blank_field` label in a cell, a `table_cell` section and `verbatim`) give the
    verdict `present` gives, bar a listed exception (each with its reason, and three of them open).
    [M596]
    Why it matters for a score: a fold or rule that one type does not apply scores one page two
    ways; the generator covers every op and rule of the registries, so a new one cannot be added
    unread."""
    gold, page, found = ALL[key]
    got = verdicts(gold, page)
    name = key.split(":")[1]
    assert got["present"] is found, (key, got["present"])
    off = {t for t, v in got.items() if v is not found and (name, t) not in EXCEPT}
    assert not off, (key, sorted(off), got)


@pytest.mark.parametrize("key", sorted(k for k, (g, p, f) in ALL.items() if not any(c in p for c in "<$&")))
@relation(
    HOLDS,
    domain="every fold op and reader rule whose witness is plain text, with gold and page swapped",
    pool=None,
)
def test_a_witness_written_as_text_reads_the_same_with_gold_and_page_swapped(key):
    """A witness pair written as plain text gives the same verdict with the gold and the page
    swapped, bar the rules whose relation is directed by design (listed with the reason). [M597]
    Why it matters for a score: the paper's claim is directed (a mark only the page carries is
    free); the generator shows which rules are one-way instead of leaving 95% of the fold rows
    one-sided."""
    gold, page, found = ALL[key]
    assert present(page, gold) is found or key.split(":")[1] in ONE_WAY, key


@relation(HOLDS, domain="the structure rules: a window does not cross a row or a cell", pool=None)
def test_a_window_does_not_cross_a_row_or_a_cell():
    """`present` does not find the gold `a b` across two table rows, or from text into a cell
    (`row_windows`, `cell_windows`). [M599]
    Why it matters for a score: the structure rules are witnessed in the generator as the
    spelling rules are."""
    for name, (gold, page, found) in STRUCTURE.items():
        assert present(gold, page) is found, name


# the rules where the claim relation is directed by design: a mark only the page carries is free, so
# the swap fails
ONE_WAY = {"bullets"}  # a gold bullet is layout at a line start; a page's `-` is text, so the swap fails


def live_markers() -> set[str]:
    """The reading markers `_rules` accepts beside RULES, read from its source (the set literal
    `markers`), so a new one is seen."""
    import ast
    import inspect
    from omni_parse_bench.reading.reader import records

    for node in ast.walk(ast.parse(inspect.getsource(records.resolve_rules).lstrip())):
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "markers":
            return {e.value for e in node.value.elts}
    raise AssertionError("`_rules` has no `markers` set any more: update live_markers")


# Reading markers (accepted by `_rules`, not in RULES): modes the chain asks the reader for, each
# changing how a page or a gold is read.
# marker -> ("direct", html: the reader's tokens differ with and without it) or ("via", witness key:
# the rule/op witness whose run
# through the 7 types exercises it, with why). A marker judged not a reading is listed in
# NOT_READING with the reason.
MARKERS = {
    "strike_free": ("direct", "<p>a <s>b</s> c</p>"),
    "in_cell": (
        "via",
        "rule:separator_dash",
        "set by the chain when a claim reads a table cell: every witness runs through "
        "the blank_field-in-cell "
        "and table_cell types",
    ),
    "spaced_separators": (
        "via",
        "rule:comb_runs",
        "the chain reads a gold also with its separators spaced (a comb): the comb_runs witness",
    ),
    "slash_bounds": (
        "via",
        "rule:window_edges",
        "a context flag of the chain's window search (a slash is a word edge): the window_edges witness",
    ),
    "math_fold": (
        "via",
        "rule:math_spans",
        "the literal reading of a page beside the paired one (math): the math_spans and math_across_markup "
        "witnesses",
    ),
    "math_blanks": ("via", "rule:math_across_markup", "as math_fold, with the math spans blanked"),
    "marks_any": ("direct", "<p>Smith<sup>abcd</sup> and Jones</p>"),
    "overlay_free": ("direct", "<p>Ann o\u0336l\u0336d\u0336 Lee</p>"),
    "math_reading": (
        "via",
        "rule:math_spans",
        "the fold of a gold inside a math span does not start a leader: math_spans",
    ),
}
NOT_READING: dict[str, str] = {}


@relation(
    HOLDS, domain="the registries FOLD (17 ops), RULES (26 rules) and the reading markers (9)", pool=None
)
def test_the_generators_cover_every_fold_op_and_every_reader_rule():
    """A fold op or reader rule with no witness fails here: a new one is covered by adding its pair,
    never skipped. [M598]
    Why it matters for a score: the coverage of the reader's rules is a property of the registry,
    not of whoever remembers to write a row."""
    assert {o.name for o in FOLD} <= set(OPS), {o.name for o in FOLD} - set(OPS)
    missing = set(RULES) - COVERED
    assert not missing, f"rules with no witness: {sorted(missing)}"
    assert set(OPS) <= {o.name for o in FOLD} and COVERED <= set(RULES), (
        "a witness for an op or rule that is gone"
    )
    markers = live_markers()
    assert markers - set(MARKERS) - set(NOT_READING) == set(), (
        f"markers with no witness and no reason: {sorted(markers - set(MARKERS) - set(NOT_READING))}"
    )
    assert set(MARKERS) | set(NOT_READING) <= markers, "a marker that is gone"
    for name, (how, *rest) in MARKERS.items():
        if how == "direct":
            from omni_parse_bench.reading import reader

            html = rest[0]
            on, off = (
                reader.read(html, rules=frozenset(RULES) | {name}),
                reader.read(html, rules=frozenset(RULES)),
            )
            assert [(t.cls, t.text) for t in on.tokens] != [(t.cls, t.text) for t in off.tokens], name
        else:
            assert rest[0] in ALL, (name, rest[0])


# ================================================================== M600: the gate-1 suite is a
# named part of the certificate

GATE1_FILES, GATE1_FUNCTIONS = 26, 308  # tests/metamorphic/test_gate1_*.py: files, and test functions


@relation(
    HOLDS,
    domain="the 26 gate-1 test files (306 test functions): the verdicts the old scorer guaranteed on "
    "the rows of the reader's gate",
    pool=None,
)
def test_the_gate_1_suite_is_marked_by_row_and_counted():
    """Every test file of the gate-1 suite (`tests/metamorphic/test_gate1_*.py`) marks its tests
    with the row of the gate it checks
    (`pytest.mark.row`), and the suite holds 26 files and 306 test functions: a gate-1 test is a
    named part of the certificate, so a
    file or a test that goes missing changes this count. [M600]
    Why it matters for a score: the gate-1 verdicts were guaranteed by the old scorer; the
    certificate states that they still hold,
    with the count, not by silence."""
    import ast
    from pathlib import Path

    files = sorted(Path(__file__).parent.glob("test_gate1_*.py"))
    functions = 0
    for f in files:
        tree = ast.parse(f.read_text())
        assert "pytest.mark.row(" in f.read_text(), f"{f.name} has no row marker"
        functions += sum(
            isinstance(x, ast.FunctionDef) and x.name.startswith("test_") for x in ast.walk(tree)
        )
    assert (len(files), functions) == (GATE1_FILES, GATE1_FUNCTIONS), (len(files), functions)
