# ruff: noqa: E501
"""Gate 1, row R16 (signed): an explicit `<sup>-n</sup>` after a unit is always an exponent; a dash after a one-letter unit (any
case) is an exponent only if a number or a unit precedes it (a space, `·`, `⋅`, `×` or `/` between) AND the exponent is one digit;
otherwise it is no sign (`F-16`, `model m-3`). Exponent: gold `-1` passes and `1` fails. No sign: gold `16` passes and `-16` fails."""
import pytest

from metamorphic.gate1 import at, cell, order, para, present

pytestmark = pytest.mark.row("R16")

EXPONENT = ["W·K-1", "W⋅K-1", "W×K-1", "W/K-1", "W·K-1 here", "W·K−1"]
SUP = ["x K<sup>-1</sup> y", "x K<sup>−1</sup> y", "x W·K<sup>-1</sup> y", "x m<sup>-3</sup> y"]
NOSIGN = [("5 F-16 jets", "16"), ("model m-3 here", "3"), ("m-3", "3"), ("W·K-12", "12"), ("5 K-12", "12"), ("the F-16 jet", "16"), ("W·F-16", "16"), ("W K-1", "1")]


def digit(page: str) -> str:
    return "-1" if "-1" in page or "−1" in page else "-3"


@pytest.mark.parametrize("page", EXPONENT)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_R16_a_dash_after_a_one_letter_unit_with_a_unit_or_number_before_it_is_an_exponent(page, point):
    sign = digit(page)
    assert at(sign, para(page), point)
    assert not at(sign[1:], para(page), point)


@pytest.mark.parametrize("page", EXPONENT)
def test_gate1_R16_present_and_order_signed_pass_and_unsigned_fail(page):
    sign = digit(page)
    assert present(sign, para(page)) and not present(sign[1:], para(page))
    assert order("alpha", sign, f"<p>alpha</p>{para(page)}") and not order("alpha", sign[1:], f"<p>alpha</p>{para(page)}")
    assert order(sign, "omega", f"{para(page)}<p>omega</p>") and not order(sign[1:], "omega", f"{para(page)}<p>omega</p>")


@pytest.mark.parametrize("page", SUP)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_R16_an_explicit_superscript_after_a_unit_is_always_an_exponent(page, point):
    sign = "-3" if "m<sup>" in page else "-1"
    assert at(sign, f"<p>{page}</p>", point)
    assert not at(sign[1:], f"<p>{page}</p>", point)
    assert present(sign, f"<p>{page}</p>") and not present(sign[1:], f"<p>{page}</p>")
    assert order("alpha", sign, f"<p>alpha</p><p>{page}</p>")


@pytest.mark.parametrize("page, digits", NOSIGN)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_R16_otherwise_the_dash_is_no_sign(page, digits, point):
    assert at(digits, para(page), point)
    assert at("-" + digits, para(page), point)  # 12:20 restated: the dash is no sign, yet a window may start at the letter|non-letter cut (03:10)


@pytest.mark.parametrize("page, digits", NOSIGN)
def test_gate1_R16_present_and_order_find_the_unsigned_digits_only(page, digits):
    # 12:20 restated (03:10 window_edges): the unsigned digits are found, and so is the claim signed at a letter|non-letter cut
    assert present(digits, para(page)) and present("-" + digits, para(page))
    assert order("alpha", digits, f"<p>alpha</p>{para(page)}") and order("alpha", "-" + digits, f"<p>alpha</p>{para(page)}")
    assert order(digits, "omega", f"{para(page)}<p>omega</p>") and order("-" + digits, "omega", f"{para(page)}<p>omega</p>")


@pytest.mark.parametrize("page, digits", NOSIGN + [(p, digit(p)[1:]) for p in EXPONENT])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_R16_a_changed_digit_fails_at_every_budget(page, digits, k):
    wrong = str(int(digits) + 1)
    assert not present(wrong, para(page), k) and not present("-" + wrong, para(page), k)


@pytest.mark.parametrize("gold, page, ok", [("W·K-1", "W·K-1", True), ("W·K-1", "W·K1", False), ("W·K-1", "W·K 1", False), ("F-16", "F-16", True), ("W·K-1", "W·K-2", False)])
def test_gate1_R16_table_cell_keeps_the_exponent_sign(gold, page, ok):
    assert cell(gold, page) is ok


# ---- R16b: a following unit gives context only when it has its own exponent (a chain)
CHAIN = ["M-1s-1", "M-1 s-1", "M-1·s-1", "M-1⋅s-1", "M-1/s-1"]
ALONE = ["K-1s", "K-1 s", "K-1 here", "K-1s here"]


@pytest.mark.parametrize("page", CHAIN)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_R16b_a_chain_of_units_with_exponents_is_signed(page, point):
    assert at("-1", para(page), point) and not at("1", para(page), point)


@pytest.mark.parametrize("page", CHAIN)
def test_gate1_R16b_chain_present_order_and_number_arg(page):
    from metamorphic.gate1 import number
    assert present("-1", para(page)) and not present("1", para(page))
    assert order("alpha", "-1", f"<p>alpha</p>{para(page)}") and not order("alpha", "1", f"<p>alpha</p>{para(page)}")
    assert order("-1", "omega", f"{para(page)}<p>omega</p>") and not order("1", "omega", f"{para(page)}<p>omega</p>")
    assert number("-1", para(page)) and not number("1", para(page))


@pytest.mark.parametrize("page", ALONE)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_R16b_a_following_unit_without_its_own_exponent_gives_no_context(page, point):
    assert at("1", para(page), point) and at("-1", para(page), point)  # 12:20 restated (03:10): `-1` is found in `K-1 s` at the letter|non-letter cut


@pytest.mark.parametrize("page", ALONE)
def test_gate1_R16b_alone_present_order_and_number_arg(page):
    from metamorphic.gate1 import number
    # 12:20 restated (03:10 window_edges): `-1` is found in `K-1 s` at the letter|non-letter cut, as `1` is
    assert present("1", para(page)) and present("-1", para(page))
    assert order("alpha", "1", f"<p>alpha</p>{para(page)}") and order("alpha", "-1", f"<p>alpha</p>{para(page)}")
    assert order("1", "omega", f"{para(page)}<p>omega</p>") and order("-1", "omega", f"{para(page)}<p>omega</p>")
    assert number("1", para(page)) and number("-1", para(page))


# ---- spec v1 §5 / U2: the bare dash form of `M-1s` is a Code, the explicit superscript an exponent: they do not equate
@pytest.mark.parametrize("gold, out", [("M-1s", "M<sup>-1</sup>s"), ("M<sup>-1</sup>s", "M-1s"), ("x M-1s y", "x M<sup>-1</sup>s y")])
@pytest.mark.parametrize("point", ["cased", "words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_R16_spec_M1s_bare_and_explicit_superscript_do_not_equate(gold, out, point, k):
    assert not at(gold, f"<p>{out}</p>", point, k)


# spec v1.5d: a signed exponent inside a number-bound Quantity is not exposed to a bare-number claim (R16 exposes it only in standalone chains)
@pytest.mark.parametrize("page, claims", [("5 K-1", ["-1", "1"]), ("5 m-3", ["-3", "3"]), ("see 5 K-1 here", ["-1", "1"])])
def test_gate1_R16_v15d_a_signed_exponent_in_a_number_bound_quantity_is_not_a_bare_number(page, claims):
    for c in claims:
        assert not present(c, para(page)) and not at(c, para(page), "words", 0)
