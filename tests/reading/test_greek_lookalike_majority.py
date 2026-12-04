"""The Greek look-alike fold (M268) maps a Greek letter to its Latin look-alike only in a word where Latin
letters are at least half of the letters (a Latin acronym or code with a stray Greek letter: `NFκB`, `κB`); a
mostly Greek word keeps its letters, so one Latin letter in a Greek word is one edit, not many."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import normalize


@pytest.mark.parametrize("word, want", [
    ("NFκB", "NFkB"), ("κB", "kB"), ("Αpple", "Apple"), ("TNFα", "TNFα"), ("IκBα", "IkBα"),
])
def test_a_mostly_latin_word_reads_its_greek_lookalikes_as_latin(word, want):
    assert normalize.greek_in_latin(word) == want


@pytest.mark.parametrize("word", ["Qιοικητικού", "ηρώqν", "Διοικητικού", "κοινό", "ΚΟΙΝΟ"])
def test_a_mostly_greek_word_keeps_its_letters(word):
    assert normalize.greek_in_latin(word) == word


def at(gold, out, k):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), "Words", k)


@pytest.mark.parametrize("gold, out", [("Διοικητικού", "Qιοικητικού"), ("ηρώων", "ηρώqν")])
def test_a_latin_letter_inserted_in_a_greek_word_is_one_edit(gold, out):
    assert not at(gold, out, 0)
    assert at(gold, out, 1)


def test_the_latin_lookalike_of_an_acronym_still_matches():
    assert at("NFκB", "NFkB", 0) and at("NFkB", "NFκB", 0)
