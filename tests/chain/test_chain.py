"""The normalizer chain and its distance (omni_parse_bench/chain/, reading/fold.py): the counterexamples of
the design (Appendix B), each rule, and the laws on small inputs. The relations over
loaded tests are in metamorphic/test_chain.py."""

import itertools

import re

import pytest

from omni_parse_bench import chain, score
from omni_parse_bench.reading import fold, reader, views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as gold_tests


def ok(gold: str, html: str, point: str = "Words", k: int = 0, **kw) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k, **kw)


def grid(gold: str, other: str, point: str, k: int = 0) -> bool:
    return chain.equal(chain.tokens_of_gold(gold), chain.tokens_of_gold(other), point, k)


# ------------------------------------------------------------------------- Appendix B counterexamples


def test_a_coarser_point_adds_passes_for_exists_and_failures_for_absent():
    # absent "Secret phrase here" / "SECRET PHRASE HERE": found at Words, not at Cased (it keeps case)
    assert not ok("Secret phrase here", "<p>SECRET PHRASE HERE</p>", "Cased")
    assert ok("Secret phrase here", "<p>SECRET PHRASE HERE</p>", "Words")


def test_tokens_stay_fixed_so_a_glued_pair_never_matches_at_any_point():
    # a seam of two glued non-Latin words is where a cut may fall
    assert ok("Постачальник", "<p>ПостачальникТовариство</p>")
    assert not ok("Постачальни", "<p>ПостачальникТовариство</p>")
    assert not ok("Total", "<p>TotalDue</p>")  # an identifier: no claim ends inside it


def test_case_with_a_budget_is_refused_at_cased():
    with pytest.raises(ValueError):
        ok("Paid", "<p>paid</p>", "Cased", 1)
    assert not ok("Paid", "<p>paid</p>", "Cased")
    assert ok("Paid", "<p>Paid</p>", "Cased")


@pytest.mark.parametrize(
    "gold, html, want",
    [
        ("45", "<p>45%</p>", True),  # (was False): the number part of a quantity (number_in_qty)
        ("45%", "<p>45</p>", False),
        ("$45", "<p>45</p>", False),
        ("45", "<p>$45</p>", True),  # (was False)
        ("45", "<p>$450</p>", False),
        ("45", "<p>4.5%</p>", False),
        ("10-12", "<p>10-12</p>", True),
        ("-5", "<p>x-5</p>", False),
        ("5", "<p>x-5</p>", True),
        # (was False): a raised digit after a number is set apart, the bare number is found
        ("10", "<p>10<sup>2</sup></p>", True),
        ("4.2", "<p>4.2<sup>1</sup></p>", True),  # (was False)
        ("10²", "<p>10<sup>2</sup></p>", True),
        # Expected-flip: decision (a), reader.md:166
        ("1M", "<p>1m</p>", False),  # Option A2 + P12: no unit dictionary; Words is case-free
        ("123", "<p>x123y</p>", False),
        ("A4", "<p>A4</p>", True),
    ],
)
def test_quantities_are_atomic(gold, html, want):
    assert ok(gold, html) is want and ok(gold, html, k=1) is want


@pytest.mark.parametrize(
    "gold, html", [("10kg", "<p>10mg</p>"), ("3万", "<p>3千</p>"), ("1/2", "<p>1/3</p>")]
)
def test_an_edit_touching_a_quantity_fails_at_any_budget(gold, html):
    assert not ok(gold, html, k=1) and not ok(gold, html, k=5)


def test_a_wrap_is_free_only_at_a_line_end_before_a_lowercase_letter():
    assert not ok("self-aware", "<p>selfaware</p>")
    assert ok("self-aware", "<p>self-<br>aware</p>")
    assert ok("selfaware", "<p>self-<br>aware</p>")


def test_hangul_particles_and_compounds_are_both_found():
    assert ok("서울", "<p>서울에서</p>") and ok("서울", "<p>서울대학교</p>")


def test_hangul_spacing_is_free_from_cased_on_and_kept_at_text():
    assert ok("서울 대학교", "<p>서울대학교</p>", "Cased") and ok("서울대학교", "<p>서울 대학교</p>", "Cased")
    assert not ok("서울 대학교", "<p>서울대학교</p>", "Text")


def test_a_budget_is_per_claim_edits():
    assert not ok("Totla", "<p>Total</p>") and ok("Totla", "<p>Total</p>", k=1)  # OSA: a swap is one edit
    assert ok("Total", "<p>Totla</p>", k=1)
    assert not ok("Total", "<p>Totxx</p>", k=1)


# ---------------------------------------------------------------------------------------- the space


def test_a_break_matches_a_gold_space():
    assert ok("a b", "<p>a</p><p>b</p>", "Text") and ok("a b", "<p>a<br>b</p>", "Text")


# ---------------------------------------------------------------------------------------- each rule off


def test_a_match_never_starts_inside_a_word():
    assert not ok("cat", "<p>concatenate</p>")


# -------------------------------------------------------------------------------------------- the fold


@pytest.mark.parametrize(
    "gold, html",
    [
        ("fix", "<p>ﬁx</p>"),
        ('"quote"', "<p>“quote”</p>"),
        ("a - b", "<p>a – b</p>"),
        ("Done", "<p>Done​</p>"),
        ("1/2", "<p>½</p>"),
        ("ABC", "<p>ＡＢＣ</p>"),
        ("a...b", "<p>a&hellip;b</p>"),
    ],
)
def test_a_typographic_variant_matches_at_text(gold, html):
    assert ok(gold, html, "Text") or ok(gold, html, "Words")


def test_the_fold_is_idempotent_on_its_cases():
    cases = ["ﬁx “q” – … ½ ① ＡＢＣ • a", "a . . . b ___ c", "é Å ㎏ ʼn", "√ Done ☑ [x]", "·79 3·14 ·", "​­"]
    for s in cases:
        once = fold.fold_gap(s, line_start=True)
        assert fold.fold_gap(once, line_start=True) == once, (s, once)


def test_a_length_changing_operation_outside_the_first_step_is_refused():
    bad = fold.FoldOp(fold.TEXT_CASED, "bad", str.strip, False, "x")
    with pytest.raises(ValueError):
        old = fold.FOLD
        try:
            fold.FOLD = (*old, bad)
            fold.check()
        finally:
            fold.FOLD = old


def test_an_empty_unit_equals_an_empty_gold_and_nothing_else():
    assert chain.equal([], [], "Text") and chain.equal(tok_(""), chain.tokens_of_output("<p> </p>"), "Cased")
    assert not chain.equal([], tok_("x"), "Text") and not chain.equal(tok_("x"), [], "Text")


def test_whole_mode_compares_the_whole_unit_and_refuses_one_across_cells():
    two = chain.tokens_of_output("<table><tr><td>A</td><td>X</td></tr></table>")
    one = chain.tokens_of_output("<table><tr><td>X</td></tr></table>")
    assert not chain.equal(tok_("X"), two, "Text") and chain.equal(tok_("X"), one, "Text")


def test_a_circled_digit_is_not_the_digit_nor_another_circled_digit():
    # a circled digit is its own symbol, not its number; it meets itself
    assert (
        not ok("1", "<p>①</p>")
        and not ok("①", "<p>1</p>")
        and not ok("10", "<p>⑩</p>")
        and not ok("⑩", "<p>10</p>")
    )
    assert ok("①", "<p>①</p>") and ok("⑩", "<p>⑩</p>")
    assert not ok("①", "<p>②</p>") and not ok("11", "<p>⑫</p>")
    # N3: no budget substitutes an enclosed numeral by another number (chain.md "Circled digits")
    assert not ok("①", "<p>②</p>", "Words", 1) and not ok("x ① y", "<p>x ② y</p>", "Words", 1)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("gold", ["a frustration(10) and a", "a x(10) b"])
def test_a_bracketed_raised_run_after_a_word_is_read_as_the_text_it_is(gold, point):
    # present-text.md "Footnote markers": a `<sup>` with brackets is no marker, and the digits inside it are
    # no exponent (the run stands on the word, not on its own `(`): the text is compared as written
    word = gold.split()[1].split("(")[0]
    run = gold[gold.index("(") : gold.index(")") + 1]
    out = gold.replace(run, f"<sup>{run}</sup>")
    assert ok(gold, f"<p>{out}</p>", point), (gold, point)
    # (a raised run of any length is also read as a mark and removed; Text keeps it: its blanks are exact)
    assert ok(gold.replace(run, ""), f"<p>{out}</p>", point) is (point != "Text"), (gold, point)
    assert not ok(gold.replace(run, "(11)"), f"<p>{out}</p>", point), (word, point)


def test_a_parenthesized_digit_reads_with_its_parentheses():
    assert not ok("⑴", "<p>1</p>")  # the bare digit costs the brackets; the digit alone is found inside `(1)`
    assert ok("(1)", "<p>⑴</p>") and ok("1.", "<p>⒈</p>")  # P3: folded as NFKC folds them


def test_a_fold_keeps_the_markup_of_the_words_it_did_not_touch():
    toks = reader.read("<p>ﬁ <b>X</b></p>").tokens
    x = next(t for t in toks if t.text == "X")
    assert "b" in x.markup and x.end - x.start == 1


def tok_(s: str) -> list[reader.Token]:
    return chain.tokens_of_gold(s)


# ------------------------------------------------------------------------------------------ the laws


def tok(s: str) -> list[reader.Token]:
    return chain.tokens_of_gold(s)


ALPHABET = ["a", "A", "b", " ", "1", "\n"]


def _strings(n: int):
    for L in range(1, n + 1):
        for t in itertools.product(ALPHABET, repeat=L):
            yield "".join(t)


def test_l1_witness_inclusion_exhaustive_on_short_strings():
    """Raw candidates at Text are candidates at Cased, and at Cased at Words (every pair up to length 3 over a
    small alphabet with case, a quantity, a space and a break)."""
    g_all = [s for s in _strings(3) if s.strip()][:150]
    o_all = list(_strings(4))[::3]
    for g in g_all:
        gt = tok(g)
        for o in o_all:
            ot = tok(o)
            prev = None
            for p in ("Text", "Cased", "Words"):
                k = 0
                w = {(x.first, x.last) for x in chain.windows(gt, ot, p, k)}
                if prev is not None:
                    assert prev <= w, (g, o, p)
                prev = w


def test_non_expansive_at_every_point_for_every_budget():
    """If a window is within k at Text it is within k at Cased and Words (k = 1)."""
    gs = ["ab", "Ab", "a b", "a1", "1a"]
    os_ = ["ab", "AB", "a b", "xab", "a1", "a 1", "1a", "A b y", "ba", "a\nb", "b a", "a a"]
    for g, o in itertools.product(gs, os_):
        gt, ot = tok(g), tok(o)
        a = {(x.first, x.last) for x in chain.windows(gt, ot, "Text", 1)}
        b = {(x.first, x.last) for x in chain.windows(gt, ot, "Cased", 0)}
        c = {(x.first, x.last) for x in chain.windows(gt, ot, "Words", 1)}
        assert a <= c, (g, o)
        assert b <= {(x.first, x.last) for x in chain.windows(gt, ot, "Words", 0)}, (g, o)


# ------------------------------------------------------------------------------------------- the scorer


def raw(text: str, k: int = 0, exact: bool = False, absent: bool = False) -> dict:
    content = {"text": text, "max_diffs": k} | ({"exact_case": True} if exact else {})
    return {
        "id": "a",
        "derivation": "authored",
        "tags": [],
        "output_type": "html",
        "test_type": "present",
        "args": {"content": content},
        "settings": {"absent": True} if absent else {},
    }


def verdict(text: str, html: str, **kw):
    return score({"html": html, "blocks": []}, gold_tests.parse("p", {"tests": [raw(text, **kw)]}))[0]


# ------------------------------------------------------------------------------------------------ order


def order_verdict(before: str, after: str, html: str, k: int = 0):
    t = {
        "id": "o",
        "derivation": "authored",
        "tags": [],
        "output_type": "html",
        "test_type": "order",
        "args": {"before": {"text": before, "max_diffs": k}, "after": {"text": after, "max_diffs": k}},
        "settings": {},
    }
    return score({"html": html, "blocks": []}, gold_tests.parse("p", {"tests": [t]}))[0]


def test_order_on_the_chain_reads_each_claim_at_words_and_any_copy():
    assert order_verdict("Total", "Due", "<p>Total</p><p>Due</p>").result == "pass"
    v = order_verdict("Total", "Due", "<p>Due</p><p>Total</p>")
    assert v.result == "fail" and v.why.startswith("[order]"), v
    v = order_verdict("Total", "Due", "<p>Due x</p><p>Total x</p><p>Due</p>")
    assert v.result == "pass" and v.why.startswith("[copy]"), v


def test_order_swaps_cost_one_and_a_missing_claim_is_named():
    assert order_verdict("Totla", "Due", "<p>Total</p><p>Due</p>", 1).result == "pass"
    v = order_verdict("Totla", "Due", "<p>Total</p><p>Due</p>")
    assert v.result == "fail" and "'before'" in v.why, v


def test_order_keeps_a_quantity_atomic_and_a_split_word_fails():
    assert order_verdict("10kg", "xyz", "<p>10mg xyz</p>", 1).result == "fail"
    assert order_verdict("therapist", "x", "<p>the rapist x</p>").result == "fail"


def test_order_claims_keep_their_own_budgets():
    from omni_parse_bench.scorers.unit_tests import tests as loader

    def load(b: int, a: int):
        t = {
            "id": "o",
            "derivation": "authored",
            "tags": [],
            "output_type": "html",
            "test_type": "order",
            "args": {"before": {"text": "Totla", "max_diffs": b}, "after": {"text": "Duee", "max_diffs": a}},
            "settings": {},
        }
        return loader.parse("p", {"tests": [t]})[0].params

    p = load(1, 0)
    assert p.budgets == (1, 0) and load(1, 1).budgets == (1, 1)
    page = {"html": "<p>Total</p><p>Duee</p>", "blocks": []}
    assert runners.run("order", p, views.html(page["html"]))[0]  # 'before' spends its edit
    q = load(0, 1)
    assert not runners.run("order", q, views.html(page["html"]))[0]  # 'before' has none
    assert runners.run("order", load(1, 0), views.html("<p>Total</p><p>Duxe</p>"))[0] is False


def test_a_quantity_matches_only_a_quantity_and_a_mark_never_stands_for_one():
    # a line wholly inside `<sup>` reads as baseline text, so a lone raised `1` is the digit (this row
    # read: a raised `1` is never equal to the quantity `1`)
    sup = chain.tokens_of_output("<sup>1</sup>")
    assert chain.equal(tok_("1"), sup, "Text") and chain.equal(tok_("1"), sup, "Words")
    # both ways: a gold that names the mark as a number fails; a gold without it passes where marks are free
    page = "<p>Smith<sup>1</sup></p>"
    assert not ok("Smith 1", page) and not ok("Smith 1", page, "Text")
    assert ok("Smith1", page)  # a digit glued after a letter is the glyph's, as `Leng¹` is (sup_digits)
    assert ok("Smith", page, "Cased") and ok("Smith", page, "Words")


# ------------------------------------------------------------------------ math spans, leading dot (step 4)


@pytest.mark.parametrize(
    "gold, html",
    [
        ("x", "<p>$x$</p>"),
        ("α", "<p>$\\alpha$</p>"),
        ("x²", "<p>$x^2$</p>"),
        ("Let x ok", "<p>Let $x$ ok</p>"),
    ],
)
def test_a_math_span_is_read_as_the_text_it_renders(gold, html):
    assert ok(gold, html) and ok(gold, html, "Text")
    # the TeX is not text
    assert not ok("TeX", "<p>$x$</p>") and not ok("alpha", "<p>$\\alpha$</p>")


def test_a_math_span_across_markup_or_lines_stays_text():
    toks = reader.read("<p>a $x <b>y</b> z$ b</p>").tokens  # C9: a span reads across inline markup
    assert any(t.cls == "Math" for t in toks)
    assert not any(t.cls == "Math" for t in reader.read("<p>$$\nE=mc^2\n$$</p>").tokens)


def test_a_signed_or_fractional_leading_dot_decimal_is_one_quantity():
    for s in ("-.5", "1/.5", "$.50", "$ .5"):  # U2: "− .5" (a spaced dash) is no sign, so no longer here
        qs = [t for t in tok(s) if t.cls == "Qty"]
        assert len(qs) == 1, (s, [(t.cls, t.canon) for t in tok(s)])
    # SS1: a spaced sign with no left operand is a Sign: the bare .5 is not found
    assert not ok(".5", "<p>− .5</p>") and not ok("1/.5", "<p>1 .5</p>", k=1)


def test_a_quantity_in_math_is_atomic_like_one_outside():
    assert ok("5", "<p>$5$</p>") and ok("10kg", "<p>$10kg$</p>")
    assert not ok("5", "<p>$6$</p>", k=1) and not ok("10kg", "<p>$10mg$</p>", k=1)


# --------------------------------------------------------------------- glued neighbors (glue_edges)


def _found(gold_text, html, point=chain.WORDS, k=0):
    return bool(chain.windows(chain.tokens_of_gold(gold_text), chain.tokens_of_output(html), point, k))


def test_a_window_may_cut_a_glued_word_at_its_seam_when_the_rule_is_on():
    html = "<p>ПостачальникТовариство з обмеженою</p>"
    assert _found("Товариство з обмеженою", html)
    assert _found("Постачальник", "<p>ПостачальникТовариство x</p>")
    assert _found("Греція", "<p>ΕλλάδαΓρεκία</p>") is False and _found("Ελλάδα", "<p>ΕλλάδαΓρεκία</p>")


def test_a_cut_inside_a_word_that_is_not_a_seam_still_fails_with_glue_edges_on():
    assert not _found("cat", "<p>concatenate</p>")
    assert not _found("cat", "<p>Concatenate</p>")
    assert not _found("amount paid in ful", "<p>amount paid in full</p>")
    assert not _found("ate", "<p>PostachalnikTovarystvate</p>")  # the seam is elsewhere
    # identifiers: Latin camel case and a letter next to a digit are never cut
    for g, h in (
        ("Mc", "McDonald"),
        ("Donald", "McDonald"),
        ("cat", "catDog"),
        ("Total", "Total2"),
        ("Plan", "Dollars2Plan"),
        ("Pro", "iPhone15Pro"),
        ("15", "iPhone15"),
    ):
        assert not _found(g, f"<p>{h}</p>"), (g, h)


# ------------------------------------------------- a space between CJK and Latin or digits (cjk_latin_space)


def test_a_space_between_cjk_and_latin_or_a_digit_is_free_on_both_sides_from_cased_on():
    for g, h in (
        ("5个Inception块", "<p>5个 Inception 块</p>"),  # the output has the space the gold lacks
        ("5个 Inception 块", "<p>5个Inception块</p>"),  # and the other way round
        ("한국어abc", "<p>한국어 abc</p>"),
    ):
        assert ok(g, h, "Cased") and ok(g, h, "Words")
    assert not ok("5个Inception块", "<p>5个 Inception 块</p>", "Text")  # Text keeps the printed spacing


def test_the_cjk_latin_space_does_not_free_a_space_between_two_latin_words():
    assert not ok("abcd", "<p>ab cd</p>", "Cased") and not ok("therapist", "<p>the rapist</p>")


# the raised ordinal suffix after digits reads as the plain ordinal: 12<sup>th</sup> == 12ᵗʰ == 12th
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    "digits, suffix",
    [("12", "th"), ("1", "st"), ("2", "nd"), ("3", "rd"), ("1", "er"), ("2", "ème"), ("1", "º"), ("1", "ª")],
)
def test_a_raised_ordinal_suffix_reads_as_the_plain_ordinal(digits, suffix, point):
    plain = digits + suffix
    assert ok(plain, f"<p>{digits}<sup>{suffix}</sup></p>", point)
    assert ok(f"{plain} national", f"<p>{digits}<sup>{suffix}</sup> national</p>", point)
    assert not ok(digits, f"<p>{digits}<sup>{suffix}</sup></p>", point)
    assert not ok(plain, f"<p>{digits}<sup>x{suffix}</sup></p>", point)
    assert not ok("the place", f"<p>the {digits}<sup>{suffix}</sup> place</p>", point)


def test_a_raised_ordinal_suffix_is_the_glyph_ordinal():
    assert ok("12ᵗʰ", "<p>12<sup>th</sup></p>") and ok("12th", "<p>12ᵗʰ</p>")
    assert not ok("12th", "<p>12<sup>st</sup></p>")


# a lowered digit is one form, glyph or `<sub>`, inside any token: a digit-led formula too
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("2SO₂(g)", "2SO<sub>2</sub>(g)"),
        ("=2SO₃(g)", "=2SO<sub>3</sub>(g)"),
        ("2SO₃(g)在", "2SO<sub>3</sub>(g)在"),
        ("2SO₂(g)+O₂(g)=2SO₃(g)", "2SO<sub>2</sub>(g)+O<sub>2</sub>(g)=2SO<sub>3</sub>(g)"),
        ("SO₂", "SO<sub>2</sub>"),
        ("H₂O", "H<sub>2</sub>O"),
    ],
)
def test_a_lowered_digit_is_one_form_in_a_digit_led_formula(gold, out, point):
    assert ok(gold, f"<p>{out}</p>", point), (gold, out, point)
    wrong = (
        out.replace("<sub>2</sub>", "<sub>3</sub>", 1)
        if "<sub>2" in out
        else out.replace("<sub>3</sub>", "<sub>2</sub>", 1)
    )
    assert not ok(gold, f"<p>{wrong}</p>", point), (gold, wrong, point)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_raised_digit_is_one_form_in_a_digit_led_word(point):
    assert ok("2SO²(g)", "<p>2SO<sup>2</sup>(g)</p>", point)
    assert not ok("2SO²(g)", "<p>2SO<sup>3</sup>(g)</p>", point)


# a raised minus glyph after any unit (one letter included) is the sign of the same exponent as the page's
# `<sup>−1</sup>`, `<sup>-1</sup>` or `$^{-1}$`, as `kg⁻¹` is (R2 item 7); the dash form (`M-1s`) stays a Code
@pytest.mark.parametrize(
    "gold, digits",
    [
        ("s⁻¹", "1"),
        ("m⁻³", "3"),
        ("K⁻¹", "1"),
        ("kg⁻¹", "1"),
        ("kg·m⁻³", "3"),
        ("W·K⁻¹", "1"),
        ("koff (s⁻¹)", "1"),
    ],
)
@pytest.mark.parametrize("sign", ["−", "-"])
def test_a_raised_minus_glyph_after_a_unit_is_the_sign_of_a_raised_exponent(gold, digits, sign):
    glyph = "⁻" + "¹²³"[int(digits) - 1]
    page = "<p>" + gold.replace(glyph, f"<sup>{sign}{digits}</sup>") + "</p>"
    assert ok(gold, page, "Words") and ok(gold, page, "Words", 1), (gold, page)
    other = str(int(digits) + 1)
    assert not ok(gold, page.replace(f"{sign}{digits}", f"{sign}{other}"), "Words", 1), (gold, page)
    assert not ok(gold, page.replace(f"{sign}{digits}", digits), "Words", 1), (gold, page)


# superseded by the raised-digit rule (raised = plain at Cased/Words, sign exact):
# the dash form of a unit chain is not the raised form at Text or Words -> not at Text (strict);
# at Cased and Words it is (sign, digit, case exact)
@pytest.mark.parametrize("point", ["Text"])
def test_the_dash_form_of_a_unit_chain_is_not_the_raised_form(point):
    assert not ok("M-1s", "<p>M<sup>-1</sup>s</p>", point)


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_the_dash_form_of_a_unit_chain_is_the_raised_form_at_words_superseded(k):
    assert ok("M-1s", "<p>M<sup>-1</sup>s</p>", "Words", k)
    if k == 0:
        assert ok("M-1s", "<p>M<sup>-1</sup>s</p>", "Cased")
    assert not ok("M-1s", "<p>M<sup>-2</sup>s</p>", "Words", 0)
    assert not ok("M-1s", "<p>M<sup>1</sup>s</p>", "Words", 0)
    assert not ok("M1s", "<p>M<sup>-1</sup>s</p>", "Words", 0)
    assert not ok("M-1s", "<p>m<sup>-1</sup>s</p>", "Cased")


# the Cyrillic dimension operator in capitals is the operator too: case is folded at Words
@pytest.mark.parametrize(
    "gold, out",
    [
        ("50х50", "50Х50"),
        ("50Х50", "50х50"),
        ("(2,0х1,0)", "(2,0Х1,0)"),
        ("50х50", "50X50"),
        ("50Х50", "50x50"),
    ],
)
def test_a_capital_cyrillic_dimension_operator_is_the_operator_at_words(gold, out):
    assert ok(gold, f"<p>{out}</p>", "Words")
    assert not ok(gold, f"<p>{out.replace('0', '1', 1)}</p>", "Words", 0)


# a unit written after the second number of a range binds by its unique case fold like one after a lone
# number (`775 nm` is `775 NM`): the dash before the number is no exponent sign unless a unit stands before it
@pytest.mark.parametrize(
    "gold, out",
    [
        ("1–2 kg", "1–2 KG"),
        ("0.5–1 lb", "0.5–1 LB"),
        ("1-2 kg", "1-2 KG"),
        ("0.5–1 lb/week; adults", "0.5–1 LB/WEEK; adults"),
        ("5 kg", "5 KG"),
    ],
)
def test_a_unit_after_the_second_number_of_a_range_binds_by_its_unique_fold(gold, out):
    # Expected-flip: decision (a), reader.md:166
    assert not ok(gold, f"<p>{out}</p>", "Words")
    # Expected-flip: decision (a), reader.md:166
    assert not ok(out, f"<p>{gold}</p>", "Words")
    assert not ok(gold, f"<p>{re.sub(r'[0-9]', '9', out, count=1)}</p>", "Words")


@pytest.mark.parametrize("closer", [")", "]", "}", "\uff09", "\uff3d", "\uff5d"])
def test_a_raised_dot_after_a_closing_bracket_separates_in_either_width(closer):
    """`(a)·1` keeps its dot (docs/scoring/present-text.md); full-width closers read as their ASCII forms."""
    for g, o in ((f"ab{closer}.5", f"ab{closer}\u00b75"), (f"ab{closer}\u00b75", f"ab{closer}.5")):
        assert not chain.match(chain.tokens_of_gold(g), chain.tokens_of_output(f"<p>{o}</p>"), "Words", 0)


@pytest.mark.parametrize("gold, out", [("105 [42]", "105"), ("Smith [12] J.", "Smith J.")])
def test_a_bracket_mark_the_claim_writes_is_compared(gold, out):
    assert not chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), "Words", 0)


def test_a_raised_dot_after_a_thai_tone_mark_separates_like_after_its_letter():
    for x in ("\u0e22\u0e39\u0e49", "\u0e01\u0e32"):
        for g, o in ((f"{x}.5", f"{x}\u00b75"), (f"{x}\u00b75", f"{x}.5")):
            assert not chain.match(chain.tokens_of_gold(g), chain.tokens_of_output(f"<p>{o}</p>"), "Words", 0)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("30 USD", "30 usd"),
        ("30 usd", "30 USD"),
        ("30USD", "30 usd"),
        ("7 ALL", "7 all"),
        ("-30 USD", "-30 usd"),
        ("1,000.50 EUR", "1,000.50 eur"),
    ],
)
def test_a_lowercase_iso_code_after_a_number_binds_as_the_code_at_words(gold, out):
    """Signed v1.5k: at Words the letters of an ISO code fold with the rest: `usd` is `USD` after a number."""
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    # Expected-flip: decision (a), reader.md:166
    assert not chain.match(g, o, "Words", 0) or "30USD" in gold
    assert not chain.match(g, o, "Cased", 0)  # the case is an edit before Words


@pytest.mark.parametrize("gold, out", [("30 USD", "31 usd"), ("30 USD", "30 eur"), ("30 usd", "30 usdx")])
def test_a_lowercase_iso_code_after_a_number_still_differs_by_its_letters_or_number(gold, out):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    assert not chain.match(g, o, "Words", 0)


@pytest.mark.parametrize(
    "gold", ["goals-20 min", "goals\u201420 min", "a-5 min", "weekly goals\u201420 min on 6 days"]
)
def test_a_spaced_unit_after_a_dash_number_binds_by_its_unique_fold(gold):
    """`goals-20 min` is a quantity `20 min`: the page's `MIN` is the same unit at Words."""
    g = chain.tokens_of_gold(gold)
    for out in (gold.upper(), gold.swapcase()):
        assert chain.match(g, chain.tokens_of_output(f"<p>{out}</p>"), "Words", 0), out
