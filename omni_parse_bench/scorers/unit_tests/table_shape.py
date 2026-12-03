"""The table test types `max_tables`, `empty_cell_ratio` and `no_block_in_cell`: how the output builds its
tables, not what a cell says."""
from __future__ import annotations

import unicodedata
from typing import NamedTuple

from bs4 import Comment, NavigableString

from omni_parse_bench import tables
from omni_parse_bench.reading import reader

Mark = tuple[bool, str]

# A table of fewer cells than this is too small for a share of empty cells to mean anything.
MIN_CELLS = 20
EPS = 1e-9
# Block markup: an element that sets its content apart from a cell's own line. A single <br> is a line break
# within a cell and is no block; two in a row (`BR_RUN`) are a paragraph break and are.
BLOCKS = ("p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd", "table", "pre",
          "blockquote", "hr")


class MaxTables(NamedTuple):
    max_tables: int          # the most tables the output may hold


class EmptyCellRatio(NamedTuple):
    max_empty_cell_ratio: float   # the most that the cells without visible text may be of all cells


class NoBlockInCell(NamedTuple):
    """No cell holds block markup; the test has no setting."""


def max_tables(t: MaxTables, v) -> Mark:
    """The page draws at most `t.max_tables` `<table>` elements, nested ones too. See
    docs/scoring/max_tables.md."""
    soup = tables._fresh_soup(reader.visible_html(v.html, hidden=True, alt=False))
    if (n := len(soup.find_all("table"))) > t.max_tables:
        return False, f"{n} tables, more than {t.max_tables}"
    return True, ""


def empty_cell_ratio(t: EmptyCellRatio, v) -> Mark:
    """Each table the page draws with `MIN_CELLS` or more cells (a merged cell is one cell) is judged on its
    own: its share of cells with no visible text (white space and invisible characters only, and no image) is
    at most the ratio, and the first table over it is named. See docs/scoring/empty_cell_ratio.md."""
    for n, tb in enumerate((x for x in tables.parse(v.html) if not x.hidden), 1):
        cells = len(tb.text)
        empty = sum(_blank(s) and c not in tb.figures for c, s in tb.text.items())
        if cells >= MIN_CELLS and empty > t.max_empty_cell_ratio * cells + EPS:
            return False, (f"table {n}: {empty} of {cells} cells are empty ({empty / cells:.0%}), more than "
                           f"{t.max_empty_cell_ratio:.0%}")
    return True, ""


def no_block_in_cell(t: NoBlockInCell, v) -> Mark:
    """No `<td>` or `<th>` holds an element of `BLOCKS`, or a run of two `<br>`. See
    docs/scoring/no_block_in_cell.md."""
    soup = tables._fresh_soup(reader.visible_html(v.html, hidden=True, alt=False))
    if found := _block_in_cell(soup):
        return False, found
    return True, ""


def _blank(s: str) -> bool:
    """Whether `s` shows nothing: only white space and invisible characters."""
    return all(c.isspace() or unicodedata.category(c) in ("Cf", "Cc", "Zs", "Zl", "Zp") for c in s)


def _block_in_cell(soup) -> str:
    """The first block markup in a cell, named, with how many more there are; "" when there is none."""
    found: list[str] = []
    for el in soup.find_all(list(BLOCKS) + ["br"]):
        cell = el.find_parent(["td", "th"])
        if cell is None:
            continue
        if el.name == "br":
            if not _br_run(el):
                continue
            name = "<br><br>"
        else:
            name = f"<{el.name}>"
        found.append(f"a {name} in a cell: {cell.get_text(' ', strip=True)[:60]!r}")
    return found[0] + (f" (and {len(found) - 1} more)" if len(found) > 1 else "") if found else ""


def _br_run(br) -> bool:
    """Whether the next thing after `br`, white space and comments aside, is another `<br>`."""
    for s in br.next_siblings:
        if isinstance(s, Comment) or (isinstance(s, NavigableString) and not s.strip()):
            continue
        return getattr(s, "name", None) == "br"
    return False
