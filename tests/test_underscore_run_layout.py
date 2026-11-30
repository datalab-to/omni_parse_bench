"""1117 11:50(5)/12:10 D: a page's run of 3+ underscores (a blank field) with no gold counterpart is layout: free from Cased on, 1 at Text, like a leader; two underscores are content
(10:32: 'a b' ~ 'a __ b' costs 2). space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def least(gold, out, point, top=4):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    if point == "Text":
        return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)
    return 0 if chain.match(g, o, point, 0) else None


@pytest.mark.parametrize("gold, out", [("because .", "because _____."), ("a b", "a _____ b"), ("a b", "a ___ b")])
def test_a_run_of_three_or_more_is_layout(gold, out):
    assert least(gold, out, "Cased") == 0 and least(gold, out, "Words") == 0 and least(gold, out, "Text") == 1


