"""Cases for docs/scoring/no_block_in_cell.md."""

from cases import no_block_in_cell, table

ONE = "<table><tr><td>{}</td></tr></table>"

TABLES = [
    table(
        "no-block-in-cell-ignored",
        no_block_in_cell(
            "nb-inline",
            "I",
            "inline markup and one line break in a cell",
            "<table><tr><td>a <b>b</b><sup>1</sup><br>c <code>d</code></td></tr></table>",
        ),
        no_block_in_cell(
            "nb-br-bold-br",
            "I",
            "two line breaks with text between them are two lines, no run",
            "<table><tr><td>a<br><b>x</b><br>b</td></tr></table>",
        ),
        no_block_in_cell(
            "nb-block-outside",
            "I",
            "block markup outside every cell",
            "<p>x</p><div>y</div><table><tr><th>h</th></tr></table>",
        ),
        no_block_in_cell(
            "nb-figure-table",
            "I",
            "a paragraph in a cell of a table inside a figure: the figure's reading, no table "
            "of the page",
            "<figure><table><tr><td><p>x</p></td></tr></table></figure>",
        ),
        no_block_in_cell(
            "nb-figure-table-in-cell",
            "I",
            "a figure holding a table, inside a cell of another table: the figure's reading, no "
            "block of that cell",
            "<table><tr><td><figure><table><tr><td>x</td></tr></table></figure></td></tr></table>",
        ),
        no_block_in_cell(
            "nb-bare-table-in-cell",
            "P",
            "a bare table in a cell is a block in it",
            "<table><tr><td><table><tr><td>x</td></tr></table></td></tr></table>",
        ),
        no_block_in_cell(
            "nb-blank-page", "I", "no output at all, on a page with a `page_near_empty` test", "", blank=True
        ),
        no_block_in_cell(
            "nb-no-output", "I", "no output at all: nothing written is nothing wrong written", ""
        ),
    ),
    table(
        "no-block-in-cell-blind",
        no_block_in_cell(
            "nb-split-cells",
            "B",
            "a table split in many small tables, none with a block",
            "".join(ONE.format("x") for _ in range(30)),
            show="30 one-cell tables",
        ),
    ),
    table(
        "no-block-in-cell-penalized",
        no_block_in_cell(
            "nb-p-in-cell",
            "P",
            "a paragraph in a cell",
            "<table><tr><td>a <p>b</p></td></tr></table>",
            why=True,
        ),
        no_block_in_cell(
            "nb-list-in-cell", "P", "a list in a cell", "<table><tr><td><ul><li>a</li></ul></td></tr></table>"
        ),
        no_block_in_cell(
            "nb-table-in-cell",
            "P",
            "a table in a cell",
            "<table><tr><td><table><tr><td>a</td></tr></table></td></tr></table>",
        ),
        no_block_in_cell(
            "nb-section-in-cell",
            "P",
            "a section in a cell: a browser draws it as a block",
            "<table><tr><td>a <section>b</section></td></tr></table>",
        ),
        no_block_in_cell(
            "nb-br-run",
            "P",
            "two line breaks in a row in a cell",
            "<table><tr><td>a<br> <br>b</td></tr></table>",
            why=True,
        ),
        no_block_in_cell(
            "nb-br-run-empty-span",
            "P",
            "two line breaks with an empty inline element between them are still a run: the element "
            "draws nothing",
            "<table><tr><td>a<br><span></span><br>b</td></tr></table>",
        ),
        no_block_in_cell(
            "nb-br-run-blank-bold",
            "P",
            "two line breaks with a blank inline element between them are still a run",
            "<table><tr><td>a<br><b> </b><br>b</td></tr></table>",
        ),
        no_block_in_cell(
            "nb-many-blocks",
            "P",
            "several block elements: the first is named",
            "<table><tr><td><p>a</p><div>b</div></td></tr></table>",
            why=True,
        ),
    ),
]
