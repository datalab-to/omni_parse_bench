"""Gate 1, row B6: a raised decimal point equals a full stop (`·79` = `.79`, `p < ·05` = `p < .05`), in either
direction, at Text, Cased and Words with no budget, in present, order and repeat. A raised dot that is no
decimal point (a middle dot between words or units, `a·b`, `mol·kg-1`) stays a different character. The digits
after the point stay exact. Probe `text-leading-middot`; normalize Note 97."""

import pytest

from metamorphic.gate1 import at, order, para, present, repeat

pytestmark = pytest.mark.row("B6")

DOTS = ["·", "∙", "・", "･", "．"]  # DOT of spec v1 §1: `.`, `．`, `·`, `∙`, `・`, `･` in decimal position
PAIRS = [
    ("p < .05", "p < {d}05"),
    ("p<.05", "p<{d}05"),
    ("r = .79", "r = {d}79"),
    ("area .5 ha", "area {d}5 ha"),
    ("(.25, .75)", "({d}25, {d}75)"),
    ("-.5 mg", "-{d}5 mg"),
    ("p = .2480550383", "p = {d}2480550383"),
]
MID = ["·"]


@pytest.mark.parametrize("gold, out", [(g, o.format(d="·")) for g, o in PAIRS])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B6_a_raised_point_is_read_as_a_full_stop_gold_to_output(gold, out, point):
    assert at(gold, para(out), point)


@pytest.mark.parametrize("gold, out", [(o.format(d="·"), g) for g, o in PAIRS])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B6_and_a_full_stop_is_read_as_a_raised_point_output_to_gold(gold, out, point):
    assert at(gold, para(out), point)


@pytest.mark.parametrize(
    "gold, out", [(g, o.format(d="·")) for g, o in PAIRS] + [(o.format(d="·"), g) for g, o in PAIRS]
)
def test_gate1_B6_present_order_and_repeat(gold, out):
    assert present(gold, para(out))
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}")
    assert order(gold, "omega", f"{para(out)}<p>omega</p>")
    assert repeat(gold, 1, para(out))


@pytest.mark.parametrize("d", DOTS)
def test_gate1_B6_every_raised_point_form_reads_as_the_point(d):
    assert present("p < .05", para(f"p < {d}05"))
    assert present("r = .79", para(f"r = {d}79"))


@pytest.mark.parametrize("d", ["•", "⋅"])
@pytest.mark.parametrize("k", [0])
def test_gate1_B6_R8_a_bullet_or_dot_operator_is_no_decimal_point(d, k):
    # R8 / spec v1 §1: `⋅` and `•` are not decimal points
    assert not present("r = .79", para(f"r = {d}79"), k)
    assert not present(f"r = {d}79", para("r = .79"), k)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("r = .79", "r = ·78"),
        ("r = .79", "r = ·7"),
        ("r = .79", "r = ·790"),
        ("r = .79", "r = 0·79"),
        ("p < .05", "p < ·06"),
        ("r = .79", "r = 79"),
        ("r = .79", "r = -·79"),
        ("r = -.79", "r = ·79"),
        ("r = .79", "r = · 79"),
        ("r = .79", "r = 7·9"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B6_one_changed_digit_or_sign_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)


@pytest.mark.parametrize("gold, out", [("a b", "a·b"), ("mol kg", "mol·kg"), ("a·b", "a b"), ("a·b", "a.b")])
def test_gate1_B6_guard_a_middle_dot_between_words_is_not_a_full_stop(gold, out):
    assert not at(gold, para(out), "words")


def test_gate1_B6_guard_a_dot_after_a_digit_stays_a_decimal_point():
    # `2·3` is a decimal point between digits (old probe text-middot): it already holds, and must keep holding
    assert present("2.3", para("2·3")) and present("2·3", para("2.3"))
    assert not present("2.3", para("2·4"))
