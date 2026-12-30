"""A line of a multi-line cell that spans k > 1 columns sits under one column only when the cell has exactly k
lines (line i under column start + i); with any other count it sits only under the headings that cover the
whole span."""

import pytest
from support.witness import witness_check

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_cells

SUB = "<tr><th></th><th></th><th>chi2</th><th>df</th><th>P-value</th></tr>"
TOP = '<tr><th></th><th>Male</th><th colspan="3">Analysis</th></tr>'
FOUR = f'<table>{TOP}{SUB}<tr><td>Living status</td><td colspan="4">13.9<br>1<br>&lt; 0.001</td></tr></table>'
# three columns under one merged heading, and a cell spanning exactly those
THREE = (
    '<table><tr><th></th><th colspan="3">Analysis</th></tr><tr><th></th><th>chi2</th><th>df</th>'
    "<th>P-value</th></tr><tr><td>Living status</td>"
    '<td colspan="3">13.9<br>1<br>&lt; 0.001</td></tr></table>'
)
TWO_LINES = THREE.replace("13.9<br>1<br>&lt; 0.001", "13.9<br>1")


def verdict(cell: str, headings: list[str], html: str) -> bool:
    t = table_cells.TableCell(cell, {}, 0, tuple(headings))
    return table_cells.table_cell(t, views.html(html))[0]


@pytest.mark.parametrize(
    "cell,heads",
    [
        ("13.9", ["Analysis", "P-value"]),
        ("1", ["Analysis", "chi2"]),
        ("< 0.001", ["Analysis", "chi2"]),
        ("< 0.001", ["Analysis", "P-value"]),
        ("1", ["Analysis", "P-value"]),
    ],
)
def test_more_lines_than_columns_pass_under_no_single_column(cell, heads):
    assert not verdict(cell, heads, FOUR)


@pytest.mark.parametrize(
    "cell,heads",
    [
        ("13.9", ["Analysis", "chi2"]),
        ("1", ["Analysis", "df"]),
        ("< 0.001", ["Analysis", "P-value"]),
        ("1", ["df"]),
        ("13.9", ["Analysis"]),
    ],
)
def test_a_cell_with_as_many_lines_as_columns_maps_line_i_under_column_i(cell, heads):
    assert verdict(cell, heads, THREE)


@pytest.mark.parametrize(
    "cell,heads",
    [
        ("13.9", ["Analysis", "df"]),
        ("1", ["Analysis", "chi2"]),
        ("< 0.001", ["Analysis", "df"]),
        ("13.9", ["Analysis", "P-value"]),
    ],
)
def test_a_line_under_another_column_than_its_own_fails(cell, heads):
    assert not verdict(cell, heads, THREE)


@pytest.mark.parametrize("cell,heads", [("13.9", ["Analysis", "chi2"]), ("1", ["Analysis", "df"])])
def test_a_cell_with_fewer_lines_than_columns_is_under_no_single_column(cell, heads):
    assert not verdict(cell, heads, TWO_LINES)


def test_a_line_is_under_the_heading_that_covers_the_whole_span():
    for line in ("13.9", "1"):
        with witness_check(locals()):
            assert verdict(line, ["Analysis"], TWO_LINES)
    for line in ("13.9", "1", "< 0.001"):
        with witness_check(locals()):
            assert verdict(line, ["Analysis"], THREE)


def test_a_wrong_line_fails_whatever_the_heading():
    assert not verdict("14.9", ["Analysis"], THREE)


def test_the_whole_text_of_a_colspan_cell_is_under_its_spanned_headings():
    whole = THREE.replace("13.9<br>1<br>&lt; 0.001", "13.9")
    for heads in (["Analysis"], ["Analysis", "chi2"], ["Analysis", "df"], ["Analysis", "P-value"]):
        with witness_check(locals()):
            assert verdict("13.9", heads, whole)


def test_a_single_column_multi_line_cell_is_unchanged():
    html = (
        "<table><tr><th>Name</th><th>Dates</th></tr><tr><td>A</td><td>2024-01<br>2024-02<br>2024-03</td>"
        "</tr></table>"
    )
    for line in ("2024-01", "2024-02", "2024-03"):
        with witness_check(locals()):
            assert verdict(line, ["Dates"], html)
        with witness_check(locals()):
            assert not verdict(line, ["Name"], html)


def test_nested_table_colspan_keeps_inner_cell_span_deterministically():
    """Regression: nested tables inherited outer `colspanN` in `extras_stack` and `strip_annotations`
    picked a `colspanN` from the `frozenset` in `PYTHONHASHSEED` hash order."""
    from omni_parse_bench.chain.cell_build import breaks
    from omni_parse_bench.reading.reader import pending

    html = (
        '<table><tr><td colspan="3">before'
        '<table><caption>cap</caption><tr><td colspan="2">inner2</td><td>inner1</td></tr></table>'
        "after</td></tr></table>"
    )
    toks = {t.text: t.colspan for t in views.html(html).tokens() if t.text.strip()}
    assert toks == {
        "before": 3,
        "cap": None,
        "inner2": 2,
        "inner1": None,
        "after": 3,
    }, toks

    rev_html = (
        '<table><tr><td colspan="2">'
        '<table><tr><td colspan="4">inner4</td></tr></table>'
        "</td></tr></table>"
    )
    rev_toks = {t.text: t.colspan for t in views.html(rev_html).tokens() if t.text.strip()}
    assert rev_toks == {"inner4": 4}, rev_toks

    # Defensive determinism if synthetic markup ever holds multiple colspan annotations
    multi = frozenset({"colspan2", "colspan3", "bold"})
    clean, cs, *_ = pending.strip_annotations(multi)
    assert clean == frozenset({"bold"})
    assert cs == 3
    assert breaks.colspan(multi) == 3
