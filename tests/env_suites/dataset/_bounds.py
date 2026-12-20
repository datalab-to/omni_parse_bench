"""Bounded per-page/per-item execution with wall-clock budgets and structured timeout reporting."""

from __future__ import annotations

import faulthandler
import math
import signal
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any


class PageTimeoutError(TimeoutError):
    """Raised when a single page or item exceeds its wall-clock cap."""


class RunBudgetExceededError(TimeoutError):
    """Raised when a dataset check exceeds its whole-run wall-clock budget."""


@dataclass
class RunState:
    check: str
    shard: str
    page_id: str = ""
    test_id: str = ""
    started_at: float = 0.0
    done: int = 0
    total: int = 0


def parse_shard(spec: str) -> tuple[int, int]:
    """Parse `i/N` with `0 <= i < N`."""
    parts = spec.split("/")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f"invalid --shard {spec!r}: expected i/N with 0 <= i < N")
    idx, total = int(parts[0]), int(parts[1])
    if total <= 0 or not (0 <= idx < total):
        raise ValueError(f"invalid --shard {spec!r}: expected 0 <= i < N")
    return idx, total


def shard_slice(items: Sequence[Any], spec: str) -> list[Any]:
    """Deterministic `items[i::N]` slice for `--shard i/N`."""
    idx, total = parse_shard(spec)
    return list(items[idx::total])


def run_bounded(
    check: str,
    items: Sequence[Any],
    fn: Callable[[Any, RunState], Sequence[str]],
    *,
    item_id: Callable[[Any], tuple[str, str]],
    item_timeout_s: float,
    deadline: float,
    shard: str,
) -> list[str]:
    """Run `fn(item, state)` over `items` under a per-item timer and shared session deadline."""
    state = RunState(check=check, shard=shard, total=len(items))
    failures: list[str] = []

    def _on_alarm(_signum: int, _frame: Any) -> None:
        elapsed = time.monotonic() - state.started_at
        raise PageTimeoutError(
            f"TIMEOUT check={state.check} page_id={state.page_id} "
            f"test_id={state.test_id or '-'} elapsed={elapsed:.2f}s "
            f"cap={item_timeout_s:.1f}s shard={state.shard} "
            f"progress={state.done}/{state.total}"
        )

    prev_handler = signal.signal(signal.SIGALRM, _on_alarm)
    try:
        for item in items:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                pid, tid = item_id(item)
                raise RunBudgetExceededError(
                    f"BUDGET_EXCEEDED check={state.check} next_page_id={pid} "
                    f"next_test_id={tid or '-'} shard={state.shard} "
                    f"progress={state.done}/{state.total}"
                )
            state.page_id, state.test_id = item_id(item)
            state.started_at = time.monotonic()
            cap = min(item_timeout_s or math.inf, remaining)  # 0: no per-item limit
            if math.isfinite(cap):
                faulthandler.dump_traceback_later(cap + 2.0, exit=False, file=sys.stderr)
                signal.setitimer(signal.ITIMER_REAL, cap)
            try:
                failures.extend(fn(item, state))
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
                faulthandler.cancel_dump_traceback_later()
            state.done += 1
    finally:
        signal.signal(signal.SIGALRM, prev_handler)
    return failures
