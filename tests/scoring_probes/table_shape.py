"""Cases for docs/scoring/table_shape.md."""

from cases import table, table_shape

GRID = "<table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>"
A = ("a", "f")

TABLES = [
    table(
        "table-shape-ignored",
        table_shape(
            "ts-in-range", "I", "a table of 3 columns and 2 rows, in both ranges", GRID, A, (3, 3), (2, 2)
        ),
        table_shape("ts-wide-range", "I", "a wide range: any shape inside it", GRID, A, (2, 5), (1, 9)),
        table_shape(
            "ts-span-slots",
            "I",
            "a spanning cell counts the slots it covers",
            "<table><tr><td colspan=2>a</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>",
            A,
            (3, 3),
            (2, 2),
        ),
        table_shape(
            "ts-other-table",
            "I",
            "another table beside the holder is not judged",
            "<table><tr><td>x</td></tr></table>" + GRID,
            A,
            (3, 3),
            (2, 2),
        ),
        table_shape(
            "ts-repeated-slots",
            "I",
            "a cell written again in each slot counts the same slots",
            "<table><tr><td>a</td><td>a</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>",
            A,
            (3, 3),
            (2, 2),
        ),
        table_shape("ts-two-holders", "I", "two holders, both in range", GRID + GRID, A, (3, 3), (2, 2)),
    ),
    table(
        "table-shape-penalized",
        table_shape(
            "ts-too-few-columns", "P", "fewer columns than the range", GRID, A, (4, 5), (2, 2), why=True
        ),
        table_shape("ts-too-many-rows", "P", "more rows than the range", GRID, A, (3, 3), (3, 4), why=True),
        table_shape(
            "ts-no-holder", "P", "no table holds an anchor", GRID, ("zzz", "yyy"), (1, 9), (1, 9), why=True
        ),
        table_shape(
            "ts-one-holder-out",
            "P",
            "two holders, one out of range: every holder is judged",
            GRID + "<table><tr><td>a</td><td>f</td></tr></table>",
            A,
            (3, 3),
            (2, 2),
            why=True,
        ),
        table_shape(
            "ts-figure-table",
            "P",
            "a table in a figure is not read: no table holds the anchors",
            "<figure>" + GRID + "</figure>",
            A,
            (3, 3),
            (2, 2),
        ),
        table_shape("ts-no-table", "P", "no table in the output", "<p>a f</p>", A, (1, 9), (1, 9), why=True),
    ),
]
