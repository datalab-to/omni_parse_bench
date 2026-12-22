"""Deterministic work counters for the reader and the chain search.

Verdicts never depend on time or on these counts. The counters record how much work a read or a search did,
in units that do not change between machines, so a test can assert that the worst inputs stay linear and a
page that goes over `BOUNDS` is a breach: the test suite enforces the bounds (`enforcing(True)`, a breach
raises), and at scoring time a breach leaves the verdict as computed and is listed in `BREACHES`, for the
result to carry as its `bounded` reason.
"""

from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar


class WorkBoundExceeded(RuntimeError):
    """Raised when a reader or search operation exceeds its deterministic work bound."""


_ENFORCE: ContextVar[bool] = ContextVar("opb_enforce_work", default=False)
COUNTS: Counter[str] = Counter()
# the breaches since the page's scoring began (`compare` reads and clears it)
BREACHES: list[str] = []

# fixed per-call bounds: the reader may do this much per input character, the search this much per cell pair
BOUNDS = {
    "diff_cells_per_char": 100,  # difflib cells (len x len of each aligned piece) per character read
    "diff_cells_floor": 4_000_000,
    "emit_runs_per_char": 50,
    "emit_runs_floor": 1000,  # markup runs visited per character read
    "states_per_cell_pair": 16,  # search states per (gold cells + 1) x (output cells + 1)
}


@contextmanager
def enforcing(enabled: bool = True):
    """Enable or disable raising `WorkBoundExceeded` on a work-bound breach in this context."""
    token = _ENFORCE.set(enabled)
    try:
        yield
    finally:
        _ENFORCE.reset(token)


def is_enforcing() -> bool:
    """Whether `WorkBoundExceeded` is currently enforced (raised) in this context."""
    return _ENFORCE.get()


def breach(msg: str) -> None:
    """A work bound was exceeded: raised where the bounds are enforced (the test suite), else listed."""
    if _ENFORCE.get():
        raise WorkBoundExceeded(msg)
    if not any(b.split(":")[0] == msg.split(":")[0] for b in BREACHES):  # one of each kind is listed
        BREACHES.append(msg)


def add(name: str, n: int = 1) -> None:
    COUNTS[name] += n


def reset() -> None:
    COUNTS.clear()


def snapshot() -> dict[str, int]:
    return dict(COUNTS)


def check_read(chars: int, before: dict[str, int]) -> list[str]:
    """Record a read that went over the reader bounds; returns the names that did."""
    d = {k: COUNTS[k] - before.get(k, 0) for k in ("diff_cells", "emit_runs")}
    over = []
    if d["diff_cells"] > BOUNDS["diff_cells_floor"] + BOUNDS["diff_cells_per_char"] * chars:
        over.append("diff_cells")
    if d["emit_runs"] > BOUNDS["emit_runs_per_char"] * chars + BOUNDS["emit_runs_floor"]:
        over.append("emit_runs")
    for k in over:
        breach(f"reader work over its bound: {k}={d[k]} for {chars} characters")
    return over


def check_search(m: int, n: int, states: int) -> bool:
    """Record a search that went over its bound."""
    bound = BOUNDS["states_per_cell_pair"] * (m + 1) * (n + 1)
    if states > bound:
        breach(f"search work over its bound: {states} states for {m} x {n} cells")
        return True
    return False
