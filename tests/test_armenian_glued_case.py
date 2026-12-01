"""1117 (check 1): a gold Armenian word is not found in the same word glued to a capitalised one: 'միավորները'
~ 'միավորներըՄարզեր' fails at every point; with a blank it is found."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_glued_capital_is_no_seam(point):
    assert not chain.match(
        chain.tokens_of_gold("միավորները"), chain.tokens_of_output("<p>միավորներըՄարզեր</p>"), point, 0,
    )
    assert chain.match(
        chain.tokens_of_gold("միավորները"), chain.tokens_of_output("<p>միավորները Մարզեր</p>"), point, 0,
    )


def test_cyrillic_and_greek_seams_stay():
    assert chain.match(
        chain.tokens_of_gold("Постачальник"),
        chain.tokens_of_output("<p>ПостачальникТовариство</p>"),
        "Words",
        0,
    )
