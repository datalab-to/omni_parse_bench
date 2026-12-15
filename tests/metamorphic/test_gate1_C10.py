"""Gate 1, row C10, the sign rule: a dash with whitespace on both sides is never a sign and a
glued sign is, so `net −5` and `net − 5` differ at every point and budget (C10's old spaced-sign
equivalence is superseded);
a sign added, dropped or changed fails at any budget. The Han-adjacent and unit-exponent spacing
pairs the old file held
as "free" are NOT asserted either way: the rules do not settle them."""

import pytest

from metamorphic.gate1 import at, order, para, present

pytestmark = pytest.mark.row("C10")

# with a left operand a dash spaced on both sides is a separator and a glued one a Sign: different
# roles, every point and budget
# (a plus-minus sign is not in this list: its blanks between two numbers are free, law N1, PM below)
SIGNED = [("12.20 -13.20 here", "12.20 - 13.20 here")]
PM = [("shall hold 6% ± 2% here", "shall hold 6% ±2% here"), ("a 0.2 ± 0.1 b", "a 0.2 ±0.1 b")]
# a sign with no left operand (start, an opening bracket, `,` `;` `:` `=`, a Word) is a Sign and the
# blank before its number costs 1, both ways
SS1 = [
    ("net −5 total", "net − 5 total"),
    ("−0.756", "− 0.756"),
    ("x = −5", "x = − 5"),
    ("(−5) net", "(− 5) net"),
    ("− 0.756", "-0.756"),
    ("loss −5%", "loss − 5%"),
    ("−$5.5 total", "− $5.5 total"),
    ("$ −5", "$ − 5"),
    ("USD −5", "USD − 5"),
]  # SS1b/c: a currency symbol or ISO code is no left operand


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


@pytest.mark.parametrize("gold, out", PM + [(o, g) for g, o in PM])
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_C10_N1_the_blanks_of_a_plus_minus_sign_between_numbers_are_free(gold, out, k):
    assert present(gold, para(out), k) and order("alpha", gold, f"<p>alpha</p>{para(out)}", k)
    for point in ("text", "cased", "words"):
        assert at(gold, para(out), point, k)


@pytest.mark.parametrize("gold, out", SS1 + [(o, g) for g, o in SS1])
def test_gate1_C10_SS1_the_blank_of_a_sign_with_no_left_operand_costs_one(gold, out):
    assert (
        not at(gold, para(out), "text", 0)
        and not at(gold, para(out), "cased", 0)
        and not at(gold, para(out), "words", 0)
    )
    assert at(gold, para(out), "text", 1) and at(gold, para(out), "words", 1) and present(gold, para(out), 1)
    assert not present(gold, para(out), 0) and not order("alpha", gold, f"<p>alpha</p>{para(out)}", 0)
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}", 1)


# a spaced dash after a Word is a separator, not a Sign, so gold `net -5` against
# output `net - 5` (and the reverse) is a changed number and fails at every budget.
@pytest.mark.parametrize("gold, out", [("net -5", "net - 5"), ("net - 5", "net -5")])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C10_SS1_a_spaced_dash_after_a_word_is_a_separator_so_it_fails_at_every_budget(gold, out, k):
    assert (
        not present(gold, para(out), k)
        and not at(gold, para(out), "words", k)
        and not at(gold, para(out), "text", k)
    )


@pytest.mark.parametrize("page", ["net −5 total", "net −5 total"])
def test_gate1_C10_U2_guard_the_glued_sign_as_written_passes(page):
    assert present("net −5 total", para(page)) and at("net −5 total", para(page), "text")


@pytest.mark.parametrize("gold, out", [("0.756", "− 0.756")])
def test_gate1_C10_U2_a_bare_number_is_not_found_after_a_sign_with_no_left_operand(gold, out):
    # SS1: the dash is the Sign of its number: a bare claim does not find it (an added Sign fails at
    # every budget)
    assert not any(present(gold, para(out), k) for k in range(4))


@pytest.mark.parametrize("gold, out", [("net 5", "net − 5"), ("x = 5", "x = − 5")])
@pytest.mark.parametrize(
    "point, k", [(p, k) for p in ("cased", "words") for k in range(4) if not (p == "cased" and k)]
)  # Cased is k=0
def test_gate1_C10_D25_an_inserted_sign_changes_the_number_so_it_fails_at_every_budget(gold, out, point, k):
    # SS1 supersedes D25's two edits: a sign with no left operand is a Sign of the number (a lost or
    # added Sign fails at every k)
    assert not at(gold, para(out), point, k)


# the ` - ` of `net - 5 total` is a separator, not a Sign, and its blanks are free next to punctuation
# (docs/scoring/chain.md), so the inserted dash costs the one separator edit: gold `net 5 total`
# fails at budget 0 and passes from 1.
@pytest.mark.parametrize("k", [1, 2, 3])
def test_gate1_C10_D25_an_inserted_separator_dash_costs_one_edit(k):
    assert not present("net 5 total", para("net - 5 total"), 0)
    assert present("net 5 total", para("net - 5 total"), k) and at(
        "net 5 total", para("net - 5 total"), "words", k
    )


@pytest.mark.parametrize(
    "gold, out",
    [("周环变化 -0.1% 较", "周环变化-0.1% 较"), ("周环变化-0.1% 较", "周环变化 -0.1% 较"), ("较-3", "较 -3")],
)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_C10_D8_a_dash_after_a_han_letter_is_a_sign_so_its_spacing_is_free(gold, out, point):
    # in unspaced scripts a dash glued before a number after a letter of that script is a Sign
    assert at(gold, para(out), point, 0)


@pytest.mark.parametrize(
    "gold, out", [("周环变化-0.1% 较", "周环变化 0.1% 较"), ("较-3", "较3"), ("较-3", "较-4")]
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C10_D8_guard_a_dropped_or_changed_han_sign_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)


def test_gate1_C10_a_list_marker_before_a_number_is_no_sign():
    assert present("12", para("- 12")) and present("12", "<ul><li>12</li></ul>")


@pytest.mark.parametrize(
    "gold, out",
    [
        (
            "12.20 - 13.20 here",
            "12.20 -13.20 here",
        ),  # SS2: ("net -5", "net - 5") has no left operand, so it is SS1 (the blank costs 1)
        ("net 100 - 20 = 80", "net 100 -20 = 80"),
        ("12.20 - 13.20", "12.20 -13.20"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C10_R6_an_ascii_hyphen_spaced_on_both_sides_is_a_dash_and_a_glued_one_a_sign(gold, out, k):
    # spacing a hyphen changes its role, so it fails at any budget (tightening a range gains a sign)
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


# (mM is a unit) `kg-1` (an exponent) and `kg -1` (a unit and a signed number) differ at every point
# and budget
UNIT_EXPONENT = [
    ("mM kg-1 24 h-1", "mM kg -1 24 h -1"),
    ("0.010 mol·kg-1 的", "0.010 mol·kg -1 的"),
    ("conc 0.100 mol·dm -3 here", "conc 0.100 mol·dm-3 here"),
    ("dm -3", "dm-3"),
    ("dm-3", "dm -3"),
    ("kg-1", "kg -1"),
]


@pytest.mark.parametrize("gold, out", UNIT_EXPONENT + [(o, g) for g, o in UNIT_EXPONENT])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C10_Q1_a_glued_unit_exponent_and_a_spaced_signed_number_differ(gold, out, point, k):
    assert not at(gold, para(out), point, k)
    assert not present(gold, para(out), k)
