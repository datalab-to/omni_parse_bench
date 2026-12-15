"""The form change of a plain digit run glued after
letters against the output's raised run costs ONE edit at Text for the run (free at Cased/Words); a blank
before a raised digit run is ordinary (one edit at Words); a spaced plain digit against a spaced raised digit
never matches. space_charged.
Tags: H = hand-written rows, K = kept rows."""

import pytest

from omni_parse_bench import chain


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


def min_k(gold, out, point):
    return next((k for k in range(4) if at(gold, out, point, k)), None)


ROWS = [  # (tag, gold, output, min k at Text, min k at Words)
    ("H", "p12", "p<sup>12</sup>", 1, 0),
    # Expected-flip: decision (a): `p 12` is a quantity (a 1-3 letter run beside a number), so at
    # Words it is not found in `p` and a raised mark within the budget (min k at Words was 1)
    ("H", "p 12", "p<sup>12</sup>", 1, None),
    ("H", "Name 1", "Name <sup>1</sup>", 0, 0),  # A raised digit is the gold digit there
    ("H", "p 12", "p <sup>12</sup>", 0, 0),
    # P4: the math raised digit reads as `<sup>1</sup>` does, so decision (a) holds for it too: `p 1` is one
    # quantity, found in neither (the page's `$`, `^` and braces are no free symbols around a number)
    ("K", "p 1", "p$^{1}$", 1, None),
    ("H", "p 12", "p$^{12}$", 2, None),
    ("K", "p 1", "p$_{1}$", 2, None),  # as `p<sub>1</sub>` (test_raised_blank_free)
    ("K", "a x b", "a<sub>x</sub>b", 2, 0),
    ("K", "Name 1", "Name<sup>1</sup>", 1, 1),
    ("K", "p1", "p<sup>1</sup>", 1, 0),
    ("K", "p 1", "p<sup>1</sup>", 1, None),  # Expected-flip: decision (a), as `p 12` above
    ("H", "a ‡ b", "a<sup>‡</sup>b", 0, 0),  # space_charged_words: the blanks beside a dagger are free
    ("H", "axb", "a <sub>x</sub> b", 2, 0),
    ("H", "a x b", "a<sub>x</sub>b", 2, 0),
]


def test_h_a_blank_beside_a_lowered_digit_run_stays_ordinary():
    assert not at("a 2 b", "a<sub>2</sub>b", "Words", 0)


@pytest.mark.parametrize(
    "tag, gold, out, text_k, words_k",
    ROWS,
    ids=[f"{t}-{g}~{o}" for t, g, o, _, _ in ROWS],
)
def test_rows(tag, gold, out, text_k, words_k):
    assert min_k(gold, out, "Text") == text_k
    assert min_k(gold, out, "Words") == words_k


@pytest.mark.parametrize(
    "gold, out, text_k, words_k",
    [
        # the lone digit span keeps its raised reading in the literal alternative of a page with other math:
        # as `p1` against `p<sup>1</sup>` (one edit at Text, none at Words), whatever the other span is
        ("p1 and $x+y", "p$^{1}$ and $x+y$", 1, 0),
        ("p1 and $x+y", "p<sup>1</sup> and $x+y$", 1, 0),
        ("p 1 and $", "p$^{1}$ and $x+y$", 2, None),
    ],
)
def test_h_literal_alternative_keeps_a_lone_digit_span_raised(gold, out, text_k, words_k):
    assert min_k(gold, out, "Text") == text_k
    assert min_k(gold, out, "Words") == words_k
