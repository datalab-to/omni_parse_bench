# ruff: noqa: E501
"""Gate 1: spec amendment v1.5 (lead decisions on D1-D25) rows that no earlier gate1 file states. B7b, D25, D8, D4/D9 live in
their own files; this one holds D2, D3, D5, D6, D13, D14, D16, D17, D19. Marked `v15`; verdicts are the amendment's own."""
import pytest

from metamorphic.gate1 import at, para, present

pytestmark = pytest.mark.row("v15")
POINTS = ["text", "cased", "words"]
BUDGETS = [0, 1, 2, 3]


def fails_everywhere(gold, out):
    return all(not at(gold, para(out), p, k) for p in POINTS for k in BUDGETS) and all(not present(gold, para(out), k) for k in BUDGETS)


# D2: `2100 万` equals `2100万` at Cased/Words (万 binds only glued; the candidate aligns)
@pytest.mark.parametrize("gold, out", [("2100 万", "2100万"), ("2100万", "2100 万")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v15_D2_a_spaced_magnitude_equals_the_glued_one_at_cased_and_words(gold, out, point):
    assert at(gold, para(out), point, 0)


# D3: U+3001 is a list separator, never inside a number: two Numbers
@pytest.mark.parametrize("claim", ["613", "614"])
def test_gate1_v15_D3_an_ideographic_comma_separates_two_numbers(claim):
    assert present(claim, para("613、614")) and at(claim, para("613、614"), "words")


@pytest.mark.parametrize("gold", ["613614", "613,614"])
def test_gate1_v15_D3_the_pair_is_not_one_number(gold):
    assert fails_everywhere(gold, "613、614")


# D5: circled digits are not numbers
@pytest.mark.parametrize("gold, out", [("1", "①"), ("11", "⑪"), ("2", "see ② here")])
def test_gate1_v15_D5_a_circled_digit_is_no_number(gold, out):
    assert fails_everywhere(gold, out)


# D6: a line-start superscript glyph is a Mark whose digit is protected when it is in the gold
@pytest.mark.parametrize("point", ["text", "cased", "words"])
@pytest.mark.parametrize("k", BUDGETS)
def test_gate1_v15_D6_a_gold_superscript_mark_is_protected(point, k):
    assert not at("¹ Only", para("Only"), point, k)
    assert not at("¹ Only", para("² Only"), point, k)


# D13: an ISO 4217 code glued or one space before a number is a Currency; a bare number fails on it
@pytest.mark.parametrize("out", ["ZAR45,414", "ZAR 45,414", "USD45,414", "EUR 45,414"])
def test_gate1_v15_D13_a_bare_number_fails_on_an_iso_currency_quantity(out):
    assert fails_everywhere("45,414", out)


@pytest.mark.parametrize("gold, out", [("ZAR45,414", "ZAR 45,414"), ("ZAR 45,414", "ZAR45,414")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v15_D13_the_code_spacing_is_free_at_cased_and_words(gold, out, point):
    assert at(gold, para(out), point, 0)


def test_gate1_v15_D13_a_changed_code_or_digit_fails():
    assert fails_everywhere("ZAR45,414", "USD45,414") and fails_everywhere("ZAR45,414", "ZAR45,415")


# D14: a comma after a number that already has a decimal point is a separator: two Numbers
@pytest.mark.parametrize("page, claims", [("12.5,3", ["12.5", "3"]), ("1.066,50", ["1.066", "50"])])
def test_gate1_v15_D14_a_comma_after_a_decimal_number_separates_two_numbers(page, claims):
    assert all(present(c, para(page)) for c in claims)


@pytest.mark.parametrize("gold, out", [("12.5,3", "12.53"), ("1.066,50", "1.06650")])
def test_gate1_v15_D14_the_two_numbers_do_not_join(gold, out):
    assert fails_everywhere(gold, out)


# D16: mM is a unit, so `mM kg-1` is a unit chain and -1 an exponent
def test_gate1_v15_D16_a_unit_chain_exposes_a_signed_exponent():
    assert present("-1", para("mM kg-1")) and not present("1", para("mM kg-1"))


# D17: a currency symbol glued or one space after a number also binds; equal to the prefix form at Cased/Words
@pytest.mark.parametrize("out", ["8€", "8 €", "45 $"])
def test_gate1_v15_D17_a_bare_number_fails_on_a_suffix_currency(out):
    claim = out.split()[0].rstrip("€")
    assert fails_everywhere(claim, out)


@pytest.mark.parametrize("gold, out", [("8€", "8 €"), ("8 €", "8€"), ("8€", "€8"), ("€8", "8€"), ("45 $", "$45"), ("$45", "45 $")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v15_D17_suffix_and_prefix_currency_forms_are_equal_at_cased_and_words(gold, out, point):
    assert at(gold, para(out), point, 0)


@pytest.mark.parametrize("gold, out", [("8€", "9€"), ("8€", "8$"), ("45 $", "46 $")])
def test_gate1_v15_D17_a_changed_digit_or_currency_fails(gold, out):
    assert fails_everywhere(gold, out)


# D19: `5alpha` is no quantity form, so it is a Code: the dash before it is no sign and the digit is no witness
@pytest.mark.parametrize("claim", ["5", "-5", "5alph"])
def test_gate1_v15_D19_a_code_with_a_glued_dash_exposes_neither_digit_nor_sign(claim):
    assert fails_everywhere(claim, "-5alpha")


# v1.5b Q4: NFKC compatibility unit characters map at every point, Text included
NFKC_UNITS = [("5 \u2126", "5 \u03a9"), ("300 \u212a", "300 K"), ("20\u2103", "20\u00b0C"), ("5\u338f", "5kg"), ("5 \u00b5m", "5 \u03bcm"), ("5\u00b5m", "5\u03bcm")]


@pytest.mark.parametrize("gold, out", NFKC_UNITS + [(o, g) for g, o in NFKC_UNITS])
@pytest.mark.parametrize("point", POINTS)
def test_gate1_v15_Q4_a_compatibility_unit_character_equals_its_listed_unit_at_every_point(gold, out, point):
    assert at(gold, para(out), point, 0)


@pytest.mark.parametrize("gold, out", [("5 \u2126", "5 \u03a9m"), ("20\u2103", "20\u00b0F"), ("5\u338f", "5mg")])
def test_gate1_v15_Q4_guard_a_different_unit_still_fails(gold, out):
    assert fails_everywhere(gold, out)


# v1.5b Q6: `m2` alone is a Code and differs from `m²`; the exponent is part of the unit
@pytest.mark.parametrize("gold, out", [("m2", "m\u00b2"), ("m\u00b2", "m2"), ("100 m", "100 m\u00b2")])
def test_gate1_v15_Q6_a_bare_m2_is_a_code_and_the_exponent_is_part_of_the_unit(gold, out):
    assert fails_everywhere(gold, out)


# v1.5b Q7: U+FF64 = U+3001 (NFKC): a list separator, never inside a number
@pytest.mark.parametrize("claim", ["1", "234"])
def test_gate1_v15_Q7_a_halfwidth_ideographic_comma_separates_two_numbers(claim):
    assert present(claim, para("1\uff64234")) and at(claim, para("1\uff64234"), "words")


@pytest.mark.parametrize("gold", ["1,234", "1234"])
def test_gate1_v15_Q7_it_is_not_a_grouping_comma(gold):
    assert fails_everywhere(gold, "1\uff64234")


# v1.5b Q8: a Cyrillic \u0445 between numbers is the dimension operator and equals `x` at Cased/Words; at Text the spelling costs 1
@pytest.mark.parametrize("gold, out", [("3x4", "3\u04454"), ("3\u04454", "3x4"), ("a 3x4 m", "a 3\u04454 m")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v15_Q8_a_cyrillic_x_between_numbers_is_the_dimension_operator(gold, out, point):
    assert at(gold, para(out), point, 0)


@pytest.mark.parametrize("gold, out", [("3x4", "3\u04454"), ("3\u04454", "3x4")])
def test_gate1_v15_Q8_at_text_the_spelling_costs_one(gold, out):
    assert not at(gold, para(out), "text", 0) and at(gold, para(out), "text", 1)
