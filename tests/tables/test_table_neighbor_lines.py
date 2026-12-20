"""table_cell neighbors (`up`, `down`, `left`, `right`) match by one of their lines (`<br>`), as the cell
does."""

import pytest

from omni_parse_bench import score
from omni_parse_bench.scorers.unit_tests import tests as gold

ZERO_BUDGET = 0
EMPTY, END = {"empty": True}, {"edge": True}


def verdict(cell: str, page_html: str, **sides) -> bool:
    args = {
        "cell": {"text": cell, "max_diffs": ZERO_BUDGET},
        **{
            k: ({"text": v, "max_diffs": ZERO_BUDGET} if isinstance(v, str) else v)
            for k, v in sides.items()
        },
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
    return score({"html": page_html}, tests)[0].result == "pass"


def table(*rows: str) -> str:
    return "<table>" + "".join(f"<tr>{r}</tr>" for r in rows) + "</table>"


SPLIT = table(
    "<td>TA=25°C</td><td rowspan=2>IR</td><td>5</td><td>µA</td>",
    "<td>TA=125°C</td><td>50</td><td>µA</td>",
)
STACKED = table("<td>TA=25°C<br>TA=125°C</td><td>IR</td><td>5<br>50</td><td>µA</td>")
SPACED = table("<td>TA=25°C TA=125°C</td><td>IR</td><td>5 50</td><td>µA</td>")

SPLIT_COL = table("<td>5</td>", "<td>50</td>", "<td>1.8</td>", "<td>6</td>", "<td>7</td>")
STACKED_COL = table("<td>5<br>50</td>", "<td>1.8</td>", "<td>6<br>7</td>")
SPACED_COL = table("<td>5 50</td>", "<td>1.8</td>", "<td>6 7</td>")

MERGED = table("<td>A<br>B</td><td>5<br>50</td>")
UNEQUAL_LINES = table("<td>A<br>B</td><td>5<br>50<br>7</td>")
SINGLE_NEIGHBOUR = table("<td>A<br>B</td><td>5</td>")
WHOLE_CELL = table("<td>A B</td><td>5<br>50</td>")
VERTICAL_ABOVE = table("<td>5<br>50</td>", "<td>A<br>B</td>")
VERTICAL_BELOW = table("<td>A<br>B</td>", "<td>5<br>50</td>")


@pytest.mark.parametrize(
    "cell, page_html, sides, want",
    [
        pytest.param("IR", SPLIT, {"left": "TA=125°C", "right": "5"}, True, id="split-ir"),
        pytest.param("IR", STACKED, {"left": "TA=125°C", "right": "5"}, True, id="stacked-ir"),
        pytest.param("µA", SPLIT, {"left": "5"}, True, id="split-ua"),
        pytest.param("µA", STACKED, {"left": "5"}, True, id="stacked-ua"),
        pytest.param("1.8", SPLIT_COL, {"up": "50", "down": "6"}, True, id="split-col-up-down"),
        pytest.param("1.8", STACKED_COL, {"up": "50", "down": "6"}, True, id="stacked-col-touching-lines"),
        pytest.param("1.8", STACKED_COL, {"up": "5"}, False, id="stacked-col-non-touching-up"),
        pytest.param("1.8", STACKED_COL, {"down": "7"}, False, id="stacked-col-non-touching-down"),
        pytest.param("IR", SPACED, {"left": "TA=125°C", "right": "5"}, False, id="spaced-ir-fails"),
        pytest.param("µA", SPACED, {"left": "5"}, False, id="spaced-ua-fails"),
        pytest.param("1.8", SPACED_COL, {"up": "50", "down": "6"}, False, id="spaced-col-fails"),
    ],
)
def test_neighbour_line_split_stacked_and_spaced(cell, page_html, sides, want):
    assert verdict(cell, page_html, **sides) is want


@pytest.mark.parametrize(
    "cell, page_html, sides, want",
    [
        pytest.param(
            "x", table("<td>5 mA<br>50 mA</td><td>x</td>"), {"left": "5"}, False, id="partial-line-fails"
        ),
        pytest.param(
            "x", table("<td>5 mA<br>50 mA</td><td>x</td>"), {"left": "5 mA"}, True, id="full-line-passes"
        ),
        pytest.param("x", table("<td>50<br>5</td><td>x</td>"), {"left": "5"}, True, id="exact-number-5"),
        pytest.param("x", table("<td>50<br>5</td><td>x</td>"), {"left": "50"}, True, id="exact-number-50"),
        pytest.param("x", table("<td>50<br>5</td><td>x</td>"), {"left": "55"}, False, id="wrong-number-55"),
        pytest.param(
            "x", table("<td>50<br>5.0</td><td>x</td>"), {"left": "5"}, False, id="decimal-5.0-not-5"
        ),
        pytest.param("x", table("<td>50<br>500</td><td>x</td>"), {"left": "5"}, False, id="500-not-5"),
        pytest.param(
            "x", table("<td>5<br>50</td><td>x</td>"), {"left": "5 50"}, True, id="whole-cell-still-matches"
        ),
        pytest.param(
            "7",
            table("<th>Value<br>(mg)</th>", "<td>7</td>"),
            {"top_heading": "Value"},
            False,
            id="heading-partial-fails",
        ),
        pytest.param(
            "7",
            table("<th>Value<br>(mg)</th>", "<td>7</td>"),
            {"top_heading": "Value (mg)"},
            True,
            id="heading-whole-passes",
        ),
        pytest.param(
            "x", table("<td>5<br>50</td><td>x</td>"), {"left": EMPTY}, False, id="lined-neighbour-not-empty"
        ),
        pytest.param(
            "x", table("<td>x</td>", "<td>5<br>50</td>"), {"down": END}, False, id="lined-cell-below-not-end"
        ),
        pytest.param("x", table("<td></td><td>x</td>"), {"left": EMPTY}, True, id="empty-left-passes"),
        pytest.param("x", table("<td>x</td><td></td>"), {"right": EMPTY}, True, id="empty-right-passes"),
        pytest.param("x", table("<td>x</td>"), {"down": END}, True, id="end-down-passes"),
        pytest.param(
            "B",
            table("<td>A<br>B</td><td>5<br><br>50</td>"),
            {"right": "50"},
            True,
            id="blank-line-omitted-right",
        ),
        pytest.param(
            "A",
            table("<td>A<br><br>B</td><td>5<br>50</td>"),
            {"right": "5"},
            True,
            id="blank-line-omitted-left",
        ),
    ],
)
def test_neighbour_line_exactness_headings_and_boundaries(cell, page_html, sides, want):
    assert verdict(cell, page_html, **sides) is want


@pytest.mark.parametrize(
    "cell, page_html, sides, want",
    [
        pytest.param("A", MERGED, {"right": "5"}, True, id="aligned-first-line"),
        pytest.param("B", MERGED, {"right": "50"}, True, id="aligned-second-line"),
        pytest.param("A", MERGED, {"right": "50"}, False, id="misaligned-first-to-second"),
        pytest.param("B", MERGED, {"right": "5"}, False, id="misaligned-second-to-first"),
        pytest.param("B", UNEQUAL_LINES, {"right": "50"}, False, id="unequal-len-later-line-50-fails"),
        pytest.param("B", UNEQUAL_LINES, {"right": "5"}, False, id="unequal-len-later-line-5-fails"),
        pytest.param("A", UNEQUAL_LINES, {"right": "5"}, True, id="unequal-len-first-line-passes"),
        pytest.param("A", UNEQUAL_LINES, {"right": "50"}, False, id="unequal-len-first-line-wrong-right"),
        pytest.param("A", SINGLE_NEIGHBOUR, {"right": "5"}, True, id="single-line-neighbour-first"),
        pytest.param("B", SINGLE_NEIGHBOUR, {"right": "5"}, True, id="single-line-neighbour-second"),
        pytest.param("A B", WHOLE_CELL, {"right": "50"}, True, id="whole-cell-matches-second-line"),
        pytest.param("A B", WHOLE_CELL, {"right": "5"}, True, id="whole-cell-matches-first-line"),
        pytest.param("A", VERTICAL_ABOVE, {"up": "50"}, True, id="vertical-above-touching-line"),
        pytest.param("A", VERTICAL_ABOVE, {"up": "5"}, False, id="vertical-above-non-touching"),
        pytest.param("B", VERTICAL_ABOVE, {"up": "50"}, False, id="vertical-above-lower-cell-line"),
        pytest.param("B", VERTICAL_BELOW, {"down": "5"}, True, id="vertical-below-touching-line"),
        pytest.param("B", VERTICAL_BELOW, {"down": "50"}, False, id="vertical-below-non-touching"),
        pytest.param("A", VERTICAL_BELOW, {"down": "5"}, False, id="vertical-below-upper-cell-line"),
    ],
)
def test_multi_line_cell_neighbour_alignment(cell, page_html, sides, want):
    assert verdict(cell, page_html, **sides) is want
