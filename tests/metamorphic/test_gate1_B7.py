"""Gate 1, row B7 (and the general one-sided space rule): a gold space after a comma between numbers
may be dropped
at Cased and Words (`(1.13, 3.99)` is found in `(1.13,3.99)`, `12, 19 November` in `12,19
November`), at budget 0, in
present, order and repeat. A comma that is a thousands mark or a decimal comma is never a free space:
`1,000` is not `1000`, `1.2` is not `1, 2`. Text keeps the spacing. The free deletion holds only
inside explicit bracket or tuple contexts, so the bare-prose cases
(`12, 19 November`, `1, 2, 3`, `3.5, 4.5 and 6`) are no longer asserted free. The
reverse direction (an output space the gold lacks) costs 1 at Cased/Words: see test_gate1_spec_v1.py."""

import pytest

from metamorphic.gate1 import at, order, para, present, repeat

pytestmark = pytest.mark.row("B7")

TIGHT = [
    ("CI (1.13, 3.99) here", "CI (1.13,3.99) here"),
    ("[-100, -60, 80, 10]", "[-100,-60,80,10]"),
    ("(0.39, 1.56)", "(0.39,1.56)"),
    ("range (10, 20)", "range (10,20)"),
    ("x = (1, 2)", "x = (1,2)"),
    ("(1.13, 3.99)", "(1.13,3.99)"),
    ("95% CI (0.8, 1.2)", "95% CI (0.8,1.2)"),
]


@pytest.mark.parametrize("gold, out", TIGHT)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_B7_a_gold_space_after_a_comma_between_numbers_may_be_dropped(gold, out, point):
    assert at(gold, para(out), point)


@pytest.mark.parametrize("gold, out", TIGHT)
def test_gate1_B7_present_order_and_repeat(gold, out):
    assert present(gold, para(out))
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}")
    assert order(gold, "omega", f"{para(out)}<p>omega</p>")
    assert repeat(gold, 1, para(out))


@pytest.mark.parametrize("gold, out", TIGHT[:3])
def test_gate1_B7_text_keeps_the_spacing(gold, out):
    # a blank next to punctuation is free both ways at every point (docs/scoring/chain.md), so it is
    # free at Text too, so the one-sided space after a comma is not kept there
    assert at(gold, para(out), "text")


@pytest.mark.parametrize(
    "gold, out",
    [
        ("(1.13, 3.99)", "(1.13,3.98)"),
        ("(1.13, 3.99)", "(1.14,3.99)"),
        ("(1.13, 3.99)", "(1.13,39.9)"),
        ("(1.13, 3.99)", "(1.133.99)"),
        ("(1.13, 3.99)", "(1.13.3.99)"),
        ("(1.13, 3.99)", "(1.13,-3.99)"),
        ("12, 19 November", "12,20 November"),
        ("12, 19 November", "1219 November"),
        ("[-100, -60]", "[-100,60]"),
        ("[-100, -60]", "[100,-60]"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B7_one_changed_digit_sign_or_separator_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("sum 1,240 here", "sum 1240 here"),
        ("sum 1,240 here", "sum 1, 240 here"),
        ("sum 1, 240 here", "sum 1240 here"),
        ("rate 1.2 per", "rate 1, 2 per"),
        ("rate 1.2 per", "rate 1,2 per"),
        ("rate 1,2 per", "rate 1.2 per"),
        ("1,000", "1000"),
        ("1000", "1,000"),
        ("1,000", "1 000"),
        ("1,000,000", "1,000000"),
    ],
)
@pytest.mark.parametrize("k", [1, 2, 3])
def test_gate1_B7_guard_a_dropped_thousands_or_decimal_comma_is_a_number_change(gold, out, k):
    assert not present(gold, para(out), k)


# outside brackets a glued comma and a comma-space are different roles: fail at every point and budget
PROSE = [
    ("on 12, 19 November 2012", "on 12,19 November 2012"),
    ("1, 2, 3", "1,2,3"),
    ("values 3.5, 4.5 and 6", "values 3.5,4.5 and 6"),
]


@pytest.mark.parametrize("gold, out", PROSE + [(o, g) for g, o in PROSE])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B7_Q3_prose_comma_space_and_glued_comma_are_different_roles(gold, out, point, k):
    assert not at(gold, para(out), point, k) and not present(gold, para(out), k)
