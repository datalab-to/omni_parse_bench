"""Fold idempotence and length-preserving operation invariants (`reading/fold.py`)."""

import pytest
from support.witness import witness_check

from omni_parse_bench.reading import fold


def test_the_fold_is_idempotent_on_its_cases():
    cases = ["ﬁx “q” – … ½ ① ＡＢＣ • a", "a . . . b ___ c", "é Å ㎏ ʼn", "√ Done ☑ [x]", "·79 3·14 ·", "​­"]
    for s in cases:
        once = fold.fold_gap(s, line_start=True)
        with witness_check(locals()):
            assert fold.fold_gap(once, line_start=True) == once, (s, once)


def test_a_length_changing_operation_outside_the_first_step_is_refused():
    bad = fold.FoldOp("Text->Cased", "bad", str.strip, False, "x")
    with pytest.raises(ValueError):
        old = fold.FOLD
        try:
            fold.FOLD = (*old, bad)
            fold.check()
        finally:
            fold.FOLD = old
