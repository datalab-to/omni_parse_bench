"""Gate 1: the v1.5 quantity rules, rows that no earlier gate1 file states. Other quantity rows live in
their own files. Marked `v15`; verdicts are the rules' own."""

import pytest

from metamorphic.gate1 import at, para, present

pytestmark = pytest.mark.row("v15")
POINTS = ["text", "cased", "words"]
BUDGETS = [0, 1, 2, 3]


def fails_everywhere(gold, out):
    return all(not at(gold, para(out), p, k) for p in POINTS for k in BUDGETS) and all(
        not present(gold, para(out), k) for k in BUDGETS
    )


# D2: `2100 万` equals `2100万` at Cased/Words (万 binds only glued; the candidate aligns)
@pytest.mark.parametrize("gold, out", [("2100 万", "2100万"), ("2100万", "2100 万")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v15_D2_a_spaced_magnitude_equals_the_glued_one_at_cased_and_words(gold, out, point):
    assert at(gold, para(out), point, 0)


# D3: U+3001 is a list separator; only before exactly three digits is it the thousands comma
# (law `num-comma-glyphs`: `613、614` is `613,614`; the rows below keep the list reading elsewhere)
@pytest.mark.parametrize("claim", ["613", "61"])
def test_gate1_v15_D3_an_ideographic_comma_separates_two_numbers(claim):
    assert present(claim, para("613、61")) and at(claim, para("613、61"), "words")


@pytest.mark.parametrize("gold", ["61361", "613,61"])
def test_gate1_v15_D3_the_pair_is_not_one_number(gold):
    assert fails_everywhere(gold, "613、61")


@pytest.mark.parametrize("gold", ["613,614", "613、614"])
def test_gate1_v15_D3_before_exactly_three_digits_it_is_the_thousands_comma(gold):
    assert present(gold, para("613、614")) and not present("613", para("613、614"))


# D5 a circled digit is its own symbol, not its number: the plain number never reads it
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
def test_gate1_v15_D13_a_bare_number_is_found_in_an_iso_currency_quantity(out):
    # Expected-flip: A2, reader.md:166
    want = " " in out
    assert present("45,414", para(out)) is want and at("45,414", para(out), "words") is want
    assert not present("45,41", para(out))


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
def test_gate1_v15_D17_a_bare_number_is_found_in_a_suffix_currency_quantity(out):
    claim = out.split()[0].rstrip("€")
    assert present(claim, para(out)) and at(claim, para(out), "words")  # (was: fails everywhere, M302)


@pytest.mark.parametrize(
    "gold, out", [("8€", "8 €"), ("8 €", "8€"), ("8€", "€8"), ("€8", "8€"), ("45 $", "$45"), ("$45", "45 $")]
)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v15_D17_suffix_and_prefix_currency_forms_are_equal_at_cased_and_words(gold, out, point):
    assert at(gold, para(out), point, 0)


@pytest.mark.parametrize("gold, out", [("8€", "9€"), ("8€", "8$"), ("45 $", "46 $")])
def test_gate1_v15_D17_a_changed_digit_or_currency_fails(gold, out):
    assert fails_everywhere(gold, out)


# D19: `5alpha` is no quantity form, so it is a Code: the dash before it is no sign and the digit is
# no witness
@pytest.mark.parametrize("claim", ["5", "-5", "5alph"])
def test_gate1_v15_D19_a_code_with_a_glued_dash_exposes_neither_digit_nor_sign(claim):
    assert fails_everywhere(claim, "-5alpha")


# NFKC compatibility unit characters map at every point, Text included
NFKC_UNITS = [
    ("5 \u2126", "5 \u03a9"),
    ("300 \u212a", "300 K"),
    ("20\u2103", "20\u00b0C"),
    ("5\u338f", "5kg"),
    ("5 \u00b5m", "5 \u03bcm"),
    ("5\u00b5m", "5\u03bcm"),
]


@pytest.mark.parametrize("gold, out", NFKC_UNITS + [(o, g) for g, o in NFKC_UNITS])
@pytest.mark.parametrize("point", POINTS)
def test_gate1_v15_Q4_a_compatibility_unit_character_equals_its_listed_unit_at_every_point(gold, out, point):
    assert at(gold, para(out), point, 0)


@pytest.mark.parametrize(
    "gold, out", [("5 \u2126", "5 \u03a9m"), ("20\u2103", "20\u00b0F"), ("5\u338f", "5mg")]
)
def test_gate1_v15_Q4_guard_a_different_unit_still_fails(gold, out):
    assert fails_everywhere(gold, out)


# superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): `m2` alone is a Code
# and differs from `m²` at every point -> `m2` equals `m²` at Cased/Words (and `m2` in a `m²` page
# costs 1 at Text);
# the exponent stays part of the unit: `100 m` still fails on `100 m²`
@pytest.mark.parametrize("gold, out", [("100 m", "100 m\u00b2")])
def test_gate1_v15_Q6_a_bare_m2_is_a_code_and_the_exponent_is_part_of_the_unit(gold, out):
    assert fails_everywhere(gold, out)


@pytest.mark.parametrize("gold, out", [("m2", "m\u00b2"), ("m\u00b2", "m2")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v15_Q6_option1_a_raised_m2_is_the_plain_m2_at_cased_and_words(gold, out, point):
    assert at(gold, para(out), point, 0) and present(gold, para(out))


def test_gate1_v15_Q6_option1_at_text_the_raised_digit_still_costs():
    assert not at("m2", para("m\u00b2"), "text", 0) and at("m2", para("m\u00b2"), "text", 1)
    assert not at("m\u00b2", para("m2"), "text", 0)


# U+FF64 = U+3001 (NFKC): a list separator, the thousands comma only before exactly three digits
# (`num-comma-glyphs`)
@pytest.mark.parametrize("claim", ["1", "23"])
def test_gate1_v15_Q7_a_halfwidth_ideographic_comma_separates_two_numbers(claim):
    assert present(claim, para("1\uff6423")) and at(claim, para("1\uff6423"), "words")


@pytest.mark.parametrize("gold", ["1,23", "123"])
def test_gate1_v15_Q7_it_is_not_a_grouping_comma(gold):
    assert fails_everywhere(gold, "1\uff6423")


def test_gate1_v15_Q7_before_exactly_three_digits_it_is_the_grouping_comma():
    assert present("1,234", para("1\uff64234")) and not present("1", para("1\uff64234"))


# a Cyrillic \u0445 between numbers is the dimension operator and equals `x` at Cased/Words; at Text
# the spelling costs 1
@pytest.mark.parametrize("gold, out", [("3x4", "3\u04454"), ("3\u04454", "3x4"), ("a 3x4 m", "a 3\u04454 m")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v15_Q8_a_cyrillic_x_between_numbers_is_the_dimension_operator(gold, out, point):
    assert at(gold, para(out), point, 0)


@pytest.mark.parametrize("gold, out", [("3x4", "3\u04454"), ("3\u04454", "3x4")])
def test_gate1_v15_Q8_at_text_the_spelling_costs_one(gold, out):
    assert not at(gold, para(out), "text", 0) and at(gold, para(out), "text", 1)


# a date is an unsigned atom: a sign or currency next to it is a separate Sym token, never part of a Quantity
@pytest.mark.parametrize("page", ["-12/05/2021", "$12/05/2021", "see -12/05/2021 here"])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v15_Q42_a_bare_date_is_found_beside_a_sign_or_currency_symbol(page, point):
    assert at("12/05/2021", para(page), point, 0) and present("12/05/2021", para(page))


@pytest.mark.parametrize("gold, out", [("-12/05/2021", "12/05/2021"), ("$12/05/2021", "12/05/2021")])
@pytest.mark.parametrize("point", POINTS)
def test_gate1_v15_Q42_a_gold_symbol_before_a_date_is_an_ordinary_edit(gold, out, point):
    assert not at(gold, para(out), point, 0)
    if point != "cased":  # a Cased claim runs at budget 0 only
        assert at(gold, para(out), point, 1)


@pytest.mark.parametrize("gold, out", [("12/05/2021", "12/06/2021"), ("-12/05/2021", "-12/05/2022")])
def test_gate1_v15_Q42_guard_a_changed_date_digit_fails(gold, out):
    assert fails_everywhere(gold, out)


# a subscript digit after a letter is a protected component of the word: CO₂ == CO2 ==
# CO<sub>2</sub> at Cased/Words
@pytest.mark.parametrize(
    "gold, out", [("CO₂", "CO2"), ("CO2", "CO₂"), ("H₂O", "H2O"), ("H2O", "H₂O"), ("CO₂", "CO<sub>2</sub>")]
)  # a gold is plain text: its subscript is the glyph; the page may be markup
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v15_Q43_a_subscript_digit_equals_the_plain_digit_at_cased_and_words(gold, out, point):
    assert at(gold, f"<p>{out}</p>", point, 0)


@pytest.mark.parametrize("gold, out", [("CO₂", "CO2"), ("H₂O", "H2O")])
def test_gate1_v15_Q43_at_text_the_subscript_costs_one_edit(gold, out):
    assert not at(gold, para(out), "text", 0) and at(gold, para(out), "text", 1)


@pytest.mark.parametrize("gold, out", [("CO₂", "CO₃"), ("CO₂", "CO3"), ("H₂O", "H3O"), ("CO2", "CO₃")])
def test_gate1_v15_Q43_a_changed_subscript_digit_fails_at_every_budget(gold, out):
    assert fails_everywhere(gold, out)


@pytest.mark.parametrize("page", ["CO₂", "H₂O", "CO<sub>2</sub>", "H<sub>2</sub>O"])
def test_gate1_v15_Q43_a_subscript_digit_is_never_a_bare_number_witness(page):
    html = f"<p>{page}</p>"  # the page may be markup: para() would escape the tag
    assert not present("2", html) and not at("2", html, "words", 0) and not at("2", html, "text", 0)


# a Code formed only by legal gold-space deletions is compared by its components, units protected
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v15d_a_gold_with_spaces_matches_the_code_formed_by_deleting_them(point):
    # the space charge (space_charged): the gold space before 40 costs 1 (the one inside `40 kg` is
    # a free unit_gap); Words passes at k1, Cased (budget 0) never
    assert at("Total 40 kg", para("Total40kg"), point, 1) == (point == "words") and not at(
        "Total 40 kg", para("Total40kg"), point, 0
    )


def test_gate1_v15d_a_changed_unit_or_digit_in_that_code_fails():
    assert fails_everywhere("Total 40 kg", "Total40mg") and fails_everywhere("Total 40 kg", "Total41kg")


# spec v1.4: a mixed number with a glued fraction glyph is one protected value with no internal
# bare-number edge;
# ASCII `1 1/2` keeps its base edges; math `$10^5$` reads like `10<sup>5</sup>`
@pytest.mark.parametrize("page, claim", [("1½", "1"), ("-1½", "1"), ("see 2¾ cups", "2")])
def test_gate1_v14_a_glued_mixed_number_exposes_no_inner_bare_number(page, claim):
    assert fails_everywhere(claim, page)


@pytest.mark.parametrize("claim", ["1", "1/2"])
def test_gate1_v14_an_ascii_mixed_number_keeps_its_base_edges(claim):
    assert present(claim, para("1 1/2"))


# superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): a math or <sup>
# exponent read like a superscript and the plain `105` never met it -> both read the glyph `10⁵` AND
# the plain `105`
@pytest.mark.parametrize("page", ["<p>$10^5$</p>", "<p>10<sup>5</sup></p>"])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_v14_a_math_exponent_reads_like_a_superscript(page, point):
    assert at("10⁵", page, point, 0) and at("105", page, point, 0) and present("105", page)
