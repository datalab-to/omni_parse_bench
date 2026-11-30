"""The plus-minus role grid, frozen from the executable reference (spec-ref `claims.py`, 1117 15:20). Source tags:
H = Hunter / Gate 1 / signed spec row, A = agent row (redteam suite, 1128). Gold is read against the page at k0..k3 at Words."""

import pytest

from omni_parse_bench import chain, switches


def _hit(gold, page, point="Words", k=0):
    with switches.set_all(True):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{page}</p>"), getattr(chain, point.upper()), k)


EQUAL_K0 = [  # (gold, page, source): binary plus-minus between Numbers: the blanks are typographic (02:10, 02:25)
    ("34.8±2.6", "34.8 ± 2.6", "H"), ("34.8 ± 2.6", "34.8±2.6", "H"),
    ("mean 4.81±0.26 SD", "mean 4.81 ± 0.26 SD", "A"), ("3∓1", "3 ∓ 1", "A"),
    ("34.8± 2.6", "34.8±2.6", "H"), ("34.8±2.6", "34.8± 2.6", "H"),
]
UNEQUAL_EVERY_K = [  # operator versus Sign (SS2)
    ("34.8±2.6", "34.8 ±2.6", "H"), ("34.8 ±2.6", "34.8±2.6", "H"), ("3∓1", "3 ∓1", "H"),
]
K1 = [("; ± 3", "; ±3", "H"), ("; ±3", "; ± 3", "H"), ("±5", "± 5", "H")]
BARE = [  # gold 5.88: 14:45/14:50 and the oracle
    ("x ± 5.88 y", True), ("x ± 5.88", True), ("98.06 ± 5.88", True), ("107.87 ± 5.88 N", True), ("a ± b 5.88", True),
    ("98.06 ±5.88 N", False), ("98.06±5.88", False), ("x ±5.88 y", False), ("± 5.88", False), ("; ± 5.88", False),
    ("98.06 +5.88 N", True), ("98.06 -5.88 N", True),
]


@pytest.mark.parametrize("gold, page, src", EQUAL_K0)
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_binary_plus_minus_blanks_are_typographic(gold, page, src, point):
    # Words and Cased free (k0); Text pays the blank: 2 for both blanks, 1 for the one-sided pair (02:10, 02:25)
    one_sided = "\u00b1 " in gold + page and not (" \u00b1" in gold + page)
    assert _hit(gold, page, point, 0 if point != "Text" else (1 if one_sided else 2))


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
