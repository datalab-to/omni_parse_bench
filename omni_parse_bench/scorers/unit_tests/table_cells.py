"""The table-cell test family: some table has a cell that matches the test's text, whose neighbors, headings,
section and row groups match too. Table topology and the relations between cells are here; every content
comparison of a whole cell is one chain equality (`ops.match_cell`)."""

from collections.abc import Sequence
from typing import Literal, NamedTuple

from omni_parse_bench import page, tables
from omni_parse_bench.reading import classes
from omni_parse_bench.scorers.unit_tests import ops
from omni_parse_bench.scorers.unit_tests.schema import Mark


class TableCell(NamedTuple):
    """A table-cell claim: `headings` (top to bottom), `section` (nearest above), `row_groups` (left to
    right), and `shapes` (`"empty"` or `"end"` on a side: nothing beside it or past it)."""

    cell: str
    relations: dict[
        Literal["up", "down", "left", "right", "top_heading", "left_heading", "right_heading"], str
    ]
    max_diffs: int
    headings: tuple[str, ...] = ()
    section: str | None = None
    row_groups: tuple[str, ...] = ()
    shapes: dict[Literal["up", "down", "left", "right"], Literal["empty", "end"]] = {}


def table_cell(t: TableCell, v: page.Reading) -> Mark:
    """Some table has a cell matching `cell` whose neighbors and headings match `relations`, and
    which sits under `headings`, in `section` and in `row_groups`. With `{"empty": true}` or `{"end": true}`
    on a side, every such cell (every cell that matches `cell` and holds the relations, headings, section and
    row groups, in every table) must have nothing beside it or past it, and must hold nothing but `cell`.

    `headings` must appear in order among the cells over its column, other cells between them
    allowed: a heading written merged, repeated in each column it covers, or once beside empty cells
    (as a printed table shows a merged heading) is over the column (a row whose only text is in its
    first column is a section label, over every column); one cell may hold two headings the gold
    splits over two rows. `section` is the nearest section row above it (a row of one label, or one
    cell across the table; consecutive ones read together), a cell to its left that spans rows, or
    the first cell of its own row (a long label printed on its own line above, written beside
    instead). `row_groups` must appear in order among the cells to its left in its rows, a label
    written once above empty cells covering them. A cell may be one line of a multi-line cell (dates
    written one per line in one cell rather than one per row). Struck text is an optional site of the one
    reading, so the one match reads the table with it or without it."""
    ts = tables.of(v)
    if not ts:
        return False, "no tables found"
    why_count = [0]
    cell = t.cell
    expected = {k: x for k, x in t.relations.items() if x}

    reasons: list[str] = []  # why a cell is not the anchor
    held: list[str] = []  # why an anchor has something beside it
    anchors = 0
    for table in ts:
        if table.hidden or table.figured:
            continue  # a hidden or figured table is not judged by table guards
        matched_rcs = [rc for rc, x in table.text.items() if ops.cell_matches(cell, x, t.max_diffs, t.cell)]
        for rc in matched_rcs:
            failed = [
                why
                for k, want in expected.items()
                if (
                    why := _relation(
                        table,
                        rc,
                        k,
                        want,
                        t.max_diffs,
                        t.relations[k],
                        (cell, t.max_diffs, t.cell),
                        why_count,
                    )
                )
            ]
            # Structure is read on failing cells only for diagnostics up to `WHY_LIMIT`, not the verdict.
            if not failed or len(reasons) < WHY_LIMIT:
                failed += _structure(t, table, rc, ts)
            if failed:
                reasons += failed
                continue
            if not t.shapes:
                return True, ""
            anchors += 1
            # a shape guard says nothing was invented beside the cell, so every such cell must hold it
            if not ops.cell_matches(cell, table.text[rc], t.max_diffs, t.cell, lines=False):
                held.append(f"the cell holds more than {t.cell!r}: {table.text[rc]!r}")
            held += [
                why for k, shape in t.shapes.items() if (why := _cell_shape_failure(table, rc, k, shape))
            ]
    if anchors and not held:
        return True, ""
    if not (reasons or held):
        return False, f"no cell matching {t.cell!r} in any table"
    return False, f"cells matching {t.cell!r} found, but: {'; '.join(held or reasons)}"


REASON_EDITS = 8  # the most edits the failure reason looks for


def _edits_needed(want: str, got: str, raw: str) -> int | None:
    """The fewest edits (up to `REASON_EDITS`) with which the chain reads the relation text `got` as `want`
    (`ops.cell_matches`, the verdict's own reading), or None: the nearest a failing relation came, for the
    reason."""
    for k in range(REASON_EDITS + 1):
        if ops.cell_matches(want, got, k, raw, lines=False):
            return k
    return None


# how many reasons of one test name the closest heading (the walk that finds it is one per failing cell)
WHY_LIMIT = 20
REASON_CELL_LIMIT = 3  # how many cells of a failing row/column are named in an `end` reason


def _relation(
    table: tables.Table,
    rc: tables.Cell,
    kind: str,
    want: str,
    max_diffs: int,
    raw: str = "",
    anchor: tuple[str, int, str] | None = None,
    why_count: list[int] | None = None,
) -> str:
    """Why the cell at `rc` fails one relation, or "" when it holds. `raw` is the gold as written.
    `anchor` is the test's folded cell, its edit budget and its raw text: a neighbor is read by lines
    as the cell was matched (`_neighbour_ok`)."""
    if kind.endswith("_heading"):
        walk = {"top_heading": "up", "left_heading": "left", "right_heading": "right"}
        cells = tables.heading(table, rc, walk[kind])
        if any(ops.cell_matches(want, table.text[c], max_diffs, raw, lines=False) for c in cells):
            return ""
    else:
        # Note: an empty neighbor stands for the value written over it, above for left and right,
        # beside for up and down: a value over empty cells spans them.
        over = "up" if kind in ("left", "right") else "left"
        nbrs = {"left": table.left, "right": table.right, "up": table.up, "down": table.down}[kind]
        cells = {_stand_in(table, c, over) for c in nbrs[rc]}
        if anchor is None:
            if any(ops.cell_matches(want, table.text[c], max_diffs, raw, lines=False) for c in cells):
                return ""
        elif any(
            _neighbour_ok(want, table.text[c], max_diffs, raw, kind, table.text[rc], *anchor) for c in cells
        ):
            return ""
    if not cells:
        return f"no {kind} cell"
    if why_count is not None:
        if why_count[0] >= WHY_LIMIT:
            return f"{kind} cells don't match {want!r}"
        why_count[0] += 1
    # the nearest cell is the one the chain reads in the fewest edits, not a second matcher's ratio
    need = {c: _edits_needed(want, table.text[c], raw) for c in sorted(cells)}
    best = min(need, key=lambda c: REASON_EDITS + 1 if need[c] is None else need[c])
    text = table.text[best]
    if need[best] is None:
        return f"{kind} {text!r} doesn't match {want!r} (over {REASON_EDITS} edits)"
    return f"{kind} {text!r} doesn't match {want!r} ({need[best]} edits, {max_diffs} allowed)"


def _neighbour_ok(
    want: str,
    got: str,
    max_diffs: int,
    raw: str,
    kind: str,
    cell_got: str,
    cell: str,
    cell_max_diffs: int,
    cell_raw: str,
) -> bool:
    """Whether the neighbor text `got`, on side `kind` of the cell holding `cell_got` (which matches the
    test's `cell` whole or by some of its lines), matches `want`. The neighbor matches whole. Beyond that it
    matches by a line, blank lines left out.

    Beside (`left`, `right`): any line when the cell matched whole or is one line; when it matched by line
    i of several, line i of a neighbor of as many lines, else (a neighbor of other length) line 0 for
    i = 0 and nothing for i > 0. So `A<br>B` beside `5<br>50` reads `A` with `5` and `B` with `50`, and
    `5 50` joined by a space is one line. Above and below (`up`, `down`): the lines that touch, the last
    line of the cell and the first of the neighbor below it, the first line of the cell and the last of
    the neighbor above it."""
    if ops.cell_matches(want, got, max_diffs, raw, lines=False):
        return True
    cell_lines = tables.cell_lines(cell_got)
    lines = tables.cell_lines(got)
    if not lines:
        return False
    whole = len(cell_lines) <= 1 or ops.cell_matches(cell, cell_got, cell_max_diffs, cell_raw, lines=False)
    if kind in ("up", "down"):
        edge = 0 if kind == "down" else -1  # the neighbor's line that touches the cell
        if not whole:
            mine = len(cell_lines) - 1 if kind == "down" else 0  # the cell's line that touches it
            if not ops.cell_matches(cell, cell_lines[mine], cell_max_diffs, cell_raw, lines=False):
                return False
        return ops.cell_matches(want, lines[edge], max_diffs, raw, lines=False)
    if whole:
        return ops.cell_matches(want, got, max_diffs, raw)
    for i, x in enumerate(cell_lines):
        if ops.cell_matches(cell, x, cell_max_diffs, cell_raw, lines=False):
            j = i if len(lines) == len(cell_lines) else 0 if i == 0 else None
            if j is not None and ops.cell_matches(want, lines[j], max_diffs, raw, lines=False):
                return True
    return False


def _slots(table: tables.Table, rc: tables.Cell, kind: str) -> list[tables.Cell | None] | None:
    """The cells (None for a short row's missing one) in the slots touching one side of the cell at `rc`, read
    raw; None when that side is past the table's edge."""
    rows, cols = table.covers[rc]
    dr, dc = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}[kind]
    r0, c0 = (min(rows) if dr < 0 else max(rows)) + dr, (min(cols) if dc < 0 else max(cols)) + dc
    slots = [(r0, c) for c in cols] if dr else [(r, c0) for r in rows]
    if not all(0 <= r < len(table.grid) and 0 <= c < len(table.grid[0]) for r, c in slots):
        return None
    return [table.grid[r][c] for r, c in slots]


def _cell_shape_failure(table: tables.Table, rc: tables.Cell, kind: str, shape: str) -> str:
    """Why the cell at `rc` of `table` fails `{"empty": true}` or `{"end": true}` on one side, or ""
    when it holds.

    `empty`: every slot touching that side of the cell is blank, read raw (no stand-in, unlike a text arg:
    a copy of the value above or beside must not pass); a missing trailing cell counts as blank, the table's
    edge does not (`no right cell`). `end`: no cell in any row below (any column to the right, ...) has
    text, in the table (a table written after it is another table)."""
    rows, cols = table.covers[rc]
    dr, dc = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}[kind]
    height, width = len(table.grid), len(table.grid[0])
    if shape == "empty":
        if (slots := _slots(table, rc, kind)) is None:
            return f"no {kind} cell"
        for x in slots:
            if not tables.reads.is_blank(table, x):
                return f"{kind} {table.text[x] or 'an image'!r} isn't empty"
        return ""
    if dr:
        lines = range(max(rows) + 1, height) if dr > 0 else range(min(rows) - 1, -1, -1)
        found = [
            (r, [x for x in dict.fromkeys(table.grid[r]) if not tables.reads.is_blank(table, x)])
            for r in lines
        ]
        word = "row"
    else:
        lines = range(max(cols) + 1, width) if dc > 0 else range(min(cols) - 1, -1, -1)
        found = [
            (
                c,
                [
                    x
                    for x in dict.fromkeys(row[c] for row in table.grid)
                    if not tables.reads.is_blank(table, x)
                ],
            )
            for c in lines
        ]
        word = "column"
    for n, cells in found:
        if cells:
            held = ", ".join(repr(table.text[x] or "an image") for x in cells[:REASON_CELL_LIMIT])
            more = ", ..." if len(cells) > REASON_CELL_LIMIT else ""
            return f"{kind}: {word} {n + 1} holds {held}{more}"
    return ""


def _in_order(want: Sequence[str], got: Sequence[str], max_diffs: int) -> bool:
    """Whether `want` appears in `got` in order, others between allowed; one cell of `got` may hold
    several consecutive items of `want` joined."""
    joins: dict[tuple[int, int], str] = {}
    reachable: set[int] = {0}
    for g in got:
        nxt = set(reachable)
        for i in reachable:
            for n in range(1, len(want) - i + 1):
                if i + n in nxt:
                    continue
                if (i, n) not in joins:
                    joins[i, n] = " ".join(want[i : i + n])
                raw = joins[i, n]
                if ops.cell_matches(raw, g, max_diffs, raw):
                    nxt.add(i + n)
        reachable = nxt
        if len(want) in reachable:
            return True
    return len(want) in reachable


def _under(t: TableCell, table: tables.Table, cells: list[tables.Cell]) -> bool:
    """`_in_order(t.headings, texts of cells)`."""
    return _in_order(t.headings, [table.text[c] for c in cells], t.max_diffs)


def _heading_cells(t: TableCell, table: tables.Table, rc: tables.Cell) -> list[list[tables.Cell]]:
    """The readings of the cells over `rc`, any one of which may hold the test's headings. A cell that
    spans k > 1 columns and matches as a whole is read as its k copies, one reading per column (a span is
    notation for repeating the cell). One that matches by one line of several (not as a whole) has its lines
    mapped to columns by position when it has exactly k lines (line i is under column start + i); with any
    other count of lines its lines sit only under the headings that cover its whole span, not under one
    spanned column."""
    cols = table.covers[rc][1]
    if len(cols) <= 1:
        return [tables.above(table, rc)]
    cell = t.cell
    text = table.text[rc]
    lines = tables.cell_lines(text)
    if len(lines) <= 1 or ops.cell_matches(cell, text, t.max_diffs, t.cell, lines=False):
        # A span is notation for repeating the cell (laws.md): the cell is each of its copies, and the
        # headings hold when they hold over some one column it covers, not over several together.
        return [tables.above(table, rc, cols[i : i + 1]) for i in range(len(cols))]
    if len(lines) != len(cols):
        return [tables.above_all(table, rc)]
    return [
        tables.above(table, rc, cols[i : i + 1])
        for i, x in enumerate(lines)
        if ops.cell_matches(cell, x, t.max_diffs, t.cell, lines=False)
    ]


def _outer_headings(table: tables.Table, ts: tuple[tables.Table, ...]) -> list[str]:
    """The headings a nested table inherits: the cells over the cell that holds it in the table around it,
    and what that table inherits in turn, outermost first (walked iteratively, not by recursion, so deeply
    nested tables stay bounded)."""
    out: list[list[str]] = []
    seen: set[int] = set()
    while table.parent is not None:
        k, holder = table.parent
        if k in seen:
            break
        seen.add(k)
        table = ts[k]
        out.append([table.text[c] for c in tables.above(table, holder)])
    return [h for level in reversed(out) for h in level]


def _structure(
    t: TableCell,
    table: tables.Table,
    rc: tables.Cell,
    ts: tuple[tables.Table, ...] = (),
) -> list[str]:
    """Why the cell at `rc` isn't under `headings`, in `section` or in `row_groups`."""
    if not (t.headings or t.section or t.row_groups):
        return []
    out = []
    if (
        t.headings
        and not any(_under(t, table, cells) for cells in _heading_cells(t, table, rc))
        and not (
            table.parent is not None
            and ts
            and (lead := _outer_headings(table, ts))
            and any(
                _in_order(t.headings, [*lead, *(table.text[c] for c in cells)], t.max_diffs)
                for cells in _heading_cells(t, table, rc)
            )
        )
    ):
        out.append(f"not under the headings {' > '.join(t.headings)!r}")
    if t.row_groups:
        beside = [table.text[c] for c in tables.beside(table, rc)]
        if not _in_order(t.row_groups, beside, t.max_diffs):
            # A group row above (one cell across or the row's only text) is the outermost row group.
            above = tables.section(table, rc)[-1:]
            if not above or not _in_order(t.row_groups, [*above, *beside], t.max_diffs):
                out.append(f"not in the row groups {' > '.join(t.row_groups)!r}")
    if t.section:
        want = t.section
        run = tables.section(table, rc)
        groups = [table.text[c] for c in tables.beside_spanning(table, rc)]
        # A section label printed on its own line above may be written as that row's first cell instead.
        first = next((c for c in table.grid[min(table.covers[rc][0])] if c is not None), None)
        groups += [table.text[first]] if first is not None and first != rc else []
        # the nearest section row above, alone: a new group row ends the group above it
        in_run = bool(run) and ops.cell_matches(want, run[-1], t.max_diffs, t.section)
        if not in_run and not any(ops.cell_matches(want, g, t.max_diffs, t.section) for g in groups):
            out.append(f"not in the section {t.section!r} (nearest above: {' '.join(run) or 'none'!r})")
    return out


def _stand_in(table: tables.Table, c: tables.Cell, over: str) -> tables.Cell:
    """`c`, or when it's empty, the value it continues (a span written flat): to the left in a head row, above
    in a body row (`tables.reads.flat_head`, `flat_body`); `over` says which the caller asks for."""
    if any(not classes.is_blank(ch) for ch in table.text.get(c, "")) or c in table.figures:
        return c
    rows, cols = table.covers[c]
    r, k = min(rows), min(cols)
    if over == "left":
        return tables.reads.flat_head(table, r, k) or c
    return tables.reads.flat_body(table, r, k, to_head=True) or c
