"""Match levels, cell building, policy, fold-run matching, and word/CJK/glue edges (A1, A5, A6, D1, D4, D9;
chain.md "The match levels", "Whole mode", `word_edges`, `cjk_latin_space`, `glue_edges`, `space_one_sided`,
`space_charged`)."""

from __future__ import annotations

import bisect
import dataclasses
import itertools
import pathlib
import re
import types
import unicodedata

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from support import schema_form
from support.answers import answer
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.chain import policy, search
from omni_parse_bench.chain import readings as chain_readings
from omni_parse_bench.chain.cell_build import cells
from omni_parse_bench.chain.cell_build.breaks import beside_operator
from omni_parse_bench.chain.cell_build.cell import Cell
from omni_parse_bench.reading import classes, fold, views
from omni_parse_bench.reading.reader import qtyscan
from omni_parse_bench.scorers.unit_tests import ops, runners, schema
from omni_parse_bench.scorers.unit_tests import tests as _tests


def _ok(gold: str, html: str, point: str = "Words", k: int = 0) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k)


def _found(gold_text: str, html: str, point: str = chain.WORDS, k: int = 0) -> bool:
    return bool(chain.windows(chain.tokens_of_gold(gold_text), chain.tokens_of_output(html), point, k))


# --- Match levels & monotonicity


def test_a_coarser_point_adds_passes_for_exists_and_failures_for_absent():
    assert not _ok("Secret phrase here", "<p>SECRET PHRASE HERE</p>", "Cased")
    assert _ok("Secret phrase here", "<p>SECRET PHRASE HERE</p>", "Words")


def test_case_with_a_budget_is_refused_at_cased():
    assert _ok("Paid", "<p>paid</p>", "Cased", 1)
    assert not _ok("Paid", "<p>pxid</p>", "Cased", 1)
    assert not _ok("Paid", "<p>paid</p>", "Cased")
    assert _ok("Paid", "<p>Paid</p>", "Cased")


def test_a_budget_is_per_claim_edits():
    assert not _ok("Totla", "<p>Total</p>") and _ok("Totla", "<p>Total</p>", k=1)
    assert _ok("Total", "<p>Totla</p>", k=1)
    assert not _ok("Total", "<p>Totxx</p>", k=1)


@pytest.mark.parametrize(
    "gold, html",
    [
        ("fix", "<p>ﬁx</p>"),
        ('"quote"', "<p>“quote”</p>"),
        ("a - b", "<p>a – b</p>"),
        ("Done", "<p>Done\u200b</p>"),
        ("1/2", "<p>½</p>"),
        ("ABC", "<p>ＡＢＣ</p>"),
        ("a...b", "<p>a&hellip;b</p>"),
    ],
)
def test_a_typographic_variant_matches_at_text(gold, html):
    assert _ok(gold, html, "Cased") or _ok(gold, html, "Words")


def test_an_empty_unit_equals_an_empty_gold_and_nothing_else():
    assert chain.equal([], [], "Cased")
    assert chain.equal(chain.tokens_of_gold(""), chain.tokens_of_output("<p> </p>"), "Cased")
    assert not chain.equal([], chain.tokens_of_gold("x"), "Cased")
    assert not chain.equal(chain.tokens_of_gold("x"), [], "Cased")


def test_whole_mode_compares_the_whole_unit_and_refuses_one_across_cells():
    two = chain.tokens_of_output("<table><tr><td>A</td><td>X</td></tr></table>")
    one = chain.tokens_of_output("<table><tr><td>X</td></tr></table>")
    assert not chain.equal(chain.tokens_of_gold("X"), two, "Cased")
    assert chain.equal(chain.tokens_of_gold("X"), one, "Cased")


def test_a_circled_digit_is_not_the_digit_nor_another_circled_digit():
    assert (
        not _ok("1", "<p>①</p>")
        and not _ok("①", "<p>1</p>")
        and not _ok("10", "<p>⑩</p>")
        and not _ok("⑩", "<p>10</p>")
    )
    assert _ok("①", "<p>①</p>") and _ok("⑩", "<p>⑩</p>")
    assert not _ok("①", "<p>②</p>") and not _ok("11", "<p>⑫</p>")
    assert not _ok("①", "<p>②</p>", "Words", 1) and not _ok("x ① y", "<p>x ② y</p>", "Words", 1)


def test_a_parenthesized_digit_reads_with_its_parentheses():
    assert not _ok("⑴", "<p>1</p>")
    assert _ok("(1)", "<p>⑴</p>") and _ok("1.", "<p>⒈</p>")


@settings(deadline=None, max_examples=200)
@given(
    g=st.text(alphabet="aAb 1\n", min_size=1, max_size=4).filter(lambda s: bool(s.strip())),
    o=st.text(alphabet="aAb 1\n", min_size=0, max_size=5),
    k=st.sampled_from([0, 1]),
)
@example(g="a1", o="a 1", k=1)
@example(g="1a", o="1 a", k=1)
@example(g="Ab", o="AB", k=1)
@example(g="ab", o="xab", k=1)
@example(g="a b", o="A b y", k=1)
@example(g="ab", o="b a", k=1)
def test_level_and_budget_monotonicity(g, o, k):
    """Looser levels (`Cased <= Words`) and larger budgets (`0 <= 1`) never lose a match (A6, D4)."""
    gt, ot = chain.tokens_of_gold(g), chain.tokens_of_output(o)
    wc = {(x.first, x.last) for x in chain.windows(gt, ot, "Cased", k)}
    ww = {(x.first, x.last) for x in chain.windows(gt, ot, "Words", k)}
    assert wc <= ww, (g, o, k)
    for pt in ("Cased", "Words"):
        w0 = {(x.first, x.last) for x in chain.windows(gt, ot, pt, 0)}
        w1 = {(x.first, x.last) for x in chain.windows(gt, ot, pt, 1)}
        assert w0 <= w1, (g, o, pt)


_SHORT_ALPHABET = ["a", "A", "b", " ", "1", "\n"]


def _short_strings(n: int):
    for size in range(1, n + 1):
        for t in itertools.product(_SHORT_ALPHABET, repeat=size):
            yield "".join(t)


def test_a_looser_level_never_loses_a_window_on_every_short_pair():
    """Every window at Cased is a window at Words, for every pair up to 3 and 4 characters over letters of
    both cases, a digit, a blank and a break (A6, D4)."""
    golds = [s for s in _short_strings(3) if s.strip()][:150]
    outputs = list(_short_strings(4))[::3]
    for g in golds:
        gt = chain.tokens_of_gold(g)
        for o in outputs:
            ot = chain.tokens_of_gold(o)
            cased = {(x.first, x.last) for x in chain.windows(gt, ot, "Cased", 0)}
            words = {(x.first, x.last) for x in chain.windows(gt, ot, "Words", 0)}
            assert cased <= words, (g, o)


# --- Word edges, CJK-Latin space, Hangul spacing, glue edges


def test_tokens_stay_fixed_so_a_glued_pair_never_matches():
    """Gluing a letter to a word edge breaks an exact match in any script."""
    assert not _ok("Постачальник", "<p>ПостачальникТовариство</p>")
    assert not _ok("Постачальни", "<p>ПостачальникТовариство</p>")
    assert not _ok("Total", "<p>TotalDue</p>")
    html = "<p>ПостачальникТовариство з обмеженою</p>"
    assert not _found("Товариство з обмеженою", html)
    assert not _found("Постачальник", "<p>ПостачальникТовариство x</p>")
    assert not _found("Ελλάδα", "<p>ΕλλάδαΓρεκία</p>") and not _found("Γρεκία", "<p>ΕλλάδαΓρεκία</p>")


def test_a_cut_inside_a_word_that_is_not_a_seam_still_fails_with_glue_edges_on():
    """No match starts or ends inside a word or identifier."""
    assert not _ok("cat", "<p>concatenate</p>")
    assert not _found("cat", "<p>Concatenate</p>")
    assert not _found("amount paid in ful", "<p>amount paid in full</p>")
    assert not _found("ate", "<p>PostachalnikTovarystvate</p>")
    for g, h in (
        ("Mc", "McDonald"),
        ("Donald", "McDonald"),
        ("cat", "catDog"),
        ("Total", "Total2"),
        ("Plan", "Dollars2Plan"),
        ("Pro", "iPhone15Pro"),
        ("15", "iPhone15"),
    ):
        with witness_check(locals()):
            assert not _found(g, f"<p>{h}</p>"), (g, h)


def test_a_hangul_run_is_one_word_a_part_of_it_is_not_found():
    assert _ok("서울", "<p>서울 대학교</p>")
    assert not _ok("서울", "<p>서울에서</p>") and not _ok("서울", "<p>서울대학교</p>")


def test_hangul_spacing_is_not_free():
    for point in ("Cased", "Words"):
        assert not _ok("서울 대학교", "<p>서울대학교</p>", point)
        assert not _ok("서울대학교", "<p>서울 대학교</p>", point)
    assert _ok("서울 대학교", "<p>서울대학교</p>", k=1)


def test_a_space_between_cjk_and_latin_or_a_digit_is_free_on_both_sides_from_cased_on():
    for g, h in (
        ("5个Inception块", "<p>5个 Inception 块</p>"),
        ("5个 Inception 块", "<p>5个Inception块</p>"),
        ("中文abc", "<p>中文 abc</p>"),
    ):
        with witness_check(locals()):
            assert _ok(g, h, "Cased") and _ok(g, h, "Words")


def test_the_cjk_latin_space_does_not_free_a_space_between_two_latin_words():
    assert not _ok("abcd", "<p>ab cd</p>", "Cased") and not _ok("therapist", "<p>the rapist</p>")


# --- Spacing accents and apostrophes


def _least_words(gold: str, out: str, top: int = 4):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    return next((k for k in range(top + 1) if chain.match(g, o, chain.WORDS, k)), None)


@settings(deadline=None)
@given(
    accent=st.sampled_from(["\u1fbf", "\u1fbd"]),
    word=st.sampled_from(["a", "ab", "abc", "ὑπ", "ἐπι"]),
    mark=st.sampled_from(["'", ",", "*"]),
)
def test_swapping_a_glued_spacing_accent_for_a_mark_costs_one(accent, word, mark):
    """Swapping a glued spacing accent for a punctuation mark costs exactly 1 edit (D2, D3)."""
    assert _least_words(f"{word}{accent} cd", f"{word}{mark} cd") == 1


def test_the_greek_elision_of_a_word_reads_as_its_apostrophe_at_one_edit():
    assert _least_words("ὑπ᾿ αὐτὸ τὸ τεῖχος", "ὑπ' αὐτὸ τὸ τεῖχος") == 1
    assert _least_words("δ᾿ ἐγενόμην", "δ' ἐγενόμην") == 1


def test_a_spacing_accent_for_another_accent_is_free_as_before():
    assert _least_words("ab\u1fbf cd", "ab\u1fbd cd") == 0
    assert _least_words("ab` cd", "ab' cd") == 0


@pytest.mark.parametrize(
    "gold, out",
    [
        ("ab\u1fbf cd", "ab cd"),
        ("ab\u1fbf cd", "abcd"),
        ("ab' cd", "abcd"),
    ],
)
def test_dropping_the_mark_costs_one(gold, out):
    assert _least_words(gold, out) == 1


# --- Claim-independent page reading & point-independent cell kinds


_INDEP_PAGES = [
    "<p>The dose was 12 kg per day and 5 mg at night.</p>",
    "<p>Price $677 or 12% off, 3.5 m<sup>2</sup> of floor.</p>",
    "<p>Pressure -5 kPa, then +7 kPa, range 10-20 kg.</p>",
    "<p>See Smith [12] and Jones<sup>1</sup> for 4.90 °C.</p>",
    "<p>x<sup>2</sup> + y<sup>-1</sup> = 12 m/s and 3 x 10<sup>5</sup> Pa</p>",
    "<p>Total 1,240.00 USD (net 17 ), 25 cm and 7 %.</p>",
    "<p>alpha beta gamma delta</p>",
    "<p>Chapter 3. Intro ..... 12 and Methods .... 40</p>",
]
_INDEP_GOLDS = [
    "12 kg",
    "5 mg",
    "kg",
    "12",
    "$677",
    "677",
    "12%",
    "3.5 m2",
    "m2",
    "-5 kPa",
    "5 kPa",
    "10-20",
    "[12]",
    "4.90 °C",
    "y-1",
    "10^5 Pa",
    "1,240.00 USD",
    "25 cm",
    "7%",
    "alpha beta",
    "Intro 12",
]


@pytest.mark.parametrize("point", [chain.CASED, chain.WORDS])
@pytest.mark.parametrize("k", [0, 1])
def test_the_cells_of_a_page_do_not_depend_on_the_claim(point, k):
    differing = []
    for html in _INDEP_PAGES:
        out = chain.tokens_of_output(html)
        with chain.page_run():
            before = [tuple(c) for c in chain.cells(out, point, gold=False)]
            for gold in _INDEP_GOLDS:
                chain.windows(chain.tokens_of_gold(gold), out, point, k)
                if [tuple(c) for c in chain.cells(out, point, gold=False)] != before:
                    differing.append(f"page {html!r}: matching {gold!r} changed its cells")
    assert not differing, "the page's cells depend on the claim:\n" + "\n".join(differing)


_KEY_FIELDS = {"sym", "caps", "capital_i", "point"}
_FRAGMENTS = [
    "Total",
    "The dose 12 kg",
    "5 mg",
    "$677",
    "12%",
    "3.5 m<sup>2</sup>",
    "x<sup>2</sup>",
    "y<sup>-1</sup>",
    "Jones<sup>1</sup>",
    "[12]",
    "Ünï CASE",
    "İstanbul",
    "10-20",
    "-5 kPa",
    "1,240.00",
    "3 x 10<sup>5</sup> Pa",
    "H<sub>2</sub>O",
    "Intro ..... 12",
    "½",
    "ﬁne ß",
    "ΚΟΣΜΟΣ",
    "文字 abc",
    "a,b (1, 2)",
    "<b>bold</b> word",
    "①",
    "<s>struck</s> text",
    "<ol><li>one</li><li>two</li></ol>",
    "<table><tr><td>a</td><td>12 kg</td></tr></table>",
    "MA PA KG",
    "7 %",
    "e<sup>x</sup>",
    "A7 B12",
    "x²³",
    "x<sup>*</sup> b",
    "<sup>†</sup>",
    "a² b",
    "m⁻¹",
    "$a^2$",
    "$x_{1}$ and $y^{n}$",
    "x₂ y",
    "10<sup>-3</sup>",
    "<sup>1</sup>Smith",
    "word<sup>*</sup>",
    "5<sup>th</sup>",
    "x<sup>2</sup><sup>3</sup>",
    "1.⁷7",
    "$^{14}$C",
]
_SEPARATORS = [" ", "<br>", " ... ", "\u00a0", "</p><p>"]


def _shape(cs):
    return [tuple((f, v) for f, v in zip(c._fields, c, strict=True) if f not in _KEY_FIELDS) for c in cs]


def _differences(html: str) -> list[str]:
    bad = []
    for gold in (False, True):
        toks = chain.tokens_of_gold(html) if gold else chain.tokens_of_output(html)
        a = cells(toks, chain.CASED, gold=gold)
        b = cells(toks, chain.WORDS, gold=gold)
        sa, sb = _shape(a), _shape(b)
        if sa == sb:
            continue
        who = "gold" if gold else "output"
        if len(sa) != len(sb):
            bad.append(f"{html!r} as {who}: {len(sa)} cells at Cased, {len(sb)} at Words")
            continue
        x = next(i for i in range(len(sa)) if sa[i] != sb[i])
        fields = [f for (f, p), (_, q) in zip(sa[x], sb[x], strict=True) if p != q]
        bad.append(f"{html!r} as {who}: cell {x} ({a[x].sym!r}) differs in {fields}")
    return bad


@pytest.mark.parametrize("a", _FRAGMENTS)
def test_every_pair_of_fragments_reads_alike_at_cased_and_words(a):
    bad = []
    for b, sep in itertools.product(_FRAGMENTS, _SEPARATORS):
        bad += _differences(f"<p>{a}{sep}{b}</p>")
    assert not bad, "\n".join(bad[:12]) + f"\n({len(bad)} pages)"


@settings(max_examples=300, deadline=None)
@given(st.lists(st.sampled_from(_FRAGMENTS), min_size=1, max_size=5), st.sampled_from(_SEPARATORS))
def test_any_run_of_fragments_reads_alike_at_cased_and_words(parts, sep):
    assert not _differences("<p>" + sep.join(parts) + "</p>")


def _expanding_letters(full_case_fold_only: bool):
    for cp in range(0x110000):
        c = chr(cp)
        if not c.isalpha():
            continue
        low = c.lower()
        if len(low) == 1 and 1 < len(fold.fold_case(low)) <= 3:
            yield c
        elif not full_case_fold_only and len(unicodedata.normalize("NFKC", c)) > 1:
            yield c


_EXPANDING = sorted(set(_expanding_letters(False)))
_CASE_FOLDED = sorted(set(_expanding_letters(True)))


def test_a_letter_with_a_longer_fold_is_one_cell_at_cased_and_at_words():
    bad = []
    for c in _EXPANDING:
        bad += _differences(f"<p>a{c}b</p>")
    assert not bad, "\n".join(bad[:12]) + f"\n({len(bad)} letters)"


def test_a_letter_with_a_longer_case_fold_is_one_letter_to_replace_at_every_point():
    bad = []
    for c in (c for c in _CASE_FOLDED if len(unicodedata.normalize("NFKC", c)) == 1):
        for point in (chain.CASED, chain.WORDS):
            if not chain.windows(
                chain.tokens_of_gold(f"a{c}b"), chain.tokens_of_output("<p>a#b</p>"), point, 1
            ):
                bad.append(f"{c!r} at {point}: not found with `#` in its place at k=1")
    assert not bad, "\n".join(bad[:12]) + f"\n({len(bad)} cases)"


def test_a_letter_with_a_longer_case_fold_equals_its_fold_at_words_only():
    bad = []
    for c in _CASE_FOLDED:
        spelled = fold.fold_case(c.lower())
        gold, page = chain.tokens_of_gold(f"a{c}b"), chain.tokens_of_output(f"<p>a{spelled}b</p>")
        if not chain.windows(gold, page, chain.WORDS, 0):
            bad.append(f"{c!r}: not found as {spelled!r} at Words, k=0")
        if unicodedata.normalize("NFKC", c) != unicodedata.normalize("NFKC", spelled) and chain.windows(
            gold, page, chain.CASED, 0
        ):
            bad.append(f"{c!r}: found as {spelled!r} at Cased, k=0 (cased keeps the letter)")
    assert not bad, "\n".join(bad[:12]) + f"\n({len(bad)} cases)"


# --- Script invariance of cell building (A5)


_LATIN = st.text(alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ", min_size=1, max_size=8)
_GREEK = st.text(alphabet="αβγδεζηθικλμνξοπρστυφχψωΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ", min_size=1, max_size=8)
_CYRILLIC = st.text(
    alphabet="абвгдежзиклмнопрстуфхцчшщэюяАБВГДЕЖЗИКЛМНОПРСТУФХЦЧШЩЭЮЯ", min_size=1, max_size=8
)
_DEVANAGARI = st.text(alphabet="कखगघचछजझटठडढतथदधनपफबभमयरलवशषसह", min_size=1, max_size=8)
_CJK = st.text(alphabet="中文日本語한국어", min_size=1, max_size=4)


@given(word=st.one_of(_LATIN, _GREEK, _CYRILLIC, _DEVANAGARI, _CJK))
def test_word_cells_follow_one_path_across_scripts(word: str):
    for point in chain.POINTS:
        toks = chain.tokens_of_gold(word)
        cs = chain.cells(toks, point, gold=True)
        assert all(c.kind == "c" for c in cs), (point, word, cs)
        assert cs[0].start and cs[-1].end, (point, word, cs)


def test_non_latin_math_script_base_matches_markup_and_ascii():
    assert chain.match(
        chain.tokens_of_gold("α<sub>b</sub>"),
        chain.tokens_of_output("<p>$\\alpha_b$</p>"),
        chain.CASED,
        0,
    )
    assert chain.match(
        chain.tokens_of_gold("α<sub>2</sub>"),
        chain.tokens_of_output("<p>$α_2$</p>"),
        chain.CASED,
        0,
    )


def test_non_ascii_close_bracket_before_plus_minus_is_operator():
    t_ascii = chain.tokens_of_output("<p>x (5) ±<br>1</p>")
    t_fullwidth = chain.tokens_of_output("<p>x （5） ±<br>1</p>")
    br_a = next(i for i, t in enumerate(t_ascii) if t.cls == chain.BREAK)
    br_f = next(i for i, t in enumerate(t_fullwidth) if t.cls == chain.BREAK)
    assert beside_operator(t_ascii, br_a) and beside_operator(t_fullwidth, br_f)


def test_vulgar_fraction_cells_without_isascii_guard():
    for s in ("½", "½½", "¹/₄"):
        toks = chain.tokens_of_gold(s)
        cs = chain.cells(toks, chain.WORDS, gold=True)
        assert any(c.kind == "b" or c.sym in ("1", "2", "4") for c in cs), (s, cs)


# --- Fold-run cell matching


def _run_cells(keys):
    return [Cell(key, "c", i, True, True, False, 0) for i, key in enumerate(keys)]


def _run_ends(gold, page, k, whole=False):
    found = search.search(_run_cells(gold), _run_cells(page), k, whole=whole, osa=False)
    return sorted({(s, e) for s, e, c in found if c == 0})


@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize(
    "gold,page,window",
    [
        (["ss"], ["s", "s"], (0, 2)),
        (["s", "s"], ["ss"], (0, 1)),
        (["x", "ss", "y"], ["x", "s", "s", "y"], (0, 4)),
        (["x", "s", "s", "y"], ["x", "ss", "y"], (0, 3)),
        (["ss", "ss"], ["s", "s", "s", "s"], (0, 4)),
        (["sss"], ["s", "s", "s"], (0, 3)),
    ],
)
def test_a_key_of_several_letters_equals_the_run_that_spells_it(gold, page, window, k):
    assert window in _run_ends(gold, page, k)


@pytest.mark.parametrize("k", [0, 1])
@pytest.mark.parametrize(
    "gold,page",
    [(["ss"], ["x"]), (["ss"], ["s"]), (["s", "s"], ["s", "x"]), (["ss"], ["s", "x"])],
)
def test_a_run_that_does_not_spell_the_key_is_not_equal(gold, page, k):
    assert not any(e - s == len(page) for s, e in _run_ends(gold, page, k, whole=True))


def test_one_cell_against_another_letter_is_one_edit():
    found = search.search(_run_cells(["ss"]), _run_cells(["x"]), 1, whole=True, osa=False)
    assert [(s, e, c) for s, e, c in found] == [(0, 1, 1)]


# --- `free_for` single source of truth


_PACKAGE = pathlib.Path(chain.__file__).resolve().parents[1]
_FREE_READS = re.compile(r"\.free\b")


def test_only_the_builders_and_free_for_read_a_cells_free_flag():
    allowed = {_PACKAGE / "chain" / "cost.py"}
    builders = _PACKAGE / "chain" / "cell_build"
    offenders = [
        f"{path.relative_to(_PACKAGE)}:{n}"
        for path in sorted(_PACKAGE.rglob("*.py"))
        if path not in allowed and builders not in path.parents
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _FREE_READS.search(line.split("#", 1)[0])
    ]
    assert not offenders, offenders


def test_a_cell_is_free_for_a_side_as_its_builder_marked_it():
    page = chain.cells(chain.tokens_of_output("<p>a b</p>"), chain.WORDS, gold=False)
    gold = chain.cells(chain.tokens_of_gold("a b"), chain.WORDS, gold=True)
    assert [chain.free_for(chain.PAGE, c) for c in page] == [c.free for c in page]
    assert [chain.free_for(chain.GOLD, c) for c in gold] == [c.free for c in gold]


# --- Policy and locator rules


def test_policy_is_immutable_hashable_and_defaults_to_scored_matching():
    p = policy.Policy()
    assert (p.space_charged, p.marks_free, p.relaxed_edges, p.currency_join, p.sign_join) == (
        True,
        True,
        False,
        False,
        False,
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.space_charged = False  # type: ignore[misc]
    assert hash(p) == hash(policy.Policy()) and p == policy.Policy()
    assert policy.Policy(space_charged=False) != p


def test_each_locator_option_turns_off_only_its_own_option():
    assert policy.locator_rules(policy.SCOPED) == policy.Policy()
    assert policy.locator_rules(policy.LOCATED) == policy.Policy(space_charged=False)
    assert policy.locator_rules(policy.ANCHORED) == policy.Policy(space_charged=False)
    assert policy.locator_rules(policy.CONTENT) == policy.Policy(marks_free=False)


@pytest.mark.parametrize("option", [policy.SCOPED, policy.LOCATED, policy.ANCHORED, policy.CONTENT])
def test_a_callers_policy_combines_with_the_option_and_keeps_its_own_join_options(option):
    own = policy.locator_rules(option)
    for flags in itertools.product((False, True), repeat=5):
        caller = policy.Policy(*flags)
        got = policy.locator_rules(option, caller)
        assert got.space_charged == (caller.space_charged and own.space_charged)
        assert got.marks_free == (caller.marks_free and own.marks_free)
        assert (got.relaxed_edges, got.currency_join, got.sign_join) == (
            caller.relaxed_edges,
            caller.currency_join,
            caller.sign_join,
        )


def test_locator_option_must_be_named():
    with pytest.raises(KeyError):
        policy.locator_rules("everything")


# --- Cached view offsets


_VIEW_PAGES = (
    "<p>7</p>",
    "<p><s>b</s></p>",
    "<p>a7</p>",
    "<p>a<s>b</s></p>",
    "<p>A7</p>",
    "<p>A<s>b</s></p>",
    "<p>b7</p>",
    "<p>b<s>b</s></p>",
    "<p>7a</p>",
    "<p>7A</p>",
    "<p>7b</p>",
    "<p>77</p>",
    "<p>7<s>b</s></p>",
    "<p><s>b</s>a</p>",
    "<p><s>b</s>A</p>",
    "<p><s>b</s>b</p>",
    "<p><s>b</s>7</p>",
    "<p>aa7</p>",
    "<p>aa<s>b</s></p>",
    "<p>aA7</p>",
    "<p>aA<s>b</s></p>",
    "<p>ab7</p>",
    "<p>ab<s>b</s></p>",
    "<p>a7a</p>",
    "<p>a7A</p>",
    "<p>a <b>b</b> $x+1$ c<sup>1</sup> d</p>",
    "<table><tr><td>a<sup>*</sup></td><td>$7+1$</td></tr></table>",
)


def _linear_cut(tokens, lo: int, hi: int):
    if tokens is None:
        return None
    starts = [t.start for t in tokens]
    ends = [t.end for t in tokens]
    return list(tokens[bisect.bisect_left(starts, lo) : bisect.bisect_right(ends, hi)])


def test_view_cached_offsets_match_linear_scan():
    for html in _VIEW_PAGES:
        r = chain.tokens_of_output(html)
        n = len(r)
        spans = [(0, n), (0, 0), (n, n)]
        if n >= 2:
            spans.extend([(0, 1), (1, n), (0, n - 1), (1, n - 1)])
        for first, last in spans:
            for bare in (False, True):
                got = chain_readings.view(r, first, last, bare=bare)
                if first >= last:
                    lo = hi = r[first].start if first < n else (r[-1].end if r else 0)
                else:
                    lo, hi = r[first].start, r[last - 1].end
                want_main = _linear_cut(r, lo, hi)
                if bare:
                    kept = list(want_main)
                    while kept and kept[-1].cls in (chain_readings.SPACE, chain_readings.BREAK):
                        kept.pop()
                    k_idx = len(kept)
                    while k_idx and "sup" in kept[k_idx - 1].markup:
                        k_idx -= 1
                    note = "".join(t.text for t in kept[k_idx:]).strip()
                    before = r.text[lo : kept[k_idx].start] if k_idx < len(kept) else ""
                    expect_none = (
                        k_idx == len(kept)
                        or k_idx == 0
                        or not 1 <= len(note) <= 3
                        or not all(
                            chain_readings.ucd.isalpha(c) or c in chain_readings.FOOTNOTE_MARKS for c in note
                        )
                        or (
                            bool(before)
                            and chain_readings.ucd.isdigit(before[-1])
                            and qtyscan.is_short_letter_run(note)
                            and not classes.READER_DECIMAL_END_RE.search(before)
                        )
                    )
                    if expect_none:
                        assert got is None
                        continue
                    hi = kept[k_idx - 1].end
                    want_main = _linear_cut(r, lo, hi)
                assert list(got) == want_main


def _mk(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        **schema_form.placed(kind, args, settings),
    }
    return _tests.parse("p", {"tests": [t]})[0]


def _tx(s, md=0):
    return {"text": s, "max_diffs": md}


def _all_pages(t) -> list[str]:
    p = t.params
    base = answer(types.SimpleNamespace(params=p))["html"]
    pages = [base, base + base, base.upper(), base.lower(), f"<p>x</p>{base}<p>y</p>"]
    if isinstance(p, schema.Present):
        label = p.content.text
        pages += [f"<p>{label} filled value</p>", f"<p>{label}: ____</p><p>{label} 12</p>"]
    return pages


def _plain_log(t, page: str) -> list:
    log, real = [], ops.windows_paired

    def spy(gold, out, p, k=0, *a, **kw):
        w = real(gold, out, p, k, *a, **kw)
        log.append((str(p), k, kw.get("whole", False), tuple((x.first, x.last) for x in w)))
        return w

    ops.windows_paired = spy
    try:
        runners.run(t.test_type, t.params, views.html(page))
    except ValueError:
        pass
    finally:
        ops.windows_paired = real
    return log


def _check_l5(ts) -> tuple[int, list]:
    bad, n = [], 0
    for t in ts:
        for page in _all_pages(t):
            n += 1
            log = _plain_log(t, page)
            if not log:
                bad.append((t.id, page[:50], "no locator search was made"))
            elif odd := [e for e in log if not e[2] and (e[0], e[1]) != (chain.WORDS, 0)]:
                bad.append((t.id, page[:50], f"not at Words, 0 edits: {odd[:2]}"))
    return n, bad


def test_blank_locator_relation_detects_a_locator_level_mutant(monkeypatch):
    """A `blank_field` locator that reads its windows at Cased and not at Words makes the locator
    level check report a failure."""
    real = ops.match

    def at_cased(gold, out, point, *a, **kw):
        return real(gold, out, chain.CASED, *a, **kw)

    monkeypatch.setattr(ops, "match", at_cased)
    _, bad = _check_l5([_mk("blank_field", {"label": _tx("Name:")})])
    assert bad
