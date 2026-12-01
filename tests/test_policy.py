"""The named policy value (`omni_parse_bench/chain/policy.py`): the rules in force, immutable and hashable."""

import dataclasses

import pytest

from omni_parse_bench import chain
from omni_parse_bench.chain import policy


def test_policy_is_immutable_hashable_and_equals_the_rules_in_force():
    p = policy.current()
    assert isinstance(p.rules, frozenset)
    assert p.rules == chain.rules_now()
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.rules = frozenset()  # type: ignore[misc]
    assert hash(p) == hash(policy.Policy(chain.rules_now()))
    assert policy.current().rules == frozenset(chain.CHAIN_RULES)
    assert policy.current().rules == chain.rules_now()
