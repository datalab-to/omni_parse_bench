"""`max_tables` and `no_block_in_cell` are predicates over the reader's table structure (`Reading.tables()`:
each table's `in_figure` and its cells' `block_tags` and `double_br`), not walks of the page's HTML.
Generated over the product of a page's wrapper x a cell's content, each page's verdict is that of an
independent walk of the HTML tree (the oracle below, written from the propositions of
docs/scoring/no_block_in_cell.md and max_tables.md, sharing nothing with the reader)."""


import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.reading.reader import htmltree
from omni_parse_bench.scorers.unit_tests import table_shape

_BLOCK = sorted(htmltree.UA_BLOCK_TAGS - {"table"})
_CELLS = [
    "x",
    "<b>x</b>",
    "x<br>y",
    "x<br><br>y",
    "x<br> <br>y",
    "x<br><!-- c --><br>y",
    "x<br><span></span><br>y",
    "x<br><b> </b><br>y",
    "x<br>y<br>z",
    "x<br><img src=a><br>y",
    "x<br>y<br><br>z",
    *(f"<{t}>x</{t}>" for t in _BLOCK),
    "<table><tr><td>n</td></tr></table>",
    "<figure><p>x</p></figure>",
    "<figure><table><tr><td>n</td></tr></table></figure>",
    "<span><p>x</p></span>",
    "<ul><li>x</li></ul>",
]
_WRAPS = [
    "{t}",
    "<figure>{t}</figure>",
    "<div hidden>{t}</div>",
    "<section>{t}</section>",
    "{t}{t}",
    "<td>{t}</td>".join(["<table><tr>", "</tr></table>"]),
]


def _page(cell, wrap):
    table = f"<table><tr><td>{cell}</td><td>y</td></tr></table>"
    return wrap.format(t=table)


def _clean_tree(page):
    h = htmltree.hide_cdata(page) if htmltree.has_cdata(page) else page
    root = htmltree.clone_tree(htmltree.parse_readonly(h))
    htmltree.strip_hidden_elements(root)
    return root


def _oracle_tables(page):
    """The tables not in a figure and not hidden, by an independent walk of the cleaned tree."""
    root = _clean_tree(page)
    n, stack = 0, [(root, False)]
    while stack:
        el, fig = stack.pop()
        if not isinstance(el.tag, str):
            continue
        n += el.tag == "table" and not fig
        stack.extend((k, fig or el.tag == "figure") for k in el)
    return n


def _oracle_block(page):
    """Whether any cell outside a figure holds a block element (a table in a figure in a cell excepted) or a
    run of two `<br>` (blanks, comments and empty inline elements between them transparent)."""
    root = _clean_tree(page)

    def blank_inline(el):
        draws = {"img", "svg", "canvas", "video", "hr", "input", "br"} | htmltree.UA_BLOCK_TAGS
        return (
            el.tag not in draws
            and not "".join(el.itertext()).strip()
            and all(not isinstance(k.tag, str) or k.tag not in draws for k in el.iter())
        )

    def br_run(parent, i):
        kids = list(parent)
        if kids[i].tail and kids[i].tail.strip():
            return False
        for s in kids[i + 1 :]:
            if not isinstance(s.tag, str):
                if s.tail and s.tail.strip():
                    return False
                continue
            if blank_inline(s):
                if s.tail and s.tail.strip():
                    return False
                continue
            return s.tag == "br"
        return False

    def walk(el, cell, cell_fig, fig):
        if not isinstance(el.tag, str):
            return False
        if cell is not None and not cell_fig and not (el.tag == "table" and fig):
            if el.tag in htmltree.UA_BLOCK_TAGS:
                return True
        child_fig = fig or el.tag == "figure"
        for i, k in enumerate(el):
            if (
                k.tag == "br"
                and cell is not None
                and not cell_fig
                and br_run(el, i)
            ):
                return True
            ncell, ncell_fig = (k, fig) if k.tag in ("td", "th") else (cell, cell_fig)
            if walk(k, ncell, ncell_fig, child_fig):
                return True
        return False

    return walk(root, None, False, False)


@pytest.mark.parametrize("wrap", range(len(_WRAPS)))
@pytest.mark.parametrize("cell", range(len(_CELLS)))
def test_the_guards_say_what_the_html_walk_says(cell, wrap):
    page = _page(_CELLS[cell], _WRAPS[wrap])
    v = views.html(page)
    got_tables = [table_shape.max_tables(table_shape.MaxTables(n), v)[0] for n in range(5)]
    want_tables = [_oracle_tables(page) <= n for n in range(5)]
    assert got_tables == want_tables, page
    got_block = table_shape.no_block_in_cell(table_shape.NoBlockInCell(), v)[0]
    assert got_block is (not _oracle_block(page)), page
