# ruff: noqa: E501
"""`max_tables`, `empty_cell_ratio`, `no_block_in_cell`, `list_markers` and `code_block`: what a gold file may say, and the verdicts they give, each rule
in both directions (docs/scoring/max_tables.md, empty_cell_ratio.md, no_block_in_cell.md, list_markers.md, code_block.md)."""
from __future__ import annotations

import pytest

from omni_parse_bench import score
from omni_parse_bench.scorers.unit_tests import format_structure, runners, table_shape
from omni_parse_bench.scorers.unit_tests import tests as gold


def text(s):
    return {"text": s, "max_diffs": 0}


def gold_of(test_type, args, settings):
    return gold.parse("p", {"tests": [{"id": "a", "test_type": test_type, "output_type": "html",
                                       "derivation": "authored", "tags": [], "args": args,
                                       "settings": settings}]})


def verdict(html, test_type, args, settings) -> tuple[bool, str]:
    r = score({"html": html}, gold_of(test_type, args, settings))[0]
    return r.result == "pass", r.why


def grid(rows, cols, filled=0, cell="<td>{}</td>"):
    """A table of rows x cols whose first `filled` cells hold text."""
    n = 0
    out = []
    for _ in range(rows):
        row = []
        for _ in range(cols):
            row.append(cell.format(f"v{n}" if n < filled else ""))
            n += 1
        out.append("<tr>" + "".join(row) + "</tr>")
    return "<table>" + "".join(out) + "</table>"


# ------------------------------------------------------------------------------------------- the table tests


def shape(html, **settings):
    """The verdict of the table test the setting names: `max_empty_cell_ratio`, `no_block_in_cell` or
    `max_tables`; the first that fails gives the verdict."""
    out = (True, "")
    for name, value in settings.items():
        if name == "no_block_in_cell":
            ok, why = verdict(html, name, {}, {})
        else:
            ok, why = verdict(html, {"max_empty_cell_ratio": "empty_cell_ratio"}.get(name, name), {}, {name: value})
        if not ok:
            return ok, why
    return out


def test_the_loader_takes_the_table_test_settings():
    [t] = gold_of("max_tables", {}, {"max_tables": 2})
    assert t.params == table_shape.MaxTables(2)
    [t] = gold_of("max_tables", {}, {"max_tables": 0})
    assert t.params == table_shape.MaxTables(0)
    [t] = gold_of("empty_cell_ratio", {}, {"max_empty_cell_ratio": 0.5})
    assert t.params == table_shape.EmptyCellRatio(0.5)
    [t] = gold_of("no_block_in_cell", {}, {})
    assert t.params == table_shape.NoBlockInCell()


@pytest.mark.parametrize("test_type, settings, why", [
    ("max_tables", {}, "exactly"),
    ("max_tables", {"other": 1}, "exactly"),
    ("max_tables", {"max_tables": 1, "other": 1}, "exactly"),
    ("max_tables", {"max_tables": -1}, "whole number"),
    ("max_tables", {"max_tables": 1.5}, "whole number"),
    ("max_tables", {"max_tables": True}, "whole number"),
    ("empty_cell_ratio", {}, "exactly"),
    ("empty_cell_ratio", {"max_tables": 1}, "exactly"),
    ("empty_cell_ratio", {"max_empty_cell_ratio": 1}, "from 0 up to 1"),
    ("empty_cell_ratio", {"max_empty_cell_ratio": -0.1}, "from 0 up to 1"),
    ("empty_cell_ratio", {"max_empty_cell_ratio": True}, "from 0 up to 1"),
    ("empty_cell_ratio", {"max_empty_cell_ratio": "0.5"}, "from 0 up to 1"),
    ("no_block_in_cell", {"no_block_in_cell": True}, "no settings"),
    ("no_block_in_cell", {"max_tables": 1}, "no settings"),
])
def test_the_loader_refuses_bad_table_test_settings(test_type, settings, why):
    with pytest.raises(ValueError, match=why):
        gold_of(test_type, {}, settings)


@pytest.mark.parametrize("test_type, settings", [
    ("max_tables", {"max_tables": 1}), ("empty_cell_ratio", {"max_empty_cell_ratio": 0.5}),
    ("no_block_in_cell", {})])
def test_the_table_tests_take_no_args(test_type, settings):
    with pytest.raises(ValueError, match="has no role"):
        gold_of(test_type, {"cell": text("x")}, settings)


def test_table_shape_is_no_test_type_any_more():
    with pytest.raises(ValueError):
        gold_of("table_shape", {}, {"max_tables": 1})


def test_a_bloated_grid_fails_and_a_filled_one_passes():
    bloated, filled = grid(5, 8, filled=4), grid(5, 8, filled=30)
    ok, why = shape(bloated, max_empty_cell_ratio=0.5)
    assert not ok and why == "table 1: 36 of 40 cells are empty (90%), more than 50%"
    assert shape(filled, max_empty_cell_ratio=0.5) == (True, "")


def test_the_ratio_is_inclusive_and_judged_per_table():
    assert shape(grid(4, 5, filled=10), max_empty_cell_ratio=0.5)[0]       # exactly half
    assert not shape(grid(4, 5, filled=9), max_empty_cell_ratio=0.5)[0]
    good, bad = grid(5, 8, filled=40), grid(5, 8, filled=4)
    ok, why = shape(good + bad, max_empty_cell_ratio=0.5)                    # 40 of 80 empty overall, but...
    assert not ok and why.startswith("table 2: 36 of 40")
    assert shape(good + good, max_empty_cell_ratio=0.5)[0]
    two = grid(2, 5, filled=10) + grid(2, 5, filled=0)                       # tables of 10 cells are not judged
    assert shape(two, max_empty_cell_ratio=0)[0]


def test_fewer_than_twenty_cells_is_not_judged():
    assert shape("<p>x</p>" + grid(3, 6), max_empty_cell_ratio=0)[0]         # 18 empty cells
    assert not shape(grid(4, 5), max_empty_cell_ratio=0)[0]                  # 20


@pytest.mark.parametrize("cell", ["<td>&nbsp;</td>", "<td> \n </td>", "<td>​</td>", "<td><b></b></td>"])
def test_a_cell_with_no_visible_text_is_empty(cell):
    assert not shape(grid(4, 5, cell=cell.replace("{", "{{")), max_empty_cell_ratio=0.5)[0]


def test_a_cell_with_text_or_an_image_is_not_empty():
    assert shape(grid(4, 5, cell="<td>x</td>"), max_empty_cell_ratio=0)[0]
    assert shape('<p>x</p>' + grid(4, 5, cell='<td><img src="a.png"></td>'), max_empty_cell_ratio=0)[0]


def test_a_merged_cell_is_one_cell():
    rows = "<tr><td colspan='20'></td></tr>" + "<tr><td>x</td></tr>" * 19
    assert shape("<table>" + rows + "</table>", max_empty_cell_ratio=0.5)[0]   # 1 of 20


def test_block_markup_in_a_cell_fails_and_inline_markup_passes():
    for tag in ("p", "div", "h2", "ul", "ol", "li", "pre", "blockquote", "table", "dl"):
        ok, why = shape(f"<table><tr><td>a <{tag}>b</{tag}></td></tr></table>", no_block_in_cell=True)
        assert not ok and why.startswith(f"a <{tag}> in a cell"), (tag, why)
    for inline in ("<b>b</b>", "<sup>1</sup>", "<br>", "<span>b</span>", "<code>b</code>", "<a href='x'>b</a>"):
        assert shape(f"<table><tr><td>a {inline} c</td></tr></table>", no_block_in_cell=True) == (True, "")


def test_a_run_of_two_line_breaks_is_block_markup_and_one_is_not():
    assert shape("<table><tr><td>a<br>b</td></tr></table>", no_block_in_cell=True)[0]
    assert shape("<table><tr><td>a<br>b<br>c</td></tr></table>", no_block_in_cell=True)[0]
    ok, why = shape("<table><tr><td>a<br> <br/>b</td></tr></table>", no_block_in_cell=True)
    assert not ok and why.startswith("a <br><br> in a cell")


def test_a_block_outside_a_cell_is_fine_and_more_are_counted():
    assert shape("<p>x</p><div>y</div><table><tr><th>h</th></tr></table>", no_block_in_cell=True)[0]
    ok, why = shape("<table><tr><td><p>a</p><p>b</p></td></tr></table>", no_block_in_cell=True)
    assert not ok and why.endswith("(and 1 more)")


def test_hidden_markup_is_not_read():
    html = "<table><tr><td>a<template><p>x</p></template></td></tr></table><template>" + grid(5, 5) + "</template>"
    assert shape(html, no_block_in_cell=True, max_empty_cell_ratio=0, max_tables=1) == (True, "")


def test_max_tables_counts_every_table_element():
    t = "<table><tr><td>a</td></tr></table>"
    assert shape(t + t, max_tables=2)[0]
    ok, why = shape(t + t + t, max_tables=2)
    assert not ok and why == "3 tables, more than 2"
    assert not shape("<p>x</p>" + t, max_tables=0)[0]
    assert shape("<p>text only</p>", max_tables=0)[0]
    assert not shape("<table><tr><td><table><tr><td>a</td></tr></table></td></tr></table>", max_tables=1)[0]


def test_each_table_test_gives_its_own_reason():
    html = "<p>x</p>" + grid(5, 5, cell="<td><p></p></td>") + grid(1, 1)
    assert shape(html, max_empty_cell_ratio=0.1)[1].startswith("table 1: 25 of 25 cells are empty")
    assert shape(html, no_block_in_cell=True)[1].startswith("a <p> in a cell")
    assert shape(html, max_tables=1)[1] == "2 tables, more than 1"


@pytest.mark.parametrize("test_type, params", [
    ("max_tables", table_shape.MaxTables(0)), ("empty_cell_ratio", table_shape.EmptyCellRatio(0.5)),
    ("no_block_in_cell", table_shape.NoBlockInCell())])
def test_the_table_tests_are_negative_tests_that_need_an_output(test_type, params):
    assert runners.negative(params)
    assert runners.run(test_type, params, runners.views.html("")) == (False, runners.SILENT)
    assert runners.run(test_type, params, runners.views.html(""), blank=True) == (True, "")


# ------------------------------------------------------------------------------------------- list_markers


def numbered(html, *items):
    return verdict(html, "list_markers", {"items": [text(i) for i in items]}, {})


def test_the_loader_takes_list_markers_items():
    [t] = gold_of("list_markers", {"items": [text("alpha"), text("beta")]}, {})
    assert t.params == format_structure.ListMarkers(("alpha", "beta"))


@pytest.mark.parametrize("args, settings, why", [
    ({"items": [text("alpha")]}, {}, "two or more"),
    ({"items": text("alpha")}, {}, "a list of args"),
    ({"items": [text("alpha"), {"text": "beta", "max_diffs": 1}]}, {}, "max_diffs 0"),
    ({"items": [text("a"), {"number": "1"}]}, {}, "isn't an arg|text and max_diffs|compares text"),
    ({"items": [text("alpha"), text("beta")]}, {"x": 1}, "no settings"),
    ({}, {}, "needs args"),
])
def test_the_loader_refuses_bad_list_markers(args, settings, why):
    with pytest.raises(ValueError, match=why):
        gold_of("list_markers", args, settings)


def test_an_ol_is_numbered():
    assert numbered("<ol><li>alpha one</li><li>beta two</li></ol>", "alpha one", "beta two") == (True, "")
    assert numbered("<ol><li><p>alpha one</p></li><li>beta two</li></ol>", "alpha one", "beta two")[0]


@pytest.mark.parametrize("a, b", [("1. ", "2. "), ("1) ", "2) "), ("(1) ", "(2) "), ("[1] ", "[2] "),
                                  ("a) ", "b) "), ("a. ", "b. "), ("(a) ", "(b) "), ("iv. ", "v. "),
                                  ("7. ", "9. ")])
def test_written_markers_are_numbered(a, b):
    assert numbered(f"<p>{a}alpha one</p><p>{b}beta two</p>", "alpha one", "beta two") == (True, "")
    assert numbered(f"<p>{a}alpha one<br>{b}beta two</p>", "alpha one", "beta two")[0]
    assert numbered(f"<ul><li>{a}alpha one</li><li>{b}beta two</li></ul>", "alpha one", "beta two")[0]


def test_bullets_fail():
    ok, why = numbered("<ul><li>alpha one</li><li>beta two</li></ul>", "alpha one", "beta two")
    assert not ok and why == "item 1 'alpha one' is a bullet list item, not numbered"
    for glyph in ("- ", "* ", "• "):
        ok, why = numbered(f"<p>{glyph}alpha one</p><p>{glyph}beta two</p>", "alpha one", "beta two")
        assert not ok and "marked" in why
    assert not numbered("<p>1. alpha one</p><p>- beta two</p>", "alpha one", "beta two")[0]


def test_no_marker_fails():
    ok, why = numbered("<p>alpha one</p><p>beta two</p>", "alpha one", "beta two")
    assert not ok and why == "item 1 'alpha one' is unmarked, not numbered"


def test_a_missing_or_out_of_order_item_fails():
    assert not numbered("<ol><li>alpha one</li></ol>", "alpha one", "beta two")[0]
    ok, why = numbered("<ol><li>beta two</li><li>alpha one</li></ol>", "alpha one", "beta two")
    assert not ok and "not on a line after" in why


def test_items_are_read_by_their_start_and_as_folded():
    assert numbered("<ol><li>Alpha   one, and more</li><li>BETA two</li></ol>", "alpha one", "beta two")[0]
    assert not numbered("<ol><li>the alpha one</li><li>beta two</li></ol>", "alpha one", "beta two")[0]


def test_hidden_lists_are_not_read():
    assert not numbered("<ul hidden><li>x</li></ul><ol hidden><li>alpha</li><li>beta</li></ol>"
                        "<ul><li>alpha</li><li>beta</li></ul>", "alpha", "beta")[0]


# ------------------------------------------------------------------------------------------- code_block

CODE = "def f(x):\n    y = x + 1\n    return y"


def code(html, first="def f(x):", last="return y", lo=3, hi=3):
    return verdict(html, "code_block", {"first": text(first), "last": text(last)},
                   {"min_lines": lo, "max_lines": hi})


def test_the_loader_takes_a_code_block():
    [t] = gold_of("code_block", {"first": text("a = 1"), "last": text("b = 2")}, {"min_lines": 2, "max_lines": 5})
    assert t.params == format_structure.CodeBlock("a = 1", "b = 2", 2, 5)


@pytest.mark.parametrize("settings, why", [
    ({"min_lines": 2}, "exactly"),
    ({"min_lines": 2, "max_lines": 3, "x": 1}, "exactly"),
    ({"min_lines": "2", "max_lines": 3}, "whole numbers"),
    ({"min_lines": True, "max_lines": 3}, "whole numbers"),
    ({"min_lines": 0, "max_lines": 3}, "min_lines must be"),
    ({"min_lines": 4, "max_lines": 3}, "min_lines must be"),
])
def test_the_loader_refuses_bad_code_blocks(settings, why):
    with pytest.raises(ValueError, match=why):
        gold_of("code_block", {"first": text("a = 1"), "last": text("b = 2")}, settings)


def test_the_loader_wants_both_lines_exact():
    with pytest.raises(ValueError, match="needs args"):
        gold_of("code_block", {"first": text("a = 1")}, {"min_lines": 1, "max_lines": 2})
    with pytest.raises(ValueError, match="max_diffs 0"):
        gold_of("code_block", {"first": text("a = 1"), "last": {"text": "b = 22", "max_diffs": 1}},
                {"min_lines": 1, "max_lines": 2})


@pytest.mark.parametrize("html", [f"<pre>{CODE}</pre>", f"<pre><code>{CODE}</code></pre>",
                                  "<code>def f(x):<br>    y = x + 1<br>    return y</code>",
                                  f"<p>text</p><pre>{CODE}\n\n</pre>"])
def test_code_set_as_code_passes(html):
    assert code(html) == (True, "")


def test_code_in_a_paragraph_is_not_set_as_code():
    ok, why = code(f"<p>{CODE.replace(chr(10), '<br>')}</p>")
    assert not ok and why.startswith("no <pre> or <code> element")


def test_a_code_element_with_raw_newlines_is_one_line():
    ok, why = code(f"<code>{CODE}</code>")
    assert not ok and why.startswith("no <pre> or <code> element")     # the page draws one line, as `first`+...


def test_the_line_count_is_bounded_both_ways():
    assert code(f"<pre>{CODE}</pre>", lo=2, hi=4)[0]
    ok, why = code(f"<pre>{CODE}</pre>", lo=4, hi=9)
    assert not ok and why == "the code has 3 lines, not 4 to 9"
    assert not code(f"<pre>{CODE}\n{CODE[10:]}\n    return y</pre>", lo=1, hi=3)[0]     # runs on


def test_a_truncated_code_fails_on_its_last_line():
    ok, why = code("<pre>def f(x):\n    y = x + 1\n    ret</pre>")
    assert not ok and why == "its last line is 'ret', not 'return y'"
    assert not code("<pre>def f(x):\n    y = x + 1</pre>", lo=2, hi=3)[0]


def test_lines_compare_folded_and_lines_before_the_first_are_not_counted():
    assert code("<pre>def  f(x):\n  y = x + 1\n  RETURN y</pre>")[0]
    assert code("<pre># note\nimport os\n" + CODE + "</pre>")[0]


def test_any_code_element_may_serve():
    assert code("<pre>def f(x):\n    return y</pre>" + f"<pre>{CODE}</pre>")[0]


def test_html_entities_in_code_are_read():
    assert code("<pre>def f(x):\n    y = x &lt; 1\n    return y</pre>")[0]
