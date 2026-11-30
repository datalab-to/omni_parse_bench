"""1117 real1 ruling (spec v1.5i R12/R19(a), R17; no new law): a repeat NUMBER counts the same windows `present` finds for that Number (the chain's, non-overlapping),
so a bare-number claim never counts a qualified quantity ('$1,500', '100%', '100 kg')."""

import pytest

from omni_parse_bench import switches, views
from omni_parse_bench.scorers.unit_tests import runners as R


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def repeats(number: str, page: str, expected: int) -> bool:
    return R.repeat(R.Repeat(R.Number(number), expected), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "number, page, expected, ok",
    [
        ("1,500", "$1,500 and later $1,500", 2, False),
        ("1,500", "1,500 and later 1,500", 2, True),
        ("100", "100% and 100%", 2, False),
        ("100", "100 kg and 100 m", 2, False),
        ("100%", "100% and 100%", 2, True),
        ("100%", "100 and 100", 2, False),
        ("1,500", "$1,500 and later 1,500", 1, True),
        ("100", "USD100 and USD100", 2, False),
        ("100", "100 USD and 100 USD", 2, False),
        ("100", "100USD and 100 EUR", 2, False),
        ("100", "₹100 and ₹100", 2, False),
        ("100", "100€ and 100 €", 2, False),
        ("100", "100 and later 100", 2, True),
    ],
)
def test_a_repeat_number_counts_what_present_finds(number, page, expected, ok):
    assert repeats(number, page, expected) is ok
