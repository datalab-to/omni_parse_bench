"""1117 11:41 (red team, math identity): a gold math span matches itself at every point and k (reflexivity), also a Number with a signed subscript and an exponent on a bare
operator after a Number. space_charged (the all-on config)."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


@pytest.mark.parametrize("gold", ["$1_{-1}$", "$1 _{-1}$", "$1.5+^2$", "\\(1.5+^2\\)", "$1 _{2}$", "$x _{-1}$", "$1 ^{-1}$", "$1_2$", "$2+^3$", "$a_{-1}$"])
@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_math_span_matches_itself(gold, point):
    assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{gold}</p>"), point, 0)


@pytest.mark.parametrize("gold", ["$1_{-1}$", "$1.5+^2$"])
def test_cased(gold):
    assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{gold}</p>"), "Cased", 0)
