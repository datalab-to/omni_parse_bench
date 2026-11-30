"""Mark law (red team 1128): a wholly deleted gold word pays exactly one blank, and a free Mark-adjacent blank is free only when no
gold word is deleted next to it. The scorer's least budget equals the reference model's cost (SP: a missing gold space costs 1)."""
from __future__ import annotations

import pytest

from omni_parse_bench import chain, switches

import mark_law_model as model

ROWS = [
    ("d d [2] [1] [2] d", "d [2] [1] [2] b d"),
    ("d b b a [3] b [3] [1]", "d b a [3] [3] b a [3] [1]"),
    ("b d [3] d [1] d b [3] a", "a [3] d [1] d b [3] b"),
    ("d d [2] d", "d [2] b d"),
    ("d d [2] [1] d", "d [2] [1] b d"),
]


def _scorer(gold: str, out: str, k: int) -> bool:
    with switches.set_all(True):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), "Words", k)


def _least(gold: str, out: str):
    return next((k for k in range(8) if _scorer(gold, out, k)), None)


@pytest.mark.parametrize("gold,out", ROWS)
def test_the_scorer_budget_is_the_law_cost(gold, out):
    model.GOLD_SPACE_DEL_FREE[0] = False
    try:
        want = model.law_cost(gold, out)
    finally:
        model.GOLD_SPACE_DEL_FREE[0] = True
    assert want is not None
    assert _least(gold, out) == want
