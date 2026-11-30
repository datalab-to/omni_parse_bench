"""1117 13:45 (2): the exponent changes the unit, so a gold `3250 m` (or `3250m`) is not the page's `3250 m²`.
Regression only: already true. KNOWN DEVIATION (not fixed): the math form `3250 m$^2$` still finds `3250 m`: its raised digit is a Mark outside the Qty window."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


@pytest.mark.parametrize("out", ["3250 m²", "3250 m<sup>2</sup>", "3250 m2"])
@pytest.mark.parametrize("gold", ["3250m", "3250 m"])
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_gold_unit_is_not_the_page_unit_with_an_exponent(gold, out, point):
    assert not at(gold, out, point)


@pytest.mark.parametrize("gold, out", [("3250 m", "3250 m"), ("5 m2", "5 m²"), ("5 m2", "5 m<sup>2</sup>")])
def test_the_same_exponent_and_a_footnote_mark_still_match(gold, out):
    assert at(gold, out, "Words")
