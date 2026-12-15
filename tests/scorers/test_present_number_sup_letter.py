"""A raised `e` after a decimal number is a footnote letter, not a French ordinal (docs/scoring/reader.md)."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners, text_claims


def found(number: str, html: str) -> bool:
    return runners.TYPES["present"][1](text_claims.Present(text_claims.Number(number)), views.html(html))[0]


@pytest.mark.parametrize(
    "html",
    [
        "<p>0.003<sup>e</sup></p>",
        "<p><b>0.003</b><sup>e</sup></p>",
        "<td>0,003<sup>e</sup></td>",
        "<p>12.5<sup>e</sup> and more</p>",
        "<p>0.003<sup>a</sup></p>",
    ],
)
def test_a_raised_letter_after_a_decimal_number_leaves_the_number_found(html):
    number = "0,003" if "0,003" in html else "12.5" if "12.5" in html else "0.003"
    assert found(number, html)


@pytest.mark.parametrize(
    "number, html",
    [
        ("0.003", "<p>0.004<sup>e</sup></p>"),
        ("0.003", "<p>0.0003<sup>e</sup></p>"),
        ("3", "<p>3<sup>e</sup></p>"),
    ],
)
def test_a_wrong_number_or_a_french_ordinal_is_still_not_found(number, html):
    assert not found(number, html)
