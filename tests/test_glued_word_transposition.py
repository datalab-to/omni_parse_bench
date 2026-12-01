# ruff: noqa: E501
"""spec_decisions_v15.md 15:20 (withdrawing 15:15): of a word glued after digits only the digit run and the letter
touching it are protected; a later letter edits at the ordinary price, and an adjacent swap of two such letters is
one edit (osa), as in a word with no digit."""
import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("gold,page", [
    ("2015Positive/", "2015Psoitive/"),
    ("2015Positive", "2015Psoitive"),
    ("abcPositive", "abcPsoitive"),
    ("2015Positive", "2015Positvie"),
    ("Table3Results", "Table3Reuslts"),
])
def test_a_swap_of_two_later_letters_of_a_glued_word_costs_one(gold, page):
    assert not present(gold, page, 0)
    assert present(gold, page, 1)


@pytest.mark.parametrize("gold,page", [
    ("2015Positive", "2015oPsitive"),  # the letter touching the digit is in the swap
    ("2015Positive", "201P5ositive"),  # a swap touching the digit run
])
def test_a_swap_touching_the_digits_still_fails(gold, page):
    assert not present(gold, page, 1)
