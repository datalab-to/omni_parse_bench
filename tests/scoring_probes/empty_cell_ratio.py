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


def rows_table(rows):
    return (
        "<p>Results</p><table>"
        + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
        + "</table>"
    )


GROUPED = rows_table(
    [
        row
        for g in range(5)
        for row in ([f"G{g}", "", "", ""], *([f"v{g}{i}{j}" for j in range(4)] for i in range(3)))
    ]
)
VALUES_BLANKED = rows_table(
    [row for g in range(5) for row in ([f"G{g}", "", "", ""], *([f"v{g}{i}", "", "", ""] for i in range(3)))]
)
YEAR_ROWS = rows_table([[str(1900 + i), "", "", ""] for i in range(500)])

TABLES = [
    table(
        "empty-cell-ratio-ignored",
        empty_cell_ratio(
            "ec-figure-table",
            "I",
            "an empty table inside a figure is the figure's reading, no table of the page",
            "<p>Results</p><figure>" + grid(4, 6)[len("<p>Results</p>") :] + "</figure>",
            0.0,
            show="a figure holding a table of 24 empty cells",
        ),
        empty_cell_ratio(
            "ec-few-cells",
            "I",
            "fewer than 20 cells in all: too few to judge, however empty",
            grid(3, 6),
            0.0,
            show="a table of 3 rows of 6 empty cells (18)",
        ),
        empty_cell_ratio(
            "ec-at-ratio",
            "I",
            "exactly the ratio: it is a most",
            grid(4, 5, filled=10),
            0.5,
            show="a table of 4 rows of 5 cells, 10 empty",
        ),
        empty_cell_ratio(
            "ec-small-tables",
            "I",
            "two tables of 10 cells, one empty: each is under 20 cells, so none is judged",
            grid(2, 5, filled=10) + grid(2, 5),
            0.5,
            show="two tables of 10 cells, one full and one empty",
        ),
        empty_cell_ratio(
            "ec-image-cell",
            "I",
            "a cell that holds only an image is not empty",
            "<p>Results</p>" + "<table>" + "<tr><td><img src='a.png'></td></tr>" * 20 + "</table>",
            0.0,
            show="a table of 20 cells that each hold an image",
        ),
        empty_cell_ratio(
            "ec-group-rows",
            "I",
            "group-heading rows (a label, then empty cells) are left out of the count",
            GROUPED,
            0.1,
            show="5 group rows of a label and 3 empty cells over 15 rows of 4 filled cells",
        ),
        empty_cell_ratio(
            "ec-blank-page",
            "I",
            "no output at all, on a page with a `page_near_empty` test",
            "",
            0.5,
            blank=True,
        ),
        empty_cell_ratio(
            "ec-no-output", "I", "no output at all: nothing written is nothing wrong written", "", 0.5
        ),
    ),
    table(
        "empty-cell-ratio-blind",
        empty_cell_ratio(
            "ec-filler-cells",
            "B",
            "cells filled with filler text: they have visible text",
            grid(4, 5, filled=20),
            0.0,
            show="a table of 20 cells each holding `v0`, `v1`, ...",
        ),
        empty_cell_ratio(
            "ec-split-cells",
            "B",
            "a table split in many small tables, each under 20 cells",
            "<p>Results</p>" + "".join(ONE.format("") for _ in range(30)),
            0.5,
            show="30 one-cell tables, all empty",
        ),
    ),
    table(
        "empty-cell-ratio-penalized",
        empty_cell_ratio(
            "ec-bloat",
            "P",
            "a grid mostly of empty cells",
            grid(5, 8, filled=4),
            0.5,
            why=True,
            show="a table of 5 rows of 8 cells, 36 empty",
        ),
        empty_cell_ratio(
            "ec-per-table",
            "P",
            "one bloated table among good ones: tables are judged one by one",
            grid(5, 8, filled=40) + grid(5, 8, filled=4),
            0.5,
            why=True,
            show="a table of 40 filled cells, then a table of 40 cells with 36 empty",
        ),
        empty_cell_ratio(
            "ec-span-slots",
            "P",
            "a blank cell spanning a whole row counts the slots it covers, as its repeats do",
            "<p>Results</p><table>"
            + "<tr><td>a</td><td>b</td><td>c</td><td>d</td></tr>" * 4
            + "<tr><td colspan=4></td></tr></table>",
            0.1,
            show="4 rows of 4 filled cells, then one blank cell spanning 4 slots",
        ),
        empty_cell_ratio(
            "ec-no-visible-text",
            "P",
            "cells with white space, a no-break space or a zero-width space are empty",
            grid(4, 5, cell="<td>&nbsp;</td>"),
            0.5,
            show="a table of 20 cells of `&nbsp;`",
        ),
        empty_cell_ratio(
            "ec-group-values-blank",
            "P",
            "the same table with its values blanked: no filled cell is outside a group row, so "
            "no empty cell is excused",
            VALUES_BLANKED,
            0.1,
            show="5 group rows over 15 rows of a label and 3 empty cells",
        ),
        empty_cell_ratio(
            "ec-year-rows",
            "P",
            "500 rows of a year and empty cells: group rows excuse nothing without filled cells beside them",
            YEAR_ROWS,
            0.5,
            show="500 rows of `year | | |`",
        ),
    ),
]
