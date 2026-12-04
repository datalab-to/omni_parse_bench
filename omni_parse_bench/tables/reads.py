"""Where a cell sits among its headings and labels, read off a `tables.Table` grid: `heading` (the heading
cells a walk reaches), `above` and `beside` (the cells over and left of it, merged ones read through).
`tables` re-exports them.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Literal

from omni_parse_bench.reading import normalize

if TYPE_CHECKING:
    from omni_parse_bench.tables import Table

Cell = tuple[int, int]
Direction = Literal["up", "down", "left", "right"]


def heading(table: Table, cell: Cell, direction: Direction) -> frozenset[Cell]:
    """The heading cells reached walking from `cell` in `direction`, else the cells at the edge. The walk
    stays in the rows `cell` covers (for `left` and `right`) or the columns it covers (for `up`), so a
    cell that spans rows never leads it into another row. `cell` is not its own heading, and a heading cell
    that has no other heading on its walk is read at the edge like any other cell. An empty heading cell
    (a blank corner, a header row's gap) isn't a heading: the walk goes on."""
    step = getattr(table, direction)
    lane = 1 if direction == "up" else 0   # the rows (left, right) or columns (up) the walk must share
    mine = set(table.covers[cell][lane])
    seen, todo, headings, ends = set(), {cell}, set(), set()
    while todo:
        c = todo.pop()
        seen.add(c)
        if c != cell and c in table.headings and table.text.get(c, "").strip(): headings.add(c)
        if nxt := {n for n in step.get(c, ()) if mine & set(table.covers[n][lane])} - seen: todo |= nxt
        else: ends.add(c)
    return frozenset((headings or ends) - {cell})


def above(table: Table, cell: Cell, cols: tuple[int, ...] | None = None) -> list[Cell]:
    """The cells over `cell`'s columns (or over `cols`, some of them), top to bottom. An empty slot in a
    section row (`label_rows`) reads as the row's label: a section header written as its label and empty
    cells. Any other empty slot reads as the nearest non-empty cell to its left in its row: a heading over
    several columns written once, beside empty cells, as a printed table shows a merged heading."""
    labels = table.labels
    rows, own = table.covers[cell]
    cols = own if cols is None else cols
    out: list[Cell] = []
    for r in range(min(rows)):
        for c in cols:
            x = table.grid[r][c]
            if _empty(table, x):
                x = labels[r] if r in labels else _filled(table, ((r, j) for j in range(c - 1, -1, -1)))
            if x is not None and x != cell and x not in out: out.append(x)
    return out


def above_all(table: Table, cell: Cell) -> list[Cell]:
    """The cells over every column `cell` covers (the headings that cover its whole span), top to bottom."""
    cols = table.covers[cell][1]
    first = above(table, cell, cols[:1])
    rest = [set(above(table, cell, cols[i:i + 1])) for i in range(1, len(cols))]
    return [x for x in first if all(x in r for r in rest)]


def beside(table: Table, cell: Cell) -> list[Cell]:
    """The cells to the left of `cell` in its rows, left to right. An empty slot reads as the nearest
    non-empty cell above it in its column, up to the header: a row label over several rows written
    once, above empty cells, as a printed table shows a merged label."""
    rows, cols = table.covers[cell]
    out: list[Cell] = []
    for c in range(min(cols)):
        for r in rows:
            x = table.grid[r][c]
            if _empty(table, x):
                x = _filled(table, ((i, c) for i in range(r - 1, -1, -1)), stop=table.headings)
            if x is not None and x not in out: out.append(x)
    return out


def _empty(table: Table, x: Cell | None) -> bool:
    return x is None or not table.text[x].strip()


def _filled(table: Table, slots, stop: frozenset[Cell] = frozenset()) -> Cell | None:
    """The first non-empty cell along `slots`; None at a cell in `stop` or when there is none."""
    for r, c in slots:
        x = table.grid[r][c] if c < len(table.grid[r]) else None
        if x in stop: return None
        if not _empty(table, x): return x
    return None


def section(table: Table, cell: Cell, repeated: Callable[[str], bool] | None = None) -> list[str]:
    """The labels of the section rows nearest above `cell`, top to bottom: the consecutive run of
    them closest to it ("1982" then "Age"), or [] when no section row is above it. A row's own
    cells may read as its label too (`own_label`). With `repeated` (a test of a label), a row that writes
    one label that passes it in every cell (`repeated_label`) is one too."""
    labels = table.labels
    width = len(table.grid[0]) if table.grid else 0
    run: list[str] = []
    for r in range(min(table.covers[cell][0]) - 1, -1, -1):
        label = labels.get(r)
        if label is None:
            across = {x for x in table.grid[r] if x is not None}
            if len(across) == 1 and (x := next(iter(across)))[0] == r and table.text[x].strip() and width > 1:
                label = x
            elif repeated is not None:
                label = repeated_label(table, r, repeated)
            if label is None:
                label = own_label(table, r)
        if label is None:
            # Note: a blank spacer row between two section rows doesn't end their run.
            if run and any(x is not None and table.text[x].strip() for x in table.grid[r]): break
            continue
        run.insert(0, table.text[label])
    return run


def own_label(table: Table, r: int) -> Cell | None:
    """The label of row `r` read from the cells that start in it (cells a rowspan carries in do not count):
    one own cell that spans two or more columns and reaches the last one (the carried cells holding the rest),
    or a lone own cell in the first column (the reference's (ii)), or an own first cell holding the only text
    among two or more own cells. A lone one-column own cell right of a carried cell is data, not a label."""
    width = len(table.grid[0]) if table.grid else 0
    own = sorted({x for x in table.grid[r] if x is not None and x[0] == r}, key=lambda x: x[1])
    if not own: return None
    if len(own) == 1:
        cols = table.covers[own[0]][1]
        # Note: it reaches the last column when every slot right of it is a carried cell's: a colspan that
        # overlaps a rowspan holds the free slots up to it (WHATWG), and a merged label there is still the
        # row's label.
        reaches = all(table.grid[r][c] is not None for c in range(max(cols) + 1, width))
        return (
            own[0] if (cols[0] == 0 or (len(cols) > 1 and reaches)) and table.text[own[0]].strip() else None
        )
    full = [x for x in own if table.text[x].strip()]
    return own[0] if len(full) == 1 and full[0] == own[0] else None


def repeated_label(table: Table, r: int, wanted: Callable[[str], bool]) -> Cell | None:
    """The first cell of row `r` when the row writes one label in each cell instead of merging it, and
    `wanted` accepts that label: every slot is a cell that starts in the row and covers no other, and all
    fold to one string. Any other repeated row (`Yes Yes`, `0 0`) is data: only a test that names the label
    reads its row as a section."""
    row = table.grid[r]
    if len(row) < 2 or any(x is None or x[0] != r or len(table.covers[x][0]) > 1 for x in row): return None
    folded = {normalize.fold(table.text[x]) for x in row}
    return row[0] if len(folded) == 1 and "" not in folded and wanted(table.text[row[0]]) else None
