"""R12 (signed spec 2.5/2.6, Fraction): only a glued `a/b` is a Fraction; the reader gives `6351 / 409` as
Number, Sym, Number. A repeat Number is therefore a copy in `6351 / 409 - 0` (a phone number written with
spaced slashes), while the numerator of a glued fraction still is none (390008b)."""

import pytest

from omni_parse_bench import switches, views
from omni_parse_bench.scorers.unit_tests import runners as R


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def repeats(number: str, page: str, expected: int) -> bool:
    return R.repeat(R.Repeat(R.Number(number), expected), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("page, expected, ok", [
    ("+49 6351 / 409 - 0 and +49 6351 / 409 - 170 and Fax 6351 409-171", 3, True),
    ("6351 / 409", 1, True),
    ("6351 /409 and 6351/ 409", 2, True),
    ("6351 ⁄ 409", 1, True),
    ("6351/409 and 6351", 1, True),     # the glued fraction stays no copy
    ("6351⁄409 and 6351", 1, True),
])
def test_a_spaced_slash_is_no_fraction(page, expected, ok):
    assert repeats("6351", page, expected) is ok
