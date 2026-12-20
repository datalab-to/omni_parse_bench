"""Table-cell laws (`table_cell.md`): grid row/column/mirror symmetries, cell match budget without
ratio floor, neighbors, headings, sections, row groups (spanning and row-of-its-own), `empty`/`end`,
multiline cells, nested tables, locator blanks/leaders/unit-case, and cell reader parity."""

import re
import string

from hypothesis import HealthCheck, find, given, settings
from hypothesis import strategies as st
from support.witness import witness_check

from metamorphic.common import CELL, escaped, passes
from metamorphic.test_layout import INEXACT, kept_for_inexact_scale, layout_passes
from omni_parse_bench import chain, tables
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners, schema, table_cells
from omni_parse_bench.scorers.unit_tests import tests as _tests

CELLS = st.lists(
    st.text(string.ascii_uppercase, min_size=3, max_size=4), min_size=12, max_size=12, unique=True
)


def table_html(rows) -> str:
    """A table whose first row is headings (<th>) and the rest cells (<td>)."""
    tag = lambda i: "th" if i == 0 else "td"
    return (
        "<table>"
        + "".join(
            "<tr>" + "".join(f"<{tag(i)}>{x}</{tag(i)}>" for x in r) + "</tr>" for i, r in enumerate(rows)
        )
        + "</table>"
    )


@given(CELLS, st.permutations(range(3)))
def test_shuffling_body_rows_keeps_row_relations_and_changes_up(cells, order):
    """Shuffling a table's body rows keeps each cell's left, right and top_heading test passing, and its `up`
    test fails exactly where the cell above it changed.
    Why it matters for a score: table_cell grades the relations a reordering broke, and only those."""
    # Given a 4 x 3 table of distinct cells under a heading row; When its body rows are permuted
    rows = [cells[i : i + 3] for i in range(0, 12, 3)]
    new = [rows[0], *(rows[1 + k] for k in order)]
    for i, row in enumerate(rows[1:], 1):
        for j, x in enumerate(row):
            # Then row relations pass, and `up` passes exactly when the cell above is still the old one
            near = {
                "top_heading": rows[0][j],
                **({"left": row[j - 1]} if j else {}),
                **({"right": row[j + 1]} if j < 2 else {}),
            }
            with witness_check(locals()):
                assert passes(table_cells.TableCell(x, near, 0), table_html(new)), (i, j)
            above_now = next(new[a - 1][j] for a, r in enumerate(new) if r[j] == x)
            up_passes = passes(table_cells.TableCell(x, {"up": rows[i - 1][j]}, 0), table_html(new))
            with witness_check(locals()):
                assert up_passes == (above_now == rows[i - 1][j])


@given(CELLS, st.sampled_from([(0, 1), (0, 2), (1, 2)]))
def test_swapping_two_columns_fails_their_headings_unless_the_headings_move_too(cells, cols):
    """Swapping two body columns under fixed headings fails their cells' `headings` tests, unless the headings
    swap too (for `top_heading`).
    Why it matters for a score: a cell's heading test follows the column the cell is in."""
    # Given a 4 x 3 table of distinct cells under a heading row, and each body cell's heading test
    rows = [cells[i : i + 3] for i in range(0, 12, 3)]
    a, b = cols

    def swap(r):
        r = list(r)
        r[a], r[b] = r[b], r[a]
        return r

    # When two body columns swap under fixed headings, or swap with their headings
    # Then the test passes before, fails after the first swap, and passes after the second
    for row in rows[1:]:
        for j in (a, b):
            p = table_cells.TableCell(row[j], {}, 0, headings=(rows[0][j],))
            with witness_check(locals()):
                assert passes(p, table_html(rows))
            with witness_check(locals()):
                assert not passes(p, table_html([rows[0], *map(swap, rows[1:])]))
            with witness_check(locals()):
                assert passes(p, table_html([swap(r) for r in rows]))




# ------------------------------------------------------------------------- empty cells and table ends

EMPTY, END = {"empty": True}, {"edge": True}
BLANKS = [
    "<td></td>",
    "<td> </td>",
    "<td>&nbsp;</td>",
    "<td><br></td>",
    "<td>​</td>",
    "<td><p></p></td>",
    "<td>....</td>",
    "<th></th>",
]
# a lone dash or leader is blank
TOKENS = st.sampled_from(["x", "0", "N/A", "100", "a b", "<img alt='icon'>"])
HOLE = st.tuples(st.integers(1, 3), st.integers(0, 2))  # a body cell of a 4 x 3 table, to blank


def shaped(cell: str, **sides) -> table_cells.TableCell:
    """A table_cell test of `cell` whose sides are text, or {"empty": true} / {"end": true}."""
    return table_cells.TableCell(
        cell,
        {k: v for k, v in sides.items() if isinstance(v, str)},
        0,
        shapes={k: next(iter(v)) for k, v in sides.items() if isinstance(v, dict)},
    )


def grid_html(rows, hole=None, blank="<td></td>", swallow=False, drop=False, tail=()) -> str:
    """The table of `rows` (first row <th>), with its `hole` cell written as `blank`: or left
    out (`drop`), or, with `swallow`, left out and the cell before it spanning two columns. `tail` are
    cells appended to the last row."""
    out = []
    for i, row in enumerate(rows):
        cells = []
        for j, x in enumerate(row):
            tag = "th" if i == 0 else "td"
            if (i, j) == hole:
                cells += [] if swallow or drop else [blank]
            else:
                span = " colspan=2" if swallow and hole == (i, j + 1) else ""
                cells.append(f"<{tag}{span}>{x}</{tag}>")
        out.append("<tr>" + "".join(cells) + "".join(tail if i == len(rows) - 1 else ()) + "</tr>")
    return "<table>" + "".join(out) + "</table>"


def beside(rows, i, j):
    """Each side of the hole at (i, j) that has a cell, with the cell that anchors it: (side, anchor, what the
    anchor's own test names as its column heading)."""
    found = [
        ("right", rows[i][j - 1]) if j else None,
        ("left", rows[i][j + 1]) if j < 2 else None,
        ("down", rows[i - 1][j]) if i > 1 else None,
        ("up", rows[i + 1][j]) if i < 3 else None,
    ]
    return [x for x in found if x]


def side_test(rows, i, j, side, anchor):
    return shaped(anchor, **{side: EMPTY})


@given(CELLS, HOLE, st.sampled_from(BLANKS))
def test_every_spelling_of_a_blank_cell_is_empty(cells, hole, blank):
    """A body cell written as nothing, white space, `&nbsp;`, `<br>`, an invisible character, an empty
    element, a leader (`....`), a blank `<th>`, a trailing cell left out, or an empty markdown cell is
    `empty` for the cell beside it, on each side.
    Why it matters for a score: a system that draws an empty cell in any of these ways is graded as one that
    leaves it empty."""
    # Given a 4 x 3 table with one body cell blank, and each neighbor's `empty` test on that side
    rows = [cells[i : i + 3] for i in range(0, 12, 3)]
    i, j = hole
    # When the blank is written in any spelling (or left out at the end of a row, or in markdown)
    pages = [grid_html(rows, hole, blank)]
    if j == 2:
        pages.append(grid_html(rows, hole, drop=True))
    line = lambda r: "| " + " | ".join(r) + " |"

    def pipe(fill: str) -> str:
        md = [
            line(rows[0]),
            "|---|---|---|",
            *(
                line([fill if (a, b) == hole else x for b, x in enumerate(r)])
                for a, r in enumerate(rows)
                if a
            ),
        ]
        return views.html(markdown_html("\n".join(md))).html

    pages.append(pipe(""))
    # And the same cell holding a token, in a td, a th or a markdown cell
    filled = [grid_html(rows, hole, "<td>x</td>"), grid_html(rows, hole, "<th>x</th>"), pipe("x")]
    # Then every blank one passes, and every filled one fails
    for side, anchor in beside(rows, i, j):
        for page in pages:
            with witness_check(locals()):
                assert passes(side_test(rows, i, j, side, anchor), page), (side, anchor, page)
        for page in filled:
            with witness_check(locals()):
                assert not passes(side_test(rows, i, j, side, anchor), page), (side, anchor, page)


def markdown_html(md: str) -> str:
    from omni_parse_bench.harness import markdown

    return markdown.to_html(md)


@given(CELLS, HOLE, TOKENS)
def test_any_content_in_a_blank_cell_or_a_shift_or_a_merge_fails_empty(cells, hole, token):
    """A token written in a blank cell (a copy of its neighbor, an invented value, an image), the values
    shifted one cell into it, or the cell beside it merged over it fails that neighbor's `empty` test, while
    the blank table passes.
    Why it matters for a score: an output that fills, shifts or merges an empty cell does not pass for
    leaving it empty."""
    rows = [cells[i : i + 3] for i in range(0, 12, 3)]
    i, j = hole
    # Given the blank table passes each neighbor's `empty` test
    for side, anchor in beside(rows, i, j):
        test = side_test(rows, i, j, side, anchor)
        with witness_check(locals()):
            assert passes(test, grid_html(rows, hole))
        # When a token fills the cell, or the anchor's own value is copied into it, Then the test fails
        with witness_check(locals()):
            assert not passes(test, grid_html(rows, hole, f"<td>{token}</td>"))
        with witness_check(locals()):
            assert not passes(test, grid_html(rows, hole, f"<td>{anchor}</td>"))
    # When the values on one side shift a cell into the hole (either way, along the row or down the column),
    # the blank moves to the end it left: Then every anchor's test that passed now fails (a shift that moves
    # nothing is skipped)
    held = [["" if (a, b) == hole else x for b, x in enumerate(r)] for a, r in enumerate(rows)]
    row, col = held[i], [r[j] for r in held]
    shifts = [
        (row[:j] + row[j + 1 :] + [""], (i, 2), "row"),
        ([""] + row[:j] + row[j + 1 :], (i, 0), "row"),
        (col[:i] + col[i + 1 :] + [""], (3, j), "col"),
        ([col[0], ""] + col[1:i] + col[i + 1 :], (1, j), "col"),
    ]
    for new, at, along in shifts:
        if new == (row if along == "row" else col):
            continue
        shifted = [list(r) for r in rows]
        for k, x in enumerate(new):
            shifted[i if along == "row" else k][k if along == "row" else j] = x
        for side, anchor in beside(rows, i, j):
            test = side_test(rows, i, j, side, anchor)
            with witness_check(locals()):
                assert passes(test, grid_html(rows, hole))
            with witness_check(locals()):
                assert not passes(test, grid_html(shifted, at)), (side, anchor, along, at)
    # When a cell is merged over the blank (colspan), Then `right: empty` fails on the merged cell
    if j:
        assert passes(shaped(rows[i][j - 1], right=EMPTY), grid_html(rows, hole))
        assert not passes(shaped(rows[i][j - 1], right=EMPTY), grid_html(rows, hole, swallow=True))


@given(CELLS, st.lists(st.tuples(st.integers(1, 3), st.integers(0, 2)), min_size=1, max_size=2, unique=True))
def test_reversing_every_row_swaps_left_and_right_for_empty_and_end(cells, holes):
    """Writing every row of a table in the reverse order of its cells gives each cell the same `right`
    verdict for `empty` and for `end` as its `left` verdict had, and the reverse.
    Why it matters for a score: a right-to-left table written in reading order and its left-to-right mirror
    are graded alike."""
    # Given a table with blank cells and the table with each row reversed
    rows = [list(cells[i : i + 3]) for i in range(0, 12, 3)]
    shown = [["" if (a, b) in holes else x for b, x in enumerate(r)] for a, r in enumerate(rows)]
    page = lambda g: (
        "<table>"
        + "".join(
            "<tr>"
            + "".join(f"<{'th' if a == 0 else 'td'}>{x}</{'th' if a == 0 else 'td'}>" for x in r)
            + "</tr>"
            for a, r in enumerate(g)
        )
        + "</table>"
    )
    # When each cell is tested for each flag on each side; Then the verdicts swap with the mirror
    for a, r in enumerate(rows):
        for b, x in enumerate(r):
            if (a, b) in holes:
                continue
            for flag in (EMPTY, END):
                for here, there in (("left", "right"), ("right", "left")):
                    one = passes(shaped(x, **{here: flag}), page(shown))
                    other = passes(shaped(x, **{there: flag}), page([r[::-1] for r in shown]))
                    with witness_check(locals()):
                        assert one == other, (x, here, flag)


@given(CELLS, TOKENS, st.integers(0, 2))
def test_end_ignores_blank_rows_and_columns_and_fails_on_any_text(cells, token, extra):
    """The last body cell of a table passes `down: end` and `right: end` however many empty rows or columns
    follow it, with a `<thead>` and `<tbody>`, with another table after it, and as a markdown table; it fails
    with any token in a row below or a column beside it, in any cell of it; the first cell fails `up: end`
    under a row of text.
    Why it matters for a score: an invented row or column fails, and an empty one invents nothing."""
    rows = [cells[i : i + 3] for i in range(0, 12, 3)]
    last = rows[3][2]
    both = shaped(last, down=END, right=END)
    plain = grid_html(rows)
    # Given the last cell passes on the plain table
    assert passes(both, plain)
    # When blank rows or columns follow, or the table is wrapped, or another table follows, or it's markdown
    blank_row = "<tr>" + "<td></td>" * 3 + "</tr>"
    for page in (
        plain.replace("</table>", blank_row * (extra + 1) + "</table>"),
        grid_html(rows, tail=["<td>&nbsp;</td>"] * (extra + 1)),
        plain.replace("<tr>", "<thead><tr>", 1)
        .replace("</tr>", "</tr></thead><tbody>", 1)
        .replace("</table>", "</tbody></table>"),
        plain + "<table><tr><td>zz</td></tr></table>",
        views.html(
            markdown_html(
                "\n".join(
                    [
                        "| " + " | ".join(rows[0]) + " |",
                        "|---|---|---|",
                        *("| " + " | ".join(r) + " |" for r in rows[1:]),
                    ]
                )
            )
        ).html,
    ):
        with witness_check(locals()):
            assert passes(both, page), page
    # When any cell of a new row or column holds text; Then `end` fails on that side only
    for k in range(3):
        row = "<tr>" + "".join(f"<td>{token}</td>" if c == k else "<td></td>" for c in range(3)) + "</tr>"
        page = plain.replace("</table>", blank_row + row + "</table>")
        with witness_check(locals()):
            assert not passes(shaped(last, down=END), page) and passes(shaped(last, right=END), page)
    for k in range(1, 4):
        wide = [row + [token if n == k else ""] for n, row in enumerate(rows)]
        html = grid_html(wide)
        with witness_check(locals()):
            assert not passes(shaped(last, right=END), html) and passes(shaped(last, down=END), html)
    # When a row of text is put above; Then `up: end` fails for the heading cell
    assert passes(shaped(rows[0][0], up=END), plain)
    above = plain.replace("<table>", f"<table><tr><td>{token}</td></tr>")
    assert not passes(shaped(rows[0][0], up=END), above)


SIDES = ("up", "down", "left", "right")


def sided(t) -> list[str]:
    """The sides of a real table_cell test that name a neighbor's text."""
    return [k for k in SIDES if k in t.params.relations]


def distinct(t) -> bool:
    """Whether no neighbor's text reads like the cell (else the neighbor is a second place the cell matches,
    and the test may pass there)."""
    cell = chain.fold_text(t.params.cell)
    return all(
        similarity(cell, chain.fold_text(x)) < 0.5 for k, x in t.params.relations.items() if k in SIDES
    )


def similarity(a: str, b: str) -> float:
    """Shared letters of `a` and `b` as a share of both: 2 * LCS / (len a + len b), 1.0 for two empty strings.
    The test's own pick of data (no neighbor within half of the cell's letters), not a scorer rule."""
    if not a and not b:
        return 1.0
    row = [0] * (len(b) + 1)
    for ca in a:
        prev = 0
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], prev + 1 if ca == cb else max(row[j], row[j - 1])
    return 2 * row[-1] / (len(a) + len(b))


SIDED = [t for t in CELL if sided(t) and distinct(t)]


def render(grid) -> str:
    return (
        "<table>"
        + "".join("<tr>" + "".join(f"<td>{escaped(x)}</td>" for x in r) + "</tr>" for r in grid)
        + "</table>"
    )


LINE = "987654"  # a line no test's strings hold: a number


def stack(text: str, first: bool, sep: str = "<br>") -> str:
    """`text` written with another line beside it, before it (`first`) or after, as html."""
    return f"{LINE}{sep}{escaped(text)}" if first else f"{escaped(text)}{sep}{LINE}"


CELLS_OF = {"up": (0, 1), "down": (2, 1), "left": (1, 0), "right": (1, 2)}


def around(cell: str, sides: dict[str, str]) -> str:
    """The 3 x 3 table holding `cell` (html) in the middle and each side's html beside it."""
    grid = [["", "", ""], ["", cell, ""], ["", "", ""]]
    for k, x in sides.items():
        grid[CELLS_OF[k][0]][CELLS_OF[k][1]] = x
    rows = ("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>" for r in grid)
    return "<table>" + "".join(rows) + "</table>"


@given(
    st.sampled_from(["up", "down", "left", "right"]),
    st.text(string.ascii_uppercase + string.digits, min_size=1, max_size=5),
    st.lists(st.integers(10_000, 99_999).map(str), min_size=1, max_size=3),
    st.integers(0, 3),
)
def test_a_neighbour_stacked_with_other_lines_passes_but_not_joined_by_a_space(side, value, others, at):
    """A table_cell test that names a neighbor's text (`up`, `down`, `left`, `right`) passes when that
    neighbor cell is written as several lines (`<br>`) and one of them is the text, beside any other lines:
    at any place for `left` and `right`, as the first line for `down` and the last for `up` (the line that
    touches the cell), and `up` or `down` fails at any other place; it fails when the lines are joined by a
    space (the break lost, with a number beside the text); and it still passes on the text alone.
    Why it matters for a score: a system that writes two rows' values as one stacked cell (`5<br>50`) says
    what a system that splits the rows says; one that loses the break reads as one string and is graded as
    it is."""
    # Given a 3 x 3 table with the cell `X` in the middle, and the test's side naming `value`
    at = min(at, len(others))
    lines = [*others[:at], value, *others[at:]]

    def page(text: str) -> str:
        return around("XX", {side: text})

    test = table_cells.TableCell("XX", {side: value}, 0)
    # When the side is the text alone, the lines (`<br>`), or the lines joined by a space; Then it passes,
    # passes where the text touches the cell (anywhere beside it), and fails
    assert passes(test, page(escaped(value)))
    touches = {"up": at == len(others), "down": at == 0}.get(side, True)
    assert passes(test, page("<br>".join(lines))) == touches
    assert not passes(test, page(" ".join(lines)))


@given(
    st.lists(st.text(string.ascii_uppercase, min_size=4, max_size=5), min_size=2, max_size=4, unique=True),
    st.lists(st.integers(10_000, 99_999).map(str), min_size=5, max_size=5, unique=True),
    st.data(),
)
def test_a_multi_line_cell_reads_the_line_of_its_neighbour_beside_it(words, numbers, data):
    """A table_cell test whose cell matches line i of a cell of several lines (`<br>`) and names the `right`
    neighbor's text passes when that neighbor has as many lines and its line i is the text; it fails when
    the text is another line of the neighbor, when the neighbor has more lines and i is not the first, and
    when its lines are joined by a space.
    Why it matters for a score: `A<br>B` beside `5<br>50` says A is beside 5 and B beside 50; a system that
    merges two rows' cells keeps each name with its value, and one that sets a name beside another row's
    value is not credited."""
    # Given a cell of n lines and a neighbor of n lines, written side by side
    n = len(words)
    nums = numbers[:n]
    i = data.draw(st.integers(0, n - 1))
    j = data.draw(st.integers(0, n - 1).filter(lambda x: x != i))

    def page(cell_lines, neighbor: str) -> str:
        return f"<table><tr><td>{'<br>'.join(cell_lines)}</td><td>{neighbor}</td></tr></table>"

    ok = page(words, "<br>".join(nums))
    # When the neighbor's line i is named; Then the test passes
    assert passes(table_cells.TableCell(words[i], {"right": nums[i]}, 0), ok)
    # When another line is named, the neighbor has an extra line, or the lines are joined; Then it fails
    assert not passes(table_cells.TableCell(words[i], {"right": nums[j]}, 0), ok)
    if i > 0:
        assert not passes(
            table_cells.TableCell(words[i], {"right": nums[i]}, 0),
            page(words, "<br>".join([*nums, numbers[n]])),
        )
    assert not passes(table_cells.TableCell(words[i], {"right": nums[i]}, 0), page(words, " ".join(nums)))


@given(
    st.lists(st.text(string.ascii_uppercase, min_size=4, max_size=5), min_size=1, max_size=4, unique=True),
    st.lists(st.integers(10_000, 99_999).map(str), min_size=2, max_size=4, unique=True),
    st.sampled_from(["up", "down"]),
)
def test_up_and_down_read_the_lines_that_touch_the_cell(words, numbers, side):
    """A table_cell test whose cell matches a line of a cell of several lines (`<br>`) and names the `down`
    neighbor's text passes when that is the neighbor's first line and the cell's line is its last; for `up`,
    the neighbor's last line and the cell's first. It fails when the text is another line of the neighbor or
    the cell's line is not the one that touches. A one-line cell reads only the neighbor's touching line.
    Why it matters for a score: in `A<br>B` over `5<br>50`, B is the line right above 5, and A is two lines
    away: a system is credited for what sits next to a value, not for what sits two lines from it."""
    # Given the cell's lines above (`down`) or below (`up`) the neighbor's lines, in two rows
    rows = ["<br>".join(words), "<br>".join(numbers)]
    rows = rows if side == "down" else rows[::-1]
    page = "<table>" + "".join(f"<tr><td>{r}</td></tr>" for r in rows) + "</table>"
    own = len(words) - 1 if side == "down" else 0
    other = 0 if side == "down" else len(numbers) - 1

    def test(i, j):
        return table_cells.TableCell(words[i], {side: numbers[j]}, 0)

    # When the touching lines are named; Then the test passes
    assert passes(test(own, other), page)
    # When another line of the neighbor is named, or another line of the cell; Then it fails
    assert not any(passes(test(own, j), page) for j in range(len(numbers)) if j != other)
    assert not any(passes(test(i, other), page) for i in range(len(words)) if i != own)


def page_for(p: table_cells.TableCell) -> str:
    """A table meant to satisfy the test: row groups, left heading and left, then the cell, right and right
    heading across; the headings, top heading, section label, `up`, the cell's row and `down` down."""
    rel = p.relations
    cols = [
        *p.row_groups,
        *([rel["left_heading"]] if "left_heading" in rel else []),
        *([rel["left"]] if "left" in rel else []),
        p.cell,
        *([rel["right"]] if "right" in rel else []),
        *([rel["right_heading"]] if "right_heading" in rel else []),
    ]
    k = len(p.row_groups) + ("left_heading" in rel) + ("left" in rel)
    if p.section and len(cols) == 1:
        cols.append("")  # a section row needs a second cell to be a label row
    heads = {
        *([len(p.row_groups)] if "left_heading" in rel else []),
        *([len(cols) - 1] if "right_heading" in rel else []),
    }

    def row(vals: dict[int, str], th=()) -> str:
        return (
            "<tr>"
            + "".join(
                f"<{'th' if i in th else 'td'}>{escaped(vals.get(i, ''))}</{'th' if i in th else 'td'}>"
                for i in range(len(cols))
            )
            + "</tr>"
        )

    rows = [row({k: h}, {k}) for h in p.headings]
    rows += [row({k: rel["top_heading"]}, {k})] if "top_heading" in rel else []
    label = f"<tr><td>{escaped(p.section)}</td>{'<td></td>' * (len(cols) - 1)}</tr>" if p.section else ""
    rows += [label] if label else []
    rows += [row({k: rel["up"]})] if "up" in rel else []
    rows += [row(dict(enumerate(cols)), heads)]
    rows += [row({k: rel["down"]})] if "down" in rel else []
    return "<table>" + "".join(rows) + "</table>"


def pages_around(p: table_cells.TableCell) -> list[str]:
    """`page_for(p)` and altered pages: a row and a column appended, each cell blanked in turn, the cell's
    text changed."""
    base = page_for(p)
    soup = [m for m in re.finditer(r"<td>([^<]*)</td>", base)]
    blanked = [base[: m.start()] + "<td></td>" + base[m.end() :] for m in soup[:12]]
    changed = [base[: m.start()] + f"<td>{m[1]}x</td>" + base[m.end() :] for m in soup[:12]]
    return [
        base,
        base.replace("</table>", "<tr><td>zz</td></tr></table>"),
        base.replace("</tr>", "<td>zz</td></tr>"),
        *blanked,
        *changed,
    ]


# a letter appended to a cell whose last word holds a digit (`20.0x`, `370Ax`, `0.06mmx`): a letter
# glued to a number is never an ordinary edit (units exact): its verdict may change
_GLUED_TO_A_NUMBER = re.compile(r"<td>(?:[^<]*\s)?[^<\s]*\d[^<\s]*x</td>")


def _spaced_alike(v: tuple) -> tuple:
    """The verdict alone: the why names the nearest cell by the chain's own edit count since 1.11.3 (not a
    similarity ratio), so its wording is not compared; the verdict is the same."""
    return (v[0],)


def test_kept_inexact_draws_give_both_verdicts():
    """Among the inexact-scale draws kept, some pass and some fail, and a fixed float case passes when
    moved."""
    # Given the kept inexact-scale draws; Then one that passes and one that fails both exist (found by search)
    quick = settings(database=None, derandomize=True, suppress_health_check=list(HealthCheck))

    def kept_with(verdict):
        return lambda d: kept_for_inexact_scale(d[0], d[2]) and layout_passes(d[0], d[1], d[2]) == verdict

    for verdict in (True, False):
        find(st.tuples(*INEXACT), kept_with(verdict), settings=quick)
    # And a text block over a float place passes before and after a scale of 0.37 and an odd shift
    place, block = (0.1, 0.2, 0.53, 0.31), ("text", (0.05, 0.15, 0.61, 0.37))
    assert layout_passes([place], "text", [block])
    assert layout_passes([place], "text", [block], 0.37, 0.13, 0.29)


def test_a_line_of_a_cell_spanning_columns_is_under_its_own_column_only():
    """A cell that spans k > 1 columns and holds k lines has line i under column i only; with any other number
    of lines, each line is under the heading that covers the whole span and under no single spanned column;
    the whole text of a colspan cell stays under every spanned heading.
    Why it matters for a score: a model that merges a table's columns into one cell cannot pass every column
    of a gold by writing the lines of all of them in it, but a page that writes one value per column does."""

    @given(st.integers(2, 5), st.integers(-1, 1), st.integers(100, 999))
    def check(k, extra, base):
        n = max(1, k + extra)
        values = [str(base + 7 * i) for i in range(n)]
        heads = [f"H{i}" for i in range(k)]
        page = (
            "<table><tr><th></th>"
            + f'<th colspan="{k}">TOP</th></tr><tr><th></th>'
            + "".join(f"<th>{h}</th>" for h in heads)
            + f'</tr><tr><td>r</td><td colspan="{k}">'
            + "<br>".join(values)
            + "</td></tr></table>"
        )

        def holds(cell, headings):
            return passes(table_cells.TableCell(cell, {}, 0, tuple(headings)), page)

        for i, v in enumerate(values):
            assert holds(v, ["TOP"]), (page, v)
            for j, h in enumerate(heads):
                if n == 1:
                    assert holds(v, ["TOP", h]), (page, v, h)  # a single line is the whole cell
                else:
                    assert holds(v, ["TOP", h]) == (n == k and i == j), (page, v, h)
        assert not holds(str(base + 7 * n), ["TOP"]), page

    check()


def cell_test(cell, relations=None, max_diffs=0, headings=(), section=None, row_groups=()):
    return table_cells.TableCell(
        cell, relations or {}, max_diffs, tuple(headings), section, tuple(row_groups)
    )


def cell_passes(params, page: str) -> bool:
    return passes(params, page)


def rows_html(rows: list[list[str]]) -> str:
    """A table from rows of ready-made cell tags."""
    return "<table>" + "".join(f"<tr>{''.join(r)}</tr>" for r in rows) + "</table>"


def td(text: str, **attrs) -> str:
    return f"<td{''.join(f' {k}={v}' for k, v in attrs.items())}>{escaped(text)}</td>"


def th(text: str) -> str:
    return f"<th>{escaped(text)}</th>"


LABELS = st.lists(
    st.text(string.ascii_uppercase, min_size=4, max_size=6), min_size=3, max_size=3, unique=True
)

LABELS4 = st.lists(
    st.text(string.ascii_uppercase, min_size=4, max_size=6), min_size=4, max_size=4, unique=True
)

VALUES = st.lists(st.integers(100, 999).map(str), min_size=4, max_size=4, unique=True)

GROUPS = st.lists(
    st.text(string.ascii_uppercase, min_size=4, max_size=6), min_size=3, max_size=3, unique=True
)

FLOOR_GOLD = ["abcd", "abcdef", "abcdefgh", "abcdefghij"]

LOCATORS = [
    "headings",
    "section",
    "row_groups",
    "top_heading",
    "left_heading",
    "right_heading",
    "up",
    "down",
    "left",
    "right",
]


def locator_case(kind: str, label: str, other: str) -> tuple[table_cells.TableCell, str]:
    """A test whose `kind` relation is `label`, and a page that writes `other` there for the value `v`."""
    if kind == "headings":
        return cell_test("v", headings=[label]), rows_html([[td(other)], [td("v")]])
    if kind == "section":
        return cell_test("v", section=label), rows_html([[td(other, colspan=2)], [td("v"), td("w")]])
    if kind == "row_groups":
        return cell_test("v", row_groups=[label]), rows_html([[td(other), td("v")]])
    pages = {
        "top_heading": [[th(other)], [td("v")]],
        "left_heading": [[th(other), td("v")]],
        "right_heading": [[td("v"), th(other)]],
        "up": [[td(other)], [td("v")]],
        "down": [[td("v")], [td(other)]],
        "left": [[td(other), td("v")]],
        "right": [[td("v"), td(other)]],
    }
    return cell_test("v", {kind: label}), rows_html(pages[kind])


MATH_VALUES = st.lists(st.integers(1, 9), min_size=3, max_size=5)

WORDS = st.lists(st.text(string.ascii_lowercase, min_size=2, max_size=6), min_size=2, max_size=3, unique=True)


def test_a_section_is_the_nearest_section_row_above_the_cell():
    """In a table of section rows each followed by body rows, a body cell's `section` is the nearest section
    row above it: its test passes for that row's label and fails for another section's; moving a body row
    across a section row flips both verdicts; a section row written once across the table, once in the first
    cell beside blank ones, or in every cell reads the same (a test naming the label of an earlier
    row written in
    every cell is read as that row); of two section rows in a row the nearer is the section; a
    row-spanning cell to the left is a section for the rows it spans; and the first cell of the
    cell's own row is a
    section too.
    Why it matters for a score: tables of the dataset group their rows under printed section labels; a
    system that lays out one group's rows under another's section must fail."""

    def build(first, second, a_rows, b_rows, style):
        def section(label):
            return {
                "merged": [td(label, colspan=2)],
                "blank": [td(label), td("")],
                "repeated": [td(label), td(label)],
            }[style]

        body = lambda rs: [[td(f"r{v}"), td(v)] for v in rs]
        return rows_html(
            [[th("Item"), th("Value")], section(first), *body(a_rows), section(second), *body(b_rows)]
        )

    @given(LABELS, VALUES)
    def check(labels, values):
        first, second, wrong = labels
        a_rows, b_rows = values[:2], values[2:]
        for style in ["merged", "blank", "repeated"]:
            page = build(first, second, a_rows, b_rows, style)
            for v in a_rows:
                # Given a body row under the first section; Then its cell has that section and not the second
                assert cell_passes(cell_test(v, section=first), page), (style, v)
                assert not cell_passes(cell_test(v, section=second), page), (style, v)
                assert not cell_passes(cell_test(v, section=wrong), page), (style, v)
            for v in b_rows:
                assert cell_passes(cell_test(v, section=second), page), (style, v)
                # Note: a row that repeats the label a test names is that section row, so the
                # earlier repeated row of the first label reads for a test that names it
                assert style == "repeated" or not cell_passes(cell_test(v, section=first), page), (style, v)
                # And body rows between the two section rows end the run: the two labels are not read together
                assert not cell_passes(cell_test(v, section=f"{first} {second}"), page), (style, v)
            # When the last row of the first group is moved under the second section; Then its verdicts flip
            moved = build(first, second, a_rows[:1], [a_rows[1], *b_rows], style)
            assert cell_passes(cell_test(a_rows[1], section=second), moved), style
            assert style == "repeated" or not cell_passes(cell_test(a_rows[1], section=first), moved), style

    check()
    # Given two section rows in a row; Then the section is the nearer one alone: a new group row ends the
    # group above it (table_cell.md, `section`)
    page = rows_html([[td("Cohort", colspan=2)], [td("Males", colspan=2)], [td("row"), td("5")]])
    assert cell_passes(cell_test("5", section="Males"), page)
    assert not cell_passes(cell_test("5", section="Cohort Males"), page)
    assert not cell_passes(cell_test("5", section="Cohort"), page)
    # And a row-spanning cell to the left, not in the first column, is a section for the rows it spans only
    page = rows_html(
        [
            [td("Alpha"), td("Group", rowspan=2), td("x"), td("1")],
            [td("Beta"), td("y"), td("2")],
            [td("Gamma"), td("Plain"), td("z"), td("3")],
        ]
    )
    for v in ("1", "2"):
        with witness_check(locals()):
            assert cell_passes(cell_test(v, section="Group"), page), v
        with witness_check(locals()):
            assert not cell_passes(cell_test(v, section="Plain"), page), v
    assert not cell_passes(cell_test("3", section="Group"), page)
    assert not cell_passes(cell_test("3", section="Plain"), page)  # a cell that spans no rows is no section
    # And a section above no row at all, or the first cell of the cell's own row, is its own case
    assert not cell_passes(cell_test("5", section="Cohort"), rows_html([[td("row"), td("5")]]))
    assert cell_passes(cell_test("5", section="row"), rows_html([[td("row"), td("5")]]))
    assert not cell_passes(cell_test("5", section="other"), rows_html([[td("row"), td("5")]]))


def test_row_groups_are_the_cells_to_the_left_that_span_the_cells_rows_in_order():
    """A body cell's `row_groups` test passes when its gold groups are, in the order they stand, among the
    cells to the left of the cell in its rows (a subsequence of them, so the outer group alone also passes),
    and fails for the groups of another block, for an unrelated label and for the order reversed; a group
    written once above blank cells instead of as a rowspan reads the same.
    Why it matters for a score: grouped rows (a country, then its cities) are the dataset's way to say which
    block a figure belongs to; a system that merges the blocks or loses the nesting must fail."""

    @given(GROUPS)
    def check(labels):
        outer, one, two = labels
        for style in ["rowspan", "blank"]:
            # Given an outer group over two inner groups of two rows each
            rows = []
            for k, inner in enumerate([one, one, two, two]):
                row = []
                if k == 0:
                    row.append(td(outer, rowspan=4) if style == "rowspan" else td(outer))
                elif style == "blank":
                    row.append(td(""))
                if k in (0, 2):
                    row.append(td(inner, rowspan=2) if style == "rowspan" else td(inner))
                elif style == "blank":
                    row.append(td(""))
                rows.append([*row, td(f"x{k}"), td(str(10 + k))])
            page = rows_html(rows)
            for k, inner in enumerate([one, one, two, two]):
                v = str(10 + k)
                other = two if inner == one else one
                # Then the cell's groups pass in order, as a subsequence, and fail for the other block, an
                # unrelated label and the reverse
                assert cell_passes(cell_test(v, row_groups=[outer, inner]), page), (style, k)
                assert cell_passes(cell_test(v, row_groups=[inner]), page), (style, k)
                assert cell_passes(cell_test(v, row_groups=[outer]), page), (style, k)
                assert not cell_passes(cell_test(v, row_groups=[outer, other]), page), (style, k)
                assert not cell_passes(cell_test(v, row_groups=[inner, outer]), page), (style, k)
                assert not cell_passes(cell_test(v, row_groups=["NOSUCHGROUP"]), page), (style, k)

    check()


def test_a_cells_left_heading_is_the_label_of_its_own_row():
    """A cell's `left_heading` is the heading cell found walking left in the cell's own row (the first cell of
    the row when the walk meets no heading cell, any `<th>` or `<thead>` cell of the row to its left
    when it does): the test passes for its row's
    label, at any distance from the label, and fails for the label of another row; swapping the labels of two
    rows flips both verdicts; and the cells of a `<thead>` are headings, to the left in their row
    and above in their column; a cell over two columns has the headings its walk reaches.
    Why it matters for a score: row labels are what a reader reads a figure against; a figure under another
    row's label is a wrong figure."""

    @given(LABELS4, VALUES, st.integers(2, 4), st.booleans())
    def check(labels, values, width, header):
        def page(order):
            rows = []
            for lab, v in zip(order, values, strict=True):
                label = th(lab) if header else td(lab)
                rows.append([label, *[td(f"{v}{j}") for j in range(width - 1)]])
            return rows_html(rows)

        for j in range(width - 1):
            for i, (lab, v) in enumerate(zip(labels, values, strict=True)):
                target = f"{v}{j}"
                assert cell_passes(cell_test(target, {"left_heading": lab}), page(labels)), (i, j)
                for k, wrong in enumerate(labels):
                    if k != i:
                        assert not cell_passes(cell_test(target, {"left_heading": wrong}), page(labels)), (
                            i,
                            j,
                            k,
                        )
            # When two rows swap their labels; Then each cell's verdicts for the two labels flip
            swapped = [labels[1], labels[0], *labels[2:]]
            t0 = f"{values[0]}{j}"
            assert cell_passes(cell_test(t0, {"left_heading": labels[1]}), page(swapped))
            assert not cell_passes(cell_test(t0, {"left_heading": labels[0]}), page(swapped))

    check()
    # And a column's headings include the cells of a `<thead>`, `<td>` or `<th>`, which the walk to the edge
    # would not reach: only the top row of a table without one is read
    head = "<thead><tr><td>Group</td><td>Group</td></tr><tr><td>Name</td><td>Head</td></tr></thead>"
    for page, expected in [
        (f"<table>{head}<tr><td>Row</td><td>5</td></tr></table>", True),
        (f"<table>{head[7:-8]}<tr><td>Row</td><td>5</td></tr></table>", False),
    ]:
        with witness_check(locals()):
            assert cell_passes(cell_test("5", {"top_heading": "Head"}), page) == expected
        with witness_check(locals()):
            assert cell_passes(cell_test("5", {"top_heading": "Group"}), page)
        with witness_check(locals()):
            assert not cell_passes(cell_test("5", {"top_heading": "Row"}), page)
    # And a `<td>` of a `<thead>` row is a heading to the left: both cells read, and without the
    # `<thead>` only
    # the cell at the edge of the walk does
    for page, expected in [
        ("<table><thead><tr><td>Edge</td><td>Heading</td><td>5</td></tr></thead></table>", True),
        ("<table><tr><td>Edge</td><td>Heading</td><td>5</td></tr></table>", False),
    ]:
        with witness_check(locals()):
            assert cell_passes(cell_test("5", {"left_heading": "Heading"}), page) == expected
        with witness_check(locals()):
            assert cell_passes(cell_test("5", {"left_heading": "Edge"}), page)
    # And with two headings in a row, each is a heading of the cell; a `<td>` beside a `<th>` is not
    page = rows_html([[th("Group"), th("Name"), td("5")]])
    assert cell_passes(cell_test("5", {"left_heading": "Name"}), page)
    assert cell_passes(cell_test("5", {"left_heading": "Group"}), page)
    page = rows_html([[th("Group"), td("Name"), td("5")]])
    assert cell_passes(cell_test("5", {"left_heading": "Group"}), page)
    assert not cell_passes(cell_test("5", {"left_heading": "Name"}), page)
    # And a cell that covers two columns is read as written once in each (laws.md, "A span is notation for
    # repeating the cell"): in the column of the `<th>` its heading is that `<th>`, in the other the cell
    # at the edge of the walk, the plain cell `z`; the claim holds for either
    page = (
        "<table><tr><th>A</th><td>z</td></tr><tr><td>1</td><td>x</td></tr>"
        "<tr><td colspan=2>5</td></tr></table>"
    )
    assert cell_passes(cell_test("5", {"top_heading": "A"}), page)
    assert cell_passes(cell_test("5", {"top_heading": "z"}), page)
    assert not cell_passes(cell_test("5", {"top_heading": "x"}), page)


def test_a_cell_match_is_decided_by_the_edit_budget_alone_and_never_shrinks_with_it():
    """A `table_cell` test with a gold cell of n characters and any edit budget matches a cell with
    j characters
    substituted exactly when j is within the budget, however large the budget, and raising the
    budget never loses
    a match: there is no 0.5 ratio floor.
    Why it matters for a score: a cell reads the chain like a paragraph, so one edit budget means
    the same in both
    (docs/scoring/table_cell.md)."""
    # `table_cell` reads the chain and the 0.5 ratio floor is gone, so a budget past n/2 widens the match
    for gold in FLOOR_GOLD:
        n = len(gold)
        for j in range(n + 1):
            page = rows_html(
                [[td("Z" * j + gold[j:])]]
            )  # a letter for a letter: a digit would be a role change
            verdicts = {}
            for budget in [0, n // 2, n, 3 * n]:
                verdicts[budget] = cell_passes(cell_test(gold, max_diffs=budget), page)
                # Then it matches exactly when j is within the budget
                with witness_check(locals()):
                    assert verdicts[budget] == (j <= budget), (gold, j, budget)
            # And raising the budget never loses a match
            with witness_check(locals()):
                assert verdicts[0] <= verdicts[n // 2] <= verdicts[n] <= verdicts[3 * n], (gold, j)


def test_a_cell_matches_by_the_edit_budget_alone_with_no_ratio_floor():
    """With `quantity_spec` on, a `table_cell` test with a gold cell of n characters and any edit
    budget matches
    a cell with j characters substituted exactly when j is within the budget, as `present` does: there is no
    ratio floor, so a budget past n/2 widens the match. `Rent` matches `Rents!` with two edits and
    not with one.
    Why it matters for a score: one edit budget means the same in a cell as in a paragraph (docs/scoring/
    table_cell.md). The old 0.5 floor is gone."""
    for gold in FLOOR_GOLD:
        n = len(gold)
        for j in range(n + 1):
            page = rows_html([[td("Z" * j + gold[j:])]])
            for budget in [0, n // 2, n, 3 * n]:
                with witness_check(locals()):
                    assert cell_passes(cell_test(gold, max_diffs=budget), page) == (j <= budget), (
                        gold,
                        j,
                        budget,
                    )
    page = rows_html([[td("Rents!")]])
    assert not cell_passes(cell_test("Rent", max_diffs=1), page)
    assert cell_passes(cell_test("Rent", max_diffs=2), page)


def test_a_relation_text_is_a_cell_claim_so_a_dropped_blank_between_words_is_not_free():
    """In a `table_cell` test every relation text (`headings`, `section`, `row_groups`, a heading cell, a
    neighbor) is matched as the pivot cell is: a page that writes it with the blank between two words
    dropped or added fails at no budget, as does a changed letter, and a blank dropped from or added to the
    digits of `10 20`; the same text passes.
    Why it matters for a score: a relation text and the cell claim are read by one matcher, so no text is
    free in a heading that is not free in a cell."""

    @given(WORDS)
    def check(words):
        spaced, glued = " ".join(words), "".join(words)
        for kind in LOCATORS:
            for gold, page in [(spaced, glued), (glued, spaced)]:
                test, html = locator_case(kind, gold, page)
                assert not cell_passes(test, html), (kind, gold, page)
            test, html = locator_case(kind, spaced, spaced)
            assert cell_passes(test, html), kind
            test, html = locator_case(kind, spaced, glued[:-1] + ("z" if glued[-1] != "z" else "y"))
            assert not cell_passes(test, html), kind
            for gold, page in [("10 20", "1020"), ("1020", "10 20")]:
                test, html = locator_case(kind, gold, page)
                assert not cell_passes(test, html), (kind, gold, page)
        # And the pivot cell keeps its blanks
        assert not cell_passes(cell_test(spaced), rows_html([[td(glued)]]))

    check()


def test_a_relation_text_has_the_verdict_of_the_cell_claim_beside_a_number_and_letters():
    """In a `table_cell` test a relation text written with the blank between a number and its letters
    (`10 y`, `Stage 1 Pre-Op`, `B 2023`) dropped or added has the verdict the same text has as a whole-cell
    claim on the same page text, whichever of the 10 relations carries it.
    Why it matters for a score: one matcher reads a relation text and a cell claim, so a quantity's blank is
    charged in a heading exactly as it is in a cell."""

    @given(
        st.text(string.ascii_uppercase, min_size=1, max_size=4),
        st.integers(2, 9999),
        st.text(string.ascii_lowercase, min_size=2, max_size=5),
    )
    def check(head, number, tail):
        for left, right in [
            (f"{head} {number}", f"{head}{number}"),
            (f"{number} {tail}", f"{number}{tail}"),
            (f"{head} {number} {tail}", f"{head} {number}{tail}"),
        ]:
            for gold, page in [(left, right), (right, left)]:
                want = cell_passes(cell_test(gold), rows_html([[td(page)]]))
                for kind in LOCATORS:
                    test, html = locator_case(kind, gold, page)
                    assert cell_passes(test, html) == want, (kind, gold, page)

    check()


def test_a_math_span_of_a_cell_is_read_as_it_renders():
    """In a `table_cell` test a cell that is a math span (`$..$`, `$$..$$`) passes where its
    rendered text is the
    gold, whatever blanks the span writes between its characters (blanks in math do not render); a span with
    another digit fails at no budget, as does a plain cell with another digit.
    Why it matters for a score: a model that writes a value as TeX (`$9 0 . 8$`) has printed the value; the
    cell was failing though the page shows it."""

    @given(MATH_VALUES, st.integers(1, 8))
    def check(digits, bump):
        text = f"{digits[0]}." + "".join(map(str, digits[1:]))
        wrong = text[:-1] + str((int(text[-1]) + bump) % 10)  # the last digit changed
        for written in (f"${text}$", f"$${text}$$", "$" + " ".join(text) + "$", "$$" + " ".join(text) + "$$"):
            assert cell_passes(cell_test(text), rows_html([[f"<td>{written}</td>"]])), written
        for written in (f"${wrong}$", "$" + " ".join(wrong) + "$", wrong):
            assert not cell_passes(cell_test(text), rows_html([[f"<td>{written}</td>"]])), written

    check()


def test_a_block_element_of_a_cell_makes_a_line_as_a_break_does():
    """In a `table_cell` test each line of a cell made by `<li>`, `<p>` or `<div>` matches the gold
    as a line made
    by `<br>` does; a text that is neither a line nor the whole cell fails at no budget in each form.
    Why it matters for a score: a list written inside a cell is read line by line whichever tags the
    model used for
    its lines."""

    @given(
        st.lists(st.text(string.ascii_lowercase, min_size=3, max_size=6), min_size=2, max_size=4, unique=True)
    )
    def check(words):
        forms = [
            "<br>".join(words),
            "<ul>" + "".join(f"<li>{w}</li>" for w in words) + "</ul>",
            "".join(f"<p>{w}</p>" for w in words),
            "".join(f"<div>{w}</div>" for w in words),
        ]
        for inner in forms:
            for w in words:
                assert cell_passes(cell_test(w), rows_html([[f"<td>{inner}</td>"]])), (inner, w)
            assert not cell_passes(cell_test(words[0] + "q"), rows_html([[f"<td>{inner}</td>"]])), inner

    check()


def test_a_relation_text_meets_a_raised_digit_and_a_trailing_leader():
    """A relation text of the gold that ends in a plain digit (`Alleles (bp) 1`, `Bi et al. 16`) has, on an
    output that sets that digit raised, glued to its word or after a blank (`Alleles
    (bp)<sup>1</sup>`), the verdict the same text has as a whole-cell claim; another
    digit fails, and a gold without the mark is free of it. A run of four or more dots (`…` counts
    three), with or without
    blanks between, ending the output's text is layout and free (`Hettinger....` for `Hettinger`); a
    shorter run is text, in a relation text as in a cell claim (`Hettinger.`).
    Why it matters for a score: a relation text is a cell claim; the footnote digit a table prints after
    it is the digit the gold writes, and a row of leader dots is the page's layout, not its text."""
    for d in "123456789":
        other = str((int(d) + 1) % 10)
        for lead in ("Alleles (bp)", "Bi et al.", "Control sample"):
            gold = f"{lead} {d}"
            for mark in (f"<sup>{d}</sup>", f"$^{{{d}}}$"):
                for sep in ("", " "):
                    # a relation text and a whole-cell claim read the raised digit alike
                    claim = cell_passes(cell_test(gold), rows_html([[f"<td>{lead}{sep}{mark}</td>"]]))
                    head = cell_test("v", headings=[gold])
                    with witness_check(locals()):
                        assert cell_passes(head, rows_html([[f"<th>{lead}{sep}{mark}</th>"], [td("v")]])) == (
                            claim
                        ), (gold, sep, mark)
                    group = cell_test("v", row_groups=[gold])
                    with witness_check(locals()):
                        assert cell_passes(group, rows_html([[f"<td>{lead}{sep}{mark}</td>", td("v")]])) == (
                            claim
                        ), (gold, sep, mark)
            wrong = f"<sup>{other}</sup>"
            with witness_check(locals()):
                assert not cell_passes(
                    cell_test("v", headings=[gold]), rows_html([[f"<th>{lead}{wrong}</th>"], [td("v")]])
                )
            with witness_check(locals()):
                assert not cell_passes(
                    cell_test("v", row_groups=[gold]), rows_html([[f"<td>{lead}{wrong}</td>", td("v")]])
                )
            bare = cell_test("v", headings=[lead])
            with witness_check(locals()):
                assert cell_passes(bare, rows_html([[f"<th>{lead}<sup>{d}</sup></th>"], [td("v")]])), lead
    for run in ("....", " . . . .", "\u2026.", "\u2026 ..."):
        with witness_check(locals()):
            assert cell_passes(
                cell_test("v", {"left_heading": "Hettinger"}), rows_html([[th(f"Hettinger{run}"), td("v")]])
            ), run
        with witness_check(locals()):
            assert cell_passes(
                cell_test("v", {"down": "1 qualifying child"}),
                rows_html([[td("v")], [td(f"1 qualifying child {run}")]]),
            ), run
    # Note: a relation text is a cell claim, so a run of fewer than four dots (`…` counts three) that ends it
    # is text, as in a cell
    for run in (".", "..", "...", ". . .", "\u2026"):
        with witness_check(locals()):
            assert not cell_passes(
                cell_test("v", {"left_heading": "Hettinger"}), rows_html([[th(f"Hettinger{run}"), td("v")]])
            ), run


@given(
    st.sampled_from(["Hettinger", "Total", "Age group"]),
    st.sampled_from([".", "..", "...", "\u2026", "....", "......", "\u2026."]),
    st.sampled_from(["td", "th"]),
)
def test_a_cells_text_reads_a_trailing_leader_as_a_content_claim_and_as_a_heading_anchor_do(word, run, tag):
    """On `<tag>word RUN</tag><td>5</td>`, the cell `word` (content) passes exactly when the run is
    a leader (four dots, or an ellipsis and a dot or more): one or two dots and three dots (or `…`)
    are text; the cell `5` with left heading `word` has the same verdict, a relation text being a cell
    claim.
    Why it matters for a score: a content claim and a heading anchor count what the page writes alike,
    so a row label's trailing leader is layout in both and a short run is text in both (chain.md,
    "Underscores and leaders"; table_cell.md)."""
    from omni_parse_bench.reading import leaders

    page = views.html(f"<table><tr><{tag}>{word}{run}</{tag}><td>5</td></tr></table>")
    content = table_cells.table_cell(table_cells.TableCell(word, {}, 0, (), None, (), {}), page)[0]
    anchor = table_cells.table_cell(
        table_cells.TableCell("5", {"left_heading": word}, 0, (), None, (), {}), page
    )[0]
    assert anchor == content, (word, run, tag)
    assert content == (leaders.weight(run) >= 4), (word, run, tag)


@given(
    st.sampled_from(
        [
            "headings",
            "left_heading",
            "right_heading",
            "top_heading",
            "left",
            "right",
            "up",
            "down",
            "section",
            "row_groups",
        ]
    ),
    st.sampled_from(
        [
            ("[1][2][3][4]", "1234"),
            ("\u00bc/2024", "1/4/2024"),
            ("Line **** Regulation", "Line Regulation"),
            ("Line \u00b7\u00b7\u00b7 Regulation", "Line Regulation"),
            ("Line \u2026 Regulation", "Line Regulation"),
            ("775nM conc", "775nm conc"),
            ("Line ... Regulation", "Line Regulation"),
        ]
    ),
)
def test_a_locator_is_read_with_blanks_free_and_nothing_else_free(kind, pair):
    """A relation, heading, section or row-group text that differs from the page's by more than
    blanks (a footnote mark run, a fraction glyph for its digits, a run of asterisks, three dots or
    an ellipsis, a unit's letter case) is not met by it, whichever locator carries it; with the
    difference gone the locator is met.
    Why it matters for a score: a locator's leniency is `blanks free` and no more (one reader for
    all of them), so no locator drops text a content claim would count."""
    gold, page = pair
    for g, p, ok in ((gold, page, False), (gold, gold, True), (page, page, True)):
        g, p = f"start {g} end", f"start {p} end"
        html = {
            "headings": f"<table><tr><th>{p}</th></tr><tr><td>Smith</td></tr></table>",
            "left_heading": f"<table><tr><th>{p}</th><td>Smith</td></tr></table>",
            "right_heading": f"<table><tr><td>Smith</td><th>{p}</th></tr></table>",
            "top_heading": f"<table><tr><th>{p}</th></tr><tr><td>Smith</td></tr></table>",
            "left": f"<table><tr><td>{p}</td><td>Smith</td></tr></table>",
            "right": f"<table><tr><td>Smith</td><td>{p}</td></tr></table>",
            "up": f"<table><tr><td>{p}</td></tr><tr><td>Smith</td></tr></table>",
            "down": f"<table><tr><td>Smith</td></tr><tr><td>{p}</td></tr></table>",
            "section": f"<table><tr><td colspan=2>{p}</td></tr><tr><td>Smith</td><td>5</td></tr></table>",
            "row_groups": f"<table><tr><td rowspan=2>{p}</td><td>Smith</td></tr><tr><td>x</td></tr></table>",
        }[kind]
        rel, head, sec, groups = {}, (), None, ()
        if kind == "headings":
            head = (g,)
        elif kind == "section":
            sec = g
        elif kind == "row_groups":
            groups = (g,)
        else:
            rel = {kind: g}
        t = table_cells.TableCell("Smith", rel, 0, head, sec, groups, {})
        with witness_check(locals()):
            assert table_cells.table_cell(t, views.html(html))[0] == ok, (kind, g, p)


def _locator_verdict(kind, g, p):
    """The verdict of a table_cell for `Smith` whose locator `kind` says `g`, on a page whose
    cell for it says `p`."""
    html = {
        "headings": f"<table><tr><th>{p}</th></tr><tr><td>Smith</td></tr></table>",
        "left_heading": f"<table><tr><th>{p}</th><td>Smith</td></tr></table>",
        "right_heading": f"<table><tr><td>Smith</td><th>{p}</th></tr></table>",
        "top_heading": f"<table><tr><th>{p}</th></tr><tr><td>Smith</td></tr></table>",
        "left": f"<table><tr><td>{p}</td><td>Smith</td></tr></table>",
        "right": f"<table><tr><td>Smith</td><td>{p}</td></tr></table>",
        "up": f"<table><tr><td>{p}</td></tr><tr><td>Smith</td></tr></table>",
        "down": f"<table><tr><td>Smith</td></tr><tr><td>{p}</td></tr></table>",
        "section": f"<table><tr><td colspan=2>{p}</td></tr><tr><td>Smith</td><td>5</td></tr></table>",
        "row_groups": f"<table><tr><td rowspan=2>{p}</td><td>Smith</td></tr><tr><td>x</td></tr></table>",
    }[kind]
    rel, head, sec, groups = {}, (), None, ()
    if kind == "headings":
        head = (g,)
    elif kind == "section":
        sec = g
    elif kind == "row_groups":
        groups = (g,)
    else:
        rel = {kind: g}
    t = table_cells.TableCell("Smith", rel, 0, head, sec, groups, {})
    return table_cells.table_cell(t, views.html(html))[0]


@given(
    st.sampled_from(
        [
            "headings",
            "left_heading",
            "right_heading",
            "top_heading",
            "left",
            "right",
            "up",
            "down",
            "section",
            "row_groups",
        ]
    ),
    st.sampled_from(["...", "..", ".", "\u2014", "---", "\u2026", "\u00b7\u00b7 \u00b7", ". . . . ."]),
)
def test_a_run_of_leader_glyphs_ending_a_relation_text_reads_as_it_does_in_a_cell(kind, run):
    """A run of dots, dashes, an ellipsis or middle dots that ends a relation, heading, section or
    row-group text has the verdict it has in a cell claim, whether the gold writes it or the page does
    (`10...` row label, `Hettinger ---`): four or more are layout, fewer are text; a run in the middle of
    the text keeps the leader law (three are text).
    Why it matters for a score: a relation text is a cell claim, so a row label's trailing leader is
    layout where a cell's is and text where a cell's is."""

    def claim(gold, page):
        t = table_cells.TableCell(gold, {}, 0, (), None, (), {})
        return table_cells.table_cell(t, views.html(f"<table><tr><td>{page}</td></tr></table>"))[0]

    for gold, page in (
        ("Hettinger", "Hettinger" + run),
        ("Hettinger" + run, "Hettinger"),
        ("Hettinger" + run, "Hettinger" + run),
    ):
        assert _locator_verdict(kind, gold, page) == claim(gold, page), (kind, gold, page)
    assert _locator_verdict(kind, "Hettinger" + run, "Hettinger" + run)
    assert not _locator_verdict(kind, "start Line ... Regulation end", "start Line Regulation end")


@given(
    st.sampled_from(["Income", "Monthly Household Income", "Costs", "Assets", "Zone 1"]), st.integers(1, 2)
)
def test_a_nested_table_is_its_own_table_under_the_headings_of_the_cell_that_holds_it(heading, depth):
    """A cell of a table nested (to any depth) in a cell is under the headings over the cell that
    holds the table, and not under the other headings of the table around it; and a neighbour of it
    (`down`, `end`) stays inside the nested table, so its last row has nothing below it however many
    rows the table around has.
    Why it matters for a score: a table written in a cell of a form is read as the table it is,
    not as a part of the table that holds it."""
    inner = "<table><tr><td>Wages</td></tr><tr><td>Rents</td></tr></table>"
    for _ in range(depth - 1):
        inner = f"<table><tr><td>{inner}</td><td>z</td></tr></table>"
    other = "Other"
    page = (
        f"<table><thead><tr><th>{heading}</th><th>{other}</th></tr></thead>"
        f"<tr><td>{inner}</td><td>x</td></tr><tr><td>After</td><td>y</td></tr></table>"
    )

    def run(**args):
        t = table_cells.TableCell(
            args.pop("cell"),
            args.pop("rel", {}),
            0,
            tuple(args.pop("headings", ())),
            None,
            (),
            args.pop("shapes", {}),
        )
        return table_cells.table_cell(t, views.html(page))[0]

    assert run(cell="Wages", headings=(heading,))
    assert not run(cell="Wages", headings=(other,))
    assert run(cell="Rents", shapes={"down": {"edge": True}})
    assert not run(cell="Wages", shapes={"down": {"edge": True}})
    # a label in the last row of the nested table has a blank value cell: nothing of the table
    # around is below it
    d = {
        "id": "a",
        "test_type": "blank_field",
        "output_type": "html",
        "derivation": "computed",
        "tags": ["table"],
        "args": {"label": {"text": "Rents", "max_diffs": 0}, "stops": [{"text": "Zzz", "max_diffs": 0}]},
        "settings": {},
    }
    blank = _tests.parse("p", {"tests": [d]})[0]
    assert runners.run(blank.test_type, blank.params, views.html(page))[0]


@given(st.sampled_from([("nM", "nm"), ("mW", "MW")]), st.integers(1, 999), st.booleans())
def test_a_locators_unit_case_is_exact_in_a_neighbour_and_a_heading(units, n, left):
    """A relation text with `775nM` (the unit glued to the number) meets `775nM`, never `775nm`; a gold `mW`
    never meets the page's `MW`. A unit written after a blank is a word: it meets its other case, as every
    word does at Words.
    Why it matters for a score: a locator only finds the cell, but a glued unit's case is its identity
    (milli- is not mega-): another unit's cell is another cell."""
    from omni_parse_bench.scorers.unit_tests import table_cells as tc

    mine, other = units

    def holds(want: str, page: str, gap: str) -> bool:
        if left:
            return tc.table_cell(
                tc.TableCell("X", {"left": f"{n}{gap}{want} conc"}, 0),
                views.html(f"<table><tr><td>{n}{gap}{page} conc</td><td>X</td></tr></table>"),
            )[0]
        return tc.table_cell(
            tc.TableCell("X", {}, 0, headings=(f"{n}{gap}{want} conc",)),
            views.html(f"<table><tr><th>{n}{gap}{page} conc</th></tr><tr><td>X</td></tr></table>"),
        )[0]

    assert holds(mine, mine, "") and holds(other, other, "")
    assert not holds(mine, other, "") and not holds(other, mine, "")
    assert holds(mine, mine, " ") and holds(mine, other, " ") and holds(other, mine, " ")



END_MARKS = st.sampled_from(
    [
        "<sup>a</sup>",
        "<sup>1</sup>",
        "<sup>a,b</sup>",
        "\u1d43",
        "\u00b9",
        "$^{a}$",
        "\\( ^a \\)",
        "*",
        "\u2020",
    ]
)

END_MARKS = st.sampled_from(
    [
        "<sup>a</sup>",
        "<sup>1</sup>",
        "<sup>a,b</sup>",
        "\u1d43",
        "\u00b9",
        "$^{a}$",
        "\\( ^a \\)",
        "*",
        "\u2020",
    ]
)

_RD_LABELS = st.sampled_from(["Men reporting sex with men (GBMSM)", "Total", "Age group", "Smoking status"])

RELATIONS = st.sampled_from(["left_heading", "left", "top_heading"])


def label_page(relation_kind: str, label: str, mark: str) -> str:
    if relation_kind == "top_heading":
        return f"<table><tr><td>{label}{mark}</td></tr><tr><td>0.513</td></tr></table>"
    return f"<table><tr><td></td><td>P value</td></tr><tr><td>{label}{mark}</td><td>0.513</td></tr></table>"


_RD_GROUPS = ["SERVICE NOT INCLUDED OVER 400 AMPS", "Residential", "Fees for new dwellings"]

LABEL_ROWS = [
    "<tr><td colspan=3>{g}</td></tr>",
    "<tr><td colspan='3'><b>{g}</b></td></tr>",
    "<tr><td>{g}</td><td></td><td></td></tr>",
]


def grouped(group: str, label_row: str, rows: int, other: str | None = None) -> str:
    """A table with a header row, a row group `group` written as a row of its own, `rows` rows of
    data under it,
    and (with `other`) a second group row and its row of data below."""
    body = "".join(f"<tr><td>C{i}</td><td>d{i}</td><td>${100 + i}</td></tr>" for i in range(rows))
    more = label_row.format(g=other) + "<tr><td>Z</td><td>zz</td><td>$999</td></tr>" if other else ""
    return (
        "<table><tr><td>Code</td><td>Description</td><td>Fee</td></tr>"
        + label_row.format(g=group)
        + body
        + more
        + "</table>"
    )


def _rd_cell_test(relation_kind: str, label: str):
    return (
        table_cells.TableCell("100", {relation_kind: label}, 0, (), None, (), {})
        if relation_kind != "headings"
        else table_cells.TableCell("100", {}, 0, (label,), None, (), {})
    )






@given(st.sampled_from(_RD_GROUPS), st.sampled_from(LABEL_ROWS), st.integers(1, 6), st.data())
def test_a_group_written_as_a_row_of_its_own_is_the_row_group_of_the_rows_below_it(
    group, label_row, rows, data
):
    """A `table_cell` test whose row group is the label of a row of its own over the rows it groups
    (a cell across the table, bold or not, or the only text of its row) passes on any cell of those
    rows.
    Why it matters for a score: a printed table sets a group label on a line above its rows; a
    model that writes it that way has written the row group."""
    i = data.draw(st.integers(0, rows - 1))
    test = table_cells.TableCell(f"${100 + i}", {}, 0, (), None, (group,), {})
    assert passes(test, grouped(group, label_row, rows)), (group, label_row, i)


@given(st.sampled_from(_RD_GROUPS), st.sampled_from(LABEL_ROWS), st.integers(1, 6))
def test_a_row_group_written_as_a_row_groups_only_the_rows_below_it(group, label_row, rows):
    """A row-of-its-own `table_cell` test fails when its label differs by a word, when its cell lies
    above the label row, and when a second group row lies between the label row and its cell.
    Why it matters for a score: the label groups the rows under it, up to the next group; it is
    not a free tag of the table."""
    test = table_cells.TableCell("$100", {}, 0, (), None, (group,), {})
    wrong = table_cells.TableCell("$100", {}, 0, (), None, (group + " plus",), {})
    assert passes(test, grouped(group, label_row, rows))
    assert not passes(wrong, grouped(group, label_row, rows))
    above = grouped(group, label_row, rows).replace(
        "<tr><td>Code</td><td>Description</td><td>Fee</td></tr>",
        "<tr><td>Above</td><td>aa</td><td>$100</td></tr>",
    )
    assert not passes(table_cells.TableCell("$100", {"left": "Above"}, 0, (), None, (group,), {}), above)
    assert not passes(
        table_cells.TableCell("$999", {}, 0, (), None, (group,), {}),
        grouped(group, label_row, rows, other="Another group"),
    )


_TCR_WORDS = st.sampled_from(["Secret", "Revenue", "Alpha", "SecA", "Total", "Q1"])

_TCR_VISIBLE = st.sampled_from(["Visible", "Report", "Summary", "Item", "Data"])

_TCR_IMG_VARIANTS = st.sampled_from(
    [
        '<img alt="{x}">',
        "<img alt='{x}'>",
        "<img alt={x}>",
        '<img title="a>b" alt="{x}">',
        "<img title='a>b' alt='{x}'>",
        '<img data-x="1>0" alt={x}>',
        '<img alt="{x}" title="a>b">',
        '<img title="a>b" src="u.png" alt="{x}">',
        '<image alt="{x}">',
        '<image title="a>b" alt="{x}">',
        '<img\nalt="{x}">',
    ]
)

_TCR_HIDDEN_VARIANTS = st.sampled_from(
    [
        "<span hidden>{x}</span>",
        '<span style="display:none">{x}</span>',
        '<span style="visibility:hidden">{x}</span>',
        "<template>{x}</template>",
    ]
)




@given(_TCR_WORDS, _TCR_VISIBLE, _TCR_HIDDEN_VARIANTS)
def test_table_cell_and_present_agree_on_hidden_elements_in_cells(hid_word, vis_word, tmpl):
    """Hidden elements inside a table cell are unread by both `present` and `table_cell` (and `tables.parse`),
    while visible text beside them passes both.
    Why it matters for a score: table cells read their text through the one reader, so hidden markup never
    leaks into cell text."""
    hid = tmpl.format(x=hid_word)
    page = f"<table><tr><td>{hid}</td><td>100</td></tr></table>"
    assert tables.of(views.html(page))[0].text[(0, 0)] == ""
    assert not passes(schema.Present(schema.Text(hid_word, 0)), page)
    assert not passes(table_cells.TableCell(hid_word, {}, 0), page)

    both_page = f"<table><tr><td>{vis_word} {hid}</td><td>100</td></tr></table>"
    assert passes(schema.Present(schema.Text(vis_word, 0)), both_page)
    assert passes(table_cells.TableCell(vis_word, {}, 0), both_page)
    assert not passes(table_cells.TableCell(hid_word, {}, 0), both_page)

    # Multi-character leader / fill-underscore runs in cells: cell text matches reader.read and
    # table_cell/present agree
    from omni_parse_bench.reading import reader

    for raw_cell, probe in (("....", "a"), ("a....", "a"), ("____", "____"), ("a___b", "a___b")):
        l_page = f"<table><tr><td>{raw_cell}</td><td>100</td></tr></table>"
        with witness_check(locals()):
            assert (
                tables.of(views.html(l_page))[0].text[(0, 0)]
                == reader.read(f"<table><tr><td>{raw_cell}</td></tr></table>").text.strip()
            )
        with witness_check(locals()):
            assert passes(table_cells.TableCell(probe, {}, 0), l_page) == passes(
                schema.Present(schema.Text(probe, 0)), l_page
            )
    assert passes(
        table_cells.TableCell("100", {}, 0, shapes={"left": "empty"}),
        "<table><tr><td>....</td><td>100</td></tr></table>",
    )
