"""A reserved word of two letters or more (spec R2: MA, PA, ET, ...; the one-letter units m, K, W, s stay
units) binds a raised digit as a unit exponent only after a unit operator or a number. Elsewhere it is a word
with a footnote digit: `MA<sup>6</sup>` and `MA⁶` meet a gold's `MA6` (and `MA⁶`), as `MA$^{6}$` does;
`kg/m<sup>2</sup>`, `W/m²/K⁴` and `5 MA<sup>2</sup>` stay units."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<table><tr><td>{page}</td></tr></table>"))[0]


@pytest.mark.parametrize("word", ["MA", "PA", "ET", "das"])
@pytest.mark.parametrize("gold", ["a {w}6 b", "a {w}⁶ b"])
@pytest.mark.parametrize(
    "page",
    ["a {w}<sup>6</sup> b", "a {w}⁶ b", "a {w}$^{{6}}$ b", "a {w}<sup>6</sup>(% b"],
)
def test_a_raised_digit_after_a_reserved_word_meets_the_glued_digit(word, gold, page):
    if page.endswith("(% b"):
        gold = gold.replace(" b", "(% b")
    assert present(gold.format(w=word), page.format(w=word))


@pytest.mark.parametrize(
    "gold,page",
    [
        ("a m² b", "a m² b"),
        ("a kg/m² b", "a kg/m<sup>2</sup> b"),
        ("W/m²/K⁴", "W/m<sup>2</sup>/K<sup>4</sup>"),
        ("W/m²/K⁴", "W/m²/K⁴"),
        ("a 5 MA² b", "a 5 MA<sup>2</sup> b"),
        ("a 5 m² b", "a 5 m<sup>2</sup> b"),
        ("a cm² b", "a cm<sup>2</sup> b"),
    ],
)
def test_a_unit_keeps_its_exponent(gold, page):
    assert present(gold, page)


@pytest.mark.parametrize(
    "gold,page",
    [
        ("a MA6 b", "a MA<sup>7</sup> b"),
        ("a MA⁶ b", "a MA<sup>7</sup> b"),
        ("a kg/m² b", "a kg/m<sup>3</sup> b"),
    ],
)
def test_a_changed_digit_still_fails(gold, page):
    assert not present(gold, page)
