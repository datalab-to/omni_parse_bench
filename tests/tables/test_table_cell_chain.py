"""Cell chain reading: whole-cell matching, markup (`<sup>`/`<sub>`), bracketed marks,
leading dash numbers, cell seams beside punctuation, trailing leader runs, math spans, and block lines."""

import html
import itertools
import random

import pytest
from support.witness import witness_check
from support.work_lines import assert_linear_work

from omni_parse_bench import score
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import (
    blank_fields,
    runners,
    schema,
    table_cells,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import tests as gold_tests

ZERO_BUDGET = 0
UNIT_BUDGET = 1
TWO_EDITS = 2
THREE_EDITS = 3
FOUR_EDITS = 4

LEADER_EXHAUSTIVE_MAX_LEN = 5
LEADER_RANDOM_SEED = 42
LEADER_RANDOM_TRIALS = 300
LEADER_RANDOM_MAX_LEN = 8
LEADER_LONG_SIZES = (500, 2_000)
LEADER_LINEAR_SIZES = (600, 1_200, 2_400)
LEADER_LINEAR_WORK_PER_UNIT = 2_000


def cell(gold: str, page_text: str, k: int = ZERO_BUDGET) -> bool:
    page = f"<table><tr><td>{html.escape(page_text, quote=False)}</td></tr></table>"
    return table_cells.table_cell(table_cells.TableCell(gold, {}, k), views.html(page))[0]


def _present(gold: str, page_text: str, k: int = ZERO_BUDGET) -> bool:
    page = views.html(f"<p>{html.escape(page_text, quote=False)}</p>")
    return text_claims.found(schema.Text(gold, k), page)[0]


def _markup(gold: str, inner: str, k: int = ZERO_BUDGET) -> tuple[bool, bool]:
    cell_ok = table_cells.table_cell(
        table_cells.TableCell(gold, {}, k),
        views.html(f"<table><tr><td>{inner}</td></tr></table>"),
    )[0]
    para_ok = text_claims.found(schema.Text(gold, k), views.html(f"<p>{inner}</p>"))[0]
    return cell_ok, para_ok


def _cell_rows(args: dict, page: str, k: int = ZERO_BUDGET) -> bool:
    return table_cells.table_cell(
        table_cells.TableCell(
            args["cell"],
            args.get("relations", {}),
            k,
            row_groups=tuple(args.get("row_groups", ())),
        ),
        views.html(page),
    )[0]


def _blank_found(claim: str, page_html: str) -> bool:
    return blank_fields.blank_after(
        blank_fields.BlankField(schema.Text(claim, ZERO_BUDGET)),
        views.html(page_html),
    )[0]


def _blank_after(label: str, page_html: str) -> bool:
    return runners.run(
        "blank_field",
        blank_fields.BlankField(schema.Text(label, ZERO_BUDGET)),
        views.html(page_html),
    )[0]


def _present_cells(gold: str, cells: list[str], k: int = ZERO_BUDGET) -> bool:
    page = "<table><tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr></table>"
    return text_claims.present(schema.Present(schema.Text(gold, k)), views.html(page))[0]


def _raw_claim(word: str, page: str) -> bool:
    return table_cells.table_cell(
        table_cells.TableCell(word, {}, ZERO_BUDGET),
        views.html(f"<table><tr><td>{page}</td></tr></table>"),
    )[0]


def _relation_claim(word: str, page: str) -> bool:
    page_html = f"<table><tr><th>{page}</th><td>5</td></tr></table>"
    return table_cells.table_cell(
        table_cells.TableCell("5", {"left_heading": word}, ZERO_BUDGET),
        views.html(page_html),
    )[0]


def _block_verdict(cell_text: str, inner: str, **sides) -> bool:
    args = {
        "cell": {"text": cell_text, "max_diffs": ZERO_BUDGET},
        **{
            k: ({"text": v, "max_diffs": ZERO_BUDGET} if isinstance(v, str) else v)
            for k, v in sides.items()
        },
    }
    parsed = gold_tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "table_cell",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": args,
                    "settings": {},
                }
            ]
        },
    )
    page_html = f"<table><tr><td>{inner}</td><td>x</td></tr></table>"
    return score({"html": page_html}, parsed)[0].result == "pass"


@pytest.mark.parametrize("k", [ZERO_BUDGET, UNIT_BUDGET])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("4.8%", "4.8"),
        ("$12", "12"),
        ("5 kg", "5 mg"),
        ("①②", "12"),
        ("⑴", "1"),
        ("1", "⑴"),
        ("①", "②"),
    ],
)
def test_a_table_cell_is_not_the_cell_the_fuzzy_ratio_would_accept(gold, out, k):
    # A spaced `kg` is a word: one edit buys `mg`, none does at k = 0.
    assert cell(gold, out, k) is ((gold, out, k) == ("5 kg", "5 mg", UNIT_BUDGET))


@pytest.mark.parametrize("k", [ZERO_BUDGET, UNIT_BUDGET, TWO_EDITS])
def test_a_raised_digit_in_a_table_cell_matches_the_plain_digit(k):
    assert cell("x²", "x2", k)


@pytest.mark.parametrize("gold, out", [("⒈", "1."), ("⑴", "(1)")])
def test_a_table_cell_with_a_parenthesized_or_full_stop_numeral_is_what_it_prints(gold, out):
    assert cell(gold, out, ZERO_BUDGET)


@pytest.mark.parametrize("gold, out", [("①", "1"), ("1", "①"), ("⑪", "11"), ("11", "⑪"), ("A ①", "A 1")])
def test_a_table_cell_with_an_enclosed_numeral_is_not_its_plain_number(gold, out):
    assert not cell(gold, out, ZERO_BUDGET)
    assert cell(gold, gold, ZERO_BUDGET)


@pytest.mark.parametrize(
    "gold, out",
    [("5 kg", "5 kg"), ("4.8%", "4.8 %"), ("x²", "x²"), ("①", "①"), ("$12", "$ 12"), ("Revenue", "revenue")],
)
def test_a_table_cell_still_equals_its_own_reading(gold, out):
    assert cell(gold, out, ZERO_BUDGET)


@pytest.mark.parametrize("gold, out", [("10 ㎡", "10 m²"), ("5 ㎏", "5 kg")])
def test_a_compatibility_unit_symbol_reads_as_unit_plus_exponent(gold, out):
    assert cell(gold, out, ZERO_BUDGET)


@pytest.mark.parametrize(
    "gold, text",
    [
        ("fooβ", "foo- β"),
        ("FOObar", "FOO- bar"),
        ("shortand", "short- and"),
        ("5kg", "5 k- g"),
        ("foobar", "foo- bar"),
        ("foobar", "foo-bar"),
        ("well-known", "well- known"),
        ("Anglo-Saxon", "Anglo- Saxon"),
        ("data base", "data- base"),
        ("co-op", "co- op"),
        ("5 kg", "5 kg"),
        ("4.8%", "4.8 %"),
        ("$12", "$ 12"),
        ("5 kg", "5 mg"),
        ("x²", "x2"),
        ("①", "1"),
        ("10 ㎡", "10 m²"),
        ("12m²", "12m2"),
        ("−5", "-5"),
        ("1,000", "1 000"),
    ],
)
def test_table_cell_agrees_with_present_on_the_same_text(gold, text):
    assert cell(gold, text, ZERO_BUDGET) == _present(gold, text, ZERO_BUDGET), (gold, text)


@pytest.mark.parametrize(
    "gold, text, want",
    [
        ("fooβ", "foo- β", False),
        ("FOObar", "FOO- bar", False),
        ("shortand", "short- and", True),
        ("5kg", "5 k- g", False),
    ],
)
def test_a_line_broken_hyphen_is_not_read_by_a_table_fallback(gold, text, want):
    assert cell(gold, text, ZERO_BUDGET) is want


@pytest.mark.parametrize("k", [ZERO_BUDGET, UNIT_BUDGET, TWO_EDITS])
@pytest.mark.parametrize(
    "gold, inner",
    [
        ("10⁵", "10<sup>5</sup>"),
        ("CO₂", "CO<sub>2</sub>"),
        ("x²", "x<sup>2</sup>"),
        ("m²", "m<sup>2</sup>"),
        ("12m²", "12m<sup>2</sup>"),
        ("x⁻¹ m²", "x⁻¹ m<sup>2</sup>"),
        ("H₂O", "H<sub>2</sub>O"),
        ("2⁻³", "2<sup>-3</sup>"),
        ("a₁", "a<sub>1</sub>"),
    ],
)
def test_a_cell_with_sup_or_sub_markup_is_read_as_present_reads_it(gold, inner, k):
    cell_ok, para_ok = _markup(gold, inner, k)
    assert cell_ok == para_ok, (gold, inner)
    assert cell_ok


@pytest.mark.parametrize(
    "gold, inner",
    [
        ("10⁵", "10<sup>6</sup>"),
        ("CO₂", "CO<sub>3</sub>"),
    ],
)
def test_a_cell_with_markup_is_not_a_cell_that_changes_the_exponent(gold, inner):
    cell_ok, para_ok = _markup(gold, inner, ZERO_BUDGET)
    assert cell_ok is para_ok is False


def test_a_raised_digit_matches_plain_digits_without_markup():
    cell_ok, para_ok = _markup("10⁵", "105", ZERO_BUDGET)
    assert cell_ok is para_ok is True


def test_a_lowered_digit_matches_the_raised_digit():
    cell_ok, para_ok = _markup("10⁵", "10<sub>5</sub>", ZERO_BUDGET)
    assert cell_ok is para_ok is True


def test_a_digit_set_apart_from_the_number_never_matches_the_raised_digit():
    for k in range(FOUR_EDITS):
        for inner in ("10⁵", "10<sup>5</sup>", "105"):
            cell_ok, para_ok = _markup("10 5", inner, k)
            assert cell_ok is para_ok is False, (k, inner)
        cell_ok, para_ok = _markup("10⁵", "10 5", k)
        assert cell_ok is para_ok is False, k


@pytest.mark.parametrize("gold, inner", [("10⁵", "10<sup>5</sup>"), ("2⁻³", "2<sup>-3</sup>")])
def test_a_markup_cell_is_not_cached_as_its_flattened_text(gold, inner):
    flat = inner.replace("<sup>", "").replace("</sup>", "").replace("<sub>", "").replace("</sub>", "")
    assert _markup(gold, inner)[0] and cell(gold, flat) and _markup(gold, inner)[0]


CELL_VS_PRESENT = [
    ("10⁵", "10<sup>5</sup>"),
    ("10⁵", "105"),
    ("105", "10<sup>5</sup>"),
    ("x⁻¹", "x<sup>-1</sup>"),
    ("x⁻¹", "x-1"),
    ("12 m²", "12 m<sup>2</sup>"),
    ("12 m²", "12 m2"),
    ("m²", "m2"),
    ("m²", "m<sup>2</sup>"),
    ("CO₂", "CO<sub>2</sub>"),
    ("CO₂", "CO2"),
    ("CO₂", "CO<sub>3</sub>"),
    ("10₅", "10<sub>5</sub>"),
    ("10₅", "105"),
    ("x²", "x<sub>2</sub>"),
    ("x²", "x2"),
    ("Revenue¹", "Revenue<sup>1</sup>"),
    ("Revenue¹", "Revenue1"),
    ("Revenue", "Revenue<sup>1</sup>"),
    ("kg m⁻²", "kg m<sup>-2</sup>"),
    ("kg m⁻²", "kg m-2"),
    ("5 kg", "5<br>kg"),
    ("5 kg", "5\nkg"),
    ("HARBOR", "HAR-<br>BOR"),
    ("harbor", "har- bor"),
    ("foo-Bar", "foo- Bar"),
    ("1,000", "1,000"),
    ("1,000", "1 000"),
    ("1,000", "1000"),
    ("$12", "$ 12"),
    ("$12", "12 $"),
    ("4.8%", "4.8 %"),
    ("-5", "−5"),
    ("-5", "(5)"),
    ("5 kg", "5kg"),
    ("5 kg", "5 mg"),
    ("½", "1/2"),
    ("1½", "1 1/2"),
    ("1½", "11/2"),
    ("①", "1"),
    ("2023", "2023<sup>a</sup>"),
    ("Total 40", "Total40"),
    ("40", "Total40"),
    ("[1]", "<sup>1</sup>"),
    ("a [1] b", "a<sup>1</sup> b"),
]


@pytest.mark.parametrize("k", [ZERO_BUDGET, UNIT_BUDGET, TWO_EDITS])
@pytest.mark.parametrize("gold, inner", CELL_VS_PRESENT)
def test_a_cell_equals_present_on_the_same_markup(gold, inner, k):
    cell_ok, para_ok = _markup(gold, inner, k)
    assert cell_ok == para_ok, (gold, inner, k)


@pytest.mark.parametrize(
    ("k", "want_cell"),
    [(ZERO_BUDGET, False), (UNIT_BUDGET, False), (TWO_EDITS, False), (THREE_EDITS, True)],
)
def test_cell_with_extra_unit_costs_blank_plus_unit_letters(k, want_cell):
    cell_ok, para_ok = _markup("10\u2075", "10<sup>5</sup> kg", k)
    assert (cell_ok, para_ok) == (want_cell, True), k


@pytest.mark.parametrize("k", [ZERO_BUDGET, UNIT_BUDGET, TWO_EDITS])
@pytest.mark.parametrize("gold, inner", [("a [1] b", "a<sup>1</sup> b")])
def test_a_bracketless_note_does_not_make_the_claim(gold, inner, k):
    assert _markup(gold, inner, k) == (False, False)


@pytest.mark.parametrize("k", [ZERO_BUDGET, UNIT_BUDGET, TWO_EDITS])
def test_an_in_block_line_break_is_a_blank_a_unit_binds_across(k):
    assert _markup("5 kg", "5<br>kg", k) == (True, True)


@pytest.mark.parametrize("k", [ZERO_BUDGET, UNIT_BUDGET, TWO_EDITS])
def test_a_footnote_letter_after_a_number_is_not_cell_content(k):
    # a footnote letter written as the cell's last superscript is not content (case cell-sup), after a bare
    # number as after `1,240`
    assert _markup("2023", "2023<sup>a</sup>", k) == (True, True)
    assert _markup("2024", "2023<sup>a</sup>", k) == (False, False)


@pytest.mark.parametrize(
    "gold, got, ok",
    [
        ("92 [41]", "92 [41]", True),
        ("92 [41]", "92 [42]", False),
        ("92 [41]", "92 [4]", False),
        ("92 [41]", "92", False),
        ("RNA hybrid [ 69 ]", "RNA hybrid [ 60 ]", False),
        ("RNA hybrid [ 69 ]", "RNA hybrid [ 69 ]", True),
    ],
)
def test_a_bracketed_mark_in_a_cell_is_compared_as_present_compares_it(gold, got, ok):
    assert cell(gold, got, ZERO_BUDGET) is ok
    assert _present(gold, got, ZERO_BUDGET) is ok


@pytest.mark.parametrize(
    "got, ok",
    [
        ("Yerrabothala, 2018 [ 45 ]; Boluda, 2021 [ 46 ]", True),
        ("Yerrabothala, 2018 [ 46 ]; Boluda, 2021 [ 45 ]", False),
        ("Yerrabothala, 2018 [ 45 ]; Boluda, 2021", False),
    ],
)
def test_a_bracketed_mark_in_a_row_group_is_compared(got, ok):
    gold = "Yerrabothala, 2018 [ 45 ]; Boluda, 2021 [ 46 ]"
    page = f'<table><tr><th rowspan="2">{got}</th><td>x</td></tr><tr><td></td></tr></table>'
    assert _cell_rows({"cell": "x", "row_groups": [gold]}, page) is ok


# Leading dash numbers and bold head rows for blank_field checks.


@pytest.mark.parametrize("claim", ["7", "-7", "- 7", "x", "7 x"])
@pytest.mark.parametrize("text", ["- 7", "-7", "\u2013 7", "- 7 x", "a - 7"])
def test_a_cell_and_a_paragraph_holding_the_same_text_give_the_same_verdict(claim, text):
    assert _blank_found(claim, f"<table><tr><td>{text}</td></tr></table>") == _blank_found(
        claim, f"<p>{text}</p>"
    )


def test_the_number_after_a_spaced_hyphen_that_starts_a_cell_is_found_unsigned():
    assert _blank_found("7", "<table><tr><td>- 7</td></tr></table>")
    assert _blank_found("- 7", "<table><tr><td>- 7</td></tr></table>")
    assert not _blank_found("-7", "<table><tr><td>- 7</td></tr></table>")
    assert not _blank_found("7", "<table><tr><td>-7</td></tr></table>")


def test_a_lone_bold_cell_over_two_slots_is_a_head_row_for_the_blank_check_as_for_headings():
    below = "<table><tr><td colspan=2>{a}</td></tr><tr><td>x</td><td>y</td></tr></table>"
    assert _blank_after("a", below.format(a="a"))
    assert not _blank_after("a", below.format(a="<b>a</b>"))
    assert _blank_after("a", below.format(a="<i>a</i>"))


def test_a_single_bold_cell_of_one_slot_is_no_head_row():
    assert _blank_after("a", "<table><tr><td><b>a</b></td></tr><tr><td>x</td></tr></table>")


def test_a_cell_carried_by_a_row_span_is_a_cell_of_the_row():
    t = (
        "<table><tr><td rowspan=2>{z}</td><td>q</td></tr><tr><td>{a}</td></tr>"
        "<tr><td>x</td><td>y</td></tr></table>"
    )
    assert not _blank_after("a", t.format(a="<b>a</b>", z="<b>z</b>"))
    assert _blank_after("a", t.format(a="<b>a</b>", z="z"))


# Cell seams beside punctuation.


@pytest.mark.parametrize(
    "gold,cells",
    [
        ("Total (40)", ["Total (40", ")"]),
        ("Total (x)", ["Total (x", ")"]),
        ("a (b) c", ["a (b", ") c"]),
        ("Total 40.", ["Total 40", "."]),
        ("a, b", ["a", ", b"]),
        ("a, b", ["a,", "b"]),
        ("M (SD)", ["M (SD", ")"]),
    ],
)
@pytest.mark.parametrize("k", [ZERO_BUDGET, UNIT_BUDGET])
def test_a_cell_seam_beside_punctuation_is_free(gold, cells, k):
    assert _present_cells(gold, cells, k)


@pytest.mark.parametrize(
    "gold,cells",
    [
        ("Total 40", ["Total", "40"]),
        ("a b", ["a", "b"]),
    ],
)
def test_a_cell_seam_stands_for_one_blank(gold, cells):
    assert _present_cells(gold, cells, ZERO_BUDGET)


@pytest.mark.parametrize(
    "gold,cells",
    [
        ("TotalDue", ["Total", "Due"]),
        ("Total40", ["Total", "40"]),
    ],
)
def test_a_cell_seam_between_letters_or_digits_is_still_charged(gold, cells):
    assert not _present_cells(gold, cells, ZERO_BUDGET)
    assert _present_cells(gold, cells, UNIT_BUDGET)


def test_a_cell_seam_never_joins_two_rows():
    page = "<table><tr><td>Total (40</td></tr><tr><td>)</td></tr></table>"
    assert not text_claims.present(
        schema.Present(schema.Text("Total (40) x", UNIT_BUDGET)),
        views.html(page),
    )[0]
    page = "<table><tr><td>Total</td></tr><tr><td>40</td></tr></table>"
    assert not text_claims.present(
        schema.Present(schema.Text("Total 40", UNIT_BUDGET)),
        views.html(page),
    )[0]


# Trailing leader runs in relation texts.


def test_a_trailing_run_in_a_relation_text_reads_as_in_a_cell_claim() -> None:
    alph = ("a", " ", ".", "\u2026", "-")
    for length in range(LEADER_EXHAUSTIVE_MAX_LEN):
        for tup in itertools.product(alph, repeat=length):
            s = "Hettinger" + "".join(tup)
            with witness_check(locals()):
                assert _relation_claim("Hettinger", s) == _raw_claim("Hettinger", s), s
    rng = random.Random(LEADER_RANDOM_SEED)
    ralph = list("ab \t.,-\u2014\u2026\u00b7") + ["<b>", "</b>", " . ", "\u2026 "]
    for _ in range(LEADER_RANDOM_TRIALS):
        s = "Hettinger" + "".join(
            rng.choice(ralph) for _ in range(rng.randint(ZERO_BUDGET, LEADER_RANDOM_MAX_LEN))
        )
        with witness_check(locals()):
            assert _relation_claim("Hettinger", s) == _raw_claim("Hettinger", s), s


def test_a_long_leader_run_that_does_not_end_a_relation_text_is_read_in_bounded_time() -> None:
    for size in LEADER_LONG_SIZES:
        page = "\u2026" * size + " x"
        with witness_check(locals()):
            assert _relation_claim("Hettinger", page) == _raw_claim("Hettinger", page) is False

    def read(n):
        page = "\u2026" * n + " x"
        return lambda: (_relation_claim("Hettinger", page), _raw_claim("Hettinger", page))

    assert_linear_work(read, sizes=LEADER_LINEAR_SIZES, per_unit=LEADER_LINEAR_WORK_PER_UNIT)


# Math spans and block elements as lines inside a cell.


@pytest.mark.parametrize(
    "want,inner",
    [
        ("Y = 0.26x + 84.30", "$Y = 0.26x + 84.30$"),
        ("90.8 ± 2.0 (86.3–93.7)", r"$$9 0 . 8 \pm 2 . 0 \left( 8 6 . 3 - 9 3 . 7 \right)$$"),
        ("90.8", "$9 0 . 8$"),
        ("90.8", "90.8"),
    ],
)
def test_a_math_span_is_read_as_it_renders(want, inner):
    assert _block_verdict(want, inner)


@pytest.mark.parametrize(
    "want,inner",
    [
        ("90.8", "$9 1 . 8$"),
        ("90.8", "$90.9$"),
        ("Y = 0.26x + 84.30", "$Y = 0.27x + 84.30$"),
        ("5", "$10^5$"),
    ],
)
def test_a_math_span_with_another_value_fails(want, inner):
    assert not _block_verdict(want, inner)


BLOCK_LIST = "<ul><li>Medical assistant (7)</li><li>Medical technician (1)</li></ul>"


@pytest.mark.parametrize(
    "inner",
    [
        "Medical assistant (7)<br>Medical technician (1)",
        BLOCK_LIST,
        "<p>Medical assistant (7)</p><p>Medical technician (1)</p>",
        "<div>Medical assistant (7)</div><div>Medical technician (1)</div>",
    ],
)
def test_a_line_of_a_cell_matches_whatever_makes_the_lines(inner):
    assert _block_verdict("Medical assistant (7)", inner)
    assert _block_verdict("Medical technician (1)", inner)


@pytest.mark.parametrize("inner", [BLOCK_LIST, "Medical assistant (7)<br>Medical technician (1)"])
def test_a_text_that_is_no_line_still_fails(inner):
    assert not _block_verdict("Medical (7)", inner)
    assert not _block_verdict("Medical assistant (1)", inner)


def test_the_whole_cell_still_matches():
    assert _block_verdict("Medical assistant (7) Medical technician (1)", BLOCK_LIST)


def test_a_neighbour_matches_by_one_of_its_block_lines():
    page_html = "<table><tr><td>A</td><td><ul><li>5</li><li>50</li></ul></td></tr></table>"
    for br in (False, True):
        page = page_html.replace("<ul><li>5</li><li>50</li></ul>", "5<br>50") if br else page_html
        parsed = gold_tests.parse(
            "p",
            {
                "tests": [
                    {
                        "id": "a",
                        "test_type": "table_cell",
                        "output_type": "html",
                        "derivation": "authored",
                        "tags": [],
                        "args": {
                            "cell": {"text": "A", "max_diffs": ZERO_BUDGET},
                            "right": {"text": "50", "max_diffs": ZERO_BUDGET},
                        },
                        "settings": {},
                    }
                ]
            },
        )
        with witness_check(locals()):
            assert score({"html": page}, parsed)[0].result == "pass"
