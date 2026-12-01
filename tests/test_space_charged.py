"""Measurement switch `space_charged` (SP1-SP3): every space edit costs one, both directions, except the SP2
contexts."""

from __future__ import annotations

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):  # `all` leaves the measurement switch off
        yield


def ok(gold: str, html: str, point: str = "Words", k: int = 0) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k)


def charged():
    return switches.using(space_charged=True)


# 1.10.0 (Hunter 03:45): part of `all`; was a measurement switch
def test_all_turns_the_space_charge_on_and_none_leaves_it_off():
    assert switches.on("space_charged")
    with switches.set_all(False):
        assert not switches.on("space_charged")


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_sp3_the_three_examples_fail_at_k0_and_pass_at_k1_both_ways(point):
    with charged():
        for gold, out in [("therapist", "the rapist"), ("the rapist", "therapist"), ("atypical", "a typical"),
                          ("a typical", "atypical"), ("Total Due", "TotalDue"), ("TotalDue", "Total Due")]:
            html = f"<p>{out}</p>"
            assert not ok(gold, html, point), (gold, out)
            assert ok(gold, html, point, k=1), (gold, out)


def test_off_the_gold_space_is_still_free():
    with switches.using(space_charged=False):
        assert ok("Total Due", "<p>TotalDue</p>") and not ok("TotalDue", "<p>Total Due</p>")


def test_a_space_beside_a_mark_stays_free():
    with charged():
        assert ok("Smith and Jones", "<p>Smith<sup>1</sup> and Jones</p>")
        assert ok("Smith and Jones", "<p>Smith [2] and Jones</p>")


def test_han_kana_spaces_stay_free():
    with charged():
        assert ok("日本語です", "<p>日本語 です</p>") and ok("日本語 です", "<p>日本語です</p>")
        assert ok("東京 Tokyo", "<p>東京Tokyo</p>") and ok("東京Tokyo", "<p>東京 Tokyo</p>")


def test_a_space_in_a_currency_quantity_stays_free():
    with charged():
        assert ok("$ 45", "<p>$45</p>") and ok("$45", "<p>$ 45</p>")


def test_a_break_and_a_line_end_wrap_stay_free():
    with charged():
        assert ok("a b", "<p>a</p><p>b</p>") and ok("a b", "<p>a<br>b</p>")
        assert ok("selfaware", "<p>self-<br>aware</p>")


def test_an_ordinary_inner_space_costs_one_between_words():
    with charged():
        assert not ok("cat dog", "<p>catdog</p>") and ok("cat dog", "<p>catdog</p>", k=1)


def test_a_cased_claim_has_no_budget_so_the_dropped_space_fails_there():
    with charged():
        assert (
            not ok("Total Due", "<p>TotalDue</p>", "Cased")
            and not ok("TotalDue", "<p>Total Due</p>", "Cased")
        )


# 03:45 rulings (1117): (2) W4: a deleted gold word also costs its gold space; (4) S2: a space beside an em or
# en dash is typographic: free both ways from Cased on, 1 at Text
@pytest.mark.parametrize("point", ["Words"])
def test_w4_a_deleted_gold_word_also_costs_its_gold_space(point):
    assert (
        not any(ok("pay 10 now", "<p>pay 10</p>", point, k) for k in range(4))
        and ok("pay 10 now", "<p>pay 10</p>", point, 4)
    )


@pytest.mark.parametrize("dash", ["—", "–"])
@pytest.mark.parametrize(
    "gold, out",
    [("yes{d}no", "yes {d} no"), ("yes {d} no", "yes{d}no"), ("a {d}", "a{d} b"), ("a{d}", "a {d} b")],
)
def test_s2_a_space_beside_an_em_or_en_dash_is_free_from_cased_on_and_costs_one_at_text(gold, out, dash):
    gold, out = gold.format(d=dash), out.format(d=dash)
    assert ok(gold, f"<p>{out}</p>", "Cased") and ok(gold, f"<p>{out}</p>", "Words"), (gold, out)
    assert not ok(gold, f"<p>{out}</p>", "Text", 0) and ok(gold, f"<p>{out}</p>", "Text", 2), (gold, out)



# 1117 (SP/C11 family): a space beside fullwidth CJK punctuation is typographic: free both ways from Cased on,
# one at Text (D9 stays)
@pytest.mark.parametrize("mark", ["，", "。", "；", "：", "！", "？", "、"])
@pytest.mark.parametrize(
    "gold, out", [("a{m}b", "a{m} b"), ("a{m} b", "a{m}b"), ("a {m}b", "a{m}b"), ("a{m}b", "a {m}b")],
)
def test_a_space_beside_fullwidth_punctuation_is_free_from_cased_on_both_ways(gold, out, mark):
    gold, out = gold.format(m=mark), out.format(m=mark)
    assert ok(gold, f"<p>{out}</p>", "Cased") and ok(gold, f"<p>{out}</p>", "Words"), (gold, out)
    assert not ok(gold, f"<p>{out}</p>", "Text", 0) and ok(gold, f"<p>{out}</p>", "Text", 1), (gold, out)


@pytest.mark.parametrize("gold, out", [("(1, 2)", "(1，2)"), ("(1，2)", "(1, 2)"), ("(1,2)", "(1，2)")])
def test_d9_a_fullwidth_comma_in_brackets_stays_a_comma_with_its_typographic_space(gold, out):
    assert ok(gold, f"<p>{out}</p>", "Cased") and ok(gold, f"<p>{out}</p>", "Words"), (gold, out)


# N3 (spec-ref 550f8e1, 1117): an enclosed numeral glyph is never substituted by another character; deleting
# it and its blank is the only route (k2)
@pytest.mark.parametrize(
    "gold, out", [("see ⑴", "see (1)"), ("⑴ here", "(1) here"), ("see ①", "see 1"), ("see ⒈", "see 1.")],
)
def test_n3_an_enclosed_numeral_glyph_is_never_substituted(gold, out):
    assert not any(ok(gold, f"<p>{out}</p>", "Words", k) for k in range(2)), (gold, out)
    assert ok(gold, f"<p>{out}</p>", "Words", 2) or ok(gold, f"<p>{out}</p>", "Words", 4), (gold, out)


# 1117 02:30 (2): a Mark-adjacent blank is free only when no gold word is deleted next to it; a deleted gold
# word always pays one blank
@pytest.mark.parametrize(
    "gold, out", [("x [1] a a", "x [1] a"), ("x [1] q q", "x [1] q"), ("x [1] b c", "x [1] b")],
)
def test_a_deleted_gold_word_beside_a_mark_still_pays_its_blank(gold, out):
    for point in ("Words",):
        assert (
            not ok(gold, f"<p>{out}</p>", point, 0) and not ok(gold, f"<p>{out}</p>", point, 1)
        ), (gold, out)
        assert ok(gold, f"<p>{out}</p>", point, 2), (gold, out)
    assert ok(gold, f"<p>{out}</p>", "Text", 2), (gold, out)


@pytest.mark.parametrize("gold, out", [("a [1] b", "a b [1]"), ("a b [1]", "a [1]"), ("[1] a b", "a [1] b")])
def test_a_mark_moved_across_a_word_still_fails_at_every_k(gold, out):
    assert not any(ok(gold, f"<p>{out}</p>", "Words", k) for k in range(5)), (gold, out)


# 1117 02:35: no special case for a claim of Marks only: '[1] [1]' ~ '[1][1]' is T1 C0 W0 both ways, as 'a [1]
# [1]' is
@pytest.mark.parametrize(
    "gold, out",
    [("[1] [1]", "[1][1]"), ("[1][1]", "[1] [1]"), ("[1] [2]", "[1][2]"), ("a [1] [1]", "a [1][1]")],
)
def test_a_claim_of_marks_only_prices_its_blanks_as_any_other(gold, out):
    assert not ok(gold, f"<p>{out}</p>", "Text", 0) and ok(gold, f"<p>{out}</p>", "Text", 1), (gold, out)
    assert ok(gold, f"<p>{out}</p>", "Cased") and ok(gold, f"<p>{out}</p>", "Words"), (gold, out)


# 1117 02:25: between two Numbers, ± (and ∓) is a Sign ONLY when glued to the right Number with a blank on its
# left ('34.8 ±2.6'); every other spacing is an operator, free between operator forms from Cased on and 1 per
# blank at Text; operator vs Sign fails at every k
@pytest.mark.parametrize("sign", ["±", "∓"])
def test_pm_operator_forms_are_free_from_cased_on_and_cost_a_blank_each_at_text(sign):
    forms = [f"34.8{sign}2.6", f"34.8 {sign} 2.6", f"34.8{sign} 2.6"]
    cost = {forms[0]: 0, forms[1]: 2, forms[2]: 1}
    for a in forms:
        for b in forms:
            if a == b:
                continue
            assert ok(a, f"<p>{b}</p>", "Cased") and ok(a, f"<p>{b}</p>", "Words"), (a, b)
            d = abs(cost[a] - cost[b])
            assert not ok(a, f"<p>{b}</p>", "Text", d - 1) and ok(a, f"<p>{b}</p>", "Text", d), (a, b, d)


@pytest.mark.parametrize("sign", ["±", "∓"])
def test_pm_operator_against_sign_fails_at_every_k(sign):
    signed = f"34.8 {sign}2.6"
    for other in (f"34.8{sign}2.6", f"34.8 {sign} 2.6", f"34.8{sign} 2.6"):
        for a, b in ((signed, other), (other, signed)):
            assert not any(ok(a, f"<p>{b}</p>", pt, k) for pt in ("Text", "Words") for k in range(4)), (a, b)


# 1117 02:10 rule 5 / grid1 L2: a blank BEFORE a combining mark (Mn/Mc) is an extraction artefact: free both
# ways from Cased on, 1 at Text; a blank after it is not
@pytest.mark.parametrize("gold, out", [("नमस्ते", "नमस ्ते"), ("café", "cafe ́")])
def test_a_blank_before_a_combining_mark_is_free_from_cased_on_both_ways(gold, out):
    for a, b in ((gold, out), (out, gold)):
        assert ok(a, f"<p>{b}</p>", "Cased") and ok(a, f"<p>{b}</p>", "Words"), (a, b)
        assert not ok(a, f"<p>{b}</p>", "Text", 0) and ok(a, f"<p>{b}</p>", "Text", 1), (a, b)


# 1117 02:50 grid1 L1: a blank is never substituted by a character (or the reverse): delete + insert = 2
# edits, at Text and Words
@pytest.mark.parametrize("gold, out", [
    ("the cat sat", "the cat;sat"), ("cat sat", "catxsat"), ("net, y total", "net,my total"),
    ("a b c d", "a b=c d"), ("the cat sat", "the c t sat"),
])
@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_blank_is_never_substituted_it_costs_two(gold, out, point):
    assert not ok(gold, f"<p>{out}</p>", point, 0)
    assert not ok(gold, f"<p>{out}</p>", point, 1)
    assert ok(gold, f"<p>{out}</p>", point, 2)


# 1117 02:50 grid1 L2 (negative half): only a blank BEFORE a combining mark is free; a blank after a mark, a
# Latin letter glued to a Khmer cluster and a hyphen before a dependent vowel cost
def test_a_blank_after_a_mark_is_not_free():
    assert not ok("ីម", "<p>ី ម</p>", "Cased") and not ok("ីម", "<p>ី ម</p>", "Words")
    assert ok("ីម", "<p>ី ម</p>", "Words", 1)


@pytest.mark.parametrize("gold, out", [("ព្", "Bព្"), ("ါင", "-ါင")])
def test_a_character_glued_before_a_phrase_script_cluster_costs_one(gold, out):
    assert not ok(gold, f"<p>{out}</p>", "Words") and ok(gold, f"<p>{out}</p>", "Words", 1)
    assert not ok(gold, f"<p>{out}</p>", "Text") and ok(gold, f"<p>{out}</p>", "Text", 1)


# 1117 02:50 grid1 L3: a Number's sign borrowed from a dash glued behind a unit is the exponent, not the
# Number's Sign; a digit glued after a dash continues the token
# (the `sr−5` half of L3 is open with 1117: Hunter's pins hold("-1", "kg-1") and kg−1 want the borrowed sign
# to match)


@pytest.mark.parametrize("gold, out", [("B−", "B−5"), ("m-", "m-5")])
def test_a_digit_glued_after_a_dash_is_an_insertion_not_a_window_edge(gold, out):
    for pt in ("Text", "Words"):
        assert not ok(gold, f"<p>{out}</p>", pt) and ok(gold, f"<p>{out}</p>", pt, 1)


# 1117 02:50 grid1 L4: an output-only Mark may not touch a gold superscript digit
def test_an_output_mark_touching_a_gold_superscript_digit_fails_every_k():
    assert not any(ok("⁵", "<p>⁵<sup>1</sup></p>", pt, k) for pt in ("Text", "Words") for k in range(4))


# 1117 02:50 grid1 L7: a zero-width space is invisible
@pytest.mark.parametrize("gold, out", [("5$", "5​$"), ("pay 5$ now", "pay 5​$ now")])
def test_a_zero_width_space_is_invisible(gold, out):
    for pt in ("Text", "Words"):
        assert ok(gold, f"<p>{out}</p>", pt) and ok(out, f"<p>{gold}</p>", pt)


# 1117 03:00: the law behind L1: a blank and an intra-word hyphen are both separators, so separator for
# separator costs 1 (Hunter's B5 pins), a blank for any other character 2
@pytest.mark.parametrize(
    "gold, out",
    [
        ("COVID-19 cases", "COVID 19 cases"),
        ("COVID 19 cases", "COVID-19 cases"),
        ("cat-sat", "cat sat"),
        ("cat sat", "cat-sat"),
    ],
)
def test_a_blank_and_a_hyphen_are_both_separators_one_edit(gold, out):
    for pt in ("Text", "Words"):
        assert not ok(gold, f"<p>{out}</p>", pt) and ok(gold, f"<p>{out}</p>", pt, 1)


# 1117 03:05: separator law details
@pytest.mark.parametrize("hyphen", ["‐", "‑"])
def test_the_unicode_hyphens_are_separators(hyphen):
    for gold, out in ((f"COVID{hyphen}19", "COVID 19"), ("COVID 19", f"COVID{hyphen}19")):
        for pt in ("Text", "Words"):
            assert not ok(gold, f"<p>{out}</p>", pt) and ok(gold, f"<p>{out}</p>", pt, 1)


@pytest.mark.parametrize("dash", ["–", "—"])
def test_an_en_or_em_dash_is_no_separator_a_blank_for_it_costs_two(dash):
    for gold, out in ((f"COVID{dash}19", "COVID 19"), ("COVID 19", f"COVID{dash}19")):
        for pt in ("Text", "Words"):
            assert not ok(gold, f"<p>{out}</p>", pt, 1) and ok(gold, f"<p>{out}</p>", pt, 2)


def test_a_standalone_unit_hyphen_digit_is_a_code_the_separator_law_applies_and_a_unit_exponent_is_protected(
):
    for a, b in (("kg-1", "kg 1"), ("kg 1", "kg-1")):
        for pt in ("Text", "Words"):
            assert not ok(a, f"<p>{b}</p>", pt) and ok(a, f"<p>{b}</p>", pt, 1)
    for a, b in (("5 kg-1", "5 kg 1"), ("5 kg 1", "5 kg-1"), ("kg-1", "kg -1")):
        assert not any(ok(a, f"<p>{b}</p>", pt, k) for pt in ("Text", "Words") for k in range(4)), (a, b)


# 1117 02:55 (a): an output-only Mark at a token edge is free at every point; inside a word it costs one at
# every point
@pytest.mark.parametrize(
    "gold, out",
    [("Revenue rose", "Revenue<sup>1</sup> rose"), ("net income rose", "net income<sup>2</sup> rose")],
)
def test_an_output_mark_at_a_token_edge_is_free_at_every_point(gold, out):
    for pt in ("Text", "Cased", "Words"):
        assert ok(gold, f"<p>{out}</p>", pt)


@pytest.mark.parametrize(
    "gold, out",
    [("as", "a<sup>1</sup>s"), ("a7", "a<sup>1</sup>7"), ("the cat sat", "the c<sup>1</sup>at sat")],
)
def test_an_output_mark_inside_a_word_costs_one_at_every_point(gold, out):
    for pt in ("Text", "Words"):
        assert not ok(gold, f"<p>{out}</p>", pt) and ok(gold, f"<p>{out}</p>", pt, 1)


# 1117 03:10 L6: only a listed unit's raised digit is its exponent; after any other word it is a Mark
def test_a_raised_digit_after_an_unlisted_word_is_a_mark_a_listed_unit_s_is_an_exponent():
    assert ok("⁹", "<p>P⁹</p>", "Words") and ok("⁹", "<p>P⁹</p>", "Text")
    assert not any(ok("⁹", "<p>m⁹</p>", pt, k) for pt in ("Text", "Words") for k in range(4))


# 1117 02:55 (b): a letter added after a unit's first letter glues to that letter, not to the Number: an
# ordinary insertion; one glued to the Number still fails
@pytest.mark.parametrize("gold, out", [("5x", "5xm"), ("pay 5x now", "pay 5xm now")])
def test_a_letter_after_a_units_first_letter_is_an_ordinary_insertion(gold, out):
    for pt in ("Text", "Words"):
        assert not ok(gold, f"<p>{out}</p>", pt) and ok(gold, f"<p>{out}</p>", pt, 1)


@pytest.mark.parametrize("gold, out", [("5", "5m"), ("pay 5 now", "pay 5m now")])
def test_a_letter_glued_to_the_number_still_fails_every_k(gold, out):
    assert not any(ok(gold, f"<p>{out}</p>", pt, k) for pt in ("Text", "Words") for k in range(4))


# 1117 03:10 L6: a letter glued to a Number that is no listed unit's is an ordinary character: a blank for it
# costs 2, and a bare gold Number still refuses a glued letter
def test_a_blank_for_an_unlisted_letter_glued_to_a_number_costs_two():
    for a, b in (("0 +", "0P+"), ("0P+", "0 +")):
        for pt in ("Text", "Words"):
            assert not ok(a, f"<p>{b}</p>", pt, 1) and ok(a, f"<p>{b}</p>", pt, 2)
    assert not any(ok("40", "<p>40a</p>", pt, k) for pt in ("Text", "Words") for k in range(4))
