"""The Arabic tatweel (U+0640) only stretches a letter: the fold removes it."""

from omni_parse_bench.reading import fold, views
from omni_parse_bench.scorers.unit_tests import runners, text_claims


def found(gold: str, page: str) -> bool:
    return runners.present(text_claims.Present(text_claims.Text(gold, 0)), views.html(f"<p>{page}</p>"))[0]


def test_tatweel_is_removed():
    assert fold.fold("كـتـاب") == "كتاب"
    assert fold.fold("aـb") == "ab"


def test_a_stretched_word_equals_the_plain_one_both_ways():
    assert found("كتاب", "كـتـاب")
    assert found("كـتـاب", "كتاب")


def test_a_different_letter_still_fails():
    assert not found("كتاب", "كـتـان")
