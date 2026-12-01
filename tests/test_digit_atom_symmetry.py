"""Ruling 1117 (15:20; Q38, signed rows 02:55 (b), 03:10, v1.5h): in a glued word with a digit only the digit
run and the letter touching it are protected; a letter edit elsewhere in the word is an ordinary edit,
wherever the digit sits (leading, middle, trailing alike)."""
from __future__ import annotations

import pytest

from omni_parse_bench import chain, switches

POINTS = [chain.TEXT, chain.WORDS]  # a Cased claim keeps its budget at 0 (the chain refuses k > 0 there)


def found(gold: str, html: str, k: int, point: str, **off: bool) -> bool:
    with switches.set_all(True), switches.using(**off):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{html}</p>"), point, k)


# the edited letter does not touch the digit
FAR = [("7QQQQ", "7QQQx"), ("QQ7QQ", "QQ7Qx"), ("QQQQ7", "QxQQ7")]
TOUCH = [("7QQQQ", "7xQQQ"), ("QQ7QQ", "QQ7xQ"), ("QQ7QQ", "Qx7QQ"), ("QQQQ7", "QQQx7"), ("7QQQQ", "xQQQQ")]


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("k", [1, 2])
@pytest.mark.parametrize("gold,out", FAR)
def test_a_letter_edit_away_from_the_digit_passes(gold, out, k, point):
    assert found(gold, out, k, point)


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("k", [1, 2])
@pytest.mark.parametrize("gold,out", TOUCH)
def test_a_letter_edit_touching_the_digit_fails(gold, out, k, point):
    assert not found(gold, out, k, point)


@pytest.mark.parametrize("gold,out", FAR)
def test_the_far_edit_is_free_only_through_the_rule_not_without_digit_exact(gold, out):
    assert found(gold, out, 1, chain.TEXT, digit_exact=False)
    assert not found(gold, out, 0, chain.TEXT)


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("gold,out", FAR + TOUCH)
def test_self_match_passes(gold, out, point):
    for k in (0, 1):
        assert found(gold, gold, k, point)
    assert found(gold, gold, 0, chain.CASED)


def test_digit_free_word_edit_still_passes_at_k1():
    assert found("QQQQ", "QQQx", 1, chain.TEXT)


@pytest.mark.parametrize("k", [1, 2])
def test_a_digit_run_extension_still_fails(k):
    assert not found("40", "40a", k, chain.TEXT)
    assert not found("40", "a40", k, chain.TEXT)


def test_a_unit_letter_after_a_number_stays_exact():
    assert not found("7kg", "7kx", 1, chain.TEXT)


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("k", [1, 2, 3])
@pytest.mark.parametrize(
    "gold,out",
    [("1990kg", "1990kgx"), ("1990kg", "1990kgs"), ("12kg", "12kgx"), ("12kg", "12kgs"), ("7kg", "7kx")],
)
def test_a_letter_glued_after_a_quantity_unit_fails_at_every_budget(gold, out, k, point):  # F8
    assert not found(gold, out, k, point)


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("k", [1, 2, 3])
@pytest.mark.parametrize(
    "gold,out",
    [
        ("AB7CD", "AB7CE"),
        ("7CD", "7CE"),
        ("7KG", "7KH"),
        ("AB7KG", "AB7KH"),
        ("7QD", "7QE"),
        ("AB7QD", "AB7QE"),
    ],
)
# 1117 15:35: the unit lexicon is case-sensitive
def test_upper_case_letters_after_a_digit_are_code_letters(gold, out, k, point):
    assert found(gold, out, k, point)


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("k", [1, 2, 3])
@pytest.mark.parametrize("a,b", [("7m", "7mx"), ("12m", "12mx"), ("5K", "5Kx"), ("7C", "7Cx")])
@pytest.mark.parametrize("flip", [False, True])
def test_a_letter_glued_onto_a_one_letter_unit_quantity_fails_in_both_directions(a, b, flip, k, point):
    gold, out = (b, a) if flip else (a, b)
    assert not found(gold, out, k, point)


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("k", [1, 2, 3])
def test_letters_running_on_past_a_one_letter_unit_are_a_code_word(k, point):
    assert found("7mQQQ", "7mQQx", k, point)
