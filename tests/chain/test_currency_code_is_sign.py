"""An ISO 4217 code is a currency sign too, a sign beside it as for a symbol: one string
gets one verdict with `$`, `€`, `£` or the code `USD`, `EUR`, `GBP` in its place, at every point and budget,
whatever the blank beside the currency does (space charge: a blank beside a symbol is typography)."""

import pytest

from omni_parse_bench import chain

PAIRS = [
    ("100 C.5", "100C.5"),
    ("100 C .5", "100C .5"),
    ("100C.5", "100 C.5"),
    ("100C .5", "100 C .5"),
    ("1 C -5", "1C-5"),
    ("1 C-5", "1C -5"),
    ("1C-5", "1 C -5"),
    ("1C -5", "1 C-5"),
    ("12 C 13", "12C 13"),
    ("12 C 13", "12C13"),
    ("100 C 12", "100C12"),
    ("12 C13", "12 C 13"),
]
CURRENCIES = [("$", "USD"), ("€", "EUR"), ("£", "GBP")]


def verdict(gold: str, out: str, point: str, k: int) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


@pytest.mark.parametrize("sym, code", CURRENCIES)
@pytest.mark.parametrize("gold, out", PAIRS)
def test_a_code_has_the_verdict_of_the_sign(gold, out, sym, code):
    # Option A2 (no ISO currency-code rule): USD/EUR/GBP are ordinary 3-letter runs (same verdict as `ABC`),
    # while Unicode Sc symbols (`$`, `€`, `£`) agree with each other.
    for point, ks in (("Text", (0, 1, 2)), ("Cased", (0,)), ("Words", (0, 1, 2))):
        for k in ks:
            by_code = verdict(gold.replace("C", code), out.replace("C", code), point, k)
            by_plain = verdict(gold.replace("C", "ABC"), out.replace("C", "ABC"), point, k)
            assert by_code == by_plain, (gold, out, code, point, k)
            by_sym = verdict(gold.replace("C", sym), out.replace("C", sym), point, k)
            by_dollar = verdict(gold.replace("C", "$"), out.replace("C", "$"), point, k)
            assert by_sym == by_dollar, (gold, out, sym, point, k)
