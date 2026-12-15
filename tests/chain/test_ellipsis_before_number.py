"""A run of three dots (or an ellipsis) glued before a number is layout, never the leading point of a decimal:
`...2 000` is the number `2 000` after dots, as `....2 000` (a leader) and `... 2 000` are. A word
glued to the
number still fails, and a run of one or two dots stays a decimal point (`.2`)."""

import pytest

from omni_parse_bench import chain


def at(gold, out, point="Words", k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


@pytest.mark.parametrize(
    "out",
    [
        "<p>a ...2 000</p>",
        "<p>...2 000 .....</p>",
        "<p>a:<br>...<span>2 000</span>.....</p>",
        "<p>a ....2 000 ....</p>",
        "<p>a … 2 000</p>",
        "<p>a …2 000</p>",
        "<p>a ... 2 000</p>",
    ],
)
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_dots_before_the_text_are_a_word_edge(out, point):
    assert at("2 000", out, point)


@pytest.mark.parametrize(
    "out", ["<p>a ...2 000x</p>", "<p>a ...2</p>", "<p>a ...3 000</p>", "<p>a ..2 000</p>"]
)
def test_the_text_still_has_to_be_there_whole(out):
    assert not at("2 000", out)


def test_a_leader_after_the_text_stays_free():
    for out in ("<p>x 2 000.</p>", "<p>x 2 000...</p>", "<p>x 2 000 ......</p>"):
        assert at("2 000", out)


def test_a_letter_glued_to_the_text_still_fails():
    assert not at("2 000", "<p>n2 000 ....</p>")
    assert not at("2 000", "<p>n...2 000x</p>")


def test_a_word_gold_beside_a_leader():
    assert at("word", "<p>a...word ....</p>")
