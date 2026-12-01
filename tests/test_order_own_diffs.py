"""An `order` test whose two args carry different `max_diffs`: refused as at 1.9.0 (its args share
`max_diffs`), or, with `order_own_diffs` on, loaded with a budget of its own for each arg (1117 decision,
spec_decisions_v15.md 12:30)."""
import pytest

from omni_parse_bench import switches, vocab
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import tests as T


def load(before_md: int, after_md: int):
    t = {"id": "t",
        "test_type": "order",
        "output_type": vocab.READS["order"],
        "derivation": vocab.DERIVATIONS[0],
        "tags": [],
         "args": {
             "before": {"text": "abc", "max_diffs": before_md},
             "after": {"text": "abc", "max_diffs": after_md},
         },
         "settings": {}}
    return T.test("page", t)


def test_with_the_switch_off_an_order_test_whose_args_differ_in_max_diffs_is_refused():
    with switches.pinned(order_own_diffs=False), pytest.raises(ValueError, match="share max_diffs"):
        load(1, 0)


def test_with_the_switch_off_an_order_test_whose_args_agree_loads_with_one_budget():
    with switches.pinned(order_own_diffs=False):
        assert load(1, 1).params == R.Order("abc", "abc", 1)


def test_with_the_switch_on_each_arg_of_an_order_test_keeps_its_own_max_diffs():
    with switches.pinned(order_own_diffs=True):
        assert load(1, 0).params == R.Order("abc", "abc", 1, 0)
        assert load(0, 0).params == R.Order("abc", "abc", 0)


def test_the_switch_is_off_by_default_and_in_all(monkeypatch):
    # restated for the final switch set: the claim is about the DEFAULT configuration, so the environment's
    # own `OPB_SWITCHES` (the all-on CI run sets `all`) must not decide it
    monkeypatch.delenv("OPB_SWITCHES", raising=False)
    assert not switches.DEFAULT_ON and not switches.on("order_own_diffs")
    with switches.set_all(True):
        assert switches.on("order_own_diffs")
