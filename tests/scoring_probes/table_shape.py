# ruff: noqa: E501
"""Cases for docs/scoring/table_shape.md."""
from cases import table, table_shape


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
        "table-shape-ignored",
        table_shape("ts-few-cells", "I", "fewer than 20 cells in all: too few to judge, however empty", grid(3, 6), ratio=0.0,
                    show="a table of 3 rows of 6 empty cells (18)"),
        table_shape("ts-at-ratio", "I", "exactly the ratio: it is a most", grid(4, 5, filled=10), ratio=0.5,
                    show="a table of 4 rows of 5 cells, 10 empty"),
        table_shape("ts-small-tables", "I", "two tables of 10 cells, one empty: each is under 20 cells, so none is judged", grid(2, 5, filled=10) + grid(2, 5), ratio=0.5,
                    show="two tables of 10 cells, one full and one empty"),
        table_shape("ts-image-cell", "I", "a cell that holds only an image is not empty", "<p>Results</p>" + "<table>" + "<tr><td><img src='a.png'></td></tr>" * 20 + "</table>", ratio=0.0,
                    show="a table of 20 cells that each hold an image"),
        table_shape("ts-inline", "I", "inline markup and one line break in a cell", "<table><tr><td>a <b>b</b><sup>1</sup><br>c <code>d</code></td></tr></table>", blocks=True),
        table_shape("ts-block-outside", "I", "block markup outside every cell", "<p>x</p><div>y</div><table><tr><th>h</th></tr></table>", blocks=True),
        table_shape("ts-two-tables", "I", "two tables, when two are allowed", ONE.format("a") + ONE.format("b"), tables=2),
        table_shape("ts-no-table", "I", "no table at all, when none is allowed", "<p>Plain text only.</p>", tables=0),
        table_shape("ts-blank-page", "I", "no output at all, on a page with a `page_near_empty` test", "", tables=0, blank=True),
    ),
    table(
        "table-shape-blind",
        table_shape("ts-filler-cells", "B", "cells filled with filler text: they have visible text", grid(4, 5, filled=20), ratio=0.0,
                    show="a table of 20 cells each holding `v0`, `v1`, ..."),
        table_shape("ts-split-cells", "B", "a table split in many small tables, none with a block", "".join(ONE.format("x") for _ in range(30)), blocks=True, ratio=0.5,
                    show="30 one-cell tables"),
    ),
    table(
        "table-shape-penalized",
        table_shape("ts-bloat", "P", "a grid mostly of empty cells", grid(5, 8, filled=4), ratio=0.5, why=True,
                    show="a table of 5 rows of 8 cells, 36 empty"),
        table_shape("ts-per-table", "P", "one bloated table among good ones: tables are judged one by one", grid(5, 8, filled=40) + grid(5, 8, filled=4), ratio=0.5, why=True,
                    show="a table of 40 filled cells, then a table of 40 cells with 36 empty"),
        table_shape("ts-no-visible-text", "P", "cells with white space, a no-break space or a zero-width space are empty", grid(4, 5, cell="<td>&nbsp;</td>"), ratio=0.5,
                    show="a table of 20 cells of `&nbsp;`"),
        table_shape("ts-no-output", "P", "no output at all, on a page that is not blank", "", tables=0, why=True),
        table_shape("ts-p-in-cell", "P", "a paragraph in a cell", "<table><tr><td>a <p>b</p></td></tr></table>", blocks=True, why=True),
        table_shape("ts-list-in-cell", "P", "a list in a cell", "<table><tr><td><ul><li>a</li></ul></td></tr></table>", blocks=True),
        table_shape("ts-table-in-cell", "P", "a table in a cell", "<table><tr><td><table><tr><td>a</td></tr></table></td></tr></table>", blocks=True),
        table_shape("ts-br-run", "P", "two line breaks in a row in a cell", "<table><tr><td>a<br> <br>b</td></tr></table>", blocks=True, why=True),
        table_shape("ts-many-blocks", "P", "several block elements: the first is named", "<table><tr><td><p>a</p><div>b</div></td></tr></table>", blocks=True, why=True),
        table_shape("ts-too-many-tables", "P", "three tables, when two are allowed", ONE.format("a") * 3, tables=2, why=True),
        table_shape("ts-nested-table", "P", "a table inside a table counts as a table", "<table><tr><td><table><tr><td>a</td></tr></table></td></tr></table>", tables=1),
        table_shape("ts-each-setting", "P", "every setting that fails is named", "<p>x</p>" + grid(5, 5, cell="<td><p></p></td>") + ONE.format("a"), ratio=0.1, blocks=True, tables=1, why=True,
                    show="a table of 25 cells each holding an empty paragraph, then a second table"),
    ),
]
