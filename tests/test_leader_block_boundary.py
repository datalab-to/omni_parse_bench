"""A leader run is read where its line ends: a number that starts the next block is not on the run's line
(`$5.00 ...` then a paragraph `1,000` is a three-dot ellipsis, content, as `$5.00 ...` alone is;
spec_decisions_v15.md:467, 09:25: a leader is before a number on the same line)."""

import pytest

from metamorphic.common import passes


from omni_parse_bench.scorers.unit_tests import text_claims
def holds(text: str, html: str) -> bool:
    return passes(text_claims.Present(text_claims.Text(text, 0)), html)


@pytest.mark.parametrize("next_block", ["1,000", "12", "$5", "3.5%", "abc"])
@pytest.mark.parametrize("run", ["...", "…"])
def test_a_run_before_a_block_that_starts_with_a_number_is_content(run, next_block):
    assert holds(f"$5.00 {run}", f"<p>$5.00 {run}</p>")
    assert holds(f"$5.00 {run}", f"<p>$5.00 {run}</p><p>{next_block}</p>")
    assert holds(f"$5.00 {run}", f"<p>{next_block}</p><p>$5.00 {run}</p>")


def test_a_run_before_a_number_on_its_own_line_is_still_a_leader():
    assert holds("Total 12", "<p>Total ........ 12</p>")
