"""A gold matches itself (tests/metamorphic self-match). A unit letter with a MULTI-digit exponent, written in math or markup, must match the same gold on the page at every point (6411956 regressed `$m^{10}$`)."""

import html

import pytest

from omni_parse_bench import chain, switches, views
from omni_parse_bench.scorers.unit_tests import runners as R


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


GOLDS = ["$m^{10}$", "$\\mathrm{m}^{10}$", "$m ^{10}$", "$m^{100}$", "$cm^{10}$", "m<sup>10</sup>", "$m^{2}$", "$m^2$", "$x^{10}$"]


@pytest.mark.parametrize("gold", GOLDS)
@pytest.mark.parametrize("point", [chain.TEXT, chain.CASED, chain.WORDS])
def test_a_gold_with_a_unit_and_an_exponent_matches_itself(gold, point):
    page = f"<p>{html.escape(gold, quote=False)}</p>" if "<sup>" not in gold else f"<p>{gold}</p>"
    assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, 0)
    assert R.present(R.Present(R.Text(gold, 0)), views.html(page))[0]
