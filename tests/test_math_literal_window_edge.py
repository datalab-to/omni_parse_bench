"""v1.5m M1 (1117 18:40a): math pairing on an output is add-only; the literal reading of `$...$` stays
available, so a gold that is the start of a formula's text (`5.44x10` before `^{-4}`) matches the literal
characters of `$p = 5.44x10^{-4}$` at k=0 (every point). Each row's oracle minimum k is 0 at Text, Cased and
Words (real rows: tok_tables_derived_5416b4a4_p7_0 / _4, nanonets-ocr2 and minicpm-ocr)."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def least(gold: str, html: str, point: str) -> int | None:
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(html)
    return next((k for k in range(1 if point == "Cased" else 3) if chain.match(g, o, point, k)), None)


ROWS = [
    ("5.44x10", "<p>$p = 5.44x10^{-4}$</p>"),
    ("5.44x10", "<p>F = 0.13, $p = 5.44x10^{-4}$; F</p>"),
    ("2.82x10", "<p>$F = 0.04, p = 2.82x10^{-7}$</p>"),
    ("2.82x10", "<p>( $F = 0.04, p = 2.82x10^{-7}$ )</p>"),
    ("5.44x10", "<table><tr><td>$p = 5.44x10^{-4}$</td></tr></table>"),
    ("5.44x10", "<table><tr><td>a</td><td>$p = 5.44x10^{-4}$</td></tr></table>"),
    ("5.44x10", "<p>$p = 5.44x10_{4}$</p>"),
    ("x10", "<p>$q x10^{-4}$</p>"),
    ("x10", "<p>x10<sup>-4</sup></p>"),
]


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("gold, html", ROWS)
def test_gold_before_a_math_exponent_matches_the_literal_reading(gold, html, point):
    assert least(gold, html, point) == 0
