"""A reserved word of two letters or more (spec R2: MA, PA, ET, ...) binds as a unit before a raised exponent
only in a unit context (after a unit operator or a number). Elsewhere it is a word: a math exponent after it
(`MA$^{6}$`, a footnote mark) reads as the plain digit a gold's glued `MA6` writes, as after any
non-unit word."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<table><tr><td>{page}</td></tr></table>"))[0]


@pytest.mark.parametrize(
    "page",
    [
        "$CV_{m}$ MA$^{6}$(% per generation)",
        "$CV_{m}$ MA$^{6}$ (% per generation)",
    ],
)
def test_a_footnote_digit_after_a_reserved_word_is_a_plain_digit(page):
    assert present("CVm MA6 (% per", page)


@pytest.mark.parametrize("word", ["MA", "PA", "ET", "das"])
def test_a_reserved_word_before_a_math_exponent_is_a_word(word):
    assert present(f"a {word}6 b", f"a {word}$^{{6}}$ b")
    assert present(f"a {word}6 b", f"a {word}$^6$ b")


@pytest.mark.parametrize(
    "gold,page",
    [
        ("a kg/m² b", "a kg/m$^2$ b"),
        ("W/m²/K⁴", "W/m$^2$/K$^4$"),
        ("a cm² b", "a cm$^2$ b"),
        ("W/m²", "$W/m^2$"),
    ],
)
def test_a_unit_in_a_unit_context_keeps_its_exponent(gold, page):
    assert present(gold, page)
