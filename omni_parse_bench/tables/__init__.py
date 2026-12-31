"""HTML tables as `Table` grids built from `reader.read(html).tables`, with grid queries re-exported from
`tables.reads`.

A rewrite of olmOCR-bench's table parser (https://github.com/allenai/olmocr, Apache-2.0; see NOTICE).
"""

from omni_parse_bench import page
from omni_parse_bench.chain.core import cell_blank
from omni_parse_bench.reading import classes, ucd, views
from omni_parse_bench.reading.reader import BREAK, SPACE, SYM, WRAP
from omni_parse_bench.tables import grid as tablegrid
from omni_parse_bench.tables.grid import Cell, Direction, Table
from omni_parse_bench.tables.reads import (
    above,
    above_all,
    beside,
    beside_spanning,
    heading,
    section,
)

__all__ = [
    "Cell",
    "CellText",
    "Direction",
    "Table",
    "above",
    "above_all",
    "beside",
    "beside_spanning",
    "cell_lines",
    "grids",
    "heading",
    "of",
    "parse",
    "section",
]


class CellText(str):
    """Cell text carrying its token range (`span`, `own_spans`) on the reading's tokens (`base`)."""

    span: tuple[int, int] | None = None
    own_spans: tuple[tuple[int, int], ...] | None = None
    base: object = None


def of(reading) -> tuple[Table, ...]:
    """Every non-empty table of the one reading: its tables and their cells' token ranges (`Reading.tables`),
    each cell's text carrying its range (`CellText.span`) on the reading's tokens (`CellText.base`)."""
    return reading.tokens().table_grids


def parse(html: str | views.Html) -> tuple[Table, ...]:
    """Every non-empty table in `html`, read through the one reading (`tables.of(page.reading_of(html))`)."""
    return of(page.reading_of(html))


def grids(base) -> tuple[Table, ...]:
    """Build the placed `Table` grids for a reading's token list."""
    doc_tables = base.tables
    if not doc_tables:
        return ()
    toks = base
    doc_text = base.text
    nested_spans: dict[tuple[int, int, int], list[tuple[int, int]]] = {}
    for ti in doc_tables:
        if ti.parent is not None and ti.cells:
            lo = min(c.first for c in ti.cells)
            hi = max(c.last for c in ti.cells)
            if lo < hi:
                nested_spans.setdefault(ti.parent, []).append((lo, hi))
    out: list[Table] = []
    kept = []

    for ti in doc_tables:
        if not ti.cells:
            continue
        cells: list[tablegrid.PlacedCell] = []
        for tc in ti.cells:
            ct = _cell_text(tc, doc_text, toks)
            ct.span, ct.base = (tc.first, tc.last), base
            ct.own_spans = _own_spans(tc.first, tc.last, nested_spans.get((ti.id, tc.row, tc.col)))
            blank = cell_blank(toks[tc.first : tc.last])
            bold = bold_cell(toks[tc.first : tc.last])
            labelled = not cell_blank(toks[tc.first : tc.last], keep_struck=True)
            cells.append(
                tablegrid.PlacedCell(
                    tc.row,
                    tc.col,
                    tc.rowspan,
                    tc.colspan,
                    ct,
                    tc.header,
                    tc.has_figure,
                    blank,
                    bold,
                    labelled,
                )
            )
        if (placed := tablegrid.place_cells(cells)) is not None:
            out.append(_build_table(placed))
            kept.append(ti)

    where = {ti.id: i for i, ti in enumerate(kept)}
    result: list[Table] = []
    for t, ti in zip(out, kept, strict=True):
        parent = None
        if ti.parent is not None:
            owner, row, col = ti.parent
            if owner in where and (row, col) in out[where[owner]].covers:
                parent = (where[owner], (row, col))
        result.append(
            t._replace(
                hidden=ti.hidden,
                figured=ti.in_figure,
                parent=parent,
            )
        )
    return tuple(result)


# --------------------------------------------------------------------------------------------- helpers


def _own_spans(
    first: int, last: int, children: list[tuple[int, int]] | None
) -> tuple[tuple[int, int], ...]:
    """Token spans of a cell excluding any direct child tables nested inside it."""
    if first >= last:
        return ()
    if not children:
        return ((first, last),)
    pos = first
    parts: list[tuple[int, int]] = []
    for lo, hi in sorted(children):
        if pos < lo:
            parts.append((pos, lo))
        if hi > pos:
            pos = hi
    if pos < last:
        parts.append((pos, last))
    return tuple(parts)


def bold_cell(tokens: list) -> bool:
    """Whether the cell is written in bold: it has a letter or digit, and every token that has one is bold."""
    carriers = [
        t
        for t in tokens
        if any(ucd.isalnum(ch) for ch in t.canon) and not (t.markup & classes.STRIKE_MARKUP)
    ]
    return bool(carriers) and all(t.markup & classes.BOLD_MARKUP for t in carriers)


def _cell_text(tc, doc_text: str, toks: list) -> CellText:
    """Build a cell's `CellText` from its `TableCell` record in `reader.read(html)`."""
    return CellText(doc_text[toks[tc.first].start : toks[tc.last - 1].end] if tc.first < tc.last else "")


def cell_lines(got: str) -> list[str]:
    """The non-blank lines of a cell from its reading's tokens (each a `CellText` carrying its sub-span
    and `base`), or plain newline-split lines when `got` has no reading span."""
    if not isinstance(got, CellText) or got.span is None or got.base is None:
        return [x for x in views.lines(got) if any(not classes.is_blank(c) for c in x)]
    base = got.base
    toks = base
    doc_text = base.text
    spans = (got.span,) if got.own_spans is None else got.own_spans
    out: list[str] = []
    for first, last in spans:
        start = first
        for i in range(first, last + 1):
            cont = i < last and toks[i].cls == WRAP
            if i == last or toks[i].cls == BREAK or cont:
                s, e = start, (i + 1 if cont else i)
                while s < e and toks[s].cls == SPACE:
                    s += 1
                while e > s and toks[e - 1].cls == SPACE:
                    e -= 1
                if s < e:
                    parts_plain = []
                    pos = toks[s].start
                    for tk in toks[s:e]:
                        if tk.cls == SYM and tk.text in classes.READER_MARKS:
                            if tk.start > pos:
                                parts_plain.append(doc_text[pos : tk.start])
                            parts_plain.append(" ")
                            pos = tk.end
                    if toks[e - 1].end > pos:
                        parts_plain.append(doc_text[pos : toks[e - 1].end])
                    plain = classes.trim_blanks("".join(parts_plain))
                    if plain:
                        line = CellText(plain)
                        if not cont:
                            line.span, line.base = (s, e), base
                        out.append(line)
                start = i + 1
    return out


def _build_table(placed: tablegrid.PlacedGrid) -> Table:
    """Link neighbors and compute section-label rows for a placed grid."""
    rel, covers = tablegrid.links(placed.text, placed.grid)
    return Table(
        placed.text,
        frozenset(placed.headings),
        *rel,
        tuple(map(tuple, placed.grid)),
        covers,
        _labels(placed.text, placed.grid, placed.labelled),
        frozenset(placed.figures),
        frozenset(placed.blank),
    )


def _labels(
    text: dict[Cell, str],
    grid: list[list[Cell | None]],
    labelled: set[Cell] | frozenset[Cell] = frozenset(),
) -> dict[int, Cell]:
    """The group rows: a row is a group row with label `s` when its first slot holds `s` and every other
    slot holds `s` or nothing, a cell a rowspan carries down being the content of every slot it covers
    (laws.md, "A span is notation for repeating the cell"). So the label may span the table, be continued by
    blank slots, or be written in every slot, and a row that holds another carried cell is none. This is the
    one definition of a group row: `section` and the row groups both read it. A slot holds nothing when it is
    missing or blank by the one rule (`chain.core.cell_blank`)."""
    width = len(grid[0]) if grid else 0
    out: dict[int, Cell] = {}

    def has_label(x: Cell) -> bool:
        """A label: not blank by the one rule (`chain.core.cell_blank`), read with its struck run kept."""
        return x in labelled

    if width <= 1:
        return out
    for r, row in enumerate(grid):
        first = row[0]
        if first is None or not has_label(first):
            continue  # a group row has a label: a lone dash is a blank cell, not one
        label = text[first]
        if all(
            x is None or x == first or not has_label(x) or tablegrid.cell_equal(text[x], label)
            for x in row[1:]
        ):
            out[r] = first
    return out
