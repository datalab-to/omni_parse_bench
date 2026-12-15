"""Gate 1, rows found after the first pass: B15 (exponent letter case), B16 (NUL), B17 (line-start
bullet), B7b (`7,2016`),
B9 leader (a run of em dashes is free in length), B19 (`x[2] and y` on `x and y`), B20 (`12 4` on
`12[3] 4`, no rule yet:
the legacy verdict is asserted), and the mutation survivors M1 (`4.8` vs `4.8%`), M2 (unit case), M3
(a bare signed number
in order args). Sources: the Gate 0 triage, the documented rules, the mutation report."""

import pytest

from metamorphic.gate1 import at, order, para, present

# ---- B15 (spec v1 §2.2, R3 reconciled 7): the letter of an exponent folds at Words only, the
# digits and the sign never
EXP = [
    ("0E0", "0e0"),
    ("0e0", "0E0"),
    ("1E5 kg", "1e5 kg"),
    ("1.5E-3", "1.5e-3"),
    ("1.5e-3", "1.5E-3"),
    ("Total 2.5E4 here", "Total 2.5e4 here"),
    ("6.02E23", "6.02e23"),
]


@pytest.mark.row("B15")
@pytest.mark.parametrize("gold, out", EXP)
def test_gate1_B15_exponent_letter_case_is_free_at_words(gold, out):
    assert at(gold, para(out), "words")


@pytest.mark.row("B15")
@pytest.mark.parametrize("gold, out", EXP)
@pytest.mark.parametrize("point", ["text", "cased"])
def test_gate1_B15_exponent_letter_case_is_kept_at_text_and_cased(gold, out, point):
    assert not at(gold, para(out), point)
    assert not present(gold, para(out), exact=True)


@pytest.mark.row("B15")
@pytest.mark.parametrize("gold, out", EXP)
def test_gate1_B15_present_and_order(gold, out):
    assert present(gold, para(out))
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}")


@pytest.mark.row("B15")
@pytest.mark.parametrize(
    "gold, out",
    [
        ("1e-3", "1E+3"),
        ("1.5E-3", "1.5e3"),
        ("1E5", "1e6"),
        ("0E0", "0e1"),
        ("1.5E-3", "1.5e-4"),
        ("1E5 kg", "1e5 mg"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B15_guard_a_changed_exponent_digit_sign_or_unit_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)


# ---- B16 / R11 / O1: a NUL is a deleted control, it creates no boundary: `re\x00sign` reads `resign`
@pytest.mark.row("B16")
@pytest.mark.parametrize("page", ["<p>re\x00sign</p>", "<p>re\x00\x00sign</p>", "<p>re\x07sign</p>"])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B16_a_nul_is_deleted_so_the_word_reads_whole(page, point):
    assert at("resign", page, point) and present("resign", page)


@pytest.mark.row("B16")
@pytest.mark.parametrize("page", ["<p>re\x00sign</p>", "<p>re\x00\x00sign</p>"])
@pytest.mark.parametrize("gold", ["sign", "re"])
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_B16_a_nul_makes_no_boundary_so_a_part_of_the_word_is_not_a_witness(gold, page, k):
    assert not present(gold, page, k)


@pytest.mark.row("B16")
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_B16_R11_a_gold_space_deleted_before_a_nul_separated_word_costs_one(point):
    # The NUL is dropped, so the page reads `resign` and the deleted gold space between two
    # letters costs 1 (the space charge, `space_charged`): it fails at budget 0 and passes at budget
    # 1 (Cased runs at 0 only).
    assert not at("re sign", "<p>re\x00sign</p>", point)
    if point == "words":
        assert at("re sign", "<p>re\x00sign</p>", point, 1)


@pytest.mark.row("B16")
def test_gate1_B16_R11_text_keeps_the_gold_space():
    assert not at("re sign", "<p>re\x00sign</p>", "text", 0)


@pytest.mark.row("B16")
@pytest.mark.parametrize("page", ["<p>Total 4\x001</p>", "<p>Total 41</p>"])
def test_gate1_B16_a_nul_inside_a_number_does_not_split_it(page):
    assert present("Total 41", page) and not present("Total 42", page)


@pytest.mark.row("B16")
def test_gate1_B16_guard_the_plain_word_still_passes():
    assert present("resign", "<p>resign</p>")


# ---- B17: a bullet at the start of a line is page text, as inline
BULLET_PAGES = [
    "<p>P.O. BOX 2000</p><p>• CORTLAND, NY 13045-0900</p>",
    "<p>P.O. BOX 2000 • CORTLAND, NY 13045-0900</p>",
]


@pytest.mark.row("B17")
@pytest.mark.parametrize("page", BULLET_PAGES)
def test_gate1_B17_a_gold_with_the_bullet_is_found_at_a_line_start_and_inline(page):
    assert present("P.O. BOX 2000 • CORTLAND, NY 13045-0900", page)
    assert present("• CORTLAND, NY 13045-0900", page)
    assert order("P.O. BOX 2000", "• CORTLAND, NY 13045-0900", page)


@pytest.mark.row("B17")
def test_gate1_B17_a_gold_without_the_bullet_is_found_when_the_bullet_starts_the_line():
    assert present("P.O. BOX 2000 CORTLAND, NY 13045-0900", BULLET_PAGES[0])
    assert present("CORTLAND, NY 13045-0900", BULLET_PAGES[0])


@pytest.mark.row("B17")
@pytest.mark.parametrize(
    "gold, page",
    [
        ("P.O. BOX 2000 • CORTLAND, NY 13045-0900", "<p>P.O. BOX 2000</p><p>• CORTLAND, NY 13045-0901</p>"),
        ("P.O. BOX 2000 CORTLAND", BULLET_PAGES[1]),
        ("P.O. BOX 2000 • CORTLAND", "<p>P.O. BOX 2000 CORTLAND</p>"),
    ],
)
@pytest.mark.parametrize("k", [0])
def test_gate1_B17_guard_an_inline_bullet_is_text_and_a_changed_digit_fails(gold, page, k):
    assert not present(gold, page, k)


# ---- B7b: `7,2016` is one protected span (decimal role); a changed separator is a role change
@pytest.mark.row("B7b")
@pytest.mark.parametrize(
    "gold, out",
    [
        ("rate 7,2016 per", "rate 7;2016 per"),
        ("on 7,2016 and", "on 7 2016 and"),
        ("June 7,2016", "June 7;2016"),
        ("June 7, 2016", "June 7,2016"),
        ("June 7,2016", "June 7, 2016"),
        ("rate 1,022508 per", "rate 1, 022508 per"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B7b_a_changed_or_spaced_separator_inside_the_span_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)
    assert not at(gold, para(out), "words", k) and not at(gold, para(out), "text", k)


@pytest.mark.row("B7b")
@pytest.mark.parametrize("gold", ["rate 7,2016 per", "June 7,2016", "rate 1,022508 per"])
def test_gate1_B7b_guard_the_span_as_written_passes(gold):
    assert present(gold, para(gold))


@pytest.mark.row("B7b")
@pytest.mark.parametrize(
    "gold, out",
    [
        ("on 7,2016 and", "on 7,2017 and"),
        ("on 7,2016 and", "on 7,20 16 and"),
        ("on 7,2016 and", "on 7,201 and"),
        ("on 7,2016 and", "on 8,2016 and"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B7b_guard_one_changed_digit_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)


# ---- B9 leader: a run of em dashes (3 or more items) is free in length
def dashes(n, c="—"):
    return " ".join([c] * n)


@pytest.mark.row("B9")
@pytest.mark.parametrize("c", ["—", "―", "-"])
@pytest.mark.parametrize("gn", [4, 6, 8])
@pytest.mark.parametrize("on", [0, 4, 5, 8])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_B9_leader_a_run_of_dashes_keeps_its_free_length(c, gn, on, point):
    gold = f"Total {dashes(gn, c)} 12"
    out = f"Total {dashes(on, c)} 12" if on else "Total 12"
    assert at(gold, para(out), point)


@pytest.mark.row("B9")
@pytest.mark.parametrize(
    "gold, out", [("Total — — — — 12", "Total — — — — 13"), ("Total — — — — 12", "Totel — — — — 12")]
)
@pytest.mark.parametrize("k", [0])
def test_gate1_B9_leader_guard_the_text_around_the_run_is_still_compared(gold, out, k):
    assert not present(gold, para(out), k)


# ---- B19 / B20: a footnote mark on the page is free, but a gold mark is compared and never joins digits
@pytest.mark.row("B19")
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B19_a_gold_with_a_bracket_mark_fails_on_a_page_that_has_none(k):
    assert present("x[2] and y", para("x[2] and y"), k)
    assert not present("x[2] and y", para("x and y"), k)
    assert not present("x[2] and y", para("x[3] and y"), k)


@pytest.mark.row("B19")
@pytest.mark.parametrize(
    "gold, out",
    [("x[2] and y", "x and y"), ("Smith [12] and Jones", "Smith and Jones"), ("see [3] here", "see here")],
)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B19_the_marks_of_the_gold_are_compared_at_every_point(gold, out, point):
    assert not at(gold, para(out), point)


@pytest.mark.row("B20")
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_B20_a_mark_between_digits_is_not_a_space(k):
    # legacy (tests/scorers/test_runners.py): gold `12 4` fails on `12[3] 4`, and `124` fails on
    # `12[3]4`. No rule states it yet.
    assert not present("12 4", para("12[3] 4"), k)
    assert not present("124", para("12[3]4"), k)


# ---- M1: a unit, currency or percent that the gold lacks (C11, R7)
@pytest.mark.row("M1")
@pytest.mark.parametrize("gold, out", [("4.8", "4.8%"), ("4.8", "(4.8%)"), ("4.8", "$4.8")])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_M1_a_bare_gold_number_is_found_when_the_page_adds_a_unit_percent_or_currency(gold, out, k):
    assert present(gold, para(out), k)  # (was: fails, superseded by number_in_qty, M302)
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


# ---- M2 / U1 (spec v1): exact distinct unit IDs never merge, at any point; Words folds a spelling
# only when it is
# not itself an exact unit and its fold names exactly one unit (`KG` -> `kg`; not `gb`: GB and Gb).
# Later signed rule (chain.md,
# all-caps unit carries no case): an all-caps page unit is read as each member of its case-fold set,
# so the gold `mm` is found in the
# page `MM` (and `nm` in `NM`); the gold `MM` is not found in the page `mm`
UNIT_DISTINCT = [
    ("70μA", "70μF"),
    ("5mV", "5MV"),
    ("3Mb", "3mb"),
    ("2pF", "2PF"),
    ("5 mV", "5 MV"),
    ("3 Mb", "3 mb"),
    ("2 pF", "2 PF"),
    ("8GB", "8gb"),
    ("8 GB", "8 gb"),
    ("4.8 MB", "4.8 mb"),
    ("4.8 ms", "4.8 Ms"),
]
# the all-caps page unit carries no case (chain.md): one direction passes, the other keeps the case
UNIT_CAPS_PAGE = [("4.8 mm", "4.8 MM"), ("775 nm", "775 NM"), ("775 nM", "775 NM")]
UNIT_FOLDS = [("10 kg", "10 KG"), ("4.8 kg", "4.8 Kg"), ("4.8kg", "4.8KG")]


@pytest.mark.row("M2")
@pytest.mark.parametrize("gold, out", UNIT_DISTINCT + [(o, g) for g, o in UNIT_DISTINCT])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_M2_distinct_units_never_merge_at_any_point_or_budget(gold, out, point, k):
    assert not at(gold, para(out), point, k)


@pytest.mark.row("M2")
@pytest.mark.parametrize("gold, out", UNIT_DISTINCT + [(o, g) for g, o in UNIT_DISTINCT])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_M2_distinct_units_fail_in_present_and_order_too(gold, out, k):
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


@pytest.mark.row("M2")
@pytest.mark.parametrize("gold, out", UNIT_FOLDS + [(o, g) for g, o in UNIT_FOLDS])
@pytest.mark.parametrize("point", ["text", "cased"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_M2_a_unit_spelling_that_is_no_unit_does_not_resolve_at_text_or_cased(gold, out, point, k):
    assert not at(gold, para(out), point, k)


@pytest.mark.row("M2")
@pytest.mark.parametrize("gold, out", UNIT_FOLDS + [(o, g) for g, o in UNIT_FOLDS])  # symmetric
def test_gate1_M2_a_unique_fold_resolves_at_words(gold, out):
    # Expected-flip: decision (a), reader.md:166
    assert not at(gold, para(out), "words") and not present(gold, para(out))
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}")


@pytest.mark.row("M2")
@pytest.mark.parametrize(
    "gold, out", [("10 kg", "10 mg"), ("5 mV", "5 mA"), ("70μA", "70μF"), ("8GB", "8MB"), ("2pF", "2nF")]
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_M2_a_changed_unit_letter_fails_at_every_budget_and_point(gold, out, k):
    assert not present(gold, para(out), k) and not present(out, para(gold), k)


@pytest.mark.row("M2")
@pytest.mark.parametrize(
    "reading, page, passes",
    [
        # Expected-flip: decision (a), reader.md:166
        ("Peak emission wavelength 775 nm", "Peak emission wavelength 775 NM", True),
        ("Peak emission wavelength 775 nm", "Peak emission wavelength 775 nm", False),
        ("Peak emission wavelength 775 nm", "Peak emission wavelength 776 NM", True),
        ("Peak emission wavelength 775 nm", "Peak emission wavelength 775 mm", True),
    ],
)
def test_gate1_M2_absent_reads_a_unit_at_words(reading, page, passes):
    from metamorphic.gate1 import absent

    assert absent(reading, para(page)) is passes


@pytest.mark.row("M2")
@pytest.mark.parametrize(
    "gold, out", [("70μA", "70μA"), ("Total 5mV", "TOTAL 5mV"), ("Total 5 mV", "TOTAL 5 mV")]
)
def test_gate1_M2_guard_the_unit_as_written_passes_and_the_case_of_words_stays_free(gold, out):
    assert present(gold, para(out))


# ---- M3: a bare signed number in an order argument keeps its sign
@pytest.mark.row("M3")
@pytest.mark.parametrize(
    "sign_page, bare_page",
    [
        ("<p>-5 then</p><p>alpha</p>", "<p>5 then</p><p>alpha</p>"),
        ("<p>−5</p><p>alpha</p>", "<p>5</p><p>alpha</p>"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_M3_an_order_before_with_a_bare_signed_number_needs_the_sign(sign_page, bare_page, k):
    assert order("-5", "alpha", sign_page, k)
    assert not order("-5", "alpha", bare_page, k)
    assert not order("5", "alpha", sign_page, k)


@pytest.mark.row("M3")
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_M3_an_order_after_with_a_bare_signed_number_needs_the_sign(k):
    assert order("alpha", "-5", "<p>alpha</p><p>-5 then</p>", k)
    assert not order("alpha", "-5", "<p>alpha</p><p>5 then</p>", k)
    assert not order("alpha", "5", "<p>alpha</p><p>-5 then</p>", k)
    assert not order("alpha", "-5", "<p>alpha</p><p>+5 then</p>", k)


@pytest.mark.row("M3")
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_M3_guard_a_changed_digit_fails_with_the_sign(k):
    assert not order("-5", "alpha", "<p>-6 then</p><p>alpha</p>", k)
    assert not order("alpha", "-5", "<p>alpha</p><p>-6 then</p>", k)


# ---- M1 on the Number arg (where the mutation suite's survivors are): `4.8` as a `number` test (a
# Words test whose gold is one Qty)
@pytest.mark.row("M1")
@pytest.mark.parametrize("out", ["4.8%", "(4.8%)", "4.8‰", "$4.8", "4.8 %"])
def test_gate1_M1_a_number_arg_without_a_unit_is_found_on_a_page_that_adds_one(out):
    from metamorphic.gate1 import number

    assert number("4.8", para(out))  # (was: fails, superseded by number_in_qty, M302)


@pytest.mark.row("M1")
@pytest.mark.parametrize(
    "gold, out", [("4.8", "4.8"), ("4.8", "(4.8)"), ("4.8%", "(4.8%)"), ("4.8%", "4.8%")]
)
def test_gate1_M1_a_number_arg_passes_on_the_same_quantity_and_brackets(gold, out):
    from metamorphic.gate1 import number

    assert number(gold, para(out))


@pytest.mark.row("M1")
@pytest.mark.parametrize(
    "gold, out", [("4.8%", "4.8"), ("4.8%", "(4.8)"), ("4.8", "-4.8"), ("-4.8", "4.8"), ("4.8", "(−4.8)")]
)
def test_gate1_M1_guard_a_number_arg_never_drops_a_unit_or_a_sign(gold, out):
    from metamorphic.gate1 import number

    assert not number(gold, para(out))


@pytest.mark.row("M3")
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_M3_R12_a_bare_signed_number_fails_on_the_same_number_with_a_unit(k):
    # Expected-flip: A2, reader.md:166
    assert order("-5", "alpha", "<p>-5 mm</p><p>alpha</p>", k)
    assert order("alpha", "-5", "<p>alpha</p><p>-5 mm</p>", k)


@pytest.mark.row("R15")
@pytest.mark.parametrize("d", ["-", "\u2212", "\u2013", "\ufe63"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_R15_an_x_between_numbers_is_an_operator_so_a_sign_after_it_is_a_sign(d, k):
    gold = "series 3.2x1.5x0.8 mm"
    assert present(gold, para(gold), k)
    for signed in (f"series 3.2x{d}1.5x0.8 mm", f"series 3.2x1.5x{d}0.8 mm"):
        assert not present(gold, para(signed), k), signed
        assert not present(signed, para(gold), k), signed
        assert not order("alpha", gold, f"<p>alpha</p>{para(signed)}", k)
    assert not present("series 3.2×1.5×0.8 mm", para("series 3.2×−1.5×0.8 mm"), k)


@pytest.mark.row("M2")
@pytest.mark.parametrize("gold, out", UNIT_CAPS_PAGE)
def test_gate1_M2_an_all_caps_page_unit_carries_no_case_but_the_gold_in_capitals_keeps_it(gold, out):
    """The signed rule of the all-caps unit (chain.md, cases text-unit-caps-lower/-molar, M573): a unit
    next to a number keeps its case, so the gold `nm` after a number is not found in the page `NM`, and the
    gold `NM` is not found in the page `nm`, both ways (the claim without the number is another rule:
    M963)."""
    # Expected-flip: decision (a), reader.md:166
    for point in ("words",):
        assert not at(gold, para(out), point, 0)
        assert not at(out, para(gold), point, 0)
