"""A present or order window may run across adjacent cells of one table row, the seam read as one blank (an
empty cell between is one more blank). It never crosses rows and never skips a cell; no token or number forms
across a seam; a single cell and a paragraph with the same text give the same verdict."""

import html

from hypothesis import example, given
from hypothesis import strategies as st

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema, text_claims

ZERO_BUDGET = 0
UNIT_BUDGET = 1
MAX_PROPERTY_BUDGET = 2
DEFAULT_TOP_BUDGET = 4
MIN_WORD_LEN = 1
MAX_WORD_LEN = 8
MIN_PHRASE_WORDS = 1
MAX_PHRASE_WORDS = 3

UNICODE_WORD = st.text(
    alphabet=st.characters(categories=("L", "Nd")),
    min_size=MIN_WORD_LEN,
    max_size=MAX_WORD_LEN,
)
LEADING_PREFIX = st.sampled_from(["", "- ", "-", "\u2013 "])
UNICODE_PHRASE = st.builds(
    lambda prefix, words: prefix + " ".join(words),
    LEADING_PREFIX,
    st.lists(UNICODE_WORD, min_size=MIN_PHRASE_WORDS, max_size=MAX_PHRASE_WORDS),
)
MATCH_POINTS = st.sampled_from(["Words", "Cased"])


def table(*rows: list[str]) -> str:
    return (
        "<table>"
        + "".join(
            "<tr>" + "".join(f"<td>{html.escape(c, quote=False)}</td>" for c in r) + "</tr>" for r in rows
        )
        + "</table>"
    )


def least(gold: str, page: str, point: str = "Words", top: int = DEFAULT_TOP_BUDGET):
    """The fewest edits at which the gold, as a text claim, is found."""
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(page)
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


@given(
    claim=UNICODE_PHRASE,
    text=UNICODE_PHRASE,
    k=st.integers(min_value=ZERO_BUDGET, max_value=MAX_PROPERTY_BUDGET),
    point=MATCH_POINTS,
)
@example(claim="Total 40", text="Total 40", k=ZERO_BUDGET, point="Words")
@example(claim="Total40", text="Total 40", k=UNIT_BUDGET, point="Words")
@example(claim="123 456", text="123 456", k=ZERO_BUDGET, point="Words")
@example(claim="1 000", text="1 000", k=ZERO_BUDGET, point="Cased")
@example(claim="7", text="- 7", k=ZERO_BUDGET, point="Words")
@example(claim="-7", text="- 7", k=ZERO_BUDGET, point="Words")
@example(claim="- 7", text="- 7", k=ZERO_BUDGET, point="Words")
@example(claim="Part B Totals", text="Part B Totals", k=ZERO_BUDGET, point="Cased")
def test_a_cell_and_a_paragraph_with_the_same_text_give_the_same_verdict(
    claim: str,
    text: str,
    k: int,
    point: str,
) -> None:
    esc = html.escape(text, quote=False)
    cell_html = f"<table><tr><td>{esc}</td></tr></table>"
    para_html = f"<p>{esc}</p>"
    gold_tokens = chain.tokens_of_gold(claim)
    assert chain.match(gold_tokens, chain.tokens_of_output(cell_html), point, k) == chain.match(
        gold_tokens, chain.tokens_of_output(para_html), point, k
    )
    if point == "Words":
        assert (
            text_claims.found(schema.Text(claim, k), views.html(cell_html))[0]
            == text_claims.found(schema.Text(claim, k), views.html(para_html))[0]
        )


def test_a_window_runs_across_adjacent_cells_of_a_row_with_the_seam_a_blank():
    assert least("Total 40", table(["Total", "40"])) == ZERO_BUDGET
    assert least("Total40", table(["Total", "40"])) == UNIT_BUDGET
    assert least("Net Total 40 kg", table(["Net", "Total", "40 kg"])) == ZERO_BUDGET


def test_a_window_never_crosses_rows_nor_skips_a_cell():
    assert least("Total 40", table(["a", "Total"], ["40", "b"])) is None
    assert least("Total 40", table(["Total", "xyz", "40"]), top=UNIT_BUDGET) is None


def test_an_empty_cell_is_one_more_blank_priced_by_sp():
    assert least("Total 40", table(["Total", "", "40"]), "Cased") == UNIT_BUDGET
    assert least("Total 40", table(["Total", "", "40"]), "Words") == UNIT_BUDGET
    assert least("Total 40", table(["Total", "", "40"]), "Cased", ZERO_BUDGET) is None


def test_no_number_forms_across_a_seam():
    assert least("1\u202f000", table(["1", "000"])) is None
    assert least("1\u00a0000", table(["1", "000"])) is None
    assert least("1\u2009000", table(["1", "000"])) is None
    assert least("1000", table(["1", "000"])) is None
    assert least("3.5", table(["3.", "5"])) is None
    assert least("20 23", table(["20", "23"])) == ZERO_BUDGET


def test_a_text_claims_ascii_space_between_digits_never_groups_so_a_seam_is_its_blank():
    assert least("123 456", table(["123", "456"])) == ZERO_BUDGET
    assert least("1 000", table(["1", "000"])) == ZERO_BUDGET
    assert (
        least("VITAMIN B12 352 200-1100 pg/mL", table(["VITAMIN B12", "352", "200-1100 pg/mL"]))
        == ZERO_BUDGET
    )
    assert least("12 34", table(["12", "34"])) == ZERO_BUDGET


def test_a_colspan_cell_is_one_cell_so_the_seam_after_it_is_one_blank():
    spanning = "<table><tr><td colspan=2>Part B</td><td>Totals</td></tr></table>"
    assert least("Part B Totals", spanning) == ZERO_BUDGET
    assert least("Part B Totals", spanning, "Cased", ZERO_BUDGET) == ZERO_BUDGET
    assert (
        least(
            "Part B Totals",
            "<table><tr><td>Part B</td><td></td><td>Totals</td></tr></table>",
            "Cased",
            ZERO_BUDGET,
        )
        is None
    )
    assert (
        least(
            "Part B Totals",
            "<table><tr><td colspan=3>Part B</td><td>Totals</td></tr></table>",
            "Cased",
            ZERO_BUDGET,
        )
        == ZERO_BUDGET
    )
