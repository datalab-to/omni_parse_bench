"""A unit glued to a decimal number keeps its letters and their case at Words, also inside a hyphen code
(decision (a), reader.md: a 1-3 letter run glued to a number is part of the quantity; any letter change fails
at every level). An integer-led hyphen code keeps its carve-out."""

import pytest

from omni_parse_bench import chain


def found(gold: str, page: str, budget: int = 0) -> bool:
    return bool(chain.windows(chain.tokens_of_gold(gold), chain.tokens_of_output(page), chain.WORDS, budget))


@pytest.mark.parametrize("gold", ["#4-MV90-2.4KV", "A-12-3.5KV", "2.4KV"])
def test_a_decimal_quantity_unit_is_not_lowercased(gold):
    assert found(gold, gold)
    assert not found(gold, gold.lower().replace("#4-mv90", "#4-MV90").replace("a-12", "A-12"))
    assert not found(gold, gold.replace("KV", "kv"), 1)


@pytest.mark.parametrize("gold", ["#4-MV90-24KV", "X-12-5KV"])
def test_an_integer_led_hyphen_code_keeps_its_carve_out(gold):
    assert found(gold, gold.replace("KV", "kv"))


@pytest.mark.parametrize("gold, page", [("#4-MV90-2.4KV", "#4-MV90-2.4VK"), ("A-12-3.5KV", "A-12-3.5VK")])
def test_a_transposed_glued_unit_fails(gold, page):
    assert not found(gold, page, 1)
