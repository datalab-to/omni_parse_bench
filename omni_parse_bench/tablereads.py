"""Where a cell sits among its headings and labels, read off a `tables.Table` grid: `heading` (the heading cells a
walk reaches), `above` and `beside` (the cells over and left of it, merged ones read through). `tables` re-exports
them; no switch is read here.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from omni_parse_bench.tables import Table

Cell = tuple[int, int]
Direction = Literal["up", "down", "left", "right"]


def heading(table: "Table", cell: Cell, direction: Direction) -> frozenset[Cell]:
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


def above(table: "Table", cell: Cell) -> list[Cell]:
    """The cells over `cell`'s columns, top to bottom. An empty slot in a section row (`label_rows`)
    reads as the row's label: a section header written as its label and empty cells. Any other empty
    slot reads as the nearest non-empty cell to its left in its row: a heading over several columns
    written once, beside empty cells, as a printed table shows a merged heading."""
    labels = table.labels
    rows, cols = table.covers[cell]
    out: list[Cell] = []
    for r in range(min(rows)):
        for c in cols:
            x = table.grid[r][c]
            if _empty(table, x):
                x = labels[r] if r in labels else _filled(table, ((r, j) for j in range(c - 1, -1, -1)))
            if x is not None and x != cell and x not in out: out.append(x)
    return out


def beside(table: "Table", cell: Cell) -> list[Cell]:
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


def _empty(table: "Table", x: Cell | None) -> bool:
    return x is None or not table.text[x].strip()


def _filled(table: "Table", slots, stop: frozenset[Cell] = frozenset()) -> Cell | None:
    """The first non-empty cell along `slots`; None at a cell in `stop` or when there is none."""
    for r, c in slots:
        x = table.grid[r][c] if c < len(table.grid[r]) else None
        if x in stop: return None
        if not _empty(table, x): return x
    return None
