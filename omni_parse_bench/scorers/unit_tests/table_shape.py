"""The table test types `max_tables`, `empty_cell_ratio` and `no_block_in_cell`: how the output builds its
tables, not what a cell says."""

import unicodedata
from typing import NamedTuple

from omni_parse_bench import tables
from omni_parse_bench.reading import reader
from omni_parse_bench.reading.reader import htmltree

Mark = tuple[bool, str]

# A table of fewer cells than this is too small for a share of empty cells to mean anything.
MIN_CELLS = 20
EPS = 1e-9
# Block markup: an element that sets its content apart from a cell's own line. A single <br> is a line break
# within a cell and is no block; two in a row (`BR_RUN`) are a paragraph break and are.
BLOCKS = reader.CELL_BLOCK_TAGS


class MaxTables(NamedTuple):
    max_tables: int  # the most tables the output may hold


class EmptyCellRatio(NamedTuple):
    max_empty_cell_ratio: float  # the most that the cells without visible text may be of all cells


class NoBlockInCell(NamedTuple):
    """No cell holds block markup; the test has no setting."""


def max_tables(t: MaxTables, v) -> Mark:
    """The page draws at most `t.max_tables` `<table>` elements, nested ones too; a table inside a `<figure>`
    is the system's reading of the figure and is not counted. See docs/scoring/max_tables.md."""
    root = htmltree.parse_readonly(reader.visible_html(v.html, hidden=True, alt=False))
    n = 0
    stack = [(root, False)]
    while stack:
        el, in_fig = stack.pop()
        tag = el.tag
        if not isinstance(tag, str):
            continue
        if tag == "table" and not in_fig:
            n += 1
        child_fig = in_fig or tag == "figure"
        stack.extend((child, child_fig) for child in el)
    if n > t.max_tables:
        return False, f"{n} tables, more than {t.max_tables}"
    return True, ""


def _group_cells(tb) -> set:
    """The cells of the table's group-heading rows: a row of two or more cells whose first cell has visible
    text and spans nothing, and whose other cells are all empty (`2019 | | |`, a label over rows)."""

    def empty(c) -> bool:
        return _blank(tb.text[c]) and c not in tb.figures

    out: set = set()
    for row in tb.grid:
        cells = list(dict.fromkeys(c for c in row if c is not None))
        if len(cells) < 2:
            continue
        first = cells[0]
        spans_rows, spans_cols = tb.covers[first]
        if empty(first) or len(spans_rows) + len(spans_cols) != 2 or not all(empty(c) for c in cells[1:]):
            continue
        out.update(cells)
    return out


def empty_cell_ratio(t: EmptyCellRatio, v) -> Mark:
    """Each table the page draws with `MIN_CELLS` or more cells (a merged cell is one cell) is judged on its
    own: its share of cells with no visible text (white space and invisible characters only, and no image) is
    at most the ratio, and the first table over it is named. The empty cells of group-heading rows are
    excused against the filled cells outside them: with `excused` the lesser of the two counts,
    the share is `(empty - excused) / (cells - excused)`. The minimum counts all the table's cells. See
    docs/scoring/empty_cell_ratio.md. A table in a `<figure>` is not judged (max_tables.md)."""
    for n, tb in enumerate((x for x in tables.parse(v.html) if not x.hidden and not x.figured), 1):
        cells = len(tb.text)
        if cells < MIN_CELLS:
            continue
        blank = {c for c, s in tb.text.items() if _blank(s) and c not in tb.figures}
        group = _group_cells(tb)
        excused = min(len(blank & group), len(set(tb.text) - blank - group))
        empty = len(blank)
        if empty - excused > t.max_empty_cell_ratio * (cells - excused) + EPS:
            return False, (
                f"table {n}: {empty - excused} of {cells - excused} cells are empty "
                f"({(empty - excused) / (cells - excused):.0%}), more than "
                f"{t.max_empty_cell_ratio:.0%}"
            )
    return True, ""


def no_block_in_cell(t: NoBlockInCell, v) -> Mark:
    """No `<td>` or `<th>` holds an element of `BLOCKS`, or a run of two `<br>`. See
    docs/scoring/no_block_in_cell.md."""
    root = htmltree.parse_readonly(reader.visible_html(v.html, hidden=True, alt=False))
    if found := _block_in_cell(root):
        return False, found
    return True, ""


def _blank(s: str) -> bool:
    """Whether `s` shows nothing: only white space and invisible characters."""
    return all(c.isspace() or unicodedata.category(c) in ("Cf", "Cc", "Zs", "Zl", "Zp") for c in s)


def _block_in_cell(root) -> str:
    """The first block markup in a cell, named, with how many more there are; "" when there is none."""
    found: list[str] = []
    # iterative preorder walk: (el, parent, index_in_parent, nearest_cell, cell_in_fig, in_fig)
    stack = [(root, None, -1, None, False, False)]
    while stack:
        el, parent, idx, cell, cell_in_fig, in_fig = stack.pop()
        tag = el.tag
        if not isinstance(tag, str):
            continue
        if (
            (tag in BLOCKS or tag == "br")
            and cell is not None
            and not cell_in_fig
            and not (tag == "table" and in_fig)
        ):
            if tag == "br":
                if _br_run(parent, idx):
                    txt = " ".join(" ".join(cell.itertext()).split())[:60]
                    found.append(f"a <br><br> in a cell: {txt!r}")
            else:
                txt = " ".join(" ".join(cell.itertext()).split())[:60]
                found.append(f"a <{tag}> in a cell: {txt!r}")
        child_fig = in_fig or tag == "figure"
        if tag in ("td", "th"):
            child_cell, child_cell_fig = el, in_fig
        else:
            child_cell, child_cell_fig = cell, cell_in_fig
        kids = list(el)
        for i in range(len(kids) - 1, -1, -1):
            stack.append((kids[i], el, i, child_cell, child_cell_fig, child_fig))
    return found[0] + (f" (and {len(found) - 1} more)" if len(found) > 1 else "") if found else ""


def _br_run(parent, idx: int) -> bool:
    """Whether the next thing after `parent[idx]` (`<br>`), white space and comments aside, is another
    `<br>`."""
    if parent is None:
        return False
    kids = list(parent)
    br = kids[idx]
    if br.tail and br.tail.strip():
        return False
    for s in kids[idx + 1 :]:
        if not isinstance(s.tag, str):
            if s.tail and s.tail.strip():
                return False
            continue
        if _shows_nothing(s):
            if s.tail and s.tail.strip():
                return False
            continue  # an empty or blank inline element (`<span></span>`, `<b> </b>`) is transparent
        return s.tag == "br"
    return False


_DRAWS = frozenset({"img", "svg", "canvas", "video", "hr", "input", "br"} | BLOCKS)


def _shows_nothing(el) -> bool:
    """Whether `el` draws nothing: no text but blanks, and nothing in it that draws or breaks."""
    tag = el.tag
    if not isinstance(tag, str) or tag in _DRAWS or tag in ("td", "th"):
        return False
    return _blank("".join(el.itertext())) and all(
        not isinstance(k.tag, str) or k.tag not in _DRAWS for k in el.iter()
    )
