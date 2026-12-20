"""The repeat test family: a text or a number appears within `[lo, hi]` times, counted on the chain through
`ops.match` and `ops.count`."""

from typing import NamedTuple

from omni_parse_bench import page
from omni_parse_bench.reading import classes
from omni_parse_bench.scorers.unit_tests import ops
from omni_parse_bench.scorers.unit_tests.schema import Mark, Number, Text, mark


class Repeat(NamedTuple):
    content: Text | Number  # a `Text` is counted as whole words, a `Number` as `present` finds one
    expected_count: int
    max_count: int | None = None  # inclusive upper bound when given; defaults to `expected_count`


def repeat(t: Repeat, v: page.Reading) -> Mark:
    """Count non-overlapping windows where the claim appears at its edit budget (a number: zero)."""
    text = t.content.number if isinstance(t.content, Number) else t.content.text
    k = 0 if isinstance(t.content, Number) else t.content.max_diffs
    point = "folded"
    gold, out = ops.tokens_of_gold(text), v.tokens()
    all_windows = ops.match(gold, out, point, k)
    lo = t.expected_count
    hi = t.expected_count if t.max_count is None else t.max_count
    # the mandatory copies are the ones that use no struck text
    mandatory_windows = [
        w
        for w in all_windows
        if not any(out[i].markup & classes.STRIKE_MARKUP for i in range(w.first, w.last + 1))
    ]
    base = len(ops.non_overlapping(mandatory_windows))
    if ops.count(gold, out, point, lo, hi, k=k, mandatory=base):
        return True, ""
    found = len(ops.non_overlapping(all_windows))
    want = f"{lo}x" if lo == hi else f"{lo}..{hi}x"
    return mark(False, f"{text[:50]!r} appears {found}x, not {want}")
