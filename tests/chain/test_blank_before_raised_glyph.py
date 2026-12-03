"""A gold blank before a plain non-digit glyph the page glues as a raised run
(`Name<sup>‡</sup>`, `Name$^{\\ddagger}$`) is free at Cased/Words, one edit at Text: the raised run is a Mark
and a blank beside a Mark is free. A raised DIGIT is an exponent: its blank is ordinary. space_charged."""

import pytest

from omni_parse_bench import chain


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


def test_inside_a_sentence():
    assert at("Name ‡ x", "Name<sup>‡</sup> x", "Words")


def test_a_raised_digit_glued_to_its_word_is_the_gold_digit_after_its_blank():
    """The gold's blank is free beside the glued raised digit at Words (M327); another digit fails."""
    assert at("Name 2", "Name<sup>2</sup>", "Words")
    assert not at("Name 2", "Name<sup>3</sup>", "Words", 1)


@pytest.mark.parametrize("gold, out", [("Name 1", "Name<sup>1</sup>"), ("Name 2", "Name<sup>2</sup>")])
def test_a_raised_digit_blank_is_free_at_words_and_one_edit_at_text(gold, out):
    """The gold's blank before a glued raised digit is free at Words (M327) and one edit at Text (the raised
    digit is the gold's digit, Hunter 2026-12-03)."""
    assert at(gold, out, "Words", 0)
    assert not at(gold, out, "Text", 0) and at(gold, out, "Text", 1)


@pytest.mark.parametrize("out", ["Name<sup>‡</sup>", "Name$^{\\ddagger}$"])
@pytest.mark.parametrize("gold", ["Name ‡", "Name‡"])
def test_the_blank_before_a_raised_glyph_is_free_at_every_point(gold, out):
    assert at(gold, out, "Cased") and at(gold, out, "Words")
    assert at(gold, out, "Text", 0)  # SP-W: a blank beside a dagger is free
