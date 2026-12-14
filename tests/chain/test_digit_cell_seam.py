"""A cell boundary never joins or groups digits (R2 item 6), and an ASCII space between a gold's digits
never groups them (O3): the Text claim `VITAMIN B12 352 200-1100 pg/mL` is found in three cells, as it
is in one paragraph. A Number claim, and a gold grouped by a no-break or thin space, is still not found
across a seam."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, text_claims
from omni_parse_bench.scorers.unit_tests.text_claims import Number, Text

CELLS = "<table><tr><td>{}</td><td>{}</td></tr></table>"


def found(arg, page):
    return text_claims.found(arg, views.html(page))[0]


# (a block break between two digit runs stays a charged blank, `12 34` over two paragraphs is not found: that
# pin is unchanged)
@pytest.mark.parametrize("gold", ["123 456", "12 34", "1 000", "999 100", "2 345"])
@pytest.mark.parametrize(
    "make",
    [
        lambda a, b: CELLS.format(a, b),
        lambda a, b: f"<p>{a}<br>{b}</p>",
        lambda a, b: f"<p>{a} {b}</p>",
    ],
)
def test_a_text_claims_ascii_spaced_digits_are_found_across_cells_and_lines(gold, make):
    a, b = gold.split(" ")
    assert found(Text(gold, 0), make(a, b))


def test_the_row_of_the_panel_in_three_cells():
    gold = "VITAMIN B12 352 200-1100 pg/mL"
    page = "<table><tr><td>VITAMIN B12</td><td>352</td><td>200-1100 pg/mL</td></tr></table>"
    assert found(Text(gold, 0), page)
    assert found(Text(gold, 0), f"<p>{gold}</p>")
    assert found(Text(gold, 0, exact_case=True), page)


def test_the_cells_still_do_not_join_into_one_number_or_swap_places():
    assert not found(Text("123456", 0), CELLS.format("123", "456"))
    assert not found(Text("123 456", 0), CELLS.format("456", "123"))
    assert not found(Text("123 456", 0), CELLS.format("123", "457"))
    assert not found(Text("123 456", 0), "<table><tr><td>123</td></tr><tr><td>456</td></tr></table>")


@pytest.mark.parametrize("gold", ["123 456", "123 456", "123 456"])
def test_a_gold_grouped_by_a_no_break_or_thin_space_is_not_found_across_cells(gold):
    assert not found(Text(gold, 0), CELLS.format("123", "456"))
    assert found(Text(gold, 0), "<p>123 456</p>")


def test_a_number_claim_is_not_found_across_cells():
    assert not found(Number("123 456"), CELLS.format("123", "456"))
    assert found(Number("123 456"), "<p>123 456</p>")
    assert not repeat.repeat(repeat.Repeat(Number("123 456"), 1), views.html(CELLS.format("123", "456")))[0]
    assert repeat.repeat(repeat.Repeat(Text("123 456", 0), 1), views.html(CELLS.format("123", "456")))[0]
