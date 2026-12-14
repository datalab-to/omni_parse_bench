"""Splitting a slow loop over a real pool across pods."""

import os


def pool_shard(items):
    """The slice of a real pool this process checks: all of it, or with OPB_POOL_SHARD=i/N the items at
    positions i, i+N, i+2N, ... of the pool in its own order (the manifest's). N pods then split a slow
    loop over the dataset: the same total work, every item checked by exactly one pod. A check that
    asserts totals over the whole pool asserts them only when `sharded()` is false."""
    part = os.environ.get("OPB_POOL_SHARD")
    if not part:
        return list(items)
    i, n = (int(x) for x in part.split("/"))
    assert 0 <= i < n, f"OPB_POOL_SHARD={part!r}: want i/N with 0 <= i < N"
    return list(items)[i::n]


def sharded() -> bool:
    return bool(os.environ.get("OPB_POOL_SHARD"))
