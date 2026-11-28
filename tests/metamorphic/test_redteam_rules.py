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
            with switches.set_all(True):
                words = [t.text for t in chain.tokens_of_gold(x) if t.cls == chain.WORD and re.search(r"\d", t.text)]
            for w in words[:1]:
                swapped = x.replace(w, w.swapcase(), 1)
                with switches.set_all(True):  # a letter that makes a unit (`9TH`) is a quantity: its case counts
                    same = [t.cls for t in chain.tokens_of_gold(swapped)] == [t.cls for t in chain.tokens_of_gold(x)]
                if same:
                    assert found(swapped, page_html(x), 0), (x, w)


BRACKETED = [x for x in STRINGS if re.search(r"(?<!\d)\[\d{1,3}\](?!\d)", x) and len(x) < 160]


@relation(HOLDS, domain="claims with a bracket mark (`[12]`, `x[1]`) against the page with its number changed, deleted, or "
                        "added; the loaded strings with a bracket mark, their number changed and the mark deleted in the page")
def test_a_bracket_mark_both_sides_carry_is_compared_and_a_mark_only_the_page_lacks_is_free():
    """A page whose bracket mark has another number than the claim's (`[13]` for `[12]`, `x[2]` for `x[1]`) fails at
    budget 0, at Cased and at Words, only with `marks_compared` on; the page without the mark passes (deleting a mark is
    free), and a page with a mark where the claim has none passes. [M227]
    Why it matters for a score: a reference list or an array index keeps its number: a wrong citation is not a
    transcription of the right one, while a page that drops its footnote marks is still faithful."""
    for gold, html in [("[12] Smith, J. Deep learning.", "[13] Smith, J. Deep learning."), ("x[1] = 5", "x[2] = 5"),
                       ("Smith [12] J. Deep", "Smith [13] J. Deep"), ("[12] Smith", "[12][3] Smith")]:
        for point in (chain.CASED, chain.WORDS):
            assert not found(gold, html, 0, point), (gold, html, point)
            assert found(gold, html, 0, point, marks_compared=False), (gold, html, point)
    for gold, html in [("[12] Smith, J. Deep learning.", "Smith, J. Deep learning."), ("[12] Smith", "[12] Smith"),
                       ("Smith [12] J.", "Smith J."),
                       ("Smith, J. Deep", "[3] Smith, J. Deep"), ("x[1] = 5", "x[1] = 5")]:
        for point in (chain.CASED, chain.WORDS):
            assert found(gold, html, 0, point), (gold, html, point)
    for x in BRACKETED[:80]:
        m = re.search(r"(?<!\d)\[(\d{1,3})\](?!\d)", x)
        other = x[: m.start(1)] + str(int(m[1]) + 1) + x[m.end(1):]
        without = (x[: m.start()] + x[m.end():]).strip()
        if without and found(x, page_html(x), 0):
            assert not found(x, page_html(other), 0), (x, other)
            assert found(x, page_html(without), 0), (x, without)
