# ruff: noqa: E501
"""Gate 1, row C10 (ruling): the spacing of a sign is free at Cased and Words in both directions (`net −5` = `net − 5`),
a sign added, dropped or changed fails at any budget, and ambiguous dashes (ranges, list hyphens, a spaced hyphen
after a value) are recorded, not assumed to be signs: for them only the old guarantee is asserted (a spaced dash
costs at most one edit, never a digit). Legacy: tests/test_number_guard.py (`test_a_minus_is_kept_whatever_the_spacing`,
`test_spacing_around_a_unit_exponent_or_a_plus_minus_between_values_is_free`,
`test_a_spaced_minus_on_the_page_is_the_golds_minus`, `test_a_time_range_with_a_spaced_hyphen_is_the_golds_hyphen`)."""
import pytest

from metamorphic.gate1 import at, order, para, present

pytestmark = pytest.mark.row("C10")

SIGNED = [("net −5 total", "net − 5 total"), ("−0.756", "− 0.756"), ("x = −5", "x = − 5"), ("(−5) net", "(− 5) net"),
          ("− 0.756", "-0.756"), ("−$5.5 total", "− $5.5 total"), ("loss −5%", "loss − 5%"),
          ("周环变化 -0.1% 较", "周环变化-0.1% 较"), ("周环变化-0.1% 较", "周环变化 -0.1% 较")]
UNIT_EXPONENT = [("mM kg-1 24 h-1", "mM kg -1 24 h -1"), ("0.010 mol·kg-1 的", "0.010 mol·kg -1 的"), ("conc 0.100 mol·dm -3 here", "conc 0.100 mol·dm-3 here"),
                 ("dm -3", "dm-3"), ("dm-3", "dm -3")]


@pytest.mark.parametrize("gold, out", SIGNED + [(o, g) for g, o in SIGNED] + UNIT_EXPONENT)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_C10_the_spacing_of_a_sign_is_free_both_ways(gold, out, point):
    assert at(gold, para(out), point)


@pytest.mark.parametrize("gold, out", SIGNED + [(o, g) for g, o in SIGNED] + UNIT_EXPONENT)
def test_gate1_C10_present_and_order(gold, out):
    assert present(gold, para(out))
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}")
    assert order(gold, "omega", f"{para(out)}<p>omega</p>")


@pytest.mark.parametrize("gold, out", [
    ("net −5 total", "net 5 total"), ("net 5 total", "net −5 total"), ("net −5 total", "net + 5 total"), ("net −5 total", "net − 6 total"),
    ("net −5 total", "net +5 total"), ("x = −5", "x = 5"), ("x = −5", "x = + 5"), ("x = 5", "x = − 5"), ("(− 5) net", "(5) net"),
    ("− 0.756", "0.756"), ("0.756", "− 0.756"), ("−$5.5 total", "$5.5 total"), ("周环变化 -0.1% 较", "周环变化 0.1% 较"),
    ("周环变化 0.1% 较", "周环变化-0.1% 较"), ("mM kg-1", "mM kg 1"), ("mM kg-1", "mM kg+1"), ("mM kg-1", "mM kg -2"), ("mol·dm -3", "mol·dm 3"),
])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C10_guard_a_sign_added_dropped_or_changed_fails_at_any_budget(gold, out, k):
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


@pytest.mark.parametrize("gold, out", [("shall hold 6% ± 2% here", "shall hold 6% ±2% here"), ("a 0.2 ± 0.1 b", "a 0.2 ±0.1 b"),
                                       ("12.20 -13.20 here", "12.20 - 13.20 here"), ("12.20 -13.20 Discussion", "12.20 - 13.20 discussion")])
def test_gate1_C10_ambiguous_dashes_cost_at_most_one_edit(gold, out):
    # ranges and a ± between values are not assumed to be signs: the old guarantee is one edit at most
    assert present(gold, para(out), 1)


@pytest.mark.parametrize("gold, out", [("12.20 -13.20 here", "12.20 -14.20 here"), ("12.20 -13.20 here", "12.20 13.20 here"), ("a 0.2 ± 0.1 b", "a 0.2 ± 0.2 b"),
                                       ("at 5 -3 here", "at 5 3 here")])
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_C10_guard_a_lost_dash_or_changed_digit_of_a_range_fails(gold, out, k):
    assert not present(gold, para(out), k)


def test_gate1_C10_a_list_marker_before_a_number_is_no_sign():
    assert present("12", para("- 12")) and present("12", "<ul><li>12</li></ul>")


@pytest.mark.parametrize("gold, out", [
    ("net -5", "net - 5"), ("net - 5", "net -5"), ("net -5 total", "net - 5 total"), ("12.20 - 13.20 here", "12.20 -13.20 here"),
    ("net 100 - 20 = 80", "net 100 -20 = 80"), ("12.20 - 13.20", "12.20 -13.20"),
])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C10_R6_an_ascii_hyphen_spaced_on_both_sides_is_a_dash_and_a_glued_one_a_sign(gold, out, k):
    # ruling R6: spacing a hyphen changes its role, so it fails at any budget (tightening a range gains a sign)
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)
