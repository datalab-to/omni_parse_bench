"""1117 13:10(6) U2 (check 4): a gold that ends in a spaced dash ('Fax: +91-22 -') is found where the page
continues '- 6902 4019': the window ends at the dash. space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_gold_ending_in_a_spaced_dash_is_found_before_the_next_number(point):
    for gold, page in (("Fax: +91-22 -", "<p>Fax: +91-22 - 6902 4019</p>"), ("22 -", "<p>22 - 6902</p>")):
        assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, 0)


def test_a_dash_glued_to_the_next_number_is_its_sign():
    assert not chain.match(
        chain.tokens_of_gold("Fax: +91-22 -"),
        chain.tokens_of_output("<p>Fax: +91-22 -6902 4019</p>"),
        "Words",
        0,
    )
