"""After a listed unit a gold's raised glyph (`kg/m²`, `W/m²/K⁴`), a `<sup>` and a math `^` are one form
(docs/scoring/reader.md; present-text.md "Footnote markers"), also when the whole formula is one math span.
Pins that stay: a changed digit and a changed unit letter or case fail."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "gold,page",
    [
        ("kg/m² here", "kg/m$^2$ here"),
        ("kg/m² here", "kg/m$^{2}$ here"),
        ("kg/m² here", "kg/m<sup>2</sup> here"),
        ("kg/m² here", "kg/m² here"),
        ("W/m²/K⁴", "W/m$^2$/K$^4$"),
        ("W/m²/K⁴", "W/m<sup>2</sup>/K<sup>4</sup>"),
        ("constant(W/m²/K⁴)", "constant(W/m$^2$/K$^4$)"),
        ("constant(W/m²/K⁴)", "constant(<math>\\text{W}/\\text{m}^2/\\text{K}^4</math>)"),
        ("W/m²", "$\\text{W}/\\text{m}^2$"),
        ("W/m²", "$W/m^2$"),
    ],
)
@pytest.mark.parametrize("k", [0, 1])
def test_a_glyph_after_a_unit_meets_the_math_exponent(gold, page, k):
    assert present(gold, page, k)


@pytest.mark.parametrize(
    "gold,page,want",
    [
        ("kg/m² here", "kg/m$^3$ here", False),
        ("W/m²/K⁴", "W/m$^2$/K$^3$", False),
        ("W/m²", "$W/m^3$", False),
        ("W/m²", "$W/M^2$", True),  # Option A2 + P12: no unit dictionary; Words is case-free
        ("W/m²", "$\\text{W}/\\text{M}^2$", True),
    ],
)
def test_the_math_exponent_does_not_widen(gold, page, want):
    assert present(gold, page, 0) is want
