"""Ruling 1117 (c3.4-V; spec R8, D4, R2 #3): a raised dot (U+00B7, U+2219) folds to `.` only between two
digits (`2·5` is `2.5`) or as a leading decimal point (`·5` alone, after a space or a sign: the
leading_dot rule). After a letter, of any script, it stays a separator: `太原·2020` is not `太原.2020`."""
from __future__ import annotations

import pytest

from omni_parse_bench import switches, views
from omni_parse_bench.scorers.unit_tests import runners as R

DOTS = ["·", "∙"]


def found(gold: str, page: str, **off: bool) -> bool:
    with switches.set_all(True), switches.using(**off):
        return R.found(R.Text(gold, 0), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("dot", DOTS)
@pytest.mark.parametrize("word", ["太原", "ひらがな", "서울", "Taiyuan", "é", "ab"])
def test_a_raised_dot_after_a_letter_is_not_a_full_stop(word, dot):
    assert not found(f"{word}{dot}2020", f"{word}.2020")
    assert not found(f"{word}.2020", f"{word}{dot}2020")


@pytest.mark.parametrize("dot", DOTS)
def test_the_same_raised_dot_after_a_letter_still_matches_itself(dot):
    assert found(f"太原{dot}2020", f"太原{dot}2020")


@pytest.mark.parametrize("dot", DOTS)
def test_a_raised_dot_between_digits_still_folds_both_ways(dot):
    assert found(f"2{dot}5", "2.5")
    assert found("2.5", f"2{dot}5")


@pytest.mark.parametrize("dot", DOTS)
@pytest.mark.parametrize("prefix", ["", " ", "(", "-", "$", "≈"])
def test_a_leading_raised_decimal_still_matches_a_full_stop(prefix, dot):
    assert found(f"{prefix}{dot}5", f"{prefix}.5")
    assert found(f"{prefix}.5", f"{prefix}{dot}5")


@pytest.mark.parametrize("dot", DOTS)
def test_a_leading_raised_decimal_after_a_space_that_follows_a_letter_still_folds(dot):
    assert found(f"太原 {dot}5", "太原 .5")


@pytest.mark.parametrize("dot", DOTS)
def test_with_leading_dot_off_nothing_changes(dot):
    assert not found(f"太原{dot}2020", "太原.2020", leading_dot=False)
