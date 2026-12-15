"""Gate 1: acceptance rows of the quantity rules that no earlier gate1 file states. Verdicts are the
rules' own; each parametrization names the row it comes from. Marked `spec-v1`."""

import pytest

from metamorphic.gate1 import absent, at, number, order, para, present

pytestmark = pytest.mark.row("spec-v1")
POINTS = ["text", "cased", "words"]
BUDGETS = [0, 1, 2, 3]


def fails_everywhere(gold, out):
    return all(not at(gold, para(out), p, k) for p in POINTS for k in BUDGETS) and all(
        not present(gold, para(out), k) for k in BUDGETS
    )


# §5 `4.8` rows (R12/R19/U1/U5): a bare number fails on a qualified or longer quantity, passes
# before prose and a final dot
@pytest.mark.parametrize("out", ["4.80", "4.80 in stock", "14.8 kg", "$4.85"])
def test_gate1_spec_a_bare_number_fails_on_a_longer_quantity(out):
    assert fails_everywhere("4.8", out)
    assert not number("4.8", para(out))


@pytest.mark.parametrize("out", ["4.8 %", "4.8kg", "$4.8", "4.8%"])
def test_gate1_spec_a_bare_number_is_found_in_a_qualified_quantity(out):
    # Expected-flip: A2, reader.md:166
    want = out != "4.8kg"
    assert (
        present("4.8", para(out)) is want
        and at("4.8", para(out), "words") is want
        and number("4.8", para(out)) is want
    )


@pytest.mark.parametrize("out", ["4.8 in stock", "4.8.", "Total is 4.8. Next"])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_spec_a_bare_number_passes_before_prose_or_a_final_dot(out, point):
    assert at("4.8", para(out), point) and present("4.8", para(out)) and number("4.8", para(out))
    assert order("alpha", "4.8", f"<p>alpha</p>{para(out)}")


# §5 U7: 1,000 vs 1000 and 1, 000 fail at all k; the comma-space list case
@pytest.mark.parametrize(
    "gold, out",
    [("1,000", "1000"), ("1000", "1,000"), ("1,000", "1, 000"), ("1, 240", "1,240"), ("1,240", "1, 240")],
)
def test_gate1_spec_U7_a_grouped_number_differs_from_its_ungrouped_or_spaced_form_at_every_budget(gold, out):
    assert fails_everywhere(gold, out)


@pytest.mark.parametrize("gold, out", [("(1.13, 3.99)", "(1.13,3.99)")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_spec_U7_a_list_comma_space_may_be_deleted_in_the_gold(gold, out, point):
    assert at(gold, para(out), point, 0)


@pytest.mark.parametrize("gold, out", [("(1.13,3.99)", "(1.13, 3.99)")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_spec_U7_an_inserted_list_space_is_free(gold, out, point):
    # a space next to punctuation is free both ways, so an inserted blank after the comma costs nothing
    assert at(gold, para(out), point, 0)


# §5 U5: a year is no edge inside a longer date; §9 `5 %` on `3,5 %`; `250` on `1 250 300` keeps its edge
@pytest.mark.parametrize(
    "gold, out", [("2024", "12/03/2024"), ("2024", "12-03-2024"), ("5 %", "3,5 %"), ("5%", "3,5%")]
)
def test_gate1_spec_U5_a_standalone_number_fails_inside_a_date_or_a_comma_number(gold, out):
    assert fails_everywhere(gold, out)


@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_spec_R2_a_space_grouped_number_keeps_the_bare_component_edge(point):
    assert at("250", para("1 250 300"), point) and present("250", para("1 250 300"))


# §5 U8 / §4 Q37-38: a letter-digit seam is no claim edge
@pytest.mark.parametrize(
    "gold, out", [("40", "Total40"), ("2023", "FY2023"), ("40", "40a"), ("2023", "2023b")]
)
def test_gate1_spec_U8_a_digit_run_fails_inside_a_longer_identifier_at_every_budget(gold, out):
    assert fails_everywhere(gold, out)


# §9: `p<.05` exposes `.05`, `Fig.5` exposes `5`; `.5` needs the dot
@pytest.mark.parametrize("page, claim", [("p<.05", ".05"), ("Fig.5", "5"), ("see Fig.5 here", "5")])
def test_gate1_spec_9_a_leading_dot_core_and_a_digit_after_punctuation_are_edges(page, claim):
    assert present(claim, para(page)) and at(claim, para(page), "words")


# §9: exponents: `100 m2` vs `100 m²` pass at Cased/Words, `m2` vs `m3` fails; `12 V` vs `12 W`
# fails at every k
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_spec_9_a_glued_exponent_digit_equals_the_superscript_for_length_units(point):
    assert at("100 m2", para("100 m²"), point) and at("100 m²", para("100 m2"), point)


@pytest.mark.parametrize(
    "gold, out", [("m2", "m3"), ("100 m2", "100 m3"), ("100 m²", "100 m"), ("12 V", "12 W"), ("12 W", "12 V")]
)
def test_gate1_spec_9_a_changed_or_dropped_exponent_or_aligned_unit_fails_at_every_budget(gold, out):
    assert fails_everywhere(gold, out)


# §4: positive exponent digits are never exposed to a bare number claim
@pytest.mark.parametrize("page", ["kg<sup>2</sup>", "per m²", "x kg<sup>3</sup> y"])
def test_gate1_spec_4_a_positive_exponent_digit_is_not_a_bare_number(page):
    claim = "2" if "2" in page else "3"
    assert not present(claim, f"<p>{page}</p>") and not number(claim, f"<p>{page}</p>")


# §9: a maximal CJK magnitude run is protected
@pytest.mark.parametrize("gold, out", [("3千", "3千万"), ("3千万", "3千")])
def test_gate1_spec_9_a_magnitude_run_is_maximal(gold, out):
    assert fails_everywhere(gold, out)


# §9: the exponent marker folds at Words only; sign and digits are protected
def test_gate1_spec_9_exponent_marker_case_folds_at_words_only():
    assert at("1.2e-5", para("1.2E-5"), "words", 0) and at("1.2E-5", para("1.2e-5"), "words", 0)
    assert not at("1.2e-5", para("1.2E-5"), "cased", 0) and not at("1.2e-5", para("1.2E-5"), "text", 0)


@pytest.mark.parametrize("out", ["1.2e-6", "1.2e5", "1.2e+5", "1.3e-5", "1.2E-6"])
def test_gate1_spec_9_exponent_sign_and_digits_are_protected(out):
    assert fails_everywhere("1.2e-5", out)


# §9: `-1` / `1` against `W·K-1` and `K-1s` (R16) are in test_gate1_R16.py; absent reads the same parse
def test_gate1_spec_absent_a_bare_number_reading_is_absent_from_a_qualified_page():
    reading = "Total revenue grew by 4.8"
    assert absent(reading, para("Total revenue grew by 4.8%")) and absent(
        reading, para("Total revenue grew by $4.8")
    )
    assert not absent(reading, para("Total revenue grew by 4.8."))


# amendment v1.1: a P unit binds through an operator only for a non-P unit after it, an exponent, or
# a pinned compound
@pytest.mark.parametrize("out", ["5 A/B tests", "see 5 A/B tests here"])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_spec_v11_a_bare_number_passes_before_an_a_over_b_prose_pair(out, point):
    assert at("5", para(out), point) and present("5", para(out)) and number("5", para(out))


@pytest.mark.parametrize("out", ["5 m/s", "5 km/h", "5 m/s2"])
def test_gate1_spec_v11_a_pinned_compound_unit_binds_and_a_bare_number_is_its_number_part(out):
    assert present("5", para(out)) and at("5", para(out), "words")  # (was: fails everywhere, M302)


# amendment v1.2 A1: the Words fold on a unit is add-only; a unit-qualified quantity still needs the
# unit, but a spelling that
# resolves only by fold never blocks a bare gold number that already passes before an unresolved
# word (`775` before `NM`)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_spec_v12_a_bare_number_passes_before_a_unit_spelling_that_only_folds(point):
    assert at("775", para("775 NM"), point, 0) and present("775", para("775 NM"))


# amendment v1.2 B3: two-digit decades need a leading apostrophe; bare `80s`, `30s` stay seconds quantities
@pytest.mark.parametrize("out", ["in the '80s", "the '90s were", "back in the \u201980s"])
def test_gate1_spec_v12_a_two_digit_decade_with_an_apostrophe_exposes_its_number(out):
    # Expected-flip: A2, reader.md:166
    claim = "80" if "80" in out else "90"
    assert not present(claim, para(out)) and not at(claim, para(out), "words")


@pytest.mark.parametrize("out, claim", [("timeout 30s", "30"), ("wait 80s then", "80"), ("took 45s", "45")])
def test_gate1_spec_v12_a_bare_two_digit_s_is_seconds_so_the_bare_number_fails(out, claim):
    assert fails_everywhere(claim, out)


@pytest.mark.parametrize(
    "out, claim", [("the 1990s", "1990"), ("timeout 1200s", "1200"), ("in the 2000s", "2000")]
)
def test_gate1_spec_v12_a_four_digit_decade_exposes_its_number(out, claim):
    # Expected-flip: A2, reader.md:166
    assert not present(claim, para(out)) and not at(claim, para(out), "words")


def test_gate1_spec_v12_a_decade_candidate_keeps_the_seconds_reading_equal():
    assert at("1200 s", para("1200s"), "words", 0) and at("1200s", para("1200 s"), "words", 0)
