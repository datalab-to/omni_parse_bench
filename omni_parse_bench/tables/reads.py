"""Table grid queries: heading walks, column/row label runs, and section-row lookups on a `Table`.

Single-table caches are scoped per context via `page_run`.
"""

import contextlib
import contextvars

from omni_parse_bench.tables.grid import Cell, Direction, Table, cell_equal


@contextlib.contextmanager
def page_run():
    """Scope single-table read caches to a single page."""
    token = _STATE.set(_ReadState())
    try:
        yield
    finally:
        _STATE.reset(token)


def _lane(table: Table, cell: Cell, direction: Direction) -> tuple[int, ...]:
    """The columns `cell` covers when walking `up`, else the rows it covers."""
    rows, cols = table.covers[cell]
    return cols if direction == "up" else rows


def heading(table: Table, cell: Cell, direction: Direction) -> frozenset[Cell]:
    """Heading cells reached walking from `cell` in `direction`, or edge cells if none.

    The walk stays within `cell`'s rows (`left`/`right`) or columns (`up`), skipping empty headings. A span is
    notation for repeating the cell (laws.md): a spanning cell is read lane by lane, each by its own rule
    (a real heading there, else the edge cell there), and the readings are joined.
    """
    hstate = _state().headings
    if hstate["table"] is not table:
        hstate.update(table=table, cache={})
    cache = hstate["cache"]
    key = (direction, cell)
    if key in cache:
        return cache[key]
    step = {"up": table.up, "down": table.down, "left": table.left, "right": table.right}[direction]
    res: set[Cell] = set()
    for one in _lane(table, cell, direction):
        seen, todo, headings, ends = set(), {cell}, set(), set()
        while todo:
            c = todo.pop()
            seen.add(c)
            if c != cell and c in table.headings and _has_heading_text(table, c):
                headings.add(c)
            if nxt := {n for n in step.get(c, ()) if one in _lane(table, n, direction)} - seen:
                todo |= nxt
            else:
                ends.add(c)
        res |= headings or ends
    res = frozenset(res - {cell})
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
    _, cols = table.covers[cell]
    first = above(table, cell, cols[:1])
    rest = [set(above(table, cell, cols[i : i + 1])) for i in range(1, len(cols))]
    return [x for x in first if all(x in r for r in rest)]


def _beside_run(table: Table, rows: tuple[int, ...], left: int) -> "_BesideRun":
    run = _state().beside.get(table, rows)
    while len(run.counts) <= left:
        run.extend(table)
    return run


def beside(table: Table, cell: Cell) -> list[Cell]:
    """Cells left of `cell` in its rows, left to right, resolving empty slots via the nearest filled cell
    above (stopping at headings)."""
    rows, cols = table.covers[cell]
    left = min(cols)
    run = _beside_run(table, rows, left)
    return run.out[: run.counts[left]]


def beside_spanning(table: Table, cell: Cell) -> list[Cell]:
    """The row groups among `beside(table, cell)`, incrementally cached per row tuple: a cell that spans
    rows, or one whose text is written again in the slot above or below it (a group repeated down its rows;
    a span is notation for repeating the cell)."""
    rows, cols = table.covers[cell]
    left = min(cols)
    run = _beside_run(table, rows, left)
    n = run.counts[left]
    while run.checked < n:
        x = run.out[run.checked]
        x_rows, _ = table.covers[x]
        if len(x_rows) > 1 or _repeated_down(table, x):
            run.spanning.append(x)
        run.checked += 1
        run.spanning_counts.append(len(run.spanning))
    return run.spanning[: run.spanning_counts[n - 1]] if n else []


def _repeated_down(table: Table, x: Cell) -> bool:
    """Whether the text of `x` is written again in the slot just above or below it, in the same column."""
    if x in table.blank:
        return False
    rows, cols = table.covers[x]
    text = table.text[x]
    for r in (min(rows) - 1, max(rows) + 1):
        if 0 <= r < len(table.grid) and cols[0] < len(table.grid[r]):
            y = table.grid[r][cols[0]]
            if y is not None and y != x and cell_equal(table.text[y], text):
                return True
    return False


def section(table: Table, cell: Cell) -> list[str]:
    """Labels of the nearest consecutive group rows above `cell`, top to bottom (blank spacer rows do not
    end a run)."""
    cell_rows, _ = table.covers[cell]
    top = min(cell_rows)
    run: list[str] = []
    for r in range(top - 1, -1, -1):
        label, has_text = _row(table, r)
        if label is None:
            if run and has_text:
                break
            continue
        run.append(table.text[label])
    run.reverse()
    return run


# --------------------------------------------------------------------------------- per-context cache state


class _ReadState:
    __slots__ = ("headings", "above", "beside", "rows", "head_rows", "flats")

    def __init__(self) -> None:
        self.headings: dict = {"table": None, "cache": {}}
        self.above = _RunCache(_AboveRun)
        self.beside = _RunCache(_BesideRun)
        self.rows: dict = {"table": None, "rows": {}}
        self.head_rows: dict = {"table": None, "rows": {}}
        self.flats: dict = {"table": None, "head": None, "body": None, "body_to_head": None}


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
            if _head_empty(table, x) if (x is not None and x in table.headings) else is_blank(table, x):
                x = labels[r] if r in labels else flat_head(table, r, c)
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
            if is_blank(table, x):
                x = flat_body(table, r, c)
            if x is not None and x not in self.seen:
                self.seen.add(x)
                self.out.append(x)
        self.counts.append(len(self.out))


def is_head_row(table: Table, r: int) -> bool:
    """Whether row `r` is a head row: it has a non-blank entry and every non-blank entry of it is a head cell
    (`th`, or in `thead`)."""
    st = _state().head_rows
    if st["table"] is not table:
        st["table"], st["rows"] = table, {}
    rows = st["rows"]
    if r not in rows:
        cells = {
            x
            for x in table.grid[r]
            if x is not None and not (_head_empty(table, x) if x in table.headings else is_blank(table, x))
        }
        rows[r] = bool(cells) and all(x in table.headings for x in cells)
    return rows[r]


def _flats(
    table: Table,
) -> tuple[list[list[Cell | None]], list[list[Cell | None]], list[list[Cell | None]]]:
    """Precompute `flat_head`, `flat_body(..., to_head=False)`, and `flat_body(..., to_head=True)` in
    `O(H * W)` total time: one left-to-right pass per head row and one top-to-bottom pass per column."""
    st = _state().flats
    if st["table"] is table:
        return st["head"], st["body"], st["body_to_head"]
    grid = table.grid
    height = len(grid)
    width = len(grid[0]) if height else 0
    head: list[list[Cell | None]] = [[None] * width for _ in range(height)]
    body: list[list[Cell | None]] = [[None] * width for _ in range(height)]
    body_to_head: list[list[Cell | None]] = [[None] * width for _ in range(height)]
    head_rows = [is_head_row(table, r) for r in range(height)]

    for r in range(height):
        if not head_rows[r]:
            continue
        last_left: Cell | None = None
        row = grid[r]
        for c in range(width):
            head[r][c] = last_left
            x = row[c]
            if x is not None and not (_head_empty(table, x) if x in table.headings else is_blank(table, x)):
                last_left = x

    for c in range(width):
        seen_above = False
        last_stop: Cell | None = None
        last_any: Cell | None = None
        for r in range(height):
            if head_rows[r]:
                if seen_above:
                    head[r][c] = None
            else:
                body[r][c] = last_stop
                body_to_head[r][c] = last_any
            x = grid[r][c]
            if x in table.headings:
                last_stop = None
            elif not is_blank(table, x):
                last_stop = x
            if x is not None and not (_head_empty(table, x) if x in table.headings else is_blank(table, x)):
                seen_above = True
                last_any = x

    st.update(table=table, head=head, body=body, body_to_head=body_to_head)
    return head, body, body_to_head


def flat_head(table: Table, r: int, c: int) -> Cell | None:
    """The value a blank slot of a head row continues: the nearest non-blank entry to its left (a column span
    written flat). A slot that a body reading would fill too (a non-blank entry above it) is not recovered."""
    if not (0 <= r < len(table.grid) and 0 <= c < len(table.grid[r])):
        return None
    head, _, _ = _flats(table)
    return head[r][c]


def flat_body(table: Table, r: int, c: int, to_head: bool = False) -> Cell | None:
    """The value a blank slot of a body row continues: the nearest non-blank entry above it (a row span
    written flat); the labels walk stops at a head, a neighbour's stand-in (`to_head`) reaches it."""
    if not (0 <= r < len(table.grid) and 0 <= c < len(table.grid[r])):
        return None
    _, body, body_to_head = _flats(table)
    return (body_to_head if to_head else body)[r][c]


def _has_heading_text(table: Table, x: Cell) -> bool:
    """Whether heading cell `x` has any own tokens on the one reading (including symbols like `%` and `-`,
    which `table.blank` treats as blank values)."""
    ct = table.text[x]
    if ct.own_spans is not None:
        return bool(ct.own_spans)
    start, end = ct.span
    return start < end


def _head_empty(table: Table, x: Cell | None) -> bool:
    """Whether a heading cell has no tokens on the one reading."""
    return x is None or not _has_heading_text(table, x)


def is_blank(table: Table, x: Cell | None) -> bool:
    """Whether a slot is blank by the one rule (`table.blank`)."""
    return x is None or x in table.blank


# -------------------------------------------------------------------------------------- section-row lookup


def _row(table: Table, r: int) -> tuple[Cell | None, bool]:
    """Group-row label of row `r` (or None) and whether the row holds any non-label text."""
    rows = _state().rows
    if rows["table"] is not table:
        rows.update(table=table, rows={})
    memo = rows["rows"]
    if r not in memo:
        label = table.labels.get(r)
        has_text = label is None and any(x is not None and x not in table.blank for x in table.grid[r])
        memo[r] = (label, has_text)
    return memo[r]
