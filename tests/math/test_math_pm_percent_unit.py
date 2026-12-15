"""Math written for a symbol, a percent or a unit reads as the text it renders (docs/scoring/reader.md,
`math_spans`: math is compared as the text it renders; `\\%` is a percent sign, as plain `%` is):
`$\\pm 0.2\\%$` is `±0.2%`, and `200 $\\mu$L` is `200 μL`."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "gold,page",
    [
        ("x ±0.2%", "x $\\pm 0.2\\%$"),
        ("x ±0.2%", "x $\\pm0.2\\%$"),
        ("x ±0.2%", "x \\(\\pm 0.2\\%\\)"),
        ("x ≤5%", "x $\\leq 5\\%$"),
        ("Regulation: ±0.2% no load", "Regulation: $\\pm 0.2\\%$ no load"),
    ],
)
@pytest.mark.parametrize("k", [0, 1])
def test_a_percent_after_a_math_symbol_is_read(gold, page, k):
    assert present(gold, page, k)


@pytest.mark.parametrize(
    "gold,page",
    [
        ("x ±0.3%", "x $\\pm 0.2\\%$"),  # a changed digit still fails
        ("x ±0.2", "x $\\pm 0.2\\%$"),  # a dropped percent is not free
    ],
)
def test_a_changed_percent_quantity_still_fails(gold, page):
    assert not present(gold, page, 0)


@pytest.mark.parametrize(
    "gold,page",
    [
        ("a 200 μL b", "a 200 $\\mu$L b"),
        ("a 200 μL b", "a 200 $\\mu L$ b"),
        ("a 70 μA b", "a 70 $\\mu$A b"),
        ("a 200 μL b", "a 200$\\mu$L b"),
        ("200 μL sample", "200 $\\mu$L sample"),
    ],
)
@pytest.mark.parametrize("k", [0, 1])
def test_a_math_symbol_glued_to_a_unit_letter_is_the_unit(gold, page, k):
    assert present(gold, page, k)


def test_a_changed_unit_letter_after_math_still_fails():
    assert not present("a 200 μL b", "a 200 $\\mu$A b", 0)
