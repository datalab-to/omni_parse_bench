"""An `order` test whose two args carry different `max_diffs` loads with a budget of its own for each arg
(see docs/scoring/order.md)."""

from omni_parse_bench import vocab
from omni_parse_bench.scorers.unit_tests import text_claims
from omni_parse_bench.scorers.unit_tests import tests as T


def load(before_md: int, after_md: int):
    t = {
        "id": "t",
        "test_type": "order",
        "output_type": vocab.READS["order"],
        "derivation": vocab.DERIVATIONS[0],
        "tags": [],
        "args": {
            "before": {"text": "abc", "max_diffs": before_md},
            "after": {"text": "abc", "max_diffs": after_md},
        },
        "settings": {},
    }
    return T.test("page", t)


def test_each_arg_of_an_order_test_keeps_its_own_max_diffs():
    assert load(1, 0).params == text_claims.Order("abc", "abc", 1, 0)
    assert load(0, 0).params == text_claims.Order("abc", "abc", 0)
