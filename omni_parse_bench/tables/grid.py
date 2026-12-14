"""Table grid model: `Table`, cell placement (`place`), and directional neighbor linking (`links`).

Pure grid structure with no HTML parsing; cell slots are placed via `htmltree.GridPlacer`.
"""

from typing import Literal, NamedTuple

from omni_parse_bench.reading.reader import htmltree

Cell = tuple[int, int]
Direction = Literal["up", "down", "left", "right"]


class Table(NamedTuple):
    """One table as a 2D grid of cell top-left coordinates `(row, col)` with directional neighbor maps,
    covered row/column spans, heading/figure sets, section-label rows, and page-level placement flags."""

    text: dict[Cell, str]
    headings: frozenset[Cell]
    up: dict[Cell, frozenset[Cell]]
    down: dict[Cell, frozenset[Cell]]
    left: dict[Cell, frozenset[Cell]]
    right: dict[Cell, frozenset[Cell]]
    grid: tuple[tuple[Cell | None, ...], ...]
    covers: dict[Cell, tuple[tuple[int, ...], tuple[int, ...]]]
    labels: dict[int, Cell]
    figures: frozenset[Cell] = frozenset()
    column_headed: bool = False
    hidden: bool = False
    figured: bool = False
    follower: int | None = None
    parent: tuple[int, Cell] | None = None


def place(
    specs: list[list[tuple]],
) -> (
    tuple[
        dict[Cell, str],
        set[Cell],
        set[Cell],
        list[list[Cell | None]],
    ]
    | None
):
    """Place cell specs `(text, rowspan, colspan, is_heading[, has_figure])` onto a rectangular grid via
    `htmltree.GridPlacer`, returning None when the table has no cells."""
    text: dict[Cell, str] = {}
    headings: set[Cell] = set()
    figures: set[Cell] = set()
    grid: list[list[Cell | None]] = []
    placer = htmltree.GridPlacer()

    for row in specs:
        slots = placer.start_row()
        for t, rowspan, colspan, is_heading, *rest in row:
            cell = placer.place_cell(rowspan, colspan)
            text[cell] = t
            if is_heading:
                headings.add(cell)
            if rest and rest[0]:
                figures.add(cell)
        grid.append(slots)
    grid.extend(placer.drain_carried())

    width = 0
    for row in grid:
        for c in range(len(row) - 1, -1, -1):
            if row[c] is not None:
                if c + 1 > width:
                    width = c + 1
                break
    if not text or width == 0:
        return None
    for i, row in enumerate(grid):
        if len(row) < width:
            grid[i] = row + [None] * (width - len(row))
        elif len(row) > width:
            grid[i] = row[:width]
    return text, headings, figures, grid


def links(
    text: dict[Cell, str], grid: list[list[Cell | None]]
) -> tuple[
    tuple[dict[Cell, frozenset[Cell]], ...],
    dict[Cell, tuple[tuple[int, ...], tuple[int, ...]]],
]:
    """Compute each cell's `(up, down, left, right)` neighbor sets and `(rows, cols)` cover spans from the
    placed grid slots."""
    height = len(grid)
    width = len(grid[0]) if grid else 0

    # Neighbors follow the placed grid slots rather than declared spans so overlapping spans match the grid.
    rel_up: dict[Cell, set[Cell]] = {c: set() for c in text}
    rel_down: dict[Cell, set[Cell]] = {c: set() for c in text}
    rel_left: dict[Cell, set[Cell]] = {c: set() for c in text}
    rel_right: dict[Cell, set[Cell]] = {c: set() for c in text}
    rows_of: dict[Cell, set[int]] = {}
    cols_of: dict[Cell, set[int]] = {}
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if cell is None:
                continue
            rows_of.setdefault(cell, set()).add(r)
            cols_of.setdefault(cell, set()).add(c)
            if r > 0 and grid[r - 1][c] != cell:
                rr = r - 1
                while rr >= 0:
                    if (x := grid[rr][c]) is not None and x != cell:
                        rel_up[cell].add(x)
                        break
                    rr -= 1
            if r + 1 < height and grid[r + 1][c] != cell:
                rr = r + 1
                while rr < height:
                    if (x := grid[rr][c]) is not None and x != cell:
                        rel_down[cell].add(x)
                        break
                    rr += 1
            if c > 0 and row[c - 1] != cell:
                cc = c - 1
                while cc >= 0:
                    if (x := row[cc]) is not None and x != cell:
                        rel_left[cell].add(x)
                        break
                    cc -= 1
            if c + 1 < width and row[c + 1] != cell:
                cc = c + 1
                while cc < width:
                    if (x := row[cc]) is not None and x != cell:
                        rel_right[cell].add(x)
                        break
                    cc += 1
    covers = {x: (tuple(sorted(rows_of[x])), tuple(sorted(cols_of[x]))) for x in rows_of}
    return tuple(
        {c: frozenset(v) if v else _EMPTY for c, v in d.items()}
        for d in (rel_up, rel_down, rel_left, rel_right)
    ), covers


_EMPTY: frozenset[Cell] = frozenset()
