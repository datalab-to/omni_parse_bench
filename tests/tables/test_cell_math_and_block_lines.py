"""table_cell reads a math span of a cell as it renders, and a block element (`<li>`, `<p>`, `<div>`) in a
cell makes a line as `<br>` does."""

import pytest

from omni_parse_bench import score
from omni_parse_bench.scorers.unit_tests import tests as gold


def verdict(cell: str, inner: str, **sides) -> bool:
    args = {
        "cell": {"text": cell, "max_diffs": 0},
        **{k: ({"text": v, "max_diffs": 0} if isinstance(v, str) else v) for k, v in sides.items()},
    }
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
                    "args": args,
                    "settings": {},
                }
            ]
        },
    )
    html = f"<table><tr><td>{inner}</td><td>x</td></tr></table>"
    return score({"html": html}, tests)[0].result == "pass"


@pytest.mark.parametrize(
    "want,inner",
    [
        ("Y = 0.26x + 84.30", "$Y = 0.26x + 84.30$"),
        ("90.8 ± 2.0 (86.3–93.7)", r"$$9 0 . 8 \pm 2 . 0 \left( 8 6 . 3 - 9 3 . 7 \right)$$"),
        ("90.8", "$9 0 . 8$"),
        ("90.8", "90.8"),
    ],
)
def test_a_math_span_is_read_as_it_renders(want, inner):
    assert verdict(want, inner)


@pytest.mark.parametrize(
    "want,inner",
    [
        ("90.8", "$9 1 . 8$"),
        ("90.8", "$90.9$"),
        ("Y = 0.26x + 84.30", "$Y = 0.27x + 84.30$"),
        ("5", "$10^5$"),
    ],
)
def test_a_math_span_with_another_value_fails(want, inner):
    assert not verdict(want, inner)


LIST = "<ul><li>Medical assistant (7)</li><li>Medical technician (1)</li></ul>"


@pytest.mark.parametrize(
    "inner",
    [
        "Medical assistant (7)<br>Medical technician (1)",
        LIST,
        "<p>Medical assistant (7)</p><p>Medical technician (1)</p>",
        "<div>Medical assistant (7)</div><div>Medical technician (1)</div>",
    ],
)
def test_a_line_of_a_cell_matches_whatever_makes_the_lines(inner):
    assert verdict("Medical assistant (7)", inner)
    assert verdict("Medical technician (1)", inner)


@pytest.mark.parametrize("inner", [LIST, "Medical assistant (7)<br>Medical technician (1)"])
def test_a_text_that_is_no_line_still_fails(inner):
    assert not verdict("Medical (7)", inner)
    assert not verdict("Medical assistant (1)", inner)


def test_the_whole_cell_still_matches():
    assert verdict("Medical assistant (7) Medical technician (1)", LIST)


def test_a_neighbour_matches_by_one_of_its_block_lines():
    html = "<table><tr><td>A</td><td><ul><li>5</li><li>50</li></ul></td></tr></table>"
    for br in (False, True):
        page = html.replace("<ul><li>5</li><li>50</li></ul>", "5<br>50") if br else html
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
                            "cell": {"text": "A", "max_diffs": 0},
                            "right": {"text": "50", "max_diffs": 0},
                        },
                        "settings": {},
                    }
                ]
            },
        )
        assert score({"html": page}, tests)[0].result == "pass"
