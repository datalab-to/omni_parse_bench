"""1117 (6) on combined 1bc3384: a cell that holds MathML (`<math>\\pm</math>`) beside a `<br/>` is read
through the same math/symbol reading as without the `<br/>`: 'A mean ± SD' is found in `<td>A<br/>mean
<math>\\pm</math> SD</td>`. space_charged."""

import pytest

from omni_parse_bench import switches, views
from omni_parse_bench.scorers.unit_tests import runners as R


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def found(cell, td):
    page = f"<table><tr><td>H</td><td>L</td></tr><tr><td>{td}</td><td>9</td></tr></table>"
    return R.table_cell(R.TableCell(cell, {}, 0), views.html(page))[0]


@pytest.mark.parametrize(
    "td",
    [
        "A<br/>mean <math>\\pm</math> SD",
        "A mean <math>\\pm</math> SD",
        "A<br/>mean ± SD",
        "A<br/>mean $\\pm$ SD",
    ],
)
def test_a_cell_with_mathml_and_a_break_is_read_like_one_without(td):
    assert found("A mean ± SD", td)
