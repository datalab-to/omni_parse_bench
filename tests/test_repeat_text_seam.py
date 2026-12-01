"""1117 11:47 (a) (realDG row 9): a cell seam (or any block break) is a blank, so 'Card</td><td>iac' is no
'Cardiac' for a repeat Text; a gold's own blank still meets any page blank (the old laxity). (b) a
letter-initial Code ('p300', 'p300/CBP') holds no copy of the Number 300. space_charged."""

import pytest

from omni_parse_bench.reading import views


from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import text_claims
def rep(content, page, n):
    return repeat.repeat(repeat.Repeat(content, n), views.html(page))[0]


def test_a_cell_seam_is_a_blank_not_a_glue():
    page = "<table><tr><td>Card</td><td>iac</td></tr></table><p>Cardiac</p>"
    assert rep(text_claims.Text("Cardiac", 0), page, 1) and not rep(text_claims.Text("Cardiac", 0), page, 2)


def test_a_paragraph_break_is_a_blank_too():
    assert not rep(text_claims.Text("Cardiac", 0), "<p>Card</p><p>iac</p>", 1)


def test_a_gold_blank_meets_any_page_blank():
    assert rep(text_claims.Text("heart rate", 0), "<p>heart</p><p>rate</p>", 1)


@pytest.mark.parametrize("page", ["<p>p300 and p300/CBP</p>", "<p>p300/CBP</p>"])
def test_the_digits_of_a_code_are_no_number_copy(page):
    assert rep(text_claims.Number("300"), page, 0)
