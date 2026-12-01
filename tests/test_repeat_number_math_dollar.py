"""1117 (2) realDI '0.03' x3: the number inside a math span `\\( (p = 0.03) \\)` is a bare Number: the closing
'$' of the span is no currency sign. space_charged."""

import pytest

from omni_parse_bench import switches, views
from omni_parse_bench.scorers.unit_tests import runners as R


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def copies(page):
    return R._number_copies("0.03", views.html(page))


def test_a_number_inside_a_math_span_counts():
    assert copies("<p>lower score \\( (p = 0.03) \\) (S1A Fig).</p>") == 1


def test_a_real_currency_after_the_number_still_qualifies():
    assert copies("<p>fee 0.03 $ per unit</p>") == 0
