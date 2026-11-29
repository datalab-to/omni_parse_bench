# ruff: noqa: E501
"""Gate 1, row C10, realigned to the signed quantity spec v1 (U2): a dash with whitespace on both sides is never a sign and a
glued sign is, so `net −5` and `net − 5` differ at every point and budget (C10's old spaced-sign equivalence is superseded);
a sign added, dropped or changed fails at any budget. The Han-adjacent and unit-exponent spacing pairs the old file held
as "free" are NOT asserted either way: the spec does not settle them (sent to 1127-terra-formal-core-critic)."""
import pytest

from metamorphic.gate1 import at, order, para, present

pytestmark = pytest.mark.row("C10")

SIGNED = [("net −5 total", "net − 5 total"), ("−0.756", "− 0.756"), ("x = −5", "x = − 5"), ("(−5) net", "(− 5) net"),
          ("− 0.756", "-0.756"), ("−$5.5 total", "− $5.5 total"), ("loss −5%", "loss − 5%"), ("net -5", "net - 5"),
          ("shall hold 6% ± 2% here", "shall hold 6% ±2% here"), ("a 0.2 ± 0.1 b", "a 0.2 ±0.1 b"),
          ("12.20 -13.20 here", "12.20 - 13.20 here")]


@pytest.mark.parametrize("gold, out", SIGNED + [(o, g) for g, o in SIGNED])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C10_U2_a_spaced_dash_and_a_glued_sign_differ_at_every_point_and_budget(gold, out, point, k):
    assert not at(gold, para(out), point, k)


@pytest.mark.parametrize("gold, out", SIGNED + [(o, g) for g, o in SIGNED])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C10_U2_present_and_order_agree(gold, out, k):
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


@pytest.mark.parametrize("page", ["net −5 total", "net −5 total"])
def test_gate1_C10_U2_guard_the_glued_sign_as_written_passes(page):
    assert present("net −5 total", para(page)) and at("net −5 total", para(page), "text")


@pytest.mark.parametrize("gold, out", [("0.756", "− 0.756")])
def test_gate1_C10_U2_a_bare_number_alone_is_found_after_a_spaced_dash(gold, out):
    # the dash is whitespace-surrounded, so the number after it carries no sign (U2): a bare claim finds it
    assert present(gold, para(out))


@pytest.mark.parametrize("gold, out", [("net 5", "net − 5"), ("x = 5", "x = − 5"), ("net 5 total", "net - 5 total")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_C10_D25_a_spaced_dash_between_gold_neighbours_is_an_inserted_token_of_two_edits(gold, out, point):
    # spec v1.5 D25: the dash and its space are two edits: fail at k0 and k1, pass at k>=2
    assert not at(gold, para(out), point, 0)
    if point == "words":   # a Cased claim runs at budget 0 only
        assert not at(gold, para(out), point, 1) and at(gold, para(out), point, 2) and at(gold, para(out), point, 3)


@pytest.mark.parametrize("gold, out", [("周环变化 -0.1% 较", "周环变化-0.1% 较"), ("周环变化-0.1% 较", "周环变化 -0.1% 较"), ("较-3", "较 -3")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_C10_D8_a_dash_after_a_han_letter_is_a_sign_so_its_spacing_is_free(gold, out, point):
    # spec v1.5 D8: in unspaced scripts a dash glued before a number after a letter of that script is a Sign
    assert at(gold, para(out), point, 0)


@pytest.mark.parametrize("gold, out", [("周环变化-0.1% 较", "周环变化 0.1% 较"), ("较-3", "较3"), ("较-3", "较-4")])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C10_D8_guard_a_dropped_or_changed_han_sign_fails_at_every_budget(gold, out, k):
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


# spec v1.5b Q1 (D16: mM is a unit): `kg-1` (an exponent) and `kg -1` (a unit and a signed number) differ at every point and budget
UNIT_EXPONENT = [("mM kg-1 24 h-1", "mM kg -1 24 h -1"), ("0.010 mol·kg-1 的", "0.010 mol·kg -1 的"),
                 ("conc 0.100 mol·dm -3 here", "conc 0.100 mol·dm-3 here"), ("dm -3", "dm-3"), ("dm-3", "dm -3"), ("kg-1", "kg -1")]


@pytest.mark.parametrize("gold, out", UNIT_EXPONENT + [(o, g) for g, o in UNIT_EXPONENT])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C10_Q1_a_glued_unit_exponent_and_a_spaced_signed_number_differ(gold, out, point, k):
    assert not at(gold, para(out), point, k)
    assert not present(gold, para(out), k)
