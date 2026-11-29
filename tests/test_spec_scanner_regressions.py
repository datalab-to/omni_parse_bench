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


@pytest.mark.parametrize("gold, out", [("-5€", "-€5"), ("+5€", "+€5"), ("-€5", "-5€"), ("+€5", "+5€")])
def test_the_source_order_of_a_signed_currency_costs_at_text(gold, out):
    assert not found(gold, out, "Text")
    assert found(gold, out, "Cased") and found(gold, out, "Words")


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("gold, out", [("CO₂₃", "CO23"), ("CO23", "CO₂₃"), ("CO₂", "CO<sub>2</sub>"), ("10₁₂", "10<sub>12</sub>"), ("10<sub>12</sub>", "10₁₂")])
def test_subscript_digits_equal_the_plain_digits_of_a_word_and_a_sub_element(point, gold, out):
    gold = gold.replace("<sub>12</sub>", "₁₂")
    assert found(gold, out, point)


@pytest.mark.parametrize("point", ["Id", "Text", "Cased", "Words"])
@pytest.mark.parametrize("gold, out", [("CO₂₃", "CO₂₄"), ("CO₂₃", "CO₃₂"), ("10₁₂", "1012"), ("1012", "10<sub>12</sub>"), ("2", "CO<sub>2</sub>")])
def test_a_subscript_index_is_protected_and_never_a_bare_number_witness(point, gold, out):
    assert not found(gold, out, point)


@pytest.mark.parametrize("point", ["Id", "Text", "Cased", "Words"])
@pytest.mark.parametrize("gold, out", [("5 €", "see 5 € here"), ("5€", "see 5€ here"), ("45 $", "a 45 $ b"), ("5 €", "see 5 €")])
def test_a_suffix_currency_quantity_is_found_in_its_own_sentence(point, gold, out):
    assert found(gold, out, point)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_number_after_a_spaced_currency_sign_keeps_the_sign_out_of_the_first_number(point):
    assert not found("5 €", "5 € 6", point)
