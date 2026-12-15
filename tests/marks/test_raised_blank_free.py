"""A blank beside a raised or lowered NON-digit run (`<sup>‡</sup>`,
`<sup>b</sup>`, `<sub>x</sub>`, `<sub>merge</sub>`, math `$_{x}$`, `$^{x}$`) is free at Cased and Words
(either side, gold or output) and costs one edit at Text; a blank beside a raised or lowered DIGIT run keeps
the ordinary rule (costs at Words). Math `_{2}` glued after a letter reads as the subscript digit, as
`<sub>2</sub>` does. space_charged (the raised-Mark rule).

Tags: H = hand-written rows; A = a generated grid, frozen:
minimal budget at (Text, Words, Cased k0 pass)."""

import pytest

from omni_parse_bench import chain


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


def min_k(gold, out, point):
    return next((k for k in range(4) if at(gold, out, point, k)), None)


H_ROWS = [  # tag H: (gold, output, min k at Text, min k at Words)
    ("Name‡", "Name <sup>‡</sup>", 0, 0),  # space_charged_words: a blank beside a dagger is free at Text too
    ("Non-responders b", "Non-responders<sup>b</sup>", 1, 0),
    ("p x", "p<sub>x</sub>", 1, 0),
    ("p x", "p$_{x}$", 1, 0),
    ("R merge", "R<sub>merge</sub>", 1, 0),
    ("H₂O", "H$_{2}$O", 0, 0),
    ("p 1", "p$_{1}$", 2, None),  # decision (a): `p 1` is one quantity, as with `p<sub>1</sub>`
    ("Name ‡", "Name<sup>‡</sup>", 0, 0),  # space_charged_words: free at Text too
    ("Name 1", "Name<sup>1</sup>", 1, 1),  # the raised digit is the gold digit; the blank costs one
]


A_ROWS = [  # tag A: (gold, output, min k at Text, at Words, at Cased (k0 only: None = fails))
    ("Name‡", "Name <sup>‡</sup>", 0, 0, 0),  # space_charged_words
    ("Non-responders b", "Non-responders<sup>b</sup>", 1, 0, 0),
    ("p x", "p<sub>x</sub>", 1, 0, 0),
    ("p x", "p$_{x}$", 1, 0, 0),
    ("R merge", "R<sub>merge</sub>", 1, 0, 0),
    ("H₂O", "H$_{2}$O", 0, 0, 0),
    ("p 1", "p$_{1}$", 2, None, None),
    ("Name ‡", "Name<sup>‡</sup>", 0, 0, 0),  # space_charged_words
    ("Name 1", "Name<sup>1</sup>", 1, 1, None),
    ("Name <sup>‡</sup>", "Name‡", None, None, None),
    ("Name‡", "Name<sup>‡</sup>", 0, 0, 0),
    ("Name b", "Name<sup>b</sup>", 1, 0, 0),
    ("Name b", "Name <sup>b</sup>", 0, 0, 0),
    ("Nameb", "Name <sup>b</sup>", 1, 0, 0),
    ("Nameb", "Name<sup>b</sup>", 0, 0, 0),
    ("p x", "p $_{x}$", 0, 0, 0),
    ("p x", "p<sub>x</sub> y", 1, 0, 0),
    ("p x y", "p<sub>x</sub> y", 1, 0, 0),
    ("p x", "p $^{x}$", 0, 0, 0),
    ("p x", "p$^{x}$", 1, 0, 0),
    ("p 1", "p<sub>1</sub>", 2, None, None),  # Expected-flip: decision (a): `p 1` is one quantity
    ("p 1", "p <sub>1</sub>", None, None, None),
    ("p1", "p <sub>1</sub>", None, None, None),
    ("p x", "p x", 0, 0, 0),
    ("p ***", "p<sup>***</sup>", 0, 0, 0),  # space_charged_words
    ("p***", "p <sup>***</sup>", 0, 0, 0),  # space_charged_words
    ("p_x", "p<sub>x</sub>", 1, 1, None),
]


@pytest.mark.parametrize("gold, out, text_k, words_k", H_ROWS, ids=[f"H-{g}~{o}" for g, o, _, _ in H_ROWS])
def test_h_rows(gold, out, text_k, words_k):
    assert min_k(gold, out, "Text") == text_k
    assert min_k(gold, out, "Words") == words_k


@pytest.mark.parametrize(
    "gold, out",
    [
        ("Name b", "Name<sup>b</sup>"),
        ("p x", "p<sub>x</sub>"),
        ("p x", "p$_{x}$"),
        ("p x", "p$^{x}$"),
    ],
)
def test_h_the_blank_is_free_at_cased_and_words(gold, out):
    assert at(gold, out, "Cased") and at(gold, out, "Words") and not at(gold, out, "Text", 0)


@pytest.mark.parametrize(
    "gold, out, text_k, words_k, cased_k",
    A_ROWS,
    ids=[f"A-{g}~{o}" for g, o, *_ in A_ROWS],
)
def test_a_frozen_grid(gold, out, text_k, words_k, cased_k):
    assert min_k(gold, out, "Text") == text_k
    assert min_k(gold, out, "Words") == words_k
    assert (at(gold, out, "Cased") if cased_k == 0 else not at(gold, out, "Cased")) is True


def test_a_blank_beside_a_dagger_is_free_at_every_point():
    # space_charged_words: a space next to punctuation or a symbol is free both ways
    assert at("Name‡", "Name <sup>‡</sup>", "Text", 0)
