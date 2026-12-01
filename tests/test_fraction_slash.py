# ruff: noqa: E501
"""A fraction written with U+2044 FRACTION SLASH (the slash NFKC writes a vulgar fraction with) is the same Fraction
as the ASCII one (quantity_spec_v1.5m.md:79: a vulgar fraction is NFKC-equivalent to its ASCII fraction even at Text,
exact numerator and denominator), so its parts are no copy of a bare number (QS:75, Date > Fraction > Number)."""
import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R

from omni_parse_bench.scorers.unit_tests import text_claims
SLASH = "⁄"


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(text_claims.Present(text_claims.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("a, b", [("1/2", f"1{SLASH}2"), ("½", f"1{SLASH}2"), ("6351/409", f"6351{SLASH}409"),
                                  ("7/1,240", f"7{SLASH}1,240")])
@pytest.mark.parametrize("swap", [False, True])
def test_a_fraction_slash_reads_as_the_ascii_fraction(a, b, swap):
    gold, page = (b, a) if swap else (a, b)
    assert present(gold, page)


@pytest.mark.parametrize("gold, page", [("6351", f"6351{SLASH}409"), ("409", f"6351{SLASH}409"), ("1", f"1{SLASH}2"),
                                        ("2", f"1{SLASH}2"), ("6351", "6351/409")])
@pytest.mark.parametrize("k", [0, 1])
def test_the_parts_of_a_fraction_are_no_copy_of_a_number(gold, page, k):
    assert not present(gold, page, k)
