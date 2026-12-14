"""A raised or lowered digit is the plain digit at Cased and Words (the raised-digit rule) after a
separator as it is after a letter: gold `iMyc-2` meets `iMyc-₂`, `iMyc-<sub>2</sub>`, `iMyc-$_2$` and
`iMyc-²`, in `present` and in `table_cell`, as `H2O` meets `H₂O`. What stays: the sign of a raised
exponent (`x⁻²`), a changed digit, and a lowered digit after a blank or an operator."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import table_cells as TCELL
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str) -> bool:
    return R.present(TC.Present(TC.Text(gold, 0)), views.html(f"<p>{page}</p>"))[0]


def cell(gold: str, page: str) -> bool:
    html = views.html(f"<table><tr><td>{page}</td></tr></table>")
    return TCELL.table_cell(TCELL.TableCell(gold, {}, 0), html)[0]


LOWERED = [
    ("iMyc-2", "iMyc-₂"),
    ("iMyc-2", "iMyc-<sub>2</sub>"),
    ("iMyc-2", "iMyc-$_2$"),
    ("iMyc-2", "iMyc-$_{2}$"),
    ("x/2", "x/₂"),
    ("x.2", "x.₂"),
    ("x_2", "x_₂"),
    ("a-5", "a-₅"),
    ("x-12", "x-₁₂"),
    ("x-12", "x-<sub>12</sub>"),
    ("x-1-2", "x-₁-₂"),
]


@pytest.mark.parametrize("gold,page", LOWERED)
def test_a_lowered_digit_after_a_separator_is_the_plain_digit(gold, page):
    assert present(gold, page)
    assert cell(gold, page)


@pytest.mark.parametrize(
    "gold,page", [("iMyc-2", "iMyc-²"), ("x/2", "x/²"), ("x.2", "x.²"), ("x-12", "x-¹²")]
)
def test_a_raised_glyph_after_a_separator_is_the_plain_digit(gold, page):
    assert present(gold, page)
    assert cell(gold, page)


@pytest.mark.parametrize(
    "gold,page", [("iMyc-2", "iMyc-₃"), ("iMyc-2", "iMyc-<sub>3</sub>"), ("x-12", "x-₁₃")]
)
def test_a_changed_lowered_digit_still_fails(gold, page):
    assert not present(gold, page)
    assert not cell(gold, page)


@pytest.mark.parametrize("gold,page", [("H2O", "H₂O"), ("CO2", "CO<sub>2</sub>")])
def test_after_a_letter_it_still_holds(gold, page):
    assert present(gold, page)
    assert cell(gold, page)


def test_a_raised_minus_is_a_sign_not_a_separator_before_a_subscript():
    # `x-2` against the raised minus (`x⁻²`) keeps its verdicts, and the lowered minus stays a printed sign
    assert present("x-2", "x⁻²") and cell("x-2", "x⁻²")
    assert present("x-2", "x<sup>-2</sup>")
    assert not present("x-2", "x⁻³")
    assert not present("x-2", "x-⁻²") and not cell("x-2", "x-⁻²")
    assert not present("x-2", "x−₂") and not cell("x-2", "x−₂")


def test_a_gold_with_its_own_lowered_digit_reads_as_plain_too():
    assert present("x-₂", "x-₂") and present("x-₂", "x-2") and present("x-₂", "x-²")
