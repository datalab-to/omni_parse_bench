"""A math span with a minus sign or a unit exponent, and a raised digit that opens a text, meet the plain,
glyph and markup forms (regressions: the rewrite of a math span's signed exponent took any
signed number in a span, `$-70^{\\circ}F$`, `$[-100,-60,20]$`, for an exponent)."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_cells as TCm
from omni_parse_bench.scorers.unit_tests import tests as T
from omni_parse_bench.scorers.unit_tests import compare


def present(gold, html, k=0):
    t = T.test(
        "p",
        {
            "id": "x",
            "test_type": "present",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {"content": {"text": gold, "max_diffs": k}},
            "settings": {},
        },
    )
    return compare.score({"html": html}, [t])[0].result == "pass"


PAIRS = [
    ("-70°F", "$-70^{\\circ}F$"),
    ("5 kg⁻¹", "$5 kg^{-1}$"),
    ("0.010 mol·kg⁻¹", "$0.010 \\text{ mol}\\cdot\\text{kg}^{-1}$"),
    ("-3′", "$-3^{\\prime}$"),
    ("² Contact us", "$^{2}$ Contact us"),
    ("² Contact us", "<sup>2</sup> Contact us"),
    ("² Contact us", "² Contact us"),
    ("-70 °F", "$-70 ^{\\circ}F$"),
]


@pytest.mark.parametrize("gold,page", PAIRS)
@pytest.mark.parametrize("k", [0, 1])
def test_the_forms_meet(gold, page, k):
    assert present(gold, f"<p>{page}</p>", k)


@pytest.mark.parametrize("page", ["$[-100,-60,20]$", "$[-100, -60, 20]$", "[-100, -60, 20]"])
def test_a_list_of_signed_numbers_in_a_cell(page):
    v = views.html(f"<table><tr><th>A</th><th>B</th></tr><tr><td>{page}</td><td>7</td></tr></table>")
    assert TCm.table_cell(TCm.TableCell("[-100, -60, 20]", {"right": "7"}, 0), v)[0]


@pytest.mark.parametrize(
    "gold,page",
    [("-70°F", "$-60^{\\circ}F$"), ("5 kg⁻¹", "$5 kg^{-2}$"), ("² Contact us", "$^{3}$ Contact us")],
)
def test_a_different_value_is_not_found(gold, page):
    assert not present(gold, f"<p>{page}</p>")
