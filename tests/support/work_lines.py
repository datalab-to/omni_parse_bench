"""Work counted in executed Python lines, so a bound holds on a loaded machine (a bound that counts seconds
flakes under shared cores). A test asserts no wall-clock or CPU time; the line count is the bound.

    lines, result = lines_run(lambda: read(page))                 # lines run in omni_parse_bench
    assert_linear_work(lambda n: (lambda: read(make_page(n))), sizes=(1000, 2000), per_unit=40)
"""

import sys
from collections.abc import Callable, Sequence
from typing import Any

_PACKAGE = "/omni_parse_bench/"


def lines_run(fn: Callable[[], Any], *, package: str = _PACKAGE) -> tuple[int, Any]:
    """Run `fn()` and return (the lines executed in frames of the package, its result)."""
    count = 0

    def local(frame, event, arg):
        nonlocal count
        if event == "line":
            count += 1
        return local

    def tracer(frame, event, arg):
        return local if package in frame.f_code.co_filename else None

    previous = sys.gettrace()
    sys.settrace(tracer)
    try:
        result = fn()
    finally:
        sys.settrace(previous)
    return count, result


def assert_linear_work(
    make_run: Callable[[int], Callable[[], Any]],
    sizes: Sequence[int],
    *,
    per_unit: float | None = None,
    ratio: float | None = None,
) -> list[int]:
    """`make_run(n)` returns a zero-argument call over an input of size `n`. Asserts that growing the size
    by a factor f costs at most `ratio * f` times the work (default 1.25 f: linear with slack), and when
    `per_unit` is given, at most `per_unit` per unit of size. Returns the line counts."""
    counts = [lines_run(make_run(n))[0] for n in sizes]
    if per_unit is not None:
        for n, c in zip(sizes, counts, strict=True):
            assert c <= per_unit * n, f"{c} lines for size {n}: over {per_unit} a unit"
    for i in range(1, len(sizes)):
        n0, c0, n1, c1 = sizes[i - 1], counts[i - 1], sizes[i], counts[i]
        limit = (ratio or 1.25) * (n1 / n0) * c0
        assert c1 <= limit, f"work grew {c1 / max(c0, 1):.2f}x for a {n1 / n0:.2f}x input ({c0}->{c1})"
    return counts
