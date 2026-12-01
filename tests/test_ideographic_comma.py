"""09:05 (2) (1117, spec v1.5 08:55): U+3001 '、' equals ',' at EVERY point, like the U+FF0C fold (and U+3002
'。' = '.' already); the roles are unchanged: '、' never joins digits."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def least(gold: str, out: str, point: str, top: int = 2):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    if point == "Cased":
        return 0 if chain.match(g, o, point, 0) else None
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("a、b", "a,b"),
        ("a,b", "a、b"),
        ("x a、 b", "x a, b"),
        ("a。b", "a.b"),
        ("a.b", "a。b"),
        ("a、b", "a、b"),
    ],
)
def test_the_ideographic_comma_and_full_stop_equal_their_ascii_marks(gold, out, point):
    assert least(gold, out, point) == 0


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_the_ideographic_comma_never_joins_digits(point):
    assert least("1、234", "1,234", point) is None
