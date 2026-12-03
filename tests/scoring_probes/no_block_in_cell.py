# ruff: noqa: E501
"""Cases for docs/scoring/no_block_in_cell.md."""
from cases import no_block_in_cell, table

ONE = "<table><tr><td>{}</td></tr></table>"

TABLES = [
    table(
        "no-block-in-cell-ignored",
        no_block_in_cell("nb-inline", "I", "inline markup and one line break in a cell", "<table><tr><td>a <b>b</b><sup>1</sup><br>c <code>d</code></td></tr></table>"),
        no_block_in_cell("nb-block-outside", "I", "block markup outside every cell", "<p>x</p><div>y</div><table><tr><th>h</th></tr></table>"),
        no_block_in_cell("nb-blank-page", "I", "no output at all, on a page with a `page_near_empty` test", "", blank=True),
    ),
    table(
        "no-block-in-cell-blind",
        no_block_in_cell("nb-split-cells", "B", "a table split in many small tables, none with a block", "".join(ONE.format("x") for _ in range(30)),
                         show="30 one-cell tables"),
    ),
    table(
        "no-block-in-cell-penalized",
        no_block_in_cell("nb-no-output", "P", "no output at all, on a page that is not blank", "", why=True),
        no_block_in_cell("nb-p-in-cell", "P", "a paragraph in a cell", "<table><tr><td>a <p>b</p></td></tr></table>", why=True),
        no_block_in_cell("nb-list-in-cell", "P", "a list in a cell", "<table><tr><td><ul><li>a</li></ul></td></tr></table>"),
        no_block_in_cell("nb-table-in-cell", "P", "a table in a cell", "<table><tr><td><table><tr><td>a</td></tr></table></td></tr></table>"),
        no_block_in_cell("nb-br-run", "P", "two line breaks in a row in a cell", "<table><tr><td>a<br> <br>b</td></tr></table>", why=True),
        no_block_in_cell("nb-many-blocks", "P", "several block elements: the first is named", "<table><tr><td><p>a</p><div>b</div></td></tr></table>", why=True),
    ),
]
