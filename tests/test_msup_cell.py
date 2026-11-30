"""1117 10:30 (d): a table cell reads a MathML <msup> through the same math reading as `present`: `x²`, `$x^2$` and the `<math><msup>` cell are one form."""

import pytest

from omni_parse_bench import switches, views
from omni_parse_bench.scorers.unit_tests import runners as R

MSUP = "<math><msup><mi>x</mi><mn>2</mn></msup></math>"


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


@pytest.mark.parametrize("gold", ["x²", "$x^2$"])
def test_a_msup_cell_equals_the_glyph_and_the_tex_gold(gold):
    cell = views.html(f"<table><tr><td>{MSUP}</td><td>7</td></tr></table>")
    assert R.table_cell(R.TableCell("7", {"left": gold}, 0), cell)[0]
    assert R.present(R.Present(R.Text(gold, 0)), views.html(f"<p>{MSUP}</p>"))[0]


@pytest.mark.parametrize("cell_text", ["x²", "x<sup>2</sup>", "$x^2$", MSUP])
def test_every_form_of_the_exponent_matches_every_other_in_a_cell(cell_text):
    cell = views.html(f"<table><tr><td>{cell_text}</td><td>7</td></tr></table>")
    assert R.table_cell(R.TableCell("7", {"left": "x²"}, 0), cell)[0]
