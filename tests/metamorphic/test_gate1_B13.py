"""Gate 1, row B13: full-width punctuation between numbers reads as its ASCII mark (`12。34` = `12.34`,
`1，234` = `1,234`, `1、234` = `1,234`), either direction, at Text, Cased and Words; the digits stay
exact. The
ideographic full stop and comma fold only between two digits (R3): `a、b` is not `a,b`. The
full-width comma between
words already folds (`a，b` = `a, b`)."""

import pytest

from metamorphic.gate1 import at, cell, number, order, para, present

pytestmark = pytest.mark.row("B13")

PAIRS = [
    ("1,234", "1，234"),
    ("(1.13,3.99)", "(1.13，3.99)"),
    ("12:30", "12：30"),
    ("12.34", "12．34"),
    ("3.14 and 2.71", "3．14 and 2．71"),
]
IDEOGRAPHIC_STOP = [
    ("12.34", "12。34"),
    ("3.14 and 2.71", "3。14 and 2。71"),
    ("p = 0.05", "p = 0。05"),
    ("(1.13,3.99)", "(1。13，3。99)"),
]
NOT_BETWEEN_DIGITS = [
    ("a,b", "a、b"),
    ("a.b", "a。b"),
    ("a, b", "a、 b"),
    ("1, a", "1、a"),
    ("a 1.5", "a。1.5"),
]


@pytest.mark.parametrize("gold, out", PAIRS + [(o, g) for g, o in PAIRS])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B13_full_width_punctuation_between_numbers_is_the_ascii_mark(gold, out, point):
    assert at(gold, para(out), point)


@pytest.mark.parametrize("gold, out", PAIRS + [(o, g) for g, o in PAIRS])
def test_gate1_B13_present_and_order(gold, out):
    assert present(gold, para(out))
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}")


@pytest.mark.parametrize(
    "gold, out",
    [
        ("12.34", "12。35"),
        ("12.34", "13。34"),
        ("1,234", "1，235"),
        ("12.34", "1234"),
        ("12.34", "12。 34"),
        ("1,234", "1234"),
        ("12.34", "12，34"),
        ("1,234", "1。234"),
        ("12.34", "12。345"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B13_one_changed_digit_or_mark_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)


@pytest.mark.parametrize(
    "gold, out",
    IDEOGRAPHIC_STOP + [(o, g) for g, o in IDEOGRAPHIC_STOP] + [("1,000", "1、000"), ("1、000", "1,000")],
)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B13_R3_an_ideographic_mark_between_two_digits_is_the_ascii_mark(gold, out, point):
    assert at(gold, para(out), point)


@pytest.mark.parametrize("gold, out", NOT_BETWEEN_DIGITS + [(o, g) for g, o in NOT_BETWEEN_DIGITS])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B13_R3_an_ideographic_mark_outside_two_digits_is_its_own_mark(gold, out, point):
    assert not at(gold, para(out), point)


R3_ROWS = [("12.34", "12。34"), ("12。34", "12.34"), ("1,000", "1、000"), ("1、000", "1,000")]


@pytest.mark.parametrize("gold, out", R3_ROWS)
def test_gate1_B13_R3_present_number_order_and_table_cell_agree_between_digits(gold, out):
    assert present(gold, para(out)) and number(gold, para(out)) and cell(gold, out)
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}")


@pytest.mark.parametrize("gold, out", [("a.b", "a。b"), ("a。b", "a.b"), ("a,b", "a、b"), ("a、b", "a,b")])
def test_gate1_B13_R3_present_number_order_and_table_cell_agree_outside_digits(gold, out):
    assert not present(gold, para(out)) and not number(gold, para(out)) and not cell(gold, out)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}")
