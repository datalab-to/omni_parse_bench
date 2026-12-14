"""Gate 1, rows C11 and C12 (kept here so the chain's rules have an independent test).
C11: gold `4.8` vs `(4.8%)` fails; `4.8` vs `(4.8)` passes; `4.8%` vs `(4.8%)` passes; no
accounting-negative inference
(`(4.8)` is not `-4.8`). C12: whole dates keep their separator: `12-05-2021` vs `12/05/2021`
fails at every budget."""

import pytest

from metamorphic.gate1 import at, order, para, present

pytestmark = pytest.mark.row("C11")


@pytest.mark.parametrize("gold, out", [("4.8", "(4.8)"), ("4.8%", "(4.8%)"), ("5.00", "5.00")])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_C11_the_same_quantity_in_brackets_passes(gold, out, point):
    assert at(gold, para(out), point)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("4.8%", "4.8"),
        ("4.8", "(−4.8)"),
        ("-4.8", "(4.8)"),
        ("(4.8)", "-4.8"),
        ("5%", "5‰"),
        ("rate 4.8 here", "rate (4.8%) here"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C11_R7_a_percent_unit_currency_or_sign_change_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


@pytest.mark.parametrize("gold, out", [("4.8", "(4.8%)"), ("4.8", "4.8%"), ("5.00", "$5.00")])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C11_R7_a_bare_gold_number_is_found_in_a_quantity_by_present_and_order(gold, out, k):
    # number_in_qty, M302 (was: fails at every budget)
    assert present(gold, para(out), k)
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


@pytest.mark.parametrize(
    "gold, out", [("4.8", "(4.9)"), ("4.8%", "(4.9%)"), ("(4.8)", "(4.9)"), ("4.8", "(48)")]
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C11_one_changed_digit_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("12-05-2021", "12/05/2021"),
        ("12/05/2021", "12-05-2021"),
        ("12-05-2021", "12.05.2021"),
        ("2021-05-12", "2021/05/12"),
    ],
)
@pytest.mark.row("C12")
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C12_a_date_keeps_its_separator_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


@pytest.mark.parametrize("gold", ["12-05-2021", "12/05/2021", "2021-05-12", "on 12-05-2021 here"])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
@pytest.mark.row("C12")
def test_gate1_C12_a_date_written_as_the_gold_passes(gold, point):
    assert at(gold, para(gold), point)
