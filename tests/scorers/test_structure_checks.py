"""`max_tables`, `empty_cell_ratio`, `no_block_in_cell`, and `list_markers`: what a gold file may
say, and the verdicts they give, each rule
in both directions (docs/scoring/max_tables.md, empty_cell_ratio.md, no_block_in_cell.md, list_markers.md)."""

import pytest
from support.witness import witness_check

from omni_parse_bench import score
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import list_markers, runners, table_shape
from omni_parse_bench.scorers.unit_tests import tests as gold


def text(s):
    return {"text": s, "max_diffs": 0}


def gold_of(test_type, args, settings):
    return gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": test_type,
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": args,
                    "settings": settings,
                }
            ]
        },
    )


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
            tt = {"max_empty_cell_ratio": "empty_cell_ratio"}.get(name, name)
            ok, why = verdict(html, tt, {"max": {"value": value}}, {})
        if not ok:
            return ok, why
    return out


def test_the_loader_takes_the_table_test_settings():
    [t] = gold_of("max_tables", {"max": {"value": 2}}, {})
    assert t.params == table_shape.MaxTables(2)
    [t] = gold_of("max_tables", {"max": {"value": 0}}, {})
    assert t.params == table_shape.MaxTables(0)
    [t] = gold_of("empty_cell_ratio", {"max": {"value": 0.5}}, {})
    assert t.params == table_shape.EmptyCellRatio(0.5, 20)
    [t] = gold_of("empty_cell_ratio", {"max": {"value": 0.5}}, {"min_cells": 8})
    assert t.params == table_shape.EmptyCellRatio(0.5, 8)
    [t] = gold_of("no_block_in_cell", {}, {})
    assert t.params == table_shape.NoBlockInCell()


@pytest.mark.parametrize(
    "test_type, args, settings, why",
    [
        ("max_tables", {}, {}, "needs args"),
        ("max_tables", {"max": {"value": 1}}, {"other": 1}, "no settings"),
        ("max_tables", {"max": {"value": -1}}, {}, "whole number"),
        ("max_tables", {"max": {"value": 1.5}}, {}, "whole number"),
        ("max_tables", {"max": {"value": True}}, {}, "whole number"),
        ("empty_cell_ratio", {}, {}, "needs args"),
        ("empty_cell_ratio", {"max": {"value": 0.5}}, {"max_tables": 1}, "min_cells"),
        ("empty_cell_ratio", {"max": {"value": 0.5}}, {"min_cells": 0}, "whole number, 1 or more"),
        ("empty_cell_ratio", {"max": {"value": 0.5}}, {"min_cells": 2.5}, "whole number, 1 or more"),
        ("empty_cell_ratio", {"max": {"value": 1}}, {}, "from 0 up to 1"),
        ("empty_cell_ratio", {"max": {"value": -0.1}}, {}, "from 0 up to 1"),
        ("empty_cell_ratio", {"max": {"value": True}}, {}, "from 0 up to 1"),
        ("empty_cell_ratio", {"max": {"value": "0.5"}}, {}, "from 0 up to 1"),
        ("no_block_in_cell", {}, {"no_block_in_cell": True}, "no settings"),
        ("no_block_in_cell", {}, {"max_tables": 1}, "no settings"),
    ],
)
def test_the_loader_refuses_bad_table_test_settings(test_type, args, settings, why):
    with pytest.raises(ValueError, match=why):
        gold_of(test_type, args, settings)


@pytest.mark.parametrize(
    "test_type, settings",
    [
        ("max_tables", {"max_tables": 1}),
        ("empty_cell_ratio", {"max_empty_cell_ratio": 0.5}),
        ("no_block_in_cell", {}),
    ],
)
def test_the_table_tests_take_no_args(test_type, settings):
    with pytest.raises(ValueError, match="has no role"):
        gold_of(test_type, {"cell": text("x")}, settings)


def test_table_shape_is_no_test_type_any_more():
    with pytest.raises(ValueError):
        gold_of("table_shape", {}, {"max_tables": 1})


def test_a_bloated_grid_fails_and_a_filled_one_passes():
    bloated, filled = grid(5, 8, filled=4), grid(5, 8, filled=30)
    ok, why = shape(bloated, max_empty_cell_ratio=0.5)
    assert not ok and why == "table 1: 36 of 40 slots are empty (90%), more than 50%"
    assert shape(filled, max_empty_cell_ratio=0.5) == (True, "")


def test_the_ratio_is_inclusive_and_judged_per_table():
    assert shape(grid(4, 5, filled=10), max_empty_cell_ratio=0.5)[0]  # exactly half
    assert not shape(grid(4, 5, filled=9), max_empty_cell_ratio=0.5)[0]
    good, bad = grid(5, 8, filled=40), grid(5, 8, filled=4)
    ok, why = shape(good + bad, max_empty_cell_ratio=0.5)  # 40 of 80 empty overall, but...
    assert not ok and why.startswith("table 2: 36 of 40")
    assert shape(good + good, max_empty_cell_ratio=0.5)[0]
    two = grid(2, 5, filled=10) + grid(2, 5, filled=0)  # tables of 10 cells are not judged
    assert shape(two, max_empty_cell_ratio=0)[0]


def test_fewer_than_twenty_cells_is_not_judged():
    assert shape("<p>x</p>" + grid(3, 6), max_empty_cell_ratio=0)[0]  # 18 empty cells
    assert not shape(grid(4, 5), max_empty_cell_ratio=0)[0]  # 20


@pytest.mark.parametrize("cell", ["<td>&nbsp;</td>", "<td> \n </td>", "<td>​</td>", "<td><b></b></td>"])
def test_a_cell_with_no_visible_text_is_empty(cell):
    assert not shape(grid(4, 5, cell=cell.replace("{", "{{")), max_empty_cell_ratio=0.5)[0]


def test_a_cell_with_text_or_an_image_is_not_empty():
    assert shape(grid(4, 5, cell="<td>x</td>"), max_empty_cell_ratio=0)[0]
    assert shape("<p>x</p>" + grid(4, 5, cell='<td><img src="a.png"></td>'), max_empty_cell_ratio=0)[0]


def test_a_merged_cell_counts_its_slots():
    rows = "<tr><td colspan='20'></td></tr>" + "<tr><td>x</td></tr>" * 19
    assert not shape("<table>" + rows + "</table>", max_empty_cell_ratio=0.5)[0]  # 20 blank of 39 slots
    written = "<tr>" + "<td></td>" * 20 + "</tr>" + "<tr><td>x</td></tr>" * 19
    assert shape("<table>" + written + "</table>", max_empty_cell_ratio=0.6)[0]


def test_block_markup_in_a_cell_fails_and_inline_markup_passes():
    for tag in ("p", "div", "h2", "ul", "ol", "li", "pre", "blockquote", "table", "dl"):
        ok, why = shape(f"<table><tr><td>a <{tag}>b</{tag}></td></tr></table>", no_block_in_cell=True)
        with witness_check(locals()):
            assert not ok and why.startswith(f"a <{tag}> in a cell"), (tag, why)
    for inline in (
        "<b>b</b>",
        "<sup>1</sup>",
        "<br>",
        "<span>b</span>",
        "<code>b</code>",
        "<a href='x'>b</a>",
    ):
        with witness_check(locals()):
            assert shape(f"<table><tr><td>a {inline} c</td></tr></table>", no_block_in_cell=True) == (
                True,
                "",
            )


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
    html = (
        "<table><tr><td>a<template><p>x</p></template></td></tr></table><template>"
        + grid(5, 5)
        + "</template>"
    )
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
    assert shape(html, max_empty_cell_ratio=0.1)[1].startswith("table 1: 25 of 25 slots are empty")
    assert shape(html, no_block_in_cell=True)[1].startswith("a <p> in a cell")
    assert shape(html, max_tables=1)[1] == "2 tables, more than 1"


@pytest.mark.parametrize(
    "test_type, params",
    [
        ("max_tables", table_shape.MaxTables(0)),
        ("empty_cell_ratio", table_shape.EmptyCellRatio(0.5)),
        ("no_block_in_cell", table_shape.NoBlockInCell()),
    ],
)
def test_the_table_tests_are_negative_tests_that_pass_silence(test_type, params):
    assert runners.run(test_type, params, views.html("")) == (True, "")


# ------------------------------------------------------------------------------------------- list_markers


def numbered(html, *items):
    return verdict(html, "list_markers", {"items": [text(i) for i in items]}, {})


def test_the_loader_takes_list_markers_items():
    [t] = gold_of("list_markers", {"items": [text("alpha"), text("beta")]}, {})
    assert t.params == list_markers.ListMarkers(("alpha", "beta"))


@pytest.mark.parametrize(
    "args, settings, why",
    [
        ({"items": [text("alpha")]}, {}, "two or more"),
        ({"items": text("alpha")}, {}, "a list of args"),
        ({"items": [text("alpha"), {"text": "beta", "max_diffs": 1}]}, {}, "max_diffs 0"),
        ({"items": [text("a"), {"number": "1"}]}, {}, "isn't an arg|text and max_diffs|compares text"),
        ({"items": [text("alpha"), text("beta")]}, {"x": 1}, "no settings"),
        ({}, {}, "needs args"),
    ],
)
def test_the_loader_refuses_bad_list_markers(args, settings, why):
    with pytest.raises(ValueError, match=why):
        gold_of("list_markers", args, settings)


def test_an_ol_is_numbered():
    assert numbered("<ol><li>alpha one</li><li>beta two</li></ol>", "alpha one", "beta two") == (True, "")
    assert numbered("<ol><li><p>alpha one</p></li><li>beta two</li></ol>", "alpha one", "beta two")[0]


@pytest.mark.parametrize(
    "a, b",
    [
        ("1. ", "2. "),
        ("1) ", "2) "),
        ("(1) ", "(2) "),
        ("[1] ", "[2] "),
        ("a) ", "b) "),
        ("a. ", "b. "),
        ("(a) ", "(b) "),
        ("iv. ", "v. "),
        ("7. ", "9. "),
    ],
)
def test_written_markers_are_numbered(a, b):
    assert numbered(f"<p>{a}alpha one</p><p>{b}beta two</p>", "alpha one", "beta two") == (True, "")
    assert numbered(f"<p>{a}alpha one<br>{b}beta two</p>", "alpha one", "beta two")[0]
    assert numbered(f"<ul><li>{a}alpha one</li><li>{b}beta two</li></ul>", "alpha one", "beta two")[0]


def test_bullets_fail():
    ok, why = numbered("<ul><li>alpha one</li><li>beta two</li></ul>", "alpha one", "beta two")
    assert not ok and why == "item 1 'alpha one' is a bullet list item, not numbered"
    for glyph in ("- ", "* ", "• "):
        ok, why = numbered(f"<p>{glyph}alpha one</p><p>{glyph}beta two</p>", "alpha one", "beta two")
        with witness_check(locals()):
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
    assert not numbered(
        "<ul hidden><li>x</li></ul><ol hidden><li>alpha</li><li>beta</li></ol>"
        "<ul><li>alpha</li><li>beta</li></ul>",
        "alpha",
        "beta",
    )[0]


def test_duplicate_item_text_across_lists():
    """Existential over lines: a duplicate item in an earlier `<ul>` or unmarked line does not mask a
    later `<ol>` that holds the list in order."""
    assert numbered("<ul><li>First</li></ul><ol><li>First</li><li>Second</li></ol>", "First", "Second") == (
        True,
        "",
    )
    assert numbered(
        "<ol><li>First</li></ol><ul><li>Second</li></ul><ol><li>Second</li></ol>", "First", "Second"
    ) == (True, "")


def test_br_separated_written_items_in_paragraph_split_at_bullet():
    """A `<br>` before a typed bullet (`2.`) starts a new item line; without a bullet it continues."""
    assert numbered("<p>1. hello<br>world<br>2. second item</p>", "hello world", "second item")[0]
    assert numbered("<p>1. Alpha-<br>2. Beta</p>", "Alpha-", "Beta")[0]
    assert not numbered("<p>1. hello<br>second item</p>", "hello", "second item")[0]
