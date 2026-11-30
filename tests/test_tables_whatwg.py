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
