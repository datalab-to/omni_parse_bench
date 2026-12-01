"""Tables are read as a browser reads them (1117 rulings): the WHATWG table model for the grid, and the one
WHATWG (html5lib) parse the reader uses for the markup."""
from __future__ import annotations

from omni_parse_bench import switches, tables
from omni_parse_bench.tables import _grid

# surya R31-34: PM2.5 spans 2 rows and "Essential hypertension" 8; two rows below, "PM10" is colspan=2
# rowspan=2 and starts over the column "Essential hypertension" still holds.
SURYA = (
    "<table><tr><th>Exposure</th><th>Disease</th><th>pval</th></tr>"
    "<tr><td rowspan=2>PM2.5</td><td rowspan=8>Essential hypertension</td><td>1.00E-02</td></tr>"
    "<tr><td>2.00E-02</td></tr>"
    "<tr><td colspan=2 rowspan=2>PM10</td><td>1.70E-02</td></tr>"
    "<tr><td>3.00E-02</td></tr></table>"
)

EDUCATION = (
    "<table><tr><td>Education</td><td></td><td></td><td></td></tr>"
    "<tr><td><High school</td><td>1 (Reference)</td><td>1 (Reference)</td><td>1 (Reference)</td></tr>"
    "<tr><td>High school</td><td>1.56</td><td>1.26</td><td>1.71 (1.70–1.72)</td></tr></table>"
)


def _at(t, text):
    return next(c for c, x in t.text.items() if x == text)


def test_an_earlier_cell_keeps_its_slots_when_a_later_colspan_overlaps_it():
    with switches.using(table_grid_whatwg=True):
        t = _grid([[("h", 1, 3, True)],
                   [("a", 2, 1, False), ("e", 8, 1, False), ("v", 1, 1, False)],
                   [("w", 1, 1, False)],
                   [("p", 2, 2, False), ("x", 1, 1, False)]])
    e = _at(t, "e")
    assert [t.grid[r][1] for r in range(1, 9)] == [e] * 8
    assert t.grid[3][0] == _at(t, "p") and t.grid[3][2] == _at(t, "x")


def test_a_cell_overlapped_by_a_colspan_runs_its_whole_rowspan_in_the_page():
    with switches.using(table_grid_whatwg=True):
        t = tables.parse(SURYA)[0]
        e, pm10, pval = _at(t, "Essential hypertension"), _at(t, "PM10"), _at(t, "1.70E-02")
        assert t.covers[e][0] == tuple(range(1, 9))
        assert tables.beside(t, pval) == [pm10, e]


def test_the_old_reading_still_cuts_the_rowspan_short():
    with switches.using(table_grid_whatwg=False):
        t = tables.parse(SURYA)[0]
        assert tables.beside(t, _at(t, "1.70E-02")) != [_at(t, "PM10"), _at(t, "Essential hypertension")]


def test_grid_rule_is_in_the_all_set():
    with switches.set_all(True):
        assert switches.on("table_grid_whatwg")


def _real(name, cell, **claim):
    from pathlib import Path

    from omni_parse_bench import views
    from omni_parse_bench.scorers.unit_tests import runners
    v = views.html((Path(__file__).parent / "data" / name).read_text())
    return runners.table_cell(runners.TableCell(cell, {}, 0, **claim), v)[0]


def test_real_surya_row_groups_hold_when_the_rowspan_is_not_cut_short():
    kw = dict(headings=("UCI",), row_groups=("PM10", "Essential hypertension"))
    with switches.using(table_grid_whatwg=True):
        assert _real("tbl_whatwg_surya_pm10.html", "2.07", **kw)
    with switches.using(table_grid_whatwg=False):
        assert not _real("tbl_whatwg_surya_pm10.html", "2.07", **kw)



def test_a_stray_less_than_in_a_cell_does_not_swallow_the_cells_after_it():
    with switches.using(table_html5_parse=True):
        t = tables.parse(EDUCATION)[0]
        assert [r for r, _ in t.text if r == 1] == [1, 1, 1, 1]
        assert tables.section(t, _at(t, "1.71 (1.70–1.72)")) == ["Education"]


def test_the_old_parse_reads_the_stray_less_than_as_a_tag():
    with switches.using(table_html5_parse=False):
        t = tables.parse(EDUCATION)[0]
        assert len([c for c in t.text if c[0] == 1]) == 1


def test_html5_and_old_parse_agree_on_a_plain_table():
    html = (
        "<table><thead><tr><th>A</th><th>B</th></tr></thead><tr><td>1<br>2</td><td><b>x</b></td></tr></table>"
    )
    with switches.using(table_html5_parse=True):
        new = tables.parse(html)
    with switches.using(table_html5_parse=False):
        assert tables.parse(html) == new


def test_html5_parse_is_in_the_all_set():
    with switches.set_all(True):
        assert switches.on("table_html5_parse")


def test_real_education_section_holds_when_a_stray_less_than_cuts_no_cell():
    kw = dict(headings=("Odd ratio (95% CI)", "40–59 years"), section="Education")
    with switches.using(table_html5_parse=True):
        assert _real("tbl_whatwg_education.html", "1.71 (1.70–1.72)", **kw)
    with switches.using(table_html5_parse=False):
        assert not _real("tbl_whatwg_education.html", "1.71 (1.70–1.72)", **kw)



_SECTION = (
    "<table><tr><th>X</th><th>A</th><th>B</th></tr>{row}<tr><td>r</td><td>1</td><td>2.5</td></tr></table>"
)


import pytest


@pytest.mark.parametrize("row", [
    "<tr><td>Edu</td><td></td><td></td></tr>",
    "<tr><th>Edu</th><td></td><td></td></tr>",
    "<tr><td>Edu</td><td>&nbsp;</td><td> </td></tr>",
    "<tr><td>Edu</td><td><br></td><td><span></span></td></tr>",
    "<tr><td><b>Edu</b></td><td></td><td></td></tr>",
    "<tr><td>Edu</td><td colspan=2></td></tr>",
    "<tr><td>Edu</td></tr>",   # one cell: unchanged (1117 ruling 3)
])
def test_a_row_of_one_label_and_empty_cells_is_a_section_row(row):
    with switches.set_all(True):
        t = tables.parse(_SECTION.format(row=row))[0]
        assert tables.section(t, _at(t, "2.5")) == ["Edu"]


NEWLINES = ("<table><tr><th>Author, year</th><th>Side</th><th>Differences in results</th></tr>"
            "<tr><td>Okun et al.,\n2009 [116]</td><td>Unilateral</td><td>-Worse verbal fluency<br>-Greater "
            "QOL with GPi\nin the STN group</td></tr></table>")


def test_a_raw_newline_in_a_cell_is_whitespace_and_only_a_br_is_a_line():
    with switches.using(table_newline_space=True):
        t = tables.parse(NEWLINES)[0]
        assert t.text[_at(t, "Okun et al., 2009 [116]")] == "Okun et al., 2009 [116]"
        assert t.text[(1, 2)] == "-Worse verbal fluency\n-Greater QOL with GPi in the STN group"
    with switches.using(table_newline_space=False):
        assert "\n" in tables.parse(NEWLINES)[0].text[(1, 0)]


def test_a_raw_newline_in_a_cell_does_not_break_a_row_group():
    from omni_parse_bench import views
    from omni_parse_bench.scorers.unit_tests import runners
    t = runners.TableCell("-Greater QOL with GPi in the STN group",
        {},
        0,
        headings=("Differences in results",),
                          row_groups=("Okun et al., 2009 [116]", "Unilateral"))
    v = views.html(NEWLINES.replace("-Worse verbal fluency<br>", ""))
    with switches.using(table_newline_space=True):
        assert runners.table_cell(t, v)[0]


def test_newline_rule_is_in_the_all_set():
    with switches.set_all(True):
        assert switches.on("table_newline_space")


_CARRIED = ("<table><tr><th>Region</th><th>2012</th><th>2023</th></tr>"
            "<tr><td rowspan=3>X</td><td>1</td><td>2</td></tr><tr><td>3</td><td>4</td></tr>"
            "<tr><td colspan=3>Loss</td></tr><tr><td>Y</td><td>9</td><td>8</td></tr></table>")


def _under(html, cell, **claim):
    from omni_parse_bench import views
    from omni_parse_bench.scorers.unit_tests import runners
    return runners.table_cell(runners.TableCell(cell, {}, 0, **claim), views.html(html))[0]


def test_a_section_row_is_read_from_its_own_cells_not_those_a_rowspan_carries_in():
    with switches.using(table_grid_whatwg=True, table_section_own_cells=True):
        assert _under(_CARRIED, "9", headings=("2012",), section="Loss")
    with switches.using(table_section_own_cells=False):
        assert not _under(_CARRIED, "9", headings=("2012",), section="Loss")


def test_the_same_table_with_the_rowspan_one_row_shorter_already_passes():
    html = _CARRIED.replace("rowspan=3", "rowspan=2")
    for on in (False, True):
        with switches.using(table_section_own_cells=on):
            assert _under(html, "9", headings=("2012",), section="Loss")


def test_a_first_own_cell_with_only_empty_cells_beside_it_is_a_section_row_past_a_carried_cell():
    html = ("<table><tr><th>R</th><th>G</th><th>V</th></tr><tr><td "
            "rowspan=4>X</td><td>h</td><td>0</td></tr><tr><td>Edu</td><td></td></tr>"
            "<tr><td>a</td><td>1</td></tr><tr><td>b</td><td>2</td></tr></table>")
    with switches.using(table_grid_whatwg=True, table_section_own_cells=True):
        t = tables.parse(html)[0]
        assert tables.section(t, _at(t, "2")) == ["Edu"]


def test_a_lone_one_column_own_cell_beside_carried_cells_is_not_a_section_row():
    html = ("<table><tr><th>R</th><th>G</th><th>V</th></tr><tr><td rowspan=3>X</td><td>a</td><td>1</td></tr>"
            "<tr><td>n (%)</td><td></td></tr><tr><td>b</td><td>2</td></tr></table>")
    with switches.using(table_grid_whatwg=True, table_section_own_cells=True):
        t = tables.parse(html.replace("<td>n (%)</td><td></td>", "<td>n (%)</td>"))[0]
        assert tables.section(t, _at(t, "2")) == []


def test_section_own_cells_rule_is_in_the_all_set():
    with switches.set_all(True):
        assert switches.on("table_section_own_cells")


_T = ('<table><tr><td rowspan="3">X</td><td>A</td><td>B</td><td>C</td></tr><tr><td colspan="3">Loss</td></tr>'
      '<tr><td>7</td><td>8</td><td>9</td></tr></table>')
_N = "<table><tr><td rowspan=3>X</td><td>A</td></tr><tr><td>n (%)</td></tr><tr><td>9</td></tr></table>"


def test_red_team_a_label_over_the_columns_beside_a_carried_cell_is_the_section():
    with switches.set_all(True):
        assert _under(_T, "9", section="Loss")


def test_a_cell_that_runs_down_beside_a_section_row_still_reads_as_the_section_of_its_own_row():
    # 1117 10:20 ruling: section "X" (the rowspan cell, a heading of its own row) passes on T beside "Loss"
    with switches.set_all(True):
        assert _under(_T, "9", section="X")


def test_red_team_a_lone_one_column_cell_beside_a_carried_cell_is_not_a_section():
    with switches.set_all(True):
        assert not _under(_N, "9", section="n (%)")


_OVERLAP = ('<table><tr><td>Head</td><td>c1</td><td>c2</td></tr><tr><td>a</td><td>1</td><td '
            'rowspan="3">p</td></tr>'
            '<tr><td colspan="3">SEC</td></tr><tr><td>b</td><td>2</td></tr></table>')


def test_a_section_cell_whose_colspan_overlaps_a_carried_rowspan_is_still_the_section():
    # real9 row 3: SEC holds the free slots left of p's carried column; its colspan reaches the last column
    with switches.using(table_grid_whatwg=True, table_section_own_cells=True):
        assert _under(_OVERLAP, "2", headings=("c1",), section="SEC")
    with switches.using(table_grid_whatwg=True, table_section_own_cells=False):
        assert not _under(_OVERLAP, "2", headings=("c1",), section="SEC")


_OVERSHOOT = ("<table><tr><th>V</th><th>R</th><th>NR</th><th>p</th></tr><tr><td colspan=4>Etiology</td></tr>"
              "<tr><td>x</td><td>1</td><td>2</td><td "
              "rowspan=3>0.7</td></tr><tr><td>y</td><td>3</td><td>4</td></tr>"
              "<tr><td colspan=4>MRI, n (%)</td></tr><tr><td>Multi</td><td>19</td><td>17 "
              "(51.5%)</td><td>0.8</td></tr></table>")


def test_real9_a_rowspan_that_overshoots_its_group_does_not_unmake_the_next_section_row():
    # the reference reads the declared colspan: it reaches the last column over the carried slot
    with switches.set_all(True):
        assert _under(_OVERSHOOT, "17 (51.5%)", headings=("NR",), section="MRI, n (%)")


def test_a_lone_own_cell_in_the_first_column_is_a_section_row_though_cells_are_carried_beside_it():
    # the reference's (ii): the first own cell is the only label and no other own cell has text
    html = ("<table><tr><th>V</th><th>R</th><th>NR</th></tr><tr><td>x</td><td rowspan=3>9</td><td "
            "rowspan=3>8</td></tr>"
            "<tr><td>Loss</td></tr><tr><td>b</td></tr></table>")
    with switches.set_all(True):
        t = tables.parse(html)[0]
        assert tables.section(t, _at(t, "b")) == ["Loss"]
