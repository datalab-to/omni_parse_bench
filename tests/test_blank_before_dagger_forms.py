"""1117 (7) on combined 1bc3384, ruling 12:10 C ('every form'): a blank before a raised non-digit glyph (‡ † §
¶) is free at Cased/Words and 1 at Text in the sup, the math and the plain-glyph form, after a word or a
closing bracket, in a sentence and in a cell. space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


@pytest.mark.parametrize(
    "out",
    [
        "<p>A (b)<sup>‡</sup></p>",
        "<p>A (b)$^{\\ddagger}$</p>",
        "<p>A (b)‡</p>",
        "<td>A (b)$^{\\ddagger}$</td>",
        "<p>A (b)\\(^{\\ddagger}\\)</p>",
    ],
)
def test_the_blank_before_the_glyph_is_free_from_cased_on(out):
    assert at("A (b) ‡", out, "Cased") and at("A (b) ‡", out, "Words")
    assert at("A (b) ‡", out, "Text", 1) and not at("A (b) ‡", out, "Text", 0)


def test_the_glyph_alone_still_matches_exactly():
    assert at("A (b)‡", "<p>A (b)‡</p>", "Text", 0)


def test_a_raised_digit_blank_stays_ordinary():
    assert not at("A (b) 1", "<p>A (b)<sup>1</sup></p>", "Words")
