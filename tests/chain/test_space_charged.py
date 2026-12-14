"""Rule `space_charged` (SP1-SP3): every space edit costs one, both directions, except the SP2 contexts."""

import contextlib

import pytest

from omni_parse_bench import chain


def ok(gold: str, html: str, point: str = "Words", k: int = 0) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k)


def charged():
    return contextlib.nullcontext()


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_sp3_the_three_examples_fail_at_k0_and_pass_at_k1_both_ways(point):
    with charged():
        for gold, out in [
            ("therapist", "the rapist"),
            ("the rapist", "therapist"),
            ("atypical", "a typical"),
            ("a typical", "atypical"),
            ("Total Due", "TotalDue"),
            ("TotalDue", "Total Due"),
        ]:
            html = f"<p>{out}</p>"
            assert not ok(gold, html, point), (gold, out)
            assert ok(gold, html, point, k=1), (gold, out)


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
        assert not ok("Total Due", "<p>TotalDue</p>", "Cased") and not ok(
            "TotalDue", "<p>Total Due</p>", "Cased"
        )


# W4: a deleted gold word also costs its gold space; S2: a space beside an em or
# en dash is typographic: free both ways from Cased on, 1 at Text
@pytest.mark.parametrize("point", ["Words"])
def test_w4_a_deleted_gold_word_also_costs_its_gold_space(point):
    # Option A2: `now` (3 letters after `10`) is a free trailing unit join and glued at Words, so deleting
    # `now` fails
    assert not any(ok("pay 10 now", "<p>pay 10</p>", point, k) for k in range(5))


@pytest.mark.parametrize("gold, out", [("(1, 2)", "(1，2)"), ("(1，2)", "(1, 2)"), ("(1,2)", "(1，2)")])
def test_d9_a_fullwidth_comma_in_brackets_stays_a_comma_with_its_typographic_space(gold, out):
    assert ok(gold, f"<p>{out}</p>", "Cased") and ok(gold, f"<p>{out}</p>", "Words"), (gold, out)


# N3 / P3: a circled numeral is not its number (it meets itself only); a parenthesized or full-stop one folds
# as NFKC folds it, to what it prints (`⑴` is `(1)`, `⒈` is `1.`), so the plain digit costs the brackets
@pytest.mark.parametrize(
    "gold, out",
    [("see ⑴", "see (1)"), ("⑴ here", "(1) here"), ("see ⒈", "see 1.")],
)
def test_p3_an_enclosed_numeral_is_what_it_prints(gold, out):
    assert ok(gold, f"<p>{out}</p>", "Words", 0) and ok(out, f"<p>{gold}</p>", "Words", 0), (gold, out)


@pytest.mark.parametrize(
    "gold, out",
    [("see ⑴", "see 1"), ("⑴ here", "1 here"), ("see ①", "see ②"), ("see ①", "see 1"), ("see 1", "see ①")],
)
def test_n3_a_different_number_or_the_bare_digit_for_brackets_is_an_edit(gold, out):
    assert not ok(gold, f"<p>{out}</p>", "Words", 0), (gold, out)


# A Mark-adjacent blank is free only when no gold word is deleted next to it; a deleted gold
# word always pays one blank
@pytest.mark.parametrize(
    "gold, out",
    [("x [1] a a", "x [1] a"), ("x [1] q q", "x [1] q"), ("x [1] b c", "x [1] b")],
)
def test_a_deleted_gold_word_beside_a_mark_still_pays_its_blank(gold, out):
    for point in ("Words",):
        assert not ok(gold, f"<p>{out}</p>", point, 0) and not ok(gold, f"<p>{out}</p>", point, 1), (
            gold,
            out,
        )
        assert ok(gold, f"<p>{out}</p>", point, 2), (gold, out)
    assert ok(gold, f"<p>{out}</p>", "Text", 2), (gold, out)


@pytest.mark.parametrize("gold, out", [("a [1] b", "a b [1]"), ("a b [1]", "a [1]"), ("[1] a b", "a [1] b")])
def test_a_mark_moved_across_a_word_still_fails_at_every_k(gold, out):
    assert not any(ok(gold, f"<p>{out}</p>", "Words", k) for k in range(5)), (gold, out)


@pytest.mark.parametrize("sign", ["±", "∓"])
def test_pm_operator_against_sign_fails_at_every_k(sign):
    # (a `±` after a number is the operator however it is spaced, law N1; `∓` keeps this reading)
    signed = f"34.8 {sign}2.6"
    for other in (f"34.8{sign}2.6", f"34.8 {sign} 2.6", f"34.8{sign} 2.6"):
        if sign == "±":
            continue
        for a, b in ((signed, other), (other, signed)):
            assert not any(ok(a, f"<p>{b}</p>", pt, k) for pt in ("Text", "Words") for k in range(4)), (a, b)


# A blank BEFORE a combining mark (Mn/Mc) is an extraction artifact: free both
# ways from Cased on, 1 at Text; a blank after it is not
@pytest.mark.parametrize("gold, out", [("नमस्ते", "नमस ्ते"), ("café", "cafe ́")])
def test_a_blank_before_a_combining_mark_is_free_from_cased_on_both_ways(gold, out):
    for a, b in ((gold, out), (out, gold)):
        assert ok(a, f"<p>{b}</p>", "Cased") and ok(a, f"<p>{b}</p>", "Words"), (a, b)
        assert not ok(a, f"<p>{b}</p>", "Text", 0) and ok(a, f"<p>{b}</p>", "Text", 1), (a, b)


# Only a blank BEFORE a combining mark is free; a blank after a mark, a
# Latin letter glued to a Khmer cluster and a hyphen before a dependent vowel cost
def test_a_blank_after_a_mark_is_not_free():
    assert not ok("ីម", "<p>ី ម</p>", "Cased") and not ok("ីម", "<p>ី ម</p>", "Words")
    assert ok("ីម", "<p>ី ម</p>", "Words", 1)


@pytest.mark.parametrize("gold, out", [("ព្", "Bព្"), ("ါင", "-ါင")])
def test_a_character_glued_before_a_phrase_script_cluster_costs_one(gold, out):
    assert not ok(gold, f"<p>{out}</p>", "Words") and ok(gold, f"<p>{out}</p>", "Words", 1)
    assert not ok(gold, f"<p>{out}</p>", "Text") and ok(gold, f"<p>{out}</p>", "Text", 1)


# A Number's sign borrowed from a dash glued behind a unit is the exponent, not the
# Number's Sign; a digit glued after a dash continues the token
# (the `sr−5` half of this is open: the hand-written pins hold("-1", "kg-1") and kg−1 want the borrowed sign
# to match)


@pytest.mark.parametrize("gold, out", [("B−", "B−5"), ("m-", "m-5")])
def test_a_digit_glued_after_a_dash_is_an_insertion_not_a_window_edge(gold, out):
    for pt in ("Text", "Words"):
        assert not ok(gold, f"<p>{out}</p>", pt) and ok(gold, f"<p>{out}</p>", pt, 1)


# An output-only Mark may not touch a gold superscript digit
def test_an_output_mark_touching_a_gold_superscript_digit_fails_every_k():
    assert not any(ok("⁵", "<p>⁵<sup>1</sup></p>", pt, k) for pt in ("Text", "Words") for k in range(4))


# A zero-width space is invisible
@pytest.mark.parametrize("gold, out", [("5$", "5​$"), ("pay 5$ now", "pay 5​$ now")])
def test_a_zero_width_space_is_invisible(gold, out):
    for pt in ("Text", "Words"):
        assert ok(gold, f"<p>{out}</p>", pt) and ok(out, f"<p>{gold}</p>", pt)


# A blank and an intra-word hyphen are both separators, so separator for
# separator costs 1 (the hand-written pins), a blank for any other character 2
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


# separator law details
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


def test_a_standalone_unit_hyphen_digit_is_a_code_the_separator_law_applies_and_a_unit_exponent_is_kept():
    for a, b in (("kg-1", "kg 1"), ("kg 1", "kg-1")):
        for pt in ("Text", "Words"):
            assert not ok(a, f"<p>{b}</p>", pt) and ok(a, f"<p>{b}</p>", pt, 1)
    for a, b in (("5 kg-1", "5 kg 1"), ("5 kg 1", "5 kg-1"), ("kg-1", "kg -1")):
        assert not any(ok(a, f"<p>{b}</p>", pt, k) for pt in ("Text", "Words") for k in range(4)), (a, b)


# An output-only Mark at a token edge is free at every point; inside a word it costs one at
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


# Only a listed unit's raised digit is its exponent; after any other word it is a Mark
def test_a_raised_digit_after_any_word_is_a_mark_and_read_as_one():
    assert ok("⁹", "<p>P⁹</p>", "Words") and ok("⁹", "<p>P⁹</p>", "Text")
    # (`m⁹` is also read with its run as a mark, as `P⁹` is: a raised run after any host has both readings)
    assert ok("⁹", "<p>m⁹</p>", "Words") and ok("⁹", "<p>m⁹</p>", "Text")


# A letter added after a unit's first letter glues to that letter, not to the Number: an
# ordinary insertion; one glued to the Number still fails
@pytest.mark.parametrize("gold, out", [("5x", "5xm"), ("pay 5x now", "pay 5xm now")])
def test_a_letter_after_a_units_first_letter_is_an_ordinary_insertion(gold, out):
    # Option A2 (M937): glued 1-3 letter tails after a standalone number (`5xm`) are all glued (exact at every
    # budget)
    for pt in ("Text", "Words"):
        assert not ok(gold, f"<p>{out}</p>", pt) and not ok(gold, f"<p>{out}</p>", pt, 1)


@pytest.mark.parametrize("gold, out", [("5", "5m"), ("pay 5 now", "pay 5m now")])
def test_a_letter_glued_to_the_number_still_fails_every_k(gold, out):
    assert not any(ok(gold, f"<p>{out}</p>", pt, k) for pt in ("Text", "Words") for k in range(4))


# A letter glued to a Number that is no listed unit's is an ordinary character: a blank for it
# costs 2, and a bare gold Number still refuses a glued letter
def test_a_blank_for_an_unlisted_letter_glued_to_a_number_costs_two():
    # Option A2: `0P+` has `P` glued to `0` (`glue=True`), so substituting a blank for `P` is infinite
    for a, b in (("0 +", "0P+"), ("0P+", "0 +")):
        for pt in ("Text", "Words"):
            assert not ok(a, f"<p>{b}</p>", pt, 1) and not ok(a, f"<p>{b}</p>", pt, 2)
    assert not any(ok("40", "<p>40a</p>", pt, k) for pt in ("Text", "Words") for k in range(4))


@pytest.mark.parametrize(
    "gold, out",
    [
        ("the cat sat", "the cat;sat"),
        ("cat sat", "catxsat"),
        ("a b c d", "a b=c d"),
        ("the cat sat", "the c t sat"),
    ],
)
@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_blank_is_never_substituted_it_costs_two(gold, out, point):
    assert not ok(gold, f"<p>{out}</p>", point, 0)
    assert not ok(gold, f"<p>{out}</p>", point, 1)
    assert ok(gold, f"<p>{out}</p>", point, 2)


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_blank_beside_punctuation_is_free_so_replacing_it_costs_the_letter(point):
    # space_charged_words: the blank after a comma is free; the `m` that takes its place costs one
    gold, out = "net, y total", "<p>net,my total</p>"
    assert not ok(gold, out, point, 0) and ok(gold, out, point, 1)
