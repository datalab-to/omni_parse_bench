"""A sign or +- right after a Number (one blank allowed, digit glued) is a binary operator: it exposes the
next number ('5.88' in '98.06 +5.88 N'). After a non-number the sign stays the sign of one signed Number."""

import pytest

from omni_parse_bench import chain


def _hit(gold, page, point):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, 0)


POINTS = ["Text", "Cased", "Words"]


@pytest.mark.xfail(
    reason="known deviation (spec_decisions_v15.md:599-600, 15:30, Hunter's deferral to after 1.10.0): the "
           "14:30 binary-sign law stands as spec; the oracle exposes the bare number via a chain start edge, "
           "not implemented",
    strict=True,
)
@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("page", [
    "<p>98.06 +5.88 N</p>", "<p>98.06 -5.88 N</p>", "<p>98.06 −5.88</p>",
    "<table><tr><td>98.06 -5.88</td></tr></table>",
])
def test_sign_after_a_number_exposes_the_next(point, page):
    assert _hit("5.88", page, point)


@pytest.mark.parametrize("point", POINTS)
def test_sign_after_a_word_is_one_signed_number(point):
    assert not _hit("5.88", "<p>x -5.88 y</p>", point)
    assert _hit("-5.88", "<p>x -5.88 y</p>", point)


@pytest.mark.parametrize("point", POINTS)
def test_real_sign_without_left_operand_stays(point):
    assert _hit("-5 m", "<p>-5 m</p>", point)
    assert not _hit("5 m", "<p>a -5 m</p>", point)


@pytest.mark.parametrize("point", POINTS)
def test_arithmetic_and_range_stay(point):
    assert _hit("5 - 3", "<p>5 - 3</p>", point)
    assert _hit("3-5", "<p>3-5</p>", point)


@pytest.mark.parametrize("point", POINTS)
def test_currency_sign_form_keeps_its_verdict(point):
    assert not _hit("290", "<p>2024 -$ 290 tax</p>", point)


@pytest.mark.parametrize("point", POINTS)
def test_code_before_the_sign_is_no_number(point):
    assert not _hit("5", "<p>Q3 -5 y</p>", point)


@pytest.mark.xfail(
    reason="known deviation (spec_decisions_v15.md:599-600, 15:30, Hunter's deferral to after 1.10.0): the "
           "14:30 binary-sign law stands as spec; the oracle exposes the bare number via a chain start edge, "
           "not implemented",
    strict=True,
)
@pytest.mark.parametrize("point", POINTS)
def test_signed_left_number_is_still_a_number(point):
    assert _hit("5", "<p>-3 -5 y</p>", point)


@pytest.mark.parametrize("point", POINTS)
def test_plus_minus_glued_after_a_number_stays_a_sign(point):
    # Known deviation from the 13:45(1) ask: Gate 1 C10/SS2 and test_reader hold `0.2 \u00b10.1` as a Sign
    assert not _hit("0.1", "<p>a 0.2 \u00b10.1 b</p>", point)
