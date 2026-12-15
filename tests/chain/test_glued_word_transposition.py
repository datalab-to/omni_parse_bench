"""Of a word glued after digits only the digit run and the letter
touching it are protected; a later letter edits at the ordinary price, and an adjacent swap of two
such letters is
one edit (osa), as in a word with no digit."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "gold,page",
    [
        ("2015Positive/", "2015Psoitive/"),
        ("2015Positive", "2015Psoitive"),
        ("abcPositive", "abcPsoitive"),
        ("2015Positive", "2015Positvie"),
        ("Table3Results", "Table3Reuslts"),
    ],
)
def test_a_swap_of_two_later_letters_of_a_glued_word_costs_one(gold, page):
    assert not present(gold, page, 0)
    assert present(gold, page, 1)


@pytest.mark.parametrize(
    "gold,page",
    [
        ("2015Positive", "2015oPsitive"),  # the letter touching the digit is in the swap
        ("2015Positive", "201P5ositive"),  # a swap touching the digit run
    ],
)
def test_a_swap_touching_the_digits_still_fails(gold, page):
    assert not present(gold, page, 1)


@pytest.mark.parametrize(
    "gold,page",
    [
        ("2015Positive", "2015Positve"),  # one deleted letter right of the digits
        ("2015Positive", "2015Poitive"),
        ("2015Positive", "2015Posxtive"),  # one substituted letter
        ("Positive2015", "Positve2015"),  # digits after the word
    ],
)
def test_one_deletion_or_substitution_right_of_the_digits_costs_one(gold, page):
    assert not present(gold, page, 0)
    assert present(gold, page, 1)


def test_two_deleted_letters_cost_two_with_or_without_digits():
    # 'Pstive' is two deletions from 'Positive' (o, i), as a one-edit count would have it: it is not one edit
    assert not present("Positive", "Pstive", 1) and present("Positive", "Pstive", 2)
    assert not present("2015Positive", "2015Pstive", 1) and present("2015Positive", "2015Pstive", 2)
