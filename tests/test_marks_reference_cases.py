"""The Mark law cases of the spec reference (test_marks_c.py, v1.5m-C / v1.5n-S1), run against the scorer."""
from __future__ import annotations

import pytest

from omni_parse_bench import chain, switches


def P(g: str, o: str, k: int) -> bool:
    with switches.set_all(True):
        return chain.match(chain.tokens_of_gold(g), chain.tokens_of_output(f"<p>{o}</p>"), "Words", k)


def cost(g: str, o: str, top: int = 10):
    return next((k for k in range(top) if P(g, o, k)), None)


MOVES = [
    ("a b [1] c d", "a b c [1] d"),
    ("x a [1] a y", "x a a [1] y"),
    ("a [1] a", "a a [1]"),
    ("the cat [1] sat on", "the cat sat [1] on"),
    ("alpha [1] beta gamma", "alpha beta [1] gamma"),
    ("alpha [1] beta", "[1] beta"),
    ("a b [1]", "a [1] b"),
    ("c c [3] b [3]", "c [3] c b [3]"),
    ("a a [2] c a a [2] d", "a [2] c a [2] a d"),
]


@pytest.mark.parametrize(("g", "o"), MOVES)
def test_moves_fail_at_every_budget(g, o):
    assert cost(g, o, 13) is None


@pytest.mark.parametrize(
    ("g", "o", "want"),
    [
        ("[2] c b [3] c", "[2] c b b b [3] c", 2),
        ("b a d [2] [3] a a a d", "b a d b [2] [3] d a a a d", 2),
        ("a [1] b", "a x [1] y b", 2),
        ("d c c b [2] [2] [2] b", "d c c b b b [2] [2] [2] b", 2),
        # SP (1117 03:45): deleting the word a also costs its gold space (W4)
        ("a b [1] c d", "b [1] c d", 2),
        ("alpha [1] beta", "alpha gamma [1] beta", 4),
        ("alpha [1] beta", "alpha [1] gamma beta", 4),
        ("cat [1] dog", "dog [1] cat", 6),
    ],
)
def test_paid_claims_pass_at_their_cost(g, o, want):
    assert cost(g, o) == want
