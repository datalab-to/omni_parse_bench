"""Spec 2.5 item 5: an exact U spelling outside P binds to the number across one blank (`428 ml`). A chain
that would run into a glued digit (`428 ml min1`) is cut back to the unit before it; the number stays bound,
so a bare Number counts as its number part (rule number_in_qty). Oracle e93d00a agrees on every row.
Real case: olmo_multi_column page_6 / pdftext, repeat-number-0 (428, expected 2) on `a gassing rate (428 ml
min1 )` ... `at a constant gassing rate of 428 ml min1 with`."""

import pytest

from omni_parse_bench.reading import views


from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import text_claims
def repeats(number: str, page: str, expected: int) -> bool:
    return repeat.repeat(repeat.Repeat(text_claims.Number(number), expected), views.html(f"<p>{page}</p>"))[0]


REAL = ("To test this, the organism was grown at a higher gassing rate (428 ml min1\n).\n\n"
        "The organism was cultured in 2.5 liters of mineral medium at a constant gassing rate of 428 ml min1 "
        "with 80% H2")


def test_the_real_page_holds_two_428():
    assert repeats("428", REAL, 2) is True
    assert repeats("428", REAL, 0) is False


@pytest.mark.parametrize("page, expected, ok", [
    ("428 ml min1 and 428 ml min1", 2, True),
    ("428 ml min1 and 428 ml min1", 0, False),
    ("428 ml and 428 ml", 2, True),
    ("428 ml with and 428 ml with", 2, True),
    ("0.05 ml min-1 and 0.05 ml min-1", 2, True),
    ("0.05 as compared and 0.05 as compared", 2, True),     # P word: stays bare
    ("0.05 am and 0.05 pm", 2, True),
])
def test_a_unit_outside_p_binds_even_before_a_glued_digit(page, expected, ok):
    n = "428" if "428" in page else "0.05"
    assert repeats(n, page, expected) is ok
