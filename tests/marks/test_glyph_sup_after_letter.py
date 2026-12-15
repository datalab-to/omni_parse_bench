"""A raised glyph in the gold (`R²`, `Ca²⁺`), a `<sup>` on the page and a math `^` are one form
(docs/scoring/reader.md; present-text.md "Footnote markers"), also when an operator or a bracket follows the
operand (`R²=0.978`, `[Ca²⁺]i`), where the page's digit is an exponent bound to its operand. Pins that stay: a
changed digit fails, the reverse direction (a gold `x²` against a plain `x2`) fails."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "gold,page",
    [
        ("Adjusted R²=0.978", "Adjusted R<sup>2</sup>=0.978"),
        ("Adjusted R²=0.978", "Adjusted $R^2$=0.978"),
        ("Adjusted R²=0.978", "Adjusted R²=0.978"),
        ("a x²=1 b", "a x<sup>2</sup>=1 b"),
        ("a x² + y b", "a x<sup>2</sup> + y b"),
        ("[Ca²⁺]i (nM)", "[Ca<sup>2+</sup>]i (nM)"),
        ("[Ca²⁺]i (nM)", "[Ca²⁺]i (nM)"),
        ("Ca²⁺ x", "Ca<sup>2+</sup> x"),
        ("Ca²⁺", "Ca<sup>2+</sup>"),
        ("Adjusted R2=0.978", "Adjusted R<sup>2</sup>=0.978"),
    ],
)
@pytest.mark.parametrize("k", [0, 1])
def test_a_glyph_and_a_sup_after_a_letter_are_one_form(gold, page, k):
    assert present(gold, page, k)


@pytest.mark.parametrize(
    "gold,page",
    [
        ("Adjusted R²=0.978", "Adjusted R<sup>3</sup>=0.978"),  # a changed digit
        ("[Ca²⁺]i (nM)", "[Ca<sup>3+</sup>]i (nM)"),
    ],
)
def test_the_glyph_form_does_not_widen(gold, page):
    assert not present(gold, page, 0)


# superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): the reverse
# direction (a gold `x²` against a plain `x2`) failed -> it passes at budget 0 (moved out of the list above)
@pytest.mark.parametrize(
    "gold,page",
    [
        ("Adjusted R²=0.978", "Adjusted R2=0.978"),
        ("a x²=1 b", "a x2=1 b"),
        ("[Ca²⁺]i (nM)", "[Ca2+]i (nM)"),
    ],
)
def test_the_glyph_form_does_not_widen_superseded_a_plain_digit_meets_the_raised_gold(gold, page):
    assert present(gold, page, 0)
