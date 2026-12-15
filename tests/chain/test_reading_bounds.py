"""The optional readings of a page (struck text, combs, footnote marks) cost a bounded amount: a
page built to hold
the feature at every word is read in time that grows linearly with its size (twice the text, at most
2.8 times the
CPU time) and stays under an absolute CPU bound at the 200 000-character text cap
(docs/scoring/reader.md, "Two
readings"). CPU time of the process, not wall time: a loaded machine does not move it."""

import gc
import time

import pytest

from omni_parse_bench import chain

SIZE = 100_000  # the page, and twice it: the text cap of a claim is 200 000 characters
GROWTH = 2.8  # twice the text, at most this times the CPU time
CPU_SECONDS = 20.0  # the page at the cap


def _page(unit: str, chars: int) -> str:
    return "<p>" + unit * (chars // len(unit)) + "Smith and Jones</p>"


def _cpu(page: str) -> float:
    """The best of five cold reads (the reader's cache emptied and the garbage collected before each), in CPU
    seconds: the least a read takes, with the noise of other work taken out."""
    best = float("inf")
    for _ in range(5):
        chain.readings._read_output.cache_clear()
        gc.collect()
        # (the collector's passes over a large heap grow faster than the read: not the read's cost)
        gc.disable()
        try:
            start = time.process_time()
            out = chain.tokens_of_output(page)
            chain.unstruck(out)
            took = time.process_time() - start
        finally:
            gc.enable()
        assert len(out.alts or ()) <= chain.MAX_READINGS
        best = min(best, took)
    return best


@pytest.mark.parametrize(
    "unit",
    [
        "w <s>x</s> ",
        "w <del>one two three four five</del> ",  # struck
        "A B ",
        "1 2 3 4 5 6 7 8 9 | ",
        "w 1 2 <s>x</s> ",  # combs
        "A<sup>12</sup> ",
        "w <sup>abcd</sup> x [1234] ",
        "a\u00b2\u00b3 <s>x</s> 1 2 ",  # marks
    ],
)
def test_a_page_of_optional_readings_at_every_word_costs_linear_cpu_time(unit):
    _cpu(_page(unit, SIZE // 5))  # the first read pays for the imports and the compiled patterns
    small, large = _cpu(_page(unit, SIZE)), _cpu(_page(unit, 2 * SIZE))
    assert large <= GROWTH * small, (small, large)
    assert large <= CPU_SECONDS, large
