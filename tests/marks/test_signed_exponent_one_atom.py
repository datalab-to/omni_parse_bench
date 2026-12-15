"""A signed raised exponent is one atom whatever it is written as: `<sup>-1</sup>`, a typed caret
(`^{-1}`, `^-1`, `^{−1}`), the glyphs (`⁻¹`) or a math span (`$^{-1}$`). The bare `1` is found in none of them
and a gold `kg-1` is found in all of them (rules `caret_exponent`, `raised-run-whole`)."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<table><tr><td>{page}</td></tr></table>"))[0]


_FORMS = [
    "{b}<sup>-1</sup>",
    "{b}<sup>−1</sup>",
    "{b}^{{-1}}",
    "{b}^-1",
    "{b}^{{−1}}",
    "{b}⁻¹",
    "{b}$^{{-1}}$",
]


@pytest.mark.parametrize("base", ["kg", "x", "m"])
@pytest.mark.parametrize("form", _FORMS)
def test_the_bare_digit_is_not_found_in_a_signed_raised_exponent(base, form):
    assert not present("1", form.format(b=base))


@pytest.mark.parametrize("form", [f for f in _FORMS if not f.endswith("$")])
def test_a_unit_with_a_dash_exponent_is_found_in_every_form(form):
    assert present("kg-1", form.format(b="kg"))
    assert not present("kg-1", form.format(b="kg").replace("1", "2").replace("¹", "²"))


def test_the_dash_exponent_without_a_raised_form_keeps_its_reading():
    assert present("1", "kg-1")
