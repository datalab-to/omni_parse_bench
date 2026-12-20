"""A table_cell relation text is a cell claim: the text of `headings`, `section`, `row_groups`, a heading cell
or a neighbor is matched as the pivot cell is. A blank is free only where it is an optional site or where
removing it leaves the tokens unchanged, so a blank the page leaves out of a word pair is not free."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_cells

TableCell = table_cells.TableCell


def run(cell: str, html: str, md: int = 0, relations: dict | None = None, **kw) -> bool:
    t = TableCell(cell, relations or {}, md, **kw)
    return table_cells.table_cell(t, views.html(html))[0]


def rows(*rs: str) -> str:
    return "<table>" + "".join(f"<tr>{r}</tr>" for r in rs) + "</table>"


def td(*xs: str) -> str:
    return "".join(f"<td>{x}</td>" for x in xs)


def th(x: str) -> str:
    return f"<th>{x}</th>"


# one wording per kind: (gold with blanks, page with them dropped, page with one letter changed)
# each builder puts `label` in the place the relation reads, and the value `v` as the cell
KINDS = {
    "headings": (lambda label: rows(td(label), td("v")), lambda g: {"headings": (g,)}),
    "section": (lambda label: rows(f"<td colspan=2>{label}</td>", td("v", "w")), lambda g: {"section": g}),
    "row_groups": (lambda label: rows(td(label, "v")), lambda g: {"row_groups": (g,)}),
    "top_heading": (lambda label: rows(th(label), td("v")), lambda g: {"relations": {"top_heading": g}}),
    "left_heading": (lambda label: rows(th(label) + td("v")), lambda g: {"relations": {"left_heading": g}}),
    "right_heading": (lambda label: rows(td("v") + th(label)), lambda g: {"relations": {"right_heading": g}}),
    "up": (lambda label: rows(td(label), td("v")), lambda g: {"relations": {"up": g}}),
    "down": (lambda label: rows(td("v"), td(label)), lambda g: {"relations": {"down": g}}),
    "left": (lambda label: rows(td(label, "v")), lambda g: {"relations": {"left": g}}),
    "right": (lambda label: rows(td("v", label)), lambda g: {"relations": {"right": g}}),
}


def check(kind: str, gold: str, page: str, md: int = 0) -> bool:
    build, args = KINDS[kind]
    return run("v", build(page), md, **args(gold))


def claim(gold: str, page: str, md: int = 0) -> bool:
    """The verdict of the cell claim: `gold` as the whole text of a cell that holds `page`."""
    return run(gold, rows(td(page)), md)


@pytest.mark.parametrize("kind", KINDS)
def test_a_blank_the_page_leaves_out_is_not_free_in_a_relation(kind):
    assert not check(kind, "Sample size b", "Sample sizeb")
    assert not check(kind, "Sample sizeb", "Sample size b")
    assert not check(kind, "Crude GMRs and PValues", "Crude GMRs andPValues")
    assert check(kind, "Sample size b", "Sample size b")


@pytest.mark.parametrize("kind", KINDS)
def test_a_wrong_letter_in_a_relation_still_fails_at_no_budget(kind):
    assert not check(kind, "P value", "R value")
    assert not check(kind, "P value", "R valu")
    assert not check(kind, "Sample size b", "Sample sizec")


@pytest.mark.parametrize("kind", KINDS)
def test_a_blank_between_digits_stays_exact_in_a_relation(kind):
    assert not check(kind, "10 20", "1020")
    assert not check(kind, "1020", "10 20")
    assert check(kind, "10 20", "10 20")


@pytest.mark.parametrize("kind", KINDS)
def test_the_budget_of_a_relation_is_the_budget_of_the_claim(kind):
    assert not check(kind, "P value", "R valuee")
    assert not check(kind, "P value", "Pvalue", md=0)
    assert check(kind, "P value", "R value", md=1)


def test_the_pivot_cell_with_a_dropped_blank_still_fails_at_no_budget():
    page = rows(td("Sample sizeb"))
    assert not run("Sample size b", page)
    assert not run("Sample sizeb", rows(td("Sample size b")))
    assert run("Sample size b", page, md=1)


def test_a_relation_text_with_a_dropped_blank_fails_beside_a_matching_pivot():
    page = rows(td("Sample sizeb"), td("v"))
    assert not run("v", page, relations={"up": "Sample size b"})
    assert run("v", rows(td("Sample size b"), td("v")), relations={"up": "Sample size b"})


def test_a_neighbour_line_is_read_as_a_cell_claim():
    assert not run("v", rows(td("a<br>Sample sizeb"), td("v")), relations={"up": "Sample size b"})
    assert run("v", rows(td("a<br>Sample size b"), td("v")), relations={"up": "Sample size b"})


def test_empty_and_end_sides_are_unchanged():
    page = rows(td("v", ""))
    t = TableCell("v", {}, 0, shapes={"right": "empty"})
    assert table_cells.table_cell(t, views.html(page))[0]
    t = TableCell("v", {}, 0, shapes={"right": "empty"})
    assert not table_cells.table_cell(t, views.html(rows(td("v", "x"))))[0]


def test_a_locator_in_a_math_form_is_still_found_as_before():
    assert run("7", rows(th("$\\ce{2H2O}$"), td("7")), headings=("2H₂O",))
    assert run("7", rows(th("$^{14}\\mathrm{C}$"), td("7")), relations={"top_heading": "¹⁴C"})


DIGIT_LETTER = [
    ("10 y", "10y"),
    ("55 events", "55events"),
    ("75\u201384 n (%)", "75\u201384n (%)"),
    ("35838 MIC", "35838MIC"),
    ("Stage 1 Pre-Op", "Stage 1Pre-Op"),
    ("B 2023", "B2023"),
    ("B 23", "B23"),
    ("300 m g", "300 mg"),
    ("300 mg", "300 m g"),
    ("CATHGEN MI Logistic regression\u2020", "CATHGENMI Logistic regression\u2020"),
]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(("spaced", "glued"), DIGIT_LETTER)
def test_a_relation_text_has_the_verdict_of_the_cell_claim(kind, spaced, glued):
    assert check(kind, spaced, glued) == claim(spaced, glued)
    assert check(kind, glued, spaced) == claim(glued, spaced)


@pytest.mark.parametrize("kind", KINDS)
def test_a_changed_digit_or_letter_beside_a_digit_letter_blank_still_fails(kind):
    assert not check(kind, "10 y", "11 y")
    assert not check(kind, "55 events", "56 events")
    assert not check(kind, "Stage 1", "Stage 7")
    assert not check(kind, "10 20", "1020")
    assert not check(kind, "1020", "10 20")


def test_the_pivot_cell_digit_letter_blank_keeps_its_verdict():
    # a glued run of 1-3 letters joins the number, a spaced one is a word: `10 y` is not `10y`
    assert not run("10 y", rows(td("10y")))
    assert not run("10y", rows(td("10 y")))


def test_a_math_header_with_blanks_locates_the_cell():
    page = rows(th("Niraparib 300 $m g + A A P$"), td("v"))
    assert run("v", page, headings=("Niraparib 300 mg + AAP",))


@pytest.mark.parametrize("sym", ["%", "-"])
def test_a_symbol_only_heading_locates_its_column(sym):
    page = rows(th("Item") + th(sym), td("A", "12"))
    assert run("12", page, headings=(sym,))
    assert not run("12", page, headings=("Item",))
