"""1117 12:10 C (11:50 (1)): a gold blank before a plain non-digit glyph the page glues as a raised run
(`Name<sup>‡</sup>`, `Name$^{\\ddagger}$`) is free at Cased/Words, one edit at Text: the raised run is a Mark
and a blank beside a Mark is free. A raised DIGIT is an exponent: its blank is ordinary. space_charged."""

import pytest

from omni_parse_bench import chain


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


def test_inside_a_sentence():
    assert at("Name ‡ x", "Name<sup>‡</sup> x", "Words")


def test_a_raised_digit_blank_stays_ordinary():
    assert not at("Name 2", "Name<sup>2</sup>", "Words")


@pytest.mark.parametrize("gold, out", [("Name 1", "Name<sup>1</sup>"), ("Name 2", "Name<sup>2</sup>")])
def test_a_raised_digit_blank_costs_exactly_one(gold, out):
    """1117 13:40: the blank before a raised digit is one ordinary edit: it fails at k0 and passes at k1 at
    Words (at Text the raised digit itself is a second edit)."""
    assert not at(gold, out, "Words", 0) and at(gold, out, "Words", 1)
    assert not at(gold, out, "Text", 1) and at(gold, out, "Text", 2)


@pytest.mark.parametrize("out", ["Name<sup>‡</sup>", "Name$^{\\ddagger}$"])
@pytest.mark.parametrize("gold", ["Name ‡", "Name‡"])
def test_the_blank_before_a_raised_glyph_is_free_at_every_point(gold, out):
    assert at(gold, out, "Cased") and at(gold, out, "Words")
# SD = ~/git/.hv/1117-opus-opb-overseer/rewrite/spec_decisions_v15.md (line numbers of the 1.10.0 rulings)
    assert at(gold, out, "Text", 0)  # SP-W (SD:658-662): a blank beside a dagger is free
