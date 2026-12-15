"""A number written with a decimal comma is found inside a closed bracket as it is written
(docs/scoring/chain.md).
Real cases: `population (47,5% en 2020).` for the text claim `47,5%`;
bhl_books-zoologischejahrb36jena_9960982-jdgb-0, a
claim that holds `12,5 μ).` and fails once `(in der Nähe des Vorderendes 7—7,5 μ, ` opens earlier
in the passage."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners, text_claims


def found(text: str, html: str) -> bool:
    return runners.TYPES["present"][1](text_claims.Present(text_claims.Text(text, 0)), views.html(html))[0]


@pytest.mark.parametrize(
    "html",
    [
        "<p>population (47,5% en 2020).</p>",
        "<p>population 47,5% en 2020.</p>",
        "<p>(47,5%)</p>",
        "<p>[47,5% en 2020]</p>",
        "<p>{a 47,5% b}</p>",
        "<p>(a) 47,5% (b)</p>",
        "<p>(47,5 % en 2020)</p>",
    ],
)
def test_a_decimal_comma_number_is_found_in_a_bracket_or_out_of_it(html):
    assert found("47,5%", html)


GOLD = "am Kopfende bis zu 10, an der Schwanzspitze bis zu 12,5 μ)."


@pytest.mark.parametrize(
    "html",
    [
        "<p>am Kopfende bis zu 10, an der Schwanzspitze bis zu 12,5 μ).</p>",
        "<p>(in der Nähe des Vorderendes 7—7,5 μ, am Kopfende bis zu 10, an der Schwanzspitze "
        "bis zu 12,5 μ).</p>",
        "<p>(in der Nähe des Vorderendes 7-7,5 μ, am Kopfende bis zu 10, an der Schwanzspitze "
        "bis zu 12,5 μ).</p>",
    ],
)
def test_a_passage_with_an_earlier_open_bracket_is_found(html):
    assert found(GOLD, html)


@pytest.mark.parametrize(
    "html",
    [
        "<p>(47,55% en 2020)</p>",
        "<p>(147,5% en 2020)</p>",
        "<p>(47, 5% en 2020)</p>",
        "<p>(47,6% en 2020)</p>",
        "<p>(47.5% en 2020)</p>",
        "<p>(47% en 2020)</p>",
    ],
)
def test_another_number_in_a_bracket_is_still_not_found(html):
    assert not found("47,5%", html)


def test_a_list_gold_still_finds_its_bracketed_list():
    assert found("(1.13, 3.99)", "<p>(1.13,3.99)</p>")


def test_a_blank_after_the_decimal_comma_makes_two_numbers_in_a_bracket():
    assert not found("47,5%", "<p>(47, 5%)</p>")
    assert not found("12,5 μ", "<p>(12, 5 μ)</p>")
    assert found("47,5%", "<p>(47,5%)</p>")
    assert found("(47,5%)", "<p>(47,5%)</p>")
