# ruff: noqa: E501
"""Gate 1, rows R13 (ASCII closing punctuation before a glued sign), R12 (prose after a number, unit case), R15 (an `x` inside
an identifier is no operator) and R17 (the number-arg path and the text path agree on every number claim).
`Present(Number(n))` and `Present(Text(n))` must give the same verdict on a page, for every number and page used by the Gate 1
files; a disagreement is a bug in one of the two paths, whichever is right."""
import pytest

from metamorphic.gate1 import at, cell, number, order, para, present

pytestmark = pytest.mark.row("R17")
NB = " "


# ---- R13: a sign glued after ASCII closing punctuation is a sign
@pytest.mark.row("R13")
@pytest.mark.parametrize("page", ["end.-5", "end!-5", "end)-5", "end?-5", "end;-5", "end,-5", "(see 3)-5", "end.\u22125"])
def test_gate1_R13_a_sign_after_closing_punctuation_is_a_sign_in_present_order_and_the_number_arg(page):
    assert present("-5", para(page)) and not present("5", para(page))
    assert order("alpha", "-5", f"<p>alpha</p>{para(page)}") and not order("alpha", "5", f"<p>alpha</p>{para(page)}")
    assert order("-5", "omega", f"{para(page)}<p>omega</p>") and not order("5", "omega", f"{para(page)}<p>omega</p>")
    assert at("-5", para(page), "words") and not at("5", para(page), "words")
    assert number("-5", para(page)) and not number("5", para(page))


@pytest.mark.row("R13")
@pytest.mark.parametrize("page, unsigned", [("end.-5", "end.5"), ("end!-5", "end!5"), ("end)-5", "end)5")])
def test_gate1_R13_table_cell_keeps_the_sign_after_closing_punctuation(page, unsigned):
    assert cell(page, page) and cell(unsigned, unsigned)
    assert not cell(page, unsigned)
    assert not cell(unsigned, page)


@pytest.mark.row("R13")
@pytest.mark.parametrize("page", ["end.5", "end!5", "end)5", "end 5"])
def test_gate1_R13_control_an_unsigned_number_has_no_sign(page):
    assert present("5", para(page)) and not present("-5", para(page))
    assert number("5", para(page)) and not number("-5", para(page))


# ---- R12: prose after a number is not a unit; unit case matters
@pytest.mark.row("R12")
@pytest.mark.parametrize("page", ["4.8 at home", "4.8 AT home", "4.8 At home", "4.8 a day"])
def test_gate1_R12_prose_after_a_number_binds_to_nothing(page):
    assert present("4.8", para(page)) and number("4.8", para(page))
    assert at("4.8", para(page), "words") and order("4.8", "zzzz", f"{para(page)}<p>zzzz</p>")


R12_CASE = [("4.8 kg", "4.8 Kg"), ("4.8 kg", "4.8 KG"), ("4.8 mm", "4.8 MM"), ("4.8 MB", "4.8 mb"), ("4.8kg", "4.8KG"), ("4.8 ms", "4.8 Ms")]


@pytest.mark.row("R12")
@pytest.mark.parametrize("gold, out", R12_CASE + [(o, g) for g, o in R12_CASE])
@pytest.mark.parametrize("point", ["text", "cased"])
def test_gate1_R12_a_unit_case_change_fails_at_text_and_cased(gold, out, point):
    assert not at(gold, para(out), point)


@pytest.mark.row("R12")
@pytest.mark.parametrize("gold, out", R12_CASE + [(o, g) for g, o in R12_CASE])
def test_gate1_R12_a_unit_case_change_passes_at_words(gold, out):
    assert at(gold, para(out), "words") and present(gold, para(out))


@pytest.mark.row("R12")
@pytest.mark.parametrize("gold, out", [("4.8 kg", "4.8 mg"), ("4.8 mm", "4.8 cm"), ("4.8 MB", "4.8 GB"), ("4.8kg", "4.8kN")])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_R12_a_changed_unit_letter_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k) and not present(out, para(gold), k)


# ---- R15: an x inside an identifier is no operator, an x between numbers is
@pytest.mark.row("R15")
@pytest.mark.parametrize("page", ["abc1x-5", "ab1x-5", "a1x-5 b", "_1x-5", "a_1x-5", "x-5", "abc1x-5 end", "foo2x-5"])
def test_gate1_R15_an_x_inside_an_identifier_is_no_operator_so_the_dash_is_no_sign(page):
    assert present("5", para(page)) and not present("-5", para(page))
    assert number("5", para(page)) and not number("-5", para(page))
    assert order("alpha", "5", f"<p>alpha</p>{para(page)}") and not order("alpha", "-5", f"<p>alpha</p>{para(page)}")


@pytest.mark.row("R15")
@pytest.mark.parametrize("page", ["3x-5", "3.2x-5", "3×-5", "3 x-5 end", "(3)x-5"])
def test_gate1_R15_an_x_between_numbers_is_an_operator_so_the_dash_is_a_sign(page):
    assert present("-5", para(page)) and not present("5", para(page))
    assert number("-5", para(page)) and not number("5", para(page))


# ---- R17: both paths agree on every number claim of the Gate 1 files
NUMBERS = ["-4.8%", "1,240", "5", "-5", "4.8", "-4.8", "4.8%", "16", "-16", "3", "-3", "1", "-1", "12", "-12", "2016", "1.5", "-1.5", "0.8", "40", "41", "1,000"]
PAGES = ["$4.8", "$1,240", "€4.8", "£4.8", "¥4.8", "-4.8 %", f"-4.8{NB}%", "(4.8%)", "end.-5", "end!-5", "end)-5", "end.5", "end -5", "end 5", "4.8%", "4.8 %", "4.8kg", "4.8 kg", f"4.8{NB}%", "(4.8%)", "(4.8)", "4.8 in stock", "4.8 at home", "4.8, then", "-4.8", "4.8",
         "the F-16 jet", "5 F-16 jets", "Room B-7", "model m-3 here", "W·K-1", "W K-1", "5 K-1", "W·K-12", "abc1x-5", "abc1x5", "3x-5", "3.2x1.5x0.8 mm", "3.2x-1.5x0.8 mm", "a −5 b",
         "Total 40", "Total40", "Total 41", "June 7, 2016", "June 7,2016", "1,000", "1000", "1.5", "x[2]", "12[3]4", "p < .05", "p < ·05", "- 5", "net - 5", "net −5", "net 5"]


@pytest.mark.parametrize("n", NUMBERS)
@pytest.mark.parametrize("page", PAGES)
def test_gate1_R17_the_number_arg_and_the_text_path_agree(n, page):
    assert number(n, para(page)) == present(n, para(page)), (n, page)


# ---- R15 refinement and R18: a call or identifier before `x` binds it; a bare parenthesised number is a number; `1.-5` is no sign
def _both(page, signed):
    n, other = ("-5", "5") if signed else ("5", "-5")
    assert present(n, para(page)) and not present(other, para(page)), page
    assert number(n, para(page)) and not number(other, para(page)), page
    assert order("alpha", n, f"<p>alpha</p>{para(page)}") and not order("alpha", other, f"<p>alpha</p>{para(page)}"), page
    assert order(n, "omega", f"{para(page)}<p>omega</p>") and not order(other, "omega", f"{para(page)}<p>omega</p>"), page


@pytest.mark.row("R15")
@pytest.mark.parametrize("page", ["abc(1)x-5", "f(2)x-5", "g(10)x-5", "foo(1)x-5 end"])
def test_gate1_R15_x_after_a_call_or_identifier_is_no_operator_so_the_dash_is_no_sign(page):
    _both(page, signed=False)


@pytest.mark.row("R15")
@pytest.mark.parametrize("page", ["(3)x-5", "( 3 )x-5"])
def test_gate1_R15_control_a_bare_parenthesised_number_before_x_makes_the_dash_a_sign(page):
    _both(page, signed=True)


@pytest.mark.row("R18")
@pytest.mark.parametrize("page", ["1.-5", "end 1.-5", "7.-5 ok"])
def test_gate1_R18_a_dash_after_a_full_stop_that_follows_a_digit_is_no_sign(page):
    _both(page, signed=False)
