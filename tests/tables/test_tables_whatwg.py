"""Tables are read as a browser reads them: the WHATWG table model for the grid, and the one
WHATWG (html5lib) parse the reader uses for the markup."""

import pytest
from support.paths import TESTS_DIR

from omni_parse_bench import tables
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_cells

ZERO_BUDGET = 0
ROWSPAN_EIGHT_START = 1
ROWSPAN_EIGHT_END = 9
ROWSPAN_EIGHT_LEN = 8
FIRST_DATA_ROW = 1
EDUCATION_ROW_CELLS = 4

# PM2.5 spans 2 rows and "Essential hypertension" 8; two rows below, "PM10" is colspan=2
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

_SECTION = (
    "<table><tr><th>X</th><th>A</th><th>B</th></tr>{row}<tr><td>r</td><td>1</td><td>2.5</td></tr></table>"
)

NEWLINES = (
    "<table><tr><th>Author, year</th><th>Side</th><th>Differences in results</th></tr>"
    "<tr><td>Okun et al.,\n2009 [116]</td><td>Unilateral</td><td>-Worse verbal fluency<br>-Greater "
    "QOL with GPi\nin the STN group</td></tr></table>"
)

_CARRIED = (
    "<table><tr><th>Region</th><th>2012</th><th>2023</th></tr>"
    "<tr><td rowspan=3>X</td><td>1</td><td>2</td></tr><tr><td>3</td><td>4</td></tr>"
    "<tr><td colspan=3>Loss</td></tr><tr><td>Y</td><td>9</td><td>8</td></tr></table>"
)

_CARRIED_T = (
    '<table><tr><td rowspan="3">X</td><td>A</td><td>B</td><td>C</td></tr><tr><td colspan="3">Loss</td></tr>'
    "<tr><td>7</td><td>8</td><td>9</td></tr></table>"
)

_CARRIED_N = (
    "<table><tr><td rowspan=3>X</td><td>A</td></tr><tr><td>n (%)</td></tr><tr><td>9</td></tr></table>"
)

_OVERLAP = (
    "<table><tr><td>Head</td><td>c1</td><td>c2</td></tr><tr><td>a</td><td>1</td><td "
    'rowspan="3">p</td></tr>'
    '<tr><td colspan="3">SEC</td></tr><tr><td>b</td><td>2</td></tr></table>'
)

_OVERSHOOT = (
    "<table><tr><th>V</th><th>R</th><th>NR</th><th>p</th></tr><tr><td colspan=4>Etiology</td></tr>"
    "<tr><td>x</td><td>1</td><td>2</td><td "
    "rowspan=3>0.7</td></tr><tr><td>y</td><td>3</td><td>4</td></tr>"
    "<tr><td colspan=4>MRI, n (%)</td></tr><tr><td>Multi</td><td>19</td><td>17 "
    "(51.5%)</td><td>0.8</td></tr></table>"
)


def _at(t, text):
    return next(c for c, x in t.text.items() if x == text)


def _real(name, cell, **claim):
    v = views.html((TESTS_DIR / "data" / name).read_text())
    return table_cells.table_cell(table_cells.TableCell(cell, {}, ZERO_BUDGET, **claim), v)[0]


def _under(page_html, cell, **claim):
    tc = table_cells.TableCell(cell, {}, ZERO_BUDGET, **claim)
    return table_cells.table_cell(tc, views.html(page_html))[0]


def test_an_earlier_cell_keeps_its_slots_when_a_later_colspan_overlaps_it():
    t = tables.of(
        views.html(
            "<table>"
            "<tr><th colspan=3>h</th></tr>"
            "<tr><td rowspan=2>a</td><td rowspan=8>e</td><td>v</td></tr>"
            "<tr><td>w</td></tr>"
            "<tr><td rowspan=2 colspan=2>p</td><td>x</td></tr>"
            "</table>"
        )
    )[0]
    e = _at(t, "e")
    assert [t.grid[r][1] for r in range(ROWSPAN_EIGHT_START, ROWSPAN_EIGHT_END)] == [e] * ROWSPAN_EIGHT_LEN
    assert t.grid[3][0] == _at(t, "p") and t.grid[3][2] == _at(t, "x")


def test_a_cell_overlapped_by_a_colspan_runs_its_whole_rowspan_in_the_page():
    t = tables.of(views.html(SURYA))[0]
    e, pm10, pval = _at(t, "Essential hypertension"), _at(t, "PM10"), _at(t, "1.70E-02")
    assert t.covers[e][0] == tuple(range(ROWSPAN_EIGHT_START, ROWSPAN_EIGHT_END))
    assert tables.beside(t, pval) == [pm10, e]


@pytest.mark.parametrize(
    "fixture_name, cell, claim",
    [
        pytest.param(
            "tbl_whatwg_surya_pm10.html",
            "2.07",
            {"headings": ("UCI",), "row_groups": ("PM10", "Essential hypertension")},
            id="surya-rowspan-row-groups",
        ),
        pytest.param(
            "tbl_whatwg_education.html",
            "1.71 (1.70–1.72)",
            {"headings": ("Odd ratio (95% CI)", "40–59 years"), "section": "Education"},
            id="education-stray-less-than-section",
        ),
    ],
)
def test_real_whatwg_pages_preserve_row_groups_and_sections(fixture_name, cell, claim):
    assert _real(fixture_name, cell, **claim)


def test_a_stray_less_than_in_a_cell_does_not_swallow_the_cells_after_it():
    t = tables.of(views.html(EDUCATION))[0]
    assert [r for r, _ in t.text if r == FIRST_DATA_ROW] == [FIRST_DATA_ROW] * EDUCATION_ROW_CELLS
    assert tables.section(t, _at(t, "1.71 (1.70\u20131.72)")) == ["Education"]


@pytest.mark.parametrize(
    "row",
    [
        "<tr><td>Edu</td><td></td><td></td></tr>",
        "<tr><th>Edu</th><td></td><td></td></tr>",
        "<tr><td>Edu</td><td>&nbsp;</td><td> </td></tr>",
        "<tr><td>Edu</td><td><br></td><td><span></span></td></tr>",
        "<tr><td><b>Edu</b></td><td></td><td></td></tr>",
        "<tr><td>Edu</td><td colspan=2></td></tr>",
        "<tr><td>Edu</td></tr>",
    ],
)
def test_a_row_of_one_label_and_empty_cells_is_a_section_row(row):
    t = tables.of(views.html(_SECTION.format(row=row)))[0]
    assert tables.section(t, _at(t, "2.5")) == ["Edu"]


def test_a_raw_newline_in_a_cell_is_whitespace_and_only_a_br_is_a_line():
    t = tables.of(views.html(NEWLINES))[0]
    assert t.text[_at(t, "Okun et al., 2009 [116]")] == "Okun et al., 2009 [116]"
    assert t.text[(1, 2)] == "-Worse verbal fluency\n-Greater QOL with GPi in the STN group"


def test_a_raw_newline_in_a_cell_does_not_break_a_row_group():
    t = table_cells.TableCell(
        "-Greater QOL with GPi in the STN group",
        {},
        ZERO_BUDGET,
        headings=("Differences in results",),
        row_groups=("Okun et al., 2009 [116]", "Unilateral"),
    )
    v = views.html(NEWLINES.replace("-Worse verbal fluency<br>", ""))
    assert table_cells.table_cell(t, v)[0]


@pytest.mark.parametrize(
    "page_html, target",
    [
        pytest.param(
            "<table><tr><th>R</th><th>G</th><th>V</th></tr>"
            "<tr><td rowspan=4>X</td><td>h</td><td>0</td></tr>"
            "<tr><td>Edu</td><td></td></tr>"
            "<tr><td>a</td><td>1</td></tr>"
            "<tr><td>b</td><td>2</td></tr></table>",
            "2",
            id="first-own-cell-with-empty-beside-past-carried-cell",
        ),
        pytest.param(
            "<table><tr><th>R</th><th>G</th><th>V</th></tr>"
            "<tr><td rowspan=3>X</td><td>a</td><td>1</td></tr>"
            "<tr><td>n (%)</td></tr>"
            "<tr><td>b</td><td>2</td></tr></table>",
            "2",
            id="lone-one-col-own-cell-beside-carried-cell",
        ),
        pytest.param(
            "<table><tr><th>V</th><th>R</th><th>NR</th></tr>"
            "<tr><td>x</td><td rowspan=3>9</td><td rowspan=3>8</td></tr>"
            "<tr><td>Loss</td></tr>"
            "<tr><td>b</td></tr></table>",
            "b",
            id="lone-own-cell-in-first-col-with-carried-cells-beside",
        ),
    ],
)
def test_carried_cell_blocks_section_row(page_html, target):
    t = tables.of(views.html(page_html))[0]
    assert tables.section(t, _at(t, target)) == []


@pytest.mark.parametrize(
    "page_html, cell, claim, want",
    [
        pytest.param(
            _CARRIED,
            "9",
            {"headings": ("2012",), "section": "Loss"},
            False,
            id="carried-rowspan-blocks-loss-section",
        ),
        pytest.param(
            _CARRIED.replace("<td colspan=3>Loss</td>", "<td>X</td><td>Loss</td><td>Loss</td>"),
            "9",
            {"headings": ("2012",), "section": "Loss"},
            False,
            id="repeated-carried-form-blocks-loss-section",
        ),
        pytest.param(
            _CARRIED.replace("rowspan=3", "rowspan=2"),
            "9",
            {"headings": ("2012",), "section": "Loss"},
            True,
            id="shorter-rowspan-allows-loss-section",
        ),
        pytest.param(
            _CARRIED_T,
            "9",
            {"section": "Loss"},
            False,
            id="label-over-columns-beside-carried-cell-no-section",
        ),
        pytest.param(
            _CARRIED_T,
            "9",
            {"section": "X"},
            True,
            id="carried-rowspan-cell-is-section-of-its-own-row",
        ),
        pytest.param(
            _CARRIED_N,
            "9",
            {"section": "n (%)"},
            False,
            id="lone-one-column-cell-beside-carried-cell-no-section",
        ),
        pytest.param(
            _OVERLAP,
            "2",
            {"headings": ("c1",), "section": "SEC"},
            False,
            id="colspan-overlapping-carried-rowspan-no-section",
        ),
        pytest.param(
            _OVERLAP.replace(
                '<tr><td colspan="3">SEC</td></tr>',
                "<tr><td>SEC</td><td>SEC</td><td>p</td></tr>",
            ),
            "2",
            {"headings": ("c1",), "section": "SEC"},
            False,
            id="repeated-overlap-form-no-section",
        ),
        pytest.param(
            _OVERLAP.replace('<td rowspan="3">p</td>', "<td>p</td>"),
            "2",
            {"headings": ("c1",), "section": "SEC"},
            True,
            id="unoverlapped-full-row-colspan-is-section",
        ),
        pytest.param(
            _OVERSHOOT,
            "17 (51.5%)",
            {"headings": ("NR",), "section": "MRI, n (%)"},
            False,
            id="overshooting-rowspan-blocks-next-label-section",
        ),
    ],
)
def test_carried_rowspan_section_verdicts(page_html, cell, claim, want):
    assert _under(page_html, cell, **claim) is want
