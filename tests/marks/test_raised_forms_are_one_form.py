"""The raised forms of an exponent, a glyph (`m²`), `<sup>2</sup>` and a math `^` (`$^2$`, `$^{2}$`,
`$\\mathrm{m}^{2}$`, spaced or in doubled braces), are one form on either side, whatever the word: unit
binding decides only how a raised form meets a PLAIN digit (`MA6`), never makes two raised forms differ."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<table><tr><td>{page}</td></tr></table>"))[0]


@pytest.mark.parametrize("word", ["m", "MA", "cm", "K", "R", "x"])
@pytest.mark.parametrize("page", ["{w}²", "{w}<sup>2</sup>", "{w}$^2$", "{w}$^{{2}}$"])
def test_the_raised_forms_are_one_form_after_any_word(word, page):
    assert present(f"area, {word}²", f"area, {page.format(w=word)}")


@pytest.mark.parametrize(
    "page",
    [
        "$\\mathrm { m } ^ { 2 }$",
        "$\\mathrm{m}^{2}$",
        "$\\text{m}^2$",
        "$m^2$",
    ],
)
def test_a_spaced_mathrm_exponent_reads_as_the_glyph(page):
    assert present("area, m²", f"area, {page}")


@pytest.mark.parametrize(
    "page",
    [
        "BMI (kg/m $ ^{{2}} $), M $ \\pm $ SD",
        "BMI (kg/m$^{2}$), M ± SD",
        "BMI (kg/m $^2$), M ± SD",
        "BMI (kg/m<sup>2</sup>), M ± SD",
    ],
)
def test_a_math_span_of_only_an_exponent_after_a_unit_is_its_exponent(page):
    assert present("BMI (kg/m²), M ± SD", page)


@pytest.mark.parametrize(
    "page",
    [
        "BMI (kg/m $ ^{{3}} $), M $ \\pm $ SD",  # a changed digit
        "BMI (kg/m $ ^{{2}} $), M $ \\mp $ SD",  # a changed sign
        "area, $\\mathrm { m } ^ { 3 }$",
    ],
)
def test_the_one_form_does_not_widen(page):
    gold = "area, m²" if page.startswith("area") else "BMI (kg/m²), M ± SD"
    assert not present(gold, page)


@pytest.mark.parametrize(
    "gold,page",
    [
        ("Post-accl5", "$ Post-accl^{{5}} $"),
        ("Bi et al. 16", "Bi et al. $ ^{{16}} $"),  # an exponent-only span after a word that is no unit
        ("Model (R2adj)", "Model  $ (R^{{2}}_{adj}) $"),
        ("Model (R2adj)", "Model $\\left( R ^ { 2 } { } _ { \\mathrm { a d j } } \\right)$"),
    ],
)
def test_a_script_inside_a_longer_span_keeps_reading_as_a_plain_digit(gold, page):
    # only a span that is just an exponent reads as the glyph; a longer span reads as before
    assert present(gold, page)
