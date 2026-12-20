"""CPU time of a piece of work as the ratio tests of the suite take it: the least of several runs,
with the cyclic garbage
collector off. The scorer's reads are linear in the page (measured: 0.86 to 1.16 us per span, 10k to
320k spans, collector
off), but the collector's passes over the many live objects a read of a large page holds grow faster
than the read, and
a single sample on a loaded host is mostly that: 2n cost 2.9x, 4.3x and 12.5x the n page on the
same unchanged code."""

import gc
import time
from collections.abc import Callable


def least_cpu(
    work: Callable[[], object],
    repeat: int = 3,
    *,
    before: Callable[[], object] | None = None,
    enough: float = 0.0,
    far: float = float("inf"),
) -> float:
    """The least process time of `repeat` runs of `work`, `before()` called (untimed) ahead of each,
    the collector run
    once ahead of each and off during it. A run under `enough` ends the sampling (it is already at
    the floor a ratio
    test uses); a run over `far` ends it too (a read that far over the bound is not timed five times)."""
    best = float("inf")
    was = gc.isenabled()
    try:
        for _ in range(repeat):
            if before is not None:
                before()
            gc.collect()
            gc.disable()
            t0 = time.process_time()
            work()
            took = time.process_time() - t0
            if was:
                gc.enable()
            best = min(best, took)
            if best <= enough or best >= far:
                break
    finally:
        if was:
            gc.enable()
    return best


def interleaved_least_cpu(
    first: Callable[[], object],
    second: Callable[[], object],
    *,
    rounds: int = 9,
    done: Callable[[float, float], bool] = lambda a, b: False,
) -> tuple[float, float]:
    """(least CPU of `first`, least CPU of `second`) over up to `rounds` rounds that run `first`
    then `second` once each,
    the collector off and run once ahead of each. The two are sampled alternately, so a neighbour's
    load that comes and
    goes (a loaded host adds time to a run, never takes it away) lands on both alike: the ratio of
    the least of each is
    the ratio of two works under the same conditions. Sampling ends at the first round after which
    `done(a, b)` holds
    (a ratio already under its bound needs no more samples; one over it in every round is over it)."""
    a = b = float("inf")
    for _ in range(rounds):
        a = min(a, least_cpu(first, repeat=1))
        b = min(b, least_cpu(second, repeat=1))
        if done(a, b):
            break
    return a, b


def reference_seconds() -> float:
    """Time the same fixed scoring workload used by the cost regression ledger."""
    from package.test_found_defects import reference_work

    run = reference_work()
    start = time.process_time()
    verdicts = run()
    elapsed = time.process_time() - start
    assert verdicts[0].result == "pass"
    return elapsed
