"""1117 10:30 (c): the command -> symbol resolution applies to the gold's math as to the page's, and the
blanks of a math span are free on both sides, so a TeX gold and a Unicode page (and the reverse) are equal at
every point, in `present` and in a table cell."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R


from omni_parse_bench.scorers.unit_tests import table_cells
from omni_parse_bench.scorers.unit_tests import text_claims
PAIRS = [
    ("$\\alpha + \\beta$", "α + β"),
    ("$\\leq 5$", "≤ 5"),
    ("α + β", "$\\alpha + \\beta$"),
    ("≤ 5", "$\\leq 5$"),
]


@pytest.mark.parametrize("gold, out", PAIRS)
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_tex_gold_and_a_unicode_page_are_equal_both_ways(gold, out, point):
    assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, 0)


@pytest.mark.parametrize("gold, out", PAIRS)
def test_present_and_cell_agree_on_math_symbols(gold, out):
    page = views.html(f"<p>{out}</p>")
    cell = views.html(f"<table><tr><td>{out}</td><td>7</td></tr></table>")
    assert R.present(text_claims.Present(text_claims.Text(gold, 0)), page)[0]
    assert table_cells.table_cell(table_cells.TableCell("7", {"left": gold}, 0), cell)[0]
