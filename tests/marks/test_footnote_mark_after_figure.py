# ruff: noqa: E501
"""With `sup_exponent` on, a raised digit right after a number reads SET APART from it.

The metamorphic test (metamorphic/test_fold_steps_and_table_rules.py) is the law:
`1,240¹` = `1,240 1`, both ways,
gold `1,240` passes `1,240¹` and `1,240<sup>1</sup>`, the digits glued (`1,2401`) never; a gold written with
an explicit exponent (`5^1`, `5e1`) keeps the exponent reading, so a page `5<sup>2</sup>` fails it. A
leftover digit costs: gold `10 cells` on `10<sup>5</sup> cells` still fails, and so does gold `1.57
(0.83-2.98)` on `1.57<sup>2</sup> (...)`. Agent-written tests restated under it:
tests/chain/test_chain.py::test_quantities_are_atomic (rows `10`/`4.2` on a raised digit, True)."""
from __future__ import annotations

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R


from omni_parse_bench.scorers.unit_tests import text_claims
def text(gold: str, page: str) -> bool:
    return R.present(text_claims.Present(text_claims.Text(gold, 0)), views.html(page))[0]


def number(gold: str, page: str) -> bool:
    return R.present(text_claims.Present(text_claims.Number(gold)), views.html(page))[0]


FIGURES = ["5", "1,240", "3.14", "7.5"]
GLYPH = "⁰¹²³⁴⁵⁶⁷⁸⁹"


@pytest.mark.parametrize("figure", FIGURES)
@pytest.mark.parametrize("d", "0123456789")
def test_a_raised_digit_after_a_number_is_set_apart_from_it(figure, d):
    """glyph and `<sup>` forms read as `n d`, in both directions; the glued digits never."""
    # superseded by Hunter's 2026-12-02 Option 1 (a raised digit is the plain digit at Cased/Words): the glued digits
    # never read the raised page (`5` + `¹` != `51`) -> they do for a plain digit run (`51`); a grouped or decimal
    # figure (`1,240`, `3.14`, `7.5`) is still kept apart from the mark by the code (reported, not in the stated law)
    glued = figure.isdigit()
    for page in (f"<p>{figure}{GLYPH[int(d)]}</p>", f"<p>{figure}<sup>{d}</sup></p>"):
        assert text(figure, page) and number(figure, page)
        assert text(f"{figure} {d}", page)
        assert text(f"{figure}{GLYPH[int(d)]}", page)
        assert text(f"{figure}{d}", page) is glued
    for plain in (f"<p>{figure} {d}</p>",):
        assert text(f"{figure}{GLYPH[int(d)]}", plain)
    assert text(f"{figure}{GLYPH[int(d)]}", f"<p>{figure}{d}</p>") is glued


@pytest.mark.parametrize("figure", ["5", "1,240"])
def test_a_plain_digit_after_a_number_is_another_number(figure):
    assert not text(figure, f"<p>Total {figure}1</p>")
    assert not number(figure, f"<p>Total {figure}1</p>")


@pytest.mark.parametrize("figure", ["5", "1,240"])
def test_a_gold_with_a_written_exponent_keeps_the_exponent_reading(figure):
    """gold `5^1` / `5e1` on a page `5<sup>2</sup>` fails."""
    page = f"<p>{figure}<sup>2</sup></p>"
    assert not text(f"{figure}^1", page)
    assert not text(f"{figure}e1", page)
    assert not number(f"{figure}e1", page)


def test_a_raised_digit_left_over_in_the_window_costs():
    """the set-apart digit is a digit of the page, so it is not free inside a gold that goes
    on."""
    assert not text("10 cells", "<p>10<sup>5</sup> cells</p>")
    assert not text("10 cells", "<p>10<b></b><sup>5</sup> cells</p>")
    assert not text("Sum 1,240 units", "<p>Sum 1,240<sup>1</sup> units</p>")
    assert not text("1.57 (0.83–2.98)", "<p>1.57<sup>2</sup> (0.83–2.98)</p>")
    assert text("Sum 1,240 1 units", "<p>Sum 1,240<sup>1</sup> units</p>")


def test_a_gold_raised_digit_meets_the_same_raised_digit_only():
    assert text("10²", "<p>10<sup>2</sup></p>")
    assert not text("10²", "<p>10<sup>3</sup></p>")


def test_a_unit_exponent_is_not_a_digit_after_a_number():
    assert text("5 m²", "<p>5 m<sup>2</sup></p>")
    assert not text("5 m²", "<p>5 m<sup>3</sup></p>")


