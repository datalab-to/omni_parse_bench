"""Table grid model: `Table`, cell placement (`place`, `place_cells`), and directional neighbor linking
(`links`).

Pure grid structure with no HTML parsing; cell slots come from the one reading (`Reading.tables`).
"""

from collections.abc import Sequence
from typing import Literal, NamedTuple

from omni_parse_bench import chain
from omni_parse_bench.chain.core import cell_blank
from omni_parse_bench.reading import caps
from omni_parse_bench.reading.reader import tokenize

__all__ = [
    "Cell",
    "Direction",
    "PlacedCell",
    "PlacedGrid",
    "Table",
    "cell_equal",
    "head_line",
    "links",
    "place",
    "place_cells",
]

Cell = tuple[int, int]
Direction = Literal["up", "down", "left", "right"]
_MIN_SPEC_FIELDS = 4
_MAX_SPEC_FIELDS = 8
_OPT_SPEC_FIELDS = 4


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
    blank: frozenset[Cell] = frozenset()
    hidden: bool = False
    figured: bool = False
    parent: tuple[int, Cell] | None = None


class PlacedCell(NamedTuple):
    """Pre-placed cell specification from `reader.read(html)` with `(row, col)` already assigned."""

    row: int
    col: int
    rowspan: int
    colspan: int
    text: str
    header: bool
    figure: bool
    blank: bool
    bold: bool
    labelled: bool


class PlacedGrid(NamedTuple):
    """Result of placing cells onto a rectangular grid."""

    text: dict[Cell, str]
    headings: set[Cell]
    figures: set[Cell]
    blank: set[Cell]
    grid: list[list[Cell | None]]
    labelled: set[Cell]


def place_cells(cells: list[PlacedCell]) -> PlacedGrid | None:
    """Place pre-positioned `PlacedCell` records directly onto a rectangular grid without re-running
    `htmltree.GridPlacer`."""
    if not cells:
        return None
    height = max(c.row + c.rowspan for c in cells)
    width = max(c.col + c.colspan for c in cells)
    if width == 0:
        return None
    text: dict[Cell, str] = {}
    headings: set[Cell] = set()
    figures: set[Cell] = set()
    blank: set[Cell] = set()
    bold: set[Cell] = set()
    labelled: set[Cell] = set()
    grid: list[list[Cell | None]] = [[None] * width for _ in range(height)]
    for spec in cells:
        cell = (spec.row, spec.col)
        text[cell] = spec.text
        if spec.header:
            headings.add(cell)
        if spec.figure:
            figures.add(cell)
        if spec.blank:
            blank.add(cell)
        if spec.bold:
            bold.add(cell)
        if spec.labelled:
            labelled.add(cell)
        for r in range(spec.row, spec.row + spec.rowspan):
            row = grid[r]
            for c in range(spec.col, spec.col + spec.colspan):
                if row[c] is None:
                    row[c] = cell
    headings |= _bold_heads(grid, blank, bold)
    return PlacedGrid(text, headings, figures, blank, grid, labelled)


def _parse_spec(spec: tuple) -> tuple[str, int, int, bool, bool, bool, bool, bool]:
    """Validate and normalize one row-spec tuple for `place`, clamping spans to `caps.MAX_SPAN`."""
    if not (_MIN_SPEC_FIELDS <= len(spec) <= _MAX_SPEC_FIELDS):
        raise ValueError(
            f"cell spec must have {_MIN_SPEC_FIELDS} to {_MAX_SPEC_FIELDS} fields, "
            f"got {len(spec)}: {spec!r}"
        )
    text, rowspan, colspan, is_heading, *rest = spec
    if not isinstance(text, str):
        raise ValueError(f"cell text must be a str, got {type(text).__name__}: {text!r}")
    if (
        isinstance(rowspan, bool)
        or isinstance(colspan, bool)
        or not isinstance(rowspan, int)
        or not isinstance(colspan, int)
        or rowspan < 1
        or colspan < 1
    ):
        raise ValueError(
            f"rowspan and colspan must be integers >= 1, got ({rowspan!r}, {colspan!r})"
        )
    rowspan = min(rowspan, caps.MAX_SPAN)
    colspan = min(colspan, caps.MAX_SPAN)
    has_fig, raw_blank, raw_bold, raw_labelled = (*rest, None, None, None, None)[:_OPT_SPEC_FIELDS]
    has_figure = bool(has_fig)
    is_blank = (not has_figure and cell_blank(tokenize(text))) if raw_blank is None else bool(raw_blank)
    is_bold = bool(raw_bold)
    is_labelled = (not is_blank) if raw_labelled is None else bool(raw_labelled)
    return text, rowspan, colspan, bool(is_heading), has_figure, is_blank, is_bold, is_labelled


def place(specs: Sequence[Sequence[tuple]]) -> PlacedGrid | None:
    """Place cell spec rows `(text, rowspan, colspan, is_heading[, has_figure[, blank[, bold[, labelled]]]])`
    onto a rectangular `PlacedGrid` via `place_cells`, returning `None` when the table has no cells.

    `rowspan` and `colspan` must be integers >= 1 (HTML's `rowspan="0"` to-the-end shorthand is not
    accepted) and are clamped to `caps.MAX_SPAN`. Omitted or `None` `blank` uses the scorer's
    `cell_blank(tokenize(text))` rule (False when `has_figure` is true), and `labelled` defaults to
    `not blank`. Rows (or the first column) with two or more slots whose every non-blank cell is `bold`
    promote those cells to `headings`. Raises `ValueError` for invalid spec lengths, non-string `text`,
    or invalid spans."""
    carried: list[int] = []
    cells: list[PlacedCell] = []
    for r, row in enumerate(specs):
        slots = [left > 0 for left in carried]
        carried = [max(0, left - 1) for left in carried]
        col = 0
        for spec in row:
            text, rowspan, colspan, is_heading, has_figure, is_blank, is_bold, is_labelled = (
                _parse_spec(spec)
            )
            while col < len(slots) and slots[col]:
                col += 1
            end = col + colspan
            if end > len(slots):
                slots.extend([False] * (end - len(slots)))
            if end > len(carried):
                carried.extend([0] * (end - len(carried)))
            for c in range(col, end):
                if not slots[c]:
                    slots[c] = True
                    carried[c] = rowspan - 1
            cells.append(
                PlacedCell(
                    r,
                    col,
                    rowspan,
                    colspan,
                    text,
                    is_heading,
                    has_figure,
                    is_blank,
                    is_bold,
                    is_labelled,
                )
            )
            col = end
    return place_cells(cells)


def _bold_heads(grid: list[list[Cell | None]], blank: set[Cell], bold: set[Cell]) -> set[Cell]:
    """The cells of the head rows and the head column written in bold: a row (or the first column) of two or
    more slots whose every non-blank cell is bold, with at least one (docs/scoring/laws.md, head cells). A
    single bold cell among plain ones is a value, not a head."""
    heads: set[Cell] = set()
    lines = [row for row in grid] + [[row[0] for row in grid if row]]
    for line in lines:
        slots = [c for c in line if c is not None]
        shown = {c for c in slots if c not in blank}
        if head_line(len(slots), bool(shown), shown <= bold):
            heads |= shown
    return heads


def head_line(slots: int, shown: bool, all_bold: bool) -> bool:
    """Whether a row (or the first column) is a head line written in bold: two or more slots, a
    non-blank cell, every non-blank cell bold. The one definition: `_bold_heads` and the blank-field reader
    both ask it."""
    return slots > 1 and shown and all_bold


def links(
    text: dict[Cell, str], grid: list[list[Cell | None]]
) -> tuple[
    tuple[dict[Cell, frozenset[Cell]], ...],
    dict[Cell, tuple[tuple[int, ...], tuple[int, ...]]],
]:
    """Compute each cell's `(up, down, left, right)` neighbor sets and `(rows, cols)` cover spans in two
    linear sweeps (`O(H * W)`): one left-to-right pass per row (`left`/`right`) and one top-to-bottom pass
    per column (`up`/`down`)."""
    height = len(grid)
    width = len(grid[0]) if grid else 0

    rel_up: dict[Cell, set[Cell]] = {c: set() for c in text}
    rel_down: dict[Cell, set[Cell]] = {c: set() for c in text}
    rel_left: dict[Cell, set[Cell]] = {c: set() for c in text}
    rel_right: dict[Cell, set[Cell]] = {c: set() for c in text}
    rows_of: dict[Cell, set[int]] = {}
    cols_of: dict[Cell, set[int]] = {}

    for r, row in enumerate(grid):
        prev: Cell | None = None
        for c, cell in enumerate(row):
            if cell is None:
                continue
            rows_of.setdefault(cell, set()).add(r)
            cols_of.setdefault(cell, set()).add(c)
            if prev is not None and prev != cell:
                rel_left[cell].add(prev)
                rel_right[prev].add(cell)
            prev = cell

    for c in range(width):
        prev = None
        for r in range(height):
            cell = grid[r][c]
            if cell is None:
                continue
            if prev is not None and prev != cell:
                rel_up[cell].add(prev)
                rel_down[prev].add(cell)
            prev = cell

    covers = {x: (tuple(sorted(rows_of[x])), tuple(sorted(cols_of[x]))) for x in rows_of}
    return tuple(
        {c: frozenset(v) if v else _EMPTY for c, v in d.items()}
        for d in (rel_up, rel_down, rel_left, rel_right)
    ), covers


_EMPTY: frozenset[Cell] = frozenset()


def _tokens_of(base: object, spans: tuple[tuple[int, int], ...] | None, span: tuple[int, int]) -> list:
    if spans is None:
        return chain.view(base, *span)
    if not spans:
        return []
    if len(spans) == 1:
        return chain.view(base, *spans[0])
    return [t for lo, hi in spans for t in chain.view(base, lo, hi)]


def cell_equal(a: str, b: str) -> bool:
    """Whether two cells hold the same text: via `chain.equal` on their own token spans (excluding nested
    tables) on the one reading."""
    oa, ob = a.own_spans, b.own_spans
    return chain.equal(_tokens_of(a.base, oa, a.span), _tokens_of(b.base, ob, b.span), chain.WORDS, 0)
