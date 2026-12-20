"""The gold fixture tests the normal suite runs on (`TESTS`), and `answer`, the output that writes exactly
what a test asks for."""

import html as _html
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from omni_parse_bench.scorers.unit_tests import (
    blank_fields,
    empty_page,
    figure,
    format_marks,
    headings,
    layout,
    no_excess,
    no_invented,
    repeat,
    schema,
    table_cells,
    table_shape,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import tests as gold

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "invariants"
JOIN_BEFORE = frozenset("'\u2019-\u2010([\"\u201c\u2018/@#$&_")
JOIN_AFTER = frozenset(",.;:!?)]'\u2019\"\u201d-\u2010/%")
TAG = {
    "bold": "b",
    "italic": "i",
    "underline": "u",
    "strike": "s",
    "sup": "sup",
    "sub": "sub",
    "inserted": "ins",
}


def fixture_tests() -> tuple[gold.Test, ...]:
    return tuple(t for f in sorted((FIXTURE / "gold").glob("*.json")) for t in gold.read(f))


def answer(t: gold.Test) -> dict[str, Any]:
    """The output that writes exactly what `t` asks for, and nothing else. A line break of a claim is written
    as a line break (`<br>`): a raw newline inside a paragraph is a space to HTML, and a digit, a space and a
    letter read as a number and its unit where a digit, a break and a letter do not. Inside a maths span a
    newline stays one (it is TeX whitespace: no page draws a `<br>` in a display)."""
    p = t.params

    def e(x: str, quote: bool = False) -> str:
        # In an attribute (`quote`) a newline stays a character of the value
        return _html.escape(x, quote=True) if quote else _html.escape(x).replace("\n", "<br>")

    match p:
        case schema.Absent():
            html = "<p>.</p>"  # the page without the reading
        case blank_fields.BlankField(content=schema.Text(text=x)):
            html = f"<p>{e(x)}</p>"
        case schema.Present(content=schema.Text(text=x)):
            html = f"<p>{e(x)}</p>"
        case schema.Present(content=schema.Number(number=x)):
            html = f"<p>{e(x)}</p>"
        case schema.Present(content=schema.Latex(latex=x)):
            html = f"<p>$${_html.escape(x)}$$</p>"  # (inside maths a newline is TeX whitespace: no `<br>`)
        case text_claims.Order():
            html = f"<p>{e(p.before)}</p><p>{e(p.after)}</p>"
        case repeat.Repeat(content=schema.Text(text=x) | schema.Number(number=x)):
            html = "".join(f"<p>{e(x)}</p>" for _ in range(p.expected_count))
        case empty_page.PageNearEmpty():
            html = f"<p>{'x' * p.max_chars}</p>"  # as much as it allows
        case no_excess.NoExcessRepeats():
            html = f"<p>{e(p.content)}</p>"
        case no_invented.NoInventedText():
            html = f"<p>{e(p.content)}</p>"
        case table_cells.TableCell():
            html = table(p)
        case format_marks.Format():
            span = e(p.span)
            for kind in p.marks:
                span = f"<{TAG[kind]}>{span}</{TAG[kind]}>"
            # Note: before, span and after are separate words unless the gold's own characters join them: a
            # blank between them, none after a before that ends in an opening or joining mark (`l'`, `(`) and
            # none before an after that starts with a closing or separating one (`,` `.` `)` `%`). The rule
            # reads the gold alone, never what the scorer says of the page
            gap_before = " " if p.before and p.before[-1] not in JOIN_BEFORE else ""
            gap_after = " " if p.after and p.after[0] not in JOIN_AFTER else ""
            html = f"<p>{e(p.before or '')}{gap_before}{span}{gap_after}{e(p.after or '')}</p>"
        case figure.FigureText(content=schema.Text(text=x) | schema.Number(number=x)):
            html = f'<p><img alt="{e(x, quote=True)}"></p>'  # a figure's text, as its alt
        case figure.FigureText(content=schema.Latex(latex=x)):
            html = f'<p><img alt="{e("$" + x + "$", quote=True)}"></p>'  # an equation, as its alt
        case headings.HeadingLevels():  # each heading at its depth's level
            html = "".join(f"<h{d + 1}>{e(x)}</h{d + 1}>" for x, d in zip(p.headings, p.depths, strict=True))
        case table_shape.MaxTables():
            html = "<p>x</p>"  # no table: at most the limit
        case table_shape.EmptyCellRatio() | table_shape.NoBlockInCell():  # one table, one cell with text
            html = "<table><tr><td>x</td></tr></table>"
        case table_shape.TableShape():  # the smallest table in range, the anchors in its cells in order
            cols, rows = p.cols[0], p.rows[0]
            while cols * rows < len(p.anchors) and (cols < p.cols[1] or rows < p.rows[1]):
                cols, rows = (cols + 1, rows) if cols < p.cols[1] else (cols, rows + 1)
            cells = [e(x) for x in p.anchors] + [""] * (cols * rows)
            html = "<table>" + "".join(
                "<tr>" + "".join(f"<td>{cells[r * cols + c]}</td>" for c in range(cols)) + "</tr>"
                for r in range(rows)
            ) + "</table>"
        case figure.AltText():
            html = '<img alt="a figure">'
        case layout.LayoutAbsent():  # a blank page: one text block
            return {"blocks": [{"label": "text", "bbox": [0.1, 0.1, 0.9, 0.2], "text": "x"}]}
        case layout.LayoutKind():
            xs = p.content.place
            box = [min(b[0] for b in xs), min(b[1] for b in xs), max(b[2] for b in xs), max(b[3] for b in xs)]
            return {"blocks": [{"label": p.kind, "bbox": box, "text": p.content.text}]}
        case _:
            raise AssertionError(p)
    return {"html": html}


def shared_group(p: table_cells.TableCell) -> tuple[str, ...]:
    """The row groups of `p` that need a cell of their own: the last one, when it reads the same as the left
    heading, is that cell (a dataset cell that spans the rows is the row group and the left heading both: one
    cell in the printed table, as in the gold)."""
    last = p.row_groups[-1] if p.row_groups else None
    if last is not None and last == p.relations.get("left_heading"):
        return p.row_groups[:-1]
    return p.row_groups


def table(p: table_cells.TableCell) -> str:
    """A table holding the cell where its args put it.

    Columns: an empty first column (so no row reads as a section label), the row groups, the
    left_heading (a <th>), left, the cell, right, right_heading (a <th>). Rows: each heading (a <th>
    over the cell), the top_heading (a <th>), the section (one cell across the table), up, the cell's row,
    down."""
    r = p.relations
    groups = shared_group(p)
    cols = ["", *groups, r.get("left_heading"), r.get("left"), p.cell, r.get("right"), r.get("right_heading")]
    width, at = len(cols), len(cols) - 3

    def row(cells: Sequence[str | None], th: Sequence[int] = ()) -> str:
        tag = lambda j: "th" if j in th else "td"
        return (
            "<tr>"
            + "".join(f"<{tag(j)}>{_html.escape(x or '')}</{tag(j)}>" for j, x in enumerate(cells))
            + "</tr>"
        )

    pad = [None] * (width - at - 1)
    over = lambda x: row([None] * at + [x, *pad], th=(at,))
    rows = [over(h) for h in p.headings]
    if "top_heading" in r:
        rows.append(over(r["top_heading"]))
    if p.section:
        rows.append(f"<tr><td colspan='{width}'>{_html.escape(p.section)}</td></tr>")
    if "up" in r:
        rows.append(row([None] * at + [r["up"], *pad]))
    elif p.shapes.get("up") == "empty":
        rows.append(row([None] * width))  # the blank cell above
    th = ((len(groups) + 1,) if "left_heading" in r else ()) + ((width - 1,) if "right_heading" in r else ())
    rows.append(row(cols, th=th))
    if "down" in r:
        rows.append(row([None] * at + [r["down"], *pad]))
    elif p.shapes.get("down") == "empty":
        rows.append(row([None] * width))  # the blank cell below
    return "<table>" + "".join(rows) + "</table>"


LIVE = False
TESTS = fixture_tests()
