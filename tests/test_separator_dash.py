"""08:00 A (Hunter, amends SS1): '-', U+2010 or U+2011 with a blank on both sides, after a Word or a Number,
is a separator, not a Sign. Its blanks are priced by the separator law and SP; a dash glued to its Number on
the right (blank only on the left) is still a Sign."""

import pytest

from omni_parse_bench import chain


def least(gold: str, out: str, point: str = "Words", top: int = 6):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


@pytest.mark.parametrize(("gold", "out"), [("D - 1", "D -1"), ("D -1", "D - 1")])
def test_sign_versus_separator_fails_at_every_budget(gold, out):
    assert least(gold, out) is None


def test_the_control():
    assert least("D -1", "D -1") == 0


