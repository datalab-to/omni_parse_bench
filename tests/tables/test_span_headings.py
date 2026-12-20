"""A span is notation for repeating the cell (laws.md, "A span is notation for repeating the cell"): the
headings of a spanning cell are the union over the lanes it covers, each lane read by its own rule (a real
heading in that lane, else the edge cell of that lane), so a spanned table gives the verdicts of the same
table with the cell written once in every slot."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_cells

WORDS = ("E", "G", "p", "q", "A", "X")


def passes(html: str, claim: dict, cell: str = "A") -> bool:
    page = views.html(html)
    return table_cells.table_cell(table_cells.TableCell(cell, claim, 0), page)[0]


def top(row0: str, span: str, repeat: str) -> tuple[str, str]:
    """The table: a first row, a row p|q, and a last row with `A` spanning two columns / written twice."""
    head = f"<table><tr>{row0}</tr><tr><td>p</td><td>q</td></tr>"
    return head + f"<tr>{span}</tr></table>", head + f"<tr>{repeat}</tr></table>"


# the first row: a plain cell in one lane and a real heading in the other, both ways round
ROWS = {
    "edge-then-heading": "<td>E</td><th>G</th>",
    "heading-then-edge": "<th>E</th><td>G</td>",
    "both-headings": "<th>E</th><th>G</th>",
    "both-edges": "<td>E</td><td>G</td>",
}


@pytest.mark.parametrize("name", sorted(ROWS))
@pytest.mark.parametrize("word", WORDS)
def test_a_spanned_cell_is_read_as_the_cell_written_in_every_slot_it_covers_up(name, word):
    spanned, repeated = top(ROWS[name], '<td colspan="2">A</td>', "<td>A</td><td>A</td>")
    claim = {"top_heading": word}
    assert passes(spanned, claim) == passes(repeated, claim)


@pytest.mark.parametrize("name", sorted(ROWS))
@pytest.mark.parametrize("word", WORDS)
def test_a_spanned_cell_is_read_as_the_cell_written_in_every_slot_it_covers_left(name, word):
    a, b = ROWS[name].replace("</td>", "</td>|").replace("</th>", "</th>|").split("|")[:2]
    spanned = f"<table><tr>{a}<td>p</td><td rowspan=\"2\">A</td></tr><tr>{b}<td>q</td></tr></table>"
    repeated = f"<table><tr>{a}<td>p</td><td>A</td></tr><tr>{b}<td>q</td><td>A</td></tr></table>"
    claim = {"left_heading": word}
    assert passes(spanned, claim) == passes(repeated, claim)


def test_the_probe_table_a_span_under_an_edge_cell_and_a_real_heading_names_both():
    spanned, _ = top(ROWS["edge-then-heading"], '<td colspan="2">A</td>', "")
    assert passes(spanned, {"top_heading": "E"})
    assert passes(spanned, {"top_heading": "G"})
    assert not passes(spanned, {"top_heading": "X"})


def test_the_mirror_of_the_probe_table_a_span_beside_an_edge_cell_and_a_real_heading_names_both():
    page = (
        '<table><tr><td>E</td><td>p</td><td rowspan="2">A</td></tr>'
        "<tr><th>G</th><td>q</td></tr></table>"
    )
    assert passes(page, {"left_heading": "E"})
    assert passes(page, {"left_heading": "G"})
    assert not passes(page, {"left_heading": "X"})


def under(html: str, *headings: str) -> bool:
    page = views.html(html)
    return table_cells.table_cell(table_cells.TableCell("A", {}, 0, headings), page)[0]


@pytest.mark.parametrize(
    "heads, span, repeat, want",
    [
        # two headings side by side: each copy is under one of them, no copy under both
        (
            "<th>G1</th><th>G2</th>",
            '<td colspan="2">A</td>',
            "<td>A</td><td>A</td>",
            {("G1",): 1, ("G2",): 1, ("G1", "G2"): 0},
        ),
        # a heading over both columns and one under each: a copy is under the wide one and its own
        (
            '<th colspan="2">G</th></tr><tr><th>H1</th><th>H2</th>',
            '<td colspan="2">A</td>',
            "<td>A</td><td>A</td>",
            {("G", "H1"): 1, ("G", "H2"): 1, ("G", "H1", "H2"): 0, ("H1", "H2"): 0, ("G",): 1},
        ),
    ],
)
def test_the_headings_of_a_spanning_cell_hold_when_they_hold_over_one_column_it_covers(
    heads, span, repeat, want
):
    head = f"<table><tr>{heads}</tr>"
    spanned, repeated = f"{head}<tr>{span}</tr></table>", f"{head}<tr>{repeat}</tr></table>"
    for claim, expected in want.items():
        assert under(spanned, *claim) == bool(expected) == under(repeated, *claim), claim


def section_of(html: str) -> bool:
    return table_cells.table_cell(
        table_cells.TableCell("A", {}, 0, (), "Sec"), views.html(html)
    )[0]


def test_a_label_row_that_holds_a_carried_cell_is_no_group_row_like_its_repeated_form():
    rows = (
        '<tr><th>H1</th><th>H2</th><td rowspan="2">Z</td></tr>{sec}<tr><td>p</td><td>A</td><td>q</td></tr>'
    )
    spanned = f"<table>{rows.format(sec='<tr><td colspan=\"2\">Sec</td></tr>')}</table>"
    repeated = f"<table>{rows.format(sec='<tr><td>Sec</td><td>Sec</td><td>Z</td></tr>')}</table>"
    assert not section_of(spanned)
    assert not section_of(repeated)


def test_a_label_row_across_the_whole_width_is_the_section_in_both_forms():
    rows = "<tr><th>H1</th><th>H2</th><th>H3</th></tr>{sec}<tr><td>p</td><td>A</td><td>q</td></tr>"
    spanned = f"<table>{rows.format(sec='<tr><td colspan=\"3\">Sec</td></tr>')}</table>"
    repeated = f"<table>{rows.format(sec='<tr><td>Sec</td><td>Sec</td><td>Sec</td></tr>')}</table>"
    assert section_of(spanned)
    assert section_of(repeated)


@pytest.mark.parametrize(
    "sec",
    [
        '<tr><td colspan="2">Sec</td><td></td></tr>',
        "<tr><td>Sec</td><td>Sec</td><td></td></tr>",
        '<tr><td colspan="3">Sec</td></tr>',
        "<tr><td>Sec</td><td></td><td></td></tr>",
    ],
)
def test_a_row_is_a_group_row_when_its_first_slot_holds_the_label_and_the_others_hold_it_or_nothing(sec):
    rows = "<tr><th>H1</th><th>H2</th><th>H3</th></tr>{sec}<tr><td>p</td><td>A</td><td>q</td></tr>"
    assert section_of(f"<table>{rows.format(sec=sec)}</table>")


def section_rg(html: str, cell: str = "A") -> bool:
    return table_cells.table_cell(table_cells.TableCell(cell, {}, 0, (), "RG"), views.html(html))[0]


@pytest.mark.parametrize(
    "rows",
    [
        '<tr><td>F1</td><td rowspan="2">RG</td><td>A</td></tr><tr><td>F2</td><td>B</td></tr>',  # spanning
        "<tr><td>F1</td><td>RG</td><td>A</td></tr><tr><td>F2</td><td>RG</td><td>B</td></tr>",  # repeated down
    ],
)
@pytest.mark.parametrize("cell", ["A", "B"])
def test_a_group_to_the_left_spanning_or_repeated_down_its_rows_is_the_section_of_the_cell(rows, cell):
    page = f"<table><tr><th>F</th><th>G</th><th>V</th></tr>{rows}</table>"
    assert section_rg(page, cell)
    assert not section_rg(page.replace("RG", "XX"), cell)


def test_a_value_beside_the_cell_written_once_is_no_group():
    page = "<table><tr><th>F</th><th>G</th><th>V</th></tr><tr><td>F1</td><td>RG</td><td>A</td></tr></table>"
    assert not section_rg(page)


def section_is(html: str, want: str) -> bool:
    return table_cells.table_cell(table_cells.TableCell("A", {}, 0, (), want), views.html(html))[0]


def test_section_is_the_nearest_section_row_above_not_a_run_of_them_joined():
    page = (
        "<table><tr><th>H1</th><th>H2</th></tr><tr><td colspan=2>Group</td></tr>"
        "<tr><td colspan=2>Sub</td></tr><tr><td>p</td><td>A</td></tr></table>"
    )
    assert section_is(page, "Sub")
    assert not section_is(page, "Group Sub")
    assert not section_is(page, "Group")  # a new group row ends the group above it


def groups_are(html: str, *groups: str) -> bool:
    page = views.html(html)
    return table_cells.table_cell(table_cells.TableCell("A", {}, 0, (), None, groups), page)[0]


def test_the_row_group_of_a_cell_under_two_group_rows_is_the_nearest_one_only():
    page = (
        "<table><tr><th>H1</th><th>H2</th></tr><tr><td colspan=2>Group</td></tr>"
        "<tr><td colspan=2>Sub</td></tr><tr><td>p</td><td>A</td></tr></table>"
    )
    assert groups_are(page, "Sub")
    assert not groups_are(page, "Group", "Sub")
    assert not groups_are(page, "Group")


def test_row_spanning_cells_to_the_left_still_stack_as_nested_groups():
    page = (
        '<table><tr><th>H0</th><th>H1</th><th>H2</th></tr><tr><td rowspan="2">Outer</td>'
        '<td rowspan="2">Inner</td><td>A</td></tr><tr><td>x</td></tr></table>'
    )
    assert groups_are(page, "Outer", "Inner")
