"""A repeat NUMBER counts the same windows
`present` finds for that Number (the chain's, non-overlapping), so a bare-number claim counts the number part
of a qualified quantity ('$1,500', '100%', '100 kg'; rule number_in_qty)."""

import pytest

from omni_parse_bench.reading import views


from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import text_claims
def repeats(number: str, page: str, expected: int) -> bool:
    return repeat.repeat(repeat.Repeat(text_claims.Number(number), expected), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("fraction", ["7/1,240", "1,240/1,240", "1,240/7"])
def test_fraction_parts_are_number_copies(fraction):
    """A slash between two numbers bounds both, as a space does: each part is a copy."""
    copies = 1 + fraction.count("1,240")
    assert repeats("1,240", f"{fraction} and 1,240", copies)
    assert not repeats("1,240", f"{fraction} and 1,240", copies - 1)


@pytest.mark.parametrize(
    "number, page, expected, ok",
    [
        ("1,500", "$1,500 and later $1,500", 2, True),
        ("1,500", "1,500 and later 1,500", 2, True),
        ("100", "100% and 100%", 2, True),
        ("100", "100 kg and 100 m", 2, True),
        ("100%", "100% and 100%", 2, True),
        ("100%", "100 and 100", 2, False),
        ("1,500", "$1,500 and later 1,500", 2, True),
        ("1,500", "$1,500 and later 1,500", 1, False),
        ("100", "USD100 and USD100", 2, True),
        ("100", "100 USD and 100 USD", 2, True),
        ("100", "100USD and 100 EUR", 2, True),
        ("100", "₹100 and ₹100", 2, True),
        ("100", "100€ and 100 €", 2, True),
        ("100", "100 and later 100", 2, True),
    ],
)
def test_a_repeat_number_counts_what_present_finds(number, page, expected, ok):
    assert repeats(number, page, expected) is ok


@pytest.mark.parametrize(
    "number, page, expected, ok",
    [
        ("$1", "$1 and $1", 2, True),
        ("$1", "$1 and $1", 3, False),
        ("$1.5", "$1.5 and $1.5", 2, True),
        ("$1", "$01 and $1", 2, False),
        ("$1.5", "$15 and $1.5", 2, False),
        ("$1", "1 and $1", 1, True),
        ("$100", "100 and 100", 1, False),
        ("€5", "€5 and €5", 2, True),
        ("100", "$100 and 100", 2, True),
        ("100", "$100 and 100", 1, False),
    ],
)
def test_a_gold_number_that_carries_its_currency_counts_its_own_copies(number, page, expected, ok):
    """A gold `$1` counts the qualified copies of itself; a bare `100` counts `$100` too (number_in_qty)."""
    assert repeats(number, page, expected) is ok


@pytest.mark.parametrize(
    "number, page, expected, ok",
    [
        ("123", "fig. 123 et suiv.", 1, True),
        ("123", "fig. 123 et suiv.", 2, False),
        ("123", "fig. 123 ET suiv.", 1, True),  # ET is not a unit; repeat follows present
        ("123", "fig. 123 mm", 1, True),
        ("123", "fig. 123 ft", 1, True),
    ],
)
def test_the_case_of_a_word_after_a_number_decides_whether_it_binds(number, page, expected, ok):
    """'et' is no unit ET; case folding is add-only (rule A1)."""
    assert repeats(number, page, expected) is ok


@pytest.mark.parametrize(
    "number, page, expected, ok",
    [
        ("220803", "SNUVR220803 and 220803", 1, True),
        ("220803", "SNUVR220803 and 220803", 2, False),
        ("220803", "SNUVR220803", 1, False),
        ("75", "75亿", 1, True),     # a Han character bounds the number as a space does
        ("75", "75亿 and 75 亿", 2, True),
        ("75", "No. 75 and 75", 2, True),
        ("12345", "No.12345", 1, True),
    ],
)
def test_digits_glued_to_letters_are_no_copy(number, page, expected, ok):
    """A code (`SNUVR220803`) holds no copy of its digits; `75亿` (a Han character bounds a number as a
    space does), `75 亿` and `No.12345` do."""
    assert repeats(number, page, expected) is ok


@pytest.mark.parametrize(
    "page, expected, ok",
    [
        ("102 and (102/635) and 102", 3, True),
        ("102 and (102/635) and 102", 2, False),
        ("(1/102) and 102", 2, True),  # a fraction's denominator is a copy as its numerator is
    ],
)
def test_both_parts_of_a_fraction_are_copies_of_a_repeat_number(page, expected, ok):
    """A slash between two numbers bounds both, as a space does."""
    number = "102" if "102" in page else "2"
    assert repeats(number, page, expected) is ok
