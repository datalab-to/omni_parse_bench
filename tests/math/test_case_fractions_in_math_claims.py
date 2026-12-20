"""Case fractions keep their `1/4` baseline form at Cased for LaTeX math claims."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import ops


@pytest.mark.parametrize(
    "latex, page, expected",
    [
        (r"\frac{1}{4}", "<p>\u00b9/\u2084</p>", True),
        (r"\frac{1}{4}", "<p><sup>1</sup>/<sub>4</sub></p>", True),
        (r"\frac{1}{4}", "<p>\u00b9/\u2082\u2084</p>", False),
    ],
)
def test_case_fraction_keeps_baseline_form_at_cased_for_math_claims(latex, page, expected):
    """Case fractions (`¹/₄`, `<sup>1</sup>/<sub>4</sub>`) keep their `1/4` form at Cased so LaTeX
    fraction claims match them, while `1.⁷7` keeps its raised digit form."""
    assert ops.match_math(latex, views.html(page))[0] is expected
