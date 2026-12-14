"""HTML tables as `Table` grids built from `reader.read(html).tables`, with grid queries re-exported from
`tables.reads`.

A rewrite of olmOCR-bench's table parser (https://github.com/allenai/olmocr, Apache-2.0; see NOTICE).
"""

import functools

from omni_parse_bench.reading import fold, reader
from omni_parse_bench.reading.reader import htmltree, records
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
    "heading",
    "parse",
    "section",
]


class CellText(str):
    """Cell text carrying its inner markup (`html`) when it holds script/block/math markup or differs from
    plain text, plus `line_break_html` when a line-end hyphen spans a raw newline."""

    html: str = ""
    line_break_html: str = ""


@functools.lru_cache(maxsize=16)
def parse(html: str) -> tuple[Table, ...]:
    """Every non-empty table in `html`, built from `reader.read(html).tables`."""
    doc = reader.read(html)
    if not doc.tables:
        return ()
    toks = doc.tokens
    doc_text = doc.text
    memo: dict[int, str] = {}
    out: list[Table] = []
    kept: list[tuple[records.TableInfo, dict[int, str]]] = []

    for ti in doc.tables:
        if not ti.cells:
            continue
        max_row = max(tc.row for tc in ti.cells)
        specs: list[list[tuple]] = [[] for _ in range(max_row + 1)]
        row0_texts: dict[int, str] = {}
        for tc in ti.cells:
            ct = _cell_text(tc, doc_text, toks, memo)
            if tc.row == 0:
                row0_texts[tc.col] = ct
            specs[tc.row].append((ct, tc.rowspan, tc.colspan, tc.header, tc.has_figure))
        if (table := _grid(specs)) is not None:
            out.append(table)
            kept.append((ti, row0_texts))

    where = {ti.id: i for i, (ti, _) in enumerate(kept)}
    result: list[Table] = []
    for t, (ti, row0_texts) in zip(out, kept, strict=True):
        parent = None
        if ti.parent is not None and ti.parent[0] in where:
            k = where[ti.parent[0]]
            holder = (ti.parent[1], ti.parent[2])
            if holder in out[k].covers:
                parent = (k, holder)
        follower = where.get(ti.next_table_id) if not ti.hidden else None
        result.append(
            t._replace(
                follower=follower,
                column_headed=_column_headed(ti, row0_texts),
                hidden=ti.hidden,
                figured=ti.in_figure,
                parent=parent,
            )
        )
    return tuple(result)


# --------------------------------------------------------------------------------------------- helpers


def _cell_text(tc, doc_text: str, toks: list, memo: dict[int, str]) -> CellText:
    """Build a cell's `CellText` from its `TableCell` record in `reader.read(html)`."""
    plain = doc_text[toks[tc.first].start : toks[tc.last - 1].end].strip() if tc.first < tc.last else ""
    markup, lb_html = htmltree.cell_markup(tc.element, memo)
    out = CellText(plain)
    if plain != markup.strip() or tc.has_markup:
        out.html = markup
    out.line_break_html = lb_html
    return out


def _column_headed(ti, row0_texts: dict[int, str]) -> bool:
    """Whether row 0 holds only column headings (`<th>` or `<thead>`, not `scope=row`/`rowgroup`) and
    optional blank non-figure cells."""
    heads = 0
    for tc in ti.cells:
        if tc.row != 0:
            continue
        if tc.header:
            if fold.fold_case(tc.scope) in ("row", "rowgroup"):
                return False
            heads += 1
        elif row0_texts.get(tc.col, "") or tc.has_figure:
            return False
    return heads > 0


def _grid(specs: list[list[tuple]]) -> Table | None:
    """Place cells onto a grid, link neighbors, and compute section-label rows."""
    placed = tablegrid.place(specs)
    if placed is None:
        return None
    text, headings, figures, grid = placed
    rel, covers = tablegrid.links(text, grid)
    return Table(
        text, frozenset(headings), *rel, tuple(map(tuple, grid)), covers, _labels(text), frozenset(figures)
    )


def _labels(text: dict[Cell, str]) -> dict[int, Cell]:
    """Rows whose sole non-empty cell sits in column 0 among two or more cells (a section-header row)."""
    # A sole label past column 0 is a flattened column heading or a gapped data row, not a section row.
    count: dict[int, int] = {}
    full_cell: dict[int, Cell | None] = {}
    for c, v in text.items():
        r = c[0]
        count[r] = count.get(r, 0) + 1
        if v.strip():
            full_cell[r] = None if r in full_cell else c
    return {r: c for r, c in full_cell.items() if c is not None and c[1] == 0 and count[r] > 1}
