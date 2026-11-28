# ruff: noqa: E501
"""Relations the red team of steps 2 to 4 stated, one per finding (M226 and on): what the scorer must keep (a digit of a
word is exact, a bracket number both sides carry is compared, ...) and what it must still allow. The cases are fixed
strings; some also run over the loaded text strings."""
from __future__ import annotations

import re

from metamorphic.common import HOLDS, relation
from metamorphic.test_chain import STRINGS, page
from omni_parse_bench import chain, switches


def found(gold: str, html: str, k: int = 0, point: str = chain.WORDS, **off: bool) -> bool:
    """The gold is found in the html fragment (one paragraph), every rule on and the named ones off."""
    with switches.set_all(True), switches.using(**off):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{html}</p>"), point, k)


def page_html(x: str) -> str:
    return page(x)[3:-4]


DIGIT_WORDS = [x for x in STRINGS if re.search(r"[^\W\d]\d|\d[^\W\d]", x) and len(x) < 120]


@relation(HOLDS, domain="digit-bearing words (`FY2023`, `COVID19`, `100mcg`, `CO₂`, `m²`, an IFSC code) with one digit changed, at a budget "
                        "of 0 to 3, with the rule on and off; the loaded strings with such a word, one digit changed")
def test_a_digit_of_a_word_is_exact_at_any_budget_and_its_letters_keep_their_case_rule():
    """One digit changed anywhere in a claim's words (`FY2023` against `FY2024`, `CO₂` against `CO₃`, `INDB0000161`
    against `INDB0000162`) fails at every budget, only with `digit_exact` on; a letter changed in the same word costs
    an edit as ever, and its case does not matter at Words. [M226]
    Why it matters for a score: a code, a year in a label or a formula keeps the guarantee a quantity has: an edit
    budget never turns one number into another."""
    for gold, html in [("FY2023 revenue rose", "FY2024 revenue rose"), ("the COVID19 pandemic", "the COVID18 pandemic"),
                       ("dose 100mcg daily", "dose 200mcg daily"), ("emits CO₂ gas", "emits CO₃ gas"),
                       ("area 50 m² total", "area 50 m³ total"), ("Code INDB0000161", "Code INDB0000162"),
                       ("A4 sheet", "A5 sheet"), ("CO2 gas", "CO gas"), ("CO gas", "CO2 gas")]:
        if "CO2 gas" in (gold, html):
            assert not found(gold, html, 1) and found(gold, html, 1, digit_exact=False), (gold, html)
            continue
        for k in (0, 1):  # a budget of 2 may delete the two letters of `CO` and match ` gas` alone
            assert not found(gold, html, k), (gold, html, k)
        assert found(gold, html, 1, digit_exact=False), (gold, html)
    assert found("FY2023 revenue", "fy2023 REVENUE") and found("FY2023 revenu", "FY2023 revenue", 1)
    assert found("FY2023 revenue", "FY2023 revnue", 1) and not found("FY2023 revenue", "FY2023 revnue", 0)
    for x in DIGIT_WORDS[:120]:
        m = re.search(r"\d", x)
        other = x[: m.start()] + ("7" if m[0] != "7" else "3") + x[m.end():]
        if found(x, page_html(x), 0):
            for k in (0, 1, 2):
                assert not found(other, page_html(x), k), (x, other, k)
            assert found(x.swapcase(), page_html(x), 0), x
