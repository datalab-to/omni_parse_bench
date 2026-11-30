"""1117 09:25: a leader is 4 or more dots, and a leader run does not cross a newline: `funny ...` then `...` on the next source line is two
runs of 3 dots, content (real row docparsing_images_c45454cc_p1_panelq_1). A run that stays on one line is unchanged. The oracle passes
the first four rows at every point at k0 and fails the last. space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("a ...", "a ...\n..."),
        ("Character: quiet, funny ...", "Character: quiet, funny ...\n..."),
        ("x f ...", "x f ...\n...."),
        ("x funny ...", "x funny ...\n..."),
    ],
)
def test_a_leader_run_stops_at_the_newline(gold, out, point):
    assert at(gold, out, point)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_run_on_one_line_is_still_a_leader(point):
    assert not at("x funny ...", "x funny ... ...", point)
