"""A blank padded inside a math delimiter is not content: `\\( abcd \\)` reads as `abcd`, as `\\(abcd\\)`
and a one to three letter `\\( abc \\)` do. Models pad their TeX, so a padded span must not cost an edit per
span (docs/contributors/internals.md, "The dollar reader": padding is math)."""

import pytest

from omni_parse_bench import chain


def least(gold: str, out: str, point: str = chain.WORDS, top: int = 3):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


@pytest.mark.parametrize("point", [chain.TEXT, chain.WORDS])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("see abcd", "see \\( abcd \\)"),
        ("see ABCD", "see \\( ABCD \\)"),
        ("the ABCD now", "the \\( ABCD \\) now"),
        ("see abcde fg", "see \\( abcde \\) fg"),
        ("r = 0.16", "where \\( r = 0.16 \\) is"),
        ("see abc", "see \\( abc \\)"),
        ("see AB", "see \\( AB \\)"),
        ("including PbO/PbCO₃ [25] and CaO/CaCO₃",
         "including \\( PbO/PbCO_{3} \\) [25] and \\( CaO/CaCO_{3} \\)"),
    ],
)
def test_a_padded_backslash_paren_span_costs_nothing(gold, out, point):
    assert least(gold, out, point) == 0


@pytest.mark.parametrize("gold, out", [("see abcd", "see \\(abcd\\)"), ("see abcd", "see \\( abcd\\)"),
                                       ("see abcd", "see \\(abcd \\)")])
def test_every_padding_of_the_same_span_agrees(gold, out):
    assert least(gold, out) == 0


def test_a_different_word_inside_the_padded_span_still_fails_at_zero():
    assert least("see abcd", "see \\( abce \\)") == 1


def test_a_padded_span_does_not_join_a_word_it_does_not_touch():
    # the blank outside the delimiter is the page's own blank: `seeabcd` stays one edit from `see abcd`
    assert least("see abcd", "seeabcd") == 1
