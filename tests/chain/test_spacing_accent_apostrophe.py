"""The Greek elision mark (U+1FBF psili) glued to the end of a word, swapped for an apostrophe or another
mark, is one edit, however long the word is. The blank after it is beside a mark, not between two letters,
so it is not charged (docs/scoring/chain.md, `space_charged`: only a seam between letters or digits).
`a᾿ cd` already cost 1; `ab᾿ cd` cost 2, because NFKC read the mark as a blank and a loose accent."""

import pytest

from omni_parse_bench import chain


def least(gold: str, out: str, top: int = 4):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    return next((k for k in range(top + 1) if chain.match(g, o, chain.WORDS, k)), None)


@pytest.mark.parametrize("accent", ["\u1fbf", "\u1fbd"])
@pytest.mark.parametrize("word", ["a", "ab", "abc", "ὑπ", "ἐπι"])
@pytest.mark.parametrize("mark", ["'", ",", "*"])
def test_swapping_a_glued_spacing_accent_for_a_mark_costs_one(accent, word, mark):
    assert least(f"{word}{accent} cd", f"{word}{mark} cd") == 1


def test_the_greek_elision_of_a_word_reads_as_its_apostrophe_at_one_edit():
    assert least("ὑπ᾿ αὐτὸ τὸ τεῖχος", "ὑπ' αὐτὸ τὸ τεῖχος") == 1
    assert least("δ᾿ ἐγενόμην", "δ' ἐγενόμην") == 1


def test_a_spacing_accent_for_another_accent_is_free_as_before():
    assert least("ab᾿ cd", "ab᾽ cd") == 0
    assert least("ab` cd", "ab' cd") == 0


@pytest.mark.parametrize(
    "gold, out",
    [
        ("ab\u1fbf cd", "ab cd"),  # dropping the mark
        ("ab\u1fbf cd", "abcd"),  # dropping the mark: the blank beside it is free, as beside an apostrophe
        ("ab' cd", "abcd"),
    ],
)
def test_dropping_the_mark_costs_one(gold, out):
    assert least(gold, out) == 1
