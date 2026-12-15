"""The currency join (`currency_break_number`) is an add-only reading: a sign split from its number never
steals the number from a following block, and the `$$` that closes a display span is no currency sign."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str) -> bool:
    return R.present(TC.Present(TC.Text(gold, 0)), views.html(page))[0]


@pytest.mark.parametrize(
    "gold, page, expected",
    [
        ("46. Closing balance", "<p>45D $</p><p>46. Closing balance</p>", True),
        ("1. Type Code: KL", "<p>$$\nx\n$$</p>\n<p>1. Type Code: KL</p>", True),
        ("$ 422,091", "<table><tr><td>$</td><td>422,091</td></tr></table>", True),
        ("$ 422,091", "<p>$</p><p>422,091</p>", True),
        ("$422,091", "<p>$</p><p>422,091</p>", False),
        ("$ 422,091", "<p>$</p><p>422,092</p>", False),
        ("$ 422,091", "<p>€</p><p>422,091</p>", False),
        ("$ 12", "<p>$$\nx\n$$</p><p>12</p>", False),
    ],
)
def test_currency_join_is_add_only(gold, page, expected):
    assert present(gold, page) is expected
