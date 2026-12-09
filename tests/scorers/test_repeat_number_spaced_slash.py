"""Only a glued `a/b` is a Fraction; the reader gives `6351 / 409` as
Number, Sym, Number. A repeat Number is therefore a copy in `6351 / 409 - 0` (a phone number written with
spaced slashes), and so is the numerator of a glued fraction: a slash bounds both numbers."""

import pytest

from omni_parse_bench.reading import views


from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import text_claims
def repeats(number: str, page: str, expected: int) -> bool:
    return repeat.repeat(repeat.Repeat(text_claims.Number(number), expected), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("page, expected, ok", [
    ("+49 6351 / 409 - 0 and +49 6351 / 409 - 170 and Fax 6351 409-171", 3, True),
    ("6351 / 409", 1, True),
    ("6351 /409 and 6351/ 409", 2, True),
    ("6351 ⁄ 409", 1, True),
    ("6351/409 and 6351", 2, True),     # a slash bounds both numbers, glued or spaced
    ("6351⁄409 and 6351", 2, True),
])
def test_a_slash_glued_or_spaced_bounds_both_numbers(page, expected, ok):
    assert repeats("6351", page, expected) is ok
