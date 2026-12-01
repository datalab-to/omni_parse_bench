"""Regression of f31d10f (rulings 09:25(1), 09:15(2), 12:10): a raised run with no digit equals the plain run
of the same glyphs at Text k0 (a Mark of its own only against a gold without them)."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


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


def test_name_stars_math_costs_one_at_text():
    out = "<p>x Name$^{***}$ y</p>"
    assert at("Name ***", out, "Text", 1) and not at("Name ***", out, "Text", 0)


@pytest.mark.parametrize("page", ["<p>1.57<sup>***</sup> (0.83–2.98)</p>", "<p>1.57$^{***}$ (0.83–2.98)</p>"])
def test_inserted_stars_stay_free_at_cased(page):
    assert at("1.57 (0.83–2.98)", page, "Cased") and at("1.57 (0.83–2.98)", page, "Words")


# the real realDR row 24: the second copy of a repeat is a word then a math span that is one word with its
# raised digits

from omni_parse_bench import views
from omni_parse_bench.scorers.unit_tests import runners as R


@pytest.mark.parametrize(
    "cell", ["C-Reactive Protein, \\(Cardiac^{02}\\)", "C-Reactive Protein, $Cardiac^{02}$"],
)
def test_a_math_word_with_its_raised_digits_is_the_word_and_a_mark(cell):
    page = f"<p>C-Reactive Protein, Cardiac</p><table><tr><td>{cell}</td><td>1.88</td></tr></table>"
    assert R.repeat(R.Repeat(R.Text("C-Reactive Protein, Cardiac", 0), 2), views.html(page))[0]


@pytest.mark.parametrize("page", ["<p>the area is $x^{2}$ and $cm^{2}$</p>"])
def test_an_operand_exponent_in_math_stays_an_exponent(page):
    assert not at("the area is x2", page, "Cased")
