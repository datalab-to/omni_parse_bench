# ruff: noqa: E501
"""Gate 1, row B13: full-width punctuation between numbers reads as its ASCII mark (`12。34` = `12.34`,
`1，234` = `1,234`), either direction, at Text, Cased and Words; the digits stay exact. Punctuation between words
already folds (`a，b` = `a, b`)."""
import pytest

from metamorphic.gate1 import at, order, para, present

pytestmark = pytest.mark.row("B13")

PAIRS = [("12.34", "12。34"), ("1,234", "1，234"), ("3.14 and 2.71", "3。14 and 2。71"), ("(1.13, 3.99)", "(1。13，3。99)"),
         ("p = 0.05", "p = 0。05"), ("12:30", "12：30"), ("12.34", "12．34"), ("1,234", "1､234")]


@pytest.mark.parametrize("gold, out", PAIRS + [(o, g) for g, o in PAIRS])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B13_full_width_punctuation_between_numbers_is_the_ascii_mark(gold, out, point):
    assert at(gold, para(out), point)


@pytest.mark.parametrize("gold, out", PAIRS + [(o, g) for g, o in PAIRS])
def test_gate1_B13_present_and_order(gold, out):
    assert present(gold, para(out))
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}")


@pytest.mark.parametrize("gold, out", [("12.34", "12。35"), ("12.34", "13。34"), ("1,234", "1，235"), ("12.34", "1234"), ("12.34", "12。 34"),
                                       ("1,234", "1234"), ("12.34", "12，34"), ("1,234", "1。234"), ("12.34", "12。345")])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B13_one_changed_digit_or_mark_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)
