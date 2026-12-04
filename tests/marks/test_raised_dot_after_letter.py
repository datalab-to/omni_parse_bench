"""A raised dot (U+00B7, U+2219) folds to `.` only between two
digits (`2·5` is `2.5`) or as a leading decimal point (`·5` alone, after a space or a sign: the
leading_dot rule). After a letter, of any script, it stays a separator: `太原·2020` is not `太原.2020`."""
from __future__ import annotations

import pytest

from omni_parse_bench.reading import views

from omni_parse_bench.scorers.unit_tests import text_claims
DOTS = ["·", "∙"]


def found(gold: str, page: str) -> bool:
    return text_claims.found(text_claims.Text(gold, 0), views.html(f"<p>{page}</p>"))[0]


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
@pytest.mark.parametrize("closer", [")", "）", "]", "］", "}", "｝"])
def test_a_raised_dot_after_a_closing_bracket_of_any_width_is_not_a_full_stop(closer, dot):
    # `(a)·1` is a separator; the full-width closers fold to the ASCII ones, so they are the same case
    assert not found(f"x{closer}{dot}5", f"x{closer}.5")
    assert not found(f"x{closer}.5", f"x{closer}{dot}5")
    assert found(f"x{closer}{dot}5", f"x{closer}{dot}5")


@pytest.mark.parametrize("dot", DOTS)
@pytest.mark.parametrize("code", ["USD", "EUR"])
def test_a_raised_dot_after_a_currency_code_is_a_separator_as_after_any_letter(code, dot):
    # an ISO code glued to `.5` is an amount; its raised dot is the separator after a letter (B6)
    assert not found(f"{code}{dot}5", f"{code}.5")
    assert not found(f"{code}.5", f"{code}{dot}5")
    assert found(f"{code} {dot}5", f"{code} .5")


@pytest.mark.parametrize("dot", DOTS)
@pytest.mark.parametrize("word", ["แช้ยู้", "គឹម សុ", "អត្រាអប្បបរមា", "ेे", "ಕು", "ആം", "é"])
def test_a_raised_dot_after_a_word_that_ends_in_a_mark_is_a_separator_too(word, dot):
    # a combining mark is part of its letter: `เย้` ends in a letter as `เย` does
    assert not found(f"{word}{dot}5", f"{word}.5")
    assert not found(f"{word}.5", f"{word}{dot}5")
    assert found(f"{word}{dot}5", f"{word}{dot}5")
