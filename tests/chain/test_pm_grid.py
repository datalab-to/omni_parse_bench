"""The plus-minus role grid, frozen from the executable reference (spec-ref `claims.py`). Source
tags: H = hand-written / Gate 1 / signed spec row, A = agent row (adversarial suite). Gold is read against the
page at k0..k3 at Words."""

import pytest

from omni_parse_bench import chain


def _hit(gold, page, point="Words", k=0):
    return chain.match(
        chain.tokens_of_gold(gold),
        chain.tokens_of_output(f"<p>{page}</p>"),
        getattr(chain, point.upper()),
        k,
    )


# (gold, page, source): binary plus-minus between Numbers: the blanks are typographic
EQUAL_K0 = [
    ("34.8±2.6", "34.8 ± 2.6", "H"), ("34.8 ± 2.6", "34.8±2.6", "H"),
    ("mean 4.81±0.26 SD", "mean 4.81 ± 0.26 SD", "A"), ("3∓1", "3 ∓ 1", "A"),
    ("34.8± 2.6", "34.8±2.6", "H"), ("34.8±2.6", "34.8± 2.6", "H"),
]
UNEQUAL_EVERY_K = [  # operator versus Sign (SS2); a ± after a number is the operator however it is spaced (N1)
    ("3∓1", "3 ∓1", "H"),
]
PM_BLANKS_FREE = [("34.8±2.6", "34.8 ±2.6"), ("34.8 ±2.6", "34.8±2.6"), ("34.8 ±2.6", "34.8 ± 2.6")]
K1 = [("; ± 3", "; ±3", "H"), ("; ±3", "; ± 3", "H"), ("±5", "± 5", "H")]
BARE = [  # gold 5.88: as the oracle reads it
    ("x ± 5.88 y", True),
    ("x ± 5.88", True),
    ("98.06 ± 5.88", True),
    ("107.87 ± 5.88 N", True),
    ("a ± b 5.88", True),
    ("98.06 ±5.88 N", False),
    ("98.06±5.88", False),
    ("x ±5.88 y", False),
    ("± 5.88", False),
    ("; ± 5.88", False),
]


@pytest.mark.parametrize("gold, page, src", EQUAL_K0)
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_binary_plus_minus_blanks_are_typographic(gold, page, src, point):
    # Words and Cased free (k0); Text pays the blank: 2 for both blanks, 1 for the one-sided pair
    one_sided = "\u00b1 " in gold + page and " \u00b1" not in gold + page
    assert _hit(gold, page, point, 0 if point != "Text" else (1 if one_sided else 2))


@pytest.mark.parametrize("gold, page", PM_BLANKS_FREE)
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_plus_minus_glued_to_its_figure_after_a_number_is_the_operator(gold, page, point):
    # law N1: the blank before a glued `±` after a number is typography, as with no blank
    assert _hit(gold, page, point, 0)


@pytest.mark.parametrize("gold, page, src", UNEQUAL_EVERY_K)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_operator_and_sign_differ_at_every_budget(gold, page, src, k):
    assert not _hit(gold, page, "Words", k)


@pytest.mark.parametrize("gold, page, src", K1)
def test_sign_blank_costs_one(gold, page, src):
    assert not _hit(gold, page, "Words", 0)
    assert _hit(gold, page, "Words", 1)


@pytest.mark.parametrize("page, expect", BARE)
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_bare_number_after_plus_minus(page, expect, point):
    assert _hit("5.88", page, point) is expect


# Oracle: the Sign token stays after a Number and a blank; gold -2.6 reads the page's -2.6 as written
SIGN_AFTER_NUMBER = [
    ("-2.6", "34.8 -2.6 y", "H"),
    ("−2.6", "34.8 -2.6 y", "A"),
    ("-2.6", "6% −2.6 y", "A"),
    ("+2.6", "34.8 +2.6 y", "A"),
    ("-2.6", "mean 4.81 -2.6 y", "A"),
]
# KNOWN DEVIATION (fallback): bare 5.88 in '98.06 +5.88 N', '98.06 -5.88 N', '98.06 \u22125.88' stays
# hidden (one signed Number)
BARE_BINARY = [("x -5.88 y", False), ("2024 -$ 290 tax", False), ("Q3 -5 y", False)]


@pytest.mark.parametrize("gold, page, src", SIGN_AFTER_NUMBER)
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_sign_token_stays_after_a_number(gold, page, src, point):
    assert _hit(gold, page, point)


@pytest.mark.parametrize("page, expect", BARE_BINARY)
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_bare_number_after_a_binary_sign(page, expect, point):
    gold = "290" if "290" in page else ("3" if page == "5 -3" else ("5" if page.startswith("Q3") else "5.88"))
    assert _hit(gold, page, point) is expect


MATH_SELF = ["5 \\[-10\\]", "x \\[-10\\]", "5 $-10$", "5 \\(-10\\)"]
MATH_SELF_GLUED = ["5\\[-0\\]", "5$-0$"]


@pytest.mark.parametrize("text", MATH_SELF)
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_math_span_with_a_minus_matches_itself_after_a_number(text, point):
    # a '-' inside a math span is never the binary sign of a Number outside it
    assert _hit(text, text, point)


@pytest.mark.parametrize("text", MATH_SELF_GLUED)
def test_glued_number_before_a_math_minus_matches_itself(text):
    assert _hit(text, text, "Words")
