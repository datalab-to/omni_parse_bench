# ruff: noqa: E501
"""Cases for docs/scoring/empty_cell_ratio.md."""
from cases import empty_cell_ratio, table



def grid(rows, cols, filled=0, cell="<td>{}</td>"):
    """A table of `rows` x `cols` cells, the first `filled` of them holding text, after a paragraph (an output
    of empty cells alone is no output)."""
    n, out = 0, []
    for _ in range(rows):
        row = []
        for _ in range(cols):
            row.append(cell.format(f"v{n}" if n < filled else ""))
            n += 1
        out.append("<tr>" + "".join(row) + "</tr>")
    return "<p>Results</p><table>" + "".join(out) + "</table>"


ONE = "<table><tr><td>{}</td></tr></table>"

TABLES = [
    table(
        "empty-cell-ratio-ignored",
        empty_cell_ratio("ec-few-cells", "I", "fewer than 20 cells in all: too few to judge, however empty", grid(3, 6), 0.0,
                         show="a table of 3 rows of 6 empty cells (18)"),
        empty_cell_ratio("ec-at-ratio", "I", "exactly the ratio: it is a most", grid(4, 5, filled=10), 0.5,
                         show="a table of 4 rows of 5 cells, 10 empty"),
        empty_cell_ratio("ec-small-tables", "I", "two tables of 10 cells, one empty: each is under 20 cells, so none is judged", grid(2, 5, filled=10) + grid(2, 5), 0.5,
                         show="two tables of 10 cells, one full and one empty"),
        empty_cell_ratio("ec-image-cell", "I", "a cell that holds only an image is not empty", "<p>Results</p>" + "<table>" + "<tr><td><img src='a.png'></td></tr>" * 20 + "</table>", 0.0,
                         show="a table of 20 cells that each hold an image"),
        empty_cell_ratio("ec-blank-page", "I", "no output at all, on a page with a `page_near_empty` test", "", 0.5, blank=True),
    ),
    table(
        "empty-cell-ratio-blind",
        empty_cell_ratio("ec-filler-cells", "B", "cells filled with filler text: they have visible text", grid(4, 5, filled=20), 0.0,
                         show="a table of 20 cells each holding `v0`, `v1`, ..."),
        empty_cell_ratio("ec-split-cells", "B", "a table split in many small tables, each under 20 cells", "<p>Results</p>" + "".join(ONE.format("") for _ in range(30)), 0.5,
                         show="30 one-cell tables, all empty"),
    ),
    table(
        "empty-cell-ratio-penalized",
        empty_cell_ratio("ec-bloat", "P", "a grid mostly of empty cells", grid(5, 8, filled=4), 0.5, why=True,
                         show="a table of 5 rows of 8 cells, 36 empty"),
        empty_cell_ratio("ec-per-table", "P", "one bloated table among good ones: tables are judged one by one", grid(5, 8, filled=40) + grid(5, 8, filled=4), 0.5, why=True,
                         show="a table of 40 filled cells, then a table of 40 cells with 36 empty"),
        empty_cell_ratio("ec-no-visible-text", "P", "cells with white space, a no-break space or a zero-width space are empty", grid(4, 5, cell="<td>&nbsp;</td>"), 0.5,
                         show="a table of 20 cells of `&nbsp;`"),
        empty_cell_ratio("ec-no-output", "P", "no output at all, on a page that is not blank", "", 0.5, why=True),
    ),
]
