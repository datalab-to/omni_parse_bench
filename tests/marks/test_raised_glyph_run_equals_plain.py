# ruff: noqa: E501
"""Regression of f31d10f (a raised run with no digit equals the plain run
of the same glyphs at Text k0 (a Mark of its own only against a gold without them)."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views


from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import text_claims
def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


@pytest.mark.parametrize(
    "page",
    [
        "<p>x 1.86–2.61$^{***}$ y</p>",
        "<p>x 1.86–2.61<sup>***</sup> y</p>",
        "<p>x 1.86–2.61\\(^{***}\\) y</p>",
    ],
)
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_number_then_raised_stars_equals_plain_stars(page, point):
    assert at("1.86–2.61***", page, point, 0)


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_name_stars_math_free_at_cased(point):
    assert at("Name ***", "<p>x Name$^{***}$ y</p>", point, 0)


@pytest.mark.parametrize("page", ["<p>1.57<sup>***</sup> (0.83–2.98)</p>", "<p>1.57$^{***}$ (0.83–2.98)</p>"])
def test_inserted_stars_stay_free_at_cased(page):
    assert at("1.57 (0.83–2.98)", page, "Cased") and at("1.57 (0.83–2.98)", page, "Words")


# the real realDR row 24: a word then a math span that is one word with its raised digits; the digits of a
# math exponent are exact (docs/scoring/present-text.md, 'Numbers are exact'), so `present` does not find
# the word there and repeat counts one copy


@pytest.mark.parametrize(
    "cell", ["C-Reactive Protein, \\(Cardiac^{02}\\)", "C-Reactive Protein, $Cardiac^{02}$"],
)
def test_a_math_word_with_its_raised_digits_is_not_a_second_copy(cell):
    page = f"<p>C-Reactive Protein, Cardiac</p><table><tr><td>{cell}</td><td>1.88</td></tr></table>"
    word = text_claims.Text("C-Reactive Protein, Cardiac", 0)
    assert repeat.repeat(repeat.Repeat(word, 1), views.html(page))[0]
    assert not repeat.repeat(repeat.Repeat(word, 2), views.html(page))[0]


@pytest.mark.parametrize("page", ["<p>the area is $x^{2}$ and $cm^{2}$</p>"])
def test_an_operand_exponent_in_math_stays_an_exponent(page):
    # a letter with its raised digit is the digit of the word (`x2`); the digits of any other math exponent
    # are exact
    assert at("the area is x2", page, "Cased")
    assert not at("the area is x3", page, "Cased")
    # superseded by Hunter's 2026-12-02 Option 1 (a raised digit is the plain digit at Cased/Words): the digits of
    # any other math exponent are exact (`cm2` != `cm^{2}`) -> a raised digit is the plain digit (`cm2` == `cm^{2}`);
    # a changed digit and a unit's letter case (`Cm2`) still fail
    assert at("the area is x2 and cm2", page, "Cased")
    assert not at("the area is x2 and Cm2", page, "Cased")
    assert not at("the area is x2 and cm3", page, "Cased")
