"""08:00 B (Hunter) + 08:10 rulings: a present or order window may run across adjacent cells of ONE table row,
the seam read as one blank (an empty cell between is one more blank). It never crosses rows and never skips a
cell; no token or Number forms across a seam; table_cell is unchanged."""

import html


from omni_parse_bench import chain


def table(*rows: list[str]) -> str:
    return (
        "<table>" + "".join(
            "<tr>" + "".join(f"<td>{html.escape(c, quote=False)}</td>" for c in r) + "</tr>" for r in rows
        ) + "</table>"
    )


def least(gold: str, page: str, point: str = "Words", top: int = 4):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(page)
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


def test_a_window_runs_across_adjacent_cells_of_a_row_with_the_seam_a_blank():
    assert least("Total 40", table(["Total", "40"])) == 0
    assert least("Total40", table(["Total", "40"])) == 1
    assert least("Net Total 40 kg", table(["Net", "Total", "40 kg"])) == 0


def test_a_window_never_crosses_rows_nor_skips_a_cell():
    assert least("Total 40", table(["a", "Total"], ["40", "b"])) is None
    assert least("Total 40", table(["Total", "xyz", "40"]), top=1) is None


def test_an_empty_cell_is_one_more_blank_priced_by_sp():
    assert least("Total 40", table(["Total", "", "40"]), "Text") == 1
    assert least("Total 40", table(["Total", "", "40"]), "Words") == 1
    assert least("Total 40", table(["Total", "", "40"]), "Text", 0) is None


def test_no_number_forms_across_a_seam():
    assert least("1 000", table(["1", "000"])) is None
    assert least("1000", table(["1", "000"])) is None
    assert least("3.5", table(["3.", "5"])) is None
    assert least("20 23", table(["20", "23"])) == 0




def test_a_colspan_cell_is_one_cell_so_the_seam_after_it_is_one_blank():
    """1117 12:00 fix list (1): 'Part B Totals' across `<td colspan=2>Part B</td><td>Totals</td>` passes as it
    does without the colspan; an empty cell between still adds a blank."""
    spanning = "<table><tr><td colspan=2>Part B</td><td>Totals</td></tr></table>"
    assert least("Part B Totals", spanning) == 0
    assert least("Part B Totals", spanning, "Cased", 0) == 0
    assert least(
        "Part B Totals", "<table><tr><td>Part B</td><td></td><td>Totals</td></tr></table>", "Cased", 0,
    ) is None
    assert least(
        "Part B Totals", "<table><tr><td colspan=3>Part B</td><td>Totals</td></tr></table>", "Cased", 0,
    ) == 0
