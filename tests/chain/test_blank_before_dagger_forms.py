"""A blank (in every form) before a raised non-digit glyph (‡ † §
¶) is free at Cased/Words and 1 at Text in the sup, the math and the plain-glyph form, after a word or a
closing bracket, in a sentence and in a cell. space_charged."""


from omni_parse_bench import chain


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


def test_the_glyph_alone_still_matches_exactly():
    assert at("A (b)‡", "<p>A (b)‡</p>", "Text", 0)


def test_a_raised_digit_after_a_bracket_is_the_gold_digit():
    # Hunter 2026-12-03: a raised digit where the gold has that digit reads as the digit
    assert at("A (b) 1", "<p>A (b)<sup>1</sup></p>", "Words")
    assert not at("A (b) 1", "<p>A (b)<sup>2</sup></p>", "Words")
