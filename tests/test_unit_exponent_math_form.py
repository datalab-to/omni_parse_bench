"""1117 13:45 (2): the exponent changes the unit; the math form `3250 $m^{2}$` is not gold `3250m`, like the
glyph `m²`."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


@pytest.mark.parametrize("out", ["3250 $m^{2}$", "3250 $m^2$", r"3250 \(m^{2}\)"])
@pytest.mark.parametrize("gold", ["3250m", "3250 m"])
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_math_exponent_is_not_the_plain_unit(gold, out, point):
    assert not at(gold, out, point)


@pytest.mark.parametrize("out", ["3250 $m$", r"3250 \(m\)"])
@pytest.mark.parametrize("gold", ["3250m", "3250 m"])
def test_math_unit_without_exponent_still_matches(gold, out):
    assert at(gold, out, "Words")
