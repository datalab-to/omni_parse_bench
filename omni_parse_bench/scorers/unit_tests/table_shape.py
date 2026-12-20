"""The table test types `max_tables`, `empty_cell_ratio`, `no_block_in_cell` and `table_shape`: how the output
builds its tables, not what a cell says."""

from fractions import Fraction
from typing import NamedTuple

from omni_parse_bench import tables
from omni_parse_bench.scorers.unit_tests import ops, schema
from omni_parse_bench.scorers.unit_tests.schema import Mark


class MaxTables(NamedTuple):
    max_tables: int  # the most tables the output may hold


class EmptyCellRatio(NamedTuple):
    max_empty_cell_ratio: float  # the most that the slots without visible text may be of all slots
    min_cells: int = schema.DEFAULTS["empty_cell_ratio"]["min_cells"]  # fewer slots are not judged


class NoBlockInCell(NamedTuple):
    """No cell holds block markup; the test has no setting."""


class TableShape(NamedTuple):
    """A table-shape claim: `anchors` (cell claims of one table), inclusive `cols`/`rows` bounds, and
    `max_diffs` (anchor edit budget, as for `table_cell`)."""

    anchors: tuple[str, ...]
    cols: tuple[int, int]
    rows: tuple[int, int]
    max_diffs: int = 0


def max_tables(t: MaxTables, v) -> Mark:
    """The page draws at most `t.max_tables` tables, `<table>` elements, nested ones too; a
    table inside a `<figure>` is the system's reading of the figure and is not counted. See
    docs/scoring/max_tables.md."""
    n = sum(not ti.hidden and not ti.in_figure for ti in v.tables())
    if n > t.max_tables:
        return False, f"{n} tables, more than {t.max_tables}"
    return True, ""


def _group_cells(tb) -> set:
    """The cells of the table's group-heading rows (`2019 | | |`, a label over rows): the rows `tables.of`
    reads as group rows, the one definition `section` and the row groups read too (a table of two or more
    columns, a row whose first slot holds a non-blank label and every other slot the label or nothing)."""
    return {c for r in tb.labels for c in tb.grid[r] if c is not None}


def empty_cell_ratio(t: EmptyCellRatio, v) -> Mark:
    """Each table the page draws with `t.min_cells` or more slots (a spanning cell counts the slots it covers,
    a vacant slot none) is judged on its own: its share of blank slots (no visible text: white space and
    invisible characters only, and no image) is at most the ratio, and the first table over it is named. The
    blank slots of group-heading rows are excused against the filled slots outside them: with `excused` the
    lesser of the two counts, the share is `(blank - excused) / (slots - excused)`. The minimum counts all the
    table's slots. See docs/scoring/empty_cell_ratio.md. A table in a `<figure>` is not judged
    (max_tables.md)."""
    limit = Fraction(str(t.max_empty_cell_ratio))
    for n, tb in enumerate((x for x in tables.of(v) if not x.hidden and not x.figured), 1):
        slots = [c for row in tb.grid for c in row if c is not None]
        if len(slots) < t.min_cells:
            continue
        group = _group_cells(tb)
        blank = sum(c in tb.blank for c in slots)
        blank_group = sum(c in tb.blank and c in group for c in slots)
        filled_rest = sum(c not in tb.blank and c not in group for c in slots)
        excused = min(blank_group, filled_rest)
        total = len(slots) - excused
        empty = blank - excused
        if empty > limit * total:
            return False, (
                f"table {n}: {empty} of {total} slots are empty "
                f"({empty / total:.0%}), more than "
                f"{t.max_empty_cell_ratio:.0%}"
            )
    return True, ""


def no_block_in_cell(t: NoBlockInCell, v) -> Mark:
    """No `<td>` or `<th>` holds a block element, or a run of two `<br>`. See
    docs/scoring/no_block_in_cell.md."""
    if found := _block_in_cell(v):
        return False, found
    return True, ""


def _block_in_cell(v) -> str:
    """The first block markup in a cell, named, with how many more there are; "" when there is none. A cell
    holds block markup when the reader found a block element or a run of two `<br>` in it
    (`TableCell.block_tags`, `.double_br`); a cell in a `<figure>` is the system's reading of the figure and
    is not looked at."""
    found: list[str] = []
    for ti in v.tables():
        if ti.hidden:
            continue
        for c in ti.cells:
            if c.in_figure:
                continue
            found.extend(f"a <{tag}> in a cell" for tag in c.block_tags)
            if c.double_br:
                found.append("a <br><br> in a cell")
    return found[0] + (f" (and {len(found) - 1} more)" if len(found) > 1 else "") if found else ""


def _held(tb, anchors, max_diffs: int, floor: int) -> int | None:
    """How many of `anchors` a cell of the table `tb` matches, or None when it cannot reach `floor`, the most
    any table read before it holds: only the tables that hold the most are judged, so one that cannot tie
    the best is not counted to the end (the verdict is the same as counting every anchor of every table)."""
    n = 0
    for i, a in enumerate(anchors):
        if n + len(anchors) - i < floor:
            return None
        n += any(ops.cell_matches(a, x, max_diffs) for x in tb.text.values())
    return n if n >= floor else None


def table_shape(t: TableShape, v) -> Mark:
    """The output tables that hold the most of the `t.anchors` (an anchor is held when a cell of the table
    matches it as a cell claim, at `t.max_diffs`) are the holders; every holder has a number of columns in
    `t.cols` and of rows in `t.rows`, both ranges inclusive. A holder's shape is that of its grid: a spanning
    cell counts the slots it covers, a vacant slot none. No table holding an anchor fails. A table in a
    `<figure>` or hidden is not read. See docs/scoring/table_shape.md."""
    held: list[tuple[int, tables.Table]] = []
    for tb in tables.of(v):
        if tb.hidden or tb.figured:
            continue
        n = _held(tb, t.anchors, t.max_diffs, floor=max((m for m, _ in held), default=0))
        if n is not None:
            held.append((n, tb))
    best = max((n for n, _ in held), default=0)
    if best == 0:
        return False, "no table holds the anchors"
    for n, tb in held:
        if n != best:
            continue
        cols, rows = len(tb.grid[0]), len(tb.grid)
        for what, got, (lo, hi) in (("columns", cols, t.cols), ("rows", rows, t.rows)):
            if not lo <= got <= hi:
                return False, (
                    f"the table holding {n} of {len(t.anchors)} anchors has {got} {what}, not {lo} to {hi}"
                )
    return True, ""
