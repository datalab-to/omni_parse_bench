"""The table grid: where each cell of a table sits (`place`) and which cells it neighbours (`links`).

Pure structure, no HTML and no switches: `tables._grid` reads the switch and builds the `Table`. A cell is its
top-left grid position `(row, column)`; a spec is `(text, rowspan, colspan, is_heading[, has_figure])`.
"""
from __future__ import annotations

Cell = tuple[int, int]

_STEPS = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}


def place(specs: list[list[tuple]], whatwg: bool) -> tuple[
    dict[Cell, str], set[Cell], set[Cell], list[list[Cell | None]],
] | None:
    """Places cells on a grid, carrying rowspans down: the text, headings and figure cells and the grid
    (padded to its used width), or None when there is no cell or no used slot. `whatwg` picks the table model:
    the browser's (`_place_row`) or the older one that lets a later cell cut a running rowspan short."""
    text: dict[Cell, str] = {}
    headings: set[Cell] = set()
    figures: set[Cell] = set()
    grid: list[list[Cell | None]] = []
    carried: list[tuple[Cell, int] | None] = []   # per column: a rowspan still running down

    def carry(col: int) -> Cell:
        cell, left = carried[col]
        carried[col] = (cell, left - 1) if left > 1 else None
        return cell

    for r, row in enumerate(specs):
        if whatwg:
            grid.append(_place_row(r, row, carried, carry, text, headings, figures))
            continue
        slots: list[Cell | None] = []
        col = i = 0
        while i < len(row) or col < len(carried):
            if col < len(carried) and carried[col] is not None:
                slots.append(carry(col))
                col += 1
                continue
            if i >= len(row):
                slots.append(None)
                col += 1
                continue
            t, rowspan, colspan, is_heading, *rest = row[i]
            i += 1
            cell = (r, col)
            text[cell] = t
            if is_heading: headings.add(cell)
            if rest and rest[0]: figures.add(cell)
            carried.extend([None] * max(0, col + colspan - len(carried)))
            for c in range(col, col + colspan):
                slots.append(cell)
                carried[c] = (cell, rowspan - 1) if rowspan > 1 else None
            col += colspan
        grid.append(slots)
    while any(carried):
        grid.append([carry(c) if carried[c] is not None else None for c in range(len(carried))])

    used = [c for row in grid for c, x in enumerate(row) if x is not None]
    if not text or not used:
        return None
    width = max(used) + 1
    return text, headings, figures, [(row + [None] * width)[:width] for row in grid]


def links(text: dict[Cell, str], grid: list[list[Cell | None]]) -> tuple[
    tuple[dict[Cell, frozenset[Cell]], ...], dict[Cell, tuple[tuple[int, ...], tuple[int, ...]]],
]:
    """Each cell's neighbours up, down, left and right (in that order), and the rows and columns each cell
    covers."""
    height = len(grid)
    width = len(grid[0]) if grid else 0

    def at(r: int, c: int) -> Cell | None:
        return grid[r][c] if 0 <= r < height and 0 <= c < width else None

    def first(cell: Cell, r: int, c: int, dr: int, dc: int) -> Cell | None:
        """The first other cell from slot (r, c) on, stepping by (dr, dc)."""
        while 0 <= r < height and 0 <= c < width:
            if (x := grid[r][c]) is not None and x != cell: return x
            r, c = r + dr, c + dc
        return None

    # Note: neighbours are read off the slots each cell holds, not the spans it declares: the grid, not the
    # HTML, is what the tests read.
    rel: dict[str, dict[Cell, set[Cell]]] = {d: {c: set() for c in text} for d in _STEPS}
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if cell is None: continue
            for d, (dr, dc) in _STEPS.items():
                if at(r + dr, c + dc) == cell: continue
                if x := first(cell, r + dr, c + dc, dr, dc): rel[d][cell].add(x)
    rows_of: dict[Cell, set[int]] = {}
    cols_of: dict[Cell, set[int]] = {}
    for r, row in enumerate(grid):
        for c, x in enumerate(row):
            if x is None: continue
            rows_of.setdefault(x, set()).add(r)
            cols_of.setdefault(x, set()).add(c)
    covers = {x: (tuple(sorted(rows_of[x])), tuple(sorted(cols_of[x]))) for x in rows_of}
    return tuple(
        {c: frozenset(v) for c, v in rel[d].items()} for d in ("up", "down", "left", "right")
    ), covers


def _place_row(r, row, carried, carry, text, headings, figures) -> list[Cell | None]:
    """One row of the grid by the WHATWG table model: the slots a rowspan still holds are taken first, then
    each cell takes the first free slot from where the last one ended. A cell that reaches over a slot already
    taken leaves it to its holder, whose rowspan is never cut short; the cell holds the free slots it
    covers."""
    slots: list[Cell | None] = [carry(c) if carried[c] is not None else None for c in range(len(carried))]
    col = 0
    for t, rowspan, colspan, is_heading, *rest in row:
        while col < len(slots) and slots[col] is not None: col += 1
        cell = (r, col)
        text[cell] = t
        if is_heading: headings.add(cell)
        if rest and rest[0]: figures.add(cell)
        end = col + colspan
        slots.extend([None] * (end - len(slots)))
        carried.extend([None] * (end - len(carried)))
        for c in range(col, end):
            if slots[c] is None:
                slots[c] = cell
                carried[c] = (cell, rowspan - 1) if rowspan > 1 else None
        col = end
    return slots
