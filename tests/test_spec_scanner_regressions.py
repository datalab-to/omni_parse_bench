"""Spec v1.5f regressions from the Terra review of 9462fea (signed/quantity_spec_v1.5f.md), read with every switch on:
ISO currency codes before a leading-dot decimal, the source order of a currency sign at Text, and the enclosed
alphanumerics the text fold leaves alone (no placeholder character can be swapped with a real one)."""

import pytest

from omni_parse_bench import chain, switches


def found(gold: str, out: str, point: str, k: int = 0) -> bool:
    with switches.set_all(True):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_an_iso_code_before_a_leading_dot_decimal_is_one_quantity(point):
    assert found("USD.5", "USD .5", point) and found("USD .5", "USD.5", point)


@pytest.mark.parametrize("point", ["Id", "Text", "Cased", "Words"])
@pytest.mark.parametrize("out", ["USD .5", "USD.5"])
def test_a_bare_leading_dot_decimal_is_not_found_inside_an_iso_quantity(point, out):
    assert not found(".5", out, point)


@pytest.mark.parametrize("gold, out", [("5€", "€5"), ("€5", "5€")])
def test_the_source_order_of_a_currency_sign_costs_at_text(gold, out):
    assert not found(gold, out, "Text")
    assert found(gold, out, "Cased") and found(gold, out, "Words")


@pytest.mark.parametrize("point", ["Id", "Text", "Cased", "Words"])
@pytest.mark.parametrize("gold, out", [("①⦿", "⦿①"), ("㉓⦿", "⦿㉓"), ("①﷓", "﷓①"), ("㉓﷓", "﷓㉓")])
def test_enclosed_alphanumerics_are_not_swapped_with_their_neighbours(point, gold, out):
    assert not found(gold, out, point)
