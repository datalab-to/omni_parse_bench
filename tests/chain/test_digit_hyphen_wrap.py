"""O7: a hyphen followed by a line break is a Wrap whose halves join, between digits too: a gold's `90-` and
`95%` on two lines is the range `90-95%`, which keeps its hyphen."""

import pytest

from omni_parse_bench import chain


def at(gold, out, point="Words", k=0):
    return bool(chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k))


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "out",
    ["<p>x 90-95% y</p>", "<p>x 90-<br>95% y</p>"],
)
def test_a_gold_hyphen_line_break_between_digits_is_the_range(out, point):
    assert at("x 90-\n95% y", out, point)


def test_the_cell_of_the_row_wrapped_in_the_gold():
    gold = "Complete Final Design (approx. 90-\n95% design level)"
    assert at(gold, "<p>Complete Final Design (approx. 90-95% design level)</p>")
    assert at(gold, "<table><tr><td>Complete Final Design (approx. 90-95% design level)</td></tr></table>")


@pytest.mark.parametrize("out", ["<p>x 9095% y</p>", "<p>x 90 95% y</p>", "<p>x 90-96% y</p>"])
def test_the_range_keeps_its_hyphen_and_its_digits(out):
    assert not at("x 90-\n95% y", out)


def test_a_wrap_between_words_stays_free_and_between_digits_it_still_counts_at_text():
    assert at("develop-\nment", "<p>development</p>")
    assert not at("90-\n95%", "<p>90-95%</p>", "Text", 0)
    assert at("90-\n95%", "<p>90-95%</p>", "Text", 1)


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_the_gold_break_accepts_the_joined_form_and_the_spaced_form_as_a_letter_wrap_does(point):
    for gold, joined, spaced in (
        ("x 90-\n95% y", "<p>x 90-95% y</p>", "<p>x 90- 95% y</p>"),
        ("develop-\nment", "<p>development</p>", "<p>develop- ment</p>"),
    ):
        assert at(gold, joined, point)
        assert at(gold, spaced, point)
    # and a space in the page's range is no stand-in for a gold range without a break
    assert not at("x 90-95% y", "<p>x 90 -95% y</p>", point)
