"""External perturbation catalog (ParseBench-2 benign variations and error types): markdown dialects,
list markers, spacing, typography, look-alikes, numbers/signs/currency, tables, paragraph breaks, and
layout partial overlap."""

from hypothesis import HealthCheck, assume, example, given, settings
from hypothesis import strategies as st
from support.witness import witness_check

from metamorphic.common import escaped, passes
from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import (
    layout as layout_format,
)
from omni_parse_bench.scorers.unit_tests import (
    repeat,
    schema,
    table_cells,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests.layout import box_area as area
from omni_parse_bench.scorers.unit_tests.layout import box_intersection as intersection


def text_test(s: str, max_diffs: int = 0) -> schema.Present:
    return schema.Present(schema.Text(s, max_diffs))


def number_test(s: str) -> schema.Present:
    return schema.Present(schema.Number(s))


def md_passes(params, md: str) -> bool:
    return passes(params, markdown.to_html(md))


DIALECTS = {
    "headings": [
        "# Annual Report\n\nthe body",
        "Annual Report\n=============\n\nthe body",
        "# Annual Report #\n\nthe body",
        "## Annual Report ##\n\nthe body",
    ],
    "emphasis": [
        "a **bold** and *slanted* word",
        "a __bold__ and _slanted_ word",
        "a <b>bold</b> and <i>slanted</i> word",
        "a ***bold*** and *slanted* word",
    ],
    "page fence": [
        "the body text",
        "```\nthe body text\n```",
        "```markdown\nthe body text\n```",
        "```markdown\nthe body text",
    ],
    "one bullet": ["* the item", "- the item", "+ the item", "• the item"],
    "one number": ["1. the item", "1) the item"],
}
GOLDS = {
    "headings": ("Annual Report", "the body", "Annual Report the body"),
    "emphasis": ("a bold and slanted word", "bold", "slanted word"),
    "page fence": ("the body text", "body", "the body text"),
    "one bullet": ("the item", "item", "the"),
    "one number": ("the item", "item", "the"),
}


@settings(deadline=None)
@given(group=st.sampled_from(sorted(DIALECTS)))
@example(group="headings")
@example(group="emphasis")
@example(group="page fence")
@example(group="one bullet")
@example(group="one number")
def test_equivalent_markdown_dialects_give_the_same_text_verdicts(group):
    """Equivalent markdown dialects give the same `present` text verdicts."""
    spellings = DIALECTS[group]
    for gold in GOLDS[group]:
        changed = gold[:-1] + ("x" if gold[-1] != "x" else "y")
        for md in spellings:
            with witness_check(locals()):
                assert md_passes(text_test(gold), md), (group, gold, md)
            with witness_check(locals()):
                assert not md_passes(text_test(changed), md), (group, changed, md)




WORDS = ["Total Due", "hello world", "the quick brown fox", "Nom de famille"]


def spaced(s: str) -> str:
    return " ".join(s.replace(" ", ""))


@settings(deadline=None)
@given(gold=st.sampled_from(WORDS))
@example(gold="Total Due")
@example(gold="hello world")
@example(gold="the quick brown fox")
@example(gold="Nom de famille")
def test_a_text_test_passes_with_spaces_dropped_or_inserted_inside_words(gold):
    """Doubled or no-break spaces pass at k=0; dropped spaces cost one edit per seam."""
    changed = gold[:-1] + ("x" if gold[-1] != "x" else "y")
    for page in [gold, gold.replace(" ", "  "), gold.replace(" ", "\u00a0")]:
        with witness_check(locals()):
            assert passes(text_test(gold), f"<p>{escaped(page)}</p>"), (gold, page)
        changed_page = page[:-1] + ("x" if page[-1] != "x" else "y")
        with witness_check(locals()):
            assert not passes(text_test(gold), f"<p>{escaped(changed_page)}</p>"), (gold, changed_page)
    with witness_check(locals()):
        assert not passes(text_test(changed), f"<p>{escaped(gold)}</p>")
    dropped = f"<p>{escaped(gold.replace(' ', ''))}</p>"
    assert not passes(text_test(gold), dropped), gold
    assert passes(text_test(gold, gold.count(" ")), dropped), gold
    assert not passes(text_test(gold), f"<p>{escaped(spaced(gold))}</p>"), gold


@settings(deadline=None)
@given(
    num_pair=st.sampled_from([("1,240", "1,2 40"), ("1 240", "1240"), ("1240", "1 240")]),
    txt_pair=st.sampled_from([("12 500", "1 2500"), ("123", "1 23"), ("Total 123", "Total 1 23")]),
)
@example(num_pair=("1,240", "1,2 40"), txt_pair=("12 500", "1 2500"))
@example(num_pair=("1 240", "1240"), txt_pair=("123", "1 23"))
@example(num_pair=("1240", "1 240"), txt_pair=("Total 123", "Total 1 23"))
def test_spaces_inside_a_group_of_digits_still_fail_a_number_or_digit_edged_test(num_pair, txt_pair):
    """Spaces inserted inside a group of digits fail number and digit-edged text tests."""
    ngold, npage = num_pair
    assert not passes(number_test(ngold), f"<p>{npage}</p>")
    assert passes(number_test(ngold), f"<p>{ngold}</p>")
    tgold, tpage = txt_pair
    assert not passes(text_test(tgold), f"<p>{tpage}</p>")
    assert passes(text_test(tgold), f"<p>{tgold}</p>")
    assert not passes(text_test("1st"), "<p>1 st</p>")
    assert passes(text_test("1st", 1), "<p>1 st</p>")


EQUIVALENT = [
    ("it's", "it’s"),
    ("it's", "it‘s"),
    ('"hi"', "“hi”"),
    ("a-b", "a–b"),
    ("a-b", "a—b"),
    ("a-b", "a−b"),
    ("final", "ﬁnal"),
    ("office", "oﬃce"),
    ("a b", "a\u00a0b"),
    ("a b", "a\u2009b"),
    ("a, b", "a， b"),
    ("a(b)", "a（b）"),
    ("a:b", "a：b"),
    ("12", "１２"),
    ("A", "Ａ"),
    ("a...b", "a…b"),
    ("5 µ", "5 μ"),
]
NOT_FOLDED = [
    ("2.3", "2·3"),
    ("3 x 4", "3 × 4"),
    ("5 u", "5 µ"),
    ("5 u", "5 μ"),
    ("Apple", "Аpple"),
    ("e", "е"),
    ("a", "а"),
    ("o", "о"),
    ("A", "Α"),
    ("→", "->"),
    ("x", "×"),
]


@settings(deadline=None)
@given(pair=st.sampled_from(EQUIVALENT))
@example(pair=("it's", "it’s"))
@example(pair=("a-b", "a–b"))
@example(pair=("final", "ﬁnal"))
@example(pair=("a b", "a\u00a0b"))
@example(pair=("12", "１２"))
@example(pair=("a...b", "a…b"))
@example(pair=("5 µ", "5 μ"))
def test_typographic_variants_give_the_same_text_verdict(pair):
    """Equivalent typographic spellings give the same `present` text verdict."""
    a, b = pair
    for gold, page in ((a, b), (b, a)):
        with witness_check(locals()):
            assert passes(text_test(gold), f"<p>x {escaped(page)} y</p>"), (gold, page)
        with witness_check(locals()):
            assert not passes(text_test(gold), f"<p>x {escaped(page[:-1])}q y</p>"), (gold, page)
    assert passes(text_test("m2"), "<p>x m² y</p>")


@settings(deadline=None)
@given(pair=st.sampled_from(NOT_FOLDED))
@example(pair=("2.3", "2·3"))
@example(pair=("3 x 4", "3 × 4"))
@example(pair=("Apple", "Аpple"))
@example(pair=("→", "->"))
def test_look_alikes_that_are_different_characters_fail(pair):
    """Non-compatibility look-alike characters fail in both directions."""
    a, b = pair
    assert not passes(text_test(a), f"<p>No {escaped(b)} fin</p>"), (a, b)
    assert not passes(text_test(b), f"<p>No {escaped(a)} fin</p>"), (b, a)
    assert passes(text_test(a), f"<p>No {escaped(a)} fin</p>")


_SIGN_PERCENT_CASES = [
    ("-4.8%", ["-4.8%", "−4.8%", "–4.8%", "-4.8 %"], ["4.8%", "-4.8", "4.8"]),
    ("4.8%", ["4.8%", "4.8 %"], ["4.8", "-4.8%", "-4.8"]),
    ("-4.8", ["-4.8", "−4.8", "-4.8%", "-4.8 %"], ["4.8", "(4.8)", "4.8%", "+4.8%"]),
    ("4.8", ["4.8", "(4.8)", "4.8%", "$4.8", "4.8 kg"], ["-4.8", "−4.8", "-4.8%", "4.8.5", "14.8"]),
]


@settings(deadline=None)
@given(case=st.sampled_from(_SIGN_PERCENT_CASES))
@example(case=_SIGN_PERCENT_CASES[0])
@example(case=_SIGN_PERCENT_CASES[1])
@example(case=_SIGN_PERCENT_CASES[2])
@example(case=_SIGN_PERCENT_CASES[3])
def test_a_number_loses_its_sign_or_percent_only_by_failing(case):
    """Losing or adding a sign or dropping a percent sign fails a number test."""
    gold, passing, failing = case
    for page in passing:
        with witness_check(locals()):
            assert passes(number_test(gold), f"<p>{escaped(page)}</p>"), (gold, page)
    for page in failing:
        with witness_check(locals()):
            assert not passes(number_test(gold), f"<p>{escaped(page)}</p>"), (gold, page)


@settings(deadline=None)
@given(digits=st.sampled_from(["4.8", "1,240.00", "12"]))
@example(digits="4.8")
@example(digits="1,240.00")
@example(digits="12")
def test_parentheses_never_make_a_number_negative(digits):
    """Parentheses around a number are ignored and never make it negative."""
    gold_neg = f"-{digits}"
    for page in [f"({digits})", f"(${digits})", f"({digits}%)"]:
        with witness_check(locals()):
            assert not passes(number_test(gold_neg), f"<p>{page}</p>"), (gold_neg, page)
    assert passes(number_test(gold_neg), f"<p>-{digits}</p>")
    assert passes(number_test(digits), f"<p>({digits})</p>"), digits
    for page in [f"({digits}%)", f"(${digits})"]:
        with witness_check(locals()):
            assert passes(number_test(digits), f"<p>{page}</p>"), (digits, page)
    assert not passes(number_test(digits), f"<p>-{digits}</p>"), digits


@settings(deadline=None)
@given(
    sign=st.sampled_from(["$", "€", "£", "¥", "₹"]),
    gold=st.sampled_from(["1,240.00", "5", "1,240"]),
)
@example(sign="$", gold="1,240.00")
@example(sign="€", gold="5")
@example(sign="₹", gold="1,240")
def test_a_currency_sign_is_free_and_a_changed_decimal_part_fails(sign, gold):
    """A currency sign before a number is free; adding or dropping `.00` fails."""
    assert passes(number_test(gold), f"<p>{gold}</p>"), gold
    assert passes(number_test(gold), f"<p>{sign}{gold}</p>"), (sign, gold)
    for g, page in [("5", "5.00"), ("1,240", "1,240.00"), ("1,240.00", "1,240"), ("1,240.00", "1,240.0")]:
        with witness_check(locals()):
            assert not passes(number_test(g), f"<p>{page}</p>"), (g, page)
        if g in ("5", "1,240.00"):
            with witness_check(locals()):
                assert not passes(text_test(g), f"<p>{page}</p>"), (g, page)


_QTY_FORMS = [
    "{}",
    "${}",
    "$ {}",
    "{} $",
    "\u20ac{}",
    "{} \u20ac",
    "USD {} billion",
    "{}%",
    "{} %",
    "{} kg",
    "{}kg",
    "1.72 \u00b1 {} mg/mL",
]
_QTY_GOLDS = [
    "677",
    "8,072",
    "150",
    "0.178",
    "12",
    "1,240.00",
    "5.477.500",
    "13",
    "4.8",
    "2650",
    "1\u202f240",
    "0,250",
]




def td_table(rows) -> str:
    return (
        "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"
    )


def cell_passes(cell, relations, page, **kwargs) -> bool:
    return passes(table_cells.TableCell(cell, relations, kwargs.pop("max_diffs", 0), **kwargs), page)


GRID = st.tuples(st.integers(2, 4), st.integers(1, 3), st.integers(0, 4))


@given(GRID)
def test_an_inserted_row_flips_exactly_the_tests_across_it(shape):
    """Inserting a row between rows flips exactly the `down`/`up` tests across it."""
    rows, cols, where = shape
    where = min(where, rows)
    grid = [[f"r{r}c{c}" for c in range(cols)] for r in range(rows)]
    page = grid[:where] + [[f"new{c}" for c in range(cols)]] + grid[where:]
    for r in range(rows):
        for c in range(cols):
            for side, other in (("up", r - 1), ("down", r + 1)):
                if not 0 <= other < rows:
                    continue
                with witness_check(locals()):
                    assert cell_passes(grid[r][c], {side: grid[other][c]}, td_table(grid))
                between = where == (r if side == "up" else r + 1)
                with witness_check(locals()):
                    assert cell_passes(grid[r][c], {side: grid[other][c]}, td_table(page)) is (not between), (
                        r,
                        c,
                        side,
                    )


@given(st.integers(2, 4), st.integers(2, 4))
def test_transposing_a_table_swaps_left_and_top_heading_verdicts(rows, cols):
    """Transposing a table swaps `top_heading` and `left_heading` verdicts."""
    top = [f"col{c}" for c in range(cols)]
    left = [f"row{r}" for r in range(rows)]
    body = [[f"v{r}x{c}" for c in range(cols)] for r in range(rows)]

    def table(rows_of_cells, header_rows, header_cols) -> str:
        return (
            "<table>"
            + "".join(
                "<tr>"
                + "".join(
                    f"<th>{x}</th>" if i < header_rows or j < header_cols else f"<td>{x}</td>"
                    for j, x in enumerate(row)
                )
                + "</tr>"
                for i, row in enumerate(rows_of_cells)
            )
            + "</table>"
        )

    original = [["corner", *top]] + [[left[r], *body[r]] for r in range(rows)]
    transposed = [list(x) for x in zip(*original, strict=True)]
    for r in range(rows):
        for c in range(cols):
            cell = body[r][c]
            with witness_check(locals()):
                assert cell_passes(
                    cell, {"top_heading": top[c], "left_heading": left[r]}, table(original, 1, 1)
                )
            with witness_check(locals()):
                assert cell_passes(
                    cell, {"top_heading": left[r], "left_heading": top[c]}, table(transposed, 1, 1)
                )
            wrong = top[(c + 1) % cols]
            with witness_check(locals()):
                assert not cell_passes(cell, {"top_heading": wrong}, table(original, 1, 1))
            with witness_check(locals()):
                assert not cell_passes(cell, {"left_heading": wrong}, table(transposed, 1, 1))
            with witness_check(locals()):
                assert not cell_passes(cell, {"left_heading": left[r]}, table(transposed, 1, 1))
            wrong_row = left[(r + 1) % rows]
            with witness_check(locals()):
                assert not cell_passes(cell, {"left_heading": wrong_row}, table(original, 1, 1))
            with witness_check(locals()):
                assert not cell_passes(cell, {"top_heading": wrong_row}, table(transposed, 1, 1))


SPANS = [
    (
        "6",
        {"headings": ("Group", "B")},
        "<table><tr><th colspan=2>Group</th></tr><tr><th>A</th><th>B</th></tr><tr>"
        "<td>5</td><td>6</td></tr></table>",
        "<table><tr><th>Group</th><th>Group</th></tr><tr><th>A</th><th>B</th></tr>"
        "<tr><td>5</td><td>6</td></tr></table>",
    ),
    (
        "6",
        {"row_groups": ("Male",)},
        "<table><tr><td rowspan=2>Male</td><td>5</td></tr><tr><td>6</td></tr></table>",
        "<table><tr><td>Male</td><td>5</td></tr><tr><td>Male</td><td>6</td></tr></table>",
    ),
]
SECTIONS = [
    ("Cohort 1", ["Cohort 1", "COHORT  1", "cohort 1"]),
    ("1982", ["1982", "1982", "1982"]),
    ("Total \u2013 men", ["Total - men", "Total \u2013 men", "total\u00a0\u2013 men"]),
]


def section_pages(label: str, spellings: list[str]) -> tuple[str, str]:
    head, body = "<tr><th>A</th><th>B</th><th>C</th></tr>", "<tr><td>5</td><td>6</td><td>7</td></tr>"
    cells = "".join(f"<td>{x}</td>" for x in spellings)
    return (
        f"<table>{head}<tr><td colspan=3>{label}</td></tr>{body}</table>",
        f"<table>{head}<tr>{cells}</tr>{body}</table>",
    )


@settings(deadline=None)
@given(span=st.sampled_from(SPANS))
@example(span=SPANS[0])
@example(span=SPANS[1])
def test_repeating_a_spanned_cell_keeps_heading_and_row_group_verdicts(span):
    """Repeating a spanned cell across its covered positions keeps `headings` and `row_groups` verdicts."""
    cell, args, merged, repeated = span
    key, value = next(iter(args.items()))
    wrong = (
        ("Other",)
        if isinstance(value, tuple) and key != "headings"
        else ("Other", value[-1])
        if isinstance(value, tuple)
        else "Other"
    )
    for page in (merged, repeated):
        with witness_check(locals()):
            assert cell_passes(cell, {}, page, **args), (key, page)
        with witness_check(locals()):
            assert not cell_passes(cell, {}, page, **{key: wrong}), (key, page)


@settings(deadline=None)
@given(sec=st.sampled_from(SECTIONS))
@example(sec=SECTIONS[0])
@example(sec=SECTIONS[1])
@example(sec=SECTIONS[2])
def test_repeating_a_section_row_cell_keeps_the_section_verdict(sec):
    """Repeating a section row's label across all columns keeps the `section` verdict."""
    label, spellings = sec
    for page in section_pages(label, spellings):
        with witness_check(locals()):
            assert cell_passes("6", {}, page, section=label), (label, page)
        with witness_check(locals()):
            assert not cell_passes("6", {}, page, section="Other"), (label, page)
    page = (
        "<table><tr><th>A</th><th>B</th></tr><tr><td>Cohort A</td><td>Cohort C</td></tr>"
        "<tr><td>5</td><td>6</td></tr></table>"
    )
    assert not cell_passes("6", {}, page, section="Cohort B", max_diffs=1), page
    for first in ("<td colspan=2>Cohort A</td>", "<td>Cohort A</td><td>Cohort A</td>"):
        page = f"<table><tr><th>A</th><th>B</th></tr><tr>{first}</tr><tr><td>5</td><td>6</td></tr></table>"
        with witness_check(locals()):
            assert cell_passes("6", {}, page, section="Cohort B", max_diffs=1), page
        with witness_check(locals()):
            assert not cell_passes("6", {}, page, section="Cohort B"), page
    for first in ("<td colspan=2>Cohort</td>", "<td>Cohort</td><td>Cohort</td>"):
        for data in ("Yes", "0"):
            page = (
                f"<table><tr><th>A</th><th>B</th></tr><tr>{first}</tr><tr><td>{data}</td><td>{data}</td></tr>"
                "<tr><td>5</td><td>6</td></tr></table>"
            )
            with witness_check(locals()):
                assert cell_passes("6", {}, page, section=data), page
            with witness_check(locals()):
                assert not cell_passes("6", {}, page, section="Cohort"), page
            with witness_check(locals()):
                assert not cell_passes("6", {}, page, section="Other"), page


SENTENCES = [
    "the quick brown fox jumps over the lazy dog",
    "Total Due 5 on receipt",
    "alpha beta gamma delta epsilon",
]


@settings(deadline=None)
@given(sentence=st.sampled_from(SENTENCES))
@example(sentence=SENTENCES[0])
@example(sentence=SENTENCES[1])
@example(sentence=SENTENCES[2])
def test_splitting_or_joining_paragraphs_keeps_present_and_order_verdicts(sentence):
    """Splitting or joining paragraphs keeps `present` and `order` verdicts across the break."""
    words = sentence.split()
    for i in range(1, len(words)):
        first, second = " ".join(words[:i]), " ".join(words[i:])
        pages = [
            f"<p>{sentence}</p>",
            f"<p>{first}</p><p>{second}</p>",
            f"<p>{first}<br>{second}</p>",
            f"<p>{first}\n{second}</p>",
            f"<div>{first}</div><div>{second}</div>",
        ]
        for page in pages:
            broken_num_short = (
                page != f"<p>{sentence}</p>"
                and page != f"<p>{first}\n{second}</p>"
                and page != f"<p>{first}<br>{second}</p>"
                and words[i - 1][-1:].isdigit()
                and 1 <= len(words[i]) <= 3
                and words[i].isalpha()
            )
            with witness_check(locals()):
                assert passes(text_test(sentence), page) is (not broken_num_short), (sentence, page)
            with witness_check(locals()):
                assert passes(text_test(words[i - 1] + " " + words[i]), page) is (not broken_num_short), (
                    sentence,
                    page,
                )
            with witness_check(locals()):
                assert not passes(text_test(words[i - 1] + "x " + words[i]), page), (sentence, page)
            with witness_check(locals()):
                assert text_claims.order(text_claims.Order(words[0], words[-1], 0), views.html(page))[0], (
                    sentence,
                    page,
                )
            with witness_check(locals()):
                claim = text_claims.Order(words[-1], words[0], 0)
                assert not text_claims.order(claim, views.html(page))[0], (
                    sentence,
                    page,
                )


def test_a_paragraph_break_changes_repeat_and_present_only_by_edges_leaders_and_hyphens():
    """A block break is a space except for glued copies, space-grouped number repeats, leaders, and
    line-end hyphens."""
    cat = schema.Text("the cat", 0)

    def copies(n: int, page: str) -> bool:
        return repeat.repeat(repeat.Repeat(cat, n), views.html(page))[0]

    assert copies(2, "<p>the cat</p><p>the cat</p>") and copies(2, "<p>the cat the cat</p>")
    assert not copies(1, "<p>the cat</p><p>the cat</p>") and not copies(1, "<p>the cat the cat</p>")
    assert copies(1, "<p>the</p><p>cat</p>") and copies(1, "<p>the cat</p>")
    assert not copies(2, "<p>the catthe cat</p>") and not copies(1, "<p>the catthe cat</p>")
    number = schema.Number("12 500")

    def number_copies(page: str) -> bool:
        return repeat.repeat(repeat.Repeat(number, 1), views.html(page))[0]

    assert number_copies("<p>12 500</p>") and not number_copies("<p>12</p><p>500</p>")
    assert not passes(text_test("a b"), "<p>a _</p><p>___</p><p>b</p>")
    assert passes(text_test("a b"), "<p>a _ ___ b</p>")
    assert passes(text_test("developers"), "<p>develop-<br>ers</p>")
    assert not passes(text_test("developers"), "<p>develop-</p><p>ers</p>")
    assert passes(text_test("developers", 2), "<p>develop-</p><p>ers</p>")


PLACE = [(0.0, 0.0, 0.5, 0.5)]
BOX = st.tuples(*[st.integers(0, 64).map(lambda k: k / 64)] * 4).map(
    lambda b: (min(b[0], b[2]), min(b[1], b[3]), max(b[0], b[2]), max(b[1], b[3]))
)
LABEL = st.sampled_from(views.LABELS)


def cover(place, box) -> float:
    return sum(area(intersection(p, box)) for p in place) / sum(area(p) for p in place)


def layout_verdict(kind, blocks) -> bool:
    test = layout_format.LayoutKind(schema.Text("x", 0, tuple(PLACE)), kind)
    return layout_format.layout_kind(test, [views.Block(label, box, "") for label, box in blocks])[0]


@given(st.lists(st.tuples(LABEL, BOX), max_size=4), LABEL, BOX, LABEL)
def test_a_block_covering_under_half_of_a_place_changes_no_layout_verdict(blocks, label, box, kind):
    """Adding a block covering under half of a place leaves the `layout_kind` verdict unchanged."""
    assume(cover(PLACE, box) < 0.5)
    assert layout_verdict(kind, [*blocks, (label, box)]) == layout_verdict(kind, blocks)
    assert layout_verdict(kind, [(label, box), *blocks]) == layout_verdict(kind, blocks)


@settings(suppress_health_check=[HealthCheck.filter_too_much])
@given(st.lists(st.tuples(LABEL, BOX), max_size=4), LABEL, BOX, LABEL)
def test_a_smaller_block_covering_half_of_a_place_becomes_its_holder(blocks, label, box, kind):
    """A smaller block covering at least half of a place becomes its holder."""
    assume(cover(PLACE, box) >= 0.5)
    assume(all(area(b) > area(box) * (1 + 1e-6) for _, b in blocks if cover(PLACE, b) >= 0.5))
    want = schema.label_le(label, kind)
    assert layout_verdict(kind, [*blocks, (label, box)]) is want
