"""Row windows, whole-cell spaces, and multi-paragraph table cells."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema, table_cells, text_claims


def _cell(gold: str, text: str, k: int = 0) -> bool:
    return table_cells.table_cell(
        table_cells.TableCell(gold, {}, k),
        views.html(f"<table><tr><td>{text}</td></tr></table>"),
    )[0]


def _row(gold: str, *cells: str, k: int = 0) -> bool:
    return text_claims.found(
        schema.Text(gold, k),
        views.html("<table><tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr></table>"),
    )[0]


def _grid(gold: str, rows: list[list[str]], k: int) -> bool:
    page = (
        "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"
    )
    return text_claims.found(schema.Text(gold, k), views.html(page))[0]


def _p(gold: str, page: str, k: int) -> bool:
    return text_claims.found(schema.Text(gold, k), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "gold, text, ok",
    [
        ("12kg", "12 kg", False),
        ("12 kg", "12kg", False),
        ("5%", "5 %", True),
        ("5cats", "5 cats", False),
        ("12foo", "12 foo", False),
        ("T3", "T 3", False),
    ],
)
def test_a_whole_cell_space_is_free_only_next_to_a_listed_unit(gold, text, ok):
    assert _cell(gold, text) is ok


@pytest.mark.parametrize(
    "gold, cells",
    [("pay 10 now", ("pay 10", "now")), ("pay 10 now", ("pay", "10 now"))],
)
def test_a_window_crosses_adjacent_cells_of_a_row(gold, cells):
    assert all(_row(gold, *cells, k=k) for k in (0, 1, 2))


@pytest.mark.parametrize(
    "gold, rows",
    [("pay 10 now", [["pay 10"], ["now"]]), ("a b c d", [["a b"], ["c d"]])],
)
def test_a_window_never_crosses_rows(gold, rows):
    assert not any(_grid(gold, rows, k) for k in (0, 1, 2))


@pytest.mark.parametrize("k", [0, 1, 2, 3, 4, 5])
@pytest.mark.parametrize(
    "gold, rows, alone",
    [
        ("pay 10 now", [["pay 10"], ["now"]], "pay 10"),
        ("pay 10 now", [["pay 10"], ["zz"]], "pay 10"),
        ("a b c d", [["a b"], ["c d"]], "a b"),
        ("pay 10 now", [["pay 1", "0 now"]], "pay 1"),
    ],
)
def test_a_window_crosses_neither_a_cell_nor_a_row(gold, rows, alone, k):
    best = max((_p(gold, c, k) for r in rows for c in r), default=False)
    assert _grid(gold, rows, k) == best, (gold, rows, k)


def test_a_table_cell_is_matched_by_one_of_its_paragraphs():
    html_page = "<table><tr><td><p>2024</p><p>2025</p></td><td>1,240</td></tr></table>"
    page = views.html(html_page)
    assert table_cells.table_cell(table_cells.TableCell("2024", {"right": "1,240"}, 0), page)[0]
    assert not table_cells.table_cell(table_cells.TableCell("2026", {"right": "1,240"}, 0), page)[0]
