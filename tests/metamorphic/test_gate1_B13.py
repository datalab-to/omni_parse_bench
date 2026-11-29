# ruff: noqa: E501
"""Gate 1, row B13: full-width punctuation between numbers reads as its ASCII mark (`12。34` = `12.34`,
`1，234` = `1,234`), either direction, at Text, Cased and Words; the digits stay exact. Punctuation between words
already folds (`a，b` = `a, b`)."""
import pytest

from metamorphic.gate1 import at, order, para, present

pytestmark = pytest.mark.row("B13")

PAIRS = [("1,234", "1，234"), ("(1.13,3.99)", "(1.13，3.99)"), ("12:30", "12：30"), ("12.34", "12．34"), ("3.14 and 2.71", "3．14 and 2．71")]
IDEOGRAPHIC_STOP = [("12.34", "12。34"), ("3.14 and 2.71", "3。14 and 2。71"), ("p = 0.05", "p = 0。05"), ("(1.13,3.99)", "(1。13，3。99)")]
# spec v1.5 D9: U+FF0C folds to `,` at every point; D4: U+3002 is no decimal point (`1。13` is two Numbers), U+FF0E is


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


@pytest.mark.parametrize("gold, out", IDEOGRAPHIC_STOP + [(o, g) for g, o in IDEOGRAPHIC_STOP])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B13_D4_an_ideographic_full_stop_is_no_decimal_point(gold, out, point, k):
    assert not at(gold, para(out), point, k)
