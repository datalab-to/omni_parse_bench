"""A gold matches itself (tests/metamorphic self-match). A unit letter with a MULTI-digit exponent, written in
math or markup, must match the same gold on the page at every point (6411956 regressed `$m^{10}$`)."""

import html

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R


from omni_parse_bench.scorers.unit_tests import text_claims

GOLDS = [
    "$m^{10}$",
    "$\\mathrm{m}^{10}$",
    "$m ^{10}$",
    "$m^{100}$",
    "$cm^{10}$",
    "m<sup>10</sup>",
    "$m^{2}$",
    "$m^2$",
    "$x^{10}$",
]


@pytest.mark.parametrize("gold", GOLDS)
@pytest.mark.parametrize("point", [chain.TEXT, chain.CASED, chain.WORDS])
def test_a_gold_with_a_unit_and_an_exponent_matches_itself(gold, point):
    page = f"<p>{html.escape(gold, quote=False)}</p>"  # the page writes the gold literally
    assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, 0)
    assert R.present(text_claims.Present(text_claims.Text(gold, 0)), views.html(page))[0]


@pytest.mark.parametrize(
    "gold, out",
    [("1.86–2.61***", "1.86–2.61$^{***}$"), ("Name ***", "Name$^{***}$"), ("Name***", "Name$^{***}$")],
)
@pytest.mark.parametrize("point", [chain.TEXT, chain.CASED, chain.WORDS])
def test_a_raised_star_run_after_a_number_or_name_is_a_mark(gold, out, point):
    assert chain.match(
        chain.tokens_of_gold(gold),
        chain.tokens_of_output(f"<p>{out}</p>"),
        point,
        0 if point != chain.TEXT else 3,
    )
