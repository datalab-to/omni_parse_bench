"""A leader run is layout: its last character is not a sign or a decimal point. `-----5` is a leader and a
5 (not a leader and `-5`), `.....5` a leader and a 5 (not `.5`); a run too short to be a leader keeps its
sign or point (probe text-glued-dash)."""

import pytest

from omni_parse_bench import chain


def holds(gold: str, out: str, point: str) -> bool:
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    return chain.match(g, o, point, 0)


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize(
    "out",
    ["Revenue -----5", "Revenue ----5", "Revenue ---5", "Revenue ————5", "Revenue .....5",
     "Revenue ....5"],
)
def test_a_glued_leader_run_ends_before_the_number(out, point):
    assert holds("Revenue 5", out, point)


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_the_last_dash_of_a_leader_run_is_no_sign(point):
    assert not holds("Revenue -5", "Revenue -----5", point)
    assert not holds("Revenue .5", "Revenue .....5", point)
    assert holds("Revenue 5", "Revenue -----5", point)


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_short_run_keeps_its_sign_or_point(point):
    assert holds("Revenue -5", "Revenue -5", point)
    assert not holds("Revenue 5", "Revenue -5", point)
    assert not holds("Revenue 5", "Revenue --5", point)
    assert not holds("Revenue 5", "Revenue ...5", point)
    assert holds("Revenue .5", "Revenue .5", point)
    assert not holds("Revenue 5", "Revenue .5", point)
