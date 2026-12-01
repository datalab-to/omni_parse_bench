"""09:00 (1117): a blank between two characters of an unspaced script (CJK|CJK) costs 1 at Text and is free at
Cased and Words, both directions (C11 family, under space_charged); the reader no longer drops it."""

import pytest

from omni_parse_bench import chain, switches


def cost(gold: str, out: str, point: str, top: int = 2):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    if point == "Cased":
        return 0 if chain.match(g, o, point, 0) else None
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("理 化", "理化"),
        ("理化", "理 化"),
        ("较 4K万", "较4K万"),
        ("较4K万", "较 4K万"),
        ("日本 語", "日本語"),
        ("ひら がな", "ひらがな"),
    ],
)
def test_a_blank_between_unspaced_characters_costs_one_at_text_and_nothing_after(gold, out):
    with switches.set_all(True):
        assert cost(gold, out, "Text") == 1
        assert cost(gold, out, "Cased") == 0
        assert cost(gold, out, "Words") == 0


def test_the_old_reading_with_space_charged_off():
    with switches.set_all(True), switches.pinned(space_charged=False, space_charged_words=False):
        assert cost("理 化", "理化", "Text") == 0
