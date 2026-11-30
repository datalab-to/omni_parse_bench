"""Regression of f31d10f (rulings 09:25(1), 09:15(2), 12:10): a raised run with no digit equals the plain run of the same glyphs at Text k0 (a Mark of its own only against a gold without them)."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


@pytest.mark.parametrize("page", ["<p>x 1.86–2.61$^{***}$ y</p>", "<p>x 1.86–2.61<sup>***</sup> y</p>", "<p>x 1.86–2.61\\(^{***}\\) y</p>"])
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
