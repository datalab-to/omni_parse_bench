"""Shared bounded runner for dataset-mode metamorphic_real checks."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from omni_parse_bench import work

from .._bounds import RunState, run_bounded


def run_meta(
    dataset_ctx,
    check: str,
    items: Sequence[Any],
    fn: Callable[[Any, RunState], Sequence[str]],
    *,
    item_id: Callable[[Any], tuple[str, str]] | None = None,
) -> list[str]:
    """Run a metamorphic check over `items` under per-item timeout, run budget, and work enforcement."""
    if item_id is None:
        item_id = lambda item: (getattr(item, "page_id", "-"), getattr(item, "id", str(item)[:40]))
    with work.enforcing(True):
        return run_bounded(
            f"meta:{check}",
            items,
            fn,
            item_id=item_id,
            item_timeout_s=dataset_ctx.page_timeout,
            deadline=dataset_ctx.deadline,
            shard=dataset_ctx.shard,
        )
