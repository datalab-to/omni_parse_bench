"""A present or order window may run across adjacent cells of ONE table row,
the seam read as one blank (an empty cell between is one more blank). It never crosses rows and never skips a
cell; no token or Number forms across a seam; table_cell is unchanged."""

import html


from omni_parse_bench import chain
from omni_parse_bench.scorers.unit_tests.text_claims import claim_rules


def table(*rows: list[str]) -> str:
    return (
        "<table>"
        + "".join(
            "<tr>" + "".join(f"<td>{html.escape(c, quote=False)}</td>" for c in r) + "</tr>" for r in rows
        )
        + "</table>"
    )


def least(gold: str, page: str, point: str = "Words", top: int = 4, number: bool = False):
    """The fewest edits at which the gold, as a Text claim (as a Number claim with `number`), is found."""
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(page)
    rules = claim_rules(gold, number)
    return next((k for k in range(top + 1) if chain.match(g, o, point, k, rules=rules)), None)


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
    # a Number claim, and a gold grouped by a no-break or thin space, is not found across a seam
    assert least("1 000", table(["1", "000"]), number=True) is None
    assert least("1\u00a0000", table(["1", "000"])) is None
    assert least("1\u2009000", table(["1", "000"])) is None
    assert least("1000", table(["1", "000"])) is None
    assert least("3.5", table(["3.", "5"])) is None
    assert least("20 23", table(["20", "23"])) == 0


def test_a_text_claims_ascii_space_between_digits_never_groups_so_a_seam_is_its_blank():
    """O3 (an ASCII space never groups) and R2 item 6 (nothing binds across cells): the gold `123 456` is
    two words, and the page's cells `123` | `456` are two words with a blank between; it was refused
    only for being shaped like a thousands group (`1 000`), `12 34` passed. The Number pins above are
    unchanged."""
    assert least("123 456", table(["123", "456"])) == 0
    assert least("1 000", table(["1", "000"])) == 0
    assert least("VITAMIN B12 352 200-1100 pg/mL", table(["VITAMIN B12", "352", "200-1100 pg/mL"])) == 0
    assert least("12 34", table(["12", "34"])) == 0


def test_a_colspan_cell_is_one_cell_so_the_seam_after_it_is_one_blank():
    """'Part B Totals' across `<td colspan=2>Part B</td><td>Totals</td>` passes as it
    does without the colspan; an empty cell between still adds a blank."""
    spanning = "<table><tr><td colspan=2>Part B</td><td>Totals</td></tr></table>"
    assert least("Part B Totals", spanning) == 0
    assert least("Part B Totals", spanning, "Cased", 0) == 0
    assert (
        least(
            "Part B Totals",
            "<table><tr><td>Part B</td><td></td><td>Totals</td></tr></table>",
            "Cased",
            0,
        )
        is None
    )
    assert (
        least(
            "Part B Totals",
            "<table><tr><td colspan=3>Part B</td><td>Totals</td></tr></table>",
            "Cased",
            0,
        )
        == 0
    )
