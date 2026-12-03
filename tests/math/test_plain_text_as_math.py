"""P4 (Hunter 2026-12-03): plain text written as inline LaTeX is the text it renders, for every claim that
finds text; a wrong digit or letter inside the math still fails, and a gold that is itself math keeps its
reading."""
import pytest

from omni_parse_bench import chain
from omni_parse_bench.math import mathspans


def at(gold, page, point="Words", k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{page}</p>"), point, k)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    "gold, page",
    [
        ("(n = 15)", "($ n=15 $)"),
        ("(n = 15)", "($n=15$)"),
        ("n = 15", "x $ n = 15 $ y"),
        ("<0.40 to ≥0.30 g/L", "$ <0.40 to \\ge0.30 g/L $"),
        ("256 + 320 + 128 = 704", "$ 256+320+128=704 $"),
        ("on 15th June", "on 15$ ^{th} $ June"),
    ],
)
def test_the_text_a_span_renders_is_found(gold, page, point):
    assert at(gold, page, point)


@pytest.mark.parametrize(
    "gold, page",
    [
        ("(n = 15)", "($ n=16 $)"),
        ("(n = 15)", "($ m=15 $)"),
        ("<0.40 to ≥0.30 g/L", "$ <0.40 to \\ge0.31 g/L $"),
        ("256 + 320 + 128 = 704", "$ 256+320+128=705 $"),
    ],
)
def test_a_wrong_digit_or_letter_inside_the_math_fails(gold, page):
    assert not at(gold, page)


@pytest.mark.parametrize("body", [" 5 - 3 ", " 1,000 / 2 ", " 5 + ", " and 5 and "])
def test_a_padded_pair_that_could_be_two_prices_is_no_formula(body):
    assert mathspans.find(f"cost ${body}$ x") == []


@pytest.mark.parametrize("body", [" n=15 ", " p < 0.05 ", " 256+320=576 "])
def test_a_padded_formula_is_a_span(body):
    assert len(mathspans.find(f"cost ${body}$ x")) == 1


def test_a_gold_that_is_math_keeps_its_reading():
    assert at("x = 5", "$x = 5$") and at("$x = 5$", "$x = 5$")
    assert not at("$x = 5$", "$x = 6$")
