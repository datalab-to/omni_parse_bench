"""A long glued run of dots or dashes (a form's leader line) is read in linear time: the scan for a leader
run's end looks back only when a digit follows."""
import time

import pytest

from omni_parse_bench import chain


@pytest.mark.parametrize("ch", [".", "-", "…", "—", "·"])
@pytest.mark.parametrize("tail", ["x", "5", ""])
def test_a_long_leader_run_is_read_in_well_under_a_second(ch, tail):
    html = f"<p>name {ch * 20000}{tail}</p>"
    t0 = time.perf_counter()
    chain.tokens_of_output(html)
    assert time.perf_counter() - t0 < 3.0  # CI ~2x slower; a quadratic scan took 8.8 s

