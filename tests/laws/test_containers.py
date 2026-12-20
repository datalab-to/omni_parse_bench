# ruff: noqa: E501  (a proposition statement is one sentence and is quoted whole in every failure message)
"""What follows for tables, format and layout, in the exact order of docs/scoring/laws.md section 7b.

Every test states its proposition in its name, tries the proposition in both directions (a rewrite that must keep the verdict,
a change that must flip it) and reports each broken case as `Proposition "<statement>" broke on claim <id> with output
<html>: expected <...>, got <...> because <...>`. Several propositions are red against the scorer as it is: each says so
in its docstring (`RED today`), and stays red until the scorer obeys the proposition.
"""

from __future__ import annotations

import pytest
from support.witness import witness_check

from omni_parse_bench import tables
from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import (
    blank_fields,
    format_marks,
    layout,
    runners,
    schema,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import headings as hd
from omni_parse_bench.scorers.unit_tests import list_markers as fs
from omni_parse_bench.scorers.unit_tests import table_cells as tc
from omni_parse_bench.scorers.unit_tests import table_shape as ts

from .registry import mismatch, verdict_word

_RELATIONS = ("up", "down", "left", "right", "top_heading", "left_heading", "right_heading")


class Law:
    """Collects every broken case of one proposition and reports them together."""

    def __init__(self, statement: str):
        self.statement = statement
        self.broken: list[str] = []

    def expect(self, claim: str, output: str, expected: bool, got: bool, because: str) -> None:
        if expected != got:
            self.broken.append(
                f'Proposition "{self.statement}" broke on claim {claim} '
                + mismatch(output, verdict_word(expected), verdict_word(got), because)
            )

    def same(self, claim: str, outputs: dict[str, bool], because: str) -> None:
        if len(set(outputs.values())) > 1:
            self.broken.append(
                f'Proposition "{self.statement}" broke on claim {claim} with outputs '
                f"{ {k: verdict_word(v) for k, v in outputs.items()} }: expected one verdict, got several because {because}"
            )

    def done(self) -> None:
        assert not self.broken, "\n" + "\n".join(self.broken)


def cell(cell_text: str, html: str, k: int = 0, **kw) -> bool:
    """`table_cell` on a page: `kw` holds the relations (`up` ... `right_heading`) and `headings`, `section`,
    `row_groups`, `shapes`."""
    rel = {key: kw.pop(key) for key in list(kw) if key in _RELATIONS}
    return tc.table_cell(tc.TableCell(cell_text, rel, k, **kw), views.html(html))[0]


def present(claim: str, html: str, k: int = 0) -> bool:
    return text_claims.present(schema.Present(schema.Text(claim, k)), views.html(html))[0]


def fmt(html: str, span: str, marks=(), absent=(), before=None, after=None) -> bool:
    p = format_marks.Format(before, span, after, 0, tuple(marks), tuple(absent))
    return format_marks.format_mark(p, views.html(html))[0]


def table(*rows: str) -> str:
    return "<table>" + "".join(f"<tr>{r}</tr>" for r in rows) + "</table>"


# ------------------------------------------------------------------------------------------------ tables


def test_a_whole_cell_claim_reads_as_the_same_text_in_a_paragraph():
    """Both directions: equal texts pass in the cell and in the paragraph; one changed digit or an extra word
    fails in both."""
    law = Law(
        "A whole-cell claim matches a table cell exactly when it matches the same text alone in a paragraph."
    )
    for claim, text, k, whole in (
        ("1,240", "1,240", 0, True),
        ("Total due", "Total  due", 0, True),
        ("Rent", "Rents", 1, True),
        ("1,240", "1,241", 0, False),
        ("Total", "Total due", 0, False),
        ("Rent", "Rents", 0, False),
    ):
        html = table(f"<td>{text}</td>")
        law.expect(
            f"{claim!r} in {text!r}", html, whole, cell(claim, html, k), "a cell is read as a paragraph is"
        )
        if whole:
            law.expect(
                f"{claim!r} in a paragraph",
                f"<p>{text}</p>",
                whole,
                present(claim, f"<p>{text}</p>", k),
                "the same text alone",
            )
    law.done()


def test_a_relation_text_is_read_as_a_cell_claim():
    """RED today: a blank the page leaves out of a relation text is free (`Stage 1Pre-Op` is read as `Stage
    1 Pre-Op`); the proposition reads it as a cell claim, where it fails. A trailing leader and a
    footnote mark stay free."""
    law = Law(
        "A relation text is matched as a cell claim: only an optional site or a blank whose removal leaves the tokens unchanged is free."
    )
    row = lambda left: table(f"<td>{left}</td><td>5</td>")
    for left, want, expected, because in (
        ("Stage 1Pre-Op", "Stage 1 Pre-Op", False, "the page glues two words the gold keeps apart"),
        ("Stage 1 Pre-Op", "Stage 1 Pre-Op", True, "equal text"),
        ("Hettinger....", "Hettinger", True, "a trailing leader run is an optional site"),
        ("Hettinger<sup>a</sup>", "Hettinger", True, "a footnote mark is an optional site"),
        ("Stage 2 Pre-Op", "Stage 1 Pre-Op", False, "a changed digit"),
    ):
        law.expect(f"left {want!r}", row(left), expected, cell("5", row(left), left=want), because)
    law.done()


def test_a_span_is_notation_for_repeating_the_cell():
    """Each relation gives one verdict whether the spanning cell is written once or once per slot; a relation
    the page does not hold fails in both."""
    law = Law(
        "A relation that holds with a spanning cell holds with the cell written in each slot it covers, and a false one fails in both."
    )
    rowspan = (
        table("<td rowspan=2>A</td><td>5</td>", "<td>6</td>"),
        table("<td>A</td><td>5</td>", "<td>A</td><td>6</td>"),
    )
    colspan = (
        table("<td colspan=2>Cohort</td>", "<td>5</td><td>6</td>"),
        table("<td>Cohort</td><td>Cohort</td>", "<td>5</td><td>6</td>"),
    )
    for name, (spanned, repeated), anchor, rel, want, holds in (
        ("rowspan left", rowspan, "6", "left", "A", True),
        ("rowspan left wrong", rowspan, "6", "left", "B", False),
        ("colspan up", colspan, "6", "up", "Cohort", True),
        ("colspan up wrong", colspan, "6", "up", "Group", False),
        ("colspan headings", colspan, "6", "headings", ("Cohort",), True),
    ):
        kw = {rel: want}
        law.expect(f"{name} spanned", spanned, holds, cell(anchor, spanned, **kw), "the span is written once")
        law.expect(
            f"{name} repeated",
            repeated,
            holds,
            cell(anchor, repeated, **kw),
            "the span is written in each slot",
        )
    law.done()


def test_a_blank_under_a_flattened_span_continues_it():
    """RED today for the unrecovered 2D slot: the blank is read both ways."""
    law = Law(
        "A blank continues its value left in a head row and down in a body row, up to the next non-blank entry; a slot both readings would fill stays blank."
    )
    column = table(
        "<td>A</td><td>5</td>",
        "<td></td><td>6</td>",
        "<td>B</td><td>7</td>",
        "<td></td><td>8</td>",
        "<td></td><td>9</td>",
    )
    for anchor, want, holds, because in (
        ("6", "A", True, "the blank continues A"),
        ("7", "A", False, "B ends the continuation"),
        ("8", "B", True, "the blank continues B"),
        ("9", "B", True, "the blanks continue B to the end of the table"),
        ("8", "A", False, "A does not reach past B"),
    ):
        law.expect(f"left {want} of {anchor}", column, holds, cell(anchor, column, left=want), because)
    broken = table("<td>A</td><td>5</td>", "<td>B</td><td>6</td>")
    law.expect("text ends it", broken, False, cell("6", broken, left="A"), "B is the neighbour")
    across = table("<th>Cohort</th><th></th>", "<td>5</td><td>6</td>")
    law.expect(
        "a flattened column span in a head row is read",
        across,
        True,
        cell("6", across, up="Cohort"),
        "the blank continues Cohort to its left",
    )
    body_across = table("<th>H1</th><th>H2</th>", "<td>Group</td><td></td>", "<td>5</td><td>6</td>")
    law.expect(
        "a blank to the right in a body row is not a continuation",
        body_across,
        False,
        cell("6", body_across, up="Group"),
        "body blanks continue downward only",
    )
    two_d = table(
        "<th>H1</th><th>H2</th><th>H3</th>", "<td>G</td><td></td><td>x</td>", "<td></td><td></td><td>y</td>"
    )
    law.expect(
        "a 2D flattened span: the ambiguous interior stays blank",
        two_d,
        False,
        cell("y", two_d, left="G"),
        "no rectangle is read",
    )
    written = table("<td colspan=2 rowspan=2>G</td><td>x</td>", "<td>y</td>")
    law.expect(
        "the same span written as a span is read",
        written,
        True,
        cell("x", written, left="G"),
        "a written span",
    )
    law.done()


def test_header_writing_is_one_head():
    """RED today: a heading row written with bold `td` cells, or half with `th`, is not read as the heads that
    an all-`th` row is."""
    law = Law(
        "A table whose headings are written with th, in thead or as bold td has the same heading relations."
    )
    two = lambda top, mid: table(f"<td colspan=2>{top}</td>", mid, "<td>5</td><td>6</td>")
    writings = {
        "th": two(
            "<th colspan=2>Group</th>".replace("<th colspan=2>", "").replace("</th>", ""),
            "<th>A</th><th>B</th>",
        ),
    }
    writings = {
        "all th": table("<th colspan=2>Group</th>", "<th>A</th><th>B</th>", "<td>5</td><td>6</td>"),
        "bold td": table(
            "<td colspan=2><b>Group</b></td>", "<td><b>A</b></td><td><b>B</b></td>", "<td>5</td><td>6</td>"
        ),
        "bold over th": table(
            "<td colspan=2><b>Group</b></td>", "<th>A</th><th>B</th>", "<td>5</td><td>6</td>"
        ),
        "thead": "<table><thead><tr><th colspan=2>Group</th></tr><tr><th>A</th><th>B</th></tr></thead><tr><td>5</td><td>6</td></tr></table>",
    }
    for want, holds in (("Group", True), ("B", True), ("C", False)):
        law.same(
            f"top_heading {want!r}",
            {n: cell("6", h, top_heading=want) for n, h in writings.items()},
            "heading writings are one head",
        )
        for n, h in writings.items():
            law.expect(
                f"top_heading {want!r} ({n})",
                h,
                holds,
                cell("6", h, top_heading=want),
                "head cells are heads however written",
            )
    side = {
        "th": table("<th>Row</th><td>x</td>"),
        "bold td": table("<td><b>Row</b></td><td>x</td>"),
    }
    law.same(
        "left_heading 'Row'", {n: cell("x", h, left_heading="Row") for n, h in side.items()}, "a row head"
    )
    law.done()


def test_a_bold_cell_in_a_body_row_is_not_a_head():
    law = Law(
        "A single bold cell among plain cells is a value, not a head, and adding one changes no heading relation."
    )
    plain = table("<th>Year</th><th>Total</th>", "<td>2024</td><td>1,240</td>", "<td>2025</td><td>1,300</td>")
    total = table(
        "<th>Year</th><th>Total</th>", "<td>2024</td><td>1,240</td>", "<td><b>Sum</b></td><td>1,300</td>"
    )
    for want, holds in (("Total", True), ("Sum", False)):
        law.expect(
            f"top_heading {want!r} of 1,300",
            total,
            holds,
            cell("1,300", total, top_heading=want),
            "a bold value is not a head",
        )
    law.expect(
        "left_heading Sum of 1,300",
        total,
        True,
        cell("1,300", total, left_heading="Sum"),
        "the first cell of the row serves",
    )
    law.same(
        "top_heading 'Total'",
        {
            "plain": cell("1,300", plain, top_heading="Total"),
            "bold total": cell("1,300", total, top_heading="Total"),
        },
        "adding a bold value moves no head",
    )
    mid = table(
        "<th>Year</th><th>Total</th>",
        "<td>x</td><td>1</td>",
        "<td><b>Sum</b></td><td>2</td>",
        "<td>y</td><td>3</td>",
    )
    law.expect(
        "top_heading Total of 3, past a bold cell",
        mid,
        True,
        cell("3", mid, top_heading="Total"),
        "a bold body cell does not move the head",
    )
    law.expect(
        "top_heading Year of y",
        mid,
        True,
        cell("y", mid, top_heading="Year"),
        "a bold body cell does not move the head",
    )
    law.expect(
        "top_heading Sum of y",
        mid,
        False,
        cell("y", mid, top_heading="Sum"),
        "a bold body cell is not a head",
    )
    law.done()


def test_every_lane_has_a_head_and_the_heading_path_only_grows_downward():
    law = Law("Every lane has a head, and the cells over a cell contain the cells over the cell above it.")
    page = table(
        "<th colspan=2>Group</th>", "<th>A</th><th>B</th>", "<td>1</td><td>2</td>", "<td>3</td><td>4</td>"
    )
    for anchor, path in (
        ("1", ("Group", "A")),
        ("3", ("Group", "A")),
        ("2", ("Group", "B")),
        ("4", ("Group", "B")),
    ):
        law.expect(
            f"headings of {anchor}", page, True, cell(anchor, page, headings=path), "the path over the cell"
        )
    law.expect(
        "headings of 3 hold for 1",
        page,
        True,
        cell("1", page, headings=("Group", "A")),
        "the cell above has the same path",
    )
    law.expect("top_heading A of 3", page, True, cell("3", page, top_heading="A"), "a head exists")
    plain = table("<td>h1</td><td>h2</td>", "<td>1</td><td>2</td>", "<td>3</td><td>4</td>")
    law.expect(
        "no written head: the first row serves",
        plain,
        True,
        cell("4", plain, top_heading="h2"),
        "the outermost entry",
    )
    law.done()


def test_a_blank_field_below_a_header_row_is_the_same_for_every_header_writing():
    """RED today: `blank_field` takes only `th` or `thead` for a header row, so a bold `td` row reads the
    field to the right."""
    law = Law(
        "A label in a header row has its field below it, however the heads are written; a single bold body cell makes no header row."
    )

    def blank_field(html: str) -> bool:
        p = blank_fields.BlankField(schema.Text("Name", 0), )
        return runners.run("blank_field", p, views.html(html))[0]

    below = {
        "th": ("<th>Name</th><th>Age</th>", "<td></td><td></td>"),
        "bold td": ("<td><b>Name</b></td><td><b>Age</b></td>", "<td></td><td></td>"),
    }
    for name, (head, body) in below.items():
        blank, filled = table(head, body), table(head, "<td>Bo</td><td></td>")
        law.expect(f"blank below ({name})", blank, True, blank_field(blank), "the field is the cell below")
        law.expect(f"text below ({name})", filled, False, blank_field(filled), "the field holds text")
    thead = "<table><thead><tr><th>Name</th><th>Age</th></tr></thead><tr><td></td><td></td></tr></table>"
    law.expect("blank below (thead)", thead, True, blank_field(thead), "the field is the cell below")
    body_row = table("<td>x</td><td>y</td>", "<td><b>Name</b></td><td></td>")
    law.expect(
        "a bold body cell: the field is to the right",
        body_row,
        True,
        blank_field(body_row),
        "a body row, field to the right",
    )
    law.done()




def test_a_spanning_label_and_a_group_row_are_one_row_group():
    """Four writings of one group give one verdict; a new group row ends the group."""
    law = Law(
        "The group of a row is the same whether its label spans the rows from the left or is a row of its own above."
    )
    writings = {
        "rowspan label": table("<td rowspan=2>Male</td><td>x</td><td>5</td>", "<td>y</td><td>6</td>"),
        "group row spanning": table(
            "<td colspan=2>Male</td>", "<td>x</td><td>5</td>", "<td>y</td><td>6</td>"
        ),
        "group row continued": table(
            "<td>Male</td><td></td>", "<td>x</td><td>5</td>", "<td>y</td><td>6</td>"
        ),
        "group row repeated": table(
            "<td>Male</td><td>Male</td>", "<td>x</td><td>5</td>", "<td>y</td><td>6</td>"
        ),
    }
    for name, html in writings.items():
        law.expect(
            f"row_groups Male ({name})",
            html,
            True,
            cell("6", html, row_groups=("Male",)),
            "the label groups the row",
        )
        law.expect(
            f"row_groups Female ({name})",
            html,
            False,
            cell("6", html, row_groups=("Female",)),
            "no such group",
        )
        if name.startswith("group row"):
            law.expect(
                f"section Male ({name})",
                html,
                True,
                cell("6", html, section="Male"),
                "the group row above is the section",
            )
    closed = table(
        "<td colspan=2>Male</td>", "<td>x</td><td>5</td>", "<td colspan=2>Female</td>", "<td>z</td><td>7</td>"
    )
    law.expect(
        "row_groups Male after Female",
        closed,
        False,
        cell("7", closed, row_groups=("Male",)),
        "a new group row ends the group",
    )
    law.expect("row_groups Female", closed, True, cell("7", closed, row_groups=("Female",)), "the new group")
    law.done()


def test_a_pipe_table_and_an_html_table_read_the_same_grid():
    """A Markdown output is converted once, by the adapter: the stored HTML of a pipe table reads as the
    HTML table."""
    law = Law(
        "A Markdown pipe table and the HTML table of the same rows give the same cells, heads and verdicts."
    )
    md = "| Year | Total |\n|---|---|\n| 2024 | 1,240 |\n"
    html = "<table><thead><tr><th>Year</th><th>Total</th></tr></thead><tr><td>2024</td><td>1,240</td></tr></table>"
    for want, holds in (("Total", True), ("Year", False)):
        for name, page in (("html", html), ("converted markdown", markdown.to_html(md))):
            view = views.html(page)
            law.expect(
                f"top_heading {want!r} ({name})",
                page,
                holds,
                tc.table_cell(tc.TableCell("1,240", {"top_heading": want}, 0), view)[0],
                "one grid",
            )
    law.done()


_GRIDS = (
    table("<td rowspan=2>A</td><td>5</td>", "<td>6</td>"),
    table("<td colspan=2>H</td>", "<td>1</td><td>2</td>", "<td>3</td>"),
    table("<td>a</td><td rowspan=2 colspan=2>b</td>", "<td>c</td>", "<td>d</td><td>e</td><td>f</td>"),
    table("<th>h</th><th>i</th>", "<td>1</td>"),
)


def test_neighbours_are_symmetric():
    law = Law(
        "An entry is below another exactly when the other is above it, right of it exactly when the other is left of it, and never its own neighbour."
    )
    for html in _GRIDS:
        for t in tables.of(views.html(html)):
            for x in t.text:
                if x in t.up[x] | t.down[x] | t.left[x] | t.right[x]:
                    law.broken.append(
                        f'Proposition "{law.statement}" broke on claim {x} with output {html[:80]!r}: an entry is its own neighbour'
                    )
                for y in t.down[x]:
                    law.expect(f"{x} above {y}", html, True, x in t.up[y], "down and up are inverse")
                for y in t.right[x]:
                    law.expect(f"{x} left of {y}", html, True, x in t.left[y], "right and left are inverse")
    law.done()


def test_added_content_never_loses_a_cell_pass():
    law = Law(
        "Adding a table, a row, a column or text outside the cell never loses a pass of a table_cell claim."
    )
    base = table("<th>Year</th><th>Total</th>", "<td>2024</td><td>1,240</td>")
    for name, page in (
        ("another table before", table("<td>x</td>") + base),
        ("another table after", base + table("<td>1,240</td>")),
        (
            "a row",
            table("<th>Year</th><th>Total</th>", "<td>2023</td><td>9</td>", "<td>2024</td><td>1,240</td>"),
        ),
        ("text around", f"<p>Intro</p>{base}<p>Outro</p>"),
    ):
        law.expect(
            name,
            page,
            True,
            cell("1,240", page, left="2024", top_heading="Total"),
            "added content is not read by the claim",
        )
    law.expect(
        "changed neighbour still fails", base, False, cell("1,240", base, left="2023"), "a wrong relation"
    )
    law.done()


def test_added_content_between_an_anchor_and_its_named_neighbour_can_lose_the_pass():
    law = Law(
        "Adding a table, a row, a column or text outside the anchor's cell never loses a pass of a table_cell claim that has no empty or end, unless the added content changes a cell or ray that a named relation of the claim reads: the anchor, its witnesses, the slots between them, or the edge ray a lane-head reads."
    )
    for name, rows, holds in (
        ("anchor then its neighbour", ("A", "B"), True),
        ("a row between them", ("A", "X", "B"), False),
        ("a row after the neighbour", ("A", "B", "X"), True),
        ("a row above the anchor", ("X", "A", "B"), True),
    ):
        page = table(*(f"<td>{x}</td>" for x in rows))
        law.expect(
            name, page, holds, cell("A", page, down="B"), "the band between the anchor and its neighbour"
        )
    law.done()


def test_a_heading_added_to_a_lane_that_had_none_can_lose_the_pass_and_a_real_heading_never_does():
    law = Law(
        "Adding a table, a row, a column or text outside the anchor's cell never loses a pass of a table_cell claim that has no empty or end, unless the added content changes a cell or ray that a named relation of the claim reads: the anchor, its witnesses, the slots between them, or the edge ray a lane-head reads."
    )
    for rel, bare, real, lane in (
        ("top_heading", ("<td>H</td>", "<td>5</td>"), ("<th>H</th>", "<td>5</td>"), "row"),
        ("left_heading", ("<td>H</td><td>5</td>",), ("<th>H</th><td>5</td>",), "col"),
    ):
        z = "<td>Z</td>"
        zh = "<th>Z</th>"
        if lane == "row":
            pages = (
                ("no th: a row after", (*bare, z), True),
                ("no th: a th row above", (zh, *bare), False),
                ("no th: a body row above", (z, *bare), False),
                ("th H: a th row above", (zh, *real), True),
                ("th H: a body row above", (z, *real), True),
                ("th H: a body row between", (real[0], z, real[1]), True),
                ("th H: a row after", (*real, z), True),
            )
        else:
            pages = (
                ("no th: a col after", (bare[0] + z,), True),
                ("no th: a th col left", (zh + bare[0],), False),
                ("no th: a body col left", (z + bare[0],), False),
                ("th H: a th col left", (zh + real[0],), True),
                ("th H: a body col left", (z + real[0],), True),
                ("th H: a body col between", (real[0][: real[0].index("<td>")] + z + "<td>5</td>",), True),
                ("th H: a col after", (real[0] + z,), True),
            )
        for name, rows, holds in pages:
            page = table(*rows)
            law.expect(f"{rel} {name}", page, holds, cell("5", page, **{rel: "H"}), "the edge fallback")
    law.done()


def test_a_group_row_added_between_an_anchor_and_its_section_row_becomes_the_section():
    law = Law(
        "Adding a table, a row, a column or text outside the anchor's cell never loses a pass of a table_cell claim that has no empty or end, unless the added content changes a cell or ray that a named relation of the claim reads: the anchor, its witnesses, the slots between them, or the edge ray a lane-head reads."
    )
    sec = lambda label: f"<td colspan=2>{label}</td>"  # noqa: E731
    data = "<td>5</td><td>6</td>"
    for name, rows, holds in (
        ("the section row above the anchor", (sec("old"), data), True),
        ("a group row between them", (sec("old"), sec("new"), data), False),
        ("a repeated value row between them", (sec("old"), "<td>Z</td><td>Z</td>", data), False),
        ("a group row above the section row", (sec("new"), sec("old"), data), True),
        ("a group row after the anchor", (sec("old"), data, sec("new")), True),
        ("a data row between them", (sec("old"), "<td>7</td><td>8</td>", data), True),
    ):
        page = table(*rows)
        law.expect(name, page, holds, cell("5", page, section="old"), "the section row the claim reads")
    law.done()


def test_the_section_is_the_nearest_section_row_and_a_text_cell_on_it_changes_it():
    law = Law(
        "Adding a table, a row, a column or text outside the anchor's cell never loses a pass of a table_cell claim that has no empty or end, unless the added content changes a cell or ray that a named relation of the claim reads: the anchor, its witnesses, the slots between them, or the edge ray a lane-head reads."
    )
    sec = lambda label: f"<td colspan=2>{label}</td>"  # noqa: E731
    data, text_row = "<td>5</td><td>6</td>", "<td>7</td><td>8</td>"
    for name, section, rows, holds in (
        ("two section rows: the nearest is the section", "B", (sec("A"), sec("B"), data), True),
        ("two section rows: the one above it is not", "A", (sec("A"), sec("B"), data), False),
        ("two section rows: the two are not one section", "A B", (sec("A"), sec("B"), data), False),
        ("a text row between the section rows", "B", (sec("A"), text_row, sec("B"), data), True),
        ("a section row", "Sec", (sec("Sec"), data), True),
        ("a cell with text added to the section row", "Sec", ("<td>Sec</td><td>X</td>", data), False),
        ("a blank cell added to the section row", "Sec", ("<td>Sec</td><td></td>", data), True),
    ):
        page = table(*rows)
        law.expect(name, page, holds, cell("5", page, section=section), "the section row the claim reads")
    law.done()


_BLANK = (
    "",
    " ",
    "&nbsp;",
    "&#8203;",
    "....",
    "—",
    "-",
    "–",
    "...",
    "*",
    "☐",
    "<b></b>",
    "<s>old</s>",
    "<del>old</del> <s>x</s>",
)
_FILLED = ("0", "a", "☑", "<img src=x.png>", '<img src=x.png alt="">', '<img src=x.png alt="logo">')


_INLINE = (
    "a<img src=x>b",
    "a<img src=x alt=''>b",
    "a<svg><circle/></svg>b",
    "a<canvas></canvas>b",
    "a<video></video>b",
    "x<sup>2</sup>",
    "$x^2$ and \\(y_1\\)",
    "a<br>b",
    "a<s>old</s> new",
)


def test_a_cell_is_read_as_a_paragraph_is():
    """The same inline content gives the same tokens in a paragraph and in a table cell."""
    from omni_parse_bench.reading import reader

    law = Law(
        "A table cell is read by the reader's rules for a paragraph: the same inline content, the same tokens."
    )

    def kinds(tokens):
        return [(t.text, t.cls, tuple(sorted(t.markup))) for t in tokens]

    for content in _INLINE:
        para = reader.read(f"<p>{content}</p>")
        grid = f"<table><tr><td>{content}</td></tr></table>"
        doc = reader.read(grid)
        cell = doc.tables[0].cells[0]
        got = kinds(doc.tokens[cell.first : cell.last])
        law.expect(
            f"{content!r} in a cell",
            grid,
            True,
            got == kinds(para.tokens),
            "the cell is read with the paragraph's rules",
        )
    law.done()


def test_a_cell_claim_crosses_an_image_as_a_paragraph_claim_does():
    """The claim and the page are read by the same rules: an image in a cell is the same mark as in a
    paragraph."""
    law = Law("A claim reads across an image in a table cell exactly as it reads across it in a paragraph.")
    for page_text in ("a<img src=x>b", "a<img src=x alt=''>b", "a<canvas></canvas>b", "a <img src=x> b"):
        for claim in (
            "ab",
            "a b",
            "a x b",
        ):  # whole-cell claims: a cell claim is the whole text, as a paragraph claim
            # that spans it
            para = present(claim, f"<p>{page_text}</p>")
            grid = table(f"<td>{page_text}</td>")
            law.expect(
                f"{claim!r} on a cell {page_text!r}", grid, para, cell(claim, grid), "the paragraph's verdict"
            )
    law.done()


def test_an_image_in_a_cell_is_content_at_the_edge_alone_and_between_text():
    """An image is content anywhere: the same mark in a claim and on a page, in a cell as in a paragraph."""
    law = Law(
        "An image in a table cell is content wherever it stands: a cell claim reads it as a paragraph claim does."
    )
    edge, trail = table('<td><img src=a alt="p">X</td><td>T</td>'), table("<td>X<img src=a></td><td>T</td>")
    only, mid = table("<td><img src=a></td><td>T</td>"), table("<td>X <img src=a> Y</td><td>T</td>")
    law.expect(
        "cell claim X, image before X",
        edge,
        False,
        cell("X", edge),
        "the image is content: the cell is not X",
    )
    law.expect(
        "cell claim X, image after X",
        trail,
        False,
        cell("X", trail),
        "the image is content: the cell is not X",
    )
    law.expect(
        "neighbour claim X, image before X", edge, False, cell("T", edge, left="X"), "the neighbour is not X"
    )
    law.expect("cell claim X Y, image between", mid, False, cell("X Y", mid), "an edge inside the claim")
    law.expect("cell that is only an image, claim X", only, False, cell("X", only), "no text, one image")
    law.expect(
        "the cell the page writes without the image",
        table("<td>X</td><td>T</td>"),
        True,
        cell("X", table("<td>X</td><td>T</td>")),
        "the same cell",
    )
    for page in (edge, trail, mid):  # present finds the text as a window, as in a paragraph
        want = "X Y" if page is mid else "X"
        law.expect(
            f"present {want!r}",
            page,
            page is not mid,
            present(want, page),
            "a window of the text; not across an image",
        )
    law.done()


def test_a_blank_cell_is_one_thing_in_every_test():
    """RED today: `empty_cell_ratio` and the shapes read a lone dash, asterisk or empty box as text."""
    law = Law(
        "A cell with no non-optional letter, digit or checked box and no image is blank to empty, end, empty_cell_ratio and blank_field."
    )
    for enc in _BLANK + _FILLED:
        blank = enc in _BLANK
        html = table(f"<td>A</td><td>{enc}</td>")
        law.expect(
            f"empty right of A ({enc!r})",
            html,
            blank,
            cell("A", html, shapes={"right": "empty"}),
            "blank is one definition",
        )
        law.expect(
            f"end right of A ({enc!r})",
            html,
            blank,
            cell("A", html, shapes={"right": "end"}),
            "blank is one definition",
        )
        big = table(*[("<td>a</td>" * 1 + f"<td>{enc}</td>" * 4) for _ in range(5)])
        passed = ts.empty_cell_ratio(ts.EmptyCellRatio(0.5), views.html(big))[0]
        law.expect(
            f"ratio of 20 cells, 16 of {enc!r}", big, not blank, passed, "a blank cell counts as empty"
        )
        field = f"<p>Name: {enc}</p>"
        got = blank_fields.blank_after(blank_fields.BlankField(schema.Text("Name:", 0), ), views.html(field)
        )[0]
        law.expect(f"blank_field Name: {enc!r}", field, blank, got, "blank is one definition")
    law.done()


def test_the_end_of_a_table_is_a_blank_field():
    """RED today: a table written right after the anchor's table is read as a continuation of it."""
    law = Law(
        "{end} holds when every slot beyond the cell is blank in its own table; a table written after it is another table."
    )
    own = table("<td>A</td><td>5</td>", "<td>B</td><td>6</td>")
    after = own + table("<td>C</td><td>7</td>")
    gap = table("<td>A</td><td>5</td>", "<td>B</td><td></td>")
    law.expect("end below B", own, True, cell("B", own, shapes={"down": "end"}), "nothing below B")
    law.expect("end below A", own, False, cell("A", own, shapes={"down": "end"}), "B is below A")
    law.expect(
        "end below B, a table follows",
        after,
        True,
        cell("B", after, shapes={"down": "end"}),
        "the next table is another table",
    )
    law.expect("empty right of B", gap, True, cell("B", gap, shapes={"right": "empty"}), "a blank slot")
    law.expect("empty right of A", gap, False, cell("A", gap, shapes={"right": "empty"}), "5 is right of A")
    law.done()


def test_the_table_guards_judge_slots_of_tables_outside_figures():
    """RED today: `empty_cell_ratio` counts a spanning cell once, and `no_block_in_cell` knows 18 block
    tags."""
    law = Law(
        "max_tables counts tables outside figures, empty_cell_ratio counts slots, and no_block_in_cell fails on a block descendant of a cell."
    )
    full = "<td>a</td><td>b</td><td>c</td><td>d</td>"
    span = table(*[full] * 4, "<td colspan=4></td>")
    rep = table(*[full] * 4, "<td></td>" * 4)
    ratio = lambda h: ts.empty_cell_ratio(ts.EmptyCellRatio(0.1), views.html(h))[0]
    law.expect("a blank row, spanning", span, False, ratio(span), "four blank slots of twenty")
    law.expect("a blank row, written four times", rep, False, ratio(rep), "four blank slots of twenty")
    law.expect("no blank row", table(*[full] * 5), True, ratio(table(*[full] * 5)), "no blank slot")
    maxt = lambda n, h: ts.max_tables(ts.MaxTables(n), views.html(h))[0]
    nested = table("<td>" + table("<td>x</td>") + "</td>")
    law.expect("a nested table counts", nested, False, maxt(1, nested), "two tables")
    fig = "<figure>" + table("<td>x</td>") + "</figure>"
    law.expect("a figure's table is not counted", fig, True, maxt(0, fig), "figure scope")
    block = lambda h: ts.no_block_in_cell(ts.NoBlockInCell(), views.html(table(f"<td>a{h}</td>")))[0]
    for tag in ("p", "ul", "table", "section", "article", "header", "form", "fieldset", "address", "details"):
        inner = f"<{tag}>b</{tag}>" if tag != "table" else "<table><tr><td>b</td></tr></table>"
        law.expect(f"<{tag}> in a cell", inner, False, block(inner), "a block box in a cell")
    law.expect("two line breaks", "<br><br>", False, block("<br><br>"), "a blank line")
    law.expect(
        "one line break and a mark",
        "<br><b>b</b><sup>1</sup>",
        True,
        block("<br><b>b</b><sup>1</sup>"),
        "inline only",
    )
    law.done()


GOLD_TEXT = "The committee met on Monday to review the budget and the plans for the new library downtown."
INVENTED = (
    "zorbulax quimperdoodle flembazoo wrintle gorphonic stibbletwist pomfleratt dunkerwump "
    "snorkelplex gribbledorf wantlemash trabblequix"
)


def invented(html: str, scope: str) -> bool:
    """`no_invented_text` at `scope` on a page whose gold text is GOLD_TEXT."""
    from omni_parse_bench.scorers.unit_tests import no_invented

    try:
        t = no_invented.NoInventedText(GOLD_TEXT, (), 40, 10, 10, scope)
    except TypeError as exc:
        raise AssertionError(f"the guard has no `scope` ({scope!r}): {exc}") from exc
    return no_invented.no_invented_text(t, views.html(html))[0]


def test_a_table_guard_is_the_text_guard_run_on_the_cells():
    """RED today: `no_invented_text` has no scope; it reads prose and cells together."""
    law = Law(
        "The text scope judges text outside tables and the table scope judges table cells, with the same parameters."
    )
    honest = f"<p>{GOLD_TEXT}</p>"
    in_prose = f"<p>{GOLD_TEXT}</p><p>{INVENTED}</p>"
    in_cell = f"<p>{GOLD_TEXT}</p>" + table(f"<td>{INVENTED}</td>")
    in_figure = f"<p>{GOLD_TEXT}</p><figure><p>{INVENTED}</p></figure>"
    for name, page, text_scope, table_scope in (
        ("honest page", honest, True, True),
        ("invented prose", in_prose, False, True),
        ("invented cell", in_cell, True, False),
        ("invented text in a figure", in_figure, True, True),
    ):
        law.expect(f"{name}, text scope", page, text_scope, invented(page, "text"), "text outside tables")
        law.expect(f"{name}, table scope", page, table_scope, invented(page, "table"), "the cells of tables")
    law.done()


def alt_guard(html: str) -> bool:
    """The alt-text image guard on a page (named `alt_text`, or the old `min_alt_images` kept)."""
    from omni_parse_bench.scorers.unit_tests import figure

    fn = getattr(figure, "alt_text", None) or getattr(figure, "every_image_has_alt", None)
    if fn is None:
        raise AssertionError(
            "the scorer has no guard that every drawn image carries alt text (figure.alt_text)"
        )
    return fn(None, views.html(html))[0] if fn.__code__.co_argcount == 2 else fn(views.html(html))[0]


def test_every_image_the_output_draws_carries_alt_text():
    """RED today: `min_alt_images` asks for at least n images with alt text, so one blank image among
    others passes."""
    law = Law(
        "A page passes when every image it draws has alt text that draws something, and a page with no image passes."
    )
    for name, page, expected in (
        ("no image", "<p>Plain text.</p>", True),
        ("one image with alt", '<img src="a.png" alt="a bar chart">', True),
        ("two images with alt", '<img src="a.png" alt="a chart"><img src="b.png" alt="a map">', True),
        ("image without alt", '<img src="a.png">', False),
        ("empty alt", '<img src="a.png" alt="">', False),
        ("white-space alt", '<img src="a.png" alt="   ">', False),
        ("zero-width alt", '<img src="a.png" alt="\u200b">', False),
        ("one blank among two", '<img src="a.png" alt="a chart"><img src="b.png" alt="">', False),
        ("markdown image with alt", markdown.to_html("![a chart](a.png)"), True),
        ("markdown image without alt", markdown.to_html("![](a.png)"), False),
        ("markdown image syntax in html text is text, not an image", "![](a.png)", True),
        ("a markdown image in code is no image", "<code>![](a.png)</code>", True),
    ):
        law.expect(name, page, expected, alt_guard(page), "every drawn image needs alt text")
    law.done()


def test_every_table_counts_however_it_is_written():
    """RED today: a Markdown pipe table is not a table to `max_tables` (the slot is read as HTML)."""
    law = Law(
        "max_tables counts every table outside figures, written as a table element or as a Markdown table, nested ones included."
    )
    # a Markdown output is converted once, by the adapter that stores it: the scorer reads its HTML
    pipe = markdown.to_html("| a | b |\n|---|---|\n| 1 | 2 |\n")
    two = table("<td>a</td>") + table("<td>b</td>")
    maxt = lambda n, h: ts.max_tables(ts.MaxTables(n), views.html(h))[0]
    for name, page, count in (
        ("one table", table("<td>a</td>"), 1),
        ("two tables", two, 2),
        ("nested", table("<td>" + table("<td>x</td>") + "</td>"), 2),
        ("a pipe table", pipe, 1),
        ("a pipe table and an html table", pipe + "\n" + table("<td>x</td>"), 2),
        ("a table in a figure", "<figure>" + table("<td>x</td>") + "</figure>", 0),
    ):
        law.expect(
            f"{name}: at most {count}", page, True, maxt(count, page), "the count is the number of tables"
        )
        if count:
            law.expect(
                f"{name}: at most {count - 1}", page, False, maxt(count - 1, page), "one more than allowed"
            )
    law.done()


def shape(html: str, anchors, cols, rows) -> bool:
    """The table shape guard: anchors, a column range and a row range (named `table_shape`)."""
    fn, cls = getattr(ts, "table_shape", None), getattr(ts, "TableShape", None)
    if fn is None or cls is None:
        raise AssertionError("the scorer has no table shape guard (table_shape.TableShape / table_shape)")
    return fn(cls(tuple(anchors), tuple(cols), tuple(rows)), views.html(html))[0]


def test_a_tables_shape_is_judged_on_the_table_that_holds_its_anchors():
    """RED today: there is no table shape guard."""
    law = Law(
        "A shape claim passes when every output table holding the most anchors has its column and row counts in the ranges, a span counting its slots."
    )
    grid = table("<td>a</td><td>b</td><td>c</td>", "<td>d</td><td>e</td><td>f</td>")
    anchors = ("a", "f")
    for name, page, cols, rows, expected in (
        ("inside both ranges", grid, (3, 3), (2, 2), True),
        ("too few columns allowed", grid, (1, 2), (2, 2), False),
        ("too many rows allowed", grid, (3, 3), (3, 4), False),
        ("a range, not an exact shape", grid, (2, 5), (1, 9), True),
    ):
        law.expect(
            name, page, expected, shape(page, anchors, cols, rows), "the holder's shape against the ranges"
        )
    spanned = table("<td colspan=2>a</td><td>c</td>", "<td>d</td><td>e</td><td>f</td>")
    repeated = table("<td>a</td><td>a</td><td>c</td>", "<td>d</td><td>e</td><td>f</td>")
    for name, page in (("spanned", spanned), ("repeated", repeated)):
        law.expect(
            f"a span counts its slots ({name})",
            page,
            True,
            shape(page, anchors, (3, 3), (2, 2)),
            "three columns either way",
        )
    other = table("<td>x</td>") + grid
    law.expect(
        "another table beside the holder",
        other,
        True,
        shape(other, anchors, (3, 3), (2, 2)),
        "only the holder is judged",
    )
    law.expect(
        "no table holds the anchors", grid, False, shape(grid, ("zzz", "yyy"), (1, 9), (1, 9)), "no holder"
    )
    tie = grid + grid
    law.expect(
        "two holders, both in range", tie, True, shape(tie, anchors, (3, 3), (2, 2)), "every holder in range"
    )
    law.expect(
        "two holders, one of them out of range",
        grid + table("<td>a</td><td>f</td>"),
        False,
        shape(grid + table("<td>a</td><td>f</td>"), anchors, (3, 3), (2, 2)),
        "every tied holder is judged",
    )
    law.done()


# ------------------------------------------------------------------------------------------------ format


def test_a_format_attribute_is_not_part_of_a_cells_identity():
    law = Law("Adding or removing bold, italic, underline or code leaves every present verdict unchanged.")
    for claim, text in (
        ("Total due", "Total due"),
        ("1,240 units", "1,240 units"),
        ("H2O is water", "H2O is water"),
    ):
        words = text.split()
        for name, wrap in (("bold", "b"), ("italic", "i"), ("underline", "u"), ("code", "code")):
            marked = "<p>" + " ".join(f"<{wrap}>{w}</{wrap}>" for w in words) + "</p>"
            law.expect(f"{claim!r} in {name}", marked, True, present(claim, marked), "a mark is not identity")
        law.expect(
            f"{claim!r} changed",
            f"<p><b>{text}x</b></p>",
            False,
            present(claim + "yy", f"<p><b>{text}</b></p>"),
            "a changed claim still fails",
        )
    law.done()


def test_one_attribute_has_one_form():
    law = Law(
        "A tag, a style, a styled letter and a LaTeX command that mean one attribute give a cell the same attribute."
    )
    bold = {
        "b": "the <b>total</b> due",
        "strong": "the <strong>total</strong> due",
        "style": 'the <span style="font-weight:bold">total</span> due',
        "styled letters": "the 𝐭𝐨𝐭𝐚𝐥 due",
        "latex": r"the $\mathbf{total}$ due",
        "markdown": markdown.to_html("the **total** due"),
    }
    for name, page in bold.items():
        law.expect(
            f"bold {name}", page, True, fmt(page, "total", ["bold"], before="the", after="due"), "one bold"
        )
    plain = "the total due"
    law.expect(
        "plain is not bold", plain, False, fmt(plain, "total", ["bold"], before="the", after="due"), "no mark"
    )
    for name, page in {"sup": "x<sup>2</sup>", "glyph": "x²", "math": "$x^{2}$"}.items():
        law.expect(f"raised {name}", page, True, fmt(page, "2", ["sup"], before="x"), "one raised form")
    law.done()


def test_a_format_claim_is_a_claim_on_an_attribute_of_located_cells():
    law = Law(
        "A format claim passes when its context is found, the span cells carry the marks, and the nearest cell on each side does not."
    )
    ctx = dict(before="the", after="due")
    for name, page, expected in (
        ("exact", "the <b>total</b> due", True),
        ("widened", "<b>the total</b> due", False),
        ("narrowed", "the <b>tot</b>al due", False),
        ("whole line", "<b>the total due</b>", False),
        ("other word", "the total <b>due</b>", False),
        ("context changed", "a <b>total</b> due", False),
    ):
        law.expect(name, page, expected, fmt(page, "total", ["bold"], **ctx), "bold on exactly the span")
    inner = "con<b>cat</b>enate"
    law.expect(
        "a span inside a word",
        inner,
        True,
        fmt(inner, "cat", ["bold"], before="con", after="enate"),
        "attributes are on cells",
    )
    law.done()


def test_a_negative_format_claim_is_not_a_positive_one():
    """RED today: a page with no marks at all fails every absent claim (an evidence clause)."""
    law = Law(
        "absent passes exactly when no content cell of the span carries a listed mark in any copy of the context, on every page."
    )
    ctx = dict(before="the", after="due")
    for name, page, expected in (
        ("no marks on the page", "<p>the total due</p>", True),
        ("a mark elsewhere", "<p>the total due <b>x</b></p>", True),
        ("the span is bold", "<p>the <b>total</b> due</p>", False),
        ("one copy bold", "<p>the total due</p><p>the <b>total</b> due</p>", False),
    ):
        law.expect(name, page, expected, fmt(page, "total", absent=["bold"], **ctx), "absent is not present")
        if expected is not None:
            law.expect(
                f"{name} (dual)",
                page,
                not expected,
                fmt(page, "total", ["bold"], **ctx) if expected else True,
                "positive is the negation",
            )
    law.done()


def test_splitting_a_bold_run_at_a_blank_keeps_a_format_verdict():
    law = Law(
        "A run of marked words across the cells of one row or across a blank has the verdict of the run in a paragraph."
    )
    pages = {
        "paragraph": "<p><b>Total</b> <b>due</b></p>",
        "row": table("<td><b>Total</b></td><td><b>due</b></td>"),
        "one cell": table("<td><b>Total due</b></td>"),
    }
    law.same(
        "bold 'Total due'",
        {n: fmt(p, "Total due", ["bold"]) for n, p in pages.items()},
        "the seam is a blank",
    )
    half = table("<td><b>Total</b></td><td>due</td>")
    law.expect("second cell plain", half, False, fmt(half, "Total due", ["bold"]), "one word is not bold")
    law.done()


# ------------------------------------------------------------------------------------------------ headings and lists


def levels(texts, depths, html) -> bool:
    return hd.heading_levels(hd.HeadingLevels(tuple(texts), tuple(depths)), views.html(html))[0]


def test_heading_levels_are_read_only_in_order():
    """RED today: 15 headings each written twice make 32,768 choices and only the first 20,000 are tried."""
    law = Law(
        "heading_levels passes when distinct headings begin with the gold texts and their levels compare as the gold depths, whatever the levels, the page order or the number of copies."
    )
    for name, page, expected in (
        ("h1 h2", "<h1>A</h1><h2>B</h2>", True),
        ("shifted h2 h3", "<h2>A</h2><h3>B</h3>", True),
        ("gap h1 h4", "<h1>A</h1><h4>B</h4>", True),
        ("other page order", "<h2>B</h2><h1>A</h1>", True),
        ("equal levels", "<h2>A</h2><h2>B</h2>", False),
        ("swapped", "<h2>A</h2><h1>B</h1>", False),
        ("bold paragraphs", "<p><b>A</b></p><p><b>B</b></p>", False),
        ("markdown", markdown.to_html("# A\n\n## B\n"), True),
    ):
        law.expect(name, page, expected, levels("AB", (0, 1), page), "only the order of levels is read")
    names = [f"Title{chr(97 + i)}" for i in range(15)]
    page = (
        f"<h4>{names[0]}</h4>"
        + "".join(f"<h2>{n}</h2>" for n in names[1:])
        + "".join(f"<h3>{n}</h3>" for n in names)
    )
    law.expect(
        "15 headings in two copies",
        page[:60] + "...",
        True,
        levels(names, (0,) * 15, page),
        "only the last of 2^15 choices fits",
    )
    law.done()


def test_a_list_bullet_is_one_bullet_cell_and_never_text():
    """RED today: a typed `-`, `*` or `1.` between two items stays text, so `alpha beta` is not found
    across them."""
    law = Law(
        "A list marker, however it is written (an HTML list, a Markdown -, * or 1.), is one marker cell and never text."
    )
    for name, page in (
        ("an unordered list", "<ul><li>alpha</li><li>beta</li></ul>"),
        ("an ordered list", "<ol><li>alpha</li><li>beta</li></ol>"),
        ("a typed dash", "<p>- alpha</p><p>- beta</p>"),
        ("a typed star", "<p>* alpha</p><p>* beta</p>"),
        ("a typed numeral", "<p>1. alpha</p><p>2. beta</p>"),
        ("a typed numeral and bracket", "<p>1) alpha</p><p>2) beta</p>"),
        ("a typed numeral in brackets", "<p>(1) alpha</p><p>(2) beta</p>"),
    ):
        law.expect(name, page, True, present("alpha beta", page), "the content is found behind any marker")
    # a number of a quantity or a word is no bullet: it stays text
    law.expect(
        "a decimal and a dotted word are text",
        "<p>2.5 alpha</p><p>1.x beta</p>",
        False,
        present("alpha beta", "<p>2.5 alpha</p><p>1.x beta</p>"),
        "2.5 and 1.x are content",
    )
    law.expect(
        "a decimal and a dotted word are found as written",
        "<p>2.5 alpha</p><p>1.x beta</p>",
        True,
        present("2.5 alpha 1.x beta", "<p>2.5 alpha</p><p>1.x beta</p>"),
        "2.5 and 1.x are content",
    )
    law.done()


_TYPED_BULLET_ROWS = [
    # a typed bullet at the start of a line, followed by a blank, is the same drawing as a list's bullet
    ("Introduction", "<p>1. Introduction</p>", 0, True),
    ("Introduction", "<ol><li>Introduction</li></ol>", 0, True),
    ("5 apples", "<p>2. 5 apples</p>", 0, True),
    ("5 apples", "<ol start=2><li>5 apples</li></ol>", 0, True),
    ("2. 5 apples", "<p>2. 5 apples</p>", 0, True),
    ("2. 5 apples", "<ol start=2><li>5 apples</li></ol>", 0, True),
    ("bb", "<p>- bb</p>", 0, True),
    ("bb", "<p>\u2022 bb</p>", 0, True),
    ("bb", "<p>* bb</p>", 0, True),
    ("bb", "<ul><li>bb</li></ul>", 0, True),
    ("Scope", "<p>(1) Scope</p>", 0, True),
    ("Scope", "<p>1) Scope</p>", 0, True),
    ("Scope", "<p>1. Scope</p>", 0, True),
    ("x", "<p>q<br>1. x</p>", 0, True),
    ("x", "<table><tr><td>1. x</td></tr></table>", 0, True),
    # a page's bullet is free; a claim's bullet costs when the page lacks it
    ("- bb", "<p>bb</p>", 0, False),
    ("- bb", "<p>bb</p>", 1, True),
    ("\u2022 bb", "<p>bb</p>", 0, False),  # RED today: a claim's glyph bullet is free
    ("\u2022 bb", "<p>bb</p>", 1, True),
    ("- bb", "<ul><li>bb</li></ul>", 0, True),  # RED today: a page's list bullet is free for a claim that writes one
    ("\u2022 bb", "<ul><li>bb</li></ul>", 0, True),
    # a numeral is never edited (A4); its closer costs one edit
    ("1) one", "<p>1. one</p>", 0, False),
    ("1) one", "<p>1. one</p>", 1, True),
    ("1. one", "<p>1) one</p>", 0, False),
    ("1. one", "<p>1) one</p>", 1, True),
    ("1. one", "<p>2. one</p>", 0, False),
    ("1. one", "<p>2. one</p>", 1, False),
    ("1. one", "<p>2. one</p>", 5, False),
    ("2025. x", "<p>2024. x</p>", 3, False),
    # any digit run is a numeral
    ("2024. x", "<p>2024. x</p>", 0, True),
    ("2024. x", "<ol start=2024><li>x</li></ol>", 0, True),
    # a number of a quantity is no bullet; a sign is no bullet
    ("2.5 kg", "<p>2.5 kg</p>", 0, True),
    ("2.5 kg", "<p>kg</p>", 0, False),
    ("5", "<p>-5</p>", 0, False),
    # a typed hyphen at the start of a line followed by a blank is a bullet, whatever follows: `- 7` is a
    # bullet and 7; a sign needs a left context (a value before it, or text before it on the line)
    ("7", "<p>- 7</p>", 0, True),
    ("- 7", "<p>- 7</p>", 0, True),
    ("-7", "<p>-7</p>", 0, True),
    ("-7", "<p>- 7</p>", 0, False),
    ("bb", "<p>- bb</p>", 0, True),
]


@pytest.mark.parametrize("claim,page,k,found", _TYPED_BULLET_ROWS)
def test_a_typed_bullet_followed_by_a_blank_is_a_list_bullet(claim, page, k, found):
    """Proposition: A list bullet is one bullet cell and never text (a typed bullet at the start of a line,
    followed by a blank, is a list bullet: free on the page, costly in a claim)."""
    with witness_check(locals()):
        assert present(claim, page, k) is found, (claim, page, k, found)


def test_a_heading_or_an_item_begins_after_its_marker():
    """RED today: a marker may be at most 12 characters before the claim."""
    law = Law(
        "A claim begins a heading or an item when no content cell comes before it but a leading marker of the closed list, of any length."
    )
    for name, page, expected in (
        ("short section number", "<h2>1.1.1 Methods</h2><h3>Sub</h3>", True),
        ("long section number", "<h2>1.1.1.1.1.1.1.1 Methods</h2><h3>Sub</h3>", True),
        ("a word before", "<h2>Chapter 3 Methods</h2><h3>Sub</h3>", False),
        ("text before the number", "<h2>Intro 3.2 Methods</h2><h3>Sub</h3>", False),
    ):
        law.expect(
            name, page, expected, levels(("Methods", "Sub"), (0, 1), page), "the closed marker grammar"
        )
    items = ("a b", "c d")
    lm = lambda html: fs.list_markers(fs.ListMarkers(items), views.html(html))[0]
    long_marker = "<p>(iii) (a) (1) a b</p><p>(iv) c d</p>"
    law.expect(
        "stacked markers before an item",
        long_marker,
        True,
        lm(long_marker),
        "markers are not counted in characters",
    )
    law.expect(
        "a word before the item",
        "<p>Note a b</p><p>c d</p>",
        False,
        lm("<p>Note a b</p><p>c d</p>"),
        "a word is content",
    )
    law.done()


def test_a_heading_is_its_first_line():
    """RED today: a heading is its whole text up to a cap, so `Intro Body` is found as the heading."""
    law = Law(
        "The text of a heading is the run before its first nested block; what follows is another block."
    )
    page = "<h2>Intro<p>Body</p></h2><h3>Sub</h3>"
    law.expect("Intro", page, True, levels(("Intro", "Sub"), (0, 1), page), "the first line")
    law.expect(
        "Intro Body", page, False, levels(("Intro Body", "Sub"), (0, 1), page), "Body is another block"
    )
    huge = "<h2>Intro<p>" + "word " * 700 + "</p></h2><h3>Sub</h3>"
    law.expect(
        "Intro in a swallowing heading",
        huge[:60],
        True,
        levels(("Intro", "Sub"), (0, 1), huge),
        "length does not matter",
    )
    law.done()


def test_a_numbered_item_has_a_numeral_bullet():
    law = Law(
        "An item is numbered when its marker is an ol counter or a written numeral marker of the closed list, and not for a bullet or none."
    )
    items = ("a b", "c d")
    lm = lambda html: fs.list_markers(fs.ListMarkers(items), views.html(html))[0]
    for name, page, expected in (
        ("ol", "<ol><li>a b</li><li>c d</li></ol>", True),
        ("written dot", "<p>1. a b</p><p>2. c d</p>", True),
        ("written in a ul", "<ul><li>1) a b</li><li>2) c d</li></ul>", True),
        ("letters", "<p>(a) a b</p><p>(b) c d</p>", True),
        ("roman", "<p>iv. a b</p><p>v. c d</p>", True),
        ("renumbered", "<p>7. a b</p><p>3. c d</p>", True),
        ("bullets", "<ul><li>a b</li><li>c d</li></ul>", False),
        ("dashes", "<p>- a b</p><p>- c d</p>", False),
        ("no marker", "<p>a b</p><p>c d</p>", False),
    ):
        law.expect(name, page, expected, lm(page), "a numeral marker, not its value")
    law.done()


# ------------------------------------------------------------------------------------------------ layout

PLACE = ((0.1, 0.1, 0.5, 0.2),)


def block(label, box=(0.0, 0.0, 1.0, 1.0), text="x"):
    return views.Block(label, box, text)


def kind(label, blocks) -> bool:
    return layout.layout_kind(layout.LayoutKind(schema.Text("x", 0, PLACE), label), blocks)[0]


def test_the_holder_of_a_place_does_not_depend_on_block_order():
    """RED today: of two equal blocks the first listed is the holder."""
    law = Law(
        "layout_kind passes exactly when every smallest block covering the place has the label, in every order of the blocks."
    )
    tie = [block("table"), block("text")]
    for label in ("table", "text"):
        for name, blocks in (("as listed", tie), ("reversed", tie[::-1])):
            law.expect(
                f"{label} over a tie ({name})",
                str(blocks),
                False,
                kind(label, blocks),
                "a tie of two labels is not decided",
            )
    agree = [block("table"), block("table")]
    law.expect("two equal table blocks", str(agree), True, kind("table", agree), "every holder has the label")
    small = [block("text"), block("table", (0.0, 0.05, 0.6, 0.3))]
    for name, blocks in (("as listed", small), ("reversed", small[::-1])):
        law.expect(
            f"the smaller block holds ({name})",
            str(blocks),
            True,
            kind("table", blocks),
            "the smallest covering block",
        )
    law.done()


def test_a_looser_kind_never_loses_a_layout_pass_and_blocks_elsewhere_never_move_the_holder():
    law = Law(
        "layout_kind that passes for a kind passes for every kind above it, and a block that covers less of the place moves no holder."
    )
    for label, kinds_pass in (
        ("list", ("list", "text")),
        ("form", ("form", "text")),
        ("table", ("table",)),
        ("heading", ("heading",)),
    ):
        for k in ("text", "list", "form", "table", "heading"):
            law.expect(
                f"a {label} block read as {k}",
                label,
                k in kinds_pass,
                kind(k, [block(label)]),
                "the label order",
            )
    far = block("figure", (0.8, 0.8, 0.9, 0.9))
    law.expect(
        "a far block",
        "figure far away",
        True,
        kind("table", [block("table"), far]),
        "it covers none of the place",
    )
    law.done()


def test_layout_absence_is_the_dual_of_presence_and_reads_no_text():
    law = Law(
        "layout_absent passes exactly when no block has a listed label, an empty list passes, and no block text is read."
    )
    la = lambda kinds, blocks: layout.layout_absent(layout.LayoutAbsent(tuple(kinds)), blocks)[0]
    law.expect("empty list", "[]", True, la(["table"], []), "nothing written is nothing wrong written")
    law.expect("a table block", "table", False, la(["table"], [block("table")]), "a listed label")
    law.expect("a text block", "text", True, la(["table"], [block("text")]), "an unlisted label")
    law.expect("a list block is a list", "list", False, la(["list"], [block("list")]), "labels as written")
    for texts in ("", "a table of numbers", "x" * 500):
        blocks = [block("table", text=texts), block("text", (0, 0, 0.2, 0.2), texts)]
        law.expect("text replaced", texts[:20], False, la(["table"], blocks), "the text is never read")
        law.expect(
            "text replaced (kind)",
            texts[:20],
            True,
            kind("table", [block("table", text=texts)]),
            "the text is never read",
        )
    law.done()


def test_a_blank_heading_cell_is_not_a_head():
    """A head is a non-blank entry written as a heading: a blank `th` does not stand between a cell and the
    heading above it (laws.md, Containers definitions)."""
    page = table("<th>A</th><th>B</th>", "<th></th><td>Y</td>", "<td>V</td><td>W</td>")
    law = Law("A blank th is not a head, so the heading up from V is A.")
    law.expect("top_heading 'A' of V", page, True, cell("V", page, top_heading="A"), "a blank th is no head")
    law.expect("top_heading 'B' of W", page, True, cell("W", page, top_heading="B"), "a blank th is no head")
    law.done()


_CONTAINERS = {
    "p": "<p>{x}</p>",
    "br": "<p>first<br>{x}</p>",
    "li": "<ul><li>{x}</li></ul>",
    "cell": "<table><tr><td>{x}</td></tr></table>",
    "heading": "<h2>{x}</h2>",
}
_MARKERS = ["-", "*", "\u2022", "1.", "1)", "2024."]


def _marker_found(claim, html, k=0):
    arg = schema.Present(schema.Text(claim, k, exact_case=True))
    return text_claims.present(arg, views.html(html))[0]




@pytest.mark.parametrize("marker", _MARKERS)
@pytest.mark.parametrize("container", list(_CONTAINERS))
def test_a_marker_with_no_content_after_it_is_text(container, marker):
    """Definition: Typed marker at the start of a content line (D12): a marker with no content after it on
    its line is text (in a table a lone dash is a value)."""
    page = _CONTAINERS[container].format(x=marker)
    with witness_check(locals()):
        assert _marker_found(marker, page), page


@pytest.mark.parametrize("marker", ["-", "*", "\u2022"])
@pytest.mark.parametrize("container", list(_CONTAINERS))
def test_a_marker_glued_to_its_content_is_a_sign_only_before_a_digit_as_arithmetic(container, marker):
    """Definition: Typed marker at the start of a content line (D12): a marker glued to its content is a sign
    or text: a hyphen before a digit is the number's sign (the number alone is not found), any other glued
    character is its own symbol cell and the number or word next to it is found."""
    page = _CONTAINERS[container].format(x=f"{marker}7")
    word = _CONTAINERS[container].format(x=f"{marker}one")
    with witness_check(locals()):
        assert _marker_found(f"{marker}7", page), page
        assert _marker_found("7", page) == (marker != "-"), page
        assert _marker_found("one", word), word


@pytest.mark.parametrize("container", list(_CONTAINERS))
def test_a_superscript_symbol_at_the_line_start_is_never_a_bullet(container):
    """Definition: Typed marker at the start of a content line (D12): a superscript symbol is never a bullet
    (D11 reads it as a cell before the content): the page holds no symbol bullet."""
    page = _CONTAINERS[container].format(x="<sup>*</sup> one")
    with witness_check(locals()):
        assert _marker_found("one", page), page
        assert not _marker_found("- one", page), page


@pytest.mark.parametrize("container", list(_CONTAINERS))
def test_a_changed_numeral_closer_costs_one_edit_and_a_changed_numeral_never_matches(container):
    """Definition: Typed marker at the start of a content line (D12): a changed closer costs one edit, a
    numeral is never edited, and a numeral bullet the page lacks costs one edit like a symbol bullet."""
    page = _CONTAINERS[container].format(x="1. one")
    with witness_check(locals()):
        assert not _marker_found("1) one", page, 0) and _marker_found("1) one", page, 1), page
        assert not _marker_found("2. one", page, 0) and not _marker_found("2. one", page, 3), page
