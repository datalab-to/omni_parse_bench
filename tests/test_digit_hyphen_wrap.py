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
