"""A label written in each cell of its row is a group row, as a merged cell is (M120): one definition of a
group row (`Table.labels`), read by `section` and by `row_groups`, whichever the test names."""

import pytest
from support.witness import witness_check

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_cells


def section_passes(page: str, section: str, cell: str = "6", **kwargs) -> bool:
    test = table_cells.TableCell(cell, {}, kwargs.pop("max_diffs", 0), section=section, **kwargs)
    return table_cells.table_cell(test, views.html(page))[0]


def under(row: str, head: str = "<tr><th>A</th><th>B</th><th>C</th></tr>") -> str:
    return f"<table>{head}{row}<tr><td>5</td><td>6</td><td>7</td></tr></table>"


@pytest.mark.parametrize(
    "row, label",
    [
        ("<tr><td colspan=3>Cohort 1</td></tr>", "Cohort 1"),  # merged
        (
            "<tr><td>Cohort 1</td><td>Cohort 1</td><td>Cohort 1</td></tr>",
            "Cohort 1",
        ),  # repeated in every cell
        ("<tr><td>Cohort 1</td><td></td><td></td></tr>", "Cohort 1"),  # beside empty cells
        ("<tr><th>Cohort 1</th><th>Cohort 1</th><th>Cohort 1</th></tr>", "Cohort 1"),  # in heading cells
        (
            "<tr><td>COHORT  1</td><td>cohort 1</td><td>Cohort 1</td></tr>",
            "Cohort 1",
        ),  # case and spacing differ
        ("<tr><td>Cohort 1</td><td>Cohort ​1</td><td>Cohort 1</td></tr>", "Cohort 1"),  # fold equal
        ("<tr><td colspan=3>1982</td></tr>", "1982"),  # a number, merged
        # slot rule (laws.md, "A span is notation for repeating the cell"): the first slot holds the label and
        # every other slot holds it or nothing
        ("<tr><td colspan=2>Cohort 1</td><td></td></tr>", "Cohort 1"),  # a span, then a blank slot
        ("<tr><td>Cohort 1</td><td>Cohort 1</td><td></td></tr>", "Cohort 1"),  # repeated, then a blank slot
        ("<tr><td>1982</td><td>1982</td><td>1982</td></tr>", "1982"),  # a number, repeated
    ],
)
def test_a_section_label_reads_the_same_merged_or_repeated(row, label):
    assert section_passes(under(row), label)
    assert not section_passes(under(row), "Cohort 2")


@pytest.mark.parametrize(
    "row",
    [
        "<tr><td>Cohort 1</td><td>Cohort 2</td><td>Cohort 1</td></tr>",  # different labels: data
        "<tr><td></td><td>Cohort 1</td><td>Cohort 1</td></tr>",
        "<tr><td></td><td></td><td></td></tr>",
        "<tr><td>x</td><td>Cohort 1</td><td></td></tr>",  # one label, a value before it
        "<tr><td></td><td>Cohort 1</td><td></td></tr>",  # a heading beside empty cells
    ],
)
def test_a_row_that_is_not_one_label_in_every_cell_is_not_a_section(row):
    assert not section_passes(under(row), "Cohort 1")


@pytest.mark.parametrize("dash", ["\u2014", "-", "...."])
def test_a_row_of_blank_cells_is_no_group_row(dash):
    """A lone dash or a leader is a blank cell: a row of them has no label and ends no section."""
    row = f"<tr><td>{dash}</td><td>{dash}</td><td>{dash}</td></tr>"
    page = under("<tr><td colspan=3>Cohort 1</td></tr>" + row)
    assert section_passes(page, "Cohort 1")
    assert not section_passes(page, dash)


@pytest.mark.parametrize("data", ["Yes", "1 (Reference)", "0", "N/A", "1,240"])
def test_a_row_of_repeated_data_is_a_group_row_for_the_rows_under_it(data):
    row = f"<tr><td>{data}</td><td>{data}</td><td>{data}</td></tr>"
    assert not section_passes(under(row), "Cohort 1")
    assert not section_passes(under(row), "Other")
    # It is the group of the rows under it (as a merged cell is), and a new group row ends the one above
    for first in (
        "<tr><td colspan=3>Cohort 1</td></tr>",
        "<tr><td>Cohort 1</td><td>Cohort 1</td><td>Cohort 1</td></tr>",
    ):
        page = under(first + row)
        with witness_check(locals()):
            assert section_passes(page, data)
        with witness_check(locals()):
            assert section_passes(page, data, row_groups=(data,))
        if data != "\u2014":  # a dash is no word: `Cohort 1 \u2014` still names Cohort 1
            with witness_check(locals()):
                assert not section_passes(page, "Cohort 1")
        with witness_check(locals()):
            assert not section_passes(page, "Other")


def test_a_row_group_names_a_repeated_row_as_it_names_a_merged_one():
    for row in ("<td colspan=3>Cohort 1</td>", "<td>Cohort 1</td><td>Cohort 1</td><td>Cohort 1</td>"):
        page = under(f"<tr>{row}</tr>")
        assert section_passes(page, "Cohort 1", row_groups=("Cohort 1",))
        assert not section_passes(page, "Cohort 1", row_groups=("Cohort 2",))


def test_a_test_naming_the_repeated_value_reads_its_row_as_the_section():
    # The documented price (docs/scoring/table_cell.md, case cell-section-repeated-value): tests name section
    # labels, and a page that writes the named label in every cell of a row has written that section row.
    page = under("<tr><td>Yes</td><td>Yes</td><td>Yes</td></tr>")
    assert section_passes(page, "Yes")
    assert not section_passes(page, "No")


def test_a_cell_a_rowspan_carries_is_the_content_of_every_slot_it_covers():
    # `Male | Male` is a row of one label, a group row; `Male (carried) | 5` holds another value: none
    page = (
        "<table><tr><th>A</th><th>B</th></tr><tr><td rowspan=2>Male</td><td>Male</td></tr>"
        "<tr><td>5</td></tr><tr><td>7</td><td>6</td></tr></table>"
    )
    assert section_passes(page, "Male", cell="6")  # the row `Male | Male` is the group row above it
    assert not section_passes(page, "5", cell="6")  # and `Male (carried) | 5` is no group row after it


def test_a_repeated_section_beside_headings_and_row_groups_keeps_both():
    page = (
        "<table><tr><th>Group</th><th>A</th><th>B</th></tr>"
        "<tr><td>Cohort 1</td><td>Cohort 1</td><td>Cohort 1</td></tr>"
        "<tr><td rowspan=2>Male</td><td>5</td><td>6</td></tr><tr><td>7</td><td>8</td></tr></table>"
    )
    assert section_passes(page, "Cohort 1", cell="8", headings=("B",), row_groups=("Male",))
    assert not section_passes(page, "Cohort 1", cell="8", headings=("A",), row_groups=("Male",))
    assert not section_passes(page, "Cohort 1", cell="8", headings=("B",), row_groups=("Female",))


@pytest.mark.parametrize("first", ["<td colspan=2>Cohort A</td>", "<td>Cohort A</td><td>Cohort A</td>"])
def test_a_repeated_section_matches_within_the_edits_a_merged_one_does(first):
    page = f"<table><tr><th>A</th><th>B</th></tr><tr>{first}</tr><tr><td>5</td><td>6</td></tr></table>"
    assert section_passes(page, "Cohort B", max_diffs=1)
    assert not section_passes(page, "Cohort B")
    assert not section_passes(page, "Other", max_diffs=1)


def test_cells_that_each_match_within_the_edits_but_differ_are_not_a_repeated_section():
    page = under("<tr><td>Cohort A</td><td>Cohort C</td><td>Cohort A</td></tr>")
    assert not section_passes(page, "Cohort B", max_diffs=1)
    assert not section_passes(page, "Cohort A")


def test_a_label_repeated_in_each_cell_reads_the_one_words_fold_full_case_folding():
    """`STRASSE` and `straße` are one word at Words (laws.md, D10), so a row of them is one label repeated."""
    row = "<tr><td>STRASSE</td><td>straße</td><td>Straße</td></tr>"
    assert section_passes(under(row), "Straße")
    assert section_passes(under(row), "strasse")
