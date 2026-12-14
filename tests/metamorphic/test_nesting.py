"""M607: the NESTING law over the sweep corpus: a claim that passes with `exact_case` (the Cased
point) passes without it (the Words point), for every test type that takes `exact_case` on a text
arg. (Text => Cased is chain-level and not reachable through a runner: M540 holds it for verbatim
and blank_field.)"""

import pytest

from metamorphic import sweep_types
from metamorphic.common import HOLDS, relation
from metamorphic.sweep_strings import STRINGS

PAIRS = [(a, b) for (_, a), (_, b) in zip(STRINGS[::2], STRINGS[1::2], strict=False)]
PAIRS = PAIRS + [(b, a) for a, b in PAIRS]
# marks after a case fraction: the corpus has none
EXTRA = [
    ("add 1/4 cup", "add ¼<sup>1</sup> cup"),
    ("¼ cup", "¼[1] cup"),
    ("add 1/2 cup", "add ½<sup>2</sup> cup"),
    ("add ¹/₄ cup", "add ¹/₄<sup>a</sup> cup"),
    ("add 3/4 cup", "add ¾<sup>abcd</sup> cup"),
    ("add 1/4 cup", "add 1/4<sup>1</sup> cup"),
    ("a 1/4 b", "a 1/4 [1] b"),
    ("1/4", "1/4<sup>1</sup>"),
]
PAIRS = PAIRS + EXTRA


def nested(gold: str, out: str) -> dict[str, tuple[bool, bool]]:
    """harness -> (verdict with exact_case, verdict without) for the harnesses that pass with
    exact_case and give a verdict both ways."""
    sweep_types.EXACT = True
    try:
        exact = sweep_types.evaluate_all_types(gold, out)
    finally:
        sweep_types.EXACT = False
    plain = sweep_types.evaluate_all_types(gold, out)
    return {
        k: (exact[k][0], plain[k][0])
        for k in exact
        if k in plain and exact[k][0] is True and plain[k][0] is not None
    }


@pytest.mark.parametrize("gold, out", PAIRS, ids=[f"pair{i}" for i in range(len(PAIRS))])
@relation(
    HOLDS,
    domain=f"{len(PAIRS)} (gold, page) pairs of the sweep corpus (both directions) x 31 harnesses with "
    f"exact_case on the gold's text args",
    pool=None,
)
def test_a_claim_that_passes_at_cased_passes_at_words(gold, out):
    """A claim that passes with `exact_case` (the Cased point: case kept) also passes without it
    (the Words point), whatever the test type: the chain nests, Cased is a stricter reading of Words
    and never a different one. [M607]
    Why it matters for a score: a stricter claim cannot pass where the looser one fails, or the
    case rule would reorder pages instead of ranking them."""
    broken = {k: v for k, v in nested(gold, out).items() if v[1] is False}
    assert not broken, (gold, out, broken)
