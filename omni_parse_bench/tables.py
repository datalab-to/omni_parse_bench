"""HTML tables as grids of cells, for the table test types: `parse` reads every table of an output into a
`Table`; `heading`, `above`, `beside` and `section` read a cell's place off the grid.

A rewrite of olmOCR-bench's table parser (https://github.com/allenai/olmocr, Apache-2.0; see NOTICE).
"""
from __future__ import annotations

import functools
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from typing import Literal, NamedTuple

from bs4 import Comment, Declaration, Doctype, ProcessingInstruction

from omni_parse_bench import normalize, reader, switches, views

Cell = tuple[int, int]
Direction = Literal["up", "down", "left", "right"]

FIGURES = ["img", "svg", "picture", "canvas", "object", "embed", "video"]   # tags that draw something
MAX_SPAN = 1000   # a colspan or rowspan past this is read as this: no page's table is wider or longer


class Table(NamedTuple):
    """One table: each cell's text keyed by its top-left grid position, which cells are headings, and each
    cell's neighbours in the four directions:

        <table><tr><th>Year</th><th>Total</th></tr>
               <tr><td>2024</td><td>1,240</td></tr></table>

        text      {(0, 0): "Year", (0, 1): "Total", (1, 0): "2024", (1, 1): "1,240"}
        headings  {(0, 0), (0, 1)}
        up        {(1, 1): {(0, 1)}, ...}

    A cell spanning several rows or columns occupies every grid slot it covers but is stored once, so it
    can have several neighbours in one direction. A section row is a row of one label, in its first column
    followed by empty cells (`label_rows`), or merged across the table."""
    text: dict[Cell, str]
    headings: frozenset[Cell]
    up: dict[Cell, frozenset[Cell]]
    down: dict[Cell, frozenset[Cell]]
    left: dict[Cell, frozenset[Cell]]
    right: dict[Cell, frozenset[Cell]]
    grid: tuple[tuple[Cell | None, ...], ...]   # which cell covers each slot, row by row
    covers: dict[Cell, tuple[tuple[int, ...], tuple[int, ...]]]   # the rows and the columns each cell covers
    labels: dict[int, Cell]   # the section rows (`label_rows`), by row
    figures: frozenset[Cell] = frozenset()   # cells holding an image or other figure, whatever its alt text
    column_headed: bool = False   # the first row is a row of column headings (a blank corner cell allowed)
    hidden: bool = False   # the table sits in an element the page does not draw (`<template>`)
    follower: int | None = None   # the index (in `parse`'s result) of the table written right after this one


def parse(html: str) -> tuple[Table, ...]:
    """Every table in `html` with at least one cell."""
    return _parse(html, switches.on("table_grid_whatwg"), switches.on("table_html5_parse"), switches.on("stray_lt"), switches.on("table_newline_space"))


@functools.lru_cache(maxsize=16)
def _parse(html: str, whatwg: bool, html5: bool, stray_lt: bool, newline: bool) -> tuple[Table, ...]:   # keyed by the switches it reads: a verdict never outlives its rule
    out: list[Table] = []
    tags: list = []
    # Note: a soup of its own, because <br> tags are rewritten in place below.
    for tag in _fresh_soup(html, html5, stray_lt).find_all("table"):
        rows = tag.find_all("tr")
        specs = []
        for r, tr in enumerate(rows):
            in_thead = tr.find_parent("thead") is not None
            row = []
            for td in tr.find_all(["th", "td"], recursive=False):
                if newline: _newlines_to_spaces(td)
                markup = td.decode_contents()   # before the <br> tags below are read as newlines: the shared reader tells a line break from a newline
                for br in td.find_all("br"):
                    br.replace_with("\n")
                raw_rowspan = td.get("rowspan")
                # Note: rowspan="0" means "to the end of the table section".
                to_end = isinstance(raw_rowspan, str) and raw_rowspan.strip() == "0"
                rowspan = max(1, len(rows) - r) if to_end else _span(raw_rowspan)
                row.append((_text(td, markup), rowspan, _span(td.get("colspan")), td.name == "th" or in_thead,
                            td.find(FIGURES) is not None))
            specs.append(row)
        if specs and (table := _grid(specs, whatwg)):
            out.append(table)
            tags.append(tag)
    where = {id(tag): i for i, tag in enumerate(tags)}
    return tuple(t._replace(follower=where.get(id(_next_table(tag))), column_headed=_column_headed(tag),
                            hidden=_hidden(tag))
                 for t, tag in zip(out, tags, strict=True))


parse.cache_clear = _parse.cache_clear   # type: ignore[attr-defined]


_NEWLINE = re.compile(r"[ \t\r\f]*\n[ \t\r\n\f]*")


def _newlines_to_spaces(td) -> None:
    """A raw newline in a cell's source is whitespace, a space: only `<br>` and block elements make lines (T1.2).
    Text in `<pre>` and `<textarea>` keeps its newlines."""
    for node in td.find_all(string=True):
        if "\n" in node and not isinstance(node, Comment | Doctype | ProcessingInstruction | Declaration) \
                and node.find_parent(["pre", "textarea"]) is None:
            node.replace_with(_NEWLINE.sub(" ", str(node)))


def _column_headed(tag) -> bool:
    """Whether the first row of the table `tag` holds column headings and nothing else but blank cells: `<th>`
    (or `<thead>`) cells that do not say `scope=row`, perhaps after a blank corner cell. A body row led by a
    row header (`<th scope=row>`, or a `<th>` beside data) is not one."""
    rows = tag.find_all("tr")
    cells = rows[0].find_all(["th", "td"], recursive=False) if rows else []
    heads = blank = 0
    in_thead = bool(rows) and rows[0].find_parent("thead") is not None
    for td in cells:
        if td.name == "th" or in_thead:
            if str(td.get("scope", "")).strip().lower() in ("row", "rowgroup"):
                return False
            heads += 1
        elif td.get_text(strip=True) or td.find(FIGURES):
            return False
        else:
            blank += 1
    return heads > 0



_HIDDEN = ("script", "style", "template")    # what a page never shows


def _hidden(el) -> bool:
    """Whether `el` sits inside an element that is not drawn (`_HIDDEN`)."""
    return any(p.name in _HIDDEN for p in el.parents)


def _next_table(tag):
    """The table that comes next in the page as it reads, in the same table or outside any: nothing visible
    (text, an image) between them, however the markup nests them (a wrapper `<div>`, a comment, an empty
    element), or None. What is not drawn (`<script>`, `<style>`, `<template>`, tables in them) is not
    between them."""
    if _hidden(tag):
        return None
    owner = tag.find_parent("table")
    last = tag
    while getattr(last, "contents", None):
        last = last.contents[-1]
    for el in last.next_elements:
        if isinstance(el, Comment | Doctype | ProcessingInstruction | Declaration) or _hidden(el):
            continue
        if isinstance(el, str):
            if el.strip():
                return None
        elif el.name == "table":
            return el if el.find_parent("table") is owner else None
        elif el.name in FIGURES:
            return None
    return None


class CellText(str):
    """A cell's text that also keeps the cell's markup in `html`, when it holds `<sup>` or `<sub>` (else ""), so
    the shared reader can read the script boundary the flattened text loses (`10<sup>5</sup>` is `10⁵`, not `105`)."""
    html: str = ""


_SCRIPTS = re.compile(r"<(?:su[pb]|br)[\s>/]", re.I)


def _text(td, markup: str | None = None) -> str:
    """A cell's text, read the way the page's text is (`views.text`): inputs, alt text and math. `markup`: the cell's
    inner HTML as written, when `td` has been changed since (its `<br>` tags read as newlines)."""
    s = td.decode_contents()
    out = CellText(views.text(s, alt=False).strip() or views.text(s).strip())
    if _SCRIPTS.search(markup if markup is not None else s):
        out.html = markup if markup is not None else s
    return out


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


def above(table: Table, cell: Cell) -> list[Cell]:
    """The cells over `cell`'s columns, top to bottom. An empty slot in a section row (`label_rows`)
    reads as the row's label: a section header written as its label and empty cells. Any other empty
    slot reads as the nearest non-empty cell to its left in its row: a heading over several columns
    written once, beside empty cells, as a printed table shows a merged heading."""
    labels = label_rows(table)
    rows, cols = _covered(table, cell)
    out: list[Cell] = []
    for r in range(min(rows)):
        for c in cols:
            x = table.grid[r][c]
            if _empty(table, x):
                x = labels[r] if r in labels else _filled(table, ((r, j) for j in range(c - 1, -1, -1)))
            if x is not None and x != cell and x not in out: out.append(x)
    return out


def beside(table: Table, cell: Cell) -> list[Cell]:
    """The cells to the left of `cell` in its rows, left to right. An empty slot reads as the nearest
    non-empty cell above it in its column, up to the header: a row label over several rows written
    once, above empty cells, as a printed table shows a merged label."""
    rows, cols = _covered(table, cell)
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
    them closest to it ("1982" then "Age"), or [] when no section row is above it. With `repeated` (a test
    of a label), a row that writes one label that passes it in every cell (`_repeated_label`) is one too."""
    labels = label_rows(table)
    width = len(table.grid[0]) if table.grid else 0
    run: list[str] = []
    for r in range(min(_covered(table, cell)[0]) - 1, -1, -1):
        label = labels.get(r)
        if label is None:
            across = {x for x in table.grid[r] if x is not None}
            if len(across) == 1 and (x := next(iter(across)))[0] == r and table.text[x].strip() and width > 1:
                label = x
            elif repeated is not None:
                label = _repeated_label(table, r, repeated)
            if label is None and switches.on("table_section_own_cells"):
                label = _own_label(table, r)
        if label is None:
            # Note: a blank spacer row between two section rows doesn't end their run.
            if run and any(x is not None and table.text[x].strip() for x in table.grid[r]): break
            continue
        run.insert(0, table.text[label])
    return run


def _own_label(table: Table, r: int) -> Cell | None:
    """The label of row `r` read from the cells that start in it (cells a rowspan carries in do not count): one
    own cell that spans two or more columns and reaches the last one (the carried cells holding the rest), or a lone
    own cell in the first column (the reference's (ii)), or an own first cell holding the only text among two or
    more own cells. A lone one-column own cell right of a carried cell is data, not a label."""
    width = len(table.grid[0]) if table.grid else 0
    own = sorted({x for x in table.grid[r] if x is not None and x[0] == r}, key=lambda x: x[1])
    if not own: return None
    if len(own) == 1:
        cols = table.covers[own[0]][1]
        # Note: it reaches the last column when every slot right of it is a carried cell's: a colspan that overlaps
        # a rowspan holds the free slots up to it (WHATWG), and a merged label there is still the row's label.
        reaches = all(table.grid[r][c] is not None for c in range(max(cols) + 1, width))
        return own[0] if (cols[0] == 0 or (len(cols) > 1 and reaches)) and table.text[own[0]].strip() else None
    full = [x for x in own if table.text[x].strip()]
    return own[0] if len(full) == 1 and full[0] == own[0] else None


def _repeated_label(table: Table, r: int, wanted: Callable[[str], bool]) -> Cell | None:
    """The first cell of row `r` when the row writes one label in each cell instead of merging it, and
    `wanted` accepts that label: every slot is a cell that starts in the row and covers no other, and all
    fold to one string. Any other repeated row (`Yes Yes`, `0 0`) is data: only a test that names the label
    reads its row as a section."""
    row = table.grid[r]
    if len(row) < 2 or any(x is None or x[0] != r or len(table.covers[x][0]) > 1 for x in row): return None
    folded = {normalize.fold(table.text[x]) for x in row}
    return row[0] if len(folded) == 1 and "" not in folded and wanted(table.text[row[0]]) else None


def label_rows(table: Table) -> dict[int, Cell]:
    """Each row whose only text is one cell in its first column, among two or more cells starting
    in it: a section header written as its label followed by empty cells."""
    return table.labels


def _labels(text: dict[Cell, str]) -> dict[int, Cell]:
    # Note: a label further right is a heading flattened beside empty cells ("| | Univariable | |"),
    # which covers only its own column; one after a row group's label is a gap in a data row.
    starts: dict[int, list[Cell]] = {}
    for c in text: starts.setdefault(c[0], []).append(c)
    out = {}
    for r, cs in starts.items():
        full = [c for c in cs if text[c].strip()]
        if len(cs) > 1 and len(full) == 1 and full[0][1] == 0: out[r] = full[0]
    return out


def spanning_rows(table: Table, cell: Cell) -> bool:
    """Whether `cell` covers more than one row."""
    return len(_covered(table, cell)[0]) > 1


def _covered(table: Table, cell: Cell) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """The rows and the columns `cell` covers."""
    return table.covers[cell]


def _grid(specs: list[list[tuple]], whatwg: bool | None = None) -> Table | None:
    """Places cells on a grid, carrying rowspans down, then links each cell to its neighbours."""
    text: dict[Cell, str] = {}
    headings: set[Cell] = set()
    figures: set[Cell] = set()
    grid: list[list[Cell | None]] = []
    carried: list[tuple[Cell, int] | None] = []   # per column: a rowspan still running down

    def carry(col: int) -> Cell:
        cell, left = carried[col]
        carried[col] = (cell, left - 1) if left > 1 else None
        return cell

    if whatwg is None: whatwg = switches.on("table_grid_whatwg")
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
    width, height = max(used) + 1, len(grid)
    grid = [(row + [None] * width)[:width] for row in grid]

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
    steps = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}
    rel: dict[str, dict[Cell, set[Cell]]] = {d: {c: set() for c in text} for d in steps}
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if cell is None: continue
            for d, (dr, dc) in steps.items():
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
    return Table(text, frozenset(headings), *({c: frozenset(v) for c, v in rel[d].items()}
                                              for d in ("up", "down", "left", "right")),
                 tuple(tuple(row) for row in grid), covers, _labels(text), frozenset(figures))


def _place_row(r, row, carried, carry, text, headings, figures) -> list[Cell | None]:
    """One row of the grid by the WHATWG table model: the slots a rowspan still holds are taken first, then each
    cell takes the first free slot from where the last one ended. A cell that reaches over a slot already taken
    leaves it to its holder, whose rowspan is never cut short; the cell holds the free slots it covers."""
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


def _span(value: str | int | None) -> int:
    """A span attribute as a positive int up to MAX_SPAN: 1 when missing or malformed."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 1
    return min(n, MAX_SPAN) if n > 0 else 1


def _fresh_soup(html: str, html5: bool = False, stray_lt: bool = False):
    import bs4

    if not html5:
        return bs4.BeautifulSoup(html, "html.parser")
    return _soup_of(reader._parse(html, stray_lt))


def _soup_of(root):
    """The tree of the reader's html5lib parse (`reader._parse`, the WHATWG algorithm) as a soup, which this
    module walks: one parse for the reader and the tables, so a stray `<` that html.parser reads as a tag
    start (`<td><High school</td>`) cuts a cell here only where it cuts one there."""
    import bs4

    soup = bs4.BeautifulSoup("", "html.parser")

    def build(el, parent) -> None:
        if not isinstance(el.tag, str):   # a comment or processing instruction
            if el.tag is ET.Comment:
                parent.append(Comment(el.text or ""))
        else:
            tag = soup.new_tag(el.tag, attrs=dict(el.attrib))
            parent.append(tag)
            if el.text: tag.append(bs4.NavigableString(el.text))
            for child in el:
                build(child, tag)
        if el.tail: parent.append(bs4.NavigableString(el.tail))

    build(root, soup)
    return soup
