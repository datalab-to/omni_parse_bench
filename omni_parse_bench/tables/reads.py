"""Table grid queries: heading walks, column/row label runs, and section-row lookups on a `Table`.

Single-table caches are scoped per context via `page_run`.
"""

import contextlib
import contextvars
from collections.abc import Callable

from omni_parse_bench.reading import fold
from omni_parse_bench.tables.grid import Cell, Direction, Table


@contextlib.contextmanager
def page_run():
    """Scope single-table read caches to a single page."""
    token = _STATE.set(_ReadState())
    try:
        yield
    finally:
        _STATE.reset(token)


def heading(table: Table, cell: Cell, direction: Direction) -> frozenset[Cell]:
    """Heading cells reached walking from `cell` in `direction`, or edge cells if none.

    The walk stays within `cell`'s rows (`left`/`right`) or columns (`up`), skipping empty headings.
    """
    hstate = _state().headings
    if hstate["table"] is not table:
        hstate.update(table=table, cache={})
    cache = hstate["cache"]
    key = (direction, cell)
    if key in cache:
        return cache[key]
    step = getattr(table, direction)
    lane = 1 if direction == "up" else 0
    mine = set(table.covers[cell][lane])
    seen, todo, headings, ends = set(), {cell}, set(), set()
    while todo:
        c = todo.pop()
        seen.add(c)
        if c != cell and c in table.headings and table.text.get(c, "").strip():
            headings.add(c)
        if nxt := {n for n in step.get(c, ()) if mine & set(table.covers[n][lane])} - seen:
            todo |= nxt
        else:
            ends.add(c)
    res = frozenset((headings or ends) - {cell})
    cache[key] = res
    return res


def above(table: Table, cell: Cell, cols: tuple[int, ...] | None = None) -> list[Cell]:
    """Cells over `cell`'s columns (or `cols`), top to bottom, resolving empty slots via section labels or
    the nearest filled cell to the left."""
    rows, own = table.covers[cell]
    cols = own if cols is None else cols
    top = min(rows)
    run = _state().above.get(table, cols)
    while len(run.counts) <= top:
        run.extend(table)
    return run.out[: run.counts[top]]


def above_all(table: Table, cell: Cell) -> list[Cell]:
    """Cells over every column `cell` covers, top to bottom."""
    cols = table.covers[cell][1]
    first = above(table, cell, cols[:1])
    rest = [set(above(table, cell, cols[i : i + 1])) for i in range(1, len(cols))]
    return [x for x in first if all(x in r for r in rest)]


def beside(table: Table, cell: Cell) -> list[Cell]:
    """Cells left of `cell` in its rows, left to right, resolving empty slots via the nearest filled cell
    above (stopping at headings)."""
    rows, cols = table.covers[cell]
    run = _state().beside.get(table, rows)
    left = min(cols)
    while len(run.counts) <= left:
        run.extend(table)
    return run.out[: run.counts[left]]


def beside_spanning(table: Table, cell: Cell) -> list[Cell]:
    """Multi-row cells of `beside(table, cell)` (row groups), incrementally cached per row tuple."""
    rows, cols = table.covers[cell]
    run = _state().beside.get(table, rows)
    left = min(cols)
    while len(run.counts) <= left:
        run.extend(table)
    n = run.counts[left]
    while run.checked < n:
        x = run.out[run.checked]
        if len(table.covers[x][0]) > 1:
            run.spanning.append(x)
        run.checked += 1
        run.spanning_counts.append(len(run.spanning))
    return run.spanning[: run.spanning_counts[n - 1]] if n else []


def section(
    table: Table,
    cell: Cell,
    repeated: Callable[[str], bool] | None = None,
    key=None,
) -> list[str]:
    """Labels of the nearest consecutive section rows above `cell`, top to bottom (blank spacer rows do not
    end a run)."""
    if key is None and repeated is None:
        key = "plain"
    top = min(table.covers[cell][0])
    run: list[str] = []
    for r in range(top - 1, -1, -1):
        label, has_text = _row(table, r, repeated, key)
        if label is None:
            if run and has_text:
                break
            continue
        run.append(table.text[label])
    run.reverse()
    return run


def own_label(table: Table, r: int) -> Cell | None:
    """Section label of row `r` read only from cells starting in `r` (excluding rowspan-carried cells)."""
    width = len(table.grid[0]) if table.grid else 0
    own = sorted({x for x in table.grid[r] if x is not None and x[0] == r}, key=lambda x: x[1])
    if not own:
        return None
    if len(own) == 1:
        cols = table.covers[own[0]][1]
        # Under WHATWG placement a colspan overlapping a carried rowspan stops at the carried cell,
        # so reaching the last column means every slot to its right is occupied by a carried cell.
        reaches = all(table.grid[r][c] is not None for c in range(max(cols) + 1, width))
        return (
            own[0] if (cols[0] == 0 or (len(cols) > 1 and reaches)) and table.text[own[0]].strip() else None
        )
    full = [x for x in own if table.text[x].strip()]
    return own[0] if len(full) == 1 and full[0] == own[0] else None


def repeated_label(table: Table, r: int, wanted: Callable[[str], bool]) -> Cell | None:
    """First cell of row `r` when every slot starts in `r`, spans one row, folds to one non-empty string,
    and satisfies `wanted`."""
    row = table.grid[r]
    if len(row) < 2 or any(x is None or x[0] != r or len(table.covers[x][0]) > 1 for x in row):
        return None
    folded = {fold.fold(table.text[x]) for x in row}
    return row[0] if len(folded) == 1 and "" not in folded and wanted(table.text[row[0]]) else None


# --------------------------------------------------------------------------------- per-context cache state


class _ReadState:
    __slots__ = ("headings", "above", "beside", "rows")

    def __init__(self) -> None:
        self.headings: dict = {"table": None, "cache": {}}
        self.above = _RunCache(_AboveRun)
        self.beside = _RunCache(_BesideRun)
        self.rows: dict = {"table": None, "rows": {}}


_STATE: contextvars.ContextVar[_ReadState | None] = contextvars.ContextVar("table_read_state", default=None)


def _state() -> _ReadState:
    st = _STATE.get()
    if st is None:
        st = _ReadState()
        _STATE.set(st)
    return st


# ----------------------------------------------------------------------------------- column and row runs


class _RunCache:
    """Per-key run cache for the table last read (`_AboveRun` by cols, `_BesideRun` by rows)."""

    def __init__(self, factory) -> None:
        self.factory = factory
        self.table: Table | None = None
        self.runs: dict[tuple[int, ...], object] = {}

    def get(self, table: Table, key: tuple[int, ...]):
        if self.table is not table:
            self.table, self.runs = table, {}
        run = self.runs.get(key)
        if run is None:
            run = self.runs[key] = self.factory(tuple(key))
        return run


class _AboveRun:
    """Cells over a column tuple accumulated row by row; `counts[r]` is the prefix covering rows `0..r-1`."""

    def __init__(self, cols: tuple[int, ...]) -> None:
        self.cols = cols
        self.out: list[Cell] = []
        self.seen: set[Cell] = set()
        self.counts = [0]

    def extend(self, table: Table) -> None:
        r = len(self.counts) - 1
        labels = table.labels
        for c in self.cols:
            x = table.grid[r][c]
            if _empty(table, x):
                x = labels[r] if r in labels else _filled(table, ((r, j) for j in range(c - 1, -1, -1)))
            if x is not None and x not in self.seen:
                self.seen.add(x)
                self.out.append(x)
        self.counts.append(len(self.out))


class _BesideRun:
    """Cells left of a column accumulated column by column; `counts[c]` covers columns `0..c-1`."""

    def __init__(self, rows: tuple[int, ...]) -> None:
        self.rows = rows
        self.out: list[Cell] = []
        self.seen: set[Cell] = set()
        self.counts = [0]
        self.spanning: list[Cell] = []
        self.spanning_counts: list[int] = []
        self.checked = 0

    def extend(self, table: Table) -> None:
        c = len(self.counts) - 1
        for r in self.rows:
            x = table.grid[r][c]
            if _empty(table, x):
                x = _filled(table, ((i, c) for i in range(r - 1, -1, -1)), stop=table.headings)
            if x is not None and x not in self.seen:
                self.seen.add(x)
                self.out.append(x)
        self.counts.append(len(self.out))


def _empty(table: Table, x: Cell | None) -> bool:
    return x is None or not table.text[x].strip()


def _filled(table: Table, slots, stop: frozenset[Cell] = frozenset()) -> Cell | None:
    """First non-empty cell along `slots`, stopping at any cell in `stop`."""
    for r, c in slots:
        x = table.grid[r][c] if c < len(table.grid[r]) else None
        if x in stop:
            return None
        if not _empty(table, x):
            return x
    return None


# -------------------------------------------------------------------------------------- section-row lookup


def _row(table: Table, r: int, repeated: Callable[[str], bool] | None, key) -> tuple[Cell | None, bool]:
    """Section label of row `r` (or None) and whether the row holds any non-label text."""
    memo = None
    if key is not None:
        rows = _state().rows
        if rows["table"] is not table:
            rows.update(table=table, rows={})
        memo = rows["rows"]
        if (key, r) in memo:
            return memo[key, r]
    labels = table.labels
    width = len(table.grid[0]) if table.grid else 0
    label = labels.get(r)
    if label is None:
        across = {x for x in table.grid[r] if x is not None}
        if len(across) == 1 and (x := next(iter(across)))[0] == r and table.text[x].strip() and width > 1:
            label = x
        elif repeated is not None:
            label = repeated_label(table, r, repeated)
        if label is None:
            label = own_label(table, r)
    has_text = label is None and any(x is not None and table.text[x].strip() for x in table.grid[r])
    if memo is not None:
        memo[key, r] = (label, has_text)
    return label, has_text
