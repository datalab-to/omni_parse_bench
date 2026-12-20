"""`table_cell` runner laws: neighbours, headings, sections, row groups, RTL order, images, and edit budgets
(docs/scoring/table_cell.md)."""

from __future__ import annotations

import html as _html
import re

import pytest
from support.witness import witness_check

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_cells


def html(s: str) -> views.Html:
    return views.html(s)


def _cell(gold: str, out: str, md: int = 0) -> bool:
    page = f"<table><tr><td>{_html.escape(out)}</td></tr></table>"
    return table_cells.table_cell(table_cells.TableCell(gold, {}, md), html(page))[0]


@pytest.mark.parametrize(
    "gold, out",
    [("12.34", "12。34"), ("12。34", "12.34"), ("1,000", "1、000"), ("1、000", "1,000")],
)
def test_ideographic_decimal_and_group_marks_between_digits_in_table_cell(gold, out):
    assert not _cell(gold, out)


@pytest.mark.parametrize(
    "gold, out",
    [("a.b", "a。b"), ("a。b", "a.b"), ("a,b", "a、b"), ("a、b", "a,b")],
)
def test_ideographic_marks_outside_digits_equal_their_latin_mark_in_table_cell(gold, out):
    assert _cell(gold, out)


@pytest.mark.parametrize(
    "gold, page, ok",
    [
        ("W·K-1", "W·K-1", True),
        ("W·K-1", "W·K1", False),
        ("W·K-1", "W·K 1", False),
        ("F-16", "F-16", True),
        ("W·K-1", "W·K-2", False),
    ],
)
def test_exponent_sign_stays_exact_in_table_cell(gold, page, ok):
    assert _cell(gold, page) is ok


@pytest.mark.parametrize("page, unsigned", [("end.-5", "end.5"), ("end!-5", "end!5"), ("end)-5", "end)5")])
def test_sign_after_closing_punctuation_stays_exact_in_table_cell(page, unsigned):
    assert _cell(page, page) and _cell(unsigned, unsigned)
    assert not _cell(page, unsigned)
    assert not _cell(unsigned, page)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("$\\alpha + \\beta$", "α + β"),
        ("$\\leq 5$", "≤ 5"),
        ("α + β", "$\\alpha + \\beta$"),
        ("≤ 5", "$\\leq 5$"),
    ],
)
def test_math_symbols_in_table_cell_neighbour(gold, out):
    v = html(f"<table><tr><td>{out}</td><td>7</td></tr></table>")
    assert table_cells.table_cell(table_cells.TableCell("7", {"left": gold}, 0), v)[0]


@pytest.mark.parametrize("page", ["Name <sup>1</sup>", "Name $^{1}$", "Name \u00b9"])
def test_raised_digit_after_blank_in_table_cell(page):
    v = html(f"<table><tr><td>{page}</td></tr></table>")
    assert table_cells.table_cell(table_cells.TableCell("Name 1", {}, 0), v)[0]
    alt = page.replace("1", "2").replace("\u00b9", "\u00b2")
    assert not table_cells.table_cell(
        table_cells.TableCell("Name 1", {}, 0), html(f"<table><tr><td>{alt}</td></tr></table>")
    )[0]
    assert not table_cells.table_cell(table_cells.TableCell("Name 12", {}, 0), v)[0]
    assert not table_cells.table_cell(table_cells.TableCell("Name", {}, 0), v)[0]


@pytest.mark.parametrize(
    "gold, cell, holds",
    [
        ("Hettinger", "Hettinger....", True),
        ("Hettinger", "Hettinger\u2026.", True),
        ("Hettinger", "Hettinger . . . .", True),
        ("Hettinger", "Hettinger ....", True),
        ("Hettinger...", "Hettinger", False),
        ("Hettinger", "Hettinger.", False),
        ("Hettinger", "Hettinger..", False),
        ("Hettinger", "Hettinger...", False),
        ("Hettinger", "Hettinger\u2026", False),
        ("Hettinger", "Hettinger . . .", False),
    ],
)
def test_trailing_dots_in_left_heading_table_cell(gold, cell, holds):
    page = html(
        f"<table><tr><th>Station</th><th>P</th></tr><tr><td>{cell}</td><td>3.12</td></tr>"
        "<tr><td>Other</td><td>1</td></tr></table>"
    )
    assert table_cells.table_cell(table_cells.TableCell("3.12", {"left_heading": gold}, 0), page)[0] == holds


def test_four_dot_leader_in_two_row_table_left_heading():
    page = html(
        "<table><tr><th>Station</th><th>P</th></tr><tr><td>Hettinger....</td><td>3.12</td></tr></table>"
    )
    assert table_cells.table_cell(table_cells.TableCell("3.12", {"left_heading": "Hettinger"}, 0), page)[0]


def test_space_charged_words_in_table_cell():
    page = "<table><tr><th>Group</th><th>Score</th></tr><tr><td>A</td><td>{v}</td></tr></table>"
    for g, p in (("8.8 ± 9.7", "8.8±9.7"), ("8.8±9.7", "8.8 ± 9.7")):
        with witness_check(locals()):
            assert table_cells.table_cell(
                table_cells.TableCell(g, {"up": "Score"}, 0), html(page.format(v=p))
            )[0]
    assert not table_cells.table_cell(
        table_cells.TableCell("Total Due", {"up": "Score"}, 0), html(page.format(v="TotalDue"))
    )[0]


def test_table_cell_checks_neighbours_and_headings():
    v = html("<table><tr><th>Year</th><th>Total</th></tr><tr><td>2024</td><td>1,240</td></tr></table>")
    assert table_cells.table_cell(
        table_cells.TableCell("1,240", {"left": "2024", "top_heading": "Total"}, 0), v
    )[0]
    assert not table_cells.table_cell(table_cells.TableCell("1,240", {"left": "2023"}, 0), v)[0]


HEADED = (
    "<table><tr><th rowspan='2'>Model</th><th colspan='2'>Univariable</th></tr>"
    "<tr><th>HR</th><th>P</th></tr>"
    "<tr><td>A. Overall</td><td></td><td></td></tr>"
    "<tr><td>Risk</td><td>1.39</td><td>0.120</td></tr></table>"
)


@pytest.mark.parametrize(
    "output, passes",
    [
        (HEADED, True),
        (
            HEADED.replace("<th colspan='2'>Univariable</th>", "<th>Univariable</th><th>Univariable</th>"),
            True,
        ),
        (HEADED.replace("<th colspan='2'>Univariable</th>", "<th>Univariable</th><th></th>"), True),
        (
            HEADED.replace(
                "<th rowspan='2'>Model</th><th colspan='2'>Univariable</th></tr><tr>",
                "<th></th><th>Univariable</th><th></th></tr><tr><th>Model</th>",
            ),
            True,
        ),
        (
            HEADED.replace("<th colspan='2'>Univariable</th>", "<th>Univariable</th><th>Multivariable</th>"),
            False,
        ),
        (HEADED.replace("<tr><td>A. Overall</td><td></td><td></td></tr>", ""), False),
        (HEADED.replace("<td>A. Overall</td><td></td><td></td>", "<td colspan='3'>A. Overall</td>"), True),
    ],
)
def test_cell_under_headings_and_section(output, passes):
    t = table_cells.TableCell("0.120", {}, 0, headings=("Univariable", "P"), section="A. Overall")
    assert table_cells.table_cell(t, html(output))[0] is passes


def test_cell_in_row_group():
    merged = (
        "<table><tr><th>Meeting</th><th>Date</th></tr><tr><td rowspan='2'>Board</td><td>May</td></tr>"
        "<tr><td>June</td></tr></table>"
    )
    flat = merged.replace(" rowspan='2'", "").replace("<tr><td>June", "<tr><td></td><td>June")
    other = merged.replace(" rowspan='2'", "").replace("<tr><td>June", "<tr><td>Committee</td><td>June")
    lines = "<table><tr><th>Meeting</th><th>Date</th></tr><tr><td>Board</td><td>May<br>June</td></tr></table>"
    t = table_cells.TableCell("June", {}, 0, headings=("Date",), row_groups=("Board",))
    assert table_cells.table_cell(t, html(merged))[0]
    assert table_cells.table_cell(t, html(flat))[0]
    assert not table_cells.table_cell(t, html(other))[0]
    assert table_cells.table_cell(t, html(lines))[0]


def test_a_section_label_may_be_written_as_the_rows_first_cell():
    t = table_cells.TableCell("76 (60)", {}, 0, section="valine tDNA")
    above = html(
        "<table><tr><th>locus</th><th>sites</th></tr><tr><td colspan='2'>valine tDNA</td></tr>"
        "<tr><td></td><td>76 (60)</td></tr></table>"
    )
    beside = html(
        "<table><tr><th>locus</th><th>sites</th></tr><tr><td>valine tDNA</td><td>76 (60)</td></tr></table>"
    )
    elsewhere = html(
        "<table><tr><th>locus</th><th>sites</th></tr><tr><td>16S rDNA</td><td>76 (60)</td></tr></table>"
    )
    assert table_cells.table_cell(t, above)[0] and table_cells.table_cell(t, beside)[0]
    assert not table_cells.table_cell(t, elsewhere)[0]


def test_an_image_beside_a_cells_text_is_content_the_neighbour_claim_must_hold():
    with_image = html(
        '<table><tr><td><img alt="photo: Shangjr Gwo">Shangjr Gwo</td>'
        "<td>Tsing Hua University</td></tr></table>"
    )
    without = html("<table><tr><td>Shangjr Gwo</td><td>Tsing Hua University</td></tr></table>")
    claim = table_cells.TableCell("Tsing Hua University", {"left": "Shangjr Gwo"}, 0)
    assert not table_cells.table_cell(claim, with_image)[0]
    assert table_cells.table_cell(claim, without)[0]


def test_a_cell_that_is_only_an_image_has_no_text():
    v = html('<table><tr><td>Status</td><td><img alt="red circle"></td></tr></table>')
    assert not table_cells.table_cell(table_cells.TableCell("red circle", {"left": "Status"}, 0), v)[0]


def _edited(n: int, k: int) -> tuple[str, str]:
    want = "".join("abcdefghij"[i % 10] if i % 3 else "klmnopqrst"[i % 10] for i in range(n))
    return want, "z" * k + want[k:]


EDIT_CASES = [(n, k) for n in (3, 6, 7, 10, 26, 49) for k in (1, 2, 3) if k / n <= 0.5]


@pytest.mark.parametrize("n, k", EDIT_CASES)
def test_a_cell_allows_exactly_max_diffs_edits(n, k):
    want, got = _edited(n, k)
    table = html(f"<table><tr><td>{got}</td></tr></table>")
    assert table_cells.table_cell(table_cells.TableCell(want, {}, k), table)[0]
    assert not table_cells.table_cell(table_cells.TableCell(want, {}, k - 1), table)[0]


@pytest.mark.parametrize("n, k", EDIT_CASES)
def test_a_relation_allows_exactly_max_diffs_edits(n, k):
    want, got = _edited(n, k)
    table = html(f"<table><tr><th>Year</th><th>Total</th></tr><tr><td>{got}</td><td>1,240</td></tr></table>")
    for kind, rel in (("left", "left"), ("top_heading", "top_heading")):
        if kind == "left":
            t = table_cells.TableCell("1,240", {"left": want}, k)
        else:
            table = html(f"<table><tr><th>{got}</th></tr><tr><td>1,240</td></tr></table>")
            t = table_cells.TableCell("1,240", {"top_heading": want}, k)
        with witness_check(locals()):
            assert table_cells.table_cell(t, table)[0], (n, k, kind)
        t = table_cells.TableCell("1,240", {rel: want}, k - 1)
        with witness_check(locals()):
            assert not table_cells.table_cell(t, table)[0], (n, k, kind)


@pytest.mark.parametrize("n, k", EDIT_CASES)
def test_cell_headings_allow_exactly_max_diffs_edits(n, k):
    want, got = _edited(n, k)
    table = html(f"<table><tr><th>{got}</th></tr><tr><td>1,240</td></tr></table>")
    assert table_cells.table_cell(table_cells.TableCell("1,240", {}, k, headings=(want,)), table)[0]
    assert not table_cells.table_cell(table_cells.TableCell("1,240", {}, k - 1, headings=(want,)), table)[0]


RTL_ROW = ("<table><tr><th>المجموع</th><td>1,240</td><td>٣</td></tr></table>", "المجموع", "1,240", "٣")
LTR_ROW = ("<table><tr><th>Total</th><td>1,240</td><td>3</td></tr></table>", "Total", "1,240", "3")


@pytest.mark.parametrize("markup, label, cell, last", [RTL_ROW, LTR_ROW])
def test_left_heading_is_the_first_cell_of_the_row_in_html_order(markup, label, cell, last):
    table = html(markup)
    assert table_cells.table_cell(table_cells.TableCell(cell, {"left_heading": label}, 0), table)[0]
    assert not table_cells.table_cell(table_cells.TableCell(cell, {"left_heading": last}, 0), table)[0]


@pytest.mark.parametrize(
    "markup, first, cell, label",
    [
        ("<table><tr><td>٣</td><td>1,240</td><th>المجموع</th></tr></table>", "٣", "1,240", "المجموع"),
        ("<table><tr><td>3</td><td>1,240</td><th>Total</th></tr></table>", "3", "1,240", "Total"),
    ],
)
def test_right_heading_is_the_last_cell_of_the_row_in_html_order(markup, first, cell, label):
    table = html(markup)
    assert table_cells.table_cell(table_cells.TableCell(cell, {"right_heading": label}, 0), table)[0]
    assert not table_cells.table_cell(table_cells.TableCell(cell, {"right_heading": first}, 0), table)[0]


def test_dir_rtl_does_not_change_the_roles():
    table = html('<table dir="rtl"><tr><th>المجموع</th><td>1,240</td><td>٣</td></tr></table>')
    t = table_cells.TableCell("1,240", {"left_heading": "المجموع", "left": "المجموع", "right": "٣"}, 0)
    assert table_cells.table_cell(t, table)[0]


def test_right_heading_skips_empty_cells_like_left_heading():
    table = html("<table><tr><td>1,240</td><td></td><th>Total</th></tr></table>")
    assert table_cells.table_cell(table_cells.TableCell("1,240", {"right_heading": "Total"}, 0), table)[0]


def test_right_heading_takes_a_max_diffs_edit():
    table = html("<table><tr><td>1,240</td><th>Totaal</th></tr></table>")
    assert table_cells.table_cell(table_cells.TableCell("1,240", {"right_heading": "Total"}, 1), table)[0]
    assert not table_cells.table_cell(table_cells.TableCell("1,240", {"right_heading": "Total"}, 0), table)[0]


def _mirror(markup: str) -> str:
    rows = re.findall(r"<tr>(.*?)</tr>", markup)
    cells = lambda row: re.findall(r"<t[hd].*?</t[hd]>", row)
    return "<table>" + "".join("<tr>" + "".join(reversed(cells(r))) + "</tr>" for r in rows) + "</table>"


MIRROR_CASES = [
    ("<table><tr><th>Total</th><td>1,240</td><th>Sum</th></tr></table>", "Total", "Sum"),
    (
        "<table><thead><tr><th>Item</th><th>Value</th><th>Rank</th></tr></thead>"
        "<tr><th>Total</th><td>1,240</td><th>Sum</th></tr></table>",
        "Total",
        "Sum",
    ),
    (
        "<table><tr><th>A</th><td>x</td><th>B</th></tr><tr><th>Total</th><td>1,240</td><th>Sum</th></tr></table>",
        "Total",
        "Sum",
    ),
]


@pytest.mark.parametrize("markup, start, end", MIRROR_CASES)
def test_a_mirrored_table_swaps_left_heading_and_right_heading(markup, start, end):
    table, mirrored = html(markup), html(_mirror(markup))
    for a, b, label in (("left_heading", "right_heading", start), ("right_heading", "left_heading", end)):
        with witness_check(locals()):
            assert table_cells.table_cell(table_cells.TableCell("1,240", {a: label}, 0), table)[0]
        with witness_check(locals()):
            assert table_cells.table_cell(table_cells.TableCell("1,240", {b: label}, 0), mirrored)[0]
        with witness_check(locals()):
            assert not table_cells.table_cell(table_cells.TableCell("1,240", {b: label}, 0), table)[0]


def test_right_heading_falls_back_to_the_last_cell_when_no_th_is_found():
    table = html("<table><tr><td>1,240</td><td>3</td><td>Sum</td></tr></table>")
    assert table_cells.table_cell(table_cells.TableCell("1,240", {"right_heading": "Sum"}, 0), table)[0]
    assert not table_cells.table_cell(table_cells.TableCell("1,240", {"right_heading": "3"}, 0), table)[0]


def test_right_heading_reads_a_colspan_cell_at_the_end_of_the_row():
    table = html("<table><tr><td>1,240</td><th colspan='2'>Sum</th></tr></table>")
    assert table_cells.table_cell(table_cells.TableCell("1,240", {"right_heading": "Sum"}, 0), table)[0]


@pytest.mark.parametrize(
    "markup, cell, role, want",
    [
        ("<table><tr><th>Male</th><td>5</td></tr></table>", "Male", "right_heading", "5"),
        ("<table><tr><td>5</td><th>Male</th></tr></table>", "Male", "left_heading", "5"),
        ("<table><tr><td>x</td></tr><tr><th>Male</th></tr></table>", "Male", "top_heading", "x"),
    ],
)
def test_a_heading_cell_with_no_other_heading_reads_the_cell_at_the_edge(markup, cell, role, want):
    assert table_cells.table_cell(table_cells.TableCell(cell, {role: want}, 0), html(markup))[0]


SPAN = "<table><tr><td>a</td><td rowspan=2>m</td><th>H</th></tr><tr><td>5</td><td>z</td></tr></table>"


def test_a_heading_walk_stays_in_the_rows_of_its_cell():
    assert table_cells.table_cell(table_cells.TableCell("5", {"right_heading": "z"}, 0), html(SPAN))[0]
    assert not table_cells.table_cell(table_cells.TableCell("5", {"right_heading": "H"}, 0), html(SPAN))[0]
