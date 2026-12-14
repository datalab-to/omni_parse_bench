"""The forms a `number` argument may take in a gold (docs/scoring/reader.md, "A `number` argument"):
the loader's
validator (`runners.VALID_PRESENT`) accepts one canonical written number and refuses the rest,
which are `text` claims."""

import pytest

from omni_parse_bench.scorers.unit_tests import runners, text_claims

ACCEPTED = [
    "5",
    "-5",
    "−5",
    "5%",
    "$5",
    "$50.00",
    "€5",
    "(5)",
    "5.",
    "5,",
    "0.5",
    "1,000",
    "1 000",
    "1.000",
    "1,000.50",
    "1.000,50",
    "-4.8%",
    "1,240.00",
    "1\u00a0234",
    "1\u202f234",
    "٣",
    "١٢٣",
    "۱۲۳",
    "१०.५",
    "២០១៤",
    "১.৪",
    "１２",
]
REJECTED = [
    ".5",
    "-.5",
    "$.50",
    "+5",
    "1,5",
    "1,2",
    "16,17",
    "12,34,56",
    "1 234,56",
    "5 %",
    "5kg",
    "1.2E-5",
    "1e5",
    "10²",
    "1/2",
    "12。34",
    "",
    "1٣",
    "٣1",
    "1,٠٠٠.5٥",
    "٣२",
]


def valid(text: str) -> bool:
    check, _ = runners.VALID_PRESENT
    return check(text_claims.Present(text_claims.Number(text)))


@pytest.mark.parametrize("form", ACCEPTED)
def test_a_canonical_written_number_is_a_valid_number_argument(form):
    assert valid(form), form


@pytest.mark.parametrize("form", REJECTED)
def test_any_other_form_is_refused_as_a_number_argument(form):
    assert not valid(form), form


def test_a_number_argument_uses_one_digit_script_and_is_read_as_spelled():
    """P11 (M438, M439): a number is matched by its spelling, never by value (`int("٣")` is 3): the
    loader takes one
    digit script, and the digits are kept as written."""
    from omni_parse_bench.scorers.unit_tests import numbers

    assert numbers.number("١٢٣").core == "١٢٣" and numbers.number("१०.५").core == "१०.५"
    assert numbers.number("1٣") is None and numbers.number("٣2") is None
    assert numbers.number("1\u00a0234") == numbers.number("1 234") == numbers.number("1\u202f234")


@pytest.mark.parametrize(
    "gold, page, expected",
    [
        ("١٢٣", "١٢٣", True),
        ("١٢٣", "123", False),
        ("123", "١٢٣", False),
        ("١٢٣", "۱۲۳", False),
        ("१०.५", "१०.५", True),
        ("१०.५", "10.5", False),
        ("២០១៤", "២០១៤", True),
        ("២០១៤", "2014", False),
        ("১.৪", "১.৪", True),
        ("১.৪", "1.4", False),
        ("1,234", "1\u00a0234", False),
    ],
)
def test_a_native_digit_number_matches_its_own_spelling_and_fails_on_ASCII_and_on_another_script(
    gold, page, expected
):
    from metamorphic.gate1 import number, para

    assert number(gold, para(page)) is expected
