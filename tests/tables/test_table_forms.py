"""What is a table of the page, however it is written: an HTML `<table>` and a LaTeX `tabular` written in the
text both count (`max_tables`); a `<caption>` is text outside the grid; a `<tfoot>` row is a row of the grid;
two `<table>` elements are two tables, one split across blocks is not one."""

import html

from hypothesis import example, given
from hypothesis import strategies as st

from omni_parse_bench import tables
from omni_parse_bench.reading import classes, views
from omni_parse_bench.scorers.unit_tests import table_shape as ts

MIN_TABLE_LIMIT = 0
MAX_TABLE_LIMIT = 3
ONE_TABLE_LIMIT = 1
MIN_CELL_LEN = 1
MAX_CELL_LEN = 8

_FORM_NAMES = ("html", *sorted(classes.LATEX_TABLE_ENVS))

# Where it is written, and whether it counts: a table in a figure is the system's reading of the figure, and
# hidden text is not the page's text.
_PLACES = {
    "bare": ("{t}", 1),
    "paragraph": ("<p>x {t} y</p>", 1),
    "figure": ("<figure>{t}</figure>", 0),
    "hidden": ("<div hidden>{t}</div>", 0),
    "pre": ("<pre>{t}</pre>", 1),
    "code": ("<p><code>{t}</code></p>", 1),
    "twice": ("{t}<p>between</p>{t}", 2),
}

UNICODE_CELL_TEXT = st.text(
    alphabet=st.characters(categories=("L", "Nd")),
    min_size=MIN_CELL_LEN,
    max_size=MAX_CELL_LEN,
)


def _render_table(form: str, cell_a: str, cell_b: str) -> str:
    if form == "html":
        a = html.escape(cell_a, quote=False)
        b = html.escape(cell_b, quote=False)
        return f"<table><tr><td>{a}</td><td>{b}</td></tr></table>"
    return f"\\begin{{{form}}}{{ll}} {cell_a} & {cell_b} \\\\ \\end{{{form}}}"


def _counted(place: str, form: str) -> int:
    """An HTML table is an element wherever it is written (including `<pre>` and `<code>`); a LaTeX table
    counts where it is page text and not code."""
    _, count = _PLACES[place]
    return 0 if form != "html" and place in ("pre", "code") else count


@given(
    form=st.sampled_from(_FORM_NAMES),
    place=st.sampled_from(sorted(_PLACES)),
    cell_a=UNICODE_CELL_TEXT,
    cell_b=UNICODE_CELL_TEXT,
    limit=st.integers(min_value=MIN_TABLE_LIMIT, max_value=MAX_TABLE_LIMIT),
)
@example(form="html", place="bare", cell_a="a", cell_b="b", limit=0)
@example(form="html", place="bare", cell_a="a", cell_b="b", limit=1)
@example(form="html", place="paragraph", cell_a="a", cell_b="b", limit=1)
@example(form="html", place="figure", cell_a="a", cell_b="b", limit=0)
@example(form="html", place="hidden", cell_a="a", cell_b="b", limit=0)
@example(form="html", place="pre", cell_a="a", cell_b="b", limit=1)
@example(form="html", place="code", cell_a="a", cell_b="b", limit=1)
@example(form="html", place="twice", cell_a="a", cell_b="b", limit=1)
@example(form="html", place="twice", cell_a="a", cell_b="b", limit=2)
@example(form="tabular", place="bare", cell_a="a", cell_b="b", limit=1)
@example(form="tabular", place="pre", cell_a="a", cell_b="b", limit=0)
@example(form="tabular", place="code", cell_a="a", cell_b="b", limit=0)
@example(form="tabular", place="figure", cell_a="a", cell_b="b", limit=0)
@example(form="tabular", place="hidden", cell_a="a", cell_b="b", limit=0)
@example(form="tabular", place="twice", cell_a="a", cell_b="b", limit=2)
def test_every_table_counts_however_it_is_written(
    form: str,
    place: str,
    cell_a: str,
    cell_b: str,
    limit: int,
) -> None:
    rendered = _render_table(form, cell_a, cell_b)
    page = _PLACES[place][0].format(t=rendered)
    v = views.html(page)
    want = _counted(place, form)
    assert ts.max_tables(ts.MaxTables(limit), v)[0] is (want <= limit), (form, place, limit, page)


def test_a_caption_is_text_outside_the_grid_and_a_tfoot_row_is_a_row():
    page = (
        "<table><caption>Cap</caption><thead><tr><th>h</th></tr></thead>"
        "<tbody><tr><td>b</td></tr></tbody><tfoot><tr><td>f</td></tr></tfoot></table>"
    )
    (tb,) = tables.of(views.html(page))
    cells = [tb.text[c] for row in tb.grid for c in row if c is not None]
    assert "Cap" not in cells and cells == ["h", "b", "f"]
    assert "Cap" in "".join(t.text for t in views.html(page).tokens())


def test_two_tables_are_two_tables_whatever_separates_them():
    one = "<table><tr><td>a</td></tr></table>"
    for between in ("", "<p>x</p>", "\n\n", "<br>"):
        page = one + between + one
        [a, b] = tables.of(views.html(page))
        assert a.text[(0, 0)] == "a" and b.text[(0, 0)] == "a", page
        assert ts.max_tables(ts.MaxTables(ONE_TABLE_LIMIT), views.html(page))[0] is False
