"""Cases for docs/scoring/max_tables.md."""

from cases import max_tables, table

ONE = "<table><tr><td>{}</td></tr></table>"

TABLES = [
    table(
        "max-tables-ignored",
        max_tables(
            "mt-two-tables", "I", "two tables, when two are allowed", ONE.format("a") + ONE.format("b"), 2
        ),
        max_tables(
            "mt-figure-table",
            "I",
            "a table inside a figure is not counted (relation M802)",
            "<p>x</p><figure>" + ONE.format("a") + "</figure>",
            0,
        ),
        max_tables("mt-no-table", "I", "no table at all, when none is allowed", "<p>Plain text only.</p>", 0),
        max_tables(
            "mt-blank-page",
            "I",
            "no output at all, on a page with a `page_near_empty` test",
            "",
            0,
            blank=True,
        ),
        max_tables("mt-no-output", "I", "no output at all: nothing written is nothing wrong written", "", 0),
    ),
    table(
        "max-tables-blind",
        max_tables(
            "mt-div-grid",
            "B",
            "a grid drawn with `<div>` elements: it has no `<table>` element",
            "<div><div>a</div><div>b</div></div>",
            0,
        ),
    ),
    table(
        "max-tables-penalized",
        max_tables(
            "mt-too-many-tables", "P", "three tables, when two are allowed", ONE.format("a") * 3, 2, why=True
        ),
        max_tables(
            "mt-nested-table",
            "P",
            "a table inside a table counts as a table",
            "<table><tr><td><table><tr><td>a</td></tr></table></td></tr></table>",
            1,
        ),
    ),
]
