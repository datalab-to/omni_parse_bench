"""Gate 1, row B14 / the F-16 and Room B-7 regression from 38154be: a hyphen after a letter is no
sign, even when
the letter is a unit symbol (`F-16`, `B-7`, `A-12`, `H-2`, `T-5`, `m-3` as a code). Gold `-16 jet` must fail
on `the F-16 jet`, gold `7` must pass on `Room B-7`, and a real unit exponent keeps its sign
(`kg-1`, `mol·dm-3`,
`m s-1` written after a number and a unit). C10 records the ambiguous dashes."""

import pytest

from metamorphic.gate1 import at, number, order, para, present

pytestmark = pytest.mark.row("B14")

CODES = [
    ("F-16", "16", "the F-16 jet"),
    ("B-7", "7", "Room B-7"),
    ("A-12", "12", "Type A-12"),
    ("H-2", "2", "the H-2 gas"),
    ("T-5", "5", "model T-5 here"),
    ("C-3", "3", "the C-3 route"),
    ("N-1", "1", "the N-1 test"),
    ("V-2", "2", "the V-2 rocket"),
    ("m-3", "3", "model m-3 here"),
]


@pytest.mark.parametrize("code, digits, page", CODES)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B14_the_digits_of_a_code_are_found_unsigned(code, digits, page, point):
    assert at(code, para(page), point)
    assert at(digits, para(page), point), (digits, page)


@pytest.mark.parametrize("code, digits, page", CODES)
def test_gate1_B14_present_and_order_find_the_digits_unsigned(code, digits, page):
    assert present(digits, para(page))
    assert order("alpha", digits, f"<p>alpha</p>{para(page)}")
    assert order(digits, "omega", f"{para(page)}<p>omega</p>")


@pytest.mark.parametrize("code, digits, page", CODES)
@pytest.mark.parametrize(
    "point, k", [("text", 0), ("text", 1), ("cased", 0), ("words", 0), ("words", 1), ("words", 3)]
)
def test_gate1_B14_a_sign_is_not_invented_from_a_hyphen_after_a_letter(code, digits, page, point, k):
    assert not at("-" + digits, para(page), point, k)


@pytest.mark.parametrize("code, digits, page", CODES)
def test_gate1_B14_guard_a_changed_digit_or_a_signed_gold_fails(code, digits, page):
    wrong = str(int(digits) + 1)
    for k in (0, 1, 2, 3):
        assert not present(wrong, para(page), k)
        assert not present("-" + wrong, para(page), k)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("-5 m", "Depth -5 m"),
        ("5 m", "Depth 5 m"),
        ("-12", "Type -12"),
        ("x-5", "x-5"),
        ("5", "x-5"),
        ("F-16", "the F-16 jet"),
        ("−5 m", "Depth -5 m"),
        ("-5 m", "Depth −5 m"),
    ],
)
def test_gate1_B14_guard_a_real_sign_and_a_hyphen_keep_their_verdicts(gold, out):
    assert present(gold, para(out))


@pytest.mark.parametrize(
    "gold, out", [("-5 m", "Depth 5 m"), ("5 m", "Depth -5 m"), ("-5 m", "Depth -6 m"), ("5 m", "Depth -5 m")]
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B14_guard_a_real_sign_lost_or_added_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)


def test_gate1_B14_the_number_arg_agrees_on_a_code():
    assert number("16", "<p>the F-16 jet</p>") and not number("-16", "<p>the F-16 jet</p>")
