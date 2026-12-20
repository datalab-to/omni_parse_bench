"""Gold loader `max_diffs` gate uses `chain.claim_cost` only."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from omni_parse_bench.scorers.unit_tests import tests as T


def _present_spec(text: str, max_diffs: int) -> dict:
    return {
        "id": "t1",
        "test_type": "present",
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": max_diffs}},
        "settings": {},
    }


@given(
    st.sampled_from(
        [
            ("...", 0, True),
            ("...", 2, True),
            ("...", 3, False),
            ("....", 0, False),
            ("abc", 2, True),
            ("abc", 3, False),
            ("42", 0, True),
            ("42", 2, True),
        ]
    )
)
def test_diffs_loader_gate_uses_claim_cost_only(case):
    """`tests._diffs` gates `max_diffs` by `chain.claim_cost` only: a claim with `claim_cost == 0` (`....`)
    or `max_diffs >= claim_cost` is refused, while `max_diffs < claim_cost` (including `'...'` whose
    cost is 3) and digit-protected claims (`claim_cost is None`) load."""
    text, d, ok = case
    if ok:
        assert T.test("p1", _present_spec(text, d)).test_type == "present"
    else:
        with pytest.raises(ValueError):
            T.test("p1", _present_spec(text, d))
