# ruff: noqa: E501
"""Relations of `max_tables`, `empty_cell_ratio`, `no_block_in_cell`, `list_markers` and `code_block` (M247 to M251,
M275 to M277): empty cells only raise the ratio,
block markup in a cell never makes a failing test pass, renumbering a list keeps the verdict, a bullet list never
passes where a numbered one fails, and truncating code never passes (docs/scoring/max_tables.md, empty_cell_ratio.md,
no_block_in_cell.md, list_markers.md, code_block.md)."""
from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import format_structure, table_shape

WORD = st.text("abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=8)
RATIO = st.sampled_from([0.0, 0.1, 0.25, 0.5, 0.75, 0.9])


def table(cells: list[str], per_row: int) -> str:
    rows = [cells[i:i + per_row] for i in range(0, len(cells), per_row)]
    return "<p>x</p><table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


def shape_ok(html, **kw) -> bool:
    """The verdict of the table tests the keywords name: `ratio`, `blocks` (true), `tables`; all must pass."""
    v = views.html(html)
    ok = True
    if kw.get("ratio") is not None:
        ok &= table_shape.empty_cell_ratio(table_shape.EmptyCellRatio(kw["ratio"]), v)[0]
    if kw.get("blocks"):
        ok &= table_shape.no_block_in_cell(table_shape.NoBlockInCell(), v)[0]
    if kw.get("tables") is not None:
        ok &= table_shape.max_tables(table_shape.MaxTables(kw["tables"]), v)[0]
    return ok


@relation(HOLDS, domain="random tables of 20 to 60 cells, each filled or empty x a ratio limit x 1 to 30 empty "
                        "cells added at the end")
@given(st.lists(st.one_of(st.just(""), WORD), min_size=20, max_size=60), st.integers(2, 10), RATIO,
       st.integers(1, 30))
def test_adding_empty_cells_never_makes_a_failing_ratio_pass(cells, per_row, ratio, extra):
    """Adding empty cells to a table that fails `empty_cell_ratio` keeps it failing, and a table that passes
    it with `k` empty cells passes at the same ratio only while the empty share stays within it. [M247]
    Why it matters for a score: a parser cannot get a bloated grid past the test by padding it, and an empty
    cell never counts for a system."""
    before = shape_ok(table(cells, per_row), ratio=ratio)
    after = shape_ok(table(cells + [""] * extra, per_row), ratio=ratio)
    if not before:
        assert not after, (ratio, len(cells), extra)
    empty, n = cells.count("") + extra, len(cells) + extra
    assert after is (empty <= ratio * n + 1e-9)
    # another table of filled cells beside it never dilutes it: the verdict is the table's own
    assert shape_ok(table(cells + [""] * extra, per_row) + table(["w"] * 40, 5), ratio=ratio) is after


BLOCK = st.sampled_from(["p", "div", "h3", "ul", "ol", "li", "pre", "blockquote", "table", "dl"])


@relation(HOLDS, domain="random 1 to 6 row tables of plain cells x any cell wrapped in a block element, or given "
                        "a run of two line breaks, at any place")
@given(st.lists(WORD, min_size=1, max_size=6), BLOCK, st.data())
def test_block_markup_added_to_a_cell_never_makes_a_failing_test_pass(words, tag, data):
    """A table of plain cells passes `no_block_in_cell`; wrapping any one cell's text in a block element, or
    adding a run of two `<br>`, makes it fail, and a failing table stays failing when more is added. [M248]
    Why it matters for a score: block markup in a cell cannot be hidden among good cells, however few are
    wrapped."""
    plain = table(words, 1)
    assert shape_ok(plain, blocks=True)
    i = data.draw(st.integers(0, len(words) - 1))
    wrapped = [f"<{tag}>{w}</{tag}>" if j == i else w for j, w in enumerate(words)]
    assert not shape_ok(table(wrapped, 1), blocks=True)
    runs = [f"{w}<br><br>x" if j == i else w for j, w in enumerate(words)]
    assert not shape_ok(table(runs, 1), blocks=True)
    j = data.draw(st.integers(0, len(words) - 1))
    both = [f"<{tag}>{w}</{tag}>" if k in (i, j) else w for k, w in enumerate(words)]
    assert not shape_ok(table(both, 1), blocks=True)


ITEMS = st.lists(WORD, min_size=2, max_size=6, unique=True)
STYLES = ["{n}. {t}", "{n}) {t}", "({n}) {t}", "[{n}] {t}"]


def numbered_ok(html, items) -> bool:
    return format_structure.list_markers(format_structure.ListMarkers(tuple(items)), views.html(html))[0]


def as_lines(items, style, start, step=1) -> str:
    return "".join(f"<p>{style.format(n=start + step * i, t=t)}</p>" for i, t in enumerate(items))


@relation(HOLDS, domain="random lists of 2 to 6 items x 4 marker styles x any start and step, so any numbers "
                        "(also a list of one repeated number)")
@given(ITEMS, st.sampled_from(STYLES), st.integers(0, 90), st.integers(0, 3), st.integers(0, 90))
def test_renumbering_list_markers_keeps_the_verdict(items, style, start, step, other):
    """A list written with numbered markers passes `list_markers` whatever the numbers are: renumbering it from
    any start, at any step, or repeating one number, keeps the verdict. [M249]
    Why it matters for a score: the test asks whether the list kept its numbers, not whether a system counted
    them as the page does, so a restart or a skipped number costs nothing here."""
    assert numbered_ok(as_lines(items, style, start, step), items)
    assert numbered_ok(as_lines(items, style, other, 0), items)
    assert numbered_ok(as_lines(items, style, start, 1), items) is numbered_ok(as_lines(items, style, other, 2), items)


@relation(HOLDS, domain="random lists of 2 to 6 items x an ol list, written markers and a ul list x every item "
                        "lost its marker or got a bullet")
@given(ITEMS, st.sampled_from(STYLES), st.sampled_from(["-", "*", "•", ""]))
def test_a_bullet_or_unmarked_list_never_passes_where_the_numbered_one_fails(items, style, bullet):
    """For one list, the `<ol>` and the written-marker forms pass, and changing the `<ol>` to a `<ul>`, or
    replacing the written markers with a bullet or nothing, fails. [M250]
    Why it matters for a score: a numbered list that a system flattens into bullets or plain paragraphs is
    caught however the items are written."""
    ol = "<ol>" + "".join(f"<li>{t}</li>" for t in items) + "</ol>"
    assert numbered_ok(ol, items) and numbered_ok(as_lines(items, style, 1), items)
    assert not numbered_ok(ol.replace("ol>", "ul>"), items)
    assert not numbered_ok("".join(f"<p>{bullet} {t}</p>" for t in items), items)


LINES = st.lists(st.text("abcdefghij =+()", min_size=2, max_size=14).map(str.strip).filter(bool), min_size=2,
                 max_size=8)


def code_ok(lines, shown, lo, hi) -> bool:
    t = format_structure.CodeBlock(lines[0], lines[-1], lo, hi)
    return format_structure.code_block(t, views.html("<pre>" + "\n".join(shown) + "</pre>"))[0]


@relation(HOLDS, domain="random code of 2 to 8 lines x its last 1 to all lines removed (truncated), or "
                        "indentation and case changed, or lines added after its last")
@given(LINES, st.data())
def test_truncated_code_never_passes_and_spacing_and_case_do_not_matter(lines, data):
    """Code shown whole passes `code_block` within its bounds, also with changed indentation, white space
    inside a line, or case; the same code with its last line or lines removed, or one more line added after its
    last, fails. [M251]
    Why it matters for a score: a block cut off by a system's length limit is caught by its last line and its
    count, and formatting that the page does not show costs nothing."""
    n = len(lines)
    assert code_ok(lines, lines, n, n)
    assert code_ok(lines, ["    " + x.upper() for x in lines], n, n)
    cut = data.draw(st.integers(1, n - 1))
    if lines[:n - cut] and lines[n - cut - 1].strip().lower() != lines[-1].strip().lower():
        assert not code_ok(lines, lines[:n - cut], 1, n)
    assert not code_ok(lines, [*lines, "extra_line_x"], n, n)


@relation(HOLDS, domain="a page of n tables x a limit of 0 to 6, n from 0 to 6, plain or nested")
@given(st.integers(0, 6), st.integers(0, 6), st.booleans())
def test_max_tables_passes_exactly_up_to_its_limit(n, limit, nested):
    """The test passes a page of `n` `<table>` elements exactly when `n` is at most the limit, nested tables
    counted; one table more than the limit fails. [M275]
    Why it matters for a score: a system that splits a table, or writes one where the page has none, is caught
    by the count and by nothing else."""
    one = "<table><tr><td>a</td></tr></table>"
    page = "<p>x</p>" + (one * n if not nested or n == 0 else
                         "<table><tr><td>" + one * (n - 1) + "</td></tr></table>")
    t = table_shape.MaxTables(limit)
    assert table_shape.max_tables(t, views.html(page))[0] is (n <= limit)
    assert not table_shape.max_tables(t, views.html(page + one * (limit - n + 1) if n <= limit else page + one))[0]


@relation(HOLDS, domain="a table of 20 cells, 0 to 20 empty, x a limit from the ratio list")
@given(st.integers(0, 20), RATIO)
def test_empty_cell_ratio_passes_exactly_while_the_empty_share_is_within_it(empty, ratio):
    """A table of 20 cells, `empty` of them without text, passes exactly when `empty / 20` is at most the
    ratio; a table of 19 cells, however empty, is never judged. [M276]
    Why it matters for a score: a grid padded with empty cells fails at the limit and not before, and a small
    table is left alone."""
    cells = ["w"] * (20 - empty) + [""] * empty
    t = table_shape.EmptyCellRatio(ratio)
    assert table_shape.empty_cell_ratio(t, views.html(table(cells, 5)))[0] is (empty <= ratio * 20 + 1e-9)
    assert table_shape.empty_cell_ratio(t, views.html(table([""] * 19, 5)))[0]


@relation(HOLDS, domain="a one-cell table with text, a block element or a run of two line breaks added in the "
                        "cell, or put outside the table")
@given(WORD, BLOCK)
def test_no_block_in_cell_fails_only_block_markup_inside_a_cell(word, tag):
    """A cell of plain text, or of text and one line break, passes; the same cell with a block element or two
    line breaks in a row fails; the same block element beside the table, outside every cell, passes. [M277]
    Why it matters for a score: a parser that puts paragraphs, lists or tables in a cell is caught, and
    ordinary text around a table is not."""
    t, v = table_shape.NoBlockInCell(), views.html
    assert table_shape.no_block_in_cell(t, v(table([word + "<br>" + word], 1)))[0]
    assert not table_shape.no_block_in_cell(t, v(table([f"<{tag}>{word}</{tag}>"], 1)))[0]
    assert not table_shape.no_block_in_cell(t, v(table([word + "<br><br>" + word], 1)))[0]
    assert table_shape.no_block_in_cell(t, v(table([word], 1) + f"<{tag}>{word}</{tag}>"))[0]
