"""c3.4-I revised (1117): with `sup_exponent` on, a raised digit right after a number reads SET APART from it.

Hunter's M126 (metamorphic/test_fold_steps_and_table_rules.py) is the law: `1,240¹` = `1,240 1`, both ways,
gold `1,240` passes `1,240¹` and `1,240<sup>1</sup>`, the digits glued (`1,2401`) never; a gold written with
an explicit exponent (`5^1`, `5e1`) keeps the exponent reading, so a page `5<sup>2</sup>` fails it. A
leftover digit costs: gold `10 cells` on `10<sup>5</sup> cells` still fails, and so does gold `1.57
(0.83-2.98)` on `1.57<sup>2</sup> (...)`. Agent-written tests restated under it:
tests/test_chain.py::test_quantities_are_atomic (rows `10`/`4.2` on a raised digit, True)."""
from __future__ import annotations

import pytest

from omni_parse_bench import switches, views
from omni_parse_bench.scorers.unit_tests import runners as R


@pytest.fixture(autouse=True)
def all_rules():
    with switches.using(**{name: True for name in switches.SWITCHES}):
        yield


def text(gold: str, page: str) -> bool:
    return R.present(R.Present(R.Text(gold, 0)), views.html(page))[0]


def number(gold: str, page: str) -> bool:
    return R.present(R.Present(R.Number(gold)), views.html(page))[0]


FIGURES = ["5", "1,240", "3.14", "7.5"]
GLYPH = "⁰¹²³⁴⁵⁶⁷⁸⁹"


@pytest.mark.parametrize("figure", FIGURES)
@pytest.mark.parametrize("d", "0123456789")
def test_a_raised_digit_after_a_number_is_set_apart_from_it(figure, d):
    """c3.4-I revised: glyph and `<sup>` forms read as `n d`, in both directions; the glued digits never."""
    for page in (f"<p>{figure}{GLYPH[int(d)]}</p>", f"<p>{figure}<sup>{d}</sup></p>"):
        assert text(figure, page) and number(figure, page)
        assert text(f"{figure} {d}", page)
        assert text(f"{figure}{GLYPH[int(d)]}", page)
        assert not text(f"{figure}{d}", page)
    for plain in (f"<p>{figure} {d}</p>",):
        assert text(f"{figure}{GLYPH[int(d)]}", plain)
    assert not text(f"{figure}{GLYPH[int(d)]}", f"<p>{figure}{d}</p>")


@pytest.mark.parametrize("figure", ["5", "1,240"])
def test_a_plain_digit_after_a_number_is_another_number(figure):
    assert not text(figure, f"<p>Total {figure}1</p>")
    assert not number(figure, f"<p>Total {figure}1</p>")


@pytest.mark.parametrize("figure", ["5", "1,240"])
def test_a_gold_with_a_written_exponent_keeps_the_exponent_reading(figure):
    """c3.4-I revised: gold `5^1` / `5e1` on a page `5<sup>2</sup>` fails."""
    page = f"<p>{figure}<sup>2</sup></p>"
    assert not text(f"{figure}^1", page)
    assert not text(f"{figure}e1", page)
    assert not number(f"{figure}e1", page)


def test_a_raised_digit_left_over_in_the_window_costs():
    """c3.4-I revised: the set-apart digit is a digit of the page, so it is not free inside a gold that goes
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


def test_with_sup_exponent_off_the_reading_is_the_old_one():
    with switches.using(sup_exponent=False):
        assert text("5", "<p>5<sup>1</sup></p>")
