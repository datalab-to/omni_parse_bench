"""Sibling `<math>` elements inside HTML table cells."""

from omni_parse_bench import score
from omni_parse_bench.scorers.unit_tests import tests as gold


def _mathml_tex(body: str) -> str:
    return f'<math><annotation encoding="application/x-tex">{body}</annotation></math>'


def test_table_cell_passes_on_cell_with_several_math_siblings() -> None:
    page = (
        f"<table><tr><td>a {_mathml_tex('x')} b {_mathml_tex('y')} c {_mathml_tex('z')}</td>"
        "<td>d</td></tr></table>"
    )
    tests = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "table_cell",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {
                        "cell": {"text": "a $x$ b $y$ c $z$", "max_diffs": 0},
                        "right": {"text": "d", "max_diffs": 0},
                    },
                    "settings": {},
                }
            ]
        },
    )
    res = score({"html": page}, tests)[0]
    assert res.result == "pass", res
