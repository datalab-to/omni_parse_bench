"""The seam of two adjacent table cells reads as one blank (docs/scoring/chain.md, `cell_windows`), and a
blank beside punctuation, a bracket or a symbol is free both ways (`space_charged_words`): a bracket, a
comma or a full stop that the page puts in the next cell costs no edit, while a seam between two letters or
digits still does."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, cells: list[str], k: int = 0) -> bool:
    page = "<table><tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr></table>"
    return R.present(TC.Present(TC.Text(gold, k)), views.html(page))[0]


@pytest.mark.parametrize(
    "gold,cells",
    [
        ("Total (40)", ["Total (40", ")"]),
        ("Total (x)", ["Total (x", ")"]),
        ("a (b) c", ["a (b", ") c"]),
        ("Total 40.", ["Total 40", "."]),
        ("a, b", ["a", ", b"]),
        ("a, b", ["a,", "b"]),
        ("M (SD)", ["M (SD", ")"]),
    ],
)
@pytest.mark.parametrize("k", [0, 1])
def test_a_cell_seam_beside_punctuation_is_free(gold, cells, k):
    assert present(gold, cells, k)


@pytest.mark.parametrize(
    "gold,cells",
    [
        ("Total 40", ["Total", "40"]),
        ("a b", ["a", "b"]),
    ],
)
def test_a_cell_seam_stands_for_one_blank(gold, cells):
    assert present(gold, cells, 0)


@pytest.mark.parametrize(
    "gold,cells",
    [
        ("TotalDue", ["Total", "Due"]),
        ("Total40", ["Total", "40"]),
    ],
)
def test_a_cell_seam_between_letters_or_digits_is_still_charged(gold, cells):
    assert not present(gold, cells, 0)
    assert present(gold, cells, 1)


def test_a_cell_seam_never_joins_two_rows():
    page = "<table><tr><td>Total (40</td></tr><tr><td>)</td></tr></table>"
    assert not R.present(TC.Present(TC.Text("Total (40) x", 1)), views.html(page))[0]
    page = "<table><tr><td>Total</td></tr><tr><td>40</td></tr></table>"
    assert not R.present(TC.Present(TC.Text("Total 40", 1)), views.html(page))[0]
