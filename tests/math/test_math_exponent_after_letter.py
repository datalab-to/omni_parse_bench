"""A plain digit glued after letters in the gold (`x2`, `χ2`) is found in the output's math exponent
(`$x^2$`, `$x^{2}$`) as it is in `x<sup>2</sup>`, `x²` and `x$^2$` (docs/scoring/reader.md, `math_spans`;
present-text.md "Footnote markers": a raised digit after a letter is read as a mark or the digit of the word).
An operand of an operator keeps its exponent (`x2 + y` is not `$x^2$ + y`), and the reverse direction (a gold
`x²` against an output `x2`) still fails."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "gold,page",
    [
        ("a x2 b", "a $x^2$ b"),
        ("a x2 b", "a $x^{2}$ b"),
        ("a x2 b", "a \\(x^2\\) b"),
        ("a χ2 b", "a $\\chi^2$ b"),
        ("a χ2 b", "a $\\chi^{2}$ b"),
        ("a x2 b", "a x<sup>2</sup> b"),
        ("a x2 b", "a x² b"),
        ("a x2 b", "a x$^2$ b"),
    ],
)
@pytest.mark.parametrize("k", [0, 1])
def test_a_glued_digit_in_the_gold_is_found_in_the_math_exponent(gold, page, k):
    assert present(gold, page, k)


@pytest.mark.parametrize(
    "gold,page",
    [
        ("a x3 b", "a $x^2$ b"),  # a changed digit still fails
        ("a x 2 b", "a $x^2$ b"),  # a spaced digit is not a glued one
    ],
)
def test_the_math_exponent_does_not_widen(gold, page):
    assert not present(gold, page, 0)


# superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): the reverse
# direction (a gold `x²` against an output `x2`) still failed -> it passes at budget 0 (moved out of
# the list above)
def test_the_math_exponent_does_not_widen_superseded_the_plain_digit_meets_the_raised_gold():
    assert present("a x² b", "a x2 b", 0)


# superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): an operand keeps its
# exponent (`x2 + y` is not `$x^2$ + y` / `x² + y`) -> a raised digit is the plain digit even on an operand
@pytest.mark.parametrize("page", ["$x^2$ + y", "x$^2$ + y", "x² + y"])
def test_an_operand_keeps_its_exponent(page):
    assert present("x2 + y", page, 0)
